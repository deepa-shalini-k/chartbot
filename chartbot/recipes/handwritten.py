"""Charts Plotly Express does not offer or draws poorly: Sankey, dumbbell and the labelled donut (graph_objects)."""
import pandas as pd
import plotly.graph_objects as go

from chartbot import theme
from chartbot.config import config
from chartbot.errors import RecipeError, EmptyResult
from chartbot.recipes import pie_layout

SANKEY_MAX_LINKS = 60


def _has_cycle(links: pd.DataFrame) -> bool:
    graph: dict[str, set[str]] = {}
    for s, t in zip(links["source"], links["target"]):
        graph.setdefault(s, set()).add(t)
    state: dict[str, int] = {}

    def visit(node) -> bool:
        state[node] = 1
        for nxt in graph.get(node, ()):
            if state.get(nxt) == 1 or (nxt not in state and visit(nxt)):
                return True
        state[node] = 2
        return False

    return any(node not in state and visit(node) for node in list(graph))


def sankey(args: dict, df: pd.DataFrame, colours: list[str] | None, labels: dict) -> tuple[go.Figure, list[str]]:
    notes: list[str] = []
    source, target, value = args["source"], args["target"], args.get("value")
    links = pd.DataFrame({"source": df[source].astype(str), "target": df[target].astype(str)})
    links["value"] = pd.to_numeric(df[value], errors="coerce") if value else 1.0
    links = links.dropna()
    links = links[links["value"] > 0]
    links = links[links["source"] != links["target"]]
    if links.empty:
        raise EmptyResult("There are no positive flows between different nodes to draw.")
    links = links.groupby(["source", "target"], as_index=False)["value"].sum()
    if _has_cycle(links):
        raise RecipeError(
            "These flows loop back on themselves (a node feeds into itself), which a Sankey diagram cannot show.",
            code="data_cannot_support",
        )
    if len(links) > SANKEY_MAX_LINKS:
        notes.append(f"Showing the {SANKEY_MAX_LINKS} largest of {len(links)} flows.")
        links = links.nlargest(SANKEY_MAX_LINKS, "value")

    nodes = list(pd.unique(pd.concat([links["source"], links["target"]])))
    index = {node: i for i, node in enumerate(nodes)}
    mapping, colour_notes = theme.colour_map(nodes, colours, grey_other=not colours)
    notes += colour_notes
    node_colours = [mapping[node] for node in nodes]
    fig = go.Figure(go.Sankey(
        textfont={"family": theme.FONT_FAMILY},
        node={"label": nodes, "color": node_colours, "pad": 18, "thickness": 18, "line": {"color": "white", "width": 0.5}},
        link={
            "source": [index[s] for s in links["source"]],
            "target": [index[t] for t in links["target"]],
            "value": links["value"].tolist(),
            "color": [theme.rgba(node_colours[index[s]], 0.4) for s in links["source"]],
        },
    ))
    return fig, notes


def dumbbell(args: dict, df: pd.DataFrame, colours: list[str] | None, labels: dict) -> tuple[go.Figure, list[str]]:
    notes: list[str] = []
    category, start, end = args["category"], args["start"], args["end"]
    data = df[[category, start, end]].dropna()
    if data.empty:
        raise EmptyResult("There are no rows with both a start and an end value.")
    data = data.groupby(category, as_index=False, observed=True)[[start, end]].mean() if data[category].duplicated().any() else data
    data = data.assign(_gap=(data[end] - data[start]).abs()).sort_values("_gap", ascending=False)
    if len(data) > config.BAR_MAX_CATEGORIES:
        notes.append(f"Showing the {config.BAR_MAX_CATEGORIES} categories with the largest gaps of {len(data)}.")
        data = data.head(config.BAR_MAX_CATEGORIES)
    data = data.iloc[::-1]  # largest gap at the top of the chart

    names = data[category].astype(str).tolist()
    line_x: list = []
    line_y: list = []
    for name, a, b in zip(names, data[start], data[end]):
        line_x += [a, b, None]
        line_y += [name, name, None]
    (start_colour, end_colour), colour_notes = theme.fill_colours(colours, 2) if colours else (theme.categorical_palette(2), [])
    notes += colour_notes
    start_name = args.get("start_label") or labels.get(start) or str(start)
    end_name = args.get("end_label") or labels.get(end) or str(end)
    fig = go.Figure([
        go.Scatter(x=line_x, y=line_y, mode="lines", line={"color": theme.CONNECTOR_GREY, "width": 3}, showlegend=False, hoverinfo="skip"),
        go.Scatter(x=data[start], y=names, mode="markers", name=start_name, marker={"color": start_colour, "size": 12}),
        go.Scatter(x=data[end], y=names, mode="markers", name=end_name, marker={"color": end_colour, "size": 12}),
    ])
    # Arrowhead at the end value shows the direction of movement; stand off so it clears the markers.
    for name, a, b in zip(names, data[start], data[end]):
        if a == b:
            continue
        fig.add_annotation(
            x=b, y=name, ax=a, ay=name, xref="x", yref="y", axref="x", ayref="y",
            showarrow=True, arrowhead=2, arrowsize=1.2, arrowwidth=3, arrowcolor=theme.CONNECTOR_GREY,
            standoff=8, startstandoff=8,
        )
    fig.update_layout(legend_itemclick=False, xaxis_title=labels.get(end) or "Value", yaxis_title=labels.get(category) or str(category))
    return fig, notes


def pie(args: dict, df: pd.DataFrame, colour_map: dict, fallback_colour: str, labels: dict, show_total: bool = True,
        caption: str | None = None) -> tuple[go.Figure, list[str]]:
    """A donut with every label outside the ring on a leader line, and the total drawn in the hole.

    Plotly's own outside labels only get a leader line when a label has to move, and drop labels that do not fit, so the labels
    and lines are drawn here instead, on an invisible axis pair that maps one unit to one pixel with the ring's centre at the
    origin (see pie_layout). `colour_map` is theme.colour_map's answer; `fallback_colour` covers a single, unmapped category."""
    notes: list[str] = []
    names, values = args["names"], args["values"]
    data = pd.DataFrame({"name": df[names], "value": pd.to_numeric(df[values], errors="coerce")})
    kept = data[data["name"].notna() & (data["value"] > 0)]
    if kept.empty:
        raise EmptyResult("There are no positive values to draw as slices.")
    if len(kept) < len(data):
        notes.append(f"{len(data) - len(kept)} rows with a missing name or a missing, zero or negative '{values}' were left out, "
                     f"because a pie cannot draw them. The total in the centre covers the slices shown.")
    kept = kept.assign(name=kept["name"].astype(str)).groupby("name", as_index=False, sort=False)["value"].sum()
    kept = kept.assign(_other=kept["name"] == theme.OTHER_LABEL).sort_values(["_other", "value"], ascending=[True, False], kind="stable")
    slice_names, slice_values = kept["name"].tolist(), kept["value"].tolist()
    total = float(sum(slice_values))
    percents = [100 * v / total for v in slice_values]
    percent_text = [pie_layout.format_percent(p) for p in percents]
    colours = [colour_map.get(n, fallback_colour) for n in slice_names]

    hole = float(args.get("hole", 0.5))
    radius = pie_layout.ring_radius()
    half_height = pie_layout.plot_height() / 2
    fig = go.Figure(go.Pie(
        labels=slice_names, values=slice_values, sort=False, direction="clockwise", rotation=0, hole=hole,
        marker={"colors": colours, "line": {"color": "white", "width": 1.5}},
        textinfo="none", textposition="outside", showlegend=False, customdata=percent_text,
        hovertemplate="<b>%{label}</b><br>%{value:,}<br>%{customdata}<extra></extra>",
        domain={"x": [0, 1], "y": [0.5 - radius / (2 * half_height), 0.5 + radius / (2 * half_height)]},
    ))
    fig.update_layout(
        margin={**pie_layout.MARGIN, "autoexpand": False},
        # One unit per pixel, centre at 0,0. The y range fixes the scale; x is stretched to the width of the chart (its tiny
        # initial range always loses the scale match to y), so leader lines meet the ring at any width.
        xaxis={"visible": False, "range": [-1, 1], "scaleanchor": "y", "scaleratio": 1, "constrain": "range", "fixedrange": True},
        yaxis={"visible": False, "range": [-half_height, half_height], "fixedrange": True},
        showlegend=False,
    )
    for name, value, pct, slot, colour in zip(slice_names, slice_values, percent_text, pie_layout.place_labels(slice_values), colours):
        fig.add_shape(
            type="path", xref="x", yref="y", layer="below",
            path=f"M {slot.edge[0]:.1f},{slot.edge[1]:.1f} L {slot.elbow[0]:.1f},{slot.elbow[1]:.1f} L {slot.end[0]:.1f},{slot.end[1]:.1f}",
            line={"color": theme.CONNECTOR_GREY, "width": 1.2},
        )
        fig.add_annotation(
            x=slot.anchor[0], y=slot.anchor[1], xref="x", yref="y", showarrow=False, captureevents=True,
            text=f"{pie_layout.shorten(name, pie_layout.LABEL_MAX_CHARS)}, {pct}",
            xanchor="left" if slot.side > 0 else "right", yanchor="middle", align="left" if slot.side > 0 else "right",
            font={"family": theme.FONT_FAMILY, "size": pie_layout.LABEL_FONT, "color": theme.LABEL_TEXT},
            hovertext=f"<b>{name}</b><br>{pie_layout.format_full(value)}<br>{pct}",
        )
    if show_total and hole >= pie_layout.MIN_HOLE:
        centre = pie_layout.centre_text(pie_layout.format_total(total), caption or "", 2 * radius * hole)
        fig.add_annotation(x=0, y=centre.total_y, xref="x", yref="y", showarrow=False, text=f"<b>{centre.total}</b>",
                           font={"family": theme.FONT_FAMILY, "size": centre.total_size, "color": theme.TOTAL_TEXT})
        if centre.caption:
            fig.add_annotation(x=0, y=centre.caption_y, xref="x", yref="y", showarrow=False, text=centre.caption,
                               font={"family": theme.FONT_FAMILY, "size": centre.caption_size, "color": theme.CAPTION_TEXT})
    return fig, notes

"""Charts Plotly Express does not offer: Sankey and dumbbell (graph_objects)."""
import pandas as pd
import plotly.graph_objects as go

from chartbot import theme
from chartbot.config import config
from chartbot.errors import RecipeError, EmptyResult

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


def _rgba(hex_colour: str, alpha: float) -> str:
    h = hex_colour.lstrip("#")
    return f"rgba({int(h[0:2], 16)},{int(h[2:4], 16)},{int(h[4:6], 16)},{alpha})"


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
    palette = colours or theme.categorical_palette(len(nodes))
    node_colours = [palette[i % len(palette)] for i in range(len(nodes))]
    fig = go.Figure(go.Sankey(
        node={"label": nodes, "color": node_colours, "pad": 18, "thickness": 18, "line": {"color": "white", "width": 0.5}},
        link={
            "source": [index[s] for s in links["source"]],
            "target": [index[t] for t in links["target"]],
            "value": links["value"].tolist(),
            "color": [_rgba(node_colours[index[s]], 0.4) for s in links["source"]],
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
    start_colour, end_colour = (colours or theme.OKABE_ITO)[0], (colours or theme.OKABE_ITO)[1 % len(colours or theme.OKABE_ITO)]
    start_name = args.get("start_label") or labels.get(start) or str(start)
    end_name = args.get("end_label") or labels.get(end) or str(end)
    fig = go.Figure([
        go.Scatter(x=line_x, y=line_y, mode="lines", line={"color": "#98A2B3", "width": 3}, showlegend=False, hoverinfo="skip"),
        go.Scatter(x=data[start], y=names, mode="markers", name=start_name, marker={"color": start_colour, "size": 12}),
        go.Scatter(x=data[end], y=names, mode="markers", name=end_name, marker={"color": end_colour, "size": 12}),
    ])
    # Arrowhead at the end value shows the direction of movement; stand off so it clears the markers.
    for name, a, b in zip(names, data[start], data[end]):
        if a == b:
            continue
        fig.add_annotation(
            x=b, y=name, ax=a, ay=name, xref="x", yref="y", axref="x", ayref="y",
            showarrow=True, arrowhead=2, arrowsize=1.2, arrowwidth=3, arrowcolor="#98A2B3",
            standoff=8, startstandoff=8,
        )
    fig.update_layout(legend_itemclick=False, xaxis_title=labels.get(end) or "Value", yaxis_title=labels.get(category) or str(category))
    return fig, notes

"""Dispatcher: getattr(px, chart_type) with arguments filtered by inspect.signature, plus hooks, caps and theme."""
import inspect
import logging
import time
from contextlib import contextmanager

import pandas as pd

_import_started = time.perf_counter()
import plotly.express as px
import plotly.graph_objects as go
from plotly.colors import sample_colorscale

from chartbot import ordering, theme, tracing, validate
from chartbot.errors import EmptyResult, RecipeError
from chartbot.recipes import caps, handwritten, hooks, pie_layout
from chartbot.schema import CHART_TYPES, ChartSpec

theme.set_express_defaults(px)
logger = logging.getLogger(__name__)
IMPORT_MS = round((time.perf_counter() - _import_started) * 1000, 1)  # plotly is imported once, at startup


@contextmanager
def _timed(timings: dict, name: str):
    began = time.perf_counter()
    try:
        yield
    finally:
        timings[name] = round(timings.get(name, 0.0) + (time.perf_counter() - began) * 1000, 2)


# Functions in dir(px) that are deliberately not chart types, with the reason.
EXCLUDED_PX = {
    "choropleth_map": "needs a GeoJSON file, which the app does not accept",
    "scatter_mapbox": "deprecated; use scatter_map",
    "line_mapbox": "deprecated; use line_map",
    "density_mapbox": "deprecated; use density_map",
    "choropleth_mapbox": "deprecated",
    "get_trendline_results": "helper, not a chart",
    "set_mapbox_access_token": "helper, not a chart",
    "Constant": "helper, not a chart",
    "IdentityMap": "helper, not a chart",
    "Range": "helper, not a chart",
}
HAND_WRITTEN = {"sankey", "dumbbell", "pie"}
# Handled outside the generic px call
DISCRETE_ONLY = {"pie", "funnel_area", "sunburst", "treemap", "icicle"}


def unaccounted_px_functions() -> list[str]:
    """Functions in dir(px) neither supported nor consciously excluded. Should always be empty."""
    names = [n for n in dir(px) if not n.startswith("_") and callable(getattr(px, n))]
    return sorted(n for n in names if n not in CHART_TYPES and n not in EXCLUDED_PX)


def _warn_on_unaccounted() -> None:
    missing = unaccounted_px_functions()
    if missing:
        logger.warning("Plotly Express functions neither supported nor excluded: %s", ", ".join(missing))


_warn_on_unaccounted()


def _preload_plotly() -> None:
    """The first px call lazily loads Plotly's figure classes (0.7 s to several seconds); pay for it at startup, not in a request."""
    try:
        px.bar(x=["a"], y=[1])
    except Exception:
        logger.debug("Plotly preload failed", exc_info=True)


_preload_plotly()


def _is_numeric(series: pd.Series) -> bool:
    return pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)


def _category_column(chart_type: str, args: dict, df: pd.DataFrame) -> str | None:
    """The column whose values need distinct colours: the colour column, or what Plotly Express colours by default (pie slices,
    the outermost level of a treemap, sunburst or icicle)."""
    if chart_type in ("pie", "funnel_area"):
        return args.get("names") if args.get("names") in df.columns else None
    if args.get("color") in df.columns:
        return args["color"]
    path = args.get("path")
    if chart_type in ("sunburst", "treemap", "icicle") and path and path[0] in df.columns:
        return path[0]
    return None


def _colour_kwargs(chart_type: str, args: dict, df: pd.DataFrame, user: list[str] | None, accepted: set[str],
                   scale_name: str | None = None) -> tuple[dict, dict, pd.DataFrame, list[str]]:
    """Always set colours explicitly: never rely on Plotly's default sequence.
    Returns the colour keyword arguments, the (possibly extended) args, the (possibly grouped) data and any notes."""
    out: dict = {}
    notes: list[str] = []
    colour_col = args.get("color")
    continuous = colour_col in df.columns and _is_numeric(df[colour_col]) and chart_type not in ("histogram",)
    if chart_type in ("density_heatmap", "density_contour", "density_map", "imshow", "choropleth"):
        colour_col = colour_col or args.get("z")
        # these default to a continuous scale, but a text column (for example the winning party) is categorical
        continuous = colour_col not in df.columns or _is_numeric(df[colour_col])
    if continuous:
        values = df[colour_col].dropna() if colour_col in df.columns else pd.Series(dtype=float)
        if scale_name:
            scale = scale_name
        elif user:
            scale = user if len(user) > 1 else ["#F2F4F7", user[0]]
        elif len(values) and values.min() < 0 < values.max():
            scale = theme.DIVERGING
            if "color_continuous_midpoint" in accepted:
                out["color_continuous_midpoint"] = 0
        else:
            scale = theme.SEQUENTIAL
        if "color_continuous_scale" in accepted:
            out["color_continuous_scale"] = scale
        if colour_col not in df.columns and "color_discrete_sequence" in accepted:  # density_contour draws plain lines
            out["color_discrete_sequence"] = [sample_colorscale(scale_name, [0.6])[0]] if scale_name else [user[0]] if user else theme.categorical_palette(1)
        return out, args, df, notes

    column = _category_column(chart_type, args, df)
    if column and chart_type in DISCRETE_ONLY and _is_numeric(df[column]):
        df = df.assign(**{column: df[column].astype(str)})  # slices named by numbers: `color` would otherwise turn continuous
    categories = list(pd.unique(df[column].dropna())) if column else []
    if scale_name and not user:
        user = sample_colorscale(scale_name, [0.3 + 0.6 * i / max(len(categories) - 1, 1) for i in range(max(len(categories), 1))])
    if column is None or len(categories) <= 1:
        if "color_discrete_sequence" in accepted:
            out["color_discrete_sequence"] = [user[0]] if user else theme.categorical_palette(1)
        return out, args, df, notes

    n = len(categories)
    plan = theme.plan_categories(chart_type, column, n, accepted, args, fully_specified=bool(user) and len(user) >= n)
    if plan.keep:
        df = caps.group_category(chart_type, args, df, column, plan.keep)
        categories = list(pd.unique(df[column].dropna()))
        notes.append(f"{n} categories of '{column}' were grouped into the {plan.keep} largest plus Other so the colours stay distinguishable.")
    if chart_type in DISCRETE_ONLY and args.get("color") != column:
        args = {**args, "color": column}  # Plotly Express only applies a colour map to slices and root nodes through `color`
    if plan.channel:
        channel, sequence, options = plan.channel
        args = {**args, channel: column}
        out[sequence] = options
        notes.append(plan.note)
    mapping, fill_notes = theme.colour_map(categories, user, grey_other=not user or bool(plan.keep))
    notes += fill_notes
    if "color_discrete_sequence" in accepted:
        out["color_discrete_sequence"] = list(mapping.values())
    if "color_discrete_map" in accepted:
        out["color_discrete_map"] = mapping
    return out, args, df, notes


def _bar_ordering(args: dict, df: pd.DataFrame) -> tuple[dict, dict]:
    """Horizontal bars when there are many categories; sort unordered categories by value."""
    args = dict(args)
    layout: dict = {}
    x, y = args.get("x"), args.get("y")
    if x not in df.columns or y not in df.columns:
        return args, layout
    cat_role = "x" if not _is_numeric(df[x]) and not pd.api.types.is_datetime64_any_dtype(df[x]) else None
    if cat_role is None and not _is_numeric(df[y]) and not pd.api.types.is_datetime64_any_dtype(df[y]):
        cat_role = "y"
    if cat_role is None:
        return args, layout
    cat = args[cat_role]
    if _looks_ordered(df[cat]):
        return args, layout
    if cat_role == "x" and df[cat].nunique() > 20 and not args.get("orientation"):
        args["x"], args["y"] = y, x
        args["orientation"] = "h"
        cat_role = "y"
    layout["category_axis"] = ("x", "total descending") if cat_role == "x" else ("y", "total ascending")
    return args, layout


_ORDERED_WORDS = {
    "jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec", "january", "february",
    "march", "april", "june", "july", "august", "september", "october", "november", "december", "mon", "tue",
    "wed", "thu", "fri", "sat", "sun", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday",
    "q1", "q2", "q3", "q4",
}


def _looks_ordered(series: pd.Series) -> bool:
    if isinstance(series.dtype, pd.CategoricalDtype) and series.cat.ordered:
        return True
    values = series.dropna().astype(str).str.strip().str.lower().drop_duplicates()
    if values.empty:
        return False
    if values.isin(_ORDERED_WORDS).mean() >= 0.6:
        return True
    return bool(values.str.match(r"^(\d+[-–+]\d*|<\s*\d+|\d+\+)$").mean() >= 0.6)  # age bands such as 18-24


def render(spec: ChartSpec, df: pd.DataFrame, transformed: bool = False) -> tuple[go.Figure, list[str]]:
    """Validate and render. Returns the figure and the adjustments made along the way. `transformed` says a model-written
    transform produced `df`, which a pie needs to know before it dares to show a total."""
    timings: dict = {"startup_import": IMPORT_MS}
    try:
        return _render(spec, df, timings, transformed)
    finally:
        tracing.annotate(timings_ms=timings)


def _render(spec: ChartSpec, df: pd.DataFrame, timings: dict, transformed: bool = False) -> tuple[go.Figure, list[str]]:
    with _timed(timings, "validate"):
        validate.check(spec, df)
    prepared = time.perf_counter()
    chart_type = spec.chart_type
    args = spec.clean_args()
    notes: list[str] = []
    scale_name = theme.named_scale(spec.colors)
    user_colours, unrecognised = (None, []) if scale_name else theme.split_valid_colours(theme.user_colours(spec.colors))
    if unrecognised:
        notes.append(f"Colours that were not recognised were ignored and the default colours used: {', '.join(unrecognised)}.")
    caution = theme.unsafe_palette_note(spec.colors)  # policy P1: draw what was asked for, and say what it costs
    if caution:
        notes.append(caution)

    args, df, n = hooks.cast_numeric_categories(chart_type, args, df)
    notes += n
    args, df, n = hooks.coerce_dates(chart_type, args, df)
    notes += n
    args, df, n = hooks.convert_locations(chart_type, args, df)
    notes += n
    args, df, n = hooks.guard_log_axes(args, df)
    notes += n
    args, n = hooks.guard_trendline(args, df)
    notes += n
    df, args, n = caps.apply_caps(chart_type, args, df)
    notes += n
    if df.empty:
        raise EmptyResult("No rows are left to plot.")
    labels = hooks.normalise_labels(args, spec.label_dict(), set(df.columns))
    timings["arguments"] = round((time.perf_counter() - prepared) * 1000, 2)  # hooks, caps and colours, before any figure

    layout_hint: dict = {}
    try:
        with _timed(timings, "figure_build"):
            if chart_type == "pie":
                fig, n = _render_pie(spec, args, df, user_colours, labels, scale_name, transformed)
                notes += n
            elif chart_type in HAND_WRITTEN:
                builder = handwritten.sankey if chart_type == "sankey" else handwritten.dumbbell
                fig, n = builder(args, df, user_colours, labels)
                notes += n
            else:
                fig, n, layout_hint = _render_px(chart_type, args, df, user_colours, labels, scale_name)
                notes += n
    except (RecipeError, EmptyResult):  # already meant for the user: the pipeline turns EmptyResult into a decline
        raise
    except Exception as error:  # a recipe failure is a system error, not a decline
        logger.exception("Render failed for %s", chart_type)
        raise RecipeError(f"The {chart_type.replace('_', ' ')} chart could not be drawn from this data ({type(error).__name__}).") from error

    with _timed(timings, "theme"):
        _style(fig, spec, args, df, layout_hint)
    return fig, notes


def _render_px(chart_type, args, df, user_colours, labels, scale_name=None):
    notes: list[str] = []
    layout_hint: dict = {}
    function = getattr(px, chart_type)
    accepted = set(inspect.signature(function).parameters)

    if chart_type == "bar":
        args, layout_hint = _bar_ordering(args, df)
    if chart_type in hooks.TILE_MAPS:
        layout_hint["view"] = hooks.tile_map_view(args, df)
    args, df, extra = hooks.prepare_animation(chart_type, args, df)

    if chart_type == "imshow":
        matrix = df
        first = matrix.columns[0]
        if not _is_numeric(matrix[first]):
            matrix = matrix.set_index(first)
        matrix = matrix.select_dtypes("number")
        kwargs, *_ = _colour_kwargs(chart_type, {}, matrix.melt()[["value"]].rename(columns={"value": "z"}), user_colours, accepted, scale_name)
        kwargs.pop("color_discrete_sequence", None)
        kwargs.setdefault("color_continuous_scale", theme.SEQUENTIAL)
        fig = px.imshow(matrix, aspect="auto", **kwargs)
        return fig, notes, layout_hint

    if chart_type == "parallel_categories" and args.get("color") in df.columns and not _is_numeric(df[args["color"]]):
        column = args["color"]  # parcats can only shade its ribbons by a number: text that is really numbers is converted, anything else dropped
        converted = pd.to_numeric(df[column], errors="coerce")
        if converted.notna().mean() >= 0.9:
            df = df.assign(**{column: converted})
        else:
            args = {k: v for k, v in args.items() if k != "color"}
            notes.append(f"The ribbons are not coloured by '{column}': a parallel categories chart can only colour by a number.")
    colour_kwargs, args, df, colour_notes = _colour_kwargs(chart_type, args, df, user_colours, accepted, scale_name)
    notes += colour_notes
    kwargs = {k: v for k, v in args.items() if k in accepted}
    dropped = [k for k in args if k not in accepted]
    if dropped:
        notes.append(f"Ignored options that a {chart_type.replace('_', ' ')} chart does not use: {', '.join(dropped)}.")
    if "labels" in accepted:
        kwargs["labels"] = labels
    for key, value in extra.items():
        if key in accepted:
            kwargs[key] = value
    kwargs.update({k: v for k, v in colour_kwargs.items() if k not in kwargs})
    if "category_orders" in accepted:  # Monday..Sunday, January..December, q1_2023..q4_2024 in their own order, for every chart type
        orders = ordering.category_orders(args, df)
        if orders:
            kwargs["category_orders"] = {**orders, **(kwargs.get("category_orders") or {})}
    if ("line_dash" in kwargs or "line_dash_sequence" in kwargs) and "render_mode" in accepted:
        kwargs["render_mode"] = "svg"  # WebGL (picked for >1000 points) only knows the named dashes; theme.DASHES also has dash lengths
    if chart_type in hooks.TILE_MAPS and "map_style" in accepted:
        kwargs["map_style"] = "carto-positron"
        kwargs.update(layout_hint.get("view", {}))
    if chart_type in DISCRETE_ONLY and args.get("path"):
        for column in args["path"]:
            df[column] = df[column].astype(object).where(df[column].notna(), "(missing)")
    if chart_type == "choropleth" and "color" not in kwargs and "color_continuous_scale" in kwargs:
        kwargs.pop("color_continuous_scale")
    fig = function(df, **kwargs)
    return fig, notes, layout_hint


def _render_pie(spec: ChartSpec, args: dict, df: pd.DataFrame, user_colours, labels, scale_name, transformed: bool):
    """Colours exactly as every categorical chart gets them (palette, user colours, grey Other); drawing and the centre total
    are the handwritten recipe's. The total is left out when the values are not additive."""
    accepted = set(inspect.signature(px.pie).parameters)
    colour_kwargs, args, df, notes = _colour_kwargs("pie", args, df, user_colours, accepted, scale_name)
    dropped = [k for k in args if k not in accepted]
    if dropped:
        notes.append(f"Ignored options that a pie chart does not use: {', '.join(dropped)}.")
    mapping = colour_kwargs.get("color_discrete_map") or {}
    fallback = (colour_kwargs.get("color_discrete_sequence") or theme.categorical_palette(1))[0]
    values = args["values"]
    counted = "values" not in spec.clean_args()  # no values column was named: caps counted the rows
    show_total = counted or pie_layout.values_are_additive(spec.prep, values, labels.get(values), transformed)
    caption = "rows" if counted else labels.get(values) or str(values)
    fig, n = handwritten.pie(args, df, mapping, fallback, labels, show_total, caption)
    return fig, notes + n


def _style(fig: go.Figure, spec: ChartSpec, args: dict, df: pd.DataFrame, layout_hint: dict) -> None:
    has_legend_var = any(args.get(r) in df.columns for r in ("color", "symbol", "line_group"))
    theme.apply_layout(fig, spec.title, has_legend_var)
    axis = layout_hint.get("category_axis")
    if axis:
        (fig.update_xaxes if axis[0] == "x" else fig.update_yaxes)(categoryorder=axis[1])
    if spec.chart_type == "pie":
        fig.update_layout(showlegend=False)  # every slice is labelled directly
    if spec.chart_type in hooks.TILE_MAPS:
        fig.update_layout(margin={"l": 0, "r": 0, "b": 0})

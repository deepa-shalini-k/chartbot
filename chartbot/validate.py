"""Validate a spec against a dataframe. Same code serves model specs and user edits."""
import pandas as pd

from chartbot.errors import EmptyResult, SpecInvalid
from chartbot.schema import COLUMN_ARGS, COLUMN_LIST_ARGS, ChartSpec
from chartbot.tracing import traced

DISTRIBUTION_CHARTS = {"box", "violin", "histogram", "ecdf", "density_heatmap", "density_contour"}  # meaningless for a single observation
MAX_FACETS = 20
MAX_ANIMATION_FRAMES = 200
MAX_DIMENSIONS = 12

# At least one of each group must be set
REQUIRED_ANY = {
    "scatter": [("x", "y")], "line": [("x", "y")], "area": [("x", "y")], "bar": [("x", "y")],
    "funnel": [("x", "y")], "strip": [("x", "y")], "box": [("x", "y")], "violin": [("x", "y")],
    "histogram": [("x", "y")], "ecdf": [("x", "y")],
}
REQUIRED_ALL = {
    "density_heatmap": ["x", "y"], "density_contour": ["x", "y"],
    "timeline": ["x_start", "x_end", "y"],
    "pie": ["names"], "funnel_area": ["names"],
    "scatter_3d": ["x", "y", "z"], "line_3d": ["x", "y", "z"],
    "scatter_map": ["lat", "lon"], "line_map": ["lat", "lon"], "density_map": ["lat", "lon"],
    "choropleth": ["locations"],
    "scatter_polar": ["r", "theta"], "line_polar": ["r", "theta"], "bar_polar": ["r", "theta"],
    "scatter_ternary": ["a", "b", "c"], "line_ternary": ["a", "b", "c"],
    "sankey": ["source", "target"],
    "dumbbell": ["category", "start", "end"],
}
NEEDS_PATH = {"sunburst", "treemap", "icicle"}
NEEDS_DIMENSIONS = {"scatter_matrix", "parallel_coordinates", "parallel_categories"}
NUMERIC_DIMENSIONS = {"scatter_matrix", "parallel_coordinates"}
# Roles that must hold numbers, for any chart that uses them
NUMERIC_ROLES = {"size", "z", "lat", "lon", "a", "b", "c", "r", "value"}
NUMERIC_BY_CHART = {
    "pie": ["values"], "funnel_area": ["values"], "sunburst": ["values"], "treemap": ["values"], "icicle": ["values"],
    "dumbbell": ["start", "end"],
}
# Charts where a numeric (or date) measure must sit on x or y
NEEDS_MEASURE = {"scatter", "line", "area", "bar", "funnel", "box", "violin", "strip", "ecdf"}


def _numeric(series: pd.Series) -> bool:
    return pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)


def _measurable(series: pd.Series) -> bool:
    return _numeric(series) or pd.api.types.is_datetime64_any_dtype(series)


def validate(spec: ChartSpec, df: pd.DataFrame) -> list[str]:
    """Return a list of problems (empty when the spec is fine)."""
    errors: list[str] = []
    chart = spec.chart_type
    args = spec.clean_args()
    columns = set(df.columns)

    if df.empty:
        raise EmptyResult("No rows are left to plot after filtering and aggregating.")

    if chart == "imshow":
        args = {}  # the recipe draws the table itself (chartbot/recipes/dispatch.py): x, y and z name nothing in it, so they cannot be wrong
    for role in COLUMN_ARGS:
        if role in args and args[role] not in columns:
            errors.append(f"Column '{args[role]}' (used for {role}) does not exist.")
    for role in COLUMN_LIST_ARGS:
        for column in args.get(role, []):
            if column not in columns:
                errors.append(f"Column '{column}' (used in {role}) does not exist.")
    if errors:
        return errors

    if chart in DISTRIBUTION_CHARTS and len(df) < 2:
        raise SpecInvalid([f"A {chart.replace('_', ' ')} chart needs at least two rows to show a distribution, but this data has only {len(df)}."],
                          repairable=False)

    for group in REQUIRED_ANY.get(chart, []):
        if not any(role in args for role in group):
            errors.append(f"A {chart} chart needs at least one of: {', '.join(group)}.")
    for role in REQUIRED_ALL.get(chart, []):
        if role not in args:
            errors.append(f"A {chart} chart needs '{role}'.")
    if chart in NEEDS_PATH and not args.get("path"):
        errors.append(f"A {chart} chart needs 'path' (a list of columns).")
    if chart in NEEDS_DIMENSIONS:
        dims = args.get("dimensions") or []
        if len(dims) < 2:
            errors.append(f"A {chart} chart needs at least two dimensions.")
        if len(dims) > MAX_DIMENSIONS:
            errors.append(f"A {chart} chart supports at most {MAX_DIMENSIONS} dimensions.")
        if chart in NUMERIC_DIMENSIONS:
            for column in dims:
                if not _numeric(df[column]):
                    errors.append(f"Dimension '{column}' must be numeric for a {chart} chart.")

    numeric_roles = set(NUMERIC_BY_CHART.get(chart, [])) | (NUMERIC_ROLES if chart not in ("sankey",) else set())
    if chart == "sankey":
        numeric_roles = {"value"}
    for role in numeric_roles:
        column = args.get(role)
        if column is not None and column in columns:
            ok = _measurable(df[column]) if chart == "dumbbell" else _numeric(df[column])
            if not ok:
                errors.append(f"'{column}' (used for {role}) must be numeric for a {chart} chart.")

    if chart in NEEDS_MEASURE:
        x, y = args.get("x"), args.get("y")
        measures = [c for c in (x, y) if c is not None and _measurable(df[c])]
        if (x or y) and not measures:
            errors.append(f"A {chart} chart needs a numeric or date column on x or y.")
        if chart in ("scatter", "line", "area") and y and not _measurable(df[y]) and not (x and _measurable(df[x])):
            errors.append(f"'{y}' must be numeric for a {chart} chart.")
    if chart in ("density_heatmap", "density_contour"):
        for role in ("x", "y"):
            if role in args and not _measurable(df[args[role]]):
                errors.append(f"'{args[role]}' (used for {role}) must be numeric for a {chart} chart.")
    if chart == "timeline":
        for role in ("x_start", "x_end"):
            column = args.get(role)
            if column and not pd.api.types.is_datetime64_any_dtype(df[column]):
                parsed = pd.to_datetime(df[column], errors="coerce", format="mixed")
                if parsed.notna().sum() < 0.9 * df[column].notna().sum():
                    errors.append(f"'{column}' must contain dates for a timeline.")
    if chart == "imshow":
        numeric_columns = [c for c in df.columns if _numeric(df[c])]
        if len(numeric_columns) < 2:
            errors.append("A heatmap needs a table with at least two numeric columns (pivot the data first).")

    for role in ("facet_row", "facet_col"):
        column = args.get(role)
        if column and df[column].nunique() > MAX_FACETS:
            errors.append(f"'{column}' has {df[column].nunique()} values, too many for facets (limit {MAX_FACETS}).")
    frame = args.get("animation_frame")
    if frame and df[frame].nunique() > MAX_ANIMATION_FRAMES:
        errors.append(f"'{frame}' has too many values for an animation (limit {MAX_ANIMATION_FRAMES}).")

    return errors


@traced("validate", inputs=lambda spec, df: {"spec": spec, "columns": [str(c) for c in df.columns]})
def check(spec: ChartSpec, df: pd.DataFrame) -> None:
    errors = validate(spec, df)
    if errors:
        raise SpecInvalid(errors)

"""Spec editor logic, kept free of Dash so it can be tested: which controls a chart type gets, and how a form becomes a spec."""
import json
import re

from plotly.colors import named_colorscales

from chartbot import theme
from chartbot.schema import CHART_FAMILIES, ChartSpec

COLUMN, COLUMNS = "column", "columns"

_CARTESIAN_ROLES = [("x", COLUMN), ("y", COLUMN), ("color", COLUMN), ("facet_col", COLUMN), ("facet_row", COLUMN), ("animation_frame", COLUMN)]
ROLES: dict[str, list[tuple[str, str]]] = {
    "scatter": _CARTESIAN_ROLES + [("size", COLUMN), ("symbol", COLUMN)],
    "line": [("x", COLUMN), ("y", COLUMN), ("color", COLUMN), ("line_group", COLUMN), ("facet_col", COLUMN), ("animation_frame", COLUMN)],
    "area": [("x", COLUMN), ("y", COLUMN), ("color", COLUMN), ("facet_col", COLUMN)],
    "bar": _CARTESIAN_ROLES,
    "funnel": [("x", COLUMN), ("y", COLUMN), ("color", COLUMN)],
    "strip": [("x", COLUMN), ("y", COLUMN), ("color", COLUMN), ("facet_col", COLUMN)],
    "box": [("x", COLUMN), ("y", COLUMN), ("color", COLUMN), ("facet_col", COLUMN)],
    "violin": [("x", COLUMN), ("y", COLUMN), ("color", COLUMN), ("facet_col", COLUMN)],
    "histogram": [("x", COLUMN), ("y", COLUMN), ("color", COLUMN), ("facet_col", COLUMN)],
    "ecdf": [("x", COLUMN), ("y", COLUMN), ("color", COLUMN)],
    "density_heatmap": [("x", COLUMN), ("y", COLUMN), ("z", COLUMN)],
    "density_contour": [("x", COLUMN), ("y", COLUMN), ("z", COLUMN)],
    "timeline": [("x_start", COLUMN), ("x_end", COLUMN), ("y", COLUMN), ("color", COLUMN)],
    "pie": [("names", COLUMN), ("values", COLUMN)],
    "funnel_area": [("names", COLUMN), ("values", COLUMN)],
    "sunburst": [("path", COLUMNS), ("values", COLUMN), ("color", COLUMN)],
    "treemap": [("path", COLUMNS), ("values", COLUMN), ("color", COLUMN)],
    "icicle": [("path", COLUMNS), ("values", COLUMN), ("color", COLUMN)],
    "imshow": [],
    "scatter_3d": [("x", COLUMN), ("y", COLUMN), ("z", COLUMN), ("color", COLUMN), ("size", COLUMN)],
    "line_3d": [("x", COLUMN), ("y", COLUMN), ("z", COLUMN), ("color", COLUMN)],
    "scatter_matrix": [("dimensions", COLUMNS), ("color", COLUMN)],
    "parallel_coordinates": [("dimensions", COLUMNS), ("color", COLUMN)],
    "parallel_categories": [("dimensions", COLUMNS), ("color", COLUMN)],
    "scatter_map": [("lat", COLUMN), ("lon", COLUMN), ("color", COLUMN), ("size", COLUMN)],
    "line_map": [("lat", COLUMN), ("lon", COLUMN), ("color", COLUMN)],
    "density_map": [("lat", COLUMN), ("lon", COLUMN), ("z", COLUMN)],
    "scatter_geo": [("lat", COLUMN), ("lon", COLUMN), ("locations", COLUMN), ("color", COLUMN), ("size", COLUMN)],
    "line_geo": [("lat", COLUMN), ("lon", COLUMN), ("locations", COLUMN), ("color", COLUMN)],
    "choropleth": [("locations", COLUMN), ("color", COLUMN)],
    "scatter_polar": [("r", COLUMN), ("theta", COLUMN), ("color", COLUMN)],
    "line_polar": [("r", COLUMN), ("theta", COLUMN), ("color", COLUMN)],
    "bar_polar": [("r", COLUMN), ("theta", COLUMN), ("color", COLUMN)],
    "scatter_ternary": [("a", COLUMN), ("b", COLUMN), ("c", COLUMN), ("color", COLUMN)],
    "line_ternary": [("a", COLUMN), ("b", COLUMN), ("c", COLUMN), ("color", COLUMN)],
    "sankey": [("source", COLUMN), ("target", COLUMN), ("value", COLUMN)],
    "dumbbell": [("category", COLUMN), ("start", COLUMN), ("end", COLUMN)],
}
ROLE_TITLES = {
    "x": "X axis", "y": "Y axis", "z": "Z / value", "color": "Colour by", "size": "Size by", "symbol": "Symbol by",
    "facet_col": "Split into columns by", "facet_row": "Split into rows by", "animation_frame": "Animate by",
    "line_group": "Line per", "names": "Slices (names)", "values": "Values", "path": "Hierarchy (outer to inner)",
    "dimensions": "Columns to compare", "x_start": "Start date", "x_end": "End date", "lat": "Latitude", "lon": "Longitude",
    "locations": "Location", "r": "Radius", "theta": "Angle", "a": "A", "b": "B", "c": "C", "source": "Source",
    "target": "Target", "value": "Flow size", "category": "Category", "start": "Start value", "end": "End value",
}


def roles_for(chart_type: str) -> list[tuple[str, str]]:
    return ROLES.get(chart_type, [])


def chart_type_options() -> list[dict]:
    return [
        {"group": family.replace("_", " ").capitalize(), "items": [{"value": t, "label": t.replace("_", " ")} for t in types]}
        for family, types in CHART_FAMILIES.items()
    ]


def parse_colours(text: str | None) -> list[str] | None:
    """Colours separated by commas or semicolons. A comma inside brackets, as in rgb(0, 114, 178), belongs to the colour."""
    parts = [p.strip() for p in re.split(r"[,;](?![^(]*\))", text or "") if p.strip()]
    return parts or None


def colours_text(colors: list[str] | None) -> str:
    return ", ".join(colors or [])


COLOUR_MODE, SCALE_MODE = "colours", "scale"


def colour_form_state(colors: list[str] | None) -> tuple[str, list[str], str | None]:
    """(mode, colour rows, scale name) the colour pickers show for a spec's colours, exactly as the spec spells them."""
    scale = theme.named_scale(colors)
    if scale:
        return SCALE_MODE, [], scale
    return COLOUR_MODE, list(colors or []), None


def scale_options(current: str | None = None) -> list[str]:
    """Plotly's continuous scales, plus the spec's own spelling of its scale if that differs ("Blues" vs "blues")."""
    names = list(named_colorscales())
    return names + [current] if current and current not in names else names


def colours_from_form(mode: str | None, rows: list[str | None] | None, scale: str | None) -> str:
    """The pickers' state as the single colours string that apply_form takes. Blank rows are ignored; none means defaults."""
    if mode == SCALE_MODE:
        return (scale or "").strip()
    return colours_text([r.strip() for r in rows or [] if r and r.strip()])


def invalid_colours(text: str | None) -> list[str]:
    """Entries Plotly cannot draw. A single scale name is valid; so is any hex, rgb() or CSS name."""
    colours = parse_colours(text)
    if not colours or theme.named_scale(colours):
        return []
    return theme.split_valid_colours(theme.user_colours(colours))[1]


def apply_form(spec: dict, chart_type: str, title: str | None, colours: str | None, label_x: str | None,
               label_y: str | None, args_by_role: dict) -> dict:
    """Return a new spec payload from the form's values. No validation here: pipeline.rerender does that."""
    new = json.loads(json.dumps(spec))
    old_type = new.get("chart_type")
    role_names = {r for r, _ in roles_for(chart_type)}
    args = dict(new.get("args", {}))
    if chart_type != old_type:  # options of the old type may not exist on the new one
        args = {k: v for k, v in args.items() if k in role_names}
    for role in role_names:
        value = args_by_role.get(role)
        if value in (None, "", []):
            args.pop(role, None)
        else:
            args[role] = value
    new["chart_type"] = chart_type
    new["args"] = args
    new["title"] = (title or "").strip() or new.get("title") or "Chart"
    new["colors"] = parse_colours(colours)
    labels = dict(new.get("labels") or {})
    for key, text in (("x", label_x), ("y", label_y)):
        if text and text.strip():
            labels[key] = text.strip()
        else:
            labels.pop(key, None)
    new["labels"] = labels or None
    return {k: v for k, v in new.items() if v is not None}


def parse_json_spec(text: str) -> dict:
    """Parse the JSON view. Raises ValueError with a readable message."""
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as error:
        raise ValueError(f"The JSON is not valid: {error.msg} (line {error.lineno}).")
    if not isinstance(payload, dict):
        raise ValueError("The spec must be a JSON object.")
    return payload


def spec_json(spec: ChartSpec | dict) -> str:
    payload = spec.model_dump(exclude_none=True) if isinstance(spec, ChartSpec) else spec
    return json.dumps(payload, indent=2, ensure_ascii=False)

"""Pre-processing hooks run before the Plotly Express call. They only change data and args, never run code from a spec."""
import math

import pandas as pd

from chartbot.errors import RecipeError
from chartbot.geo_data import COUNTRIES, COUNTRY_CODES, US_STATE_CODES, US_STATES

CATEGORICAL_ROLES = ("color", "symbol", "facet_row", "facet_col", "line_group")
MAP_TYPES_WITH_LOCATIONS = {"choropleth", "scatter_geo", "line_geo"}
TILE_MAPS = {"scatter_map", "line_map", "density_map"}
ANIMATED_RANGE_TYPES = {"scatter", "line", "area", "bar", "scatter_3d"}
LABEL_ROLES = [
    "x", "y", "z", "color", "size", "symbol", "names", "values", "r", "theta", "lat", "lon", "locations",
    "x_start", "x_end", "a", "b", "c",
]


def _is_numeric(series: pd.Series) -> bool:
    return pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)


def cast_numeric_categories(chart_type: str, args: dict, df: pd.DataFrame) -> tuple[dict, pd.DataFrame, list[str]]:
    """Numeric columns that are really categories (year, rating, a code) become text when they colour or facet."""
    df = df.copy()
    if chart_type == "parallel_coordinates":  # its colour axis must stay numeric
        column = args.get("color")
        if column in df.columns and not _is_numeric(df[column]):
            args = {k: v for k, v in args.items() if k != "color"}
            return args, df, ["Colour was left out: a parallel coordinates chart can only colour by a number."]
        return args, df, []
    for role in CATEGORICAL_ROLES:
        column = args.get(role)
        if column not in df.columns or not _is_numeric(df[column]):
            continue
        values = df[column].dropna()
        integer_valued = bool((values == values.round()).all()) if len(values) else False
        if integer_valued and values.nunique() <= 12:
            df[column] = df[column].map(lambda v: None if pd.isna(v) else str(int(v)))
    return args, df, []


def coerce_dates(chart_type: str, args: dict, df: pd.DataFrame) -> tuple[dict, pd.DataFrame, list[str]]:
    df = df.copy()
    roles = ["x_start", "x_end"] if chart_type == "timeline" else ["x"]
    for role in roles:
        column = args.get(role)
        if column in df.columns and df[column].dtype == object:
            parsed = pd.to_datetime(df[column], errors="coerce", format="mixed")
            if parsed.notna().sum() >= 0.9 * df[column].notna().sum():
                df[column] = parsed
    if chart_type == "timeline":
        for role in ("x_start", "x_end"):
            column = args.get(role)
            if column in df.columns and not pd.api.types.is_datetime64_any_dtype(df[column]):
                df[column] = pd.to_datetime(df[column], errors="coerce")
    if chart_type in ("line", "area") and args.get("x") in df.columns:
        df = df.sort_values(args["x"])
    return args, df, []


def convert_locations(chart_type: str, args: dict, df: pd.DataFrame) -> tuple[dict, pd.DataFrame, list[str]]:
    """US state names to two-letter codes, country names to ISO-3, with the matching locationmode and scope."""
    column = args.get("locations")
    if chart_type not in MAP_TYPES_WITH_LOCATIONS or column not in df.columns:
        return args, df, []
    args = dict(args)
    notes: list[str] = []
    text = df[column].astype(str).str.strip()
    lowered = text.str.lower()
    distinct = text.drop_duplicates()
    state_hits = (distinct.str.upper().isin(US_STATE_CODES) | distinct.str.lower().isin(US_STATES)).mean()
    country_hits = (distinct.str.lower().isin(COUNTRIES) | distinct.str.upper().isin(COUNTRY_CODES)).mean()

    if args.get("locationmode") == "USA-states" or (state_hits >= 0.8 and state_hits >= country_hits):
        by_name = lowered.map(US_STATES)
        codes = by_name.where(by_name.notna(), text.where(text.str.upper().isin(US_STATE_CODES)).str.upper())
        mapper_name, mode, scope = "state", "USA-states", "usa"
    else:
        by_name = lowered.map(COUNTRIES)
        codes = by_name.where(by_name.notna(), text.where(text.str.upper().isin(COUNTRY_CODES)).str.upper())
        mapper_name, mode, scope = "country", "ISO-3", args.get("scope")
    missing = codes.isna()
    if missing.all():
        raise RecipeError(
            f"None of the values in '{column}' could be matched to {mapper_name} names or codes.",
            code="data_cannot_support",
        )
    if missing.any():
        notes.append(
            f"{int(missing.sum())} rows with unrecognised {mapper_name} values in '{column}' were left off the map."
        )
    df = df.copy()
    df[column] = codes
    df = df[~missing]
    args["locationmode"] = mode
    if scope:
        args["scope"] = scope
    return args, df, notes


def guard_log_axes(args: dict, df: pd.DataFrame) -> tuple[dict, pd.DataFrame, list[str]]:
    args = dict(args)
    notes: list[str] = []
    for flag, role in (("log_x", "x"), ("log_y", "y")):
        column = args.get(role)
        if not args.get(flag):
            continue
        if column not in df.columns or not _is_numeric(df[column]):
            args.pop(flag)
            continue
        bad = df[column] <= 0
        if bad.all():
            args.pop(flag)
            notes.append(f"'{column}' has no positive values, so a log scale was not used.")
        elif bad.any():
            df = df[~bad | df[column].isna()]
            notes.append(f"{int(bad.sum())} rows with zero or negative '{column}' were dropped for the log scale.")
    return args, df, notes


def guard_trendline(args: dict, df: pd.DataFrame) -> tuple[dict, list[str]]:
    if not args.get("trendline"):
        return args, []
    x, y = args.get("x"), args.get("y")
    if x in df.columns and y in df.columns and _is_numeric(df[x]) and _is_numeric(df[y]):
        pairs = df[[x, y]].dropna()
        if len(pairs) >= 2 and pairs[x].nunique() >= 2:
            return args, []
        args = dict(args)
        args.pop("trendline")  # a line cannot be fitted through one point (or points all at one x); say so rather than draw nothing silently
        return args, [f"A trendline needs at least two points with different {x} values, so it was left out."]
    args = dict(args)
    args.pop("trendline")
    return args, ["A trendline needs numeric x and y values, so it was left out."]


def prepare_animation(chart_type: str, args: dict, df: pd.DataFrame) -> tuple[dict, pd.DataFrame, dict]:
    """Order frames and fix axis ranges so the axes do not jump between frames."""
    frame = args.get("animation_frame")
    extra: dict = {}
    if frame not in df.columns:
        return args, df, extra
    df = df.sort_values(frame)
    if chart_type in ANIMATED_RANGE_TYPES:
        for role, key in (("x", "range_x"), ("y", "range_y")):
            column = args.get(role)
            if column in df.columns and _is_numeric(df[column]) and not args.get(f"log_{role}"):
                low, high = float(df[column].min()), float(df[column].max())
                pad = (high - low) * 0.05 or 1.0
                low = min(0.0, low) if chart_type == "bar" and role == "y" else low - pad
                extra[key] = [low, high + pad]
    color = args.get("color")
    if chart_type in ("choropleth", "density_map") and color in df.columns and _is_numeric(df[color]):
        extra["range_color"] = [float(df[color].min()), float(df[color].max())]
    return args, df, extra


def tile_map_view(args: dict, df: pd.DataFrame) -> dict:
    lat, lon = args.get("lat"), args.get("lon")
    if lat not in df.columns or lon not in df.columns or df.empty:
        return {}
    lat_min, lat_max, lon_min, lon_max = df[lat].min(), df[lat].max(), df[lon].min(), df[lon].max()
    span = max(lon_max - lon_min, (lat_max - lat_min) * 1.5, 0.01)
    zoom = max(0.5, min(14.0, math.log2(360 / span) - 0.3))
    return {"center": {"lat": float((lat_min + lat_max) / 2), "lon": float((lon_min + lon_max) / 2)}, "zoom": zoom}


def normalise_labels(args: dict, labels: dict | None, columns) -> dict:
    """Labels may be keyed by argument role ("x") or by column name. Output is keyed by column name."""
    out: dict[str, str] = {}
    labels = labels or {}
    for role in LABEL_ROLES:
        column = args.get(role)
        if column in columns:
            out[column] = labels.get(role) or labels.get(column) or _prettify(column)
    for column, text in labels.items():
        if column in columns:
            out[column] = text
    for column in args.get("dimensions") or []:
        if column in columns:
            out.setdefault(column, labels.get(column) or _prettify(column))
    return out


def _prettify(name: str) -> str:
    text = str(name).replace("_", " ").strip()
    return text[:1].upper() + text[1:] if text and text == text.lower() else text

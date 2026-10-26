"""Full-dataset profile as JSON: what the model sees instead of the data."""
import pandas as pd

from chartbot.config import config
from chartbot.geo_data import COUNTRIES, COUNTRY_CODES, LAT_NAMES, LON_NAMES, US_STATE_CODES, US_STATES
from chartbot.tracing import traced

MAX_TEXT = 60


def _kind(series: pd.Series) -> str:
    if pd.api.types.is_bool_dtype(series):
        return "boolean"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "datetime"
    if pd.api.types.is_numeric_dtype(series):
        return "numeric"
    return "text"


def _jsonable(value):
    if isinstance(value, pd.Timestamp):
        return value.isoformat()
    if hasattr(value, "item"):
        try:
            return value.item()
        except (ValueError, AttributeError):
            pass
    return value


def _clip(value) -> str:
    text = str(value)
    return text if len(text) <= MAX_TEXT else text[: MAX_TEXT - 1] + "…"


def _geo_role(name: str, series: pd.Series, kind: str, nunique: int) -> str | None:
    lowered = name.lower().strip()
    if kind == "numeric":
        if lowered in LAT_NAMES and series.dropna().between(-90, 90).all():
            return "latitude"
        if lowered in LON_NAMES and series.dropna().between(-180, 180).all():
            return "longitude"
        return None
    if kind != "text" or nunique == 0:
        return None
    values = series.dropna().astype(str).str.strip()
    sample = values.drop_duplicates().head(300)
    if sample.empty:
        return None
    lower = sample.str.lower()
    if (sample.str.upper().isin(US_STATE_CODES) | lower.isin(US_STATES)).mean() >= 0.8 and (
        sample.str.len().max() <= 20
    ):
        return "us_state"
    if (lower.isin(COUNTRIES) | sample.str.upper().isin(COUNTRY_CODES)).mean() >= 0.8:
        return "country"
    return None


def _column_profile(name: str, series: pd.Series) -> dict:
    kind = _kind(series)
    non_null = int(series.notna().sum())
    nunique = int(series.nunique(dropna=True))
    info = {
        "name": name,
        "kind": kind,
        "dtype": str(series.dtype),
        "nulls": int(len(series) - non_null),
        "unique": nunique,
    }
    if non_null and kind in ("numeric", "datetime"):
        info["min"] = _jsonable(series.min())
        info["max"] = _jsonable(series.max())
        if kind == "numeric":
            info["mean"] = round(float(series.mean()), 4)
    if non_null and nunique <= config.PROFILE_LOW_CARDINALITY and kind in ("text", "boolean", "numeric"):
        counts = series.value_counts().head(config.PROFILE_TOP_VALUES)
        info["top_values"] = [{"value": _clip(_jsonable(v)), "count": int(c)} for v, c in counts.items()]
    elif non_null and kind == "text":
        info["examples"] = [_clip(v) for v in series.dropna().drop_duplicates().head(4)]
    role = _geo_role(name, series, kind, nunique)
    if role:
        info["geo"] = role
    if kind == "datetime":
        info["is_date"] = True
    return info


@traced("profile", inputs=lambda df: {"shape": list(df.shape)}, outputs=lambda profile: {"profile": profile})
def profile_dataframe(df: pd.DataFrame) -> dict:
    limit = config.PROFILE_MAX_COLUMNS
    detailed = list(df.columns[:limit])
    omitted = [{"name": c, "kind": _kind(df[c])} for c in df.columns[limit:]]
    columns = [_column_profile(str(c), df[c]) for c in detailed]
    head = df.head(5).copy()
    for column in head.columns[limit:]:
        head = head.drop(columns=column)
    rows = [{str(k): (None if pd.isna(v) else _clip(_jsonable(v))) for k, v in row.items()} for row in head.to_dict("records")]
    profile = {
        "rows": int(len(df)),
        "columns": columns,
        "first_rows": rows,
        "geo_columns": [c["name"] for c in columns if c.get("geo")],
        "date_columns": [c["name"] for c in columns if c.get("is_date")],
    }
    if omitted:
        profile["omitted_columns"] = omitted
        profile["note"] = f"Wide file: only the first {limit} columns are profiled; the rest are listed by name and kind."
    return profile


def column_names(profile: dict) -> list[str]:
    return [c["name"] for c in profile["columns"]] + [c["name"] for c in profile.get("omitted_columns", [])]

"""Hard caps. Each cap changes the data and reports what it did, so the user is told."""
import pandas as pd

from chartbot.config import config
from chartbot.theme import OTHER_LABEL as OTHER, RANK_BY_SUM
SAMPLED_TYPES = {
    "scatter", "line", "area", "scatter_3d", "line_3d", "scatter_geo", "line_geo", "scatter_map", "line_map",
    "scatter_polar", "line_polar", "scatter_ternary", "line_ternary", "strip",
}


def _is_numeric(series: pd.Series) -> bool:
    return pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)


def _group_other(df: pd.DataFrame, category: str, value: str | None, keep: int) -> pd.DataFrame:
    """Keep the `keep` largest categories (by summed value, or row count) and relabel the rest as Other."""
    if value is not None:
        ranking = df.groupby(category, observed=True)[value].sum().sort_values(ascending=False)
    else:
        ranking = df[category].value_counts()
    top = set(ranking.head(keep).index)
    out = df.copy()
    out[category] = out[category].astype(object).where(out[category].isin(top), OTHER)
    return out


def _rank_value(chart_type: str, args: dict, df: pd.DataFrame, column: str) -> str | None:
    """The numeric column that says which categories are largest, or None to rank by row count."""
    if chart_type not in RANK_BY_SUM:
        return None
    for role in ("values", "y", "x", "r"):
        name = args.get(role)
        if name in df.columns and name != column and _is_numeric(df[name]):
            return name
    return None


def group_category(chart_type: str, args: dict, df: pd.DataFrame, column: str, keep: int) -> pd.DataFrame:
    """Colour needs: keep the `keep` largest categories of `column` and relabel the rest as Other."""
    return _group_other(df, column, _rank_value(chart_type, args, df, column), keep)


def apply_caps(chart_type: str, args: dict, df: pd.DataFrame) -> tuple[pd.DataFrame, dict, list[str]]:
    notes: list[str] = []
    args = dict(args)

    if chart_type in ("pie", "funnel_area"):
        names, values = args.get("names"), args.get("values")
        if names in df.columns:
            if df[names].nunique() > config.PIE_MAX_SLICES:
                total = df[names].nunique()
                df = _group_other(df, names, values if values in df.columns else None, config.PIE_MAX_SLICES)
                if values in df.columns:
                    df = df.groupby(names, as_index=False, observed=True)[values].sum()
                else:
                    df = df[names].value_counts().rename_axis(names).reset_index(name="count")
                    args["values"] = "count"
                notes.append(f"{total} categories grouped to the top {config.PIE_MAX_SLICES} plus Other.")
            elif values not in df.columns:
                df = df[names].value_counts().rename_axis(names).reset_index(name="count")
                args["values"] = "count"

    elif chart_type == "bar":
        x, y = args.get("x"), args.get("y")
        category = value = None
        if x in df.columns and not _is_numeric(df[x]) and not pd.api.types.is_datetime64_any_dtype(df[x]):
            category, value = x, y if y in df.columns and _is_numeric(df[y]) else None
        elif y in df.columns and not _is_numeric(df[y]) and not pd.api.types.is_datetime64_any_dtype(df[y]):
            category, value = y, x if x in df.columns and _is_numeric(df[x]) else None
        if category and df[category].nunique() > config.BAR_MAX_CATEGORIES:
            total = df[category].nunique()
            df = _group_other(df, category, value, config.BAR_MAX_CATEGORIES)
            group_cols = [category] + [
                args[k] for k in ("color", "facet_row", "facet_col", "animation_frame", "pattern_shape")
                if args.get(k) in df.columns
            ]
            if value:
                df = df.groupby(group_cols, as_index=False, observed=True)[value].sum()
            notes.append(f"{total} categories shown as the top {config.BAR_MAX_CATEGORIES} plus Other.")

    if chart_type in SAMPLED_TYPES and len(df) > config.MAX_POINTS:
        total = len(df)
        df = df.sample(config.MAX_POINTS, random_state=0)
        notes.append(f"Showing a random sample of {config.MAX_POINTS:,} of {total:,} points.")
    elif len(df) > config.MAX_RECIPE_ROWS:
        total = len(df)
        df = df.sample(config.MAX_RECIPE_ROWS, random_state=0)
        notes.append(f"Used a random sample of {config.MAX_RECIPE_ROWS:,} of {total:,} rows.")

    return df, args, notes

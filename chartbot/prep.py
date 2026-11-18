"""Declarative prep executor: filter, group_by, top_n, date_part, sort, cast_categorical."""
import pandas as pd

from chartbot.errors import EmptyResult, SpecInvalid
from chartbot.schema import PrepStep
from chartbot.tracing import frame_meta, profile_ref, traced

MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
NUMERIC_FUNCS = {"sum", "mean", "median"}
# Steps that keep every row and column of the data. When the model also asks for a transform, only these may run first: the transform is
# written against the uploaded data's profile, so a group_by or top_n before it would remove the very columns and rows it reads.
ROW_PRESERVING = {"filter", "sort", "date_part", "cast_categorical"}


def before_transform(steps: list[PrepStep]) -> list[PrepStep]:
    return [step for step in steps if step.op in ROW_PRESERVING]


def _blank(series: pd.Series) -> pd.Series:
    """Missing or empty: NaN, None, and text that is only spaces."""
    if _numeric(series) or pd.api.types.is_datetime64_any_dtype(series):
        return series.isna()
    return series.isna() | (series.astype(str).str.strip() == "")


def _numeric(series: pd.Series) -> bool:
    return pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)


def _need(df: pd.DataFrame, *columns) -> None:
    missing = [c for c in columns if c not in df.columns]
    if missing:
        raise SpecInvalid([f"Column '{c}' does not exist." for c in missing])


def _coerce(series: pd.Series, value: str):
    if _numeric(series):
        try:
            return float(str(value).replace(",", ""))
        except ValueError:
            raise SpecInvalid([f"'{value}' is not a number, but '{series.name}' is numeric."])
    if pd.api.types.is_datetime64_any_dtype(series):
        parsed = pd.to_datetime(value, errors="coerce")
        if pd.isna(parsed):
            raise SpecInvalid([f"'{value}' is not a date, but '{series.name}' holds dates."])
        return parsed
    return str(value).strip().lower()


def _filter(df: pd.DataFrame, step: PrepStep) -> pd.DataFrame:
    column, op = step.column, step.operator
    if not column or not op:
        raise SpecInvalid(["A filter step needs a column and an operator."])
    _need(df, column)
    series = df[column]
    text = not _numeric(series) and not pd.api.types.is_datetime64_any_dtype(series)
    left = series.astype(str).str.strip().str.lower() if text else series

    if op in ("in", "not_in"):
        values = step.values or ([step.value] if step.value is not None else [])
        wanted = [_coerce(series, v) for v in values]
        mask = left.isin(wanted)
        mask = ~mask if op == "not_in" else mask
    elif op == "between":
        if not step.values or len(step.values) != 2:
            raise SpecInvalid(["A 'between' filter needs two values."])
        low, high = (_coerce(series, v) for v in step.values)
        mask = left.between(low, high)
    elif op == "contains":
        if step.value is None:
            raise SpecInvalid(["A 'contains' filter needs a value."])
        mask = series.astype(str).str.lower().str.contains(str(step.value).lower(), regex=False, na=False)
    elif op in ("==", "!=") and (step.value is None or str(step.value).strip().lower() in ("", "null", "none", "nan", "n/a")):
        mask = _blank(series) if op == "==" else ~_blank(series)  # "!= (nothing)" means "not blank": leave out the missing ones
    else:
        if step.value is None:
            raise SpecInvalid([f"A '{op}' filter needs a value."])
        target = _coerce(series, step.value)
        if text and op not in ("==", "!="):
            raise SpecInvalid([f"'{op}' needs a numeric or date column, but '{column}' is text."])
        mask = {"==": left == target, "!=": left != target, ">": left > target, ">=": left >= target,
                "<": left < target, "<=": left <= target}[op]
    out = df[mask.fillna(False)]
    if out.empty:
        shown = step.values or step.value
        raise EmptyResult(f"No rows have {column} {op} {shown}.")
    return out


def _group_by(df: pd.DataFrame, step: PrepStep) -> pd.DataFrame:
    by = step.by or ([step.column] if step.column else [])
    if not by:
        raise SpecInvalid(["A group_by step needs at least one column in 'by'."])
    _need(df, *by)
    aggs = step.agg or []
    if not aggs:
        return df.groupby(by, as_index=False, observed=True, dropna=True).size().rename(columns={"size": "count"})
    named: dict[str, tuple[str, str]] = {}
    for a in aggs:
        _need(df, a.column)
        if a.func in NUMERIC_FUNCS and not _numeric(df[a.column]):
            raise SpecInvalid([f"Cannot take the {a.func} of '{a.column}', which is not numeric."])
        name = a.as_name or a.column
        if name in named or name in by:
            raise SpecInvalid([f"Two outputs are both named '{name}'."])
        named[name] = (a.column, a.func)
    return df.groupby(by, as_index=False, observed=True, dropna=True).agg(**named)


def _top_n(df: pd.DataFrame, step: PrepStep) -> pd.DataFrame:
    column = step.column
    if not column or not step.n or step.n < 1:
        raise SpecInvalid(["A top_n step needs a column and n."])
    _need(df, column)
    rank = step.rank_by
    if rank:
        _need(df, rank)
        ranking = df.groupby(column, observed=True)[rank].sum().sort_values(ascending=False)
    else:
        ranking = df[column].value_counts()
    if len(ranking) <= step.n:
        return df
    keep = set(ranking.head(step.n).index)
    out = df.copy()
    out[column] = out[column].astype(object).where(out[column].isin(keep), step.other_label or "Other")
    numeric = [c for c in out.columns if _numeric(out[c])]
    group = [c for c in out.columns if c not in numeric]
    return out.groupby(group, as_index=False, observed=True, dropna=False)[numeric].sum() if numeric else out


def _date_part(df: pd.DataFrame, step: PrepStep) -> pd.DataFrame:
    column, part = step.column, step.part
    if not column or not part:
        raise SpecInvalid(["A date_part step needs a column and a part."])
    _need(df, column)
    dates = df[column] if pd.api.types.is_datetime64_any_dtype(df[column]) else pd.to_datetime(df[column], errors="coerce", format="mixed")
    if dates.notna().sum() < 0.5 * df[column].notna().sum():
        raise SpecInvalid([f"'{column}' does not look like dates."])
    out = df.copy()
    name = step.as_name or f"{column}_{part}"
    dt = dates.dt
    if part == "month_name":
        out[name] = pd.Categorical(dt.month_name(), categories=MONTHS, ordered=True)
    elif part == "weekday_name":
        out[name] = pd.Categorical(dt.day_name(), categories=WEEKDAYS, ordered=True)
    elif part == "week":
        out[name] = dt.isocalendar().week.astype("float")
    else:
        out[name] = getattr(dt, {"weekday": "dayofweek"}.get(part, part)).astype("float")
    return out


def _sort(df: pd.DataFrame, step: PrepStep) -> pd.DataFrame:
    _need(df, step.column)
    return df.sort_values(step.column, ascending=True if step.ascending is None else step.ascending)


def _cast(df: pd.DataFrame, step: PrepStep) -> pd.DataFrame:
    columns = step.columns or ([step.column] if step.column else [])
    _need(df, *columns)
    out = df.copy()
    for column in columns:
        series = out[column]
        if _numeric(series) and (series.dropna() == series.dropna().round()).all():
            out[column] = series.map(lambda v: None if pd.isna(v) else str(int(v)))
        else:
            out[column] = series.map(lambda v: None if pd.isna(v) else str(v))
    return out


_OPS = {"filter": _filter, "group_by": _group_by, "top_n": _top_n, "date_part": _date_part, "sort": _sort, "cast_categorical": _cast}


@traced("prep", inputs=lambda df, steps: {"steps": steps, "input": frame_meta(df), "profile_ref": profile_ref()}, outputs=lambda out: {"output": out})
def run_prep(df: pd.DataFrame, steps: list[PrepStep]) -> pd.DataFrame:
    for step in steps:
        df = _OPS[step.op](df, step)
        if df.empty:
            raise EmptyResult("No rows are left after the data steps.")
    return df.reset_index(drop=True)

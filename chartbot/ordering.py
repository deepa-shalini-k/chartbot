"""Chronological order for categories that name days, months and quarters.

Plotly draws the categories of a text column in order of first appearance, so a table sorted by value or by date-of-first-row shows
Thursday before Monday, or q1_2024 before q2_2023. `category_orders` declares the order the words themselves carry. It is built here,
once, from the drawn data, so no chart type needs its own rule (eval cases area-hard-001, strip-hard-001, box-hard-001,
histogram-hard-002 and line-hard-005).
"""
import re

import pandas as pd

WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"]
QUARTER = re.compile(r"^(?:q([1-4])[\s_\-/]*(\d{4})|(\d{4})[\s_\-/]*q([1-4]))$")
ROLES = ("x", "y", "color", "facet_col", "facet_row", "animation_frame", "line_group", "names")


def _position(word: str, names: list[str]):
    word = word.strip().lower().rstrip(".")
    for index, name in enumerate(names):
        if word == name or (len(word) == 3 and name.startswith(word)):
            return index
    return None


def natural_order(values) -> list | None:
    """The distinct `values` in the order their words carry (weekdays, months, year-quarters), or None if they are not such a sequence.
    Every value has to fit: a column that merely contains the word "May" keeps Plotly's default."""
    distinct = list(dict.fromkeys(str(v) for v in values if pd.notna(v)))
    if len(distinct) < 2:
        return None
    for names in (WEEKDAYS, MONTHS):
        keys = [_position(v, names) for v in distinct]
        if all(k is not None for k in keys):
            return [v for _, v in sorted(zip(keys, distinct))]
    keys = []
    for value in distinct:
        found = QUARTER.match(value.strip().lower())
        if not found:
            return None
        q1, y1, y2, q2 = found.groups()
        keys.append((int(y1 or y2), int(q1 or q2)))
    return [v for _, v in sorted(zip(keys, distinct))]


def category_orders(args: dict, df: pd.DataFrame) -> dict:
    """{column: [categories in order]} for every column used by a role that is an ordered category or a weekday/month/quarter sequence."""
    orders: dict = {}
    for role in ROLES:
        column = args.get(role)
        if not isinstance(column, str) or column not in df.columns or column in orders:
            continue
        series = df[column]
        if isinstance(series.dtype, pd.CategoricalDtype) and series.cat.ordered:
            present = set(series.dropna().astype(str))
            order = [str(c) for c in series.cat.categories if str(c) in present]
        elif pd.api.types.is_numeric_dtype(series) or pd.api.types.is_datetime64_any_dtype(series):
            continue
        else:
            order = natural_order(series.dropna().unique())
        if order:
            orders[column] = order
    return orders

"""Pydantic models: the chart spec, prep steps and the model's response envelope."""
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

CARTESIAN = [
    "scatter", "line", "area", "bar", "funnel", "strip", "box", "violin",
    "histogram", "ecdf", "density_heatmap", "density_contour",
]
CHART_FAMILIES: dict[str, list[str]] = {
    "cartesian": CARTESIAN,
    "timeline": ["timeline"],
    "part_of_whole": ["pie", "funnel_area"],
    "hierarchical": ["sunburst", "treemap", "icicle"],
    "matrix": ["imshow"],
    "3d": ["scatter_3d", "line_3d"],
    "multidimensional": ["scatter_matrix", "parallel_coordinates", "parallel_categories"],
    "tile_maps": ["scatter_map", "line_map", "density_map"],
    "outline_maps": ["scatter_geo", "line_geo", "choropleth"],
    "polar": ["scatter_polar", "line_polar", "bar_polar"],
    "ternary": ["scatter_ternary", "line_ternary"],
    "hand_written": ["sankey", "dumbbell"],
}
CHART_TYPES: list[str] = [c for family in CHART_FAMILIES.values() for c in family]
ChartType = Literal[tuple(CHART_TYPES)]  # type: ignore[valid-type]

REASON_CODES = [
    "off_topic", "unsupported_chart", "unsupported_capability", "data_cannot_support",
    "underspecified", "ambiguous_column", "needs_external_data", "empty_result",
]
ReasonCode = Literal[tuple(REASON_CODES)]  # type: ignore[valid-type]


class Args(BaseModel):
    """The curated argument vocabulary. Unset fields are None and never reach the recipe."""
    model_config = ConfigDict(extra="forbid")

    x: Optional[str] = None
    y: Optional[str] = None
    z: Optional[str] = None
    color: Optional[str] = None
    size: Optional[str] = None
    symbol: Optional[str] = None
    facet_row: Optional[str] = None
    facet_col: Optional[str] = None
    animation_frame: Optional[str] = None
    hover_name: Optional[str] = None
    text: Optional[str] = None
    line_group: Optional[str] = None
    barmode: Optional[Literal["relative", "group", "overlay", "stack"]] = None
    orientation: Optional[Literal["v", "h"]] = None
    trendline: Optional[Literal["ols", "lowess", "rolling", "expanding", "ewm"]] = None
    log_x: Optional[bool] = None
    log_y: Optional[bool] = None
    nbins: Optional[int] = None
    histfunc: Optional[Literal["count", "sum", "avg", "min", "max"]] = None
    marginal_x: Optional[Literal["rug", "box", "violin", "histogram"]] = None
    marginal_y: Optional[Literal["rug", "box", "violin", "histogram"]] = None
    # part of whole and hierarchical
    names: Optional[str] = None
    values: Optional[str] = None
    path: Optional[list[str]] = None
    # multidimensional
    dimensions: Optional[list[str]] = None
    # timeline
    x_start: Optional[str] = None
    x_end: Optional[str] = None
    # maps
    lat: Optional[str] = None
    lon: Optional[str] = None
    locations: Optional[str] = None
    locationmode: Optional[Literal["USA-states", "ISO-3", "country names"]] = None
    scope: Optional[Literal["world", "usa", "europe", "asia", "africa", "north america", "south america"]] = None
    # polar and ternary
    r: Optional[str] = None
    theta: Optional[str] = None
    a: Optional[str] = None
    b: Optional[str] = None
    c: Optional[str] = None
    # sankey
    source: Optional[str] = None
    target: Optional[str] = None
    value: Optional[str] = None
    # dumbbell
    category: Optional[str] = None
    start: Optional[str] = None
    end: Optional[str] = None
    start_label: Optional[str] = None
    end_label: Optional[str] = None


COLUMN_ARGS = [
    "x", "y", "z", "color", "size", "symbol", "facet_row", "facet_col", "animation_frame", "hover_name",
    "text", "line_group", "names", "values", "x_start", "x_end", "lat", "lon", "locations", "r", "theta",
    "a", "b", "c", "source", "target", "value", "category", "start", "end",
]
COLUMN_LIST_ARGS = ["path", "dimensions"]


class Labels(BaseModel):
    """Display labels keyed by argument role (x, y, ...). Structured output cannot carry open-ended dicts."""
    model_config = ConfigDict(extra="forbid")

    x: Optional[str] = None
    y: Optional[str] = None
    z: Optional[str] = None
    color: Optional[str] = None
    size: Optional[str] = None
    names: Optional[str] = None
    values: Optional[str] = None
    r: Optional[str] = None
    theta: Optional[str] = None

    def as_dict(self) -> dict[str, str]:
        return {k: v for k, v in self.model_dump().items() if v}


class AggSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    column: str
    func: Literal["sum", "mean", "median", "min", "max", "count", "nunique"]
    as_name: Optional[str] = None


class PrepStep(BaseModel):
    """One declarative data step. Which fields apply depends on `op`."""
    model_config = ConfigDict(extra="forbid")

    op: Literal["filter", "group_by", "top_n", "date_part", "sort", "cast_categorical"]
    column: Optional[str] = None
    columns: Optional[list[str]] = None
    # filter
    operator: Optional[Literal["==", "!=", ">", ">=", "<", "<=", "in", "not_in", "contains", "between"]] = None
    value: Optional[str] = None
    values: Optional[list[str]] = None
    # group_by
    by: Optional[list[str]] = None
    agg: Optional[list[AggSpec]] = None
    # top_n: keep n largest groups of `column` ranked by sum of `rank_by`, group the rest as `other_label`
    rank_by: Optional[str] = None
    n: Optional[int] = None
    other_label: Optional[str] = None
    # date_part
    part: Optional[Literal["year", "quarter", "month", "month_name", "week", "weekday", "weekday_name", "day", "hour"]] = None
    as_name: Optional[str] = None
    # sort
    ascending: Optional[bool] = None


class ChartSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    chart_type: ChartType
    title: str
    args: Args = Field(default_factory=Args)
    labels: Optional[Labels] = None
    colors: Optional[list[str]] = None
    prep: list[PrepStep] = Field(default_factory=list)

    def label_dict(self) -> dict[str, str]:
        return self.labels.as_dict() if self.labels else {}

    def clean_args(self) -> dict:
        return {k: v for k, v in self.args.model_dump().items() if v is not None}


class Suggestion(BaseModel):
    model_config = ConfigDict(extra="forbid")
    label: str
    prompt: str


class ModelResponse(BaseModel):
    """What the model returns. `error` is never model output: our code raises it."""
    model_config = ConfigDict(extra="forbid")

    outcome: Literal["plot", "plot_adjusted", "decline"]
    headline: Optional[str] = None
    adjustments: list[str] = Field(default_factory=list)
    needs_transform: bool = False
    transform_description: Optional[str] = None
    spec: Optional[ChartSpec] = None
    reason: Optional[ReasonCode] = None
    detail: Optional[str] = None
    suggestions: list[Suggestion] = Field(default_factory=list)


# ---------------------------------------------------------------------------------------------------------
# Wire format. The API compiles the response schema into a grammar and rejects or stalls on more than about a dozen
# optional fields, so the ~50 spec arguments cannot be optional properties. Arguments, labels and prep steps travel as
# compact strings ("name=value") that Python parses and validates against the rich types above. The outcome is a union,
# and optional fields are simply left out when unused.
# ---------------------------------------------------------------------------------------------------------
import re as _re
import typing as _t
from typing import Union

STEP_SEPARATOR = ";"  # between the fields of a prep step; a literal one inside a value is written \;
_AGG = _re.compile(r"^\s*(\w+)\s*\(\s*(.*?)\s*\)(?:\s+as\s+(.+?))?\s*$")


class WireSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    chart_type: ChartType
    title: str
    args: list[str]
    prep: Optional[list[str]] = None
    labels: Optional[list[str]] = None
    colors: Optional[list[str]] = None


class WirePlot(BaseModel):
    model_config = ConfigDict(extra="forbid")
    outcome: Literal["plot", "plot_adjusted"]
    spec: WireSpec
    headline: Optional[str] = None
    adjustments: Optional[list[str]] = None
    needs_transform: Optional[bool] = None
    transform_description: Optional[str] = None


class WireDecline(BaseModel):
    model_config = ConfigDict(extra="forbid")
    outcome: Literal["decline"]
    reason: ReasonCode
    detail: str
    suggestions: list[Suggestion]


class WireResponse(BaseModel):
    """What the model returns: {"result": <plot or decline>}. The wrapper keeps the schema's root an object."""
    model_config = ConfigDict(extra="forbid")
    result: Union[WirePlot, WireDecline]


class ResponseViolation(ValueError):
    """The model's reply parsed, but breaks a rule the schema cannot express. The message names the rule for the retry."""


def _split_pair(text: str, what: str) -> tuple[str, str]:
    if "=" not in text:
        raise ResponseViolation(f"{what} {text!r} is not written as name=value")
    name, value = text.split("=", 1)
    return name.strip(), value.strip()


def _typed(model: type[BaseModel], name: str, raw: str):
    """Convert the text after `=` to the type the rich model field expects."""
    annotation = model.model_fields[name].annotation
    flat = [a for a in _t.get_args(annotation) if a is not type(None)] or [annotation]
    base = flat[0]
    if base is bool:
        return raw.lower() in ("true", "1", "yes")
    if base is int:
        return int(float(raw))
    return raw


def _is_list(model: type[BaseModel], name: str) -> bool:
    flat = [a for a in _t.get_args(model.model_fields[name].annotation) if a is not type(None)]
    return bool(flat) and _t.get_origin(flat[0]) is list


def _collect(model: type[BaseModel], pairs: list[tuple[str, str]], what: str) -> dict:
    """name=value pairs to a dict for `model`. List fields repeat the name once per item."""
    data: dict = {}
    for name, raw in pairs:
        if name not in model.model_fields:
            raise ResponseViolation(f"{what} {name!r} is not a known name")
        if raw == "":
            continue
        if _is_list(model, name):
            data.setdefault(name, []).append(raw)
        elif name in data:
            raise ResponseViolation(f"{what} {name!r} is given twice")
        else:
            data[name] = _typed(model, name, raw)
    return data


def _split_step(text: str) -> list[str]:
    parts = _re.split("(?<!\\\\)" + _re.escape(STEP_SEPARATOR), text)
    return [part.replace("\\" + STEP_SEPARATOR, STEP_SEPARATOR).strip() for part in parts if part.strip()]


def prep_from_wire(text: str) -> PrepStep:
    """One prep step string such as "group_by; by=Region; agg=sum(Sales) as total"."""
    parts = _split_step(text)
    if not parts:
        raise ResponseViolation("a prep step is empty")
    pairs, aggs = [], []
    for part in parts[1:]:
        name, raw = _split_pair(part, "prep field")
        if name == "agg":
            found = _AGG.match(raw)
            if not found:
                raise ResponseViolation(f"prep agg {raw!r} is not written as func(column) or func(column) as name")
            func, column, as_name = found.groups()
            aggs.append({"column": column, "func": func, **({"as_name": as_name} if as_name else {})})
        else:
            # "operator==" splits at its first "=", so a model that writes it means the equality operator
            pairs.append((name, "==" if name == "operator" and raw == "=" else raw))
    data = _collect(PrepStep, pairs, "prep field")
    if aggs:
        data["agg"] = aggs
    return PrepStep(op=parts[0], **data)


# Plotly Express options the model sometimes writes into `args`. They are not part of the spec vocabulary: the cosmetic ones are dropped
# (the app styles every chart itself), and colour scales or sequences go where the prompt says colours belong, `colors`. Before this,
# any of them failed the whole reply, and a second reply made the same slip (imshow-cvd-002: text_auto, then color_continuous_scale).
DROPPED_ARGS = {"text_auto", "line_close", "color_continuous_midpoint", "range_color", "template"}
COLOUR_ARGS = {"color_continuous_scale", "color_discrete_sequence"}


def spec_from_wire(wire: WireSpec) -> ChartSpec:
    pairs, moved = [], []
    for text in wire.args:
        name, value = _split_pair(text, "argument")
        if name in DROPPED_ARGS:
            continue
        if name in COLOUR_ARGS:
            moved += [c.strip() for c in value.split(",") if c.strip()]
            continue
        pairs.append((name, value))
    args = _collect(Args, pairs, "argument")
    # Labels are cosmetic and only some roles can carry one (a Sankey's "value" cannot), so an unknown role is dropped, not fatal
    label_pairs = [p for p in (_split_pair(l, "label") for l in wire.labels or []) if p[0] in Labels.model_fields]
    labels = _collect(Labels, label_pairs, "label")
    colors = [c.strip() for c in wire.colors or [] if c.strip()] or moved
    return ChartSpec(
        chart_type=wire.chart_type,
        title=wire.title,
        args=Args(**args),
        labels=Labels(**labels) if labels else None,
        colors=colors or None,
        prep=[prep_from_wire(step) for step in wire.prep or []],
    )


def response_from_wire(wire: WireResponse) -> ModelResponse:
    """Fill every default the wire format leaves out. Raises ValueError (ResponseViolation) on text it cannot read."""
    result = wire.result
    if isinstance(result, WireDecline):
        return ModelResponse(
            outcome="decline", reason=result.reason, detail=result.detail.strip() or None, suggestions=result.suggestions,
        )
    return ModelResponse(
        outcome=result.outcome,
        headline=(result.headline or "").strip() or None,
        adjustments=[a for a in result.adjustments or [] if a.strip()],
        needs_transform=bool(result.needs_transform),
        transform_description=(result.transform_description or "").strip() or None,
        spec=spec_from_wire(result.spec),
    )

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
# Wire format. Strict structured output limits optional and nullable fields, so the model returns a compact
# list-of-items form with no optionals or unions, and Python converts it to the rich types above.
# ---------------------------------------------------------------------------------------------------------
import typing as _t

ARG_NAMES = list(Args.model_fields)
PREP_PARAM_NAMES = [
    "column", "columns", "operator", "value", "values", "by", "rank_by", "n", "other_label",
    "part", "as_name", "ascending",
]
LABEL_ROLES = list(Labels.model_fields)
ArgName = Literal[tuple(ARG_NAMES)]  # type: ignore[valid-type]
PrepParamName = Literal[tuple(PREP_PARAM_NAMES)]  # type: ignore[valid-type]
LabelRole = Literal[tuple(LABEL_ROLES)]  # type: ignore[valid-type]
ReasonOrNone = Literal[tuple(REASON_CODES + ["none"])]  # type: ignore[valid-type]


class WireItem(BaseModel):
    """One named argument. Scalars go in `value` (booleans and numbers as text), lists in `values`."""
    model_config = ConfigDict(extra="forbid")
    name: ArgName
    value: str
    values: list[str]


class WirePrepParam(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: PrepParamName
    value: str
    values: list[str]


class WireAgg(BaseModel):
    model_config = ConfigDict(extra="forbid")
    column: str
    func: Literal["sum", "mean", "median", "min", "max", "count", "nunique"]
    as_name: str


class WirePrep(BaseModel):
    model_config = ConfigDict(extra="forbid")
    op: Literal["filter", "group_by", "top_n", "date_part", "sort", "cast_categorical"]
    params: list[WirePrepParam]
    agg: list[WireAgg]


class WireLabel(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: LabelRole
    text: str


class WireSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    chart_type: ChartType
    title: str
    args: list[WireItem]
    labels: list[WireLabel]
    colors: list[str]
    prep: list[WirePrep]


class WireResponse(BaseModel):
    """What the model returns. Empty strings, empty lists and "none" mean "not set"."""
    model_config = ConfigDict(extra="forbid")
    outcome: Literal["plot", "plot_adjusted", "decline"]
    headline: str
    adjustments: list[str]
    needs_transform: bool
    transform_description: str
    spec: Optional[WireSpec]
    reason: ReasonOrNone
    detail: str
    suggestions: list[Suggestion]


def _typed(model: type[BaseModel], name: str, value: str, values: list[str]):
    """Convert a wire item to the typed value the rich model field expects."""
    annotation = model.model_fields[name].annotation
    flat = [a for a in _t.get_args(annotation) if a is not type(None)] or [annotation]
    base = flat[0]
    if _t.get_origin(base) is list:
        return list(values) if values else ([value] if value else [])
    if base is bool:
        return value.strip().lower() in ("true", "1", "yes")
    if base is int:
        return int(float(value))
    return value


def spec_from_wire(wire: WireSpec) -> ChartSpec:
    args: dict = {}
    for item in wire.args:
        if item.value == "" and not item.values:
            continue
        args[item.name] = _typed(Args, item.name, item.value, item.values)
    prep = []
    for step in wire.prep:
        data: dict = {"op": step.op}
        for p in step.params:
            if p.value == "" and not p.values:
                continue
            data[p.name] = _typed(PrepStep, p.name, p.value, p.values)
        if step.agg:
            data["agg"] = [
                {"column": a.column, "func": a.func, **({"as_name": a.as_name} if a.as_name else {})} for a in step.agg
            ]
        prep.append(PrepStep(**data))
    labels = {l.role: l.text for l in wire.labels if l.text}
    return ChartSpec(
        chart_type=wire.chart_type,
        title=wire.title,
        args=Args(**args),
        labels=Labels(**labels) if labels else None,
        colors=list(wire.colors) or None,
        prep=prep,
    )


def response_from_wire(wire: WireResponse) -> ModelResponse:
    return ModelResponse(
        outcome=wire.outcome,
        headline=wire.headline or None,
        adjustments=[a for a in wire.adjustments if a.strip()],
        needs_transform=wire.needs_transform,
        transform_description=wire.transform_description or None,
        spec=spec_from_wire(wire.spec) if wire.spec is not None else None,
        reason=None if wire.reason == "none" else wire.reason,
        detail=wire.detail or None,
        suggestions=wire.suggestions,
    )

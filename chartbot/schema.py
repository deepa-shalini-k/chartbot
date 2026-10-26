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
    labels: Optional[dict[str, str]] = None
    colors: Optional[list[str]] = None
    prep: list[PrepStep] = Field(default_factory=list)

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

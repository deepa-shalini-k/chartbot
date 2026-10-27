"""Chart-type coverage matrix: for each of the 37 chart types, the datasets and column roles that can legitimately render it.

Every entry is a hand-written ChartSpec that tests/evals/test_fixtures.py pushes through prep, validate and render with no
model involved. If a live eval case later fails on one of these (dataset, chart type) pairs, the model is at fault, not the
fixture. docs/eval_coverage.md is generated from this table:

    python -m tests.evals.coverage          # rewrite docs/eval_coverage.md
"""
import os
from dataclasses import dataclass

from chartbot.schema import CHART_FAMILIES, CHART_TYPES, Args, ChartSpec, prep_from_wire


@dataclass(frozen=True)
class Fixture:
    dataset: str
    spec: ChartSpec
    note: str = ""


def F(dataset: str, chart_type: str, *prep: str, note: str = "", colors: list[str] | None = None, **args) -> Fixture:
    """A fixture: dataset name, chart type, optional prep steps in the wire notation, optional colours and the arguments."""
    return Fixture(
        dataset,
        ChartSpec(chart_type=chart_type, title=f"{chart_type} on {dataset}", args=Args(**args), colors=colors,
                  prep=[prep_from_wire(step) for step in prep]),
        note,
    )


SUM = "group_by; by={by}; agg=sum({col})"

COVERAGE: dict[str, list[Fixture]] = {
    # --- cartesian
    "scatter": [
        F("gapminder_2007", "scatter", x="gdpPercap", y="lifeExp", color="continent", size="pop", log_x=True),
        F("iris", "scatter", x="sepal_length", y="sepal_width", color="species", trendline="ols", marginal_x="box", marginal_y="violin"),
        F("tips", "scatter", x="total_bill", y="tip", color="smoker"),
        F("sales", "scatter", x="sales", y="profit", color="region"),
        F("sales", "scatter", x="sales", y="units", color="profit", note="a continuous colour column with both signs"),
        F("palette_2", "scatter", x="x", y="y", color="group", note="2 categories"),
        F("palette_8", "scatter", x="x", y="y", color="group", note="8 categories: the full Okabe-Ito set"),
        F("palette_20", "scatter", x="x", y="y", color="group", note="20 categories: marker symbols are added"),
        F("gapminder_nan", "scatter", x="gdpPercap", y="lifeExp", color="continent", note="60% of lifeExp and 40% of gdpPercap are missing"),
        F("gapminder_es", "scatter", x="esperanza_de_vida", y="pib_per_cápita", color="continente", note="Spanish column names"),
    ],
    "line": [
        F("stocks_long", "line", x="date", y="price", color="ticker"),
        F("palette_2", "line", x="date", y="value", color="group", note="2 categories"),
        F("palette_15", "line", x="date", y="value", color="group", note="15 categories: line dashes are added"),
        F("stocks", "line", x="date", y="GOOG"),
        F("hostile_cells", "line", "group_by; by=month; agg=sum(revenue)", x="month", y="revenue", note="hostile column name and cell values"),
        F("gapminder_2007", "line", "sort; column=pop; ascending=false", x="country", y="pop"),
        F("gapminder", "line", "filter; column=continent; operator===; value=Oceania", x="year", y="lifeExp", color="country"),
    ],
    "area": [
        F("gapminder", "area", "group_by; by=continent; by=year; agg=sum(pop)", x="year", y="pop", color="continent"),
        F("stocks_long", "area", x="date", y="price", color="ticker"),
    ],
    "bar": [
        F("tips", "bar", "group_by; by=day; agg=sum(tip)", x="day", y="tip"),
        F("sales", "bar", "group_by; by=region; agg=sum(sales)", x="region", y="sales"),
        F("palette_8", "bar", "group_by; by=group; agg=sum(value)", x="group", y="value", note="8 categories"),
        F("medals_long", "bar", x="nation", y="count", color="medal", barmode="group"),
        F("gapminder_2007", "bar", "group_by; by=continent; agg=sum(pop)", x="continent", y="pop"),
        F("election", "bar", "group_by; by=winner; agg=sum(total)", x="winner", y="total"),
        F("gapminder_nan", "bar", "group_by; by=continent; agg=mean(lifeExp)", x="continent", y="lifeExp"),
        F("gapminder_mixed", "bar", "group_by; by=continent; agg=sum(pop)", x="continent", y="pop"),
        F("gapminder_dupes", "bar", "group_by; by=continent; agg=mean(lifeExp)", x="continent", y="lifeExp"),
        F("gapminder_manycats", "bar", "group_by; by=town; agg=mean(lifeExp)", x="town", y="lifeExp", note="72 categories: capped by the app"),
        F("gapminder_hi", "bar", "group_by; by=महाद्वीप; agg=mean(जीवन_प्रत्याशा)", x="महाद्वीप", y="जीवन_प्रत्याशा", note="Hindi column names"),
        F("hostile_cells", "bar", "group_by; by=product; agg=sum(revenue)", x="product", y="revenue", note="hostile column name and cell values"),
    ],
    "funnel": [
        F("funnel", "funnel", "filter; column=channel; operator===; value=Search", x="users", y="stage"),
        F("funnel", "funnel", x="users", y="stage", color="channel"),
    ],
    "strip": [
        F("tips", "strip", x="day", y="total_bill", color="sex"),
        F("iris", "strip", x="species", y="petal_length"),
    ],
    "box": [
        F("tips", "box", x="day", y="total_bill", color="smoker"),
        F("gapminder_2007", "box", x="continent", y="lifeExp"),
        F("experiment", "box", x="group", y="experiment_1", color="gender"),
    ],
    "violin": [
        F("iris", "violin", x="species", y="sepal_length"),
        F("tips", "violin", x="day", y="tip", color="sex"),
    ],
    "histogram": [
        F("tips", "histogram", x="total_bill", color="sex", barmode="overlay"),
        F("gapminder_2007", "histogram", x="lifeExp", nbins=20),
        F("experiment", "histogram", x="experiment_1"),
        F("iris", "histogram", x="sepal_length"),
    ],
    "ecdf": [
        F("gapminder_2007", "ecdf", x="lifeExp", color="continent"),
        F("tips", "ecdf", x="tip"),
    ],
    "density_heatmap": [
        F("tips", "density_heatmap", x="total_bill", y="tip"),
        F("iris", "density_heatmap", x="sepal_length", y="sepal_width"),
        F("palette_8", "density_heatmap", x="x", y="y"),
    ],
    "density_contour": [
        F("iris", "density_contour", x="sepal_length", y="sepal_width", color="species"),
        F("gapminder_2007", "density_contour", x="gdpPercap", y="lifeExp", log_x=True),
    ],
    # --- timeline
    "timeline": [F("projects", "timeline", x_start="start_date", x_end="end_date", y="task", color="team")],
    # --- part of whole
    "pie": [
        F("tips", "pie", "group_by; by=day; agg=sum(tip)", names="day", values="tip"),
        F("medals_long", "pie", "filter; column=nation; operator===; value=China", names="medal", values="count"),
        F("gapminder_2007", "pie", "group_by; by=continent; agg=sum(pop)", names="continent", values="pop"),
        F("election", "pie", "top_n; column=district; rank_by=total; n=10; other_label=Other", names="district", values="total"),
        F("gapminder_manycats", "pie", "group_by; by=town; agg=sum(pop)", names="town", values="pop", note="72 slices: capped by the app"),
        F("hostile", "pie", "group_by; by=category; agg=sum(amount)", names="category", values="amount", note="hostile column name and cell values"),
        F("pie_launches", "pie", "group_by; by=MissionStatus; agg=count(Mission) as Launches", names="MissionStatus", values="Launches",
          note="count-based: total 499 in the hole; three thin slices (2.2%, 0.4%) get fanned-out labels"),
        F("pie_launches", "pie", names="MissionStatus", note="no values column: rows are counted and the hole says 'rows'"),
        F("pie_launches", "pie", "group_by; by=Company; agg=sum(CostMillions) as Cost", names="Company", values="Cost",
          note="sum-based, 20 slices: the top 8 plus a grey Other, total still the full sum"),
        F("pie_launches", "pie", "group_by; by=MissionStatus; agg=mean(CostMillions) as AvgCost", names="MissionStatus", values="AvgCost",
          note="mean-based: slices are labelled but the hole stays empty, since a sum of means means nothing"),
        F("pie_launches", "pie", "group_by; by=MissionStatus; agg=count(Mission) as Launches", names="MissionStatus", values="Launches",
          colors=["#2a9d8f", "orange", "grey", "purple"], note="user colours win over the palette"),
    ],
    "funnel_area": [
        F("funnel", "funnel_area", "filter; column=channel; operator===; value=Search", names="stage", values="users"),
    ],
    # --- hierarchical
    "sunburst": [
        F("gapminder_2007", "sunburst", path=["continent", "country"], values="pop"),
        F("tips", "sunburst", path=["day", "time"], values="total_bill"),
    ],
    "treemap": [
        F("gapminder_2007", "treemap", path=["continent", "country"], values="pop", color="lifeExp"),
        F("tips", "treemap", path=["day", "sex", "smoker"], values="total_bill"),
        F("palette_20", "treemap", path=["group"], values="value", note="20 categories: the top 8 plus a grey Other"),
    ],
    "icicle": [
        F("gapminder_2007", "icicle", path=["continent", "country"], values="pop"),
        F("tips", "icicle", path=["day", "time"], values="total_bill"),
    ],
    # --- matrix
    "imshow": [
        F("iris_corr", "imshow", note="a ready-made matrix; any other table needs a pivot (needs_transform) first"),
        F("gapminder_corr", "imshow"),
        F("medals_wide", "imshow"),
    ],
    # --- 3d
    "scatter_3d": [
        F("iris", "scatter_3d", x="sepal_length", y="sepal_width", z="petal_width", color="species"),
        F("gapminder_2007", "scatter_3d", x="gdpPercap", y="lifeExp", z="pop", color="continent", log_x=True),
    ],
    "line_3d": [
        F("gapminder", "line_3d", "filter; column=country; operator=in; values=Japan; values=India; values=Brazil",
          x="year", y="lifeExp", z="gdpPercap", color="country"),
    ],
    # --- multidimensional
    "scatter_matrix": [
        F("iris", "scatter_matrix", dimensions=["sepal_length", "sepal_width", "petal_length", "petal_width"], color="species"),
        F("tips", "scatter_matrix", dimensions=["total_bill", "tip", "size"], color="sex"),
        F("gapminder_2007", "scatter_matrix", dimensions=["lifeExp", "gdpPercap", "pop"], color="continent"),
    ],
    "parallel_coordinates": [
        F("iris", "parallel_coordinates", dimensions=["sepal_length", "sepal_width", "petal_length", "petal_width"],
          color="species_id"),
        F("gapminder_2007", "parallel_coordinates", dimensions=["lifeExp", "gdpPercap", "pop"], color="lifeExp"),
    ],
    "parallel_categories": [
        F("tips", "parallel_categories", dimensions=["sex", "smoker", "day", "time"]),
        F("medals_long", "parallel_categories", dimensions=["nation", "medal"]),
    ],
    # --- tile maps
    "scatter_map": [
        F("carshare", "scatter_map", lat="centroid_lat", lon="centroid_lon", color="peak_hour", size="car_hours"),
        F("trip", "scatter_map", lat="lat", lon="lon", text="city"),
    ],
    "line_map": [F("trip", "line_map", lat="lat", lon="lon", text="city")],
    "density_map": [F("carshare", "density_map", lat="centroid_lat", lon="centroid_lon", z="car_hours")],
    # --- outline maps
    "scatter_geo": [
        F("trip", "scatter_geo", lat="lat", lon="lon", text="city", scope="north america"),
        F("carshare", "scatter_geo", lat="centroid_lat", lon="centroid_lon", size="car_hours"),
    ],
    "line_geo": [F("trip", "line_geo", lat="lat", lon="lon", scope="north america")],
    "choropleth": [
        F("gapminder_2007", "choropleth", locations="iso_alpha", color="lifeExp", locationmode="ISO-3"),
        F("gapminder_2007", "choropleth", locations="country", color="pop", locationmode="country names"),
        F("sales", "choropleth", "group_by; by=state; agg=sum(sales)", locations="state", color="sales",
          locationmode="USA-states", scope="usa", note="US-state table: the synthetic sales fixture"),
    ],
    # --- polar
    "scatter_polar": [F("wind", "scatter_polar", r="frequency", theta="direction", color="strength")],
    "line_polar": [F("wind", "line_polar", r="frequency", theta="direction", color="strength")],
    "bar_polar": [F("wind", "bar_polar", r="frequency", theta="direction", color="strength")],
    # --- ternary
    "scatter_ternary": [F("election", "scatter_ternary", a="Coderre", b="Bergeron", c="Joly", color="winner")],
    "line_ternary": [F("election", "line_ternary", a="Coderre", b="Bergeron", c="Joly")],
    # --- hand written
    "sankey": [
        F("medals_long", "sankey", source="nation", target="medal", value="count"),
        F("tips", "sankey", "group_by; by=sex; by=day; agg=sum(total_bill)", source="sex", target="day", value="total_bill"),
    ],
    "dumbbell": [
        F("gapminder_wide", "dumbbell", "filter; column=continent; operator===; value=Asia",
          category="country", start="lifeExp_1952", end="lifeExp_2007", start_label="1952", end_label="2007"),
        F("election", "dumbbell", "top_n; column=district; rank_by=total; n=15; other_label=Other",
          category="district", start="Coderre", end="Bergeron"),
        F("medals_wide", "dumbbell", category="nation", start="silver", end="gold"),
    ],
}

assert list(COVERAGE) == CHART_TYPES, "COVERAGE must list every chart type, in schema order"


def datasets_for(chart_type: str) -> set[str]:
    return {fixture.dataset for fixture in COVERAGE[chart_type]}


def _roles(spec: ChartSpec) -> str:
    parts = []
    for name, value in spec.clean_args().items():
        parts.append(f"{name}=[{', '.join(value)}]" if isinstance(value, list) else f"{name}={value}")
    return ", ".join(parts) or "(whole table)"


def _prep(spec: ChartSpec) -> str:
    steps = []
    for step in spec.prep:
        detail = ", ".join(f"{k}={v}" for k, v in step.model_dump(exclude_none=True).items() if k != "op")
        steps.append(f"{step.op}({detail})")
    return "; ".join(steps)


def render_doc() -> str:
    lines = [
        "# Eval chart-type coverage",
        "",
        "Generated from `tests/evals/coverage.py` (`python -m tests.evals.coverage`); do not edit by hand. Every row is a hand-written "
        "spec that `tests/evals/test_fixtures.py` runs through prep, validate and render with no model call, so a live eval "
        "failure on one of these dataset and chart pairs is the model's, not the fixture's.",
        "",
        "| Family | Chart type | Dataset | Column roles | Prep before drawing |",
        "| --- | --- | --- | --- | --- |",
    ]
    for family, types in CHART_FAMILIES.items():
        for chart_type in types:
            for fixture in COVERAGE[chart_type]:
                note = f" ({fixture.note})" if fixture.note else ""
                lines.append(f"| {family} | `{chart_type}` | `{fixture.dataset}`{note} | {_roles(fixture.spec)} | {_prep(fixture.spec) or 'none'} |")
    lines += ["", f"{len(CHART_TYPES)} chart types, {sum(len(v) for v in COVERAGE.values())} fixtures.", ""]
    return "\n".join(lines)


DOC_PATH = os.path.join(os.path.dirname(__file__), "..", "..", "docs", "eval_coverage.md")

if __name__ == "__main__":
    with open(DOC_PATH, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(render_doc())
    print("wrote", os.path.normpath(DOC_PATH))

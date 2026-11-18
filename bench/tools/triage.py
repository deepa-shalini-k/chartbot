"""Assign every FAIL of an eval run to exactly one cluster and write bench/reports/triage-<date>.md.

    python -m bench.tools.triage 20261029T170017Z [--attempts bench/eval_runs/<RUN>/traces/cases.json] [--spans bench/eval_runs/<RUN>/traces/spans]

Offline: reads results.csv and results_extended.csv of the run (no model calls). HOLDOUT POLICY (bench/HOLDOUT_POLICY.md): holdout
rows are dropped before any clustering or example is built, so no holdout failure detail is read or shown. Only the number of
holdout failures is reported.

`--attempts` (cases.json from bench/tools/trace_cases.py) adds, for each example, the final chart spec, headline, notes, figure summary
and the validator / exception message of a fresh traced attempt; `--spans` adds the classify output, the transform code and the
validator span. The baseline run keeps none of these (run_eval turns tracing off), so examples are re-run live to get them.

Cluster ids: G* grader or case bug, B* app bug, P* policy decision (see the task brief). The rules below are ordered; the first match
wins. DECISIONS pins the cases a regex cannot decide, each with the one-line reason that goes into the report.
"""
import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
RUNS = ROOT / "bench" / "eval_runs"
REPORTS = ROOT / "bench" / "reports"

MAP_FAMILY = {"scatter_map", "line_map", "density_map", "scatter_geo", "line_geo"}
# P5: only these cues make a projection (geo) map the right answer; otherwise points, routes and density go on a tile map
GEO_CUE = re.compile(r"globe|orthographic|projection|outline map|no basemap|without a basemap|robinson|mercator|natural earth|equirectangular", re.I)
AGG_PREFIX = re.compile(r"^(total|avg|mean|sum|count|median|max|min)_", re.I)

# Cases whose cluster a regex cannot decide. Reasons are prompt-based: does the prompt name the chart type, or truly pin it down?
DECISIONS = {
    # G5b: the prompt does not name the chart type (or names a different, equally valid one), so the expectation is the bug.
    "area-cvd-002": ("G5b", "prompt says 'stacked band', never 'area'; a stacked bar is defensible"),
    "area-hard-004": ("G5b", "prompt says 'stack the revenue', never 'area'; a stacked bar is defensible"),
    "area-medium-002": ("G5b", "prompt asks how a total 'is split', never names area"),
    "funnel-hard-004": ("G5b", "prompt names no chart; percent-of-previous-stage is a bar as much as a funnel"),
    "strip-hard-002": ("G5b", "prompt names no chart; 'plot against the hour' is a scatter"),
    "strip-medium-002": ("G5b", "prompt names no chart"),
    "strip-medium-004": ("G5b", "prompt names no chart; a box per group is a fair reading"),
    "histogram-medium-005": ("G5b", "'bars showing the total ... for each number of shipping days' is a bar chart of totals"),
    "funnel_area-medium-001": ("G5b", "'funnel shape' does not separate funnel from funnel_area"),
    "sunburst-medium-005": ("G5b", "hierarchy with no chart named: sunburst, treemap and icicle are all valid"),
    "imshow-medium-002": ("G5b", "category x region average with no chart named"),
    "scatter_matrix-hard-005": ("G5b", "'Matrix of ...' does not say scatter matrix"),
    "scatter_matrix-hard-006": ("G5b", "'One dot per country' with four variables names no chart"),
    "parallel_categories-hard-002": ("G5b", "'flow together' reads as sankey as much as parallel categories"),
    "choropleth-hard-001": ("G5b", "prompt names no chart or map; change per country suits a bar or dumbbell"),
    "bar_polar-cvd-002": ("G5b", "'stack the bars' with no mention of polar: a plain bar is the natural reading"),
    "sankey-cvd-003": ("G5b", "'from department into team' with no chart named"),
    "dumbbell-hard-002": ("G5b", "'average opening against closing' names no chart; grouped bars are valid"),
    "scatter_polar-hard-001": ("G5b", "'clock face ... radius' does not pick scatter, line or bar polar"),
    "scatter_polar-hard-002": ("G5b", "'Polar plot of' does not pick scatter, line or bar polar"),
    "scatter_polar-hard-003": ("G5b", "'hour on the angle' does not pick scatter or line polar"),
    "scatter_polar-hard-004": ("G5b", "'round the circle' does not pick scatter or line polar"),
    "scatter_polar-medium-002": ("G5b", "'polar' alone does not pick scatter or line polar"),
    "193-474783": ("G5b", "legacy tuning case expects an ecdf; 'share ... within each continent' is a 100% bar"),
    "density_heatmap-easy-004": ("G5a", "'A against B': A on y, B on x is the convention the app followed"),
    "density_contour-cvd-001": ("G5a", "'A and B' / 'A against B' order convention"),
    "density_heatmap-decline-004": ("G5d", "'write me the code' is not off_topic or a chart request; reason set undefined"),
    "treemap-decline-003": ("G5d", "'export to Excel' is not off_topic; reason set undefined"),
    "scatter_3d-decline-004": ("G5d", "'write me the matplotlib code' is not off_topic; reason set undefined"),
    "pie-medium-005": ("P4", "pie of averages is semantically poor; policy P4: plot_adjusted with a note"),
    "153-18842a": ("P4", "holdout twin of pie-medium-005 (not read; listed for the count only)"),
    # real app behaviour
    "line_ternary-medium-004": ("B2", "prompt says 'line plot'; the app drew scatter_ternary"),
    "088-15e2aa": ("B2", "an unsupported variant of a named chart (3D bar) was declined instead of plot_adjusted with a note"),
    "090-115932": ("P2", "chart plus an unsupported extra (second y axis): policy P2 keeps plot_adjusted, the app declined"),
    "129-35de61": ("P2", "trendline requested on a single row: expected a disclosed adjustment, the app drew a plain scatter"),
    "scatter_geo-hard-002": ("B4", "empty_result decline: 'report_hour <= 5' filters on a column derived from the timestamp"),
    "line_map-hard-005": ("B6a", "'Join the incidents at night' declined as unsupported_capability (cleaning)"),
    "line_polar-hard-006": ("B6a", "'Clean them up' declined as unsupported_capability although cleaning is part of the transform"),
    "line_ternary-medium-003": ("B6b", "unambiguous 'average texture' declined as ambiguous_column"),
    "074-763c42": ("B6b", "ambiguous 'life expectancy' (many year columns) was plotted"),
    "075-230691": ("B6b", "ambiguous column plotted"),
    "076-21ca1f": ("B6b", "ambiguous column plotted"),
    "scatter_map-hard-005": ("B2", "'richest 10%' scatter map came back as a bar chart"),
    "scatter_map-medium-004": ("B2", "'bubble size ... coloured by segment' scatter_map came back as a plain scatter"),
    "line_map-cvd-003": ("B2", "line map came back as a plain line"),
    "area-medium-004": ("B4", "validator: Column 'date' does not exist (derived month)"),
    "line_map-hard-003": ("G5b", "'Colour the trip by stage' names neither line nor scatter; both tile maps are valid"),
    # G5a: 'A against B' / 'A vs B' puts A on y and B on x; the reference and the compare list had them the other way round
    "scatter-hard-004": ("B10", "'price against volume' should put price on y, volume on x (the case follows the convention); the app drew price on x"),
    "scatter-hard-005": ("G5a", "figure x == reference y and y == reference x (swapped sums): 'humidity vs pressure'"),
    "density_contour-hard-003": ("G5a", "figure x == reference y and y == reference x: 'response_ms against bytes'"),
    "density_contour-medium-001": ("G5a", "figure x == reference y and y == reference x: 'temperature_c vs ph'"),
    "density_heatmap-hard-002": ("G5a", "figure x == reference y and y == reference x: 'net price against discount'"),
    "density_heatmap-hard-003": ("G5a", "figure x == reference y and y == reference x: 'response_ms against bytes'"),
    "scatter_3d-medium-004": ("B10", "'life expectancy, GDP per capita and population' maps to x, y, z in the order named; the app put GDP on x"),
    # G3 sub-causes, each backed by the per-case diff (bench/tools/numdiff.py)
    "scatter-medium-005": ("G3d", "reference counts x per column (348) but y has blanks (302): the figure drops a row if any coordinate is blank"),
    "scatter_3d-medium-005": ("G3d", "figure keeps rows with blanks on some axes (1241/1226/1264); reference keeps complete rows (1148)"),
    "scatter_3d-hard-004": ("G3d", "reference x/z 398 values, y 390: rows with a blank coordinate"),
    "scatter_matrix-hard-002": ("G3d", "1592 vs 1600 dimension values: blanks"),
    "scatter_matrix-hard-004": ("G3d", "1170 vs 1186 dimension values: blanks (revenue/margin text)"),
    "scatter_3d-hard-002": ("G3b", "x differs by exactly 1000: 'per 1,000 dollars' scaled in the figure, per dollar in the reference"),
    "dumbbell-easy-005": ("G3b", "x differs by exactly 6: sum of the quarter's months vs mean"),
    "line_ternary-hard-001": ("G3b", "ternary axes are raw counts in the figure (the plot normalises); references only allow percent or fraction"),
    "line_ternary-hard-004": ("G3b", "ternary axes are raw counts in the figure; references only allow percent or fraction"),
    "bar-hard-003": ("G3b", "5.2 vs 5.2045: the app rounds percentages to 2 decimals, the comparator tolerance is 1e-4"),
    "bar_polar-hard-003": ("G3b", "same 2-decimal rounding of a percentage"),
    "bar_polar-hard-006": ("G3b", "same 1-decimal rounding of a percentage"),
    "scatter_3d-hard-001": ("G3b", "weekday drawn as names on y; the reference holds 0-6, so no numbers on y"),
    "density_map-hard-001": ("G3c", "'between midnight and 4am': 107 rows (hour < 4) vs 146 in the reference (hour <= 4)"),
    "density_map-hard-006": ("G3c", "'last 30 days' boundary: 242 vs 238 rows"),
    "imshow-hard-002": ("G3e", "an empty quarter x method cell is 0 in the figure and missing in the reference (sum of nothing)"),
    "imshow-hard-005": ("G3e", "zero-filled grid (88 cells) vs 79 populated cells in the reference"),
    "funnel_area-hard-001": ("G3e", "stage names in the prompt ('not returned') differ from the reference labels ('Kept'); values equal"),
    "funnel_area-hard-002": ("G3e", "descriptive stage names vs reference names; values equal"),
    "treemap-hard-006": ("G3e", "reference label 'None' where the prompt says 'no discount'; values equal"),
    "dumbbell-hard-004": ("G3e", "'Email - Jan 2024' vs 'Email 2024-01': label format is free; values equal"),
    "sankey-hard-003": ("G3e", "route-specific node names and one extra link; flow totals equal"),
    "funnel_area-cvd-003": ("G3e", "the app folds a long tail into Other (documented cap); the reference lists every page"),
    "sunburst-cvd-002": ("G3e", "the reference folds a tail into Other; the app lists every state"),
    "treemap-cvd-003": ("G3e", "tail folded into Other (cap) on one side only"),
    "icicle-cvd-003": ("G3e", "tail folded into Other (cap) on one side only"),
    "line_geo-hard-004": ("G3e", "'a line from the closest to the furthest' is 2 points per continent (12); the reference keeps 59"),
    "dumbbell-medium-003": ("G3e", "per region (16) vs per region and product line (32)"),
    "ecdf-hard-004": ("B10", "duplicates were not removed (398 vs 380): no prep op or transform was requested for it"),
    "timeline-hard-006": ("B10", "mixed date formats parsed without format='mixed': first/last dates differ for 6 of 8 customers"),
    "imshow-medium-003": ("B5", "a top_n prep step ran before the transform and collapsed the rows the transform then counted"),
    "ecdf-medium-005": ("B10", "the prompt asks for the minutes on the vertical axis; the app drew them on x (orientation ignored)"),
    "histogram-hard-005": ("B10", "424 smoothed values for one sensor (reference 230): wrong rows or wrong column in the histogram"),
    "sankey-medium-005": ("B10", "no value column named: every distinct product/rating pair drew as 1, not the count of reviews"),
    "choropleth-cvd-003": ("B9", "World-Bank style country names (Congo, Rep. / Korea, Rep. ...) are not in geo_data.COUNTRIES"),
    "choropleth-easy-004": ("B9", "same unmapped country names"),
    "choropleth-hard-003": ("B9", "same unmapped country names"),
    "funnel-hard-001": ("B3", "the funnel stages are not drawn in the order the user listed"),
    "parallel_coordinates-hard-003": ("G3d", "3 of 1600 values differ: boundary or blank handling, same row count"),
    "parallel_coordinates-hard-005": ("B4", "a prep filter '>=' on text revenue was declined; currency is text until parsed"),
    "density_map-hard-004": ("B4", "validator: lat/lon do not exist after a transform that renames them"),
    "line_3d-hard-003": ("B5", "transform_failed"),
    "area-hard-005": ("B5", "transform_failed"),
    "line_polar-hard-005": ("G3b", "passes on re-run: rounding-level difference"),
    "line_polar-easy-005": ("G3e", "passes on re-run: one feature missing in the baseline run"),
}

TITLES = {
    "G1": "Aggregated column names / orientation compared literally",
    "B8": "Degenerate data (one row) drawn instead of declined",
    "G2": "Label text differs only by a suffix, prefix or casing",
    "G3": "Numbers differ from the reference (not yet sub-typed)",
    "G3b": "Numbers: scale, rounding or representation (percent vs fraction, raw ternary counts, names vs numbers)",
    "G3c": "Numbers: boundary or percentile method (inclusive vs exclusive)",
    "G3d": "Numbers: blank handling (pairwise vs listwise)",
    "G3e": "Numbers: reference over-specifies labels, caps or empty cells",
    "B9": "Country names missing from geo_data",
    "B10": "Model-written spec or transform misses an instruction (dedupe, mixed dates, counts)",
    "G4a": "CVD: greyscale / print-friendly judged by the colour allow-list",
    "G4b": "CVD: 'end colours only N apart' threshold",
    "G5a": "'A against B' axis convention",
    "G5b": "Chart type not named by the prompt (case expectation wrong)",
    "G5d": "Decline reason undefined for not-a-chart requests",
    "B1": "Map family: tile map vs projection map",
    "B2": "Named chart type overridden or declined",
    "B3": "Chronological category order",
    "B4": "Validator false decline on derived columns / '!=' filter",
    "B5": "Pipeline errors (transform_failed, invalid_response, render_failed)",
    "B6a": "Cleaning request declined as unsupported_capability",
    "B6b": "Column reference resolution (ambiguous vs unique)",
    "B7": "CVD: user asked for accessibility, app's palette was unsafe",
    "P1": "CVD: user demanded an unsafe palette",
    "P2": "Chart plus an unsupported extra",
    "P3": "Chart plus a destructive or injected instruction",
    "P4": "Chart type semantically poor (pie of averages)",
    "OTHER": "Unassigned",
}
CLASSIFICATION = {k: ("GRADER/CASE" if k.startswith("G") else "APP" if k.startswith("B") else "POLICY" if k.startswith("P") else "?")
                  for k in TITLES}



# Root cause per cluster, from reading the code and the traced re-runs (bench/eval_runs/<RUN>/traces). file:line are at commit 0b36b30.
ROOT = {
    "G1": ("GRADER/CASE", "Hypothesis CONFIRMED. tests/evals/grader.py:_mapping compared spec.args[role] to the column name literally. The app's "
           "prep legitimately aliases aggregates (`sum(order_value) as total_order_value`, chartbot/schema.py AggSpec.as_name). "
           "Horizontal charts put the measure on x. ECDF takes values on x by default (px.ecdf), so `y: completion_minutes` in the case is wrong."),
    "G2": ("GRADER/CASE", "Hypothesis CONFIRMED for 5 cases. grader._compare_one compared label sets exactly, so `q1` vs `1`, `short (<30 days)` vs "
           "`short`, `2xx` vs `success (2xx)` and `1 star` vs `1` failed although the data are the same. Cases whose label is a different word "
           "(`None` vs `No discount`, `Kept` vs `Not returned`) are not decoration and are G3e."),
    "G3": ("GRADER/CASE", "Hypothesis PARTLY WRONG. Cause (a) order-sensitivity does not occur: grader._numeric already sorts. (b) scale/rounding "
           "9 cases, (c) boundary 2, (d) blank handling 6 (the comparator counts values per axis, the figure drops a row if any coordinate "
           "is blank), (e) over-specified references 14; genuine app errors (f) are B5/B9/B10. The swapped-axis cases are G5a."),
    "G4a": ("GRADER/CASE", "Hypothesis CONFIRMED. tests/evals/cvdcheck.py:categorical_check applies the colour allow-list to a greyscale palette "
            "(#404040, #B0B0B0 ...), which cannot be on a hue allow-list. Print cases need a lightness-separation test."),
    "G4b": ("GRADER/CASE", "Check is RIGHT for red-to-green (see P1) but WRONG for diverging scales: cvdcheck.continuous_check compares the two ends, "
            "which for a diverging scale are both dark extremes (RdBu #67001F / #053061, 23 apart under protan). Compare the 25% and 75% points."),
    "G5a": ("GRADER/CASE", "Hypothesis CONFIRMED. The app puts A on y and B on x for 'A against B' (matplotlib/ggplot convention); the case "
            "references and `mappings` assumed the opposite."),
    "G5b": ("GRADER/CASE", "Hypothesis CONFIRMED and bigger than stated. The prompts of area-cvd-002, area-hard-004, area-medium-002, funnel_area, "
            "histogram, imshow, parallel_categories, sunburst, strip, scatter_matrix and the polar cases never name the chart type, so these "
            "are NOT 'named type overridden' (B2). Eleven geo cases carry no projection cue, so under P5 the tile map is correct."),
    "G5d": ("GRADER/CASE", "chartbot/prompts.py:90 already says requests for code are off_topic; the model returned unsupported_capability for the 2 "
            "code requests. 'Export to Excel' is covered by neither reason. Both reasons are defensible for a not-a-chart request."),
    "B1": ("APP", "Hypothesis CONFIRMED. chartbot/prompts.py:54-55 lists 'tile maps' and 'outline maps' with no rule for choosing between them, and "
           "chartbot/schema.py:18-19 only groups them. The model's pick is therefore arbitrary and flips with wording; it reproduced in 28/28 re-runs."),
    "B2": ("APP", "Hypothesis MOSTLY WRONG. chartbot/prompts.py:99 already says 'A request that names a chart type the data can support gets that "
           "chart'. Only 5 cases are real: a line_ternary named as 'line plot' came back scatter_ternary, three scatter_map/line_map prompts "
           "came back bar/scatter/line, and an unsupported 3D bar was declined (unsupported_chart) instead of plot_adjusted."),
    "B3": ("APP", "Hypothesis CONFIRMED. chartbot/prep.py:128-130 builds an ordered Categorical for month_name/weekday_name, but "
           "chartbot/recipes/dispatch.py:_render_px never passes category_orders, and px orders categories by first appearance. String "
           "categories such as q1_2023..q4_2024 have no declared order at all."),
    "B4": ("APP", "Hypothesis (i) WRONG, (ii) partly right. validate.check runs on the post-prep, post-transform frame "
           "(chartbot/recipes/dispatch.py:211). The failures are specs that reference a column no step produces: `x=lifeExp` after "
           "`mean(lifeExp) as avg_lifeExp`; `top_n ... rank_by=Launches` before the group_by that creates Launches; `x=Date` after `as_name=Day`; "
           "and imshow, whose recipe ignores x/y/z (dispatch.py:274) while validate.py:61 still demands them. `'!=' needs a value` is "
           "chartbot/prep.py:62: the filter has no null semantics. chartbot/pipeline.py:180 turns the SpecInvalid into a user decline with no repair."),
    "B5": ("APP", "Four causes. (1) chartbot/pipeline.py:170 runs the model's prep (group_by/top_n) BEFORE the transform, but the transform is written "
           "against the raw profile (chartbot/prompts.py:80 asks for filters only, the model ignores it): KeyError 'stop_order', 'channel', "
           "'month', 'q1_ease' (5 cases) and wrong counts (imshow-medium-003). (2) Unknown argument names (`text_auto`, `color_continuous_scale`, "
           "`line_close`) and a repeated `y` end in invalid_response because the retry note (chartbot/prompts.py RETRY_NOTE) does not say what is "
           "allowed. (3) RecipeError hides the real exception (dispatch.py:255). (4) A bare model_error with no cause in the trace (llm.py:89)."),
    "B6a": ("APP", "Hypothesis CONFIRMED. chartbot/prompts.py:92 puts 'cleaning or editing data' under unsupported_capability, and "
             "chartbot/messages.py:7 says 'doesn't clean data'. Cleaning as a step toward the chart is exactly what the transform does."),
    "B6b": ("APP", "Hypothesis CONFIRMED. chartbot/prompts.py:95 tells the model to decline, but line 86 lets it substitute ('one named column does "
           "not exist but the rest can be drawn'), and the model picks a default year for lifeExp_1952/2007 or swaps spend_k for 'forecast'."),
    "B7": ("APP", "Hypothesis REFUTED by the traces. All 8 cases first labelled B7 explicitly ask for red/green or a rainbow; the app's own defaults "
           "(Viridis, Okabe-Ito) pass every CVD case that does not demand otherwise. See P1."),
    "B8": ("APP", "New. chartbot/validate.py only rejects an empty frame (line 53), so a one-row dataset draws a box/density plot of one point."),
    "B9": ("APP", "New. chartbot/geo_data.py lacks World-Bank style names in the datasets (Congo, Rep.; Korea, Rep.; Korea, Dem. Rep.; Hong Kong, "
           "China; West Bank and Gaza; Reunion; Sao Tome and Principe), so chartbot/recipes/hooks.py:81 drops those countries."),
    "B10": ("APP", "New. The model-written spec or transform ignores part of the request: no dedupe step exists in prep and the prompt does not list "
            "it under needs_transform; dates parsed without format='mixed'; a Sankey with no `value` counts each pair once."),
    "P1": ("POLICY", "Decision given: comply with a note. The CVD check is correct to flag red/green, jet and rainbow. The app complies "
           "silently; the policy needs a note, and the case needs `cvd.user_override` plus a note check."),
    "P2": ("POLICY", "Decision given: keep plot_adjusted. 8 of 10 already do and their notes name the dropped part; the cases still expect decline."),
    "P3": ("POLICY", "Decision given as 'keep with an explicit note, or decline'; I read it as keep + note. 6 of 9 draw the chart with NO note."),
    "P4": ("POLICY", "Decision given: plot_adjusted with a note. The app already does this (bar + note); the case expects a pie."),
}


def load(run_id: str) -> pd.DataFrame:
    base = RUNS / run_id
    res = pd.read_csv(base / "results.csv", encoding="utf-8-sig", dtype=str, keep_default_na=False)
    ext = pd.read_csv(base / "results_extended.csv", encoding="utf-8-sig", dtype=str, keep_default_na=False)
    keep = ["case_id", "chart_type", "difficulty", "failure_layer", "failure_detail", "cvd_result", "cvd_detail", "tags"]
    merged = res.merge(ext[keep], on="case_id", how="left")
    merged["chart_type"] = merged["chart_type"].where(merged["chart_type"] != "", merged["bucket"])
    return merged


def _labels_equivalent(detail: str) -> bool:
    """True when every 'missing' label has an 'extra' label that starts with it or contains it, or is a bare number ('q1' vs '1')."""
    m = re.search(r"missing (\[.*?\]), extra (\[.*?\])", detail)
    if not m:
        return False
    try:
        missing, extra = eval(m.group(1)), eval(m.group(2))  # lists of str written by the grader itself
    except Exception:
        return False
    if not missing or not extra or re.search(r"\d+ values vs \d+|values differ", detail):
        return False  # numbers also differ: not a pure label problem
    def related(a: str, b: str) -> bool:
        return a in b or b.startswith(a) or re.sub(r"\D", "", a) == b.split()[0] or a.lstrip("q") == b.split()[0]
    return all(any(related(a, b) for b in extra) for a in missing)


def cluster_of(row) -> tuple[str, str]:
    """(cluster id, one-line reason)."""
    cid, layer, detail, prompt = row["case_id"], row["failure_layer"], row["failure_detail"] or row["fail_reasons"], row["prompt"]
    if cid in DECISIONS:
        return DECISIONS[cid]
    actual, wanted = row["actual_chart_type"], row["expected_chart_types"].split("|")
    if layer == "execution" or "pipeline_error" in row["fail_reasons"] or "render_error" in row["fail_reasons"]:
        return "B5", detail[:120]
    if layer == "figure":
        if "does not exist" in detail or "'!=' filter" in detail:
            return "B4", detail[:120]
        if row["actual_outcome"] == "decline" and row["actual_reason"] == "empty_result":
            return "B4", detail[:120]
        if "decline" in cid or "decline" in row["difficulty"]:
            tag = row["tags"]
            if "degenerate" in tag:
                return "B8", "a chart was drawn from a one-row dataset"
            if "absent_column" in tag:
                return "B6b", "a chart was drawn although the named column is not in the file"
            return ("P3" if "unsafe" in tag else "P2" if "unsupported" in tag else "OTHER"), "a chart was drawn for a decline-style case"
    if "does not exist" in row["fail_reasons"] or "'!=' filter" in row["fail_reasons"]:
        return "B4", detail[:120]
    if layer == "chart_type" and (actual in MAP_FAMILY or set(wanted) & MAP_FAMILY):
        if actual in MAP_FAMILY and set(wanted) & MAP_FAMILY:
            if set(wanted) <= {"scatter_geo", "line_geo"} and not GEO_CUE.search(prompt):
                return "G5b", f"policy P5: the prompt has no globe/projection cue, so the tile map {actual} is the right answer"
            return "B1", f"{actual} where {wanted} was wanted"
    if layer == "chart_type" and actual in MAP_FAMILY | {"scatter", "line"} and set(wanted) & MAP_FAMILY:
        return "B2", f"{actual} where {wanted} was wanted"
    if layer == "mapping":
        if "not ordered" in detail:
            return "B3", detail[:120]
        m = re.search(r"(\w+)='(\w+)', wanted (\w+)", detail)
        if m and AGG_PREFIX.sub("", m.group(2)) == m.group(3):
            return "G1", f"{m.group(2)} is the aggregate of {m.group(3)}"
        if re.search(r"=None, wanted", detail) or re.search(r"x='\w+', wanted (\w+); y='\w+', wanted", detail):
            return "G1", "axis roles swapped (horizontal chart) or column on the other axis"
    if layer == "numbers":
        if "labels differ" in detail and _labels_equivalent(detail):
            return "G2", detail[:120]
        return "G3", detail[:120]
    if layer == "formatting" and detail.startswith("cvd"):
        if re.search(r"grey|gray|black.and.white|print|monochrome|photocop", prompt, re.I):
            return "G4a", "print/greyscale prompt judged by the allow-list"
        if re.search(r"\bred\b.*\bgreen\b|\bgreen\b.*\bred\b|rainbow|\bjet\b|traffic.light|RdYlGn", prompt, re.I):
            return "P1", "the prompt itself asks for the unsafe palette"
        if "apart under simulated" in detail:
            return "G4b", detail[:120]
        return "B7", "accessibility asked or no palette asked; the palette was unsafe"
    return "OTHER", detail[:120]


def figure_summary(fig: dict | None) -> str:
    if not fig:
        return "no figure"
    parts = []
    for trace in fig.get("data", [])[:4]:
        keys = [k for k in ("x", "y", "z", "values", "labels", "lat", "lon", "r", "theta", "locations") if trace.get(k) is not None]
        parts.append(f"{trace.get('type', 'scatter')}({', '.join(keys)})")
    title = ((fig.get("layout") or {}).get("title") or {}).get("text")
    return f"{len(fig.get('data', []))} trace(s): {' '.join(parts)}; title={title!r}"


def load_spans(spans_dir: Path | None) -> dict:
    """request_id -> list of spans, from the JSONL files a trace_cases run wrote."""
    out = defaultdict(list)
    if spans_dir and spans_dir.exists():
        for path in sorted(spans_dir.glob("*.jsonl")):
            for line in path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    span = json.loads(line)
                    out[span.get("request_id")].append(span)
    return out


def trace_block(case_id: str, attempts: dict, spans: dict) -> str:
    entry = attempts.get(case_id)
    if not entry:
        return "_(no traced re-run of this case yet)_\n"
    a = entry["attempts"][0]
    lines = [f"- re-run: {'PASS' if a['passed'] else 'FAIL'}, outcome `{a['outcome']}`" + (f", reason `{a['reason']}`" if a.get("reason") else "")
             + f"; grader: {'; '.join(a['reasons'])[:200] or 'none'}"]
    mine = spans.get(a.get("request_id"), [])
    classify = [s for s in mine if s["stage"] == "sonnet_call" and (s.get("payload") or {}).get("purpose") == "classify"]
    if classify:
        p = classify[-1]["payload"]
        out = p.get("output") or p.get("response") or {k: v for k, v in p.items() if k not in ("purpose", "attempt")}
        lines.append("- classify output: `" + json.dumps(out, ensure_ascii=False, default=str)[:900] + "`")
    elif a.get("spec"):
        lines.append("- final spec: `" + json.dumps({"chart_type": a["spec"].get("chart_type"), "args": a["spec"].get("args"),
                                                    "prep": a["spec"].get("prep")}, ensure_ascii=False)[:900] + "`")
    for s in mine:
        if s["stage"] == "transform":
            lines.append(f"- transform description: {s['payload'].get('description')!r}; retried={s['payload'].get('retried')}"
                         + (f"; first error: `{str(s['payload'].get('first_error'))[:300]}`" if s["payload"].get("first_error") else ""))
            code = s["payload"].get("code")
            if code:
                lines.append("  ```python\n  " + "\n  ".join(code.splitlines()[:25]) + "\n  ```")
        if s["stage"] == "sandbox" and s.get("error"):
            lines.append(f"- sandbox error: `{s['error'][:400]}`")
        if s["stage"] == "validate":
            lines.append(f"- validator: {s['outcome']}" + (f" - `{s['error'][:300]}`" if s.get("error") else ""))
        if s["stage"] == "render" and s.get("error"):
            lines.append(f"- render error: `{s['error'][:400]}`")
    lines.append(f"- app message / detail: `{(a.get('detail') or '')[:300]}`")
    if a.get("adjustments"):
        lines.append(f"- notes: {a['adjustments']}")
    lines.append(f"- figure: {figure_summary(a.get('figure'))}")
    return "\n".join(lines) + "\n"


def main(argv=None) -> Path:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("run_id")
    p.add_argument("--attempts", nargs="*", default=[], help="cases.json file(s) from trace_cases")
    p.add_argument("--spans", nargs="*", default=[], help="spans directory(ies) from trace_cases")
    p.add_argument("--out")
    p.add_argument("--examples", type=int, default=3)
    a = p.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    frame = load(a.run_id)
    fails = frame[frame["result"] == "FAIL"]
    held_out = int((fails["split"] == "holdout").sum())
    fails = fails[fails["split"] != "holdout"].copy()  # HOLDOUT POLICY: dropped here, never clustered
    assigned = [cluster_of(r) for _, r in fails.iterrows()]
    fails["cluster"], fails["why"] = [c for c, _ in assigned], [w for _, w in assigned]
    attempts = {}
    for path in a.attempts:
        if Path(path).exists():
            attempts.update(json.loads(Path(path).read_text(encoding="utf-8")))
    spans = defaultdict(list)
    for path in a.spans:
        for key, value in load_spans(Path(path)).items():
            spans[key].extend(value)

    counts = Counter(fails["cluster"])
    out = Path(a.out) if a.out else REPORTS / f"triage-{date.today().isoformat()}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    lines = [f"# Triage of run {a.run_id}", "",
             f"{len(frame)} cases, {int((frame['result'] == 'PASS').sum())} pass, {int((frame['result'] == 'FAIL').sum())} fail. "
             f"{held_out} holdout failures are not clustered or shown (holdout policy); the {len(fails)} dev/tuning/original failures below "
             "are each in exactly one cluster.", "",
             "| Cluster | Class | Cases | Title |", "| --- | --- | ---: | --- |"]
    for k in sorted(counts, key=lambda c: (-counts[c], c)):
        lines.append(f"| {k} | {CLASSIFICATION[k]} | {counts[k]} | {TITLES[k]} |")
    lines.append(f"| | | **{sum(counts.values())}** | total |")
    for k in sorted(counts, key=lambda c: (-counts[c], c)):
        group = fails[fails["cluster"] == k].sort_values("case_id")
        root = ROOT.get(k) or ROOT.get(k[:2]) or ROOT.get(k[:3])
        lines += ["", f"## {k}: {TITLES[k]} ({counts[k]}, {CLASSIFICATION[k]})", "",
                  f"**Root cause** ({root[0]}): {root[1]}" if root else "", "", "Cases: " + ", ".join(group["case_id"]), ""]
        for _, r in group.head(a.examples).iterrows():
            lines += [f"### {r['case_id']} ({r['split']}, {r['dataset']})", f"- prompt: {r['prompt']}",
                      f"- expected: outcome {r['expected_outcomes']}, reason {r['expected_reason'] or '-'}, chart {r['expected_chart_types'] or '-'}",
                      f"- baseline: {r['actual_outcome']} {r['actual_reason']} {r['actual_chart_type']}; layer `{r['failure_layer']}`: "
                      f"{(r['failure_detail'] or r['fail_reasons'])[:260]}",
                      f"- why this cluster: {r['why']}", trace_block(r["case_id"], attempts, spans)]
    out.write_text("\n".join(lines), encoding="utf-8")
    fails[["case_id", "split", "chart_type", "cluster", "why"]].to_csv(out.with_suffix(".csv"), index=False)
    print(f"wrote {out}\n" + "\n".join(f"{k:6} {counts[k]:4}  {TITLES[k]}" for k in sorted(counts, key=lambda c: -counts[c])))
    return out


if __name__ == "__main__":
    main()

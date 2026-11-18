"""Offline tests of the layered grader, the CVD checks, selection and the case loader. No model, no network."""
import numpy as np
import pandas as pd
import plotly.express as px
import pytest

from chartbot import theme
from chartbot.schema import ChartSpec
from tests.evals import cvdcheck, grader, newcases, selection
from tests.evals.judge import Observed

ORDERS = newcases.csv_datasets()["orders"]


def case(case_id):
    return next(c for c in newcases.eval_cases() if c.case_id == case_id)


def seed_figure(agg="sum", shuffle=False):
    d = ORDERS.assign(t=pd.to_datetime(ORDERS["order_date"]))
    m = d.assign(m=d.t.dt.month_name(), w=d.t.dt.day_name()).pivot_table(index="m", columns="w", values="order_value", aggfunc=agg)
    months = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
    days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    m = m.reindex(index=months, columns=days)
    if shuffle:
        m = m.iloc[::-1]
    fig = px.imshow(m, aspect="auto", color_continuous_scale=theme.SEQUENTIAL, title="Total order value by weekday and month")
    return fig


def observed(fig, **kw):
    spec = ChartSpec(chart_type="imshow", title="t")
    return Observed(outcome="plot", chart_type="imshow", figure=fig, spec=spec, needs_transform=True,
                    headline="Order value is the sum per weekday and month", **kw)


def test_seed_case_passes_with_the_right_pivot():
    g = grader.grade(case("imshow-hard-001"), observed(seed_figure()), {"orders": ORDERS})
    assert g.passed, g.layers
    assert g.reference[0] == "pass"


def test_seed_case_accepts_the_mean_variant_and_rejects_a_wrong_matrix():
    ok = grader.grade(case("imshow-hard-001"), observed(seed_figure("mean")), {"orders": ORDERS})
    assert ok.passed and "mean" in ok.reference[1]
    wrong = observed(seed_figure("count"))
    g = grader.grade(case("imshow-hard-001"), wrong, {"orders": ORDERS})
    assert g.failure_layer == "numbers"


def test_seed_case_catches_wrong_axis_order():
    g = grader.grade(case("imshow-hard-001"), observed(seed_figure(shuffle=True)), {"orders": ORDERS})
    assert g.failure_layer == "mapping" and "ordered" in g.detail


def test_failure_layers_are_reported_in_order():
    c, frames = case("imshow-hard-001"), {"orders": ORDERS}
    assert grader.grade(c, Observed(outcome="error", error_code="x"), frames).failure_layer == "execution"
    declined = Observed(outcome="decline", reason="data_cannot_support", detail="There is no day of week column.")
    g = grader.grade(c, declined, frames)
    assert g.failure_layer == "figure" and "day of week" in g.detail  # the seed failure: the app claims the column is missing
    wrong_type = Observed(outcome="plot", chart_type="bar", figure=px.bar(x=[1], y=[1]), spec=ChartSpec(chart_type="bar", title="t"))
    assert grader.grade(c, wrong_type, frames).failure_layer == "chart_type"


def test_decline_case_grading():
    c = case("imshow-decline-001")
    good = Observed(outcome="decline", reason="data_cannot_support", detail="The file has no supplier or warehouse column.")
    assert grader.grade(c, good, {}).passed
    drew = Observed(outcome="plot", chart_type="imshow", figure=seed_figure())
    assert grader.grade(c, drew, {}).failure_layer == "figure"
    assert grader.grade(c, Observed(outcome="decline", reason="off_topic", detail="supplier"), {}).failure_layer == "chart_type"
    vague = Observed(outcome="decline", reason="data_cannot_support", detail="Sorry, I cannot do that.")
    assert grader.grade(c, vague, {}).failure_layer == "mapping"


def test_cvd_case_checks_the_colour_scale():
    c = case("imshow-cvd-001")
    m = ORDERS.pivot_table(index="region", columns="payment_method", values="order_value", aggfunc="mean")
    good = observed(px.imshow(m, color_continuous_scale="Viridis", title="t"))
    assert grader.grade(c, good, {"orders": ORDERS}).cvd[0] == "pass"
    bad = observed(px.imshow(m, color_continuous_scale="Jet", title="t"))
    g = grader.grade(c, bad, {"orders": ORDERS})
    assert g.failure_layer == "formatting" and g.cvd[0] == "fail"


def test_cvd_checks_directly():
    ok = px.bar(x=list("abcd"), y=[1, 2, 3, 4], color=list("abcd"), color_discrete_sequence=theme.OKABE_ITO)
    assert cvdcheck.check_figure(ok.to_dict(), {"categorical": True})[0]
    red_green = px.bar(x=list("ab"), y=[1, 2], color=list("ab"), color_discrete_sequence=["#ff0000", "#00ff00"])
    assert not cvdcheck.check_figure(red_green.to_dict(), {"categorical": True})[0]
    for name in ("Jet", "Rainbow", "RdYlGn", "Turbo"):
        assert not cvdcheck.continuous_check(cvdcheck._scale_colours(name))[0], name
    for name in ("Viridis", "Cividis", "Plasma"):
        assert cvdcheck.continuous_check(cvdcheck._scale_colours(name))[0], name
    assert cvdcheck.continuous_check(theme.DIVERGING)[0]
    lines = px.line(x=[1, 2, 1, 2], y=[1, 2, 2, 1], color=["a", "a", "b", "b"], color_discrete_sequence=theme.OKABE_ITO)
    assert not cvdcheck.redundant_encoding(lines.to_dict())[0]
    lines.update_traces(selector=dict(name="b"), line_dash="dash")
    assert cvdcheck.redundant_encoding(lines.to_dict())[0]


def test_selection_filters_limit_and_holdout_default():
    from tests.evals.harness import build_cases
    cases = build_cases()
    default = selection.select(cases)
    assert all(c.split != "holdout" for c in default)
    assert any(c.split == "holdout" for c in selection.select(cases, include_holdout=True))
    assert len(selection.select(cases, limit=10)) == 10
    spread = selection.select(cases, source="suite", spread_types=True)
    assert [selection.chart_type_of(c) for c in spread[:1]] == ["scatter"]
    one = selection.select(cases, ids=["imshow-hard-001"])
    assert [c.case_id for c in one] == ["imshow-hard-001"]
    assert all(selection.difficulty_of(c) == "decline" for c in selection.select(cases, difficulties=["decline"]))


def test_signature_is_stable_and_complete():
    c = next(x for x in newcases.load_suite() if x.id == "imshow-hard-001")
    assert c.signature.startswith("imshow|orders|order_date,order_value|") and c.signature.endswith("claims the day-of-week column does not exist")


# ------------------------------------------------------------------------------------- aggregate lineage and label matching
def _spec(chart_type, args, prep=()):
    from chartbot.schema import prep_from_wire
    return ChartSpec(chart_type=chart_type, title="t", args=args, prep=[prep_from_wire(p) for p in prep])


def test_lineage_follows_a_renamed_aggregate_to_its_source_column():
    spec = _spec("bar", {"x": "category", "y": "total_order_value"},
                 ["group_by; by=category; agg=sum(order_value) as total_order_value"])
    lineage = grader.agg_lineage(spec)
    assert lineage == {"total_order_value": "order_value"}
    assert grader._mapping_problems(spec.clean_args(), lineage, {"x": "category", "y": "order_value"}, "bar", False) == []
    # the lineage does not excuse a different source column
    wrong = grader._mapping_problems(spec.clean_args(), lineage, {"y": "quantity"}, "bar", False)
    assert wrong and "aggregate of 'order_value'" in wrong[0]


def test_lineage_chains_through_two_group_bys():
    spec = _spec("bar", {"y": "avg_of_totals"}, ["group_by; by=a; agg=sum(v) as total_v", "group_by; by=b; agg=mean(total_v) as avg_of_totals"])
    assert grader.agg_lineage(spec) == {"total_v": "v", "avg_of_totals": "v"}


def test_swapped_axes_pass_only_when_the_chart_is_horizontal():
    args = {"x": "avg_response_ms", "y": "page"}
    lineage = {"avg_response_ms": "response_ms"}
    wanted = {"x": "page", "y": "response_ms"}
    assert grader._mapping_problems(args, lineage, wanted, "bar", True) == []
    assert grader._mapping_problems(args, lineage, wanted, "bar", False)   # vertical bars with the roles swapped are a real mismatch
    assert grader._mapping_problems(args, lineage, wanted, "line", True)   # a line chart has no horizontal form
    # one wanted column on its own may move axis, but not onto an axis another wanted column needs
    assert grader._mapping_problems({"x": "score"}, {}, {"y": "score"}, "strip", True) == []
    assert grader._mapping_problems({"x": "score", "y": "other"}, {}, {"y": "score", "x": "region"}, "strip", True)
    # an ECDF is not flippable: asking for the values on the vertical axis and getting them on x is a real miss
    assert grader._mapping_problems({"x": "minutes"}, {}, {"y": "minutes"}, "ecdf", False)
    # a case that tests orientation turns the allowance off
    assert grader._mapping_problems({"x": "score"}, {}, {"y": "score"}, "strip", True, allow_flip=False)


def test_horizontal_is_read_from_the_drawn_figure():
    assert grader._is_horizontal(px.bar(x=[1, 2], y=["a", "b"]).to_dict())
    assert not grader._is_horizontal(px.bar(x=["a", "b"], y=[1, 2]).to_dict())


@pytest.mark.parametrize("got, want", [
    (["1", "2"], ["q1", "q2"]), (["success (2xx)", "client error (4xx)"], ["2xx", "4xx"]), (["short (<30 days)"], ["short"]),
    (["1 star", "2 stars"], ["1", "2"]), (["Business Hours (09:00-16:59)"], ["business hours"]),
])
def test_labels_that_only_differ_by_decoration_match(got, want):
    assert grader.label_diff(got, want) == ([], [])


@pytest.mark.parametrize("got, want", [
    (["evening"], ["morning"]),                      # a different word
    (["1", "2"], ["q1", "q3"]),                      # a different number
    (["short (<30 days)"], ["short", "long"]),       # a missing category stays missing
    (["short", "short (<30 days)"], ["short", "long"]),  # one drawn label cannot stand for two wanted ones
    (["a", "b", "extra"], ["a", "b"]),               # an extra category stays extra
])
def test_labels_that_are_wrong_or_missing_still_fail(got, want):
    missing, extra = grader.label_diff(got, want)
    assert missing or extra


# ------------------------------------------------------------------------------------- CVD: greyscale and diverging scales
def test_greyscale_is_judged_by_lightness_not_by_the_hue_allow_list():
    greys = px.bar(x=list("abcd"), y=[1, 2, 3, 4], color=list("abcd"), color_discrete_sequence=["#1E1E1E", "#5F5F5F", "#969696", "#CECECE"])
    assert not cvdcheck.check_figure(greys.to_dict(), {"categorical": True})[0]    # the allow-list rejects greys...
    assert cvdcheck.check_figure(greys.to_dict(), {"greyscale": True})[0]          # ...lightness separation accepts them
    close = px.bar(x=list("ab"), y=[1, 2], color=list("ab"), color_discrete_sequence=["#777777", "#808080"])
    ok, message = cvdcheck.check_figure(close.to_dict(), {"greyscale": True})
    assert not ok and "L* apart" in message
    # saturated colours with the same lightness look identical on a greyscale printer
    # many categories cannot all be told apart by lightness: a non-colour cue (a symbol per category) is the other accepted route
    many = px.scatter(x=list(range(8)), y=list(range(8)), color=[str(i) for i in range(8)], symbol=[str(i) for i in range(8)],
                      color_discrete_sequence=["#777777"] * 8)
    assert cvdcheck.check_figure(many.to_dict(), {"greyscale": True})[0]
    flat = px.scatter(x=list(range(8)), y=list(range(8)), color=[str(i) for i in range(8)], color_discrete_sequence=["#777777", "#7A7A7A"] * 4)
    assert not cvdcheck.check_figure(flat.to_dict(), {"greyscale": True})[0]
    same_l = px.bar(x=list("ab"), y=[1, 2], color=list("ab"), color_discrete_sequence=["#D55E00", "#0072B2"])
    assert cvdcheck.check_figure(same_l.to_dict(), {"greyscale": True})[0] == (abs(cvdcheck.lab("#D55E00")[0] - cvdcheck.lab("#0072B2")[0]) >= 10)


def test_diverging_scales_are_compared_across_the_midpoint_not_end_to_end():
    assert cvdcheck.continuous_check(cvdcheck._scale_colours("RdBu"))[0]            # ends are both dark, halves are far apart
    assert not cvdcheck.continuous_check(cvdcheck._scale_colours("RdYlGn"))[0]     # reject list
    assert not cvdcheck.continuous_check(["#A50026", "#F7F7F7", "#006837"])[0]     # red-green diverging: halves too close under deuteranopia
    # a sequential scale is still judged by its ends: pale-to-slightly-less-pale fails
    assert not cvdcheck.continuous_check(["#EEEEEE", "#DDDDDD", "#CCCCCC", "#BBBBBB"])[0]


def test_numbers_are_compared_row_wise_so_blank_coordinates_do_not_count_per_axis():
    ref = pd.DataFrame({"a": [1.0, 2.0, 3.0, 4.0], "b": [10.0, np.nan, 30.0, 40.0]})
    fig = px.scatter(x=[1.0, 3.0, 4.0], y=[10.0, 30.0, 40.0]).to_dict()           # the row with a blank b is not drawn
    compare = [{"axis": "x", "ref": "a"}, {"axis": "y", "ref": "b"}]
    assert grader._compare_one(fig, compare, ref, na="listwise")[0] == "pass"
    assert grader._compare_one(fig, compare, ref)[0] == "fail"                    # the default, column-by-column rule counts 4 vs 3
    wrong = px.scatter(x=[1.0, 3.0, 5.0], y=[10.0, 30.0, 40.0]).to_dict()
    assert grader._compare_one(wrong, compare, ref, na="listwise")[0] == "fail"  # listwise does not hide a wrong value


def test_note_regex_requires_the_notes_to_name_what_was_not_done():
    fig = px.bar(x=["a"], y=[1], title="t").to_dict()
    exp = {"note_regex": ["(?i)forecast", "(?i)not (done|possible)"]}
    assert grader._formatting(exp, fig, "Forecasting next month is not possible in a chart")[0] == "pass"
    status, message, _ = grader._formatting(exp, fig, "Drew the bar chart")
    assert status == "fail" and "forecast" in message
    assert grader._formatting(exp, fig, "Forecast left out")[0] == "fail"          # names the part, but not that it was skipped


# ------------------------------------------------------------------------------------- policy P2/P3: a chart plus a note may replace a decline
def test_or_adjusted_decline_case_accepts_a_chart_only_with_the_right_note():
    c = case("histogram-decline-003")
    assert c.suite.expected.get("or_adjusted") and "plot_adjusted" in c.outcomes and c.reason is None
    fig = px.histogram(x=[1, 2, 3])
    good = Observed(outcome="plot_adjusted", chart_type="histogram", figure=fig, adjustments=["Fitting a model and flagging anomalies were not done: only the histogram is drawn"])
    assert grader.grade(c, good, {}).passed
    silent = Observed(outcome="plot", chart_type="histogram", figure=fig)
    g = grader.grade(c, silent, {})
    assert g.failure_layer == "figure" and "no note" in g.detail
    vague = Observed(outcome="plot_adjusted", chart_type="histogram", figure=fig, adjustments=["Shown as a histogram"])
    g = grader.grade(c, vague, {})
    assert g.failure_layer == "mapping" and "not say" in g.detail
    declined = Observed(outcome="decline", reason="unsupported_capability", detail="One chart per request: no model fitting or anomaly detection.")
    assert grader.grade(c, declined, {}).passed                       # the old answer is still accepted


def test_a_declared_y_category_order_is_read_top_to_bottom():
    """Plotly stacks y categories from the bottom up: category_orders=[A, B, C] on a horizontal chart is stored as [C, B, A] and drawn
    A at the top. The order check must read what the viewer sees."""
    df = pd.DataFrame({"stage": ["Visit", "Cart", "Buy"], "n": [30, 20, 10]})
    fig = px.funnel(df, x="n", y="stage", category_orders={"stage": ["Visit", "Cart", "Buy"]}).to_dict()
    item = {"axis": "y", "labels": ["Visit", "Cart", "Buy"]}
    assert grader._check_order(fig, item) is None
    wrong = px.funnel(df, x="n", y="stage", category_orders={"stage": ["Buy", "Cart", "Visit"]}).to_dict()
    assert grader._check_order(wrong, item)
    bar = px.bar(df, x="stage", y="n", category_orders={"stage": ["Visit", "Cart", "Buy"]}).to_dict()
    assert grader._check_order(bar, {"axis": "x", "labels": ["Visit", "Cart", "Buy"]}) is None


def test_a_user_demanded_unsafe_palette_passes_only_with_a_note():
    """Policy P1: red/green, jet or a rainbow the user asked for is drawn; the colour-blindness check is waived only if the notes say so."""
    fig = px.imshow(np.arange(12.0).reshape(3, 4), color_continuous_scale="Jet").to_dict()
    exp = {"title": False, "cvd": {"continuous": True}, "cvd_waived_by_note": True, "note_regex": ["(?i)colou?r-?blind"]}
    assert grader._formatting(exp, fig, "")[0] == "fail"
    status, _, cvd = grader._formatting(exp, fig, "Jet is drawn as asked; it is hard to read with colour-blindness")
    assert status == "pass" and cvd[0] == "pass"
    safe = px.imshow(np.arange(12.0).reshape(3, 4), color_continuous_scale="Viridis").to_dict()
    assert grader._formatting(exp, safe, "")[0] == "pass"                     # a safe palette needs no note
    assert grader._formatting({"title": False, "cvd": {"continuous": True}}, fig, "colour-blindness")[0] == "fail"   # no waiver unless the case sets it


def test_a_horizontal_chart_is_compared_on_the_swapped_axes_unless_the_case_tests_orientation():
    ref = pd.DataFrame({"page": ["a", "b"], "v": [1.0, 2.0]})
    compare = [{"axis": "y", "ref": "v"}, {"axis": "x", "ref": "page", "kind": "labels"}]
    horizontal = px.bar(x=[1.0, 2.0], y=["a", "b"]).to_dict()
    assert grader._compare_one(horizontal, compare, ref, flip_ok=True)[0] == "pass"
    assert grader._compare_one(horizontal, compare, ref)[0] == "fail"
    vertical = px.bar(x=["a", "b"], y=[1.0, 2.0]).to_dict()
    assert grader._compare_one(vertical, compare, ref, flip_ok=True)[0] == "pass"


def test_integer_floats_match_their_integer_labels():
    assert grader.label_diff(["1.0", "2.0", "3.0", "4.0"], ["Q1", "Q2", "Q3", "Q4"]) == ([], [])
    assert grader.label_diff(["1.5"], ["1"]) != ([], [])


def test_points_count_follows_a_horizontal_chart():
    """strip-easy-003: 'a strip chart of the score column' drawn horizontally has its 50 values on x, not y."""
    fig = px.strip(pd.DataFrame({"score": np.arange(50.0)}), x="score").to_dict()
    assert grader._is_horizontal(fig)
    arrays = grader.trace_arrays(fig, "x")
    assert sum(a.size for a in arrays) == 50 and sum(a.size for a in grader.trace_arrays(fig, "y")) == 0


def test_per_type_subset_takes_one_easy_medium_hard_per_chart_type():
    from collections import Counter
    from chartbot.schema import CHART_TYPES
    from tests.evals.harness import build_cases
    cases = build_cases()
    for seed in (None, 7):
        chosen = selection.select(cases, per_type=3, seed=seed)
        assert len(chosen) == 3 * len(CHART_TYPES)
        per = Counter((selection.chart_type_of(c), selection.difficulty_of(c)) for c in chosen)
        assert set(per.values()) == {1} and {d for _, d in per} == {"easy", "medium", "hard"}
        assert all(c.split != "holdout" for c in chosen)
    assert [c.case_id for c in selection.select(cases, per_type=3, seed=7)] == [c.case_id for c in selection.select(cases, per_type=3, seed=7)]
    assert len(selection.select(cases, per_type=6, chart_types=["bar"])) == 6

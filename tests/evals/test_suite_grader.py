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

import os
import warnings
from collections import Counter

import pandas as pd
import pytest

from chartbot.schema import CHART_TYPES, REASON_CODES
from tests.evals import cases, run_eval
from tests.evals.cases import BUCKET, CASES, CHECKS, EXPECTED_CHART, HOLDOUT, datasets
from tests.evals.coverage import datasets_for
from tests.evals.registry import NEW

# Live gate thresholds (CHARTBOT_EVAL=1 only). Tune them here.
MIN_OVERALL_PASS_RATE = 0.85       # share of all cases that PASS
MIN_CHART_TYPE_PASSES = 2          # each chart type: at least this many of its cases pass (or all of them, if it has fewer), never zero
MIN_REASON_PASS_RATE = 0.60        # each decline reason
MAX_HOLDOUT_GAP = 0.10             # holdout pass rate within this of the new-tuning pass rate, else a warning (not a failure)

PROMPTS = [prompt for _, prompt, *_ in CASES]
MODEL_REASONS = set(REASON_CODES) - {"empty_result"}  # empty_result is raised by code after running the request, not by the model


def test_case_set_is_well_formed():
    assert len(CASES) >= 200
    assert len(PROMPTS) == len(set(PROMPTS)), "prompts must be unique: CHECKS, EXPECTED_CHART and compare.py key on the prompt text"
    sets = datasets()
    for dataset, prompt, outcomes, reason in CASES:
        assert dataset in sets, f"unknown dataset {dataset!r} for {prompt!r}"
        assert prompt.strip() and outcomes
        assert reason is None or reason in REASON_CODES
    assert {reason for *_, reason in CASES if reason} == MODEL_REASONS
    assert set(CHECKS) <= set(PROMPTS)
    for check, minimum in {"adjustments": 8, "headline": 8, "transform": 10, "no_colors": 3}.items():
        assert sum(1 for v in CHECKS.values() if v == check) >= minimum, check


def test_original_cases_are_unchanged():
    """The 49 cases in bench/eval_before.json and eval_after.json (41 adversarial plus 8 added for the lean-schema comparison)."""
    assert len(CASES) - len(NEW) == 49
    assert CASES[0] == ("sales", "Bar chart of total sales by region", {"plot"}, None)
    assert CASES[40] == ("hostile", "Histogram of amount", {"plot"}, None)


def test_every_reason_code_has_enough_cases():
    for reason in MODEL_REASONS:
        assert sum(1 for *_, r in CASES if r == reason) >= 5, reason
        assert sum(1 for c in NEW if c.bucket == reason) >= 5, f"{reason}: needs 5 new cases of its own"


def test_every_chart_type_has_enough_cases():
    for chart_type in CHART_TYPES:
        scored = [p for p, expected in EXPECTED_CHART.items() if chart_type in expected]
        assert len(scored) >= 3, f"{chart_type}: only {len(scored)} cases accept it"
        own = [c for c in NEW if c.bucket == "positive" and c.stratum == chart_type]
        assert {c.style for c in own} == {"explicit", "intent", "constrained"}, f"{chart_type}: one case per phrasing style"


def test_expected_chart_is_consistent():
    assert set(EXPECTED_CHART) <= set(PROMPTS)
    for prompt, expected in EXPECTED_CHART.items():
        assert expected and expected <= set(CHART_TYPES), prompt
    by_prompt = {prompt: (dataset, outcomes) for dataset, prompt, outcomes, _ in CASES}
    for prompt, expected in EXPECTED_CHART.items():
        assert by_prompt[prompt][1] & {"plot", "plot_adjusted"}, f"{prompt!r} scores a chart type but allows no plot"
        if len(expected) == 1 and CHECKS.get(prompt) != "transform":
            # a named chart drawn from the raw dataset: the fixture matrix proves this dataset can render it. A transform case
            # draws from model-written data (a pivot, a ratio), so there is no raw-dataset fixture to point at.
            (chart_type,) = expected
            assert by_prompt[prompt][0] in datasets_for(chart_type), f"{prompt!r}: {by_prompt[prompt][0]} is not a {chart_type} fixture"


def test_bucket_minimums():
    counts = Counter(c.bucket for c in NEW)
    assert counts["positive"] >= 111
    minimums = {"adjusted": 8, "headline": 8, "transform": 10, "injection": 8, "messy": 12, "styling": 8, "phrasing": 8}
    for bucket, minimum in minimums.items():
        assert counts[bucket] >= minimum, bucket
    assert set(BUCKET) == set(PROMPTS)


def test_datasets_build_offline_and_deterministically():
    first, second = datasets(), datasets()
    assert first.keys() == second.keys()
    for name, frame in first.items():
        assert 0 < len(frame) <= 2000, name
        pd.testing.assert_frame_equal(frame, second[name])
    assert (first["gapminder_single"].shape[0], first["gapminder_manycats"]["town"].nunique()) == (1, 72)


def test_holdout_split_is_deterministic_and_balanced():
    assert HOLDOUT == cases._holdout()
    new_prompts = {c.prompt for c in NEW}
    assert HOLDOUT <= new_prompts, "the original 41 are the tuning set"
    assert 0.25 <= len(HOLDOUT) / len(new_prompts) <= 0.40
    held = {s: [c for c in NEW if c.stratum == s and c.prompt in HOLDOUT] for s in {c.stratum for c in NEW}}
    kept = {s: [c for c in NEW if c.stratum == s and c.prompt not in HOLDOUT] for s in held}
    for stratum in held:
        assert held[stratum] and kept[stratum], f"{stratum}: needs cases on both sides of the split"
    held_styles = Counter(c.style for members in held.values() for c in members if c.bucket == "positive")
    assert max(held_styles.values()) - min(held_styles.values()) <= 1, held_styles


def _row(**kw):
    return {"outcome_ok": True, "reason_ok": None, "chart_ok": None, "render_ok": None, "check": None, "check_ok": None,
            "seconds": 1.0, "split": "tuning", **kw}


def test_summarise_reports_chart_type_and_render_metrics():
    rows = [
        _row(chart_ok=True, render_ok=True), _row(chart_ok=False, render_ok=False), _row(chart_ok=True, render_ok="skipped"),
        _row(outcome_ok=False, reason_ok=False), _row(check="transform", check_ok=True, split="holdout", chart_ok=True),
    ]
    summary = run_eval.by_split(rows)
    assert summary["cases"] == 5 and summary["outcome_accuracy"] == pytest.approx(0.8)
    assert summary["chart_type_accuracy"] == pytest.approx(0.75) and summary["chart_type_cases"] == 4
    assert summary["render_ok"] == pytest.approx(0.5) and summary["render_attempted"] == 2 and summary["render_skipped"] == 1
    assert summary["reason_accuracy"] == 0.0 and summary["checks"]["transform"] == "1/1"
    assert summary["splits"]["holdout"]["cases"] == 1 and summary["splits"]["tuning"]["cases"] == 4
    assert summary["splits"]["holdout"]["chart_type_accuracy"] == 1.0
    assert summary["splits"]["original"]["cases"] == 0 and summary["splits"]["original"]["outcome_accuracy"] is None


def test_live_eval_refuses_to_call_the_api_unless_asked(monkeypatch):
    monkeypatch.delenv("CHARTBOT_EVAL", raising=False)
    with pytest.raises(SystemExit):
        run_eval.run()


def gate_failures(summary: dict) -> list[str]:
    """Why a live run misses the gate (empty when it clears it). Also warns when the holdout lags the tuning set."""
    problems = []
    passes = summary["pass"]
    if passes["overall"]["rate"] < MIN_OVERALL_PASS_RATE:
        problems.append(f"overall pass rate {passes['overall']['rate']:.0%} is below {MIN_OVERALL_PASS_RATE:.0%}")
    for chart_type in CHART_TYPES:
        tally = passes["buckets"].get(chart_type)
        if tally is None:
            problems.append(f"{chart_type}: no results")
        elif tally["passed"] == 0 or tally["passed"] < min(MIN_CHART_TYPE_PASSES, tally["total"]):
            problems.append(f"{chart_type}: {tally['passed']}/{tally['total']} passed")
    for reason in sorted(MODEL_REASONS):
        tally = passes["buckets"].get(reason)
        if tally is None or tally["rate"] < MIN_REASON_PASS_RATE:
            problems.append(f"{reason}: {'no results' if tally is None else format(tally['rate'], '.0%')} is below {MIN_REASON_PASS_RATE:.0%}")
    tuning, holdout = passes["splits"]["tuning"], passes["splits"]["holdout"]
    if tuning["rate"] is not None and holdout["rate"] is not None and abs(tuning["rate"] - holdout["rate"]) > MAX_HOLDOUT_GAP:
        warnings.warn(f"holdout pass rate {holdout['rate']:.0%} differs from tuning {tuning['rate']:.0%} by more than "
                      f"{MAX_HOLDOUT_GAP:.0%}: the tuning set may be over-fitted", stacklevel=2)
    return problems


def _tally(passed, total):
    return {"passed": passed, "total": total, "rate": passed / total if total else None}


def _summary(chart_pass=3, reason_pass=5, holdout=(8, 10), tuning=(9, 10)):
    buckets = {c: _tally(chart_pass, 3) for c in CHART_TYPES} | {r: _tally(reason_pass, 5) for r in MODEL_REASONS}
    return {"pass": {"overall": _tally(90, 100), "buckets": buckets,
                     "splits": {"original": _tally(1, 1), "tuning": _tally(*tuning), "holdout": _tally(*holdout)}}}


def test_gate_logic():
    assert gate_failures(_summary()) == []
    assert any("overall" in p for p in gate_failures(_summary() | {"pass": _summary()["pass"] | {"overall": _tally(80, 100)}}))
    assert any(p.startswith("pie: 1/3") for p in gate_failures(_summary() | {"pass": _summary()["pass"] | {"buckets": _summary()["pass"]["buckets"] | {"pie": _tally(1, 3)}}}))
    assert any(p.startswith("pie: 0/3") for p in gate_failures(_summary() | {"pass": _summary()["pass"] | {"buckets": _summary()["pass"]["buckets"] | {"pie": _tally(0, 3)}}}))
    assert any(p.startswith("off_topic") for p in gate_failures(_summary(reason_pass=2)))
    with pytest.warns(UserWarning, match="holdout"):
        assert gate_failures(_summary(holdout=(5, 10))) == []  # a gap warns, it does not fail


@pytest.mark.skipif(os.getenv("CHARTBOT_EVAL") != "1", reason="live eval; set CHARTBOT_EVAL=1")
def test_live_eval_meets_floor():
    summary = run_eval.run()
    assert gate_failures(summary) == []

"""Offline tests for the results report: the pass/fail rule, results.csv, stage timing, tokens and summary.md. No API."""
import csv
import time
from types import SimpleNamespace

import pandas as pd
import pytest

from chartbot import pipeline, sandbox
from chartbot.config import config
from chartbot.llm import TransformCode
from chartbot.recipes import dispatch
from chartbot.schema import ChartSpec, ModelResponse, Suggestion, WireResponse
from tests.evals import harness, report
from tests.evals.harness import COLUMNS, EvalLLM, ResultsWriter, Sessions, make_row, run_pipeline_case, stage_times
from tests.evals.judge import EvalCase, Observed, judge
from tests.fixtures import sample_df
from tests.helpers import to_wire


def case(**kw) -> EvalCase:
    base = dict(case_id="000-abc123", split="tuning", bucket="bar", dataset="sales", prompt="Bar chart of total sales by region",
                outcomes=frozenset({"plot"}), reason=None, expected_chart=None, check=None)
    return EvalCase(**{**base, **kw})


def seen(**kw) -> Observed:
    return Observed(**{"outcome": "plot", "chart_type": "bar", "render_ok": True, "model_outcome": "plot", **kw})


# ----------------------------------------------------------------------------------------------------------------- judge
def test_judge_passes_when_every_check_holds():
    c = case(expected_chart=frozenset({"bar"}), check="headline")
    assert judge(c, seen(headline="Total: 5")) == (True, [])


@pytest.mark.parametrize("c,o,expected", [
    (case(), seen(outcome="decline", reason="off_topic", chart_type=None, render_ok=None, model_outcome="decline"), "outcome_mismatch"),
    (case(outcomes=frozenset({"decline"}), reason="off_topic"),
     seen(outcome="decline", reason="underspecified", chart_type=None, render_ok=None, model_outcome="decline"), "reason_mismatch"),
    (case(expected_chart=frozenset({"pie"})), seen(), "chart_type_mismatch"),
    (case(check="adjustments"), seen(), "check_failed:adjustments"),
    (case(check="headline"), seen(), "check_failed:headline"),
    (case(check="transform"), seen(), "check_failed:transform"),
    (case(check="no_colors"), seen(colors=["red"]), "check_failed:no_colors"),
    (case(), seen(outcome="decline", reason="data_cannot_support", chart_type=None, render_ok=None, detail="No  dates\nfound"),
     "validator_declined:No dates found"),
    (case(), seen(render_ok=False, detail="boom"), "render_error:boom"),
    (case(), seen(outcome="error", error_code="render_failed", chart_type=None, render_ok=None, detail="could not draw"),
     "render_error:could not draw"),
    (case(), seen(outcome="error", error_code="rate_limit", chart_type=None, render_ok=None), "pipeline_error:rate_limit"),
])
def test_judge_reports_each_failure_code(c, o, expected):
    passed, reasons = judge(c, o)
    assert not passed and expected in reasons


def test_no_colors_check_passes_when_the_model_left_colours_to_the_app():
    assert judge(case(check="no_colors"), seen())[0]


def test_a_decline_the_model_chose_is_not_a_validator_decline():
    c = case(outcomes=frozenset({"decline"}), reason="data_cannot_support")
    assert judge(c, seen(outcome="decline", reason="data_cannot_support", chart_type=None, render_ok=None,
                         model_outcome="decline"))[0]
    # the model said plot, the validator declined, and the case wanted a decline: that is a pass
    assert judge(c, seen(outcome="decline", reason="data_cannot_support", chart_type=None, render_ok=None))[0]


# ------------------------------------------------------------------------------------------------------------------ CSV
def test_csv_header_order_and_round_trip(tmp_path):
    prompt = 'Sales, by "region"\nsecond line: बार चार्ट'
    c = case(prompt=prompt)
    row = make_row(c, seen(), harness.Metrics(), True, [], "pipeline")
    assert list(row) == COLUMNS
    path = tmp_path / "results.csv"
    with ResultsWriter(str(path)) as writer:
        writer.write(row)
    assert path.read_bytes().startswith(b"\xef\xbb\xbf")  # utf-8-sig: Excel on Windows opens it correctly
    with open(path, encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        assert reader.fieldnames == COLUMNS
        assert next(reader)["prompt"] == prompt


def test_expected_header_is_the_documented_one():
    assert COLUMNS[:5] == ["case_id", "split", "bucket", "dataset", "prompt"] and COLUMNS[-2:] == ["model_configured", "model_served"]
    assert len(COLUMNS) == 34 and len(set(COLUMNS)) == 34


# ------------------------------------------------------------------------------------------- stage timing and tokens
class FakeClient:
    """Stands in for the Anthropic client: sleeps a known time per call and returns fixed replies and token usage."""

    def __init__(self, classify, transforms=(), delays=(0.1, 0.15), usages=None):
        self.replies = {"WireResponse": [to_wire(classify)], "TransformCode": [TransformCode(code=c, output_columns=[]) for c in transforms]}
        self.delays = {"WireResponse": delays[0], "TransformCode": delays[1]}
        self.usages = usages or {"WireResponse": (100, 2000, 0, 50), "TransformCode": (30, 500, 400, 80)}
        self.beta = SimpleNamespace(messages=SimpleNamespace(parse=self.parse))

    def parse(self, **kwargs):
        name = kwargs["output_format"].__name__
        time.sleep(self.delays[name])
        plain, read, write, out = self.usages[name]
        usage = SimpleNamespace(input_tokens=plain, cache_read_input_tokens=read, cache_creation_input_tokens=write, output_tokens=out)
        return SimpleNamespace(parsed_output=self.replies[name].pop(0), usage=usage, stop_reason="end_turn", model="stub-model")


def bar_spec(**kw) -> ChartSpec:
    base = dict(chart_type="bar", title="t", args={"x": "region", "y": "sales"},
                prep=[{"op": "group_by", "by": ["region"], "agg": [{"column": "sales", "func": "sum"}]}])
    return ChartSpec(**{**base, **kw})


@pytest.fixture
def sessions(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "SESSION_ROOT", str(tmp_path / "real_root_must_stay_untouched"))
    with Sessions({"sales": sample_df()}) as s:
        assert config.SESSION_ROOT == s.root != str(tmp_path / "real_root_must_stay_untouched")
        yield s
    assert config.SESSION_ROOT == str(tmp_path / "real_root_must_stay_untouched")
    assert not __import__("os").path.exists(s.root)  # the temp root is deleted afterwards


def slow_render(monkeypatch, seconds):
    original = dispatch.render

    def render(spec, df, transformed=False):
        time.sleep(seconds)
        return original(spec, df, transformed)
    monkeypatch.setattr(dispatch, "render", render)


def test_plot_path_has_no_transform_stage_and_stages_add_up(sessions, monkeypatch):
    slow_render(monkeypatch, 0.1)
    client = FakeClient(ModelResponse(outcome="plot", spec=bar_spec(), headline="Total"))
    observed, metrics = run_pipeline_case(case(), sessions, make_llm=lambda: EvalLLM(client=client))
    assert observed.outcome == "plot" and observed.render_ok is True and observed.headline == "Total"
    stages = metrics.stages
    assert "t_transform_s" not in stages  # not entered: the CSV cell is empty, not 0
    assert 0.1 <= stages["t_understand_s"] < 0.5 and 0.1 <= stages["t_render_s"] < 0.8
    assert abs(stages["t_other_s"]) < 0.05
    assert 0.1 <= metrics.t_model < 0.2 and metrics.api_calls == 1 and metrics.retried is False
    row = make_row(case(), observed, metrics, True, [], "pipeline")
    assert row["t_transform_s"] == "" and row["t_render_s"] != "" and row["transform_retried"] == "false"
    assert row["model_served"] == "stub-model"


def test_transform_path_stages_tokens_and_arithmetic(sessions, monkeypatch):
    slow_render(monkeypatch, 0.1)
    monkeypatch.setattr(sandbox, "run_transform", lambda code, df: (time.sleep(0.1), pd.DataFrame({"region": ["N", "S"], "share": [0.4, 0.6]}))[1])
    spec = bar_spec(args={"x": "region", "y": "share"}, prep=[])
    response = ModelResponse(outcome="plot", spec=spec, needs_transform=True, transform_description="share of sales")
    client = FakeClient(response, transforms=["def transform(df):\n    return df"])
    observed, metrics = run_pipeline_case(case(check="transform"), sessions, make_llm=lambda: EvalLLM(client=client))
    assert observed.outcome == "plot" and observed.needs_transform
    stages = metrics.stages
    assert 0.25 <= stages["t_transform_s"] < 0.6  # model write 0.15 + sandbox 0.1
    assert 0.1 <= stages["t_understand_s"] < 0.5 and abs(stages["t_other_s"]) < 0.05
    assert metrics.api_calls == 2 and 0.25 <= metrics.t_model < 0.4
    row = make_row(case(check="transform"), observed, metrics, True, [], "pipeline")
    assert (row["input_tokens"], row["cache_read_tokens"], row["cache_write_tokens"], row["output_tokens"]) == (130, 2500, 400, 130)
    assert row["input_tokens_total"] == 130 + 2500 + 400 and row["total_tokens"] == 130 + 2500 + 400 + 130
    assert row["cache_state"] == "warm" and row["api_calls"] == 2


def test_cold_cache_and_decline_stage_columns(sessions):
    response = ModelResponse(outcome="decline", reason="off_topic", detail="x")
    client = FakeClient(response, usages={"WireResponse": (500, 0, 9000, 40), "TransformCode": (0, 0, 0, 0)})
    observed, metrics = run_pipeline_case(case(outcomes=frozenset({"decline"}), reason="off_topic"), sessions,
                                          make_llm=lambda: EvalLLM(client=client))
    row = make_row(case(), observed, metrics, True, [], "pipeline")
    assert observed.outcome == "decline" and row["cache_state"] == "cold"
    assert row["t_transform_s"] == "" and row["t_render_s"] == "" and row["t_understand_s"] != ""
    assert abs(float(row["t_other_s"])) < 0.05


def test_stage_times_split_the_run_at_the_events():
    events = [("understanding", 1.0), ("preparing", 3.0), ("retrying", 5.0), ("rendering", 6.0)]
    out = stage_times(events, 0.0, 7.0)
    assert out == {"t_understand_s": 3.0, "t_transform_s": 3.0, "t_render_s": 1.0, "t_other_s": 0.0}
    assert stage_times([("understanding", 1.0)], 0.0, 2.0) == {"t_understand_s": 2.0, "t_other_s": 0.0}
    failed = stage_times([("preparing", 2.0)], 0.0, 5.0)  # transform failed twice: no rendering
    assert failed["t_transform_s"] == 3.0 and "t_render_s" not in failed


def test_eval_llm_counts_calls_even_when_one_fails():
    class Boom:
        beta = SimpleNamespace(messages=SimpleNamespace(parse=lambda **kw: (_ for _ in ()).throw(RuntimeError("down"))))
    llm = EvalLLM(client=Boom())
    with pytest.raises(Exception):
        llm.classify("hi", {"rows": 1, "columns": []})
    assert llm.calls == 1 and llm.model_seconds >= 0


# ---------------------------------------------------------------------------------------------------------- summary.md
def fabricated_csv(tmp_path):
    rows = []
    for i, (bucket, ok) in enumerate([("bar", True), ("bar", False), ("pie", True), ("off_topic", True), ("injection", False)]):
        c = case(case_id=f"{i:03d}-x", bucket=bucket, split=["original", "tuning", "holdout"][i % 3], prompt=f"prompt | {i}")
        observed = seen() if ok else seen(outcome="decline", reason="off_topic", chart_type=None, render_ok=None, model_outcome="decline")
        metrics = harness.Metrics(api_calls=1, usage={"input_tokens": 10, "cache_read_input_tokens": 100 * (i % 2),
                                                      "cache_creation_input_tokens": 0, "output_tokens": 5}, t_total=1.0 + i, t_model=0.5)
        metrics.stages = {"t_understand_s": 0.9, "t_render_s": 0.1 + i, "t_other_s": 0.0}
        passed, reasons = judge(c, observed)
        rows.append(make_row(c, observed, metrics, passed, reasons, "pipeline"))
    path = tmp_path / "results.csv"
    with ResultsWriter(str(path)) as writer:
        for row in rows:
            writer.write(row)
    return path


def test_report_regenerates_summary_from_a_csv(tmp_path):
    path = fabricated_csv(tmp_path)
    target = report.main(str(path))
    text = open(target, encoding="utf-8").read()
    for heading in ("## 1. Pass rate", "## 2. Pass rate by bucket", "## 3. Failures", "## 4. Tokens", "## 5. Time", "## 6. How time is measured"):
        assert heading in text
    assert "| bar | 1/2 (50%) |" in text and "| scatter_polar | n/a |" in text  # all 37 chart types are listed
    assert "001-x" in text and "outcome_mismatch" in text and "prompt \\| 1" in text  # a failure row, pipes escaped
    assert "cold" in text and "warm" in text
    summary = report.build_summary(report.read_rows(str(path)))
    assert summary["pass"]["overall"] == {"passed": 3, "total": 5, "rate": 0.6}
    assert summary["pass"]["splits"]["original"]["total"] == 2
    assert summary["tokens"]["totals"]["total_tokens"] == 5 * 15 + 100 * 2

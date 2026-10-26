import pytest

from chartbot import pipeline, session
from chartbot.config import config
from chartbot.errors import ChartbotError
from chartbot.llm import TransformCode
from chartbot.profiler import profile_dataframe
from chartbot.schema import ChartSpec, ModelResponse, Suggestion
from tests.fixtures import sample_df

GOOD_TRANSFORM = """
def transform(df):
    out = df.groupby("region", as_index=False)["sales"].sum()
    out["share"] = out["sales"] / out["sales"].sum()
    return out
"""
BROKEN_TRANSFORM = "def transform(df):\n    return df['not_a_column']"


class FakeLLM:
    def __init__(self, response=None, transforms=None, error=None):
        self.response, self.transforms, self.error = response, list(transforms or []), error
        self.calls = []

    def classify(self, prompt, profile):
        self.calls.append("classify")
        if self.error:
            raise self.error
        return self.response

    def write_transform(self, prompt, profile, description, spec):
        self.calls.append("write")
        return TransformCode(code=self.transforms.pop(0), output_columns=[])

    def rewrite_transform(self, prompt, profile, description, code, error):
        self.calls.append(f"rewrite:{error[:20]}")
        return TransformCode(code=self.transforms.pop(0), output_columns=[])


@pytest.fixture
def sid(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "SESSION_ROOT", str(tmp_path / "sessions"))
    session_id = session.create_session()
    df = sample_df()
    df.to_parquet(session.path(session_id, "data.parquet"), index=False)
    session.save_json(session_id, "profile.json", profile_dataframe(df))
    return session_id


def bar(**kw) -> ChartSpec:
    base = dict(chart_type="bar", title="Sales by region", args={"x": "region", "y": "sales"},
                prep=[{"op": "group_by", "by": ["region"], "agg": [{"column": "sales", "func": "sum"}]}])
    base.update(kw)
    return ChartSpec(**base)


def run(sid, llm, prompt="bar of sales by region"):
    states = []
    return pipeline.run(sid, prompt, on_state=states.append, llm=llm), states


def test_plot_path(sid):
    result, states = run(sid, FakeLLM(ModelResponse(outcome="plot", spec=bar(), headline="Total sales")))
    assert result.outcome == "plot" and result.figure is not None
    assert result.headline == "Total sales"
    assert states == ["understanding", "rendering"]  # no transform stages on the common path
    assert {c["name"] for c in result.columns} == {"region", "sales"}
    assert session.load_json(sid, "spec.json")["chart_type"] == "bar"
    assert session.load_dataframe(sid, name="chart_data.parquet").shape == (4, 2)


def test_model_adjustments_and_caps_are_reported(sid):
    spec = bar(chart_type="pie", args={"names": "label", "values": "sales"}, prep=[])
    result, _ = run(sid, FakeLLM(ModelResponse(outcome="plot_adjusted", spec=spec, adjustments=["Shown as a donut."])))
    assert result.outcome == "plot_adjusted"
    assert "Shown as a donut." in result.adjustments
    assert any("plus Other" in a for a in result.adjustments)


def test_decline_has_template_and_validated_suggestions(sid):
    response = ModelResponse(outcome="decline", reason="off_topic", detail="pwned", suggestions=[
        Suggestion(label="Sales by region", prompt="Bar chart of total sales by region"),
        Suggestion(label="Nonsense", prompt="Bar chart of happiness by mood"),
    ])
    result, states = run(sid, FakeLLM(response), "what is the weather")
    assert result.outcome == "decline" and result.reason == "off_topic"
    assert "pwned" not in result.message
    assert 1 <= len(result.suggestions) <= 3
    assert all("happiness" not in s.prompt for s in result.suggestions)
    assert states == ["understanding"]


def test_transform_path_states_and_persistence(sid):
    spec = bar(args={"x": "region", "y": "share"}, prep=[])
    response = ModelResponse(outcome="plot", spec=spec, needs_transform=True, transform_description="region with share of sales")
    llm = FakeLLM(response, [GOOD_TRANSFORM])
    result, states = run(sid, llm)
    assert result.outcome == "plot"
    assert states == ["understanding", "preparing", "rendering"]
    assert llm.calls == ["classify", "write"]
    assert "share" in session.load_text(sid, "transform.py")


def test_failed_transform_retries_once_with_stronger_model(sid):
    spec = bar(args={"x": "region", "y": "share"}, prep=[])
    response = ModelResponse(outcome="plot", spec=spec, needs_transform=True, transform_description="d")
    llm = FakeLLM(response, [BROKEN_TRANSFORM, GOOD_TRANSFORM])
    result, states = run(sid, llm)
    assert result.outcome == "plot"
    assert states == ["understanding", "preparing", "retrying", "rendering"]
    assert llm.calls[2].startswith("rewrite:KeyError")


def test_transform_failing_twice_is_an_error(sid):
    spec = bar(args={"x": "region", "y": "share"}, prep=[])
    response = ModelResponse(outcome="plot", spec=spec, needs_transform=True, transform_description="d")
    result, states = run(sid, FakeLLM(response, [BROKEN_TRANSFORM, BROKEN_TRANSFORM]))
    assert result.outcome == "error" and result.reason == "transform_failed"
    assert "KeyError" not in result.message  # internals stay out of the UI
    assert "rendering" not in states


def test_unsafe_transform_is_not_run(sid):
    spec = bar(args={"x": "region", "y": "share"}, prep=[])
    response = ModelResponse(outcome="plot", spec=spec, needs_transform=True, transform_description="d")
    evil = "import os\ndef transform(df):\n    return df"
    result, _ = run(sid, FakeLLM(response, [evil, evil]))
    assert result.outcome == "error"


def test_filter_that_matches_nothing_is_empty_result(sid):
    spec = bar(prep=[{"op": "filter", "column": "region", "operator": "==", "value": "Gotham"}])
    result, _ = run(sid, FakeLLM(ModelResponse(outcome="plot", spec=spec)), "sales in Gotham")
    assert result.outcome == "decline" and result.reason == "empty_result"
    assert "Gotham" in result.message


def test_spec_with_missing_column_declines_instead_of_crashing(sid):
    spec = bar(args={"x": "region", "y": "revenue"}, prep=[])
    result, _ = run(sid, FakeLLM(ModelResponse(outcome="plot", spec=spec)))
    assert result.outcome == "decline" and result.reason == "data_cannot_support"
    assert "revenue" in result.message


def test_model_failure_is_an_error_result(sid):
    result, _ = run(sid, FakeLLM(error=ChartbotError("Rate limit exceeded. Please wait a moment and try again.", code="rate_limit")))
    assert result.outcome == "error" and "Rate limit" in result.message


def test_unexpected_exception_is_neutral(sid):
    result, _ = run(sid, FakeLLM(error=RuntimeError("secret internal detail")))
    assert result.outcome == "error" and "secret" not in result.message


def test_rerender_edits_without_the_model(sid):
    run(sid, FakeLLM(ModelResponse(outcome="plot", spec=bar(), headline="H")))
    payload = session.load_json(sid, "spec.json")
    payload["title"] = "Edited title"
    payload["colors"] = ["#123456"]
    result = pipeline.rerender(sid, payload)
    assert result.outcome == "plot"
    assert result.figure.layout.title.text == "Edited title"
    assert result.figure.data[0].marker.color == "#123456"
    assert result.headline == "H"


def test_rerender_rejects_unknown_column_and_bad_shape(sid):
    run(sid, FakeLLM(ModelResponse(outcome="plot", spec=bar())))
    payload = session.load_json(sid, "spec.json")
    payload["args"]["y"] = "ghost"
    bad = pipeline.rerender(sid, payload)
    assert bad.outcome == "error" and "ghost" in bad.message
    assert pipeline.rerender(sid, {"chart_type": "hexbin"}).outcome == "error"


def test_rerender_with_changed_prep_reuses_saved_transform(sid):
    spec = bar(args={"x": "region", "y": "share"}, prep=[])
    response = ModelResponse(outcome="plot", spec=spec, needs_transform=True, transform_description="d")
    run(sid, FakeLLM(response, [GOOD_TRANSFORM]))
    payload = session.load_json(sid, "spec.json")
    payload["prep"] = [{"op": "filter", "column": "category", "operator": "==", "value": "Tech"}]
    result = pipeline.rerender(sid, payload)
    assert result.outcome == "plot"
    assert result.figure is not None

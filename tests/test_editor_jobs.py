import time

import pytest

from chartbot import editor, jobs, session
from chartbot.config import config
from chartbot.profiler import profile_dataframe
from chartbot.schema import CHART_TYPES, ChartSpec, ModelResponse
from tests.fixtures import sample_df
from tests.test_pipeline import FakeLLM, bar


def test_every_chart_type_has_editor_roles():
    assert set(editor.ROLES) == set(CHART_TYPES)
    assert all(role in editor.ROLE_TITLES for roles in editor.ROLES.values() for role, _ in roles)


def test_editor_roles_are_valid_args():
    from chartbot.schema import Args
    assert all(role in Args.model_fields for roles in editor.ROLES.values() for role, _ in roles)


def spec():
    return bar().model_dump(exclude_none=True)


def test_apply_form_changes_columns_title_colours_labels():
    new = editor.apply_form(spec(), "bar", " New title ", "#FF0000; blue", "Region", "", {"x": "region", "y": "sales", "color": "category"})
    assert new["title"] == "New title"
    assert new["colors"] == ["#FF0000", "blue"]
    assert new["args"] == {"x": "region", "y": "sales", "color": "category"}
    assert new["labels"] == {"x": "Region"}
    ChartSpec.model_validate(new)


def test_apply_form_clearing_a_picker_removes_the_arg():
    base = spec()
    base["args"]["color"] = "category"
    new = editor.apply_form(base, "bar", "t", None, None, None, {"x": "region", "y": "sales", "color": None})
    assert "color" not in new["args"] and "colors" not in new


def test_changing_chart_type_drops_options_of_the_old_type():
    base = spec()
    base["args"]["barmode"] = "group"
    new = editor.apply_form(base, "pie", "t", None, None, None, {"names": "region", "values": "sales"})
    assert new["chart_type"] == "pie"
    assert new["args"] == {"names": "region", "values": "sales"}


def test_same_type_keeps_advanced_options():
    base = spec()
    base["args"]["barmode"] = "group"
    new = editor.apply_form(base, "bar", "t", None, None, None, {"x": "region", "y": "sales"})
    assert new["args"]["barmode"] == "group"


def test_json_view_errors_are_readable():
    with pytest.raises(ValueError) as info:
        editor.parse_json_spec('{"chart_type": ')
    assert "not valid" in str(info.value)
    with pytest.raises(ValueError):
        editor.parse_json_spec("[1]")
    assert editor.parse_json_spec(editor.spec_json(spec()))["chart_type"] == "bar"


@pytest.fixture
def sid(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "SESSION_ROOT", str(tmp_path / "sessions"))
    session_id = session.create_session()
    df = sample_df()
    df.to_parquet(session.path(session_id, "data.parquet"), index=False)
    session.save_json(session_id, "profile.json", profile_dataframe(df))
    return session_id


def wait_done(sid, run_id, timeout=30):
    end = time.time() + timeout
    while time.time() < end:
        status = jobs.poll(sid, run_id)
        if status["status"] == "done":
            return status
        time.sleep(0.05)
    raise AssertionError("job did not finish")


def test_job_reports_progress_then_result(sid):
    gate = {}

    class SlowLLM(FakeLLM):
        def classify(self, prompt, profile):
            time.sleep(0.4)
            return super().classify(prompt, profile)

    run_id = jobs.start(sid, "bar of sales by region", llm=SlowLLM(ModelResponse(outcome="plot", spec=bar())))
    first = jobs.poll(sid, run_id)
    assert first["status"] == "running" and first["label"]
    done = wait_done(sid, run_id)
    result = done["result"]
    assert result["outcome"] == "plot" and result["spec"]["chart_type"] == "bar"
    import json
    assert json.loads(result["figure"])["layout"]["title"]["text"] == "Sales by region"


def test_job_decline_has_no_figure(sid):
    run_id = jobs.start(sid, "weather", llm=FakeLLM(ModelResponse(outcome="decline", reason="off_topic")))
    result = wait_done(sid, run_id)["result"]
    assert result["outcome"] == "decline" and result["figure"] is None and result["message"]


def test_poll_missing_session(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "SESSION_ROOT", str(tmp_path / "s"))
    assert jobs.poll("0" * 32, "abc")["status"] == "missing"


def test_job_reports_total_input_tokens(sid):
    class CountingLLM(FakeLLM):
        usage = {"input_tokens": 28, "cache_read_input_tokens": 8000, "cache_creation_input_tokens": 300, "output_tokens": 116}

    run_id = jobs.start(sid, "bar of sales by region", llm=CountingLLM(ModelResponse(outcome="plot", spec=bar())))
    assert wait_done(sid, run_id)["usage"] == {"input_tokens": 8328, "output_tokens": 116}


def test_job_without_a_token_count_reports_none(sid):
    run_id = jobs.start(sid, "bar of sales by region", llm=FakeLLM(ModelResponse(outcome="plot", spec=bar())))
    assert wait_done(sid, run_id)["usage"] is None

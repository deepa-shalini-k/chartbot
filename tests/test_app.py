"""Callback tests: the real Dash endpoints driven through Flask's test client, with the model faked."""
import io
import json
import re
import time

import pytest

import app as appmodule
from chartbot import pipeline, session
from chartbot.config import config
from chartbot.schema import ModelResponse, Suggestion
from tests.fixtures import sample_df
from tests.test_pipeline import FakeLLM, bar

# Components created at run time by callbacks (pattern-matched or rendered inside results)
DYNAMIC_IDS = {"suggestion", "role"}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "SESSION_ROOT", str(tmp_path / "sessions"))
    return appmodule.app.server.test_client()


def _layout_ids(node, found=None):
    found = found if found is not None else set()
    cid = getattr(node, "id", None)
    if isinstance(cid, str):
        found.add(cid)
    children = getattr(node, "children", None)
    if isinstance(children, (list, tuple)):
        for child in children:
            _layout_ids(child, found)
    elif children is not None and not isinstance(children, (str, int, float)):
        _layout_ids(children, found)
    return found


def _ref_ids(client):
    deps = client.get("/_dash-dependencies").get_json()
    refs = set()

    def add(item):
        i = item["id"]
        if isinstance(i, str):
            refs.add(i)
        else:
            parsed = json.loads(i) if isinstance(i, str) else i
            refs.add(parsed["type"])

    for d in deps:
        for item in d["inputs"] + d["state"]:
            add(item)
        for out_id, _ in _split_output(d["output"]):
            refs.add(out_id)
    return refs


def test_every_callback_id_exists_in_the_layout(client):
    layout_ids = _layout_ids(appmodule.app.layout)
    missing = {r for r in _ref_ids(client) if r not in layout_ids and r not in DYNAMIC_IDS and not r.startswith("{")}
    assert not missing, f"callbacks reference ids that are not in the layout: {missing}"


def test_layout_has_no_duplicate_ids():
    ids = []

    def walk(node):
        cid = getattr(node, "id", None)
        if isinstance(cid, str):
            ids.append(cid)
        children = getattr(node, "children", None)
        if isinstance(children, (list, tuple)):
            for c in children:
                walk(c)
        elif children is not None and not isinstance(children, (str, int, float)):
            walk(children)

    walk(appmodule.app.layout)
    assert len(ids) == len(set(ids)), [i for i in ids if ids.count(i) > 1]


def test_prompt_is_disabled_until_a_file_is_attached():
    textarea = next(c for c in _all(appmodule.app.layout) if getattr(c, "id", None) == "prompt-textarea")
    button = next(c for c in _all(appmodule.app.layout) if getattr(c, "id", None) == "submit-button")
    assert textarea.disabled is True and button.disabled is True


def _all(node):
    yield node
    children = getattr(node, "children", None)
    if isinstance(children, (list, tuple)):
        for c in children:
            yield from _all(c)
    elif children is not None and not isinstance(children, (str, int, float)):
        yield from _all(children)


def upload_csv(client, df=None):
    buffer = io.BytesIO()
    (df if df is not None else sample_df()).to_csv(buffer, index=False)
    res = client.post("/upload", data=buffer.getvalue(), headers={"X-Filename": "sales%20data.csv"})
    assert res.status_code == 200, res.get_json()
    return res.get_json()


def _split_output(key: str) -> list[tuple[str, str]]:
    parts = key[2:-2].split("...") if key.startswith("..") else [key]
    return [tuple(p.rsplit(".", 1)) for p in parts]


def call(client, outputs: list[tuple[str, str]], inputs: list, state: list, changed: str):
    """Invoke a Dash callback the way the browser does. Duplicate outputs carry an @hash suffix, so look the key up."""
    wanted = list(outputs)
    for dep in client.get("/_dash-dependencies").get_json():
        parts = _split_output(dep["output"])
        first = inputs[0]
        first_id = first[0]["id"] if isinstance(first, list) else first["id"]
        dep_first = dep["inputs"][0]["id"]
        if [(i, p.split("@")[0]) for i, p in parts] == wanted and (dep_first == first_id or isinstance(first_id, dict)):
            body = {
                "output": dep["output"],
                "outputs": [{"id": i, "property": p} for i, p in parts] if len(parts) > 1 else {"id": parts[0][0], "property": parts[0][1]},
                "inputs": inputs, "state": state, "changedPropIds": [changed],
            }
            res = client.post("/_dash-update-component", json=body)
            assert res.status_code == 200, res.get_data(as_text=True)[:500]
            return res.get_json()["response"]
    raise AssertionError(f"no callback with outputs {wanted}")


def test_upload_returns_session_and_name_is_decoded(client):
    body = upload_csv(client)
    assert session.exists(body["session_id"]) and body["filename"] == "sales data.csv" and body["rows"] == 120


def test_upload_error_message_is_shown_to_the_user(client):
    res = client.post("/upload", data=b"a,b\n", headers={"X-Filename": "x.csv"})
    assert res.status_code == 400 and "no data rows" in res.get_json()["error"]


def test_start_run_then_poll_to_a_chart(client, monkeypatch):
    spec_response = ModelResponse(outcome="plot", spec=bar(), headline="Total sales by region")
    monkeypatch.setattr(pipeline, "LLM", lambda: FakeLLM(spec_response))
    sess = upload_csv(client)

    started = call(
        client,
        [("run-store", "data"), ("poll", "disabled"), ("run-status", "children"), ("run-status", "style"),
         ("result-section", "style"), ("prompt-textarea", "value")],
        [{"id": "submit-button", "property": "n_clicks", "value": 1}, 
         [{"id": {"type": "suggestion", "index": 0}, "property": "n_clicks", "value": 0}]],
        [{"id": "prompt-textarea", "property": "value", "value": "Bar chart of total sales by region"},
         {"id": "session-store", "property": "data", "value": sess},
         {"id": "suggestions-store", "property": "data", "value": None},
         {"id": "run-store", "property": "data", "value": None}],
        "submit-button.n_clicks",
    )
    assert started["poll"]["disabled"] is False
    run = started["run-store"]["data"]
    assert run["prompt"] == "Bar chart of total sales by region"

    outputs = [("run-status", "children"), ("run-status", "style"), ("poll", "disabled"), ("usage-store", "data")] + [(i, p) for i, p in appmodule.RESULT_OUTPUT_IDS]
    deadline, response = time.time() + 30, None
    while time.time() < deadline:
        response = call(client, outputs, [{"id": "poll", "property": "n_intervals", "value": 1}],
                        [{"id": "run-store", "property": "data", "value": run}, {"id": "session-store", "property": "data", "value": sess}],
                        "poll.n_intervals")
        if response["poll"]["disabled"] is True:
            break
        time.sleep(0.1)
    assert response["poll"]["disabled"] is True
    assert response["chart-graph"]["figure"]["layout"]["title"]["text"] == "Sales by region"
    assert response["editor-chart-type"]["value"] == "bar"
    assert json.loads(response["spec-json"]["value"])["chart_type"] == "bar"
    assert response["result-section"]["style"] == {"display": "block"}
    assert response["run-status"]["style"] == {"display": "none"}


def test_missing_upload_gives_a_clear_message(client):
    started = call(
        client,
        [("run-store", "data"), ("poll", "disabled"), ("run-status", "children"), ("run-status", "style"),
         ("result-section", "style"), ("prompt-textarea", "value")],
        [{"id": "submit-button", "property": "n_clicks", "value": 1}, 
         [{"id": {"type": "suggestion", "index": 0}, "property": "n_clicks", "value": 0}]],
        [{"id": "prompt-textarea", "property": "value", "value": "Bar chart"}, {"id": "session-store", "property": "data", "value": {"session_id": "0" * 32}},
         {"id": "suggestions-store", "property": "data", "value": None}, {"id": "run-store", "property": "data", "value": None}],
        "submit-button.n_clicks",
    )
    assert started["poll"]["disabled"] is True
    assert "expired" in json.dumps(started["run-status"]["children"])


def test_apply_json_with_bad_json_keeps_the_chart(client):
    outputs = [(i, p) for i, p in appmodule.RESULT_OUTPUT_IDS]
    response = call(client, outputs, [{"id": "apply-json", "property": "n_clicks", "value": 1}],
                    [{"id": "spec-json", "property": "value", "value": "{not json"},
                     {"id": "session-store", "property": "data", "value": {"session_id": "0" * 32}}],
                    "apply-json.n_clicks")
    assert "not valid" in json.dumps(response["edit-error"]["children"])
    assert "chart-graph" not in response  # untouched


def test_reset_deletes_the_upload(client):
    sess = upload_csv(client)
    call(client,
         [("session-store", "data"), ("run-store", "data"), ("poll", "disabled"), ("prompt-textarea", "value"),
          ("run-status", "style"), ("result-section", "style"), ("upload-status", "style")],
         [{"id": "new-chart-button", "property": "n_clicks", "value": 1}],
         [{"id": "session-store", "property": "data", "value": sess}], "new-chart-button.n_clicks")
    assert not session.exists(sess["session_id"])


def test_decline_renders_suggestions_as_buttons():
    values = appmodule._result_values({
        "outcome": "decline", "message": "No.", "suggestions": [{"label": "A", "prompt": "Bar chart of x"}], "columns": [], "adjustments": []})
    suggestions_view = values[appmodule.RESULT_OUTPUT_IDS.index(("result-suggestions", "children"))]
    buttons = [c for c in _all(suggestions_view) if getattr(c, "id", None) and isinstance(c.id, dict)]
    assert [b.id["index"] for b in buttons] == [0]


def test_error_result_says_how_to_retry():
    values = appmodule._result_values({"outcome": "error", "message": "Rate limit exceeded.", "suggestions": [], "columns": [], "adjustments": []})
    from plotly.utils import PlotlyJSONEncoder
    assert "Visualise" in json.dumps(values[appmodule.RESULT_OUTPUT_IDS.index(("result-message", "children"))], cls=PlotlyJSONEncoder)


def test_every_input_of_a_callback_exists_in_the_initial_layout(client):
    """Dash does not fire a callback when any of its Inputs is missing from the layout, so none may be created later."""
    layout_ids = _layout_ids(appmodule.app.layout)
    for dep in client.get("/_dash-dependencies").get_json():
        for item in dep["inputs"]:
            ident = item["id"]
            if isinstance(ident, str) and not ident.startswith("{"):
                assert ident in layout_ids, f"Input {ident} is only created at run time, so its callback would never fire"


def _prepared_session(client, monkeypatch):
    monkeypatch.setattr(pipeline, "LLM", lambda: FakeLLM(ModelResponse(outcome="plot", spec=bar())))
    sess = upload_csv(client)
    result = pipeline.run(sess["session_id"], "bar of sales by region", llm=FakeLLM(ModelResponse(outcome="plot", spec=bar())))
    assert result.ok
    return sess, result.spec.model_dump(exclude_none=True), result.columns


def test_apply_form_redraws_without_a_model_call(client, monkeypatch):
    sess, spec, _ = _prepared_session(client, monkeypatch)

    def boom(*a, **k):
        raise AssertionError("the editor must not call the model")
    monkeypatch.setattr(pipeline, "LLM", boom)
    values = appmodule.apply_form(1, "bar", "Retitled", "#0072B2", "Region", "Total", ["region", "sales", None],
                                  [{"type": "role", "role": r} for r in ("x", "y", "color")], spec, sess)
    out = dict(zip(appmodule.RESULT_OUTPUT_IDS, values))
    assert out[("chart-graph", "figure")]["layout"]["title"]["text"] == "Retitled"
    assert json.loads(out[("spec-json", "value")])["colors"] == ["#0072B2"]


def test_apply_form_with_unknown_column_reports_error(client, monkeypatch):
    sess, spec, _ = _prepared_session(client, monkeypatch)
    values = appmodule.apply_form(1, "bar", "t", None, None, None, ["region", "ghost"], [{"type": "role", "role": r} for r in ("x", "y")], spec, sess)
    out = dict(zip(appmodule.RESULT_OUTPUT_IDS, values))
    assert "ghost" in json.dumps(out[("edit-error", "children")].to_plotly_json())


def test_role_pickers_list_post_prep_columns_only(client, monkeypatch):
    _, spec, columns = _prepared_session(client, monkeypatch)
    grid = appmodule.build_role_pickers("bar", columns, spec)
    selects = [c for c in _all(grid) if isinstance(getattr(c, "id", None), dict)]
    assert selects and all(set(c.data) == {"region", "sales"} for c in selects)  # `category`, `units` etc. were aggregated away

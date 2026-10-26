"""Tracing: the decorator and context manager, no-op mode, propagation across threads and the pipeline, and the viewer."""
import glob
import json
import threading
from types import SimpleNamespace

import pandas as pd
import pytest

from chartbot import jobs, llm, pipeline, prompts, session, trace_view, tracing
from chartbot.config import config
from chartbot.errors import TransformError
from chartbot.schema import ModelResponse
from chartbot.tracing import traced
from tests.fixtures import sample_df
from tests.test_llm import FakeClient, bar_spec
from tests.test_pipeline import BROKEN_TRANSFORM, GOOD_TRANSFORM, FakeLLM, bar, sid  # noqa: F401 (sid is a fixture)


@pytest.fixture
def trace_dir(tmp_path, monkeypatch):
    path = tmp_path / "trace"
    monkeypatch.setenv(tracing.ENV_VAR, str(path))
    return path


def read_spans(directory):
    spans = []
    for file in sorted(glob.glob(str(directory / "*.jsonl"))):
        with open(file, encoding="utf-8") as handle:
            spans += [json.loads(line) for line in handle]
    return spans


def by_stage(spans):
    return {s["stage"]: s for s in spans}


# --- tests never touch the real trace directory ---------------------------------------------------------------------

def test_tracing_is_off_by_default_under_pytest():
    import os
    assert os.environ.get(tracing.ENV_VAR) is None and not tracing.enabled()


def test_pytest_refuses_a_trace_dir_inside_the_repo_logs_folder(monkeypatch):
    import os
    for inside in (os.path.join(tracing.REPO_LOGS, "traces"), tracing.REPO_LOGS,
                   os.path.join(tracing.REPO_LOGS, "..", "logs", "smoke")):
        monkeypatch.setenv(tracing.ENV_VAR, inside)
        with pytest.raises(tracing.TraceConfigError, match="real traces"):
            tracing.enabled()
        with pytest.raises(tracing.TraceConfigError):
            with traced("x"):
                pass


def test_pytest_allows_a_tmp_path_trace_dir(trace_dir):
    assert tracing.enabled() and tracing.trace_dir() == str(trace_dir)


def test_real_trace_folder_is_untouched_by_a_traced_run(sid, trace_dir):
    """The session fixture in conftest.py fails the whole run if logs/traces/ changes; this checks the same thing directly."""
    import os
    from tests.conftest import REAL_TRACES, _snapshot
    before = _snapshot(REAL_TRACES)
    pipeline.run(sid, "x", llm=FakeLLM(ModelResponse(outcome="plot", spec=bar())))
    assert read_spans(trace_dir) and _snapshot(REAL_TRACES) == before
    assert not os.path.commonpath([str(trace_dir), tracing.REPO_LOGS]) == tracing.REPO_LOGS


# --- decorator and context manager ---------------------------------------------------------------------------------

def test_decorator_writes_one_line_with_every_field(trace_dir):
    @traced("prep", inputs=lambda x: {"x": x}, outputs=lambda r: {"result": r})
    def double(x):
        return x * 2

    with tracing.bind("req1"):
        assert double(4) == 8
    [span] = read_spans(trace_dir)
    assert set(span) == {"request_id", "span_id", "stage", "parent", "start", "duration_ms", "outcome", "error", "payload"}
    assert (span["request_id"], span["stage"], span["parent"], span["outcome"], span["error"]) == ("req1", "prep", None, "ok", None)
    assert span["payload"] == {"x": 4, "result": 8}
    assert span["duration_ms"] >= 0
    assert glob.glob(str(trace_dir / "*.jsonl"))[0].endswith(f"{span['start'][:10]}.jsonl")


def test_decorator_preserves_function_metadata(trace_dir):
    @traced("x")
    def documented():
        """doc"""
    assert documented.__name__ == "documented" and documented.__doc__ == "doc"


def test_exception_is_recorded_and_reraised(trace_dir):
    @traced("sandbox")
    def boom():
        raise TransformError("bad code")

    with pytest.raises(TransformError):
        boom()
    [span] = read_spans(trace_dir)
    assert span["outcome"] == "error" and span["error"] == "TransformError: bad code"


def test_nested_spans_link_to_their_parent_and_share_the_request(trace_dir):
    with tracing.bind("req2"):
        with traced("outer") as outer:
            with traced("inner"):
                pass
            with traced("sibling"):
                pass
    spans = by_stage(read_spans(trace_dir))
    assert spans["inner"]["parent"] == spans["sibling"]["parent"] == spans["outer"]["span_id"] == outer.span_id
    assert spans["outer"]["parent"] is None
    assert {s["request_id"] for s in spans.values()} == {"req2"}


def test_context_manager_outcome_and_payload_set_by_the_body(trace_dir):
    with traced("run", prompt="p") as span:
        span.outcome = "decline"
        span.set(reason="underspecified")
        span.payload["extra"] = 1
    [written] = read_spans(trace_dir)
    assert written["outcome"] == "decline" and written["payload"] == {"prompt": "p", "reason": "underspecified", "extra": 1}


def test_payload_serialises_models_frames_and_odd_types(trace_dir):
    with traced("x", spec=bar_spec(), frame=sample_df(), tags={"a"}, raw=b"abc"):
        pass
    payload = read_spans(trace_dir)[0]["payload"]
    assert payload["spec"]["chart_type"] == "bar"
    assert payload["frame"]["shape"][0] == len(sample_df()) and payload["frame"]["head"]
    assert payload["tags"] == ["a"] and payload["raw"] == "<3 bytes>"


def test_broken_payload_builder_does_not_break_the_function(trace_dir):
    @traced("x", inputs=lambda: 1 / 0)
    def fine():
        return "ok"
    assert fine() == "ok"
    assert "ZeroDivisionError" in read_spans(trace_dir)[0]["payload"]["payload_error"]


def test_unwritable_trace_dir_never_breaks_the_request(tmp_path, monkeypatch):
    blocker = tmp_path / "file"
    blocker.write_text("not a directory")
    monkeypatch.setenv(tracing.ENV_VAR, str(blocker / "sub"))
    with traced("x"):
        pass  # no exception


def test_concurrent_spans_write_whole_lines(trace_dir):
    def work():
        for _ in range(25):
            with traced("t", blob="x" * 5000):
                pass
    threads = [threading.Thread(target=work) for _ in range(4)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert len(read_spans(trace_dir)) == 100


# --- no-op mode ----------------------------------------------------------------------------------------------------

def test_unset_trace_dir_is_a_noop(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv(tracing.ENV_VAR, raising=False)
    monkeypatch.chdir(tmp_path)

    @traced("prep", inputs=lambda x: pytest.fail("builders must not run"), outputs=lambda r: pytest.fail("nor this"))
    def f(x):
        return x + 1

    with tracing.bind("r"):
        assert f(1) == 2
        with traced("ctx", a=1) as span:
            span.set(b=2)
            span.outcome = "whatever"
            span.payload["c"] = 3
    assert not tracing.enabled()
    assert list(tmp_path.iterdir()) == []
    captured = capsys.readouterr()
    assert captured.out == "" and captured.err == ""


def test_noop_still_propagates_exceptions(monkeypatch):
    monkeypatch.delenv(tracing.ENV_VAR, raising=False)
    with pytest.raises(ValueError):
        with traced("x"):
            raise ValueError("boom")


def test_tracing_prints_nothing_when_enabled(trace_dir, capsys):
    with traced("x", a=1):
        pass
    captured = capsys.readouterr()
    assert captured.out == "" and captured.err == ""


# --- request id propagation ----------------------------------------------------------------------------------------

def test_threads_do_not_inherit_context_but_capture_and_restore_do(trace_dir):
    seen = {}

    def bare():
        seen["bare"] = tracing.current_request_id()

    def carried(snapshot):
        with tracing.restore(snapshot):
            seen["carried"] = tracing.current_request_id()
            with traced("child"):
                pass

    with tracing.bind("req3"), traced("parent") as parent:
        snapshot = tracing.capture()
        for target, args in ((bare, ()), (carried, (snapshot,))):
            thread = threading.Thread(target=target, args=args)
            thread.start()
            thread.join()
    assert seen == {"bare": None, "carried": "req3"}
    child = by_stage(read_spans(trace_dir))["child"]
    assert child["request_id"] == "req3" and child["parent"] == parent.span_id


def test_request_id_of_reads_the_session_store_shape():
    assert tracing.request_id_of({"session_id": "s", "request_id": "abc"}) == "abc"
    assert tracing.request_id_of({"session_id": "s"}) is None
    assert tracing.request_id_of(None) is None


# --- pipeline, jobs, upload and model call -------------------------------------------------------------------------

def test_pipeline_run_traces_every_stage_under_one_request(sid, trace_dir):
    session.save_json(sid, "meta.json", {"filename": "t.csv", "request_id": "reqP"})
    response = ModelResponse(outcome="plot", spec=bar(), needs_transform=True, transform_description="share")
    result = pipeline.run(sid, "bar of sales by region", llm=FakeLLM(response, [BROKEN_TRANSFORM, GOOD_TRANSFORM]))
    assert result.ok
    spans = read_spans(trace_dir)
    assert {s["request_id"] for s in spans} == {"reqP"}
    stages = [s["stage"] for s in spans]
    assert stages.count("sandbox") == 2 and {"prep", "transform", "render", "validate", "run"} <= set(stages)
    named = by_stage(spans)
    run_id = named["run"]["span_id"]
    assert named["run"]["parent"] is None and named["run"]["outcome"] == "plot"
    assert named["transform"]["parent"] == run_id and named["transform"]["payload"]["retried"] is True
    assert named["render"]["parent"] == run_id and named["validate"]["parent"] == named["render"]["span_id"]
    failed = [s for s in spans if s["stage"] == "sandbox" and s["outcome"] == "error"]
    assert len(failed) == 1 and failed[0]["parent"] == named["transform"]["span_id"]
    assert named["run"]["payload"]["prompt"] == "bar of sales by region"


def test_handled_error_result_marks_the_run_span_as_error(sid, trace_dir):
    from chartbot.errors import ChartbotError
    pipeline.run(sid, "x", llm=FakeLLM(error=ChartbotError("down", code="timeout")))
    run = by_stage(read_spans(trace_dir))["run"]
    assert run["outcome"] == "error" and run["error"].startswith("timeout")


def test_spec_edit_is_traced(sid, trace_dir):
    pipeline.run(sid, "x", llm=FakeLLM(ModelResponse(outcome="plot", spec=bar())))
    spec = bar().model_dump(exclude_none=True)
    spec["title"] = "Edited"
    with tracing.bind("reqE"):
        assert pipeline.rerender(sid, spec).ok
    edit = [s for s in read_spans(trace_dir) if s["stage"] == "spec_edit"][0]
    assert edit["request_id"] == "reqE" and edit["payload"]["spec"]["title"] == "Edited" and edit["outcome"] == "plot"


def test_job_thread_keeps_request_id_and_parent(sid, trace_dir):
    with tracing.bind("reqJ"), traced("suggestion_click") as click:
        run_id = jobs.start(sid, "bar", llm=FakeLLM(ModelResponse(outcome="plot", spec=bar())))
    for _ in range(300):
        if jobs.poll(sid, run_id)["status"] == "done":
            break
        threading.Event().wait(0.05)
    spans = read_spans(trace_dir)
    run = by_stage(spans)["run"]
    assert run["request_id"] == "reqJ" and run["parent"] == click.span_id


def test_upload_creates_the_request_id_and_traces_profile(trace_dir, tmp_path, monkeypatch):
    import app as appmodule
    monkeypatch.setattr(config, "SESSION_ROOT", str(tmp_path / "sessions"))
    res = appmodule.app.server.test_client().post("/upload", data=b"a,b\n1,2\n3,4\n", headers={"X-Filename": "t.csv"})
    body = res.get_json()
    assert res.status_code == 200 and body["request_id"]
    assert session.load_json(body["session_id"], "meta.json")["request_id"] == body["request_id"]
    spans = read_spans(trace_dir)
    named = by_stage(spans)
    assert {s["request_id"] for s in spans} == {body["request_id"]}
    assert named["profile"]["parent"] == named["upload"]["span_id"] and named["profile"]["payload"]["profile"]["rows"] == 2
    assert named["upload"]["payload"]["filename"] == "t.csv"


def test_rejected_upload_is_an_error_span(trace_dir, tmp_path, monkeypatch):
    import app as appmodule
    monkeypatch.setattr(config, "SESSION_ROOT", str(tmp_path / "sessions"))
    res = appmodule.app.server.test_client().post("/upload", data=b"x", headers={"X-Filename": "t.xlsx"})
    assert res.status_code == 400
    [upload] = read_spans(trace_dir)
    assert upload["outcome"] == "error" and "CSV" in upload["error"]


def test_model_call_records_prompt_response_tokens_and_cache_hit(trace_dir):
    parsed = ModelResponse(outcome="plot", spec=bar_spec(), headline="h")
    client = FakeClient(parsed)
    usage = SimpleNamespace(input_tokens=10, output_tokens=5, cache_read_input_tokens=7, cache_creation_input_tokens=0)
    original = client._parse
    client.beta.messages.parse = lambda **kw: SimpleNamespace(**{**vars(original(**kw)), "usage": usage})
    from chartbot.profiler import profile_dataframe
    llm.LLM(client).classify("bar of sales by region", profile_dataframe(sample_df()))
    span = [s for s in read_spans(trace_dir) if s["stage"] == "sonnet_call"][0]["payload"]
    assert span["purpose"] == "classify" and span["model"] == config.MODEL_MAIN
    assert "bar of sales by region" in span["user"]
    static, profile_block = span["system"]
    assert "text" not in static and len(static["sha256"]) == tracing.HASH_CHARS and static["length"] == len(prompts.system_prompt())
    assert profile_block["profile_ref"] is None and "sha256" not in profile_block  # no request bound in this test
    stored = trace_dir / "prompts" / f"{static['sha256']}.txt"
    assert stored.read_text(encoding="utf-8") == prompts.system_prompt()
    assert span["tokens"] == {"input_tokens": 10, "output_tokens": 5, "cache_read_input_tokens": 7, "cache_creation_input_tokens": 0}
    assert span["cache_hit"] is True
    assert span["parsed_output"]["result"]["outcome"] == "plot" and span["converted"]["spec"]["chart_type"] == "bar"
    assert span["raw_response"] is not None


def test_failed_model_call_still_records_the_request(trace_dir):
    from chartbot.errors import ChartbotError
    client = FakeClient(error=RuntimeError("network"))
    from chartbot.profiler import profile_dataframe
    with pytest.raises(ChartbotError):
        llm.LLM(client).rewrite_transform("p", profile_dataframe(sample_df()), "d", "code", "err")
    span = [s for s in read_spans(trace_dir) if s["stage"] == "opus_retry"][0]
    assert span["stage"] == "opus_retry" and span["outcome"] == "error" and span["payload"]["model"] == config.MODEL_RETRY


# --- viewer --------------------------------------------------------------------------------------------------------

def make_trace(directory):
    """Two requests: A has an upload with a nested profile, then a run with a failed and a retried sandbox."""
    with tracing.bind("aaaa1111"):
        with traced("upload", filename="a.csv"):
            with traced("profile", profile={"rows": 3}):
                pass
        with traced("run", prompt="bar of sales by region") as run:
            with traced("sonnet_call", purpose="classify", user="SECRET-PROMPT"):
                pass
            with traced("sandbox"):
                pass
            run.outcome = "plot"
        try:
            with traced("opus_retry"):
                raise RuntimeError("model down")
        except RuntimeError:
            pass
    with tracing.bind("bbbb2222"):
        with traced("run", prompt="second request"):
            pass


def test_viewer_lists_recent_requests_newest_first(trace_dir, capsys):
    make_trace(trace_dir)
    assert trace_view.main(["--dir", str(trace_dir)]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[0].startswith("request")
    assert lines[1].startswith("bbbb2222") and "second request" in lines[1]
    assert lines[2].startswith("aaaa1111") and "bar of sales by region" in lines[2]
    columns = lines[2].split()  # id, date, time, spans, total ms, errors
    assert columns[3] == "6" and columns[5] == "1"


def test_viewer_prints_the_stage_tree_with_timings(trace_dir, capsys):
    make_trace(trace_dir)
    assert trace_view.main(["aaaa", "--dir", str(trace_dir)]) == 0  # a prefix is enough
    out = capsys.readouterr().out.splitlines()
    assert out[0] == "request aaaa1111"
    tree = out[1:]
    stages = [line.lstrip("├└─│ ").split()[0] for line in tree]
    assert stages == ["upload", "profile", "run", "sonnet_call", "sandbox", "opus_retry"]
    assert all(" ms" in line for line in tree)
    assert tree[1].startswith("└─ profile") and tree[3].startswith("├─ sonnet_call") and tree[4].startswith("└─ sandbox")
    assert "[plot]" in tree[2] and "[error]" in tree[5] and "RuntimeError: model down" in tree[5]
    assert "SECRET-PROMPT" not in "\n".join(tree)


def test_viewer_full_flag_includes_payloads(trace_dir, capsys):
    make_trace(trace_dir)
    trace_view.main(["aaaa1111", "--dir", str(trace_dir), "--full"])
    out = capsys.readouterr().out
    assert "SECRET-PROMPT" in out and '"rows": 3' in out and '"filename": "a.csv"' in out


def test_viewer_errors_are_clear(trace_dir, tmp_path, capsys, monkeypatch):
    make_trace(trace_dir)
    assert trace_view.main(["zzzz", "--dir", str(trace_dir)]) == 1
    assert trace_view.main(["--dir", str(tmp_path / "missing")]) == 2
    monkeypatch.delenv(tracing.ENV_VAR)
    assert trace_view.main([]) == 2
    err = capsys.readouterr().err
    assert "No single request" in err and "not found" in err and "CHARTBOT_TRACE_DIR" in err


def test_viewer_skips_corrupt_lines_and_handles_an_empty_dir(trace_dir, capsys):
    make_trace(trace_dir)
    next(trace_dir.glob("*.jsonl")).open("a", encoding="utf-8").write('{"half written\n')
    assert trace_view.main(["--dir", str(trace_dir)]) == 0
    assert "aaaa1111" in capsys.readouterr().out
    empty = trace_dir.parent / "empty"
    empty.mkdir()
    assert trace_view.main(["--dir", str(empty)]) == 0
    assert "No traces found" in capsys.readouterr().out


def test_viewer_falls_back_to_ascii_on_a_console_that_cannot_show_box_characters(trace_dir, monkeypatch, capsys):
    make_trace(trace_dir)

    class Cp1252:
        encoding = "cp1252"

    monkeypatch.setattr(trace_view.sys, "stdout", Cp1252())
    assert trace_view._tree_glyphs() == trace_view.ASCII_TREE
    spans = trace_view.group_requests(trace_view.load_spans(str(trace_dir)))["aaaa1111"]
    tree = trace_view.format_tree(spans, full=True, glyphs=trace_view.ASCII_TREE)
    tree.encode("cp1252")  # would raise if any box character were left
    assert "`- profile" in tree


def test_viewer_shows_orphan_spans_as_roots():
    spans = [{"request_id": "r", "span_id": "c", "stage": "child", "parent": "gone", "start": "2026-01-01T00:00:00.000+00:00",
              "duration_ms": 1.0, "outcome": "ok", "error": None, "payload": {}}]
    assert trace_view.format_tree(spans).startswith("child")


# --- payload size: one profile per request, no input rows, prompts by hash ------------------------------------------

class SequenceClient:
    """Answers classify with an envelope that needs a transform, then write_transform with GOOD_TRANSFORM."""

    def __init__(self):
        from chartbot.llm import TransformCode
        from tests.helpers import to_wire
        response = ModelResponse(outcome="plot", spec=bar(), needs_transform=True, transform_description="adds the share")
        self.queue = [to_wire(response), TransformCode(code=GOOD_TRANSFORM, output_columns=["region", "sales", "share"])]
        self.beta = SimpleNamespace(messages=SimpleNamespace(parse=self._parse))

    def _parse(self, **kwargs):
        return SimpleNamespace(parsed_output=self.queue.pop(0), stop_reason="end_turn", usage=None)


def upload_ten_rows(tmp_path, monkeypatch):
    import app as appmodule
    monkeypatch.setattr(config, "SESSION_ROOT", str(tmp_path / "sessions"))
    rows = "\n".join(f"{r},{i}" for i, r in enumerate(["N", "S", "E", "W", "N", "S", "E", "W", "N", "S"], start=1))
    res = appmodule.app.server.test_client().post("/upload", data=f"region,sales\n{rows}\n".encode(), headers={"X-Filename": "t.csv"})
    return res.get_json()


def full_run(trace_dir, tmp_path, monkeypatch, runs=1):
    body = upload_ten_rows(tmp_path, monkeypatch)
    for _ in range(runs):
        with tracing.bind(body["request_id"]):
            result = pipeline.run(body["session_id"], "bar of sales by region", llm=llm.LLM(SequenceClient()))
        assert result.ok
    return body, read_spans(trace_dir)


def test_a_full_run_records_one_profile_per_request(trace_dir, tmp_path, monkeypatch):
    body, spans = full_run(trace_dir, tmp_path, monkeypatch, runs=2)
    holders = [s for s in spans if "profile" in s["payload"]]
    assert [s["stage"] for s in holders] == ["profile"] and holders[0]["request_id"] == body["request_id"]
    profile_text = json.dumps(holders[0]["payload"]["profile"], ensure_ascii=False)
    for span in spans:
        if span is not holders[0]:
            text = json.dumps(span["payload"], ensure_ascii=False)
            assert profile_text not in text and "<dataset_profile>" not in text, span["stage"]
    assert {"sonnet_call", "sandbox", "transform", "prep"} <= {s["stage"] for s in spans}


def test_spans_refer_to_the_profile_by_request_id(trace_dir, tmp_path, monkeypatch):
    body, spans = full_run(trace_dir, tmp_path, monkeypatch)
    for span in spans:
        if span["stage"] in ("prep", "transform", "sandbox"):
            assert span["payload"]["profile_ref"] == body["request_id"] == span["request_id"]
    classify, write = [s["payload"] for s in spans if s["stage"] == "sonnet_call"]
    assert classify["purpose"] == "classify" and write["purpose"] == "write_transform"
    assert [b.get("profile_ref") for b in classify["system"]] == [None, body["request_id"]]
    assert "[dataset profile omitted: see the profile span of request" in write["user"]  # the pointer replaces the profile text
    assert "bar of sales by region" in write["user"]  # the rest of the prompt stays


def test_prep_transform_and_sandbox_log_input_shape_and_output_head_only(trace_dir, tmp_path, monkeypatch):
    _, spans = full_run(trace_dir, tmp_path, monkeypatch)
    checked = 0
    for span in spans:
        if span["stage"] not in ("prep", "transform", "sandbox"):
            continue
        payload = span["payload"]
        assert set(payload["input"]) == {"shape", "dtypes"}, span["stage"]  # no input rows
        assert set(payload["output"]) == {"shape", "dtypes", "head"} and len(payload["output"]["head"]) <= 3
        checked += 1
    assert checked == 3
    assert [s for s in spans if s["stage"] == "prep"][0]["payload"]["input"]["shape"] == [10, 2]


def test_system_prompts_are_stored_once_and_referenced_by_hash(trace_dir, tmp_path, monkeypatch):
    _, spans = full_run(trace_dir, tmp_path, monkeypatch, runs=2)
    calls = [s for s in spans if s["stage"] == "sonnet_call"]
    hashes = {b["sha256"] for s in calls for b in s["payload"]["system"] if "sha256" in b}
    files = sorted(p.stem for p in (trace_dir / "prompts").glob("*.txt"))
    assert files == sorted(hashes) and len(files) == 2  # the classify prompt and the transform prompt
    assert all("text" not in b for s in calls for b in s["payload"]["system"])
    stat = {p: p.stat().st_mtime_ns for p in (trace_dir / "prompts").glob("*.txt")}
    tracing.prompt_ref(prompts.system_prompt())  # same process, same prompt: the file is not rewritten
    assert {p: p.stat().st_mtime_ns for p in (trace_dir / "prompts").glob("*.txt")} == stat


def test_a_prompt_file_that_already_exists_is_left_alone(trace_dir):
    folder = trace_dir / "prompts"
    folder.mkdir(parents=True)
    ref = tracing.prompt_ref("hello")
    (folder / f"{ref['sha256']}.txt").write_text("edited by hand", encoding="utf-8")
    tracing._stored_prompts.clear()
    assert tracing.prompt_ref("hello") == ref
    assert (folder / f"{ref['sha256']}.txt").read_text(encoding="utf-8") == "edited by hand"


def test_viewer_full_resolves_profile_and_prompt_references_once(trace_dir, capsys):
    with tracing.bind("rrrr9999"):
        with traced("profile", profile={"rows": 3, "marker": "PROFILE-MARK"}):
            pass
        system = [{"type": "text", **tracing.prompt_ref("SYSTEM TEXT line1\nline2")},
                  {"type": "text", "profile_ref": "rrrr9999", "length": 5}]
        for _ in range(2):
            with traced("sonnet_call", system=system):
                pass
    assert trace_view.main(["rrrr", "--dir", str(trace_dir)]) == 0
    short = capsys.readouterr().out
    assert "SYSTEM TEXT" not in short and "PROFILE-MARK" not in short and len(short.splitlines()) == 4
    assert trace_view.main(["rrrr", "--dir", str(trace_dir), "--full"]) == 0
    out = capsys.readouterr().out
    assert out.count("SYSTEM TEXT line1") == 1 and out.count("line2") == 1  # resolved, and only the first time
    assert out.count('"marker": "PROFILE-MARK"') == 2  # the profile span's own payload, plus the single resolution


def test_viewer_says_so_when_a_reference_cannot_be_resolved(trace_dir, capsys):
    with tracing.bind("rrrr8888"):
        with traced("sonnet_call", system=[{"sha256": "0" * 16, "length": 3}, {"profile_ref": "rrrr8888", "length": 1}]):
            pass
    trace_view.main(["rrrr8888", "--dir", str(trace_dir), "--full"])
    out = capsys.readouterr().out
    assert "not found" in out and "no profile span" in out


def test_sandbox_span_records_where_the_time_went(trace_dir):
    from chartbot import sandbox
    sandbox.run_transform(GOOD_TRANSFORM, sample_df())
    with pytest.raises(TransformError):
        sandbox.run_transform("def transform(df):\n    return df['nope']", sample_df())
    ok, failed = [s["payload"] for s in read_spans(trace_dir) if s["stage"] == "sandbox"]
    phases = {"write_input", "process_start", "imports", "load_input", "run", "serialise", "child_wall"}
    assert phases <= set(ok["timings_ms"]) and "read_result_ms" in ok
    assert all(ok["timings_ms"][k] >= 0 for k in phases)
    assert {"process_start", "imports", "load_input", "child_wall"} <= set(failed["timings_ms"])  # a failed run still reports

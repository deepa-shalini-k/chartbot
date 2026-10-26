"""Run the pipeline in a background thread and expose its progress through files in the session directory.

A Dash callback must return quickly for the UI to show live states, and with several gunicorn workers the polling request
may land on a different process than the one running the job, so state lives on the shared disk, not in memory.
"""
import threading
import uuid
from typing import Optional

from chartbot import pipeline, session, tracing
from chartbot.llm import LLM


def _file(run_id: str) -> str:
    return f"run_{run_id}.json"


def _write(session_id: str, run_id: str, payload: dict) -> None:
    session.save_json(session_id, _file(run_id), payload)


def serialise(result: pipeline.Result) -> dict:
    return {
        "outcome": result.outcome,
        "reason": result.reason,
        "message": result.message,
        "headline": result.headline,
        "adjustments": result.adjustments,
        "suggestions": [s.model_dump() for s in result.suggestions],
        "columns": result.columns,
        "prompt": result.prompt,
        "seconds": round(result.seconds, 2),
        "spec": result.spec.model_dump(exclude_none=True) if result.spec else None,
        "figure": result.figure.to_json() if result.figure is not None else None,
    }


def _work(session_id: str, run_id: str, prompt: str, llm: Optional[LLM], trace_context) -> None:
    with tracing.restore(trace_context):  # a new thread starts without the callback's request id and parent span
        _work_traced(session_id, run_id, prompt, llm)


def _work_traced(session_id: str, run_id: str, prompt: str, llm: Optional[LLM]) -> None:
    def on_state(state: str) -> None:
        _write(session_id, run_id, {"status": "running", "state": state, "label": pipeline.STATE_LABELS.get(state, state)})

    try:
        result = pipeline.run(session_id, prompt, on_state=on_state, llm=llm)
        payload = {"status": "done", "result": serialise(result)}
    except Exception:  # pipeline.run does not raise, but a serialisation failure must not leave the UI waiting
        payload = {"status": "done", "result": {"outcome": "error", "message": "Something went wrong while building your chart. Please try again.", "adjustments": [], "suggestions": [], "columns": []}}
    try:
        _write(session_id, run_id, payload)
    except OSError:  # the session expired while the job ran
        pass


def start(session_id: str, prompt: str, llm: Optional[LLM] = None) -> str:
    """Begin a run and return its id. The first state is written before returning so polls never see nothing."""
    run_id = uuid.uuid4().hex
    _write(session_id, run_id, {"status": "running", "state": "starting", "label": pipeline.STATE_LABELS["understanding"]})
    threading.Thread(target=_work, args=(session_id, run_id, prompt, llm, tracing.capture()), daemon=True).start()
    return run_id


def poll(session_id: str, run_id: str) -> dict:
    """Current status: {"status": "running", "label": ...}, {"status": "done", "result": {...}} or {"status": "missing"}."""
    if not session.exists(session_id):
        return {"status": "missing"}
    try:
        return session.load_json(session_id, _file(run_id))
    except (FileNotFoundError, ValueError):
        return {"status": "running", "state": "starting", "label": pipeline.STATE_LABELS["understanding"]}

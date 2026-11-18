"""The whole run: classify, prep or transform, validate, render. The UI calls run() and rerender() only."""
import logging
import time
from dataclasses import dataclass, field
from typing import Callable, Optional

import pandas as pd
import plotly.graph_objects as go

from chartbot import messages, prep, sandbox, session, suggestions, tracing
from chartbot.config import config
from chartbot.errors import ChartbotError, EmptyResult, RecipeError, SpecInvalid, TransformError
from chartbot.llm import LLM, friendly_error
from chartbot.recipes import dispatch
from chartbot.schema import ChartSpec, ModelResponse, Suggestion
from chartbot.tracing import traced

logger = logging.getLogger(__name__)

# Processing states, emitted only when the pipeline actually enters the stage
UNDERSTANDING = "understanding"
PREPARING = "preparing"
RETRYING = "retrying"
RENDERING = "rendering"
STATE_LABELS = {
    "reading": "Reading your data",
    UNDERSTANDING: "Understanding your request",
    PREPARING: "Preparing the data",
    RETRYING: "Retrying with a stronger model",
    RENDERING: "Rendering",
}

StateCallback = Callable[[str], None]


@dataclass
class Result:
    outcome: str  # plot | plot_adjusted | decline | error
    spec: Optional[ChartSpec] = None
    figure: Optional[go.Figure] = None
    headline: Optional[str] = None
    adjustments: list[str] = field(default_factory=list)
    reason: Optional[str] = None
    message: Optional[str] = None
    suggestions: list[Suggestion] = field(default_factory=list)
    columns: list[dict] = field(default_factory=list)  # post-prep columns for the editor's pickers
    prompt: Optional[str] = None
    seconds: float = 0.0

    @property
    def ok(self) -> bool:
        return self.outcome in ("plot", "plot_adjusted")


def _noop(_: str) -> None:
    pass


def _columns_of(df: pd.DataFrame) -> list[dict]:
    def kind(series: pd.Series) -> str:
        if pd.api.types.is_datetime64_any_dtype(series):
            return "datetime"
        if pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series):
            return "numeric"
        return "text"
    return [{"name": str(c), "kind": kind(df[c])} for c in df.columns]


def _decline(reason: str, detail: Optional[str], profile: dict, model_suggestions: list[Suggestion], prompt: str) -> Result:
    return Result(
        outcome="decline", reason=reason, message=messages.decline_message(reason, detail),
        suggestions=suggestions.finalise(model_suggestions, profile), prompt=prompt,
    )


def _error(error: ChartbotError, prompt: str) -> Result:
    message = error.message if error.code in ("rate_limit", "timeout", "auth", "not_configured") else messages.ERROR_MESSAGE
    if error.code in ("auth", "not_configured"):
        message = messages.SERVICE_MESSAGE
    return Result(outcome="error", reason=error.code, message=message, prompt=prompt)


def _run_transform(llm: LLM, prompt: str, profile: dict, response: ModelResponse, df: pd.DataFrame,
                   on_state: StateCallback) -> tuple[pd.DataFrame, str]:
    """Sonnet writes transform(df); on failure Opus rewrites it once. Returns the data and the code that worked."""
    with traced("transform", description=response.transform_description, input=tracing.frame_meta(df),
                profile_ref=tracing.profile_ref()) as span:
        on_state(PREPARING)
        written = llm.write_transform(prompt, profile, response.transform_description, response.spec)
        span.set(code=written.code, retried=False)
        try:
            data, code = sandbox.run_transform(written.code, df), written.code
        except TransformError as first:
            logger.info("Transform failed (%s); retrying with %s", first, config.MODEL_RETRY)
            on_state(RETRYING)
            span.set(retried=True, first_error=str(first))
            rewritten = llm.rewrite_transform(prompt, profile, response.transform_description, written.code, str(first))
            span.set(code=rewritten.code)
            data, code = sandbox.run_transform(rewritten.code, df), rewritten.code
        span.set(output=data)
        return data, code


def _persist(session_id: str, spec: ChartSpec, data: pd.DataFrame, transform_code: Optional[str], prompt: str,
             headline: Optional[str], adjustments: list[str]) -> None:
    session.save_json(session_id, "spec.json", spec.model_dump(exclude_none=True))
    session.save_json(session_id, "run.json", {"prompt": prompt, "headline": headline, "adjustments": adjustments})
    if transform_code is not None:
        session.save_text(session_id, "transform.py", transform_code)
    data.to_parquet(session.path(session_id, "chart_data.parquet"), index=False)


def _render(spec: ChartSpec, data: pd.DataFrame, on_state: StateCallback, transformed: bool = False) -> tuple[go.Figure, list[str]]:
    on_state(RENDERING)
    with traced("render", spec=spec, data=data) as span:
        figure, notes = dispatch.render(spec, data, transformed)
        span.set(notes=notes, figure={"traces": [t.type for t in figure.data]})
        if tracing.enabled():  # measurement only: jobs.serialise does the real conversion after this stage
            began = time.perf_counter()
            figure.to_json()
            span.payload.setdefault("timings_ms", {})["ui_conversion"] = round((time.perf_counter() - began) * 1000, 2)
        return figure, notes


def _describe(span, result: "Result") -> None:
    """Record a Result on the span that produced it. A handled `error` result still marks the span as an error."""
    span.outcome = result.outcome
    if result.outcome == "error":
        span.error = f"{result.reason}: {result.message}"
    span.set(result={
        "outcome": result.outcome, "reason": result.reason, "message": result.message, "headline": result.headline,
        "adjustments": result.adjustments, "suggestions": result.suggestions, "spec": result.spec,
    })


def run(session_id: str, user_prompt: str, on_state: StateCallback = _noop, llm: Optional[LLM] = None) -> Result:
    """One prompt in, one Result out. Never raises: failures become `error` or `decline` results."""
    with tracing.bind_session(session_id), traced("run", prompt=user_prompt.strip()) as span:
        result = _run(session_id, user_prompt, on_state, llm)
        _describe(span, result)
        return result


def _run(session_id: str, user_prompt: str, on_state: StateCallback, llm: Optional[LLM]) -> Result:
    started = time.time()
    llm = llm or LLM()
    prompt = user_prompt.strip()
    try:
        session.touch(session_id)
        profile = session.load_json(session_id, "profile.json")
        on_state(UNDERSTANDING)
        response = llm.classify(prompt, profile)
        if response.outcome == "decline":
            result = _decline(response.reason, response.detail, profile, response.suggestions, prompt)
        else:
            result = _build_chart(session_id, prompt, profile, response, llm, on_state)
    except ChartbotError as error:
        result = _error(error, prompt)
    except Exception as error:  # last line of defence: the user sees a neutral message, the log keeps the cause
        logger.exception("Unhandled pipeline failure")
        result = _error(friendly_error(error), prompt)
    result.seconds = time.time() - started
    return result


def _repair(llm: LLM, prompt: str, profile: dict, error: SpecInvalid) -> Optional[ModelResponse]:
    """One more model call, only after a spec was rejected: it sees what was wrong and answers again. None if it cannot help."""
    ask = getattr(llm, "repair", None)
    if ask is None or not error.repairable:
        return None
    problem = "; ".join(error.errors[:3])
    with traced("repair", problem=problem) as span:
        try:
            fixed = ask(prompt, profile, problem)
        except ChartbotError as failure:
            span.set(failed=str(failure))
            return None
        span.set(outcome=fixed.outcome)
        return fixed if fixed.outcome in ("plot", "plot_adjusted") and fixed.spec is not None else None


def _build_chart(session_id: str, prompt: str, profile: dict, response: ModelResponse, llm: LLM,
                 on_state: StateCallback, repaired: bool = False) -> Result:
    spec = response.spec
    if response.needs_transform:
        spec.prep = prep.before_transform(spec.prep)  # the transform reads the uploaded columns, so no group_by or top_n runs first
    try:
        data = prep.run_prep(session.load_dataframe(session_id), spec.prep)
        transform_code = None
        if response.needs_transform:
            data, transform_code = _run_transform(llm, prompt, profile, response, data, on_state)
        figure, notes = _render(spec, data, on_state, transform_code is not None)
    except EmptyResult as error:
        return _decline("empty_result", str(error), profile, response.suggestions, prompt)
    except TransformError as error:
        logger.warning("Transform failed twice: %s", error)
        return Result(outcome="error", reason="transform_failed", message=messages.ERROR_MESSAGE, prompt=prompt)
    except SpecInvalid as error:
        logger.info("Spec rejected: %s", error)
        fixed = None if repaired else _repair(llm, prompt, profile, error)
        if fixed is not None:
            return _build_chart(session_id, prompt, profile, fixed, llm, on_state, repaired=True)
        return _decline("data_cannot_support", "; ".join(error.errors[:3]), profile, response.suggestions, prompt)
    except RecipeError as error:
        if error.code == "data_cannot_support":
            return _decline("data_cannot_support", error.message, profile, response.suggestions, prompt)
        return Result(outcome="error", reason=error.code, message=messages.ERROR_MESSAGE, prompt=prompt)

    adjustments = list(response.adjustments) + notes
    outcome = "plot_adjusted" if adjustments else "plot"
    _persist(session_id, spec, data, transform_code, prompt, response.headline, adjustments)
    return Result(
        outcome=outcome, spec=spec, figure=figure, headline=response.headline, adjustments=adjustments,
        columns=_columns_of(data), prompt=prompt,
    )


def rerender(session_id: str, spec_payload: dict, on_state: StateCallback = _noop) -> Result:
    """Editor path: validate an edited spec and redraw. No model call. Raises nothing; errors come back as messages."""
    with tracing.bind_session(session_id), traced("spec_edit", spec=spec_payload) as span:
        result = _rerender(session_id, spec_payload, on_state)
        _describe(span, result)
        return result


def _rerender(session_id: str, spec_payload: dict, on_state: StateCallback) -> Result:
    started = time.time()
    try:
        spec = ChartSpec.model_validate(spec_payload)
    except Exception as error:
        return Result(outcome="error", reason="invalid_spec", message=f"The spec is not valid: {_short(error)}")
    try:
        session.touch(session_id)
        data = _data_for(session_id, spec)
        figure, notes = _render(spec, data, on_state, bool(session.load_text(session_id, "transform.py")))
    except (SpecInvalid, EmptyResult, RecipeError, TransformError) as error:
        text = "; ".join(error.errors[:3]) if isinstance(error, SpecInvalid) else error.message
        return Result(outcome="error", reason=error.code, message=text, spec=spec)
    except Exception:
        logger.exception("Re-render failed")
        return Result(outcome="error", reason="render_failed", message=messages.ERROR_MESSAGE, spec=spec)
    run_info = _load_run(session_id)
    session.save_json(session_id, "spec.json", spec.model_dump(exclude_none=True))
    adjustments = notes
    return Result(
        outcome="plot_adjusted" if adjustments else "plot", spec=spec, figure=figure, headline=run_info.get("headline"),
        adjustments=adjustments, columns=_columns_of(data), prompt=run_info.get("prompt"), seconds=time.time() - started,
    )


def _short(error: Exception) -> str:
    text = str(error).strip().splitlines()
    return " ".join(text[:2])[:300] if text else type(error).__name__


def _load_run(session_id: str) -> dict:
    try:
        return session.load_json(session_id, "run.json")
    except (FileNotFoundError, ValueError):
        return {}


def _data_for(session_id: str, spec: ChartSpec) -> pd.DataFrame:
    """The post-prep frame. Reuse the saved one when the prep is unchanged; otherwise redo prep and any saved transform."""
    try:
        saved = ChartSpec.model_validate(session.load_json(session_id, "spec.json"))
    except (FileNotFoundError, ValueError):
        saved = None
    if saved is not None and saved.prep == spec.prep:
        return session.load_dataframe(session_id, name="chart_data.parquet")
    data = prep.run_prep(session.load_dataframe(session_id), spec.prep)
    code = session.load_text(session_id, "transform.py")
    return sandbox.run_transform(code, data) if code else data

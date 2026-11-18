"""Local-only stage tracing: one JSON line per span in $CHARTBOT_TRACE_DIR/<date>.jsonl, nothing on the terminal.

Unset CHARTBOT_TRACE_DIR and every call here is a cheap no-op. Spans are written when they end, so children precede their
parent in the file; trace_view rebuilds the tree from `span_id` and `parent`. Payloads hold full inputs and outputs, which
include user data and prompts, so the trace directory must stay on the machine (logs/ is gitignored).

    @traced("prep", inputs=lambda df, steps: {"steps": steps}, outputs=lambda out: {"rows": len(out)})
    def run_prep(df, steps): ...

    with traced("render") as span:
        span.payload["notes"] = notes
        span.outcome = "plot_adjusted"
"""
import contextvars
import datetime as dt
import functools
import hashlib
import json
import logging
import os
import sys
import threading
import time
import uuid
from contextlib import contextmanager
from dataclasses import dataclass, field, is_dataclass, asdict
from typing import Any, Callable, Optional

logger = logging.getLogger(__name__)

ENV_VAR = "CHARTBOT_TRACE_DIR"
FRAME_HEAD_ROWS = 3  # a DataFrame in a payload is its shape, dtypes and first rows, never the whole frame
PROMPT_DIR = "prompts"  # under the trace directory: <sha256 prefix>.txt, one file per distinct system prompt
HASH_CHARS = 16

_request_id: contextvars.ContextVar[Optional[str]] = contextvars.ContextVar("chartbot_request_id", default=None)
_parent_span: contextvars.ContextVar[Optional[str]] = contextvars.ContextVar("chartbot_parent_span", default=None)
_active_span: contextvars.ContextVar = contextvars.ContextVar("chartbot_active_span", default=None)
_write_lock = threading.Lock()
_stored_prompts: set[tuple[str, str]] = set()  # (trace dir, hash) already written by this process


REPO_LOGS = os.path.realpath(os.path.join(os.path.dirname(os.path.dirname(__file__)), "logs"))


class TraceConfigError(RuntimeError):
    """Tracing is pointed somewhere it must not be."""


def _under_pytest() -> bool:
    return "PYTEST_CURRENT_TEST" in os.environ or "pytest" in sys.modules


def _inside(path: str, folder: str) -> bool:
    try:
        return os.path.commonpath([os.path.realpath(path), folder]) == folder
    except ValueError:  # different drives on Windows
        return False


def trace_dir() -> Optional[str]:
    """The trace directory, or None when tracing is off. Tests may never write into the repo's real logs/ folder."""
    directory = os.environ.get(ENV_VAR) or None
    if directory is not None and _under_pytest() and _inside(directory, REPO_LOGS):
        raise TraceConfigError(
            f"{ENV_VAR}={directory} is inside {REPO_LOGS}, which holds real traces. Under pytest, point it at a tmp_path "
            f"directory (tests get it unset by default; see tests/conftest.py)."
        )
    return directory


def enabled() -> bool:
    return trace_dir() is not None


# --- request ids --------------------------------------------------------------------------------------------------

def new_request_id() -> str:
    return uuid.uuid4().hex[:16]


def current_request_id() -> Optional[str]:
    return _request_id.get()


def request_id_of(session_data) -> Optional[str]:
    """The request id kept in Dash's session-store data (set from the upload response)."""
    return session_data.get("request_id") if isinstance(session_data, dict) else None


@contextmanager
def bind(request_id: Optional[str]):
    """Make `request_id` current. A falsy id leaves the current one untouched."""
    if not request_id:
        yield
        return
    token = _request_id.set(request_id)
    try:
        yield
    finally:
        _request_id.reset(token)


def bind_session(session_id: str):
    """Bind the request id saved with the session unless one is already current (callbacks bind it from the store)."""
    if current_request_id() is not None:
        return bind(None)
    from chartbot import session  # local import: session needs config, which needs nothing from here
    try:
        meta = session.load_json(session_id, "meta.json")
    except (OSError, ValueError):
        return bind(None)
    return bind(meta.get("request_id") if isinstance(meta, dict) else None)


def capture() -> tuple[Optional[str], Optional[str]]:
    """Snapshot (request id, parent span) to hand to another thread, which does not inherit context variables."""
    return _request_id.get(), _parent_span.get()


@contextmanager
def restore(snapshot: tuple[Optional[str], Optional[str]]):
    request_id, parent = snapshot
    tokens = (_request_id.set(request_id), _parent_span.set(parent))
    try:
        yield
    finally:
        _parent_span.reset(tokens[1])
        _request_id.reset(tokens[0])


# --- compact payload pieces ---------------------------------------------------------------------------------------

def frame_meta(df) -> dict:
    """What a span records about a DataFrame it was given: shape and dtypes, no rows."""
    return {"shape": list(df.shape), "dtypes": {str(c): str(t) for c, t in df.dtypes.items()}}


def annotate(**values) -> None:
    """Add to the span currently open in this context (for code that runs inside a @traced function). No-op when off."""
    span = _active_span.get()
    if span is not None:
        span.set(**values)


def profile_ref() -> Optional[str]:
    """Stands in for the dataset profile on any span but the one that holds it: the request id to look it up by."""
    return current_request_id()


def prompt_ref(text: str) -> dict:
    """A long, repeated prompt as {sha256, length}. The text goes to <trace dir>/prompts/<sha256>.txt once per process."""
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()[:HASH_CHARS]
    directory = trace_dir()
    if directory is not None and (directory, digest) not in _stored_prompts:
        try:
            folder = os.path.join(directory, PROMPT_DIR)
            target = os.path.join(folder, f"{digest}.txt")
            os.makedirs(folder, exist_ok=True)
            if not os.path.exists(target):
                with open(target, "w", encoding="utf-8", newline="") as handle:
                    handle.write(text)
            _stored_prompts.add((directory, digest))
        except OSError:
            logger.debug("Could not store prompt %s", digest, exc_info=True)
    return {"sha256": digest, "length": len(text)}


# --- spans --------------------------------------------------------------------------------------------------------

@dataclass
class Span:
    stage: str
    request_id: Optional[str] = None
    span_id: str = ""
    parent: Optional[str] = None
    outcome: str = "ok"
    error: Optional[str] = None
    payload: dict = field(default_factory=dict)

    def set(self, **values) -> None:
        self.payload.update(values)


class _NullSpan:
    """Stands in while tracing is off, so callers can set outcome and payload unconditionally."""
    outcome = "ok"
    error = None

    def __init__(self):
        self.payload = {}

    def set(self, **values) -> None:
        pass


def _default(value: Any):
    """json.dumps fallback for the types that show up in payloads."""
    if hasattr(value, "model_dump"):
        try:
            return value.model_dump(mode="json")
        except Exception:
            return repr(value)
    if is_dataclass(value) and not isinstance(value, type):
        return asdict(value)
    if hasattr(value, "to_json") and hasattr(value, "columns") and hasattr(value, "head"):  # DataFrame
        head = json.loads(value.head(FRAME_HEAD_ROWS).to_json(orient="records", date_format="iso", default_handler=str))
        return {"shape": list(value.shape), "dtypes": {str(c): str(t) for c, t in value.dtypes.items()}, "head": head}
    if isinstance(value, (dt.datetime, dt.date)):
        return value.isoformat()
    if isinstance(value, (set, frozenset, tuple)):
        return list(value)
    if isinstance(value, bytes):
        return f"<{len(value)} bytes>"
    if isinstance(value, BaseException):
        return f"{type(value).__name__}: {value}"
    if hasattr(value, "item"):  # numpy scalars
        try:
            return value.item()
        except (ValueError, AttributeError):
            pass
    return repr(value)


def _write(span: Span, started_at: float, duration_ms: float) -> None:
    directory = trace_dir()
    if directory is None:
        return
    try:
        start = dt.datetime.fromtimestamp(started_at, dt.timezone.utc)
        record = {
            "request_id": span.request_id, "span_id": span.span_id, "stage": span.stage, "parent": span.parent,
            "start": start.isoformat(timespec="milliseconds"), "duration_ms": round(duration_ms, 2),
            "outcome": span.outcome, "error": span.error, "payload": span.payload,
        }
        line = json.dumps(record, default=_default, ensure_ascii=False)
        os.makedirs(directory, exist_ok=True)
        with _write_lock, open(os.path.join(directory, f"{start.date().isoformat()}.jsonl"), "a", encoding="utf-8") as handle:
            handle.write(line + "\n")
    except Exception:  # tracing must never break, or even slow, the request it observes
        logger.debug("Could not write trace span %s", span.stage, exc_info=True)


class traced:
    """Both a decorator and a context manager. An exception marks the span `error` and is re-raised unchanged.

    `inputs(*args, **kwargs)` and `outputs(result)` build payload entries when used as a decorator; either may be omitted.
    """

    def __init__(self, stage: str, inputs: Optional[Callable[..., dict]] = None,
                 outputs: Optional[Callable[[Any], dict]] = None, **payload):
        self.stage, self._inputs, self._outputs, self._initial = stage, inputs, outputs, payload
        self._frames: list = []  # a stack, so one instance can be re-entered (recursion, threads of one decorated function)

    def __enter__(self):
        if not enabled():
            span = _NullSpan()
            span.payload.update(self._initial)
            self._frames.append((span, None, None, None))
            return span
        parent = _parent_span.get()
        span = Span(stage=self.stage, request_id=_request_id.get(), span_id=uuid.uuid4().hex[:12], parent=parent,
                    payload=dict(self._initial))
        token = (_parent_span.set(span.span_id), _active_span.set(span))
        self._frames.append((span, time.perf_counter(), time.time(), token))
        return span

    def __exit__(self, exc_type, exc, tb):
        span, began, started_at, token = self._frames.pop()
        if began is None:
            return False
        _parent_span.reset(token[0])
        _active_span.reset(token[1])
        if exc is not None:
            span.outcome = "error"
            span.error = f"{exc_type.__name__}: {exc}"
            cause = exc.__cause__ or exc.__context__
            if cause is not None:  # friendly_error() and RecipeError wrap the real exception; without it a trace says only "model_error"
                span.error += f" (caused by {type(cause).__name__}: {str(cause)[:300]})"
        _write(span, started_at, (time.perf_counter() - began) * 1000)
        return False

    def __call__(self, func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            if not enabled():
                return func(*args, **kwargs)
            with traced(self.stage, **self._initial) as span:
                if self._inputs is not None:
                    span.payload.update(_safely(self._inputs, *args, **kwargs))
                result = func(*args, **kwargs)
                if self._outputs is not None:
                    span.payload.update(_safely(self._outputs, result))
                return result
        return wrapper


def _safely(builder: Callable[..., dict], *args, **kwargs) -> dict:
    """A broken payload builder must not break the traced function."""
    try:
        return builder(*args, **kwargs) or {}
    except Exception as error:
        return {"payload_error": f"{type(error).__name__}: {error}"}

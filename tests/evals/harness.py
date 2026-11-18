"""Running one eval case and turning it into a results.csv row. Eval-only: nothing under chartbot/ is modified.

Two modes (CHARTBOT_EVAL_MODE):
  pipeline  chartbot.pipeline.run(...) per case, on a session created through upload.ingest in a temp SESSION_ROOT
  classify  llm.classify(...) only, then the local render check (the original behaviour)

Cases run strictly one after another, so per-case timings and the prompt cache are not distorted by parallelism.
"""
import csv
import hashlib
import os
import shutil
import tempfile
import time
from dataclasses import dataclass, field

import pandas as pd

from chartbot import pipeline, session, upload
from chartbot.config import config
from chartbot.llm import LLM, USAGE_FIELDS
from tests.evals.judge import PLOT, EvalCase, Observed
from tests.evals.render_path import try_render

COLUMNS = [
    "case_id", "split", "bucket", "dataset", "prompt", "expected_outcomes", "expected_reason", "expected_chart_types",
    "actual_outcome", "actual_reason", "actual_chart_type", "result", "fail_reasons", "detail", "headline_present",
    "needs_transform", "adjustments_count", "api_calls", "input_tokens", "cache_read_tokens", "cache_write_tokens",
    "input_tokens_total", "output_tokens", "total_tokens", "cache_state", "t_total_s", "t_understand_s", "t_transform_s",
    "t_render_s", "t_other_s", "t_model_s", "transform_retried", "model_configured", "model_served",
]
DETAIL_LIMIT = 200


# ----------------------------------------------------------------------------------------------------------- the cases
def build_cases() -> list[EvalCase]:
    from tests.evals.cases import BUCKET, CASES, CHECKS, EXPECTED_CHART, HOLDOUT, STRATUM
    cases = []
    for index, (dataset, prompt, outcomes, reason) in enumerate(CASES):
        split = "original" if BUCKET[prompt] == "original" else ("holdout" if prompt in HOLDOUT else "tuning")
        digest = hashlib.sha1(f"{dataset}\n{prompt}".encode("utf-8")).hexdigest()[:6]
        expected = EXPECTED_CHART.get(prompt)
        cases.append(EvalCase(
            case_id=f"{index:03d}-{digest}", split=split, bucket=STRATUM[prompt], dataset=dataset, prompt=prompt,
            outcomes=frozenset(outcomes), reason=reason, expected_chart=frozenset(expected) if expected else None,
            check=CHECKS.get(prompt),
        ))
    from tests.evals import newcases
    return cases + newcases.eval_cases()  # the bench/cases suite follows the legacy cases; legacy ids and order never change


# ------------------------------------------------------------------------------------------------------ the model, timed
class EvalLLM(LLM):
    """The production LLM plus bookkeeping: API calls, time inside them, the model that answered, the classify response.

    `usage` (token totals over every call) is already kept by LLM._parse. A fresh instance is made for every case.
    """

    def __init__(self, client=None):
        super().__init__(client)
        self.calls = 0
        self.model_seconds = 0.0
        self.served: list[str] = []
        self.last_response = None

    @property
    def client(self):
        real, llm = super().client, self

        class Messages:
            def parse(self, **kwargs):
                response = real.beta.messages.parse(**kwargs)
                model = getattr(response, "model", None)  # the model that answered, which can be the fallback
                if isinstance(model, str):
                    llm.served.append(model)
                return response

        class Beta:
            messages = Messages()

        class Spy:
            beta = Beta()

        return Spy()

    def _parse(self, *args, **kwargs):
        began = time.perf_counter()
        self.calls += 1
        try:
            return super()._parse(*args, **kwargs)
        finally:
            self.model_seconds += time.perf_counter() - began

    def classify(self, user_prompt, profile, note=None):
        self.last_response = super().classify(user_prompt, profile, note=note)
        return self.last_response


@dataclass
class Metrics:
    api_calls: int = 0
    usage: dict = field(default_factory=lambda: {name: 0 for name in USAGE_FIELDS})
    t_total: float = 0.0
    stages: dict = field(default_factory=dict)      # t_understand_s / t_transform_s / t_render_s: absent when not entered
    t_model: float = 0.0
    retried: bool | None = None
    served: list = field(default_factory=list)


def stage_times(events: list[tuple[str, float]], t0: float, t_end: float) -> dict:
    """Split [t0, t_end] at the pipeline's on_state events. Only stages that were entered appear in the result.

    understand: t0 to the first PREPARING or RENDERING event (else t_end)
    transform:  PREPARING to RENDERING (else t_end); absent when PREPARING never fired
    render:     RENDERING to t_end; absent when RENDERING never fired
    other:      total minus the stages present; about 0, which is the check that no time went unaccounted
    """
    first: dict[str, float] = {}
    for state, at in events:
        first.setdefault(state, at)
    preparing, rendering = first.get(pipeline.PREPARING), first.get(pipeline.RENDERING)
    understand_end = preparing if preparing is not None else (rendering if rendering is not None else t_end)
    out = {"t_understand_s": understand_end - t0}
    if preparing is not None:
        out["t_transform_s"] = (rendering if rendering is not None else t_end) - preparing
    if rendering is not None:
        out["t_render_s"] = t_end - rendering
    out["t_other_s"] = (t_end - t0) - sum(out.values())
    return out


def _metrics(llm, t0: float, t_end: float, events=None) -> Metrics:
    metrics = Metrics(api_calls=llm.calls, usage=dict(llm.usage), t_total=t_end - t0, t_model=llm.model_seconds,
                      served=list(llm.served))
    if events is not None:
        metrics.stages = stage_times(events, t0, t_end)
        metrics.retried = any(state == pipeline.RETRYING for state, _ in events)
    return metrics


# ------------------------------------------------------------------------------------------------------------ sessions
class Sessions:
    """One session per dataset, in a temp SESSION_ROOT that replaces the real one for the run and is deleted afterwards.

    Each dataset goes through upload.ingest (CSV, tidy, Parquet, profile), the same path as a real upload, so messy-data
    cases are tidied exactly as an upload would be. The profile can therefore differ slightly from classify mode's
    profile_dataframe(df) on the raw DataFrame.
    """

    def __init__(self, frames: dict[str, pd.DataFrame]):
        self.frames = frames
        self.ids: dict[str, str] = {}
        self.errors: dict[str, str] = {}

    def __enter__(self):
        self.root = tempfile.mkdtemp(prefix="chartbot_eval_")
        self._previous = config.SESSION_ROOT
        config.SESSION_ROOT = self.root
        return self

    def __exit__(self, *exc):
        config.SESSION_ROOT = self._previous
        shutil.rmtree(self.root, ignore_errors=True)

    def get(self, name: str) -> str | None:
        """The session id for a dataset, ingesting it on first use. None (and a recorded error) if ingest refuses it."""
        if name in self.errors:
            return None
        if name not in self.ids:
            session_id = session.create_session()
            source = os.path.join(self.root, f"{name}.csv")
            try:
                self.frames[name].to_csv(source, index=False, encoding="utf-8")
                upload.ingest(source, session_id)
            except Exception as error:
                self.errors[name] = f"{type(error).__name__}: {error}"
                return None
            self.ids[name] = session_id
        return self.ids[name]


# ----------------------------------------------------------------------------------------------------------- run a case
def run_pipeline_case(case: EvalCase, sessions: Sessions, make_llm=EvalLLM) -> tuple[Observed, Metrics]:
    llm = make_llm()
    session_id = sessions.get(case.dataset)
    if session_id is None:
        return Observed(outcome="error", error_code="ingest_failed", detail=sessions.errors[case.dataset]), Metrics()
    events: list[tuple[str, float]] = []
    t0 = time.perf_counter()
    result = pipeline.run(session_id, case.prompt, on_state=lambda state: events.append((state, time.perf_counter())), llm=llm)
    t_end = time.perf_counter()
    response = llm.last_response
    plotted = result.outcome in PLOT
    observed = Observed(
        outcome=result.outcome,
        reason=result.reason if result.outcome == "decline" else None,
        chart_type=result.spec.chart_type if result.spec else None,
        headline=result.headline,
        adjustments=list(result.adjustments),
        needs_transform=bool(response and response.needs_transform),
        colors=list(result.spec.colors or []) if result.spec else [],
        render_ok=(result.figure is not None) if plotted else (False if response and response.outcome in PLOT else None),
        detail=result.message or "",
        model_outcome=response.outcome if response else None,
        error_code=result.reason if result.outcome == "error" else None,
        spec=result.spec, figure=result.figure,
    )
    return observed, _metrics(llm, t0, t_end, events)


def run_classify_case(case: EvalCase, profiles: dict, frames: dict, make_llm=EvalLLM) -> tuple[Observed, Metrics]:
    llm = make_llm()
    t0 = time.perf_counter()
    try:
        response = llm.classify(case.prompt, profiles[case.dataset])
    except Exception as error:  # report, keep going
        return (Observed(outcome="error", error_code=getattr(error, "code", type(error).__name__), detail=str(error)[:DETAIL_LIMIT]),
                _metrics(llm, t0, time.perf_counter()))
    t_end = time.perf_counter()
    render_ok, render_error = None, None
    if response.outcome in PLOT and response.spec is not None:
        if response.needs_transform:
            render_ok = "skipped"  # rendering needs the model-written transform: more model calls
        else:
            render_ok, render_error = try_render(response.spec, frames[case.dataset].copy())
    observed = Observed(
        outcome=response.outcome, reason=response.reason, chart_type=response.spec.chart_type if response.spec else None,
        headline=response.headline, adjustments=list(response.adjustments), needs_transform=response.needs_transform,
        colors=list(response.spec.colors or []) if response.spec else [],
        render_ok=render_ok, detail=render_error or response.detail or "", model_outcome=response.outcome,
    )
    return observed, _metrics(llm, t0, t_end)


# --------------------------------------------------------------------------------------------------------------- rows
def _flag(value: bool) -> str:
    return "true" if value else "false"


def _seconds(value) -> str:
    return "" if value is None else f"{value:.3f}"


def make_row(case: EvalCase, observed: Observed, metrics: Metrics, passed: bool, reasons: list[str], mode: str) -> dict:
    usage = metrics.usage
    plain, read, write, output = (usage["input_tokens"], usage["cache_read_input_tokens"],
                                  usage["cache_creation_input_tokens"], usage["output_tokens"])
    stages = metrics.stages
    row = {
        "case_id": case.case_id, "split": case.split, "bucket": case.bucket, "dataset": case.dataset, "prompt": case.prompt,
        "expected_outcomes": "|".join(sorted(case.outcomes)), "expected_reason": case.reason or "",
        "expected_chart_types": "|".join(sorted(case.expected_chart or [])),
        "actual_outcome": observed.outcome, "actual_reason": observed.reason or "",
        "actual_chart_type": observed.chart_type or "", "result": "PASS" if passed else "FAIL",
        "fail_reasons": ";".join(reasons), "detail": " ".join(observed.detail.split())[:DETAIL_LIMIT],
        "headline_present": _flag(bool(observed.headline)), "needs_transform": _flag(observed.needs_transform),
        "adjustments_count": len(observed.adjustments), "api_calls": metrics.api_calls, "input_tokens": plain,
        "cache_read_tokens": read, "cache_write_tokens": write, "input_tokens_total": plain + read + write,
        "output_tokens": output, "total_tokens": plain + read + write + output, "cache_state": "warm" if read else "cold",
        "t_total_s": _seconds(metrics.t_total), "t_understand_s": _seconds(stages.get("t_understand_s")),
        "t_transform_s": _seconds(stages.get("t_transform_s")), "t_render_s": _seconds(stages.get("t_render_s")),
        "t_other_s": _seconds(stages.get("t_other_s")), "t_model_s": _seconds(metrics.t_model),
        "transform_retried": "" if metrics.retried is None else _flag(metrics.retried),
        "model_configured": config.MODEL_MAIN, "model_served": "|".join(dict.fromkeys(metrics.served)),
    }
    assert list(row) == COLUMNS
    return row


class ResultsWriter:
    """results.csv, written and flushed row by row so a crash or Ctrl-C leaves a usable partial file.

    utf-8-sig so Excel on Windows opens it correctly (Hindi prompts included); csv.DictWriter escapes commas, quotes, newlines.
    """

    def __init__(self, path: str):
        self._handle = open(path, "w", encoding="utf-8-sig", newline="")
        self._writer = csv.DictWriter(self._handle, fieldnames=COLUMNS)
        self._writer.writeheader()
        self._handle.flush()

    def write(self, row: dict) -> None:
        self._writer.writerow(row)
        self._handle.flush()

    def close(self) -> None:
        self._handle.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

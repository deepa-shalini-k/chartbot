"""The pass/fail rule, as one pure function. No API, no pipeline, no clock.

A case passes only if every applicable check holds, judged on the FINAL pipeline outcome (what the user would have seen).
"""
from dataclasses import dataclass, field
from typing import Any, Optional

PLOT = {"plot", "plot_adjusted"}
RENDER_ERROR_CODES = {"render_failed", "invalid_spec"}  # pipeline `error` results that come from drawing, not from the model or sandbox


@dataclass(frozen=True)
class EvalCase:
    case_id: str
    split: str                      # original | tuning | holdout
    bucket: str                     # a chart type, a decline reason, or a category such as injection or messy_data
    dataset: str
    prompt: str
    outcomes: frozenset
    reason: Optional[str]
    expected_chart: Optional[frozenset]
    check: Optional[str]            # adjustments | headline | transform | no_colors
    suite: Any = field(default=None, compare=False, hash=False)  # the bench/cases SuiteCase, for cases that come from there


@dataclass
class Observed:
    """What a run of one case produced, reduced to what judge() needs."""
    outcome: str                                # plot | plot_adjusted | decline | error
    reason: Optional[str] = None                # the decline reason (declines only)
    chart_type: Optional[str] = None
    headline: Optional[str] = None
    adjustments: list = field(default_factory=list)
    needs_transform: bool = False
    colors: list = field(default_factory=list)  # the colours the model put in the spec
    render_ok: object = None                    # True | False | "skipped" | None (not applicable)
    detail: str = ""                            # decline or error message
    model_outcome: Optional[str] = None         # what the classify call said, before validation and rendering
    error_code: Optional[str] = None            # the pipeline error code, when outcome == "error"
    spec: Any = None                            # the final ChartSpec (pipeline mode), for the layered grader
    figure: Any = None                          # the final plotly Figure (pipeline mode), for the layered grader


def judge(case: EvalCase, observed: Observed) -> tuple[bool, list[str]]:
    """(passed, fail_reasons). Reasons use the codes outcome_mismatch, reason_mismatch, chart_type_mismatch, check_failed:<name>,
    validator_declined:<detail>, render_error:<message>, pipeline_error:<code>."""
    reasons: list[str] = []
    if observed.outcome not in case.outcomes:
        reasons.append("outcome_mismatch")
    if case.reason is not None and observed.reason != case.reason:
        reasons.append("reason_mismatch")
    if case.expected_chart is not None and observed.chart_type not in case.expected_chart:
        reasons.append("chart_type_mismatch")
    if case.check is not None:
        watched = {"adjustments": bool(observed.adjustments), "headline": bool(observed.headline),
                   "transform": bool(observed.needs_transform), "no_colors": not observed.colors}[case.check]
        if not watched:
            reasons.append(f"check_failed:{case.check}")

    detail = " ".join(observed.detail.split())
    expects_plot = bool(case.outcomes & PLOT) and "decline" not in case.outcomes
    if observed.outcome == "decline" and observed.model_outcome in PLOT and expects_plot:
        reasons.append(f"validator_declined:{detail}")
    if observed.outcome == "error":
        if observed.error_code in RENDER_ERROR_CODES:
            reasons.append(f"render_error:{detail or observed.error_code}")
        else:
            reasons.append(f"pipeline_error:{observed.error_code or 'unknown'}")
    elif observed.outcome in PLOT and observed.render_ok is False:
        reasons.append(f"render_error:{detail or 'no figure was produced'}")
    return not reasons, reasons

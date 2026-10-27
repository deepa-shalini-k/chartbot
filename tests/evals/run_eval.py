"""Live eval of the classification call. Costs real API calls, so it only runs on request:

    CHARTBOT_EVAL=1 CHARTBOT_EVAL_OUT=bench/eval_expanded.json python -m tests.evals.run_eval

For every plot or plot_adjusted result that needs no model-written transform, the returned spec is also pushed through prep,
validate and render on the case's dataset (no extra API call) and recorded as render_ok; needs_transform results are marked
"skipped", because rendering them needs more model calls.

Every metric is reported three ways: overall, on the tuning set, and on the HOLDOUT set (cases.HOLDOUT). Never tune
chartbot/prompts.py against a holdout failure; see the comment on HOLDOUT in cases.py.

Reports outcome accuracy, reason accuracy (on cases that expect a reason), chart_type_accuracy (on cases in
cases.EXPECTED_CHART), the extra checks in cases.CHECKS (adjustments, headline, needs_transform) and latency. Set
CHARTBOT_EVAL_OUT=path.json to also save every result for a before/after diff (see tests/evals/compare.py).
"""
import json
import os
import sys
import time

from chartbot import llm
from chartbot.profiler import profile_dataframe
from tests.evals.cases import BUCKET, CASES, CHECKS, EXPECTED_CHART, HOLDOUT, datasets
from tests.evals.registry import PLOT
from tests.evals.render_path import try_render


def _rate(flags: list) -> float | None:
    return (sum(bool(f) for f in flags) / len(flags)) if flags else None


def summarise(saved: list[dict]) -> dict:
    """Every metric over a list of saved result rows. Pure: no API, no clock, so it is unit-tested offline."""
    with_reason = [r["reason_ok"] for r in saved if r.get("reason_ok") is not None]
    with_chart = [r["chart_ok"] for r in saved if r.get("chart_ok") is not None]
    times = sorted(r["seconds"] for r in saved)
    rendered = [r["render_ok"] for r in saved if r.get("render_ok") in (True, False)]
    summary = {
        "cases": len(saved),
        "outcome_accuracy": _rate([r["outcome_ok"] for r in saved]),
        "reason_accuracy": _rate(with_reason),
        "chart_type_accuracy": _rate(with_chart),
        "chart_type_cases": len(with_chart),
        "render_ok": _rate(rendered),
        "render_attempted": len(rendered),
        "render_skipped": sum(1 for r in saved if r.get("render_ok") == "skipped"),
        "p50_s": times[len(times) // 2] if times else None,
        "p95_s": times[min(len(times) - 1, int(len(times) * 0.95))] if times else None,
        "checks": {},
    }
    for kind in ("adjustments", "headline", "transform"):
        checked = [r for r in saved if r.get("check") == kind]
        summary["checks"][kind] = f"{sum(bool(r['check_ok']) for r in checked)}/{len(checked)}"
    return summary


def by_split(saved: list[dict]) -> dict:
    """Overall metrics, plus the same metrics for the tuning rows and the holdout rows."""
    summary = summarise(saved)
    summary["splits"] = {name: summarise([r for r in saved if r["split"] == name]) for name in ("tuning", "holdout")}
    return summary


def run(limit: int | None = None) -> dict:
    if os.getenv("CHARTBOT_EVAL") != "1":
        raise SystemExit("Set CHARTBOT_EVAL=1 to run the live eval (it calls the Anthropic API).")
    if hasattr(sys.stdout, "reconfigure"):  # prompts include Hindi; a Windows console would otherwise raise on print
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    frames = datasets()
    profiles = {name: profile_dataframe(df) for name, df in frames.items()}
    model = llm.LLM()
    saved = []
    for dataset, prompt, outcomes, reason in CASES[:limit]:
        started = time.time()
        try:
            result = model.classify(prompt, profiles[dataset])
            got_outcome, got_reason = result.outcome, result.reason
            render_ok, render_error = None, None
            if got_outcome in PLOT and result.spec is not None:
                if result.needs_transform:
                    render_ok = "skipped"
                else:
                    render_ok, render_error = try_render(result.spec, frames[dataset].copy())
            fields = {"headline": result.headline, "needs_transform": result.needs_transform, "adjustments": result.adjustments,
                      "chart_type": result.spec.chart_type if result.spec else None}
        except Exception as error:  # report, keep going
            render_ok, render_error = None, None
            got_outcome, got_reason = f"error:{getattr(error, 'code', type(error).__name__)}", None
            fields = {}
        seconds = time.time() - started
        outcome_ok = got_outcome in outcomes
        reason_ok = None if reason is None else got_reason == reason
        check = CHECKS.get(prompt)
        watched = {"adjustments": fields.get("adjustments"), "headline": fields.get("headline"), "transform": fields.get("needs_transform")}
        check_ok = None if check is None else bool(watched[check])
        expected = EXPECTED_CHART.get(prompt)
        chart_ok = None if expected is None else (got_outcome in PLOT and fields.get("chart_type") in expected)
        saved.append({"dataset": dataset, "prompt": prompt, "split": "holdout" if prompt in HOLDOUT else "tuning",
                      "bucket": BUCKET.get(prompt), "outcome": got_outcome, "reason": got_reason, "outcome_ok": outcome_ok,
                      "reason_ok": reason_ok, "check": check, "check_ok": check_ok, "expected_chart": sorted(expected or []) or None,
                      "chart_ok": chart_ok, "render_ok": render_ok, "render_error": render_error, "seconds": round(seconds, 2), **fields})
        flag = "ok " if outcome_ok and reason_ok is not False and check_ok is not False and chart_ok is not False and render_ok is not False else "BAD"
        print(f"{flag} {seconds:5.1f}s {got_outcome:13} {str(got_reason or fields.get('chart_type') or ''):24} {prompt[:70]}")
    summary = by_split(saved)
    for name, part in (("overall", summary), *summary["splits"].items()):
        print(f"{name:8} {json.dumps({k: (round(v, 3) if isinstance(v, float) else v) for k, v in part.items() if k != 'splits'})}")
    if os.getenv("CHARTBOT_EVAL_OUT"):
        with open(os.environ["CHARTBOT_EVAL_OUT"], "w", encoding="utf-8") as handle:
            json.dump({"summary": summary, "results": saved}, handle, indent=2, ensure_ascii=False)
    return summary


if __name__ == "__main__":
    run(int(sys.argv[1]) if len(sys.argv) > 1 else None)

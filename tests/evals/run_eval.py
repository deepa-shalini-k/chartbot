"""Live eval. Costs real API calls, so it only runs on request:

    CHARTBOT_EVAL=1 CHARTBOT_EVAL_OUT=bench/eval_expanded.json python -m tests.evals.run_eval

CHARTBOT_EVAL_MODE=pipeline (default) runs every case through chartbot.pipeline.run on a session created by upload.ingest in a
temp SESSION_ROOT, so rendering and timing are measured on the real code path. CHARTBOT_EVAL_MODE=classify only calls
llm.classify (the original behaviour, comparable with bench/eval_before.json) plus the local render check below.

Every run writes bench/eval_runs/<UTC timestamp>/results.csv (one row per case, flushed as each finishes), summary.md and
summary.json; see tests/evals/harness.py and report.py. CHARTBOT_EVAL_OUT additionally saves the older results JSON.

Classify mode: for every plot or plot_adjusted result that needs no model-written transform, the returned spec is also pushed
through prep, validate and render on the case's dataset (no extra API call) and recorded as render_ok; needs_transform results are
marked "skipped", because rendering them needs more model calls. Pipeline mode measures the real render instead.

Every metric is reported four ways: overall, on the original set, on the new tuning set, and on the HOLDOUT set (cases.HOLDOUT).
Never tune chartbot/prompts.py against a holdout failure; see the comment on HOLDOUT in cases.py.
"""
import contextlib
import json
import os
import sys
from datetime import datetime, timezone

from chartbot.profiler import profile_dataframe
from tests.evals import report
from tests.evals.cases import datasets
from tests.evals.harness import ResultsWriter, Sessions, build_cases, make_row, run_classify_case, run_pipeline_case
from tests.evals.judge import PLOT, judge

RUNS_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "bench", "eval_runs")
MODES = ("pipeline", "classify")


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
    for kind in ("adjustments", "headline", "transform", "no_colors"):
        checked = [r for r in saved if r.get("check") == kind]
        summary["checks"][kind] = f"{sum(bool(r['check_ok']) for r in checked)}/{len(checked)}"
    return summary


def by_split(saved: list[dict]) -> dict:
    """Overall metrics, plus the same metrics for the original, new-tuning and holdout rows."""
    summary = summarise(saved)
    summary["splits"] = {name: summarise([r for r in saved if r["split"] == name]) for name in report.SPLITS}
    return summary


def legacy_row(case, observed, metrics) -> dict:
    """The row format of the older results JSON, so compare.py and bench/eval_*.json keep working."""
    chart_ok = None if case.expected_chart is None else (observed.outcome in PLOT and observed.chart_type in case.expected_chart)
    watched = {"adjustments": observed.adjustments, "headline": observed.headline, "transform": observed.needs_transform,
               "no_colors": not observed.colors}
    return {
        "dataset": case.dataset, "prompt": case.prompt, "split": case.split, "bucket": case.bucket,
        "outcome": f"error:{observed.error_code}" if observed.outcome == "error" else observed.outcome, "reason": observed.reason,
        "outcome_ok": observed.outcome in case.outcomes,
        "reason_ok": None if case.reason is None else observed.reason == case.reason,
        "check": case.check, "check_ok": None if case.check is None else bool(watched[case.check]),
        "expected_chart": sorted(case.expected_chart or []) or None, "chart_ok": chart_ok, "render_ok": observed.render_ok,
        "render_error": observed.detail if observed.render_ok is False else None, "seconds": round(metrics.t_total, 2),
        "headline": observed.headline, "needs_transform": observed.needs_transform, "adjustments": observed.adjustments,
        "chart_type": observed.chart_type,
    }


def write_summaries(csv_path: str, saved: list[dict], mode: str) -> dict:
    """summary.md and summary.json next to results.csv; returns the summary dict."""
    summary = {"mode": mode, **by_split(saved)}
    if saved:
        summary.update({k: v for k, v in report.build_summary(report.read_rows(csv_path)).items() if k != "cases"})
        report.main(csv_path)
    with open(os.path.join(os.path.dirname(csv_path), "summary.json"), "w", encoding="utf-8") as handle:
        json.dump(summary, handle, indent=2, ensure_ascii=False)
    return summary


def run(limit: int | None = None) -> dict:
    if os.getenv("CHARTBOT_EVAL") != "1":
        raise SystemExit("Set CHARTBOT_EVAL=1 to run the live eval (it calls the Anthropic API).")
    mode = os.getenv("CHARTBOT_EVAL_MODE", "pipeline").strip().lower()
    if mode not in MODES:
        raise SystemExit(f"CHARTBOT_EVAL_MODE must be one of {MODES}, not {mode!r}.")
    if hasattr(sys.stdout, "reconfigure"):  # prompts include Hindi; a Windows console would otherwise raise on print
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    os.environ.pop("CHARTBOT_TRACE_DIR", None)  # tracing off: it would add work inside the timed region
    frames = datasets()
    cases = build_cases()[:limit]
    out_dir = os.path.normpath(os.path.join(RUNS_DIR, datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")))
    os.makedirs(out_dir)
    csv_path = os.path.join(out_dir, "results.csv")
    print(f"mode={mode}  cases={len(cases)}  output={out_dir}")

    saved: list[dict] = []
    try:
        with contextlib.ExitStack() as stack:
            if mode == "pipeline":
                sessions = stack.enter_context(Sessions(frames))
            else:
                profiles = {name: profile_dataframe(df) for name, df in frames.items()}
            writer = stack.enter_context(ResultsWriter(csv_path))
            for case in cases:  # strictly sequential: parallel calls would distort per-case timings and cache behaviour
                if mode == "pipeline":
                    observed, metrics = run_pipeline_case(case, sessions)
                else:
                    observed, metrics = run_classify_case(case, profiles, frames)
                passed, reasons = judge(case, observed)
                writer.write(make_row(case, observed, metrics, passed, reasons, mode))
                saved.append(legacy_row(case, observed, metrics))
                what = observed.reason or observed.chart_type or observed.error_code or ""
                print(f"{'PASS' if passed else 'FAIL'} {metrics.t_total:6.1f}s {observed.outcome:13} {what:24} {case.prompt[:60]}")
                if not passed:
                    print(f"     -> {'; '.join(reasons)[:200]}")
    finally:  # also on Ctrl-C or a crash: the partial CSV still gets its summary
        summary = write_summaries(csv_path, saved, mode)
    for name, part in (("overall", summary), *summary["splits"].items()):
        shown = {k: (round(v, 3) if isinstance(v, float) else v) for k, v in part.items() if k not in ("splits", "pass", "tokens", "timing")}
        print(f"{name:8} {json.dumps(shown)}")
    print("pass", json.dumps({k: v for k, v in summary["pass"].items() if k != "buckets"}))
    if os.getenv("CHARTBOT_EVAL_OUT"):
        with open(os.environ["CHARTBOT_EVAL_OUT"], "w", encoding="utf-8") as handle:
            json.dump({"summary": summary, "results": saved}, handle, indent=2, ensure_ascii=False)
    return summary


if __name__ == "__main__":
    run(int(sys.argv[1]) if len(sys.argv) > 1 else None)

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

from pathlib import Path

from chartbot.profiler import profile_dataframe
from tests.evals import extended, grader, llmjudge, newcases, report, selection
from tests.evals.harness import EvalLLM, ResultsWriter, Sessions, build_cases, make_row, run_classify_case, run_pipeline_case
from tests.evals.judge import PLOT, judge

RUNS_DIR = str(Path(__file__).resolve().parents[2] / "bench" / "eval_runs")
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


def grade_case(case, observed, frames, mode):
    """(passed, reasons, grade): the legacy judge, then for bench/cases the layered grader on top (pipeline mode only)."""
    passed, reasons = judge(case, observed)
    grade = grader.grade(case, observed, frames) if mode == "pipeline" else None
    if case.suite is not None and case.suite.expected.get("allow_error") and observed.outcome == "error":
        reasons = [r for r in reasons if not r.startswith(("pipeline_error", "render_error"))]  # a refusal at upload is the answer
    if grade is not None:
        reasons = reasons + grade.reasons()
        passed = not reasons and grade.passed
    else:
        passed = not reasons
    return passed, reasons, grade


def run(limit: int | None = None, *, chart_types=None, difficulties=None, splits=None, ids=None, source="all",
        include_holdout=False, rerun_failed=None, spread=False, repeat=1, llm_judge=False, runs_dir=None, make_llm=None,
        dry_run=False, mode=None, per_type=None, seed=None) -> dict:
    """Run the selected cases strictly one after another (parallel calls would distort per-case latency and cache behaviour).

    `make_llm` replaces the live model client (tests pass a stub, so no API is needed and the env gate is skipped).
    `repeat` > 1 runs each case that many times back to back: results.csv holds the first run, results_extended.csv the consistency.
    """
    live = make_llm is None
    if not dry_run and live and os.getenv("CHARTBOT_EVAL") != "1":
        raise SystemExit("Set CHARTBOT_EVAL=1 to run the live eval (it calls the Anthropic API).")
    chosen = selection.select(build_cases(), chart_types=chart_types, difficulties=difficulties, splits=splits, ids=ids, source=source,
                              include_holdout=include_holdout, rerun_failed=rerun_failed, limit=limit, spread_types=spread,
                              per_type=per_type, seed=seed)
    if dry_run:
        for case in chosen:
            print(f"{case.case_id:28} {case.split:9} {selection.difficulty_of(case):8} {case.dataset:16} {case.prompt[:70]}")
        print(f"{len(chosen)} cases selected (nothing was run)")
        return {"selected": [c.case_id for c in chosen]}
    mode = (mode or os.getenv("CHARTBOT_EVAL_MODE", "pipeline")).strip().lower()
    if mode not in MODES:
        raise SystemExit(f"CHARTBOT_EVAL_MODE must be one of {MODES}, not {mode!r}.")
    if not chosen:
        raise SystemExit("No cases match those filters.")
    if hasattr(sys.stdout, "reconfigure"):  # prompts include Hindi; a Windows console would otherwise raise on print
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    os.environ.pop("CHARTBOT_TRACE_DIR", None)  # tracing off: it would add work inside the timed region
    frames = newcases.all_datasets()
    factory = make_llm or EvalLLM
    out_dir = Path(os.path.normpath(runs_dir or RUNS_DIR)) / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out_dir.mkdir(parents=True)
    csv_path = out_dir / "results.csv"
    print(f"mode={mode}  cases={len(chosen)}  repeat={repeat}  output={out_dir}")

    saved: list[dict] = []
    try:
        with contextlib.ExitStack() as stack:
            if mode == "pipeline":
                sessions = stack.enter_context(Sessions(frames))
            else:
                profiles = {name: profile_dataframe(df) for name, df in frames.items() if len(df.columns)}
            writer = stack.enter_context(ResultsWriter(str(csv_path)))
            side = stack.enter_context(extended.ExtendedWriter(out_dir / "results_extended.csv"))
            for case in chosen:  # strictly sequential
                runs: list[bool] = []
                for attempt in range(repeat):
                    if mode == "pipeline":
                        observed, metrics = run_pipeline_case(case, sessions, make_llm=factory)
                    else:
                        observed, metrics = run_classify_case(case, profiles, frames, make_llm=factory)
                    passed, reasons, grade = grade_case(case, observed, frames, mode)
                    runs.append(passed)
                    if attempt == 0:
                        first = (observed, metrics, passed, reasons, grade)
                observed, metrics, passed, reasons, grade = first
                writer.write(make_row(case, observed, metrics, passed, reasons, mode))
                scores = None
                if llm_judge and case.suite is not None and case.suite.is_decline and observed.detail:
                    scores = llmjudge.judge_decline(case.prompt, observed.detail, list(frames[case.dataset].columns))
                side.write(extended.make_row(case, grade, passed, scores, runs))
                saved.append(legacy_row(case, observed, metrics))
                what = observed.reason or observed.chart_type or observed.error_code or ""
                flaky = "" if len(set(runs)) == 1 else f"  FLAKY {sum(runs)}/{len(runs)}"
                print(f"{'PASS' if passed else 'FAIL'} {metrics.t_total:6.1f}s {observed.outcome:13} {what:24} {case.case_id:24} {case.prompt[:50]}{flaky}")
                if not passed:
                    print(f"     -> {'; '.join(reasons)[:200]}")
    finally:  # also on Ctrl-C or a crash: the partial CSV still gets its summary
        summary = write_summaries(str(csv_path), saved, mode)
        extended.write_meta(out_dir, mode=mode, cases=len(chosen), repeat=repeat, limit=limit, spread=spread, source=source,
                            chart_types=chart_types, difficulties=difficulties, splits=splits, include_holdout=include_holdout,
                            llm_judge=llm_judge, stub=not live)
    for name, part in (("overall", summary), *summary["splits"].items()):
        shown = {k: (round(v, 3) if isinstance(v, float) else v) for k, v in part.items() if k not in ("splits", "pass", "tokens", "timing")}
        print(f"{name:8} {json.dumps(shown)}")
    print("pass", json.dumps({k: v for k, v in summary["pass"].items() if k != "buckets"}))
    if os.getenv("CHARTBOT_EVAL_OUT"):
        with open(os.environ["CHARTBOT_EVAL_OUT"], "w", encoding="utf-8") as handle:
            json.dump({"summary": summary, "results": saved}, handle, indent=2, ensure_ascii=False)
    summary["run_dir"] = str(out_dir)
    return summary


def build_parser():
    import argparse
    p = argparse.ArgumentParser(prog="python -m tests.evals.run_eval", description="Live eval of ChaRtBot (costs API calls).")
    p.add_argument("limit_positional", nargs="?", type=int, help="same as --limit (kept for the old command line)")
    p.add_argument("--limit", type=int, help="run only the first N selected cases (try 10 first)")
    p.add_argument("--spread", action="store_true", help="order the selection round-robin over chart types, so --limit N touches N types")
    p.add_argument("--per-type", nargs="?", type=int, const=selection.PER_TYPE_DEFAULT, metavar="N",
                   help=f"cheap run: N cases per chart type, one each of easy/medium/hard in turn (bare flag = {selection.PER_TYPE_DEFAULT}); suite cases only")
    p.add_argument("--seed", type=int, help="with --per-type: draw a random case per tier (repeatable for that seed) instead of the first")
    p.add_argument("--chart-type", action="append", dest="chart_types", help="repeatable; a chart type name")
    p.add_argument("--difficulty", action="append", dest="difficulties", help="easy | medium | hard | cvd | decline | legacy (repeatable)")
    p.add_argument("--split", action="append", dest="splits", help="original | tuning | dev | holdout (repeatable)")
    p.add_argument("--ids", help="comma-separated case ids (runs them whatever their split)")
    p.add_argument("--source", choices=["all", "legacy", "suite"], default="all", help="the 276 original cases, the bench/cases suite, or both")
    p.add_argument("--include-holdout", action="store_true", help="holdout cases are skipped unless asked for")
    p.add_argument("--rerun-failed", metavar="RESULTS_CSV", help="run again only the cases that FAILED in that results.csv")
    p.add_argument("--repeat", type=int, default=1, help="run each case N times in a row to measure flakiness (costs N times as much)")
    p.add_argument("--llm-judge", action="store_true", help="also score decline messages with the LLM rubric (one extra call per decline)")
    p.add_argument("--dry-run", action="store_true", help="list the selected cases and stop; no API calls, no env gate")
    return p


def main(argv=None) -> dict:
    a = build_parser().parse_args(argv)
    return run(a.limit if a.limit is not None else a.limit_positional, chart_types=a.chart_types, difficulties=a.difficulties,
               splits=a.splits, ids=[i.strip() for i in a.ids.split(",")] if a.ids else None, source=a.source,
               include_holdout=a.include_holdout, rerun_failed=a.rerun_failed, spread=a.spread, per_type=a.per_type, seed=a.seed, repeat=a.repeat,
               llm_judge=a.llm_judge, dry_run=a.dry_run)


if __name__ == "__main__":
    main()

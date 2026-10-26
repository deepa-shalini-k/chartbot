"""Live eval of the classification call. Costs real API calls, so it only runs on request:

    CHARTBOT_EVAL=1 python -m tests.evals.run_eval

Reports outcome accuracy, reason accuracy (on cases that expect a reason), and latency.
"""
import os
import sys
import time

from chartbot import llm
from chartbot.profiler import profile_dataframe
from tests.evals.cases import CASES, datasets


def run(limit: int | None = None) -> dict:
    if os.getenv("CHARTBOT_EVAL") != "1":
        raise SystemExit("Set CHARTBOT_EVAL=1 to run the live eval (it calls the Anthropic API).")
    profiles = {name: profile_dataframe(df) for name, df in datasets().items()}
    model = llm.LLM()
    rows = []
    for dataset, prompt, outcomes, reason in CASES[:limit]:
        started = time.time()
        try:
            result = model.classify(prompt, profiles[dataset])
            got_outcome, got_reason = result.outcome, result.reason
        except Exception as error:  # report, keep going
            got_outcome, got_reason = f"error:{getattr(error, 'code', type(error).__name__)}", None
        seconds = time.time() - started
        outcome_ok = got_outcome in outcomes
        reason_ok = None if reason is None else got_reason == reason
        rows.append((prompt, got_outcome, got_reason, outcome_ok, reason_ok, seconds))
        flag = "ok " if outcome_ok and reason_ok is not False else "BAD"
        print(f"{flag} {seconds:5.1f}s {got_outcome:13} {str(got_reason or ''):24} {prompt[:70]}")
    with_reason = [r for r in rows if r[4] is not None]
    times = sorted(r[5] for r in rows)
    summary = {
        "cases": len(rows),
        "outcome_accuracy": sum(r[3] for r in rows) / len(rows),
        "reason_accuracy": (sum(r[4] for r in with_reason) / len(with_reason)) if with_reason else None,
        "p50_s": times[len(times) // 2],
        "p95_s": times[min(len(times) - 1, int(len(times) * 0.95))],
    }
    print(summary)
    return summary


if __name__ == "__main__":
    run(int(sys.argv[1]) if len(sys.argv) > 1 else None)

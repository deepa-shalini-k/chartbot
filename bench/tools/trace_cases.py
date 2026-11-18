"""Re-run chosen eval cases live with stage tracing on, so a failure can be read end to end (classify output, transform code,
validator message, figure summary). Costs API calls, so it needs CHARTBOT_EVAL=1 like the main runner.

    CHARTBOT_EVAL=1 python -m bench.tools.trace_cases --ids bar-easy-001,area-hard-004 --out bench/eval_runs/<RUN>/traces [--repeat 3]

The baseline run keeps no traces (run_eval switches tracing off to keep timings clean), which is why this exists. Writes
<out>/spans/<date>.jsonl (spans, see chartbot/tracing.py) and <out>/cases.json (case id -> each attempt: request id, grade, final spec,
headline, notes and the drawn figure as Plotly JSON).
Holdout cases are refused: the holdout policy forbids reading their failure details.
"""
import argparse
import json
import os
import sys
from pathlib import Path

from chartbot import tracing
from tests.evals import newcases
from tests.evals.harness import Sessions, build_cases, run_pipeline_case
from tests.evals.run_eval import grade_case


def main(argv=None) -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--ids", required=True, help="comma-separated case ids")
    p.add_argument("--out", required=True)
    p.add_argument("--repeat", type=int, default=1)
    a = p.parse_args(argv)
    if os.getenv("CHARTBOT_EVAL") != "1":
        raise SystemExit("Set CHARTBOT_EVAL=1 (this calls the Anthropic API).")
    ids = [i.strip() for i in a.ids.split(",") if i.strip()]
    by_id = {c.case_id: c for c in build_cases()}
    unknown = [i for i in ids if i not in by_id]
    if unknown:
        raise SystemExit(f"Unknown case ids: {unknown}")
    chosen = [by_id[i] for i in ids]  # exactly the ids asked for, in that order
    held = [c.case_id for c in chosen if c.split == "holdout"]
    if held:
        raise SystemExit(f"Refusing holdout cases: {held}")
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    os.environ[tracing.ENV_VAR] = str(out / "spans")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    frames, log = newcases.all_datasets(), {}
    with Sessions(frames) as sessions:
        for case in chosen:
            attempts = []
            for _ in range(a.repeat):
                with tracing.bind(tracing.new_request_id()):
                    request_id = tracing.current_request_id()
                    observed, _ = run_pipeline_case(case, sessions)
                passed, reasons, _ = grade_case(case, observed, frames, "pipeline")
                attempts.append({"request_id": request_id, "passed": passed, "reasons": reasons, "outcome": observed.outcome,
                                 "reason": observed.reason, "chart_type": observed.chart_type, "headline": observed.headline,
                                 "adjustments": observed.adjustments, "detail": observed.detail,
                                 "needs_transform": observed.needs_transform,
                                 "spec": observed.spec.model_dump(exclude_none=True) if observed.spec else None,
                                 "figure": json.loads(observed.figure.to_json()) if observed.figure is not None else None})
                print(f"{'PASS' if passed else 'FAIL'} {case.case_id:28} {observed.outcome:13} {'; '.join(reasons)[:120]}")
            log[case.case_id] = {"prompt": case.prompt, "attempts": attempts}
            print(f"  {case.case_id}: {sum(x['passed'] for x in attempts)}/{len(attempts)} pass")
    (out / "cases.json").write_text(json.dumps(log, indent=2, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()

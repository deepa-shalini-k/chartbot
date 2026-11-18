"""Re-grade saved attempts with the CURRENT grader and cases, without calling the model.

    python -m bench.tools.regrade bench/eval_runs/<RUN>/traces/s*/cases.json [--clusters bench/reports/triage-<date>.csv] [--out FILE.md]

Input is the cases.json that bench/tools/trace_cases.py writes: for each case the final spec, notes and drawn figure of an attempt,
plus how it was graded when it ran. Each attempt is rebuilt into an Observed and judged again by tests.evals.run_eval.grade_case, so
a change to tests/evals/grader.py, to bench/cases/*.yaml or to the reference code shows up here at no cost.

The report lists every case whose verdict changed. A flip from FAIL to PASS is printed with the reason, so a grader change cannot
quietly raise the pass rate. A flip from PASS to FAIL is printed too (there should be none from a loosening change).
Holdout cases are never in these files (trace_cases refuses them).
"""
import argparse
import json
import sys
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

import plotly.graph_objects as go

from chartbot.schema import ChartSpec
from tests.evals import newcases
from tests.evals.harness import build_cases
from tests.evals.judge import Observed
from tests.evals.run_eval import grade_case

ROOT = Path(__file__).resolve().parents[2]


def rebuild(attempt: dict) -> Observed:
    spec = ChartSpec.model_validate(attempt["spec"]) if attempt.get("spec") else None
    figure = go.Figure(attempt["figure"]) if attempt.get("figure") else None
    return Observed(
        outcome=attempt["outcome"], reason=attempt.get("reason") if attempt["outcome"] == "decline" else None,
        chart_type=attempt.get("chart_type"), headline=attempt.get("headline"), adjustments=list(attempt.get("adjustments") or []),
        needs_transform=bool(attempt.get("needs_transform")), colors=list((spec.colors or []) if spec else []),
        render_ok=(figure is not None) if attempt["outcome"] in ("plot", "plot_adjusted") else None,
        detail=attempt.get("detail") or "", error_code=attempt.get("reason") if attempt["outcome"] == "error" else None,
        spec=spec, figure=figure,
    )


def regrade(paths: list[str]) -> list[dict]:
    cases = {c.case_id: c for c in build_cases()}
    frames = newcases.all_datasets()
    rows = []
    for path in paths:
        for case_id, entry in json.loads(Path(path).read_text(encoding="utf-8")).items():
            case, attempt = cases.get(case_id), entry["attempts"][0]
            if case is None:
                rows.append({"case_id": case_id, "before": attempt["passed"], "after": None, "reasons": ["case no longer exists"]})
                continue
            graded = [grade_case(case, rebuild(x), frames, "pipeline") for x in entry["attempts"]]
            passed, reasons, _ = graded[0]
            rows.append({"case_id": case_id, "before": attempt["passed"], "after": passed, "reasons": reasons,
                         "was": attempt["reasons"], "prompt": case.prompt, "n_pass": sum(g[0] for g in graded), "n": len(graded),
                         "all_reasons": [g[1] for g in graded]})
    return rows


def main(argv=None) -> list[dict]:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("cases_json", nargs="+")
    p.add_argument("--clusters", help="triage-<date>.csv, to group the report by cluster")
    p.add_argument("--out")
    a = p.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    rows = regrade(a.cases_json)
    cluster_of = {}
    if a.clusters:
        import pandas as pd
        cluster_of = dict(pd.read_csv(a.clusters)[["case_id", "cluster"]].values)
    flips = [r for r in rows if r["before"] != r["after"]]
    by_cluster = defaultdict(lambda: Counter())
    for r in rows:
        by_cluster[cluster_of.get(r["case_id"], "-")]["fail_before" if not r["before"] else "pass_before"] += 1
        by_cluster[cluster_of.get(r["case_id"], "-")]["fail_after" if not r["after"] else "pass_after"] += 1
    lines = [f"# Regrade of {len(rows)} saved attempts", "",
             f"Failing before: {sum(not r['before'] for r in rows)}. Failing after: {sum(not r['after'] for r in rows)}. "
             f"Verdicts changed: {len(flips)}.", "",
             "| Cluster | fail before | fail after |", "| --- | ---: | ---: |"]
    for k in sorted(by_cluster):
        lines.append(f"| {k} | {by_cluster[k]['fail_before']} | {by_cluster[k]['fail_after']} |")
    lines += ["", "## Verdict changes", ""]
    for r in sorted(flips, key=lambda r: (r["before"], r["case_id"])):
        arrow = "FAIL -> PASS" if not r["before"] else "PASS -> FAIL"
        lines.append(f"- `{r['case_id']}` ({cluster_of.get(r['case_id'], '-')}) {arrow}. Was: {'; '.join(r.get('was') or [])[:200]}"
                     + (f". Now: {'; '.join(r['reasons'])[:200]}" if not r["after"] else ""))
    text = "\n".join(lines)
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(text, encoding="utf-8")
    print(text)
    return rows


if __name__ == "__main__":
    main()

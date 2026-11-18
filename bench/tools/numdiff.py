"""Per-case numbers diff: what the figure shows against what the case's reference solution computes, both sorted.

    python -m bench.tools.numdiff bench/eval_runs/<RUN>/traces/s*/cases.json [--ids a,b,c]

For each case with a `compare` block this prints, per compared axis, the size of each side, the first values, the sums, and a hint
when the two differ by a constant factor (a percent vs fraction scale) or when one is a subset of the other (a dropped or an extra
row). It is the evidence for sorting a "numbers" failure into: order-sensitive comparison, scale, percentile method, NaN policy,
dedupe or parsing, or a genuine app error. Offline: it reads saved attempts, never the model.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from tests.evals import grader, newcases
from tests.evals.harness import build_cases


def _hint(got: np.ndarray, want: np.ndarray) -> str:
    if got.size == 0 or want.size == 0:
        return "one side is empty"
    if got.size == want.size:
        with np.errstate(divide="ignore", invalid="ignore"):
            ratio = got / want
        ratio = ratio[np.isfinite(ratio)]
        if ratio.size and np.allclose(ratio, ratio[0], rtol=1e-3) and not np.isclose(ratio[0], 1):
            return f"constant factor {ratio[0]:.4g} (scale)"
        if np.allclose(np.sort(got), np.sort(want), rtol=1e-4):
            return "equal once sorted (order only)"
        close = np.isclose(got, want, rtol=0.02).mean()
        return f"same size, {close:.0%} of values within 2% (method or rounding difference)"
    small, big = (got, want) if got.size < want.size else (want, got)
    remaining = list(np.round(big, 6))
    found = 0
    for v in np.round(small, 6):
        if v in remaining:
            remaining.remove(v)
            found += 1
    side = "figure" if got.size < want.size else "reference"
    return f"{side} has fewer rows; {found}/{small.size} of its values occur in the other (subset => rows dropped or extra rows kept)"


def diff_case(case, attempt, frames) -> list[str]:
    exp = case.suite.expected
    fig = go.Figure(attempt["figure"]).to_dict() if attempt.get("figure") else None
    if fig is None:
        return ["no figure"]
    out = []
    for name, code in grader.reference_variants(exp).items():
        ref = grader.run_reference(code, frames[case.dataset])
        out.append(f"reference variant {name!r}: {len(ref)} rows, columns {list(ref.columns)[:8]}")
        for item in exp.get("compare") or []:
            if item.get("when_trace") and not set(item["when_trace"]) & set(grader.trace_types(fig)):
                continue
            arrays = grader.trace_arrays(fig, item["axis"])
            if item.get("kind") == "labels":
                missing, extra = grader.label_diff(grader._labels(arrays), [str(v) for v in ref[item["ref"]].dropna()])
                out.append(f"  {item['axis']} labels: missing {missing[:5]} extra {extra[:5]}")
                continue
            got, want = grader._numeric(arrays), np.sort(pd.to_numeric(ref[item["ref"]], errors="coerce").dropna().to_numpy(float))
            out.append(f"  {item['axis']} vs ref.{item['ref']}: figure n={got.size} sum={got.sum():.6g} first={np.round(got[:5], 4).tolist()} | "
                       f"reference n={want.size} sum={want.sum():.6g} first={np.round(want[:5], 4).tolist()}")
            if not (got.shape == want.shape and np.allclose(got, want, rtol=float(item.get("rtol", 1e-4)))):
                out.append("     -> " + _hint(got, want))
    return out


def main(argv=None) -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("cases_json", nargs="+")
    p.add_argument("--ids")
    a = p.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    wanted = set(a.ids.split(",")) if a.ids else None
    cases, frames = {c.case_id: c for c in build_cases()}, newcases.all_datasets()
    for path in a.cases_json:
        for case_id, entry in json.loads(Path(path).read_text(encoding="utf-8")).items():
            case = cases.get(case_id)
            if case is None or case.suite is None or (wanted and case_id not in wanted):
                continue
            attempt = entry["attempts"][0]
            if attempt["passed"] and not wanted:
                continue
            print(f"\n== {case_id}  {case.prompt[:140]}\n   grader: {'; '.join(attempt['reasons'])[:200]}")
            try:
                print("\n".join("   " + line for line in diff_case(case, attempt, frames)))
            except Exception as error:
                print(f"   (diff failed: {type(error).__name__}: {error})")


if __name__ == "__main__":
    main()

"""Build bench/reports/<date>-fix-report.md from the baseline run and the verification attempts (bench/tools/trace_cases.py).

    python -m bench.tools.fix_report 20261029T170017Z --a bench/eval_runs/<RUN>/verify1/A*/cases.json \
        --b bench/eval_runs/<RUN>/verify2/B*/cases.json --spans-a ... --spans-b ... [--holdout "264/333 -> 270/333"]

Before = the baseline results.csv. After = a fresh attempt of every dev, tuning and original case: the 233 that failed (A, three attempts
each; the first attempt is the one counted so the pass rates compare one run with one run) and the 820 that passed (B, one attempt).
Latency and tokens come from the traced spans (the traced runner times the same pipeline.run, but the baseline ran alone and
sequentially, so treat the latency comparison as indicative). Holdout is never read here: pass its aggregate in with --holdout.
"""
import argparse
import json
import statistics
import sys
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
HIGHLIGHT = ["line_map", "imshow", "area", "pie", "bar", "scatter_geo", "line_geo"]


def load_attempts(paths) -> dict:
    out = {}
    for pattern in paths:
        for path in sorted(ROOT.glob(pattern) if not Path(pattern).is_absolute() else [Path(pattern)]):
            out.update(json.loads(path.read_text(encoding="utf-8")))
    return out


def load_spans(patterns) -> dict:
    by_request = defaultdict(list)
    for pattern in patterns:
        for folder in sorted(ROOT.glob(pattern)):
            for file in folder.glob("*.jsonl"):
                for line in file.read_text(encoding="utf-8").splitlines():
                    if line.strip():
                        span = json.loads(line)
                        by_request[span.get("request_id")].append(span)
    return by_request


def cost(attempt, spans) -> dict:
    mine = spans.get(attempt.get("request_id"), [])
    run = [s for s in mine if s["stage"] == "run"]
    calls = [s for s in mine if s["stage"] in ("sonnet_call", "opus_retry")]
    tokens = 0
    for call in calls:
        t = (call.get("payload") or {}).get("tokens") or {}
        tokens += sum(v or 0 for v in t.values())
    return {"seconds": run[0]["duration_ms"] / 1000 if run else None, "calls": len(calls), "tokens": tokens}


def pct(a, b):
    return f"{a}/{b} ({100 * a / b:.0f}%)" if b else "-"


def main(argv=None) -> Path:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("run_id")
    p.add_argument("--a", nargs="+", required=True)
    p.add_argument("--b", nargs="+", required=True)
    p.add_argument("--spans-a", nargs="*", default=[])
    p.add_argument("--spans-b", nargs="*", default=[])
    p.add_argument("--clusters", default=str(ROOT / "bench/reports/triage-2026-10-30.csv"))
    p.add_argument("--regrade", nargs="*", default=[], help="regrade JSON files (later ones override earlier), applied over the attempts")
    p.add_argument("--holdout", default="not run")
    p.add_argument("--out")
    a = p.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    base = pd.read_csv(ROOT / "bench/eval_runs" / a.run_id / "results.csv", encoding="utf-8-sig", dtype=str, keep_default_na=False)
    ext = pd.read_csv(ROOT / "bench/eval_runs" / a.run_id / "results_extended.csv", encoding="utf-8-sig", dtype=str, keep_default_na=False)
    base = base.merge(ext[["case_id", "chart_type"]], on="case_id", how="left")
    base["chart_type"] = base["chart_type"].where(base["chart_type"] != "", base["bucket"])
    base = base[base["split"] != "holdout"].copy()
    clusters = pd.read_csv(a.clusters).set_index("case_id")["cluster"].to_dict()
    A, B = load_attempts(a.a), load_attempts(a.b)
    spans = {**load_spans(a.spans_a), **load_spans(a.spans_b)}
    after, n3, reasons = {}, {}, {}
    for cid, entry in {**A, **B}.items():
        first = entry["attempts"][0]
        after[cid] = bool(first["passed"])
        n3[cid] = (sum(x["passed"] for x in entry["attempts"]), len(entry["attempts"]))
        reasons[cid] = "; ".join(first["reasons"])[:160]
    for path in a.regrade:  # verdicts under the current grader and cases; a later file (a re-run on a newer prompt) wins
        for r in json.loads(Path(path).read_text(encoding="utf-8")):
            after[r["case_id"]] = bool(r["after"])
            n3[r["case_id"]] = (r["n_pass"], r["n"])
            reasons[r["case_id"]] = "; ".join(r["reasons"])[:160]
    base["before"] = base["result"] == "PASS"
    base["after"] = base["case_id"].map(after)
    missing = base[base["after"].isna()]
    base = base[base["after"].notna()].copy()
    base["after"] = base["after"].astype(bool)

    L = [f"# Fix report: run {a.run_id}", "",
         f"{len(base)} dev, tuning and original cases re-run after the fixes ({len(missing)} not re-run). Holdout: {a.holdout}.", "",
         "## 1. Pass rate by split (one attempt per case, before = the baseline run)", "", "| Split | Before | After |", "| --- | ---: | ---: |"]
    for split in ("original", "tuning", "dev"):
        d = base[base["split"] == split]
        L.append(f"| {split} | {pct(int(d['before'].sum()), len(d))} | {pct(int(d['after'].sum()), len(d))} |")
    L.append(f"| all three | {pct(int(base['before'].sum()), len(base))} | {pct(int(base['after'].sum()), len(base))} |")

    L += ["", "## 2. By chart type (highlighted types first)", "", "| Chart type | Before | After |", "| --- | ---: | ---: |"]
    order = HIGHLIGHT + sorted(set(base["chart_type"]) - set(HIGHLIGHT))
    for t in order:
        d = base[base["chart_type"] == t]
        if len(d):
            L.append(f"| {'**' + t + '**' if t in HIGHLIGHT else t} | {pct(int(d['before'].sum()), len(d))} | {pct(int(d['after'].sum()), len(d))} |")

    decl = base[base["expected_outcomes"].str.contains("decline") & ~base["expected_outcomes"].str.contains("plot")]
    L += ["", "## 3. Cases that expect a decline, by expected reason", "", "| Expected reason | Before | After |", "| --- | ---: | ---: |"]
    for r, d in decl.groupby(decl["expected_reason"].replace("", "(suite case, several accepted)")):
        L.append(f"| {r} | {pct(int(d['before'].sum()), len(d))} | {pct(int(d['after'].sum()), len(d))} |")

    L += ["", "## 4. Per cluster (the 233 cases that failed; first attempt, and passes out of three)", "",
          "| Cluster | Cases | Pass now (1st attempt) | Passes in 3 attempts (sum) | Still failing in all 3 |", "| --- | ---: | ---: | ---: | ---: |"]
    failing = base[~base["before"]].copy()
    failing["cluster"] = failing["case_id"].map(clusters)
    for cl, d in sorted(failing.groupby("cluster"), key=lambda kv: -len(kv[1])):
        got = sum(n3[c][0] for c in d["case_id"])
        total = sum(n3[c][1] for c in d["case_id"])
        zero = sum(1 for c in d["case_id"] if n3[c][0] == 0)
        L.append(f"| {cl} | {len(d)} | {int(d['after'].sum())} | {got}/{total} | {zero} |")

    L += ["", "## 5. Regressions: passed in the baseline, failed now (one attempt)", ""]
    reg = base[base["before"] & ~base["after"]]
    L.append("None." if reg.empty else f"{len(reg)} case(s). Each needs a stated reason; non-determinism is one only if a re-run passes.\n")
    for _, r in reg.iterrows():
        L.append(f"- `{r['case_id']}` ({r['split']}, {r['chart_type']}): {reasons.get(r['case_id'], '')}")
    orig = base[base["split"] == "original"]
    L += ["", f"Original set: {pct(int(orig['after'].sum()), len(orig))} (must stay 100%).", ""]

    L += ["## 6. Remaining failures (first attempt), by cluster and count", ""]
    still = base[~base["after"]].copy()
    still["cluster"] = still["case_id"].map(clusters).fillna("(was passing)")
    for cl, d in sorted(still.groupby("cluster"), key=lambda kv: -len(kv[1])):
        L.append(f"- **{cl}** ({len(d)}): " + "; ".join(f"`{c}` {reasons.get(c, '')[:90]}" for c in d["case_id"][:6]) + (" ..." if len(d) > 6 else ""))

    costs_after = [cost(e["attempts"][0], spans) for c, e in B.items() if c in set(base["case_id"])]
    ok = [c for c in costs_after if c["seconds"] is not None]
    pass_b = base[base["case_id"].isin(B)]
    tb_time = [float(x) for x in pass_b["t_total_s"] if x]
    tb_tok = [int(x) for x in pass_b["total_tokens"] if x]
    tb_calls = [int(x) for x in pass_b["api_calls"] if x]
    L += ["", "## 7. Latency, tokens and model calls on the common path (the 820 cases that passed before)", "",
          "| | Baseline | After |", "| --- | ---: | ---: |",
          f"| median seconds per case | {statistics.median(tb_time):.1f} | {statistics.median([c['seconds'] for c in ok]):.1f} |" if ok and tb_time else "| median seconds | - | - |",
          f"| mean model calls per case | {statistics.mean(tb_calls):.2f} | {statistics.mean([c['calls'] for c in ok]):.2f} |" if ok and tb_calls else "| calls | - | - |",
          f"| mean tokens per case (in+out, incl. cache) | {statistics.mean(tb_tok):,.0f} | {statistics.mean([c['tokens'] for c in ok]):,.0f} |" if ok and tb_tok else "| tokens | - | - |",
          "", "The prompt grew by the map, axis, column-resolution and policy rules, so input tokens per call rise slightly (cached). The extra "
          "model call (`repair`) happens only after a rejected spec, never on the common path."]
    notes = ROOT / "bench/reports/fix-report-notes.md"
    if notes.exists():
        L += ["", notes.read_text(encoding="utf-8")]
    out = Path(a.out) if a.out else ROOT / "bench/reports" / f"{date.today().isoformat()}-fix-report.md"
    out.write_text("\n".join(L) + "\n", encoding="utf-8")
    print(out)
    return out


if __name__ == "__main__":
    main()

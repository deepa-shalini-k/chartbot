"""Build a markdown report from a run folder (results.csv + results_extended.csv + run_meta.json). Reads files only: no API calls.

    python -m bench.tools.make_report bench/eval_runs/<timestamp> [--holdout-run bench/eval_runs/<timestamp>]
                                      [--compare bench/eval_runs/20261027T233251Z] [--out bench/reports/2026-11-01-baseline.md]

Holdout results come from the same folder when it holds holdout rows, or from --holdout-run (a separate run with --include-holdout).
Holdout failures are summarised by aggregate and chart type only, never listed by case or prompt (bench/HOLDOUT_POLICY.md).
"""
import argparse
import csv
import json
import re
import statistics
import sys
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

from chartbot.schema import CHART_TYPES

DIFFICULTIES = ["easy", "medium", "hard", "cvd", "decline", "legacy"]


def read(folder: Path) -> list[dict]:
    """results.csv rows joined with results_extended.csv by case_id (extended columns are prefixed x_ where names clash)."""
    with open(folder / "results.csv", encoding="utf-8-sig", newline="") as handle:
        main = list(csv.DictReader(handle))
    ext = {}
    path = folder / "results_extended.csv"
    if path.exists():
        with open(path, encoding="utf-8-sig", newline="") as handle:
            ext = {r["case_id"]: r for r in csv.DictReader(handle)}
    rows = []
    for r in main:
        e = ext.get(r["case_id"], {})
        rows.append({**r, **{(k if k not in r else f"x_{k}"): v for k, v in e.items() if k != "case_id"}})
    for r in rows:
        r.setdefault("difficulty", "legacy")
        r.setdefault("origin", "legacy")
        r.setdefault("chart_type", r["bucket"] if r["bucket"] in CHART_TYPES else "")
        r.setdefault("failure_layer", "")
    return rows


def meta(folder: Path) -> dict:
    path = folder / "run_meta.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def pct(passed: int, total: int) -> str:
    return f"{passed}/{total} ({100 * passed / total:.1f}%)" if total else "n/a"


def tally(rows) -> str:
    return pct(sum(r["result"] == "PASS" for r in rows), len(rows))


def num(rows, col) -> list[float]:
    return [float(r[col]) for r in rows if r.get(col) not in (None, "")]


def p(values, q):
    values = sorted(values)
    return values[min(len(values) - 1, int(len(values) * q))] if values else None


def fmt(x, nd=2):
    return "n/a" if x is None else f"{x:.{nd}f}"


def table(head, body) -> list[str]:
    return ["| " + " | ".join(head) + " |", "| " + " | ".join("---" for _ in head) + " |", *("| " + " | ".join(map(str, r)) + " |" for r in body), ""]


def decline_stats(rows) -> tuple[int, int, int, int]:
    exp = lambda r: "decline" in r["expected_outcomes"].split("|") and not set(r["expected_outcomes"].split("|")) & {"plot", "plot_adjusted"}
    tp = sum(exp(r) and r["actual_outcome"] == "decline" for r in rows)
    fn = sum(exp(r) and r["actual_outcome"] != "decline" for r in rows)
    fp = sum((not exp(r)) and r["actual_outcome"] == "decline" for r in rows)
    return tp, fn, fp, sum(exp(r) for r in rows)


def pattern_of(r) -> str:
    detail = re.sub(r"\d+(\.\d+)?", "N", (r.get("failure_detail") or r["fail_reasons"]).split(";")[0])
    detail = re.sub(r"'[^']*'", "'X'", detail)[:90]
    return f"{r.get('failure_layer') or 'legacy'}: {detail}"


def build(folder: Path, holdout_folder: Path | None = None, compare: Path | None = None) -> str:
    rows = read(folder)
    m = meta(folder)
    hold_rows = [r for r in rows if r["split"] == "holdout"]
    dev = [r for r in rows if r["split"] != "holdout"]
    if holdout_folder:
        hold_rows = [r for r in read(holdout_folder) if r["split"] == "holdout"]
    suite = [r for r in dev if r["origin"] == "suite"]
    out = [f"# Baseline report ({date.today().isoformat()})", "",
           f"Run `{folder.name}`: {len(rows)} cases. Model `{m.get('model_main', 'unknown')}`, prompt version `{m.get('prompt_version', 'unknown')}`, "
           f"git `{m.get('git_sha', 'unknown')}`, mode `{m.get('mode', 'unknown')}`, repeat {m.get('repeat', 1)}.", ""]

    out += ["## Overall", ""]
    out += table(["Slice", "Passed / total"], [["All cases in this run", tally(rows)], ["Dev (suite)", tally(suite)],
                                                ["Legacy (276 original, non-holdout)", tally([r for r in dev if r["origin"] == "legacy"])],
                                                ["Holdout", tally(hold_rows)]])
    dev_pass = sum(r["result"] == "PASS" for r in suite) / len(suite) if suite else None
    hold_suite = [r for r in hold_rows if r["origin"] == "suite"]
    hold_pass = sum(r["result"] == "PASS" for r in hold_suite) / len(hold_suite) if hold_suite else None
    out += ["## Dev vs holdout (suite cases)", ""]
    if dev_pass is None or hold_pass is None:
        out += ["Holdout was not run with this report. Run `--include-holdout` (or `--split holdout`) once and pass it as `--holdout-run`.", ""]
    else:
        out += [f"Dev {100 * dev_pass:.1f}%, holdout {100 * hold_pass:.1f}%, gap **{100 * (dev_pass - hold_pass):+.1f} points** "
                "(a large positive gap means the prompt is tuned to the dev cases).", ""]
    if hold_rows:
        by = defaultdict(list)
        for r in hold_rows:
            by[r["chart_type"] or r["bucket"]].append(r)
        out += ["Holdout by chart type (aggregate only, per the holdout policy):", ""]
        out += table(["Chart type", "Holdout passed / total"], [[k, tally(v)] for k, v in sorted(by.items())])

    out += ["## By difficulty bucket (dev)", ""]
    out += table(["Bucket", "Passed / total"], [[d, tally([r for r in dev if r["difficulty"] == d])] for d in DIFFICULTIES if any(r["difficulty"] == d for r in dev)])
    out += ["## By chart type (dev)", ""]
    out += table(["Chart type", "All", *DIFFICULTIES[:5]], [[ct, tally([r for r in dev if r["chart_type"] == ct]),
                 *[tally([r for r in dev if r["chart_type"] == ct and r["difficulty"] == d]) if any(r["chart_type"] == ct and r["difficulty"] == d for r in dev) else "-" for d in DIFFICULTIES[:5]]]
                 for ct in CHART_TYPES if any(r["chart_type"] == ct for r in dev)])

    fails = [r for r in dev if r["result"] == "FAIL"]
    out += ["## By failure layer (dev)", "",
            "Layer = the first check that failed: execution, figure, chart_type, mapping, numbers, formatting (declines: figure = a chart was drawn, "
            "chart_type = wrong reason, mapping = message missed the point).", ""]
    layers = Counter(r["failure_layer"] or "legacy_judge" for r in fails)
    out += table(["Layer", "Failures"], [[k, v] for k, v in layers.most_common()])

    out += ["## Top 10 systematic failure patterns (dev)", ""]
    groups = defaultdict(list)
    for r in fails:
        groups[pattern_of(r)].append(r["case_id"])
    out += table(["Pattern", "Cases", "Examples"], [[k, len(v), ", ".join(v[:3])] for k, v in sorted(groups.items(), key=lambda kv: -len(kv[1]))[:10]])

    tp, fn, fp, expected = decline_stats(dev)
    out += ["## Decline precision and recall (dev)", ""]
    out += table(["Metric", "Value"], [["Cases that must decline", expected], ["Declined when they must (recall)", pct(tp, tp + fn)],
                                       ["Declined when they should not have (false declines)", fp],
                                       ["Precision (declines that were right)", pct(tp, tp + fp)]])
    cvd = [r for r in dev if r.get("cvd_result") in ("pass", "fail")]
    out += ["## CVD compliance (dev)", ""]
    out += [f"{pct(sum(r['cvd_result'] == 'pass' for r in cvd), len(cvd))} of the figures checked passed the colour checks.", ""]
    ref = [r for r in dev if r.get("reference_result") in ("pass", "fail")]
    out += ["## Numbers vs the pandas reference (dev)", "", f"{pct(sum(r['reference_result'] == 'pass' for r in ref), len(ref))} of the figures with a reference matched it.", ""]
    judged = [r for r in dev if r.get("judge_honest")]
    if judged:
        avg = lambda c: statistics.mean(float(r[c]) for r in judged)
        out += ["## LLM-judge scores for decline messages (reported apart from the programmatic results)", "",
                f"{len(judged)} messages: honest {avg('judge_honest'):.2f}, specific {avg('judge_specific'):.2f}, helpful {avg('judge_helpful'):.2f} (1 to 5).", ""]

    out += ["## Latency and tokens", ""]
    def stats(rows_):
        t, i, o = num(rows_, "t_total_s"), num(rows_, "input_tokens_total"), num(rows_, "output_tokens")
        return [len(rows_), fmt(statistics.median(t) if t else None), fmt(p(t, .95)), fmt(statistics.median(i) if i else None, 0),
                fmt(p(i, .95), 0), fmt(statistics.median(o) if o else None, 0), fmt(sum(i), 0), fmt(sum(o), 0), fmt(sum(num(rows_, "cache_read_tokens")), 0)]
    body = [["this run", *stats(rows)]]
    if compare:
        body.append([f"reference {compare.name}", *stats(read(compare))])
    out += table(["Run", "Cases", "t_total p50 s", "p95 s", "input tok p50", "p95", "output tok p50", "input total", "output total", "cache read total"], body)
    out += ["Token totals are reported as counted by the API; multiply by your price list for cost. Per-case timings come from a strictly sequential run.", ""]

    flaky = [r for r in rows if r.get("flaky") == "true"]
    repeats = [r for r in rows if r.get("n_runs") and int(r["n_runs"]) > 1]
    out += ["## Flakiness", ""]
    if not repeats:
        out += ["Run with `--repeat 3` to measure consistency.", ""]
    else:
        out += [f"{len(flaky)} of {len(repeats)} repeated cases gave different results across {repeats[0]['n_runs']} runs "
                f"(mean consistency {statistics.mean(float(r['consistency']) for r in repeats):.3f}).", ""]
        out += table(["Case", "Runs"], [[r["case_id"], r["run_results"]] for r in flaky if r["split"] != "holdout"][:20])
    return "\n".join(out) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("run", type=Path)
    ap.add_argument("--holdout-run", type=Path)
    ap.add_argument("--compare", type=Path, help="an earlier run folder for the latency and token comparison")
    ap.add_argument("--out", type=Path)
    a = ap.parse_args(argv)
    text = build(a.run, a.holdout_run, a.compare)
    out = a.out or Path(__file__).resolve().parents[1] / "reports" / f"{date.today().isoformat()}-baseline.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

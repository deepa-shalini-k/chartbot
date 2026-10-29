"""Turn results.csv into summary.md and a summary dict. No API calls: it only reads the CSV.

    python -m tests.evals.report bench/eval_runs/<timestamp>/results.csv
"""
import csv
import os
import sys

from chartbot.schema import CHART_TYPES, REASON_CODES

SPLITS = ("original", "tuning", "dev", "holdout")
STAGES = [("t_total_s", "total"), ("t_understand_s", "understand"), ("t_transform_s", "transform"), ("t_render_s", "render"),
          ("t_model_s", "model calls")]
NUMERIC = {"adjustments_count", "api_calls", "input_tokens", "cache_read_tokens", "cache_write_tokens", "input_tokens_total",
           "output_tokens", "total_tokens", "t_total_s", "t_understand_s", "t_transform_s", "t_render_s", "t_other_s", "t_model_s"}
MODEL_REASONS = [r for r in REASON_CODES if r != "empty_result"]


def read_rows(path: str) -> list[dict]:
    """CSV rows with numbers parsed; an empty cell becomes None."""
    with open(path, encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    for row in rows:
        for name in NUMERIC:
            row[name] = float(row[name]) if row.get(name) not in (None, "") else None
    return rows


def percentile(values: list[float], q: float) -> float | None:
    """Nearest rank, the same rule run_eval uses for p50 and p95."""
    values = sorted(values)
    return values[min(len(values) - 1, int(len(values) * q))] if values else None


def _stats(values: list) -> dict:
    values = [v for v in values if v is not None]
    return {"n": len(values), "mean": sum(values) / len(values) if values else None, "p50": percentile(values, 0.5),
            "p95": percentile(values, 0.95), "max": max(values) if values else None}


def _tally(rows: list[dict]) -> dict:
    passed = sum(1 for r in rows if r["result"] == "PASS")
    return {"passed": passed, "total": len(rows), "rate": passed / len(rows) if rows else None}


def path_of(row: dict) -> str:
    if row["actual_outcome"] == "decline":
        return "declined"
    if row["actual_outcome"] in ("plot", "plot_adjusted"):
        return "plot with transform" if row["needs_transform"] == "true" else "plot"
    return "error"


def build_summary(rows: list[dict]) -> dict:
    buckets: dict[str, list[dict]] = {}
    for row in rows:
        buckets.setdefault(row["bucket"], []).append(row)
    tokens = {}
    for outcome in sorted({r["actual_outcome"] for r in rows}):
        part = [r for r in rows if r["actual_outcome"] == outcome]
        tokens[outcome] = {"input_tokens_total": _stats([r["input_tokens_total"] for r in part]),
                           "output_tokens": _stats([r["output_tokens"] for r in part])}
    timing = {}
    for cache in ("cold", "warm"):
        for path in ("declined", "plot", "plot with transform", "error"):
            part = [r for r in rows if r["cache_state"] == cache and path_of(r) == path]
            if part:
                timing[f"{cache}/{path}"] = {name: _stats([r[column] for r in part]) for column, name in STAGES}
    return {
        "cases": len(rows),
        "pass": {"overall": _tally(rows), "splits": {s: _tally([r for r in rows if r["split"] == s]) for s in SPLITS},
                 "buckets": {b: _tally(members) for b, members in buckets.items()}},
        "tokens": {"totals": {c: sum(r[c] or 0 for r in rows) for c in
                              ("input_tokens", "cache_read_tokens", "cache_write_tokens", "input_tokens_total", "output_tokens", "total_tokens")},
                   "by_outcome": tokens},
        "timing": timing,
    }


# ------------------------------------------------------------------------------------------------------------ markdown
def _pct(tally: dict) -> str:
    return "n/a" if not tally["total"] else f"{tally['passed']}/{tally['total']} ({tally['rate']:.0%})"


def _num(value, digits: int = 2) -> str:
    return "" if value is None else (f"{value:,.0f}" if digits == 0 else f"{value:.{digits}f}")


def _cell(text: str, limit: int = 90) -> str:
    text = " ".join(str(text).split())
    return (text[: limit - 1] + "…" if len(text) > limit else text).replace("|", "\\|")


def _table(header: list[str], body: list[list[str]]) -> list[str]:
    return ["| " + " | ".join(header) + " |", "| " + " | ".join("---" for _ in header) + " |",
            *("| " + " | ".join(r) + " |" for r in body), ""]


def render_markdown(rows: list[dict]) -> str:
    summary = build_summary(rows)
    tally = summary["pass"]
    lines = ["# Eval results", "", f"{len(rows)} cases. Model configured: {rows[0]['model_configured'] if rows else 'n/a'}.", "",
             "## 1. Pass rate", "", f"**{_pct(tally['overall'])} PASS**, {tally['overall']['total'] - tally['overall']['passed']} FAIL.", ""]
    lines += _table(["Split", "Passed / total"], [[s, _pct(tally["splits"][s])] for s in SPLITS])
    lines += ["`original` is the tuned set (a regression floor); `tuning` is the new cases outside the holdout; `holdout` is the real score.", ""]

    buckets = tally["buckets"]
    def rate(name):
        return _pct(buckets.get(name, {"passed": 0, "total": 0, "rate": None}))
    other = sorted(b for b in buckets if b not in CHART_TYPES and b not in MODEL_REASONS)
    lines += ["## 2. Pass rate by bucket", "", "### Chart type", ""] + _table(["Chart type", "Passed / total"], [[c, rate(c)] for c in CHART_TYPES])
    lines += ["### Decline reason", ""] + _table(["Reason", "Passed / total"], [[r, rate(r)] for r in MODEL_REASONS])
    lines += ["### Other buckets", ""] + _table(["Bucket", "Passed / total"], [[b, rate(b)] for b in other])

    failed = [r for r in rows if r["result"] == "FAIL"]
    lines += ["## 3. Failures", ""]
    if failed:
        lines += _table(
            ["Case", "Bucket", "Prompt", "Expected (outcome / reason / chart)", "Actual (outcome / reason / chart)", "Why"],
            [[r["case_id"], r["bucket"], _cell(r["prompt"]),
              _cell(" / ".join([r["expected_outcomes"], r["expected_reason"] or "-", r["expected_chart_types"] or "-"]), 80),
              _cell(" / ".join([r["actual_outcome"], r["actual_reason"] or "-", r["actual_chart_type"] or "-"]), 80),
              _cell(r["fail_reasons"], 160)] for r in failed])
    else:
        lines += ["No failures.", ""]

    totals = summary["tokens"]["totals"]
    lines += ["## 4. Tokens", "",
              "Summed over every model call in each case (classify attempts, transform writing, the stronger-model retry). "
              "`input_tokens` is the uncached input only; `input_tokens_total` adds cache reads and cache writes.", ""]
    lines += _table(["Total", "Tokens"], [[k, f"{v:,.0f}"] for k, v in totals.items()])
    body = []
    for outcome, stats in summary["tokens"]["by_outcome"].items():
        for column in ("input_tokens_total", "output_tokens"):
            s = stats[column]
            body.append([outcome, column, str(s["n"]), _num(s["mean"], 0), _num(s["p50"], 0), _num(s["p95"], 0)])
    lines += _table(["Actual outcome", "Column", "n", "mean", "p50", "p95"], body)

    lines += ["## 5. Time (seconds)", "", "Each cell is p50 / p95 / max. `cold` means the case read nothing from the prompt cache.", ""]
    body = []
    for key, stages in summary["timing"].items():
        cache, path = key.split("/")
        cells = [f"{_num(s['p50'])} / {_num(s['p95'])} / {_num(s['max'])}" if s["n"] else "" for s in stages.values()]
        body.append([cache, path, str(stages["total"]["n"]), *cells])
    lines += _table(["Cache", "Path", "n", *(name for _, name in STAGES)], body)
    lines += HOW_TIME_IS_MEASURED
    return "\n".join(lines)


HOW_TIME_IS_MEASURED = [
    "## 6. How time is measured", "",
    "All times use `time.perf_counter`. Cases run one at a time, in order, with tracing off.", "",
    "- **t_total_s**: from just before `pipeline.run(...)` to just after it returns.",
    "- **t_understand_s**: from the start to the first later `preparing` or `rendering` event (or to the end, for a decline or an "
    "error). It covers loading the session profile, the classify model call (including its one retry after an invalid reply), "
    "building a decline's suggestions, loading the dataframe and the declarative prep steps. Prep runs before the `preparing` "
    "event, so it is counted here and not under transform.",
    "- **t_transform_s**: from `preparing` to `rendering` (or to the end). Only present when the model asked for a transform. "
    "It covers the model call that writes `transform(df)`, running it in the sandbox and, if that failed, the stronger-model "
    "rewrite and second run (`transform_retried`).",
    "- **t_render_s**: from `rendering` to the end. Only present when rendering was reached. It covers validation (so a spec the "
    "validator rejects still shows render time), the hooks and caps, the figure build, styling, and saving the spec and chart "
    "data to the session, which happens after the figure is built and before `run` returns.",
    "- **t_other_s**: total minus the stages present. The stages split the run at the events, so this is about 0; a large value "
    "would mean time was lost between them.",
    "- **t_model_s**: total time inside model API calls, summed per call. Total minus this is local code.",
    "- A stage column is empty, not 0, when the stage was not entered.",
    "- The first case on a dataset writes the prompt cache, and the first case of the run may include client start-up. "
    "`cache_state` exposes this; the table above keeps cold and warm apart.", "",
]


def main(csv_path: str) -> str:
    rows = read_rows(csv_path)
    target = os.path.join(os.path.dirname(os.path.abspath(csv_path)), "summary.md")
    with open(target, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(render_markdown(rows))
    return target


if __name__ == "__main__":
    print("wrote", main(sys.argv[1]))

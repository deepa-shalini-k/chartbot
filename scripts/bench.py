"""Latency benchmark through the real pipeline (upload route, model call, prep, validation, render). Calls the API.

    python -m scripts.bench [--out bench/baseline.json] [--runs 3]

Uploads a fixture CSV once, then runs each prompt `--runs` times against the warm app. Per run it records token counts,
the classify call's duration, the whole pipeline duration and every stage's duration, read from the stage traces (written
to a temporary directory, never the repo's logs/). The first run of each prompt is printed and saved but left out of the
percentiles, because it pays for the prompt-cache write. Not part of the app.
"""
import argparse
import datetime as dt
import glob
import json
import os
import statistics
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

TRACE_DIR = tempfile.mkdtemp(prefix="chartbot_bench_traces_")
os.environ["CHARTBOT_TRACE_DIR"] = TRACE_DIR  # before the app and tracing are imported

from chartbot import pipeline  # noqa: E402
from chartbot.config import config  # noqa: E402
from tests.fixtures import sample_df  # noqa: E402

# (label, prompt, transform path expected)
PROMPTS = [
    ("bar", "Bar chart of total sales by region", False),
    ("pie", "Pie chart of units by category", False),
    ("line", "Line chart of monthly total sales over time", False),
    ("choropleth", "Map of total sales by state", False),
    ("scatter", "Scatter plot of sales against profit coloured by region", False),
    ("histogram", "Histogram of profit", False),
    ("decline", "What is the weather?", False),
    ("plot_adjusted", "Pie chart of units by label", False),
    ("headline", "What is the average sales?", False),
    ("transform", "Profit margin (profit divided by sales) by category as a bar chart", True),
]


def read_new_spans(offset: int) -> tuple[list[dict], int]:
    spans = []
    files = sorted(glob.glob(os.path.join(TRACE_DIR, "*.jsonl")))
    if not files:
        return spans, offset
    with open(files[-1], "rb") as handle:
        handle.seek(offset)
        data = handle.read()
    for line in data.decode("utf-8").splitlines():
        if line.strip():
            spans.append(json.loads(line))
    return spans, offset + len(data)


def summarise_run(result, spans: list[dict]) -> dict:
    stages: dict[str, float] = {}
    classify = None
    for span in spans:
        key = span["stage"]
        if key == "sonnet_call":
            key = f"sonnet_call:{span['payload'].get('purpose')}"
            if span["payload"].get("purpose") == "classify":
                classify = span
        stages[key] = round(stages.get(key, 0.0) + span["duration_ms"], 2)
    tokens = (classify or {}).get("payload", {}).get("tokens", {}) or {}
    run_span = next((s for s in spans if s["stage"] == "run"), None)
    return {
        "outcome": result.outcome,
        "reason": result.reason,
        "output_tokens": tokens.get("output_tokens"),
        "input_tokens": tokens.get("input_tokens"),
        "cache_read_input_tokens": tokens.get("cache_read_input_tokens"),
        "cache_creation_input_tokens": tokens.get("cache_creation_input_tokens"),
        "sonnet_call_ms": classify["duration_ms"] if classify else None,
        "total_ms": run_span["duration_ms"] if run_span else round(result.seconds * 1000, 2),
        "stages_ms": stages,
        "transform_path": "transform" in stages,
        "render_payload": next((s["payload"].get("timings_ms") for s in spans if s["stage"] == "render"), None),
    }


def pct(values: list[float], q: float) -> float | None:
    values = [v for v in values if v is not None]
    if not values:
        return None
    ordered = sorted(values)
    position = (len(ordered) - 1) * q
    low, high = int(position), min(int(position) + 1, len(ordered) - 1)
    return round(ordered[low] + (ordered[high] - ordered[low]) * (position - low), 1)


def stats(runs: list[dict]) -> dict:
    """Percentiles over the runs given (the caller drops each prompt's first run)."""
    def column(name):
        return [r[name] for r in runs]
    return {
        "n": len(runs),
        "output_tokens_p50": pct(column("output_tokens"), 0.5),
        "sonnet_call_ms_p50": pct(column("sonnet_call_ms"), 0.5), "sonnet_call_ms_p95": pct(column("sonnet_call_ms"), 0.95),
        "total_ms_p50": pct(column("total_ms"), 0.5), "total_ms_p95": pct(column("total_ms"), 0.95),
    }


def stage_medians(runs: list[dict]) -> dict:
    names = sorted({name for r in runs for name in r["stages_ms"]})
    return {name: pct([r["stages_ms"].get(name) for r in runs if name in r["stages_ms"]], 0.5) for name in names}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=str(ROOT / "bench" / "baseline.json"))
    parser.add_argument("--runs", type=int, default=3)
    args = parser.parse_args()

    config.SESSION_ROOT = tempfile.mkdtemp(prefix="chartbot_bench_sessions_")
    from app import server  # the real app: its upload route and its imports

    fixture = Path(tempfile.mkdtemp(prefix="chartbot_bench_")) / "fixture.csv"
    sample_df().to_csv(fixture, index=False)
    with server.test_client() as client:
        reply = client.post("/upload", data=fixture.read_bytes(), headers={"X-Filename": "fixture.csv"})
    if reply.status_code != 200:
        raise SystemExit(f"Upload failed: {reply.status_code} {reply.get_data(as_text=True)}")
    session_id = reply.get_json()["session_id"]
    _, offset = read_new_spans(0)  # skip the upload's spans

    results = {}
    for label, prompt, _ in PROMPTS:
        runs = []
        for number in range(1, args.runs + 1):
            result = pipeline.run(session_id, prompt)
            spans, offset = read_new_spans(offset)
            run = summarise_run(result, spans)
            run["run"] = number
            runs.append(run)
            print(f"{label:14} run {number}: {run['outcome']:13} out={run['output_tokens']} "
                  f"sonnet={run['sonnet_call_ms']:.0f}ms total={run['total_ms']:.0f}ms", flush=True)
        results[label] = {"prompt": prompt, "runs": runs, "stats": stats(runs[1:])}

    plain = [r for label, p, t in PROMPTS if not t for r in results[label]["runs"][1:]]
    transform = [r for label, p, t in PROMPTS if t for r in results[label]["runs"][1:]]
    report = {
        "created": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "model": config.MODEL_MAIN,
        "runs_per_prompt": args.runs,
        "note": "percentiles exclude the first run of each prompt; run 1 is kept in `runs`",
        "prompts": results,
        "non_transform": {**stats(plain), "stage_ms_p50": stage_medians(plain)},
        "transform": {**stats(transform), "stage_ms_p50": stage_medians(transform)},
        "first_run_overall": results[PROMPTS[0][0]]["runs"][0],
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")

    print(f"\n{'prompt':14} {'outcome':13} {'out tok':>7} {'sonnet p50':>10} {'sonnet p95':>10} {'total p50':>9} {'total p95':>9} {'run1 total':>10}")
    for label, _, _ in PROMPTS:
        entry, s = results[label], results[label]["stats"]
        print(f"{label:14} {entry['runs'][-1]['outcome']:13} {s['output_tokens_p50']!s:>7} {s['sonnet_call_ms_p50']!s:>10} "
              f"{s['sonnet_call_ms_p95']!s:>10} {s['total_ms_p50']!s:>9} {s['total_ms_p95']!s:>9} {entry['runs'][0]['total_ms']:>10.0f}")
    s = report["non_transform"]
    print(f"{'NON-TRANSFORM':14} {'':13} {s['output_tokens_p50']!s:>7} {s['sonnet_call_ms_p50']!s:>10} {s['sonnet_call_ms_p95']!s:>10} "
          f"{s['total_ms_p50']!s:>9} {s['total_ms_p95']!s:>9}   (n={s['n']}, target p50 < 4000)")
    print(f"stage p50 (ms), non-transform: {s['stage_ms_p50']}")
    print(f"\nsaved {out}")


if __name__ == "__main__":
    main()

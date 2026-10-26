"""End-to-end latency through the real pipeline (model call, prep, validation, render). Calls the API.

    CHARTBOT_EVAL=1 python -m tests.evals.run_latency

Reports p50 and p95 for the non-transform path against the 4 second target, prompt-cache hits, and the transform path.
"""
import logging
import os
import re
import statistics
import tempfile
import time

from chartbot import pipeline, session
from chartbot.config import config
from chartbot.profiler import profile_dataframe
from tests.fixtures import sample_df

COMMON = [
    "Bar chart of total sales by region",
    "Average profit by category",
    "Line chart of monthly total sales over time",
    "Map of total sales by state",
    "Scatter plot of sales against profit coloured by region",
    "Histogram of sales",
    "Box plot of sales by category",
    "Treemap of sales by region then category",
    "Pie chart of units by category",
    "Sankey diagram of flow from source to target",
    "Dumbbell chart comparing before and after for each label",
    "Violin plot of profit by segment",
]
TRANSFORM = [
    "Heatmap of total sales by region (rows) and category (columns)",
    "Profit margin (profit divided by sales) by category as a bar chart",
]


class CacheLog(logging.Handler):
    def __init__(self):
        super().__init__()
        self.reads, self.writes = [], []

    def emit(self, record):
        m = re.search(r"cache_read=(\d+) cache_write=(\d+)", record.getMessage())
        if m:
            self.reads.append(int(m.group(1)))
            self.writes.append(int(m.group(2)))


def main() -> None:
    if os.getenv("CHARTBOT_EVAL") != "1":
        raise SystemExit("Set CHARTBOT_EVAL=1 to run (it calls the Anthropic API).")
    config.SESSION_ROOT = tempfile.mkdtemp(prefix="chartbot_latency_")
    sid = session.create_session()
    df = sample_df()
    df.to_parquet(session.path(sid, "data.parquet"), index=False)
    session.save_json(sid, "profile.json", profile_dataframe(df))

    cache = CacheLog()
    logging.getLogger("chartbot.llm").addHandler(cache)
    logging.getLogger("chartbot.llm").setLevel(logging.INFO)

    times, outcomes = [], []
    for round_number in (1, 2):
        for prompt in COMMON:
            result = pipeline.run(sid, prompt)
            times.append(result.seconds)
            outcomes.append(result.outcome)
            print(f"round {round_number} {result.seconds:5.1f}s {result.outcome:13} {prompt}")
    times_sorted = sorted(times)
    p50 = statistics.median(times)
    p95 = times_sorted[min(len(times) - 1, int(len(times) * 0.95))]
    print(f"\nnon-transform path, {len(times)} runs: p50 {p50:.2f}s  p95 {p95:.2f}s  (target p50 < 4s)")
    print(f"outcomes: { {o: outcomes.count(o) for o in set(outcomes)} }")
    hits = [r for r in cache.reads if r > 0]
    print(f"model calls {len(cache.reads)}; calls with a cache read {len(hits)}; cache tokens read total {sum(cache.reads):,}; written {sum(cache.writes):,}")

    print("\ntransform path")
    for prompt in TRANSFORM:
        states = []
        result = pipeline.run(sid, prompt, on_state=states.append)
        print(f"  {result.seconds:5.1f}s {result.outcome:13} states={states} {prompt}")


if __name__ == "__main__":
    main()

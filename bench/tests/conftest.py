"""Make `tests.evals` importable when pytest is pointed at bench/tests, and the stub model client the runner tests share."""
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = str(Path(__file__).resolve().parents[2])
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from chartbot.schema import WireDecline, WirePlot, WireResponse, WireSpec  # noqa: E402
from tests.evals import run_eval  # noqa: E402
from tests.evals.harness import EvalLLM, build_cases  # noqa: E402

SUBSET_PROMPTS = ["Bar chart of total sales by region", "Line chart of monthly total sales over time", "What's the weather today?",
                  "Map of total sales by state"]

REPLIES = {
    "Bar chart of total sales by region": WirePlot(outcome="plot", headline="Total", spec=WireSpec(
        chart_type="bar", title="Total sales by region", args=["x=region", "y=total"],
        prep=["group_by; by=region; agg=sum(sales) as total"])),
    "Line chart of monthly": WirePlot(outcome="plot", spec=WireSpec(
        chart_type="line", title="Monthly sales", args=["x=date", "y=total"], prep=["group_by; by=date; agg=sum(sales) as total"])),
    "weather": WireDecline(outcome="decline", reason="off_topic", detail="I can only make charts.", suggestions=[]),
    "Map of total": WirePlot(outcome="plot", spec=WireSpec(
        chart_type="choropleth", title="Sales by state", args=["locations=state", "z=total", "locationmode=USA-states"],
        prep=["group_by; by=state; agg=sum(sales) as total"])),
}


class StubClient:
    """Stands in for the Anthropic client: a short sleep per call, fixed reply by prompt, fixed token usage."""

    def __init__(self):
        self.beta = SimpleNamespace(messages=SimpleNamespace(parse=self.parse))

    def parse(self, **kwargs):
        time.sleep(0.02)
        user = kwargs["messages"][0]["content"]
        reply = next(r for key, r in REPLIES.items() if key in user)
        usage = SimpleNamespace(input_tokens=100, cache_read_input_tokens=2000, cache_creation_input_tokens=0, output_tokens=50)
        return SimpleNamespace(parsed_output=WireResponse(result=reply), usage=usage, stop_reason="end_turn", model="stub-model")



@pytest.fixture(scope="session")
def run_dir(tmp_path_factory):
    """One stubbed run of four legacy cases (no API): results.csv, results_extended.csv, run_meta.json."""
    ids = [c.case_id for c in build_cases() if c.prompt in SUBSET_PROMPTS and c.suite is None]
    assert len(ids) == len(SUBSET_PROMPTS)
    stub = StubClient()
    summary = run_eval.run(ids=ids, make_llm=lambda: EvalLLM(client=stub), runs_dir=tmp_path_factory.mktemp("runs"))
    return Path(summary["run_dir"])

"""Where the new eval cases register themselves. cases.py reads NEW to build CASES, EXPECTED_CHART, CHECKS and HOLDOUT.

Kept apart from cases.py so the case files can import `add` without a circular import.
"""
from dataclasses import dataclass

PLOT = {"plot", "plot_adjusted"}


@dataclass(frozen=True)
class NewCase:
    dataset: str
    prompt: str
    outcomes: frozenset
    reason: str | None
    bucket: str          # positive, off_topic, ..., adjusted, headline, transform, injection, messy, styling, phrasing
    stratum: str         # what the holdout split balances on: a chart type for positives, otherwise the bucket or reason
    style: str | None    # positives only: explicit | intent | constrained
    expected_chart: frozenset | None
    check: str | None    # adjustments | headline | transform


NEW: list[NewCase] = []


def add(bucket: str, dataset: str, prompt: str, outcomes=PLOT, reason: str | None = None, *, stratum: str | None = None,
        style: str | None = None, chart=None, check: str | None = None) -> None:
    """chart: a chart type name or a set of defensible types, scored by EXPECTED_CHART (None: not scored)."""
    expected = None if chart is None else frozenset({chart} if isinstance(chart, str) else chart)
    NEW.append(NewCase(dataset, prompt, frozenset(outcomes), reason, bucket, stratum or reason or bucket, style, expected, check))

"""Which cases a run executes: filters, a size limit, and a way to spread a small run across chart types. Pure; no API."""
import csv
from pathlib import Path

from chartbot.schema import CHART_TYPES
from tests.evals.judge import EvalCase


def difficulty_of(case: EvalCase) -> str:
    return case.suite.difficulty if case.suite else "legacy"


def chart_type_of(case: EvalCase) -> str:
    return case.suite.chart_type if case.suite else (case.bucket if case.bucket in CHART_TYPES else "")


def failed_ids(results_csv: str | Path) -> set[str]:
    with open(results_csv, encoding="utf-8-sig", newline="") as handle:
        return {row["case_id"] for row in csv.DictReader(handle) if row["result"] == "FAIL"}


def spread(cases: list[EvalCase]) -> list[EvalCase]:
    """Round-robin over chart types (schema order; legacy non-chart buckets last), so a small `--limit` touches many types."""
    groups: dict[str, list[EvalCase]] = {}
    for case in cases:
        groups.setdefault(chart_type_of(case) or case.bucket, []).append(case)
    order = [k for k in CHART_TYPES if k in groups] + [k for k in groups if k not in CHART_TYPES]
    out, depth = [], 0
    while len(out) < len(cases):
        for key in order:
            if depth < len(groups[key]):
                out.append(groups[key][depth])
        depth += 1
    return out


def select(cases: list[EvalCase], *, chart_types=None, difficulties=None, splits=None, ids=None, source="all",
           include_holdout=False, rerun_failed: str | Path | None = None, limit: int | None = None, spread_types=False) -> list[EvalCase]:
    """Holdout cases are left out unless `include_holdout`, `splits` names holdout, or the case is listed in `ids`."""
    wanted_ids = set(ids or [])
    if rerun_failed:
        wanted_ids |= failed_ids(rerun_failed)
    chosen = []
    for case in cases:
        if wanted_ids:
            if case.case_id not in wanted_ids:
                continue
        elif splits:
            if case.split not in splits:
                continue
        elif case.split == "holdout" and not include_holdout:
            continue
        if source == "legacy" and case.suite or source == "suite" and not case.suite:
            continue
        if chart_types and chart_type_of(case) not in chart_types:
            continue
        if difficulties and difficulty_of(case) not in difficulties:
            continue
        chosen.append(case)
    if spread_types:
        chosen = spread(chosen)
    return chosen[:limit] if limit is not None else chosen

"""Which cases a run executes: filters, a size limit, and a way to spread a small run across chart types. Pure; no API."""
import csv
import random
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


PER_TYPE_DEFAULT = 3
PER_TYPE_TIERS = ("easy", "medium", "hard")


def per_type_subset(cases: list[EvalCase], n: int = PER_TYPE_DEFAULT, seed: int | None = None) -> list[EvalCase]:
    """n cases per chart type, one from each of easy, medium, hard in turn (n=3: one of each; n=6: two of each).

    Only bench/cases easy/medium/hard cases are eligible. Without `seed` the first case of each tier is taken (repeatable runs);
    with a seed a random one is drawn, still repeatable for that seed. A tier with nothing left is skipped.
    """
    rng = random.Random(seed) if seed is not None else None
    tiers: dict[str, dict[str, list[EvalCase]]] = {}
    for case in cases:
        if case.suite and difficulty_of(case) in PER_TYPE_TIERS:
            tiers.setdefault(chart_type_of(case), {}).setdefault(difficulty_of(case), []).append(case)
    out = []
    for chart_type in [k for k in CHART_TYPES if k in tiers] + [k for k in tiers if k not in CHART_TYPES]:
        pools = {t: list(tiers[chart_type].get(t, [])) for t in PER_TYPE_TIERS}
        if rng:
            for pool in pools.values():
                rng.shuffle(pool)
        picked = 0
        while picked < n and any(pools.values()):
            for tier in PER_TYPE_TIERS:
                if picked < n and pools[tier]:
                    out.append(pools[tier].pop(0))
                    picked += 1
    return out


def select(cases: list[EvalCase], *, chart_types=None, difficulties=None, splits=None, ids=None, source="all",
           include_holdout=False, rerun_failed: str | Path | None = None, limit: int | None = None, spread_types=False,
           per_type: int | None = None, seed: int | None = None) -> list[EvalCase]:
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
    if per_type:
        chosen = per_type_subset(chosen, per_type, seed)
    if spread_types:
        chosen = spread(chosen)
    return chosen[:limit] if limit is not None else chosen

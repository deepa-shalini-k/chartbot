"""The expanded suite: cases written as YAML under bench/cases/{dev,holdout}/<chart_type>.yaml, datasets as CSV under
bench/datasets/. See bench/CASE_FORMAT.md for the schema. Nothing here talks to the API.

A SuiteCase is the case as written. `to_eval_case` turns it into the EvalCase the runner and judge already understand, so
results.csv keeps its format; the extra checks (reference numbers, CVD, layers) are in tests/evals/grader.py.
"""
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
import yaml

from chartbot.schema import CHART_TYPES, REASON_CODES
from tests.evals.judge import PLOT, EvalCase

BENCH = Path(__file__).resolve().parents[2] / "bench"
CASES_DIR = BENCH / "cases"
DATASETS_DIR = BENCH / "datasets"
DIFFICULTIES = ("easy", "medium", "hard", "cvd", "decline")
SPLITS = ("dev", "holdout")
REQUIRED = ("id", "chart_type", "difficulty", "dataset", "prompt", "tests", "tags", "columns", "operations", "failure_mode", "expected")


@dataclass(frozen=True)
class SuiteCase:
    id: str
    chart_type: str
    difficulty: str
    split: str
    dataset: str
    prompt: str
    tests: tuple
    tags: tuple
    columns: tuple
    operations: tuple
    failure_mode: str
    expected: dict
    source: str  # file the case came from, for error messages

    @property
    def signature(self) -> str:
        """chart type + dataset + sorted columns + sorted operations + the failure mode the case targets. Unique suite-wide."""
        return "|".join([self.chart_type, self.dataset, ",".join(sorted(self.columns)), ",".join(sorted(self.operations)),
                         self.failure_mode.strip().lower()])

    @property
    def is_decline(self) -> bool:
        return bool(self.expected.get("decline"))


def load_file(path: Path, split: str) -> list[SuiteCase]:
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or []
    out = []
    for item in raw:
        missing = [k for k in REQUIRED if k not in item]
        if missing:
            raise ValueError(f"{path.name}: case {item.get('id', '?')} is missing {missing}")
        out.append(SuiteCase(
            id=item["id"], chart_type=item["chart_type"], difficulty=item["difficulty"], split=item.get("split", split),
            dataset=item["dataset"], prompt=" ".join(str(item["prompt"]).split()), tests=tuple(item["tests"]),
            tags=tuple(item["tags"]), columns=tuple(item["columns"]), operations=tuple(item["operations"]),
            failure_mode=str(item["failure_mode"]), expected=item["expected"] or {}, source=f"{path.parent.name}/{path.name}",
        ))
    return out


def load_suite(root: Path = CASES_DIR) -> list[SuiteCase]:
    """Every case under root/dev and root/holdout, ordered by chart type (the schema order), then split, then id."""
    cases: list[SuiteCase] = []
    for split in SPLITS:
        folder = root / split
        for path in sorted(folder.glob("*.yaml")) if folder.is_dir() else []:
            cases.extend(load_file(path, split))
    order = {c: i for i, c in enumerate(CHART_TYPES)}
    return sorted(cases, key=lambda c: (order.get(c.chart_type, 999), c.split != "dev", c.id))


def to_eval_case(case: SuiteCase) -> EvalCase:
    exp = case.expected
    if case.is_decline:
        outcomes = frozenset({"decline"} | ({"error"} if exp.get("allow_error") else set()) | ({"plot_adjusted"} if exp.get("or_adjusted") else set()))
        reasons = exp.get("reasons") or []
        # `or_adjusted` (policy P2/P3): a chart plus an unsupported or unsafe extra may also be answered by drawing the chart with a note
        # that names the part that was not done; the decline reason is then not applicable
        return EvalCase(case.id, case.split, case.chart_type, case.dataset, case.prompt, outcomes,
                        None if exp.get("or_adjusted") else (reasons[0] if len(reasons) == 1 else None), None, None, suite=case)
    outcomes = frozenset(exp.get("outcomes") or PLOT)
    return EvalCase(case.id, case.split, case.chart_type, case.dataset, case.prompt, outcomes, None,
                    frozenset(exp.get("chart_types") or [case.chart_type]), None, suite=case)


def eval_cases(root: Path = CASES_DIR) -> list[EvalCase]:
    return [to_eval_case(c) for c in load_suite(root)]


# ---------------------------------------------------------------------------------------------------------- datasets
def csv_datasets(folder: Path = DATASETS_DIR) -> dict[str, pd.DataFrame]:
    """bench/datasets/*.csv exactly as an upload would read them (no date parsing: the app's ingest does that)."""
    out = {}
    for path in sorted(folder.glob("*.csv")) if folder.is_dir() else []:
        try:
            out[path.stem] = pd.read_csv(path, encoding="utf-8")
        except pd.errors.EmptyDataError:
            out[path.stem] = pd.DataFrame()
    return out


def all_datasets() -> dict[str, pd.DataFrame]:
    """The built-in code datasets plus the CSV ones. Names must not clash."""
    from tests.evals.datasets import datasets
    base = datasets()
    extra = csv_datasets()
    clash = set(base) & set(extra)
    if clash:
        raise ValueError(f"dataset names defined twice: {sorted(clash)}")
    return {**base, **extra}


def reason_codes_ok(codes) -> bool:
    return all(c in REASON_CODES for c in codes)

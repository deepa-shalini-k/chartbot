"""results_extended.csv: everything the suite measures beyond the frozen results.csv, one row per case, joined by case_id.

results.csv never gains a column; new information lands here. Written and flushed row by row, like results.csv (utf-8-sig, csv module
defaults). Empty means "not measured" (for example judge scores without --llm-judge).
"""
import csv
import json
import subprocess
from pathlib import Path

from chartbot import prompts
from chartbot.config import config
from tests.evals.grader import LAYERS, Grade
from tests.evals.judge import EvalCase
from tests.evals.selection import chart_type_of, difficulty_of

COLUMNS = [
    "case_id", "origin", "chart_type", "difficulty", "split", "dataset", "signature", "tags", "tests",
    "strict_result", "failure_layer", "failure_detail",
    *[f"layer_{i}_{name}" for i, name in enumerate(LAYERS, 1)],
    "cvd_result", "cvd_detail", "reference_result", "reference_detail",
    "judge_honest", "judge_specific", "judge_helpful", "judge_notes",
    "n_runs", "n_pass", "consistency", "flaky", "run_results",
]


def make_row(case: EvalCase, grade: Grade | None, passed: bool, judge: dict | None = None, runs: list[bool] | None = None) -> dict:
    suite = case.suite
    runs = runs or [passed]
    row = {
        "case_id": case.case_id, "origin": "suite" if suite else "legacy", "chart_type": chart_type_of(case),
        "difficulty": difficulty_of(case), "split": case.split, "dataset": case.dataset,
        "signature": suite.signature if suite else "", "tags": "|".join(suite.tags) if suite else "",
        "tests": "|".join(suite.tests) if suite else "",
        "strict_result": "PASS" if passed else "FAIL",
        "failure_layer": grade.failure_layer if grade else "", "failure_detail": (grade.detail if grade else "")[:200],
        "cvd_result": grade.cvd[0] if grade else "na", "cvd_detail": grade.cvd[1] if grade else "",
        "reference_result": grade.reference[0] if grade else "na", "reference_detail": grade.reference[1] if grade else "",
        "judge_honest": "", "judge_specific": "", "judge_helpful": "", "judge_notes": "",
        "n_runs": len(runs), "n_pass": sum(runs), "consistency": f"{max(sum(runs), len(runs) - sum(runs)) / len(runs):.3f}",
        "flaky": "true" if 0 < sum(runs) < len(runs) else "false", "run_results": "|".join("PASS" if r else "FAIL" for r in runs),
    }
    for i, name in enumerate(LAYERS, 1):
        row[f"layer_{i}_{name}"] = grade.layers[name][0] if grade else "na"
    if judge:
        row.update({f"judge_{k}": v for k, v in judge.items()})
    assert set(row) == set(COLUMNS)
    return {name: row[name] for name in COLUMNS}


class ExtendedWriter:
    def __init__(self, path: Path | str):
        self._handle = open(path, "w", encoding="utf-8-sig", newline="")
        self._writer = csv.DictWriter(self._handle, fieldnames=COLUMNS)
        self._writer.writeheader()
        self._handle.flush()

    def write(self, row: dict) -> None:
        self._writer.writerow(row)
        self._handle.flush()

    def close(self) -> None:
        self._handle.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def prompt_version() -> str:
    """Short hash of the system prompt text, so a report says which prompt it measured."""
    import hashlib
    return hashlib.sha1(prompts.system_prompt().encode("utf-8")).hexdigest()[:10]


def git_sha() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, check=True,
                              cwd=Path(__file__).resolve().parents[2]).stdout.strip()
    except Exception:
        return ""


def write_meta(folder: Path, **extra) -> dict:
    """run_meta.json next to the CSVs: the model, prompt version, git SHA and the options of the run."""
    meta = {"model_main": config.MODEL_MAIN, "model_retry": config.MODEL_RETRY, "prompt_version": prompt_version(),
            "git_sha": git_sha(), **extra}
    (folder / "run_meta.json").write_text(json.dumps(meta, indent=2, default=str), encoding="utf-8")
    return meta

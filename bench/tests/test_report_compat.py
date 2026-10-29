"""results.csv is a frozen contract (bench/REPORT_SCHEMA.md). This runs the real runner on a small fixed subset with a stub model
client (no API, no cost) and compares the output with bench/tests/fixtures/golden_report.csv: header and order, column types and
number formats, encoding and line endings, populated latency and token columns, and that new information stays in the sidecar.

Run after every change to tests/evals or bench/:  python -m pytest bench/tests/test_report_compat.py
"""
import csv
import re
from pathlib import Path

import pytest

from tests.evals import extended
from tests.evals.harness import COLUMNS

from conftest import SUBSET_PROMPTS

GOLDEN = Path(__file__).parent / "fixtures" / "golden_report.csv"
LATENCY = ["t_total_s", "t_understand_s", "t_model_s"]
TOKENS = ["input_tokens", "cache_read_tokens", "input_tokens_total", "output_tokens", "total_tokens"]


def golden_rows():
    with open(GOLDEN, encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def kind(value: str) -> str:
    if value == "":
        return "empty"
    if value in ("true", "false"):
        return "bool"
    if re.fullmatch(r"-?\d+", value):
        return "int"
    if re.fullmatch(r"-?\d+\.\d{3}", value):
        return "float3"
    return "str"


def column_kinds(rows):
    """For each column, the set of value kinds the golden file shows (empty cells ignored)."""
    out = {name: set() for name in rows[0]}
    for row in rows:
        for name, value in row.items():
            if kind(value) != "empty":
                out[name].add(kind(value))
    return out


def test_golden_header_is_the_runner_header():
    with open(GOLDEN, encoding="utf-8-sig", newline="") as handle:
        assert next(csv.reader(handle)) == COLUMNS


def test_header_matches_golden_exactly_in_order(run_dir):
    with open(run_dir / "results.csv", encoding="utf-8-sig", newline="") as handle:
        header = next(csv.reader(handle))
    with open(GOLDEN, encoding="utf-8-sig", newline="") as handle:
        assert header == next(csv.reader(handle))


def test_encoding_and_line_endings(run_dir):
    raw = (run_dir / "results.csv").read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf") and raw.count(b"\n") == raw.count(b"\r\n")


def test_dtypes_and_formats_match_golden(run_dir):
    allowed = column_kinds(golden_rows())
    with open(run_dir / "results.csv", encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == len(SUBSET_PROMPTS)
    for row in rows:
        for name, value in row.items():
            if value != "":
                assert kind(value) in allowed[name], (name, value, allowed[name])
            if name in ("result",):
                assert value in ("PASS", "FAIL")


def test_latency_and_tokens_are_populated_and_numeric(run_dir):
    with open(run_dir / "results.csv", encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    for row in rows:
        for name in LATENCY:
            assert float(row[name]) > 0, (row["case_id"], name)
        for name in TOKENS:
            assert int(row[name]) > 0, (row["case_id"], name)
        assert int(row["total_tokens"]) == int(row["input_tokens_total"]) + int(row["output_tokens"])
        assert row["model_served"] == "stub-model" and row["cache_state"] == "warm"
    plots = [r for r in rows if r["actual_outcome"] == "plot"]
    assert plots and all(float(r["t_render_s"]) > 0 for r in plots)
    assert all(r["t_render_s"] == "" for r in rows if r["actual_outcome"] == "decline")  # an unentered stage is empty, not 0


def test_new_information_lives_in_the_sidecar_only(run_dir):
    with open(run_dir / "results_extended.csv", encoding="utf-8-sig", newline="") as handle:
        side = list(csv.DictReader(handle))
    with open(run_dir / "results.csv", encoding="utf-8-sig", newline="") as handle:
        main = list(csv.DictReader(handle))
    assert [r["case_id"] for r in side] == [r["case_id"] for r in main]  # joined by case_id, same order
    assert list(side[0]) == extended.COLUMNS
    new_info = {"failure_layer", "cvd_result", "reference_result", "difficulty", "signature", "flaky", "judge_honest"}
    assert new_info <= set(extended.COLUMNS) and not new_info & set(COLUMNS)  # new information is sidecar-only
    assert (run_dir / "run_meta.json").exists()

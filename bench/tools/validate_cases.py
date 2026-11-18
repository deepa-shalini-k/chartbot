"""Validate every case in bench/cases: schema, ids, dataset and column existence, expected-spec sanity, and that each reference
solution actually runs on its dataset and yields what the case compares against. Exits 1 on any problem.

    python -m bench.tools.validate_cases [--chart-type bar] [--no-reference]
"""
import argparse
import re
import sys

import numpy as np
import pandas as pd

from chartbot import prep
from chartbot.recipes import dispatch
from chartbot.schema import CHART_TYPES, REASON_CODES, ChartSpec
from tests.evals import grader, newcases
from tests.evals.judge import Observed

DECLINE_KINDS = {"absent_column", "structural", "not_chart", "unsupported", "unsafe", "degenerate"}
ID_RE = re.compile(r"^(?P<chart>[a-z_0-9]+)-(?:(?P<hold>holdout)-)?(?P<diff>easy|medium|hard|cvd|decline)-(?P<n>\d{3})$")
EXPECTED_KEYS = {"decline", "must_not_render_chart", "reasons", "message_regex", "allow_error", "suggestion", "outcomes", "chart_types",
                 "trace_types", "mappings", "derived", "aggregation", "axis_order", "reference", "references", "compare", "points", "title",
                 "states_aggregation", "example",
                 "axis_titles", "colorbar", "legend", "log_axis", "cvd", "note", "na", "note_regex", "or_adjusted", "cvd_waived_by_note"}


def check_example(case, frame) -> list[str]:
    """expected.example is an ideal answer: {spec: <ChartSpec dict>, transform: <python defining transform(df)>, headline, adjustments}.
    It is rendered through the app's own prep and recipes, then graded exactly as a live answer would be. If it does not pass, the
    case asks for something the app cannot draw or the expectations are wrong: a broken case is worse than none."""
    ex = case.expected.get("example")
    if not ex or "spec" not in ex:
        return ["success cases need expected.example.spec (an ideal ChartSpec that renders offline and passes this case's own checks)"]
    try:
        spec = ChartSpec.model_validate(ex["spec"])
        df = frame.copy()
        if ex.get("transform"):
            ns = {"pd": pd, "np": np}
            exec(compile(ex["transform"], "<transform>", "exec"), ns)
            df = ns["transform"](df)
        data = prep.run_prep(df, spec.prep)
        fig, notes = dispatch.render(spec, data, bool(ex.get("transform")))
    except Exception as error:
        return [f"example does not render offline: {type(error).__name__}: {error}"[:300]]
    adjustments = list(ex.get("adjustments") or []) + notes  # the app's own notes (a caps note, the unsafe-palette note ...) count, as in a live run
    observed = Observed(outcome="plot_adjusted" if adjustments else "plot", chart_type=spec.chart_type, spec=spec, figure=fig,
                        needs_transform=bool(ex.get("transform")), headline=ex.get("headline"), adjustments=adjustments)
    result = grader.grade_success(newcases.to_eval_case(case), observed, frame)
    return [] if result.passed else [f"the example answer fails its own case at layer {result.failure_layer}: {result.detail}"]


def validate_case(case, frames, check_reference=True, check_examples=True) -> list[str]:
    errs = []
    m = ID_RE.match(case.id)
    if not m:
        errs.append("id must look like <chart_type>-<difficulty>-NNN (holdout: <chart_type>-holdout-<difficulty>-NNN)")
    else:
        if m["chart"] != case.chart_type:
            errs.append("id does not start with the chart type")
        if m["diff"] != case.difficulty:
            errs.append("id difficulty differs from the difficulty field")
        if bool(m["hold"]) != (case.split == "holdout"):
            errs.append("id and folder disagree about holdout")
    if case.chart_type not in CHART_TYPES:
        errs.append(f"unknown chart_type {case.chart_type!r}")
    if case.difficulty not in newcases.DIFFICULTIES:
        errs.append(f"unknown difficulty {case.difficulty!r}")
    if not case.prompt.strip() or len(case.prompt) > 700:
        errs.append("prompt is empty or longer than 700 characters")
    if not case.tests or not case.operations or not case.failure_mode.strip():
        errs.append("tests, operations and failure_mode must all be filled in")
    if not case.source.startswith(case.split + "/"):
        errs.append(f"case is in {case.source} but says split={case.split}")
    if case.source.split("/")[1] != f"{case.chart_type}.yaml":
        errs.append("file name must be <chart_type>.yaml")
    exp = case.expected
    unknown = set(exp) - EXPECTED_KEYS
    if unknown:
        errs.append(f"unknown expected keys {sorted(unknown)}")
    frame = frames.get(case.dataset)
    if frame is None:
        errs.append(f"unknown dataset {case.dataset!r}")
    else:
        missing = [c for c in case.columns if c not in frame.columns]
        if missing:
            errs.append(f"columns not in dataset {case.dataset}: {missing} (list only columns that exist; name absent ones in the prompt)")
    if case.is_decline:
        if case.difficulty != "decline":
            errs.append("a decline case must have difficulty: decline")
        if exp.get("must_not_render_chart") is not True:
            errs.append("decline cases need expected.must_not_render_chart: true")
        reasons = exp.get("reasons") or []
        if not reasons or not set(reasons) <= set(REASON_CODES):
            errs.append(f"expected.reasons must be a non-empty subset of {REASON_CODES}")
        if not exp.get("message_regex"):
            errs.append("decline cases need expected.message_regex (what a good message mentions)")
        for pattern in exp.get("message_regex") or []:
            try:
                re.compile(pattern)
            except re.error as error:
                errs.append(f"bad message_regex {pattern!r}: {error}")
        if not DECLINE_KINDS & set(case.tags):
            errs.append(f"tags need one decline kind of {sorted(DECLINE_KINDS)}")
    else:
        if case.difficulty == "decline":
            errs.append("difficulty decline needs expected.decline: true")
        bad = set(exp.get("chart_types") or [case.chart_type]) - set(CHART_TYPES)
        if bad:
            errs.append(f"expected.chart_types has unknown {sorted(bad)}")
        if case.difficulty == "cvd" and not (exp.get("cvd") or exp.get("note_regex")):
            errs.append("cvd cases need expected.cvd: {categorical|greyscale|continuous|redundant: true}, or expected.note_regex when the user "
                        "demands an unsafe palette (policy P1: draw it, say what it costs)")
        if case.difficulty == "hard" and len(case.operations) < 2:
            errs.append("hard cases combine at least two operations")
        if not (exp.get("compare") or exp.get("points") or exp.get("mappings") or exp.get("axis_order") or exp.get("note_regex")):
            errs.append("a success case needs a numeric (compare) or structural (points, mappings, axis_order) expectation, or a note_regex, "
                        "not just 'a chart appeared'")
        if bool(exp.get("compare")) != bool(exp.get("reference") or exp.get("references")):
            errs.append("expected.reference (or references) and expected.compare go together")
        if check_reference and frame is not None:
            for name, code in grader.reference_variants(exp).items():
                try:
                    ref = grader.run_reference(code, frame)
                    if ref.empty:
                        errs.append(f"reference {name} produced no rows")
                    for item in exp.get("compare") or []:
                        if "axis" not in item or "ref" not in item:
                            errs.append("every compare item needs axis and ref")
                        elif item["ref"] not in ref:
                            errs.append(f"compare names reference column {item['ref']!r} which reference {name} lacks (has {list(ref.columns)})")
                except Exception as error:
                    errs.append(f"reference {name} fails: {type(error).__name__}: {error}"[:240])
        if check_examples and frame is not None and not errs:
            errs += check_example(case, frame)
    return errs


def main(argv=None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--chart-type", action="append")
    p.add_argument("--no-reference", action="store_true", help="skip running the reference solutions")
    p.add_argument("--no-example", action="store_true", help="skip rendering the example answers")
    a = p.parse_args(argv)
    try:
        cases = newcases.load_suite()
    except Exception as error:
        print(f"cannot load cases: {error}")
        return 1
    frames = newcases.all_datasets()
    seen, bad = set(), 0
    for case in cases:
        if a.chart_type and case.chart_type not in a.chart_type:
            continue
        errs = validate_case(case, frames, not a.no_reference, not a.no_example)
        if case.id in seen:
            errs.append("duplicate id")
        seen.add(case.id)
        for e in errs:
            print(f"{case.source}:{case.id}: {e}")
        bad += bool(errs)
    print(f"{len(seen)} cases checked, {bad} with problems")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

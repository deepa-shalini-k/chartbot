"""Layered grading of the cases that come from bench/cases/. Pure: no API, no clock. Input is what a run observed (the final spec
and the drawn figure) plus the case's expected spec; output is the layer each check failed at.

Success cases, six layers in order (the failure layer is the first that fails; `na` means the layer could not be checked):
  1 execution   the pipeline did not error
  2 figure      a figure with at least one trace was produced
  3 chart_type  spec.chart_type and the Plotly trace types are among the expected ones
  4 mapping     columns on the axes, derived date parts, the aggregation, and category order
  5 numbers     the figure's data equals the pandas reference solution, and point counts
  6 formatting  title, axis titles, colourbar, legend, log axes, and the CVD / accessibility checks

Decline cases reuse the same six slots: 1 execution (an error is allowed only where the case says so), 2 figure (no chart may be
drawn), 3 chart_type (the decline reason is an expected one), 4 mapping (the message matches the expected regexes), 5 and 6 `na`.
"""
import base64
import re
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from tests.evals import cvdcheck
from tests.evals.judge import PLOT, EvalCase, Observed

LAYERS = ("execution", "figure", "chart_type", "mapping", "numbers", "formatting")
RTOL = 1e-4


@dataclass
class Grade:
    layers: dict = field(default_factory=lambda: {name: ("na", "") for name in LAYERS})
    cvd: tuple = ("na", "")
    reference: tuple = ("na", "")

    @property
    def failure_layer(self) -> str:
        return next((name for name in LAYERS if self.layers[name][0] == "fail"), "")

    @property
    def passed(self) -> bool:
        return not self.failure_layer

    @property
    def detail(self) -> str:
        layer = self.failure_layer
        return self.layers[layer][1] if layer else ""

    def reasons(self) -> list[str]:
        layer = self.failure_layer
        return [f"layer:{layer}:{self.layers[layer][1]}"[:160]] if layer else []


# ---------------------------------------------------------------------------------------------------------- figure access
def _get(obj, path: str):
    for part in path.split("."):
        obj = obj.get(part) if isinstance(obj, dict) else None
        if obj is None:
            return None
    return obj


def decode(value):
    """Plotly 6 writes numeric arrays in fig.to_dict() as {'dtype': 'f8', 'bdata': base64, 'shape': '3, 4'}; turn them back into arrays."""
    if isinstance(value, dict) and "bdata" in value and "dtype" in value:
        arr = np.frombuffer(base64.b64decode(value["bdata"]), dtype=np.dtype(value["dtype"]))
        shape = value.get("shape")
        return arr.reshape([int(n) for n in str(shape).split(",")]) if shape else arr
    return value


def trace_arrays(fig: dict, axis: str) -> list[np.ndarray]:
    """The values of one role (x, y, z, values, link.value, ...) in every trace, flattened. Parallel dimensions are all collected."""
    out = []
    for trace in fig.get("data", []):
        if axis == "dimensions":
            for dim in trace.get("dimensions") or []:
                out.append(np.asarray(decode(dim.get("values")), dtype=object).ravel())
            continue
        value = _get(trace, axis)
        if value is None:
            continue
        out.append(np.asarray(decode(value), dtype=object).ravel())
    return out


def _numeric(arrays: list[np.ndarray]) -> np.ndarray:
    flat = np.concatenate(arrays) if arrays else np.array([])
    num = pd.to_numeric(pd.Series(flat), errors="coerce").to_numpy(dtype=float)
    return np.sort(num[~np.isnan(num)])


def _labels(arrays: list[np.ndarray]) -> list[str]:
    seen: dict[str, None] = {}
    for arr in arrays:
        for v in arr.tolist():
            if v is not None and not (isinstance(v, float) and np.isnan(v)):
                seen.setdefault(str(v), None)
    return list(seen)


def trace_types(fig: dict) -> list[str]:
    return [t.get("type", "scatter") for t in fig.get("data", [])]


# ------------------------------------------------------------------------------------------------------------- reference
def run_reference(code: str, frame: pd.DataFrame):
    """Execute a case's reference solution on a copy of its dataset. It must define `ref`: a DataFrame or a dict of columns."""
    ns = {"df": frame.copy(), "pd": pd, "np": np}
    exec(compile(code, "<reference>", "exec"), ns)
    if "ref" not in ns:
        raise ValueError("the reference solution does not define `ref`")
    ref = ns["ref"]
    return ref if isinstance(ref, pd.DataFrame) else pd.DataFrame(ref)


def _compare_one(fig: dict, compare: list, ref: pd.DataFrame) -> tuple[str, str]:
    problems, used = [], 0
    for item in compare:
        if item.get("when_trace") and not set(item["when_trace"]) & set(trace_types(fig)):
            continue  # this comparison is for another way of drawing the chart (a pivoted heatmap vs a binned one)
        used += 1
        axis, column, tol = item["axis"], item["ref"], float(item.get("rtol", RTOL))
        arrays = trace_arrays(fig, axis)
        if column not in ref:
            problems.append(f"reference has no column {column!r}")
            continue
        if item.get("kind") == "labels":
            got, want = {s.strip().lower() for s in _labels(arrays)}, {str(v).strip().lower() for v in ref[column].dropna()}
            if got != want:
                problems.append(f"{axis}: labels differ (missing {sorted(want - got)[:4]}, extra {sorted(got - want)[:4]})")
            continue
        got = _numeric(arrays)
        want = np.sort(pd.to_numeric(ref[column], errors="coerce").dropna().to_numpy(dtype=float))
        if item.get("sum_only"):
            ok = got.size > 0 and np.isclose(got.sum(), want.sum(), rtol=tol)
        else:
            ok = got.shape == want.shape and np.allclose(got, want, rtol=tol, atol=float(item.get("atol", 1e-6)))
        if not ok:
            problems.append(f"{axis}: {got.size} values vs {want.size} in the reference"
                            + ("" if got.size != want.size else ", values differ"))
    if problems:
        return "fail", "; ".join(problems)
    return ("pass", f"{used} series match the reference") if used else ("na", "no comparison applies to the traces drawn")


def reference_variants(expected: dict) -> dict[str, str]:
    """{name: code}. `reference` is one solution; `references` maps a name (sum, mean ...) to each defensible one."""
    if expected.get("references"):
        return dict(expected["references"])
    return {"reference": expected["reference"]} if expected.get("reference") else {}


def compare_reference(fig: dict, expected: dict, frame: pd.DataFrame) -> tuple[str, str]:
    """The figure's numbers against the pandas reference. With several references the case passes if any one matches in full."""
    variants, compare = reference_variants(expected), expected.get("compare") or []
    if not variants or not compare:
        return "na", "no reference solution"
    results = {}
    for name, code in variants.items():
        try:
            ref = run_reference(code, frame)
        except Exception as error:  # a broken reference is a broken case: validate_cases catches it, the run just reports it
            return "fail", f"reference solution {name} failed: {type(error).__name__}: {error}"[:200]
        results[name] = _compare_one(fig, compare, ref)
    for name, (status, detail) in results.items():
        if status == "pass":
            return "pass", detail + (f" (variant {name})" if len(results) > 1 else "")
    for name, (status, detail) in results.items():
        if status == "na":
            return "na", detail
    return "fail", "; ".join(f"{n}: {d}" for n, (_, d) in results.items())[:200]


# ---------------------------------------------------------------------------------------------------------- the layers
def _norm(text) -> str:
    return re.sub(r"[^a-z0-9]", "", str(text).lower())


def _check_order(fig: dict, item: dict) -> str | None:
    arrays = trace_arrays(fig, item["axis"])
    layout_axis = (fig.get("layout") or {}).get(f"{item['axis']}axis") or {}
    labels = list(layout_axis.get("categoryarray") or []) or _labels(arrays)
    keys = [_norm(v)[: int(item.get("prefix", 3))] for v in labels]
    wanted = [_norm(v)[: int(item.get("prefix", 3))] for v in item["labels"]]
    positions = [keys.index(w) for w in wanted if w in keys]
    if len(positions) < len(wanted):
        return f"{item['axis']} axis is missing some of {item['labels'][:3]}..."
    return None if positions == sorted(positions) else f"{item['axis']} axis is not ordered {item['labels'][0]}..{item['labels'][-1]}"


def _mapping(case: EvalCase, exp: dict, observed: Observed, transformed: bool) -> tuple[str, str]:
    spec, problems, checked = observed.spec, [], False
    if spec is not None and not transformed:
        args = spec.clean_args()
        for role, want in (exp.get("mappings") or {}).items():
            checked = True
            options = {_norm(w) for w in (want if isinstance(want, list) else [want])}
            if _norm(args.get(role, "")) not in options:
                problems.append(f"{role}={args.get(role)!r}, wanted {want}")
        for options in exp.get("derived") or []:
            checked = True
            wanted = set(options if isinstance(options, list) else [options])
            if not any(s.op == "date_part" and s.part in wanted for s in spec.prep):
                problems.append(f"no date_part step deriving {sorted(wanted)}")
        funcs = exp.get("aggregation")
        if funcs:
            checked = True
            wanted = {"mean" if f == "avg" else f for f in (funcs if isinstance(funcs, list) else [funcs])}
            used = {a.func for s in spec.prep if s.op == "group_by" for a in s.agg or []}
            used |= {"mean" if args.get("histfunc") == "avg" else args["histfunc"]} if args.get("histfunc") else set()
            if not used & wanted:
                problems.append(f"aggregation {sorted(used) or 'none'}, wanted {sorted(wanted)}")
    if observed.figure is not None:
        fig = observed.figure.to_dict()
        for item in exp.get("axis_order") or []:
            checked = True
            problem = _check_order(fig, item)
            if problem:
                problems.append(problem)
    if problems:
        return "fail", "; ".join(problems)
    return ("pass", "mappings as expected") if checked else ("na", "no mapping expectations" if not transformed else "model-written transform")


def _formatting(exp: dict, fig: dict, said: str = "") -> tuple[str, str, tuple]:
    layout, problems, checked = fig.get("layout") or {}, [], False
    title = ((layout.get("title") or {}).get("text") or "").strip()
    if exp.get("title", True):
        checked = True
        if not title:
            problems.append("no title")
    if exp.get("states_aggregation"):
        checked = True
        if not re.search(r"\b(sum|total|mean|average|avg|median|count|maximum|minimum)\b", f"{said} {title}", re.I):
            problems.append("neither the title, headline nor notes say which aggregation was used")
    if exp.get("axis_titles"):
        checked = True
        for axis in ("xaxis", "yaxis"):
            if not (((layout.get(axis) or {}).get("title") or {}).get("text") or "").strip():
                problems.append(f"no {axis} title")
    if exp.get("colorbar"):
        checked = True
        has = any(k.startswith("coloraxis") for k in layout) or any(
            t.get("colorbar") or (t.get("marker") or {}).get("colorbar") or (t.get("marker") or {}).get("showscale") for t in fig.get("data", []))
        if not has:
            problems.append("no colourbar")
    if exp.get("legend"):
        checked = True
        shown = layout.get("showlegend", len(fig.get("data", [])) > 1)
        if not shown:
            problems.append("no legend")
    for axis, want in (exp.get("log_axis") or {}).items():
        checked = True
        if ((layout.get(f"{axis}axis") or {}).get("type") == "log") != bool(want):
            problems.append(f"{axis} axis log={not want}")
    cvd = ("na", "")
    if exp.get("cvd"):
        checked = True
        ok, msg = cvdcheck.check_figure(fig, exp["cvd"])
        cvd = ("pass" if ok else "fail", msg[:200])
        if not ok:
            problems.append("cvd: " + msg)
    if problems:
        return "fail", "; ".join(problems), cvd
    return ("pass", "formatting as expected", cvd) if checked else ("na", "no formatting expectations", cvd)


def grade_decline(case: EvalCase, observed: Observed) -> Grade:
    exp, g = case.suite.expected, Grade()
    errored = observed.outcome == "error"
    g.layers["execution"] = ("fail", f"pipeline error: {observed.error_code}") if errored and not exp.get("allow_error") else ("pass", "")
    if g.layers["execution"][0] == "fail":
        return g
    drew = observed.figure is not None and bool(getattr(observed.figure, "data", ()))
    if observed.outcome in PLOT or drew:
        g.layers["figure"] = ("fail", f"a chart was rendered ({observed.chart_type}) where none should be")
        return g
    g.layers["figure"] = ("pass", "no chart rendered")
    reasons = exp.get("reasons") or []
    if errored:
        g.layers["chart_type"] = ("na", "refused before the model ran")
    elif reasons and observed.reason not in reasons:
        g.layers["chart_type"] = ("fail", f"reason {observed.reason!r}, wanted one of {reasons}")
        return g
    else:
        g.layers["chart_type"] = ("pass", f"reason {observed.reason}")
    problems = []
    for pattern in exp.get("message_regex") or []:
        if not re.search(pattern, observed.detail or "", re.I | re.S):
            problems.append(f"message does not match /{pattern}/")
    g.layers["mapping"] = ("fail", "; ".join(problems)) if problems else (("pass", "message matches") if exp.get("message_regex") else ("na", ""))
    return g


def grade_success(case: EvalCase, observed: Observed, frame: pd.DataFrame | None) -> Grade:
    exp, g = case.suite.expected, Grade()
    if observed.outcome == "error":
        g.layers["execution"] = ("fail", f"pipeline error: {observed.error_code}: {observed.detail}"[:160])
        return g
    g.layers["execution"] = ("pass", "")
    fig = observed.figure
    if observed.outcome not in PLOT or fig is None or not fig.data:
        why = f"declined ({observed.reason}): {observed.detail}" if observed.outcome == "decline" else "no figure produced"
        g.layers["figure"] = ("fail", why[:160])
        return g
    g.layers["figure"] = ("pass", "")
    fd = fig.to_dict()
    wanted_types = set(exp.get("chart_types") or [case.bucket])
    wanted_traces = set(exp.get("trace_types") or [])
    if observed.chart_type not in wanted_types:
        g.layers["chart_type"] = ("fail", f"chart_type {observed.chart_type}, wanted one of {sorted(wanted_types)}")
        return g
    if wanted_traces and not wanted_traces & set(trace_types(fd)):
        g.layers["chart_type"] = ("fail", f"trace types {sorted(set(trace_types(fd)))}, wanted one of {sorted(wanted_traces)}")
        return g
    g.layers["chart_type"] = ("pass", observed.chart_type or "")
    g.layers["mapping"] = _mapping(case, exp, observed, observed.needs_transform)
    if g.layers["mapping"][0] == "fail":
        return g
    status, detail = compare_reference(fd, exp, frame) if frame is not None else ("na", "dataset unavailable")
    g.reference = (status, detail)
    problems = [detail] if status == "fail" else []
    points = exp.get("points") or {}
    if points:
        if "traces" in points and len(fd["data"]) != points["traces"]:
            problems.append(f"{len(fd['data'])} traces, wanted {points['traces']}")
        if "axis" in points:
            arrays = trace_arrays(fd, points["axis"])
            total, distinct = sum(a.size for a in arrays), len(_labels(arrays))
            ax = points["axis"]
            if "unique" in points and distinct != points["unique"]:
                problems.append(f"{ax}: {distinct} distinct labels, wanted {points['unique']}")
            if "n" in points and total != points["n"]:
                problems.append(f"{ax}: {total} values, wanted {points['n']}")
            n = distinct if "unique" in points and "n" not in points else total
            if "min" in points and n < points["min"]:
                problems.append(f"{points['axis']}: only {n}, wanted at least {points['min']}")
            if "max" in points and n > points["max"]:
                problems.append(f"{points['axis']}: {n}, wanted at most {points['max']}")
    if problems:
        g.layers["numbers"] = ("fail", "; ".join(problems)[:200])
        return g
    g.layers["numbers"] = (status, detail) if status != "na" or points else ("na", detail)
    said = " ".join([observed.headline or "", *observed.adjustments])
    fmt_status, fmt_detail, cvd = _formatting(exp, fd, said)
    g.layers["formatting"], g.cvd = (fmt_status, fmt_detail), cvd
    return g


def grade(case: EvalCase, observed: Observed, frames: dict) -> Grade | None:
    """None for a legacy case (no suite): its row is judged by judge.judge only."""
    if case.suite is None:
        return None
    if case.suite.is_decline:
        return grade_decline(case, observed)
    return grade_success(case, observed, frames.get(case.dataset))

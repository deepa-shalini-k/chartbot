"""Fixture health: every chart type renders on its assigned dataset through the real offline pipeline path. No API.

If this passes and a live eval case on the same dataset and chart type fails, the model is at fault, not the fixture.
"""
import os

import pytest

from chartbot.schema import CHART_TYPES
from tests.evals.coverage import COVERAGE, DOC_PATH, render_doc
from tests.evals.datasets import datasets
from tests.evals.render_path import render_spec

FIXTURES = [(chart_type, index, fixture) for chart_type, fixtures in COVERAGE.items() for index, fixture in enumerate(fixtures)]


@pytest.fixture(scope="module")
def frames():
    return datasets()


def test_every_chart_type_has_a_fixture():
    assert list(COVERAGE) == CHART_TYPES
    assert all(COVERAGE[chart_type] for chart_type in CHART_TYPES)


@pytest.mark.parametrize("chart_type,index,fixture", FIXTURES, ids=[f"{c}-{i}-{f.dataset}" for c, i, f in FIXTURES])
def test_fixture_renders(frames, chart_type, index, fixture):
    assert fixture.dataset in frames, f"unknown dataset {fixture.dataset}"
    assert fixture.spec.chart_type == chart_type
    figure, _ = render_spec(fixture.spec, frames[fixture.dataset].copy())
    assert len(figure.data) >= 1


def test_coverage_doc_is_current():
    with open(DOC_PATH, encoding="utf-8", newline="") as handle:
        assert handle.read().replace("\r\n", "\n") == render_doc(), "run: python -m tests.evals.coverage"


def _pie_figure(frames, index):
    fixture = COVERAGE["pie"][index]
    assert fixture.dataset == "pie_launches"
    return render_spec(fixture.spec, frames[fixture.dataset].copy())[0]


def _hole_text(figure):
    return [a.text.replace("<b>", "").replace("</b>", "") for a in sorted(figure.layout.annotations, key=lambda a: -a.y) if a.x == 0]


def test_pie_fixtures_show_the_right_total_in_the_hole(frames):
    pies = {f.note.split(":")[0]: i for i, f in enumerate(COVERAGE["pie"]) if f.dataset == "pie_launches"}
    assert _hole_text(_pie_figure(frames, pies["count-based"])) == ["499", "Launches"]
    assert _hole_text(_pie_figure(frames, pies["no values column"])) == ["499", "rows"]
    assert _hole_text(_pie_figure(frames, pies["mean-based"])) == []
    figure = _pie_figure(frames, pies["sum-based, 20 slices"])
    assert "Other" in list(figure.data[0].labels) and len(figure.data[0].labels) == 9
    cost = frames["pie_launches"]["CostMillions"].sum()
    assert abs(sum(figure.data[0].values) - cost) < 1e-6
    trace = _pie_figure(frames, pies["user colours win over the palette"]).data[0]
    # categories take the user's colours in the order they appear in the data, as for every other chart type
    assert dict(zip(trace.labels, trace.marker.colors)) == {"Failure": "#2a9d8f", "Partial Failure": "orange", "Prelaunch Failure": "grey", "Success": "purple"}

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

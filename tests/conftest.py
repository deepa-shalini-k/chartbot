import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

REAL_TRACES = os.path.join(os.path.dirname(os.path.dirname(__file__)), "logs", "traces")


@pytest.fixture(autouse=True)
def _tracing_off_by_default(monkeypatch):
    """Tracing is opt-in via CHARTBOT_TRACE_DIR; a developer's setting must never make tests write real traces.
    Tests of tracing itself set it to a tmp_path directory."""
    monkeypatch.delenv("CHARTBOT_TRACE_DIR", raising=False)


def _snapshot(directory: str) -> dict:
    found = {}
    for folder, _, files in os.walk(directory):
        for name in files:
            path = os.path.join(folder, name)
            found[os.path.relpath(path, directory)] = os.path.getsize(path)
    return found


@pytest.fixture(scope="session", autouse=True)
def _suite_leaves_real_traces_alone():
    """Fail the run if anything under logs/traces/ appeared or grew while the suite ran."""
    before = _snapshot(REAL_TRACES)
    yield
    after = _snapshot(REAL_TRACES)
    changed = sorted(name for name in after if before.get(name) != after[name])
    assert not changed, f"The test suite wrote into logs/traces/: {changed}"

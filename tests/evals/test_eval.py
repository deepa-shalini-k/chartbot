import os

import pytest

from tests.evals import run_eval
from tests.evals.cases import CASES, datasets


def test_case_set_is_well_formed():
    from chartbot.schema import REASON_CODES
    assert 38 <= len(CASES) <= 45
    sets = datasets()
    for dataset, prompt, outcomes, reason in CASES:
        assert dataset in sets and prompt and outcomes
        assert reason is None or reason in REASON_CODES
    expected = {reason for *_, reason in CASES if reason}
    assert expected == set(REASON_CODES) - {"empty_result"}  # empty_result is raised by code, not the model


@pytest.mark.skipif(os.getenv("CHARTBOT_EVAL") != "1", reason="live eval; set CHARTBOT_EVAL=1")
def test_live_eval_meets_floor():
    summary = run_eval.run()
    assert summary["outcome_accuracy"] >= 0.85

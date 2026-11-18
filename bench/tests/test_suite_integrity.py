"""The case suite stays valid and distinct. Runs with the normal test run, so a bad or duplicated case fails CI."""
from bench.tools import check_distinct, validate_cases


def test_every_case_validates_and_its_reference_runs():
    assert validate_cases.main([]) == 0


def test_cases_are_distinct():
    assert check_distinct.main([]) == 0

import pandas as pd
import pytest

from chartbot import prep
from chartbot.errors import EmptyResult, SpecInvalid
from chartbot.schema import PrepStep
from tests.fixtures import sample_df


def step(**kw) -> PrepStep:
    return PrepStep(**kw)


def test_filter_equals_is_case_insensitive():
    out = prep.run_prep(sample_df(), [step(op="filter", column="region", operator="==", value="north")])
    assert set(out.region) == {"North"}


def test_filter_numeric_and_between():
    out = prep.run_prep(sample_df(), [step(op="filter", column="sales", operator="between", values=["100", "200"])])
    assert out.sales.between(100, 200).all()


def test_filter_in_and_not_in():
    df = sample_df()
    assert set(prep.run_prep(df, [step(op="filter", column="region", operator="in", values=["North", "South"])]).region) == {"North", "South"}
    assert "North" not in set(prep.run_prep(df, [step(op="filter", column="region", operator="not_in", values=["North"])]).region)


def test_filter_dates():
    out = prep.run_prep(sample_df(), [step(op="filter", column="date", operator=">=", value="2023-06-01")])
    assert (out.date >= pd.Timestamp("2023-06-01")).all()


def test_filter_no_match_is_empty_result():
    with pytest.raises(EmptyResult):
        prep.run_prep(sample_df(), [step(op="filter", column="region", operator="==", value="Gotham")])


def test_filter_bad_number():
    with pytest.raises(SpecInvalid):
        prep.run_prep(sample_df(), [step(op="filter", column="sales", operator=">", value="lots")])


def test_group_by_with_named_aggregates():
    steps = [step(op="group_by", by=["region"], agg=[
        {"column": "sales", "func": "sum", "as_name": "total_sales"}, {"column": "units", "func": "mean"}])]
    out = prep.run_prep(sample_df(), steps)
    assert list(out.columns) == ["region", "total_sales", "units"] and len(out) == 4
    assert out.total_sales.sum() == pytest.approx(sample_df().sales.sum())


def test_group_by_without_agg_counts_rows():
    out = prep.run_prep(sample_df(), [step(op="group_by", by=["region"])])
    assert out["count"].sum() == 120


def test_group_by_sum_of_text_rejected():
    with pytest.raises(SpecInvalid):
        prep.run_prep(sample_df(), [step(op="group_by", by=["region"], agg=[{"column": "category", "func": "sum"}])])


def test_missing_column_rejected():
    with pytest.raises(SpecInvalid):
        prep.run_prep(sample_df(), [step(op="sort", column="nope")])


def test_top_n_groups_other():
    df = sample_df()
    steps = [
        step(op="group_by", by=["label"], agg=[{"column": "sales", "func": "sum"}]),
        step(op="top_n", column="label", rank_by="sales", n=5),
    ]
    out = prep.run_prep(df, steps)
    assert len(out) == 6 and "Other" in set(out.label)
    assert out.sales.sum() == pytest.approx(df.sales.sum())


def test_date_part_month_name_is_ordered():
    out = prep.run_prep(sample_df(), [step(op="date_part", column="date", part="month_name", as_name="month")])
    assert out["month"].cat.ordered and out["month"].cat.categories[0] == "January"


def test_date_part_year_default_name():
    out = prep.run_prep(sample_df(), [step(op="date_part", column="date", part="year")])
    assert "date_year" in out.columns and set(out.date_year) == {2022.0, 2023.0}


def test_date_part_on_non_date_rejected():
    with pytest.raises(SpecInvalid):
        prep.run_prep(sample_df(), [step(op="date_part", column="region", part="year")])


def test_sort_and_cast():
    out = prep.run_prep(sample_df(), [step(op="sort", column="sales", ascending=False), step(op="cast_categorical", columns=["year"])])
    assert out.sales.is_monotonic_decreasing
    assert out.year.iloc[0] == "2020" or isinstance(out.year.iloc[0], str)


def test_steps_apply_in_order():
    steps = [
        step(op="filter", column="category", operator="==", value="Tech"),
        step(op="group_by", by=["region"], agg=[{"column": "sales", "func": "sum"}]),
        step(op="sort", column="sales", ascending=False),
    ]
    out = prep.run_prep(sample_df(), steps)
    tech_total = sample_df().query("category == 'Tech'").sales.sum()
    assert out.sales.sum() == pytest.approx(tech_total)

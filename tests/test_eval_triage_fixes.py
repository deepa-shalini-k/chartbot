"""Regression tests for the fixes that came out of the triage of eval run 20261029T170017Z (bench/reports/triage-*.md).
Each test names the case ids whose failure it pins. Offline: a fake model, no network."""
import numpy as np
import pandas as pd
import pytest

from chartbot import prep, prompts, session, theme, validate
from chartbot.config import config
from chartbot.errors import SpecInvalid
from chartbot.llm import TransformCode
from chartbot.profiler import profile_dataframe
from chartbot.schema import ChartSpec, ModelResponse, PrepStep, WireResponse, WireSpec, spec_from_wire
from tests.fixtures import sample_df
from tests import test_pipeline as tp


def steps(*items):
    return [PrepStep(**item) for item in items]


# ---------------------------------------------------------------------------------------------------- prep before a transform
def test_only_row_preserving_steps_run_before_a_transform():
    """line_map-hard-002, line_geo-hard-005, funnel-cvd-003, funnel_area-medium-002, line_polar-hard-003, imshow-medium-003: a group_by or
    top_n ahead of the transform removed the columns and rows its code reads (KeyError 'stop_order' / 'channel' / 'month')."""
    given = steps({"op": "filter", "column": "region", "operator": "==", "value": "North"},
                  {"op": "group_by", "by": ["region"], "agg": [{"column": "sales", "func": "sum"}]},
                  {"op": "top_n", "column": "region", "n": 2},
                  {"op": "sort", "column": "sales"})
    assert [s.op for s in prep.before_transform(given)] == ["filter", "sort"]


def test_pipeline_gives_the_transform_the_uploaded_columns(sid):
    spec = tp.bar(args={"x": "region", "y": "total"}, prep=[
        {"op": "group_by", "by": ["region"], "agg": [{"column": "sales", "func": "sum"}]}])   # would drop `units`
    response = ModelResponse(outcome="plot", spec=spec, needs_transform=True, transform_description="units per region")
    code = "def transform(df):\n    out = df.groupby('region', as_index=False)['units'].sum()\n    return out.rename(columns={'units': 'total'})"
    result, _ = tp.run(sid, tp.FakeLLM(response, [code]))
    assert result.outcome == "plot", result.message
    assert result.spec.prep == []                                             # what ran is what is saved, so a re-render agrees


# ---------------------------------------------------------------------------------------------------- the validator
def test_imshow_does_not_need_its_x_y_z_to_be_columns():
    """106-137721 and 221-2c4300: the recipe draws the pivoted table, so naming year/lifeExp/feature (gone after the pivot) is harmless."""
    table = pd.DataFrame({"continent": ["A", "B"], "1952": [1.0, 2.0], "1957": [3.0, 4.0]})
    spec = ChartSpec(chart_type="imshow", title="t", args={"x": "year", "y": "continent", "z": "lifeExp"})
    assert validate.validate(spec, table) == []
    bar = ChartSpec(chart_type="bar", title="t", args={"x": "year", "y": "1952"})
    assert validate.validate(bar, table) == ["Column 'year' (used for x) does not exist."]   # other charts still check


def test_a_one_row_dataset_cannot_draw_a_distribution():
    """box-decline-004, density_contour-decline-002."""
    one = pd.DataFrame({"region": ["N"], "sales": [10.0]})
    with pytest.raises(SpecInvalid) as caught:
        validate.validate(ChartSpec(chart_type="box", title="t", args={"x": "region", "y": "sales"}), one)
    assert caught.value.repairable is False and "only 1" in caught.value.errors[0]
    validate.validate(ChartSpec(chart_type="bar", title="t", args={"x": "region", "y": "sales"}), one)      # a bar of one row is fine


# ---------------------------------------------------------------------------------------------------- "!=" without a value
def test_not_equal_without_a_value_means_not_blank():
    """treemap-hard-005: "leave out the people who skipped the question" came back as "A '!=' filter needs a value"."""
    df = pd.DataFrame({"answer": ["a", None, " ", "b"], "n": [1.0, 2.0, 3.0, np.nan]})
    kept = prep.run_prep(df, steps({"op": "filter", "column": "answer", "operator": "!="}))
    assert kept["answer"].tolist() == ["a", "b"]
    blank = prep.run_prep(df, steps({"op": "filter", "column": "answer", "operator": "=="}))
    assert len(blank) == 2
    assert prep.run_prep(df, steps({"op": "filter", "column": "n", "operator": "!="}))["n"].tolist() == [1.0, 2.0, 3.0]
    with pytest.raises(SpecInvalid):
        prep.run_prep(df, steps({"op": "filter", "column": "n", "operator": ">"}))                          # other operators still need one


# ---------------------------------------------------------------------------------------------------- one repair call
class RepairingLLM(tp.FakeLLM):
    def __init__(self, first, second=None):
        super().__init__(first)
        self.second = second

    def repair(self, prompt, profile, problem):
        self.calls.append("repair")
        self.problem = problem
        return self.second if self.second is not None else self.response


def test_a_rejected_spec_gets_one_repair_and_then_draws(sid):
    """122-2bab42 (x=lifeExp after `mean(..) as avg_..`), 155-c59625 (top_n ranked by a column the next group_by makes), line-medium-003
    (x=Date after as_name=Day): the model referred to a column no step produces. Asked again with the error, it can fix it."""
    broken = ModelResponse(outcome="plot", spec=tp.bar(args={"x": "region", "y": "revenue"}, prep=[]))
    llm = RepairingLLM(broken, ModelResponse(outcome="plot", spec=tp.bar()))
    result, _ = tp.run(sid, llm)
    assert result.outcome == "plot" and llm.calls == ["classify", "repair"]
    assert "revenue" in llm.problem


def test_repair_is_tried_once_and_the_decline_is_kept_when_it_fails(sid):
    broken = ModelResponse(outcome="plot", spec=tp.bar(args={"x": "region", "y": "revenue"}, prep=[]))
    llm = RepairingLLM(broken)
    result, _ = tp.run(sid, llm)
    assert result.outcome == "decline" and result.reason == "data_cannot_support" and "revenue" in result.message
    assert llm.calls == ["classify", "repair"]                                         # not a loop


def test_the_common_path_makes_no_repair_call(sid):
    llm = RepairingLLM(ModelResponse(outcome="plot", spec=tp.bar()))
    tp.run(sid, llm)
    assert llm.calls == ["classify"]


def test_nothing_to_ask_again_when_the_data_is_the_problem(sid, tmp_path):
    session.save_json(sid, "profile.json", profile_dataframe(sample_df(1)))
    sample_df(1).to_parquet(session.path(sid, "data.parquet"), index=False)
    spec = ChartSpec(chart_type="box", title="t", args={"x": "region", "y": "sales"})
    llm = RepairingLLM(ModelResponse(outcome="plot", spec=spec))
    result, _ = tp.run(sid, llm)
    assert result.outcome == "decline" and result.reason == "data_cannot_support" and "only 1" in result.message
    assert llm.calls == ["classify"]


# ---------------------------------------------------------------------------------------------------- the wire format
def wire(args, colors=None):
    return WireSpec(chart_type="imshow", title="t", args=args, colors=colors)


def test_cosmetic_plotly_arguments_are_dropped_not_fatal():
    """imshow-cvd-002: `text_auto` failed the reply, and the second reply failed on `color_continuous_scale`."""
    spec = spec_from_wire(wire(["text_auto=false", "color_continuous_midpoint=0"]))
    assert spec.clean_args() == {} and spec.colors is None


def test_colour_scale_arguments_move_to_colors():
    """imshow-cvd-001, imshow-cvd-002: a scale named in args belongs in `colors`; an explicit `colors` wins."""
    assert spec_from_wire(wire(["color_continuous_scale=RdYlGn"])).colors == ["RdYlGn"]
    assert spec_from_wire(wire(["color_discrete_sequence=#0072B2, #D55E00"])).colors == ["#0072B2", "#D55E00"]
    assert spec_from_wire(wire(["color_continuous_scale=Reds"], colors=["Viridis"])).colors == ["Viridis"]


def test_unknown_names_still_fail_and_the_retry_says_what_is_allowed():
    with pytest.raises(ValueError):
        spec_from_wire(wire(["sparkles=true"]))
    unknown = prompts.violation_hint("argument 'sparkles' is not a known name")
    assert "must be one of" in unknown and "facet_row" in unknown and "`colors`" in unknown
    twice = prompts.violation_hint("argument 'y' is given twice")
    assert "needs_transform" in twice and "dumbbell" in twice
    assert prompts.violation_hint("a plot needs a spec") == ""


def test_repair_note_is_appended_to_the_request():
    text = prompts.REPAIR_NOTE.format(problem="Column 'Date' (used for x) does not exist.")
    assert "Column 'Date'" in text and "as_name" in text


@pytest.fixture
def sid(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "SESSION_ROOT", str(tmp_path / "sessions"))
    session_id = session.create_session()
    df = sample_df()
    df.to_parquet(session.path(session_id, "data.parquet"), index=False)
    session.save_json(session_id, "profile.json", profile_dataframe(df))
    return session_id


# ---------------------------------------------------------------------------------------------------- B3: category order
from chartbot import ordering
from chartbot.recipes import dispatch


def test_natural_order_knows_weekdays_months_and_quarters():
    assert ordering.natural_order(["Thursday", "Monday", "Sunday"]) == ["Monday", "Thursday", "Sunday"]
    assert ordering.natural_order(["mar", "Jan", "feb"]) == ["Jan", "feb", "mar"]
    assert ordering.natural_order(["q2_2023", "q1_2024", "q1_2023", "q4_2023"]) == ["q1_2023", "q2_2023", "q4_2023", "q1_2024"]
    assert ordering.natural_order(["2024 Q2", "2023 Q4"]) == ["2023 Q4", "2024 Q2"]
    assert ordering.natural_order(["Monday", "May"]) is None            # every value must fit one sequence
    assert ordering.natural_order(["north", "south"]) is None
    assert ordering.natural_order(["Monday"]) is None


def test_ordered_categoricals_keep_their_order_and_numbers_are_left_alone():
    df = pd.DataFrame({"d": pd.Categorical(["Wed", "Mon"], categories=["Mon", "Tue", "Wed"], ordered=True), "n": [1, 2]})
    assert ordering.category_orders({"x": "d", "y": "n"}, df) == {"d": ["Mon", "Wed"]}


@pytest.mark.parametrize("chart_type, args", [
    ("box", {"x": "day", "y": "v"}), ("strip", {"x": "day", "y": "v"}), ("histogram", {"x": "day"}), ("area", {"x": "day", "y": "v"}),
    ("line", {"x": "day", "y": "v"}),
])
def test_every_chart_type_draws_weekdays_monday_first(chart_type, args):
    """area-hard-001, strip-hard-001, box-hard-001, histogram-hard-002: Thursday came first because it was first in the data."""
    df = pd.DataFrame({"day": ["Thursday", "Friday", "Monday", "Sunday", "Tuesday"] * 2, "v": np.arange(10.0)})
    fig, _ = dispatch.render(ChartSpec(chart_type=chart_type, title="t", args=args), df)
    assert list(fig.layout.xaxis.categoryarray) == ["Monday", "Tuesday", "Thursday", "Friday", "Sunday"]


def test_quarters_named_as_in_the_file_run_in_time_order():
    """line-hard-005: q1_2023, q1_2024, q2_2023 ... is alphabetical, not chronological."""
    df = pd.DataFrame({"quarter": ["q1_2024", "q1_2023", "q2_2023", "q2_2024"], "revenue": [4.0, 1.0, 2.0, 5.0]})
    fig, _ = dispatch.render(ChartSpec(chart_type="line", title="t", args={"x": "quarter", "y": "revenue"}), df)
    assert list(fig.layout.xaxis.categoryarray) == ["q1_2023", "q2_2023", "q1_2024", "q2_2024"]


# ---------------------------------------------------------------------------------------------------- B9: country names
def test_world_bank_country_names_are_recognised():
    """choropleth-cvd-003, choropleth-easy-004, choropleth-hard-003: Congo, Rep.; Hong Kong, China; Korea, Rep.; West Bank and Gaza ... were
    'unrecognised' and left off the map (140 countries in the file, 135 drawn)."""
    from chartbot.recipes import hooks
    names = ["Congo, Rep.", "Hong Kong, China", "Korea, Rep.", "West Bank and Gaza", "France"]
    df = pd.DataFrame({"country": names, "v": range(len(names))})
    _, out, notes = hooks.convert_locations("choropleth", {"locations": "country"}, df)
    assert notes == [] and out["country"].tolist() == ["COG", "HKG", "KOR", "PSE", "FRA"]


# ---------------------------------------------------------------------------------------------------- diagnostics
def test_a_trace_names_the_exception_behind_a_wrapped_error(tmp_path, monkeypatch):
    """imshow-hard-006 ended as a bare model_error and parallel_categories-hard-003 as 'could not be drawn (ValueError)': the span now
    carries the exception that was wrapped."""
    import json
    from chartbot import tracing
    monkeypatch.setenv(tracing.ENV_VAR, str(tmp_path))
    with pytest.raises(RuntimeError):
        with tracing.traced("render"):
            try:
                raise KeyError("stop_order")
            except KeyError as inner:
                raise RuntimeError("could not be drawn") from inner
    line = next(tmp_path.glob("*.jsonl")).read_text(encoding="utf-8").splitlines()[0]
    assert "caused by KeyError" in json.loads(line)["error"] and "stop_order" in json.loads(line)["error"]


# ---------------------------------------------------------------------------------------------------- P1: unsafe palettes get a note
@pytest.mark.parametrize("colors", [["Jet"], ["Rainbow"], ["RdYlGn"], ["rdylgn_r"], ["red", "green"], ["#FF0000", "#008000", "amber"],
                                    ["red", "orange", "yellow", "green", "blue", "indigo", "violet"]])
def test_an_unsafe_palette_the_user_asked_for_is_drawn_with_a_note(colors):
    """scatter-cvd-003, imshow-cvd-003, density_map-cvd-002, pie-cvd-003, timeline-cvd-002 ...: complied silently before."""
    note = theme.unsafe_palette_note(colors)
    assert note and ("colour" in note.lower())
    df = pd.DataFrame({"g": ["a", "b", "a", "b"], "v": [1.0, 2.0, 3.0, 4.0], "w": [4.0, 3.0, 2.0, 1.0]})
    spec = ChartSpec(chart_type="scatter", title="t", args={"x": "v", "y": "w", "color": "g" if len(colors) > 1 else "v"}, colors=colors)
    _, notes = dispatch.render(spec, df)
    assert note in notes


@pytest.mark.parametrize("colors", [None, [], ["Viridis"], ["Cividis"], ["Blues"], ["blue", "orange"], ["#0072B2", "#D55E00"], ["red"], ["green"],
                                    ["RdBu"]])
def test_safe_or_unrelated_palettes_get_no_note(colors):
    assert theme.unsafe_palette_note(colors) is None


def test_a_trendline_through_one_point_is_dropped_with_a_note():
    """129-35de61: a trendline requested on a one-row file drew a bare point and said nothing."""
    one = pd.DataFrame({"gdp": [1000.0], "life": [70.0]})
    _, notes = dispatch.render(ChartSpec(chart_type="scatter", title="t", args={"x": "gdp", "y": "life", "trendline": "ols"}), one)
    assert any("trendline" in n and "two points" in n for n in notes)
    many = pd.DataFrame({"gdp": [1.0, 2.0, 3.0], "life": [2.0, 4.0, 7.0]})
    fig, notes = dispatch.render(ChartSpec(chart_type="scatter", title="t", args={"x": "gdp", "y": "life", "trendline": "ols"}), many)
    assert not any("trendline" in n for n in notes) and len(fig.data) == 2

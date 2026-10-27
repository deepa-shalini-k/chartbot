import pandas as pd
import plotly.graph_objects as go
import pytest

from chartbot import validate
from chartbot.config import config
from chartbot.errors import EmptyResult, RecipeError, SpecInvalid
from chartbot.recipes import dispatch, hooks
from chartbot.schema import CHART_TYPES, ChartSpec
from tests.fixtures import GOOD_SPECS, pivot_df, sample_df


def make(chart_type, args=None, **extra):
    return ChartSpec(chart_type=chart_type, title="Test chart", args=args if args is not None else GOOD_SPECS[chart_type], **extra)


def frame_for(chart_type):
    return pivot_df() if chart_type == "imshow" else sample_df()


def test_every_chart_type_has_a_known_good_spec():
    assert set(GOOD_SPECS) == set(CHART_TYPES)


def test_every_px_function_is_accounted_for():
    assert dispatch.unaccounted_px_functions() == []


@pytest.mark.parametrize("chart_type", CHART_TYPES)
def test_every_chart_type_renders(chart_type):
    fig, notes = dispatch.render(make(chart_type), frame_for(chart_type))
    assert isinstance(fig, go.Figure)
    assert len(fig.data) >= 1
    assert fig.layout.height == config.CHART_HEIGHT
    assert fig.layout.plot_bgcolor == "white"
    assert fig.layout.title.text == "Test chart"


def test_missing_column_rejected():
    spec = make("bar", {"x": "nope", "y": "sales"})
    with pytest.raises(SpecInvalid) as info:
        dispatch.render(spec, sample_df())
    assert "nope" in str(info.value)


def test_required_arg_missing_rejected():
    with pytest.raises(SpecInvalid):
        dispatch.render(make("scatter_3d", {"x": "sales", "y": "profit"}), sample_df())


def test_non_numeric_size_rejected():
    with pytest.raises(SpecInvalid):
        dispatch.render(make("scatter", {"x": "sales", "y": "profit", "size": "region"}), sample_df())


def test_text_values_rejected_for_pie():
    with pytest.raises(SpecInvalid):
        dispatch.render(make("pie", {"names": "region", "values": "category"}), sample_df())


def test_empty_dataframe_is_empty_result():
    with pytest.raises(EmptyResult):
        dispatch.render(make("bar", {"x": "region", "y": "sales"}), sample_df().iloc[0:0])


def test_too_many_facets_rejected():
    with pytest.raises(SpecInvalid):
        dispatch.render(make("scatter", {"x": "sales", "y": "profit", "facet_col": "label"}), sample_df())


def test_pie_cap_groups_other():
    df = sample_df(300)
    df["big"] = [f"c{i % 40}" for i in range(300)]
    fig, notes = dispatch.render(make("pie", {"names": "big", "values": "sales"}), df)
    assert len(fig.data[0].labels) == config.PIE_MAX_SLICES + 1
    assert "Other" in list(fig.data[0].labels)
    assert any("Other" in n for n in notes)


def test_pie_has_hole():
    fig, _ = dispatch.render(make("pie"), sample_df())
    assert fig.data[0].hole == 0.5


def test_bar_cap_groups_other(monkeypatch):
    monkeypatch.setattr(config, "BAR_MAX_CATEGORIES", 10)
    df = sample_df(300)
    df["big"] = [f"c{i % 40}" for i in range(300)]
    fig, notes = dispatch.render(make("bar", {"x": "big", "y": "sales"}), df)
    assert any("plus Other" in n for n in notes)
    assert len(set(fig.data[0].x if fig.data[0].orientation != "h" else fig.data[0].y)) == 11


def test_many_category_bar_goes_horizontal():
    df = sample_df(300)
    df["big"] = [f"c{i % 30}" for i in range(300)]
    fig, _ = dispatch.render(make("bar", {"x": "big", "y": "sales"}), df)
    assert fig.data[0].orientation == "h"


def test_point_cap_samples(monkeypatch):
    monkeypatch.setattr(config, "MAX_POINTS", 50)
    fig, notes = dispatch.render(make("scatter", {"x": "sales", "y": "profit"}), sample_df(300))
    assert len(fig.data[0].x) == 50
    assert any("random sample" in n for n in notes)


def test_numeric_year_colour_becomes_categorical():
    fig, _ = dispatch.render(make("scatter", {"x": "sales", "y": "profit", "color": "year"}), sample_df())
    assert len(fig.data) == 4  # one trace per year, not a continuous colourbar


def test_us_state_names_converted():
    fig, _ = dispatch.render(make("choropleth"), sample_df())
    assert set(fig.data[0].locations) <= {"CA", "TX", "NY", "FL", "IL", "OH", "GA", "WA", "AZ", "CO"}
    assert fig.data[0].locationmode == "USA-states"
    assert fig.layout.geo.scope == "usa"


def test_country_names_converted_to_iso3():
    fig, _ = dispatch.render(make("choropleth", {"locations": "country", "color": "sales"}), sample_df())
    assert "FRA" in set(fig.data[0].locations)
    assert fig.data[0].locationmode == "ISO-3"


def test_unrecognised_locations_rejected():
    df = sample_df()
    df["nowhere"] = "Gotham"
    with pytest.raises(RecipeError) as info:
        dispatch.render(make("choropleth", {"locations": "nowhere", "color": "sales"}), df)
    assert info.value.code == "data_cannot_support"


def test_log_axis_guard_drops_non_positive():
    fig, notes = dispatch.render(make("scatter", {"x": "sales", "y": "profit", "log_y": True}), sample_df())
    assert any("log scale" in n for n in notes)
    assert fig.layout.yaxis.type == "log"


def test_trendline_dropped_for_dates():
    _, notes = dispatch.render(make("scatter", {"x": "date", "y": "sales", "trendline": "ols"}), sample_df())
    assert any("trendline" in n.lower() for n in notes)


def test_animation_fixes_axis_ranges():
    fig, _ = dispatch.render(make("scatter", {"x": "sales", "y": "profit", "animation_frame": "year"}), sample_df())
    assert fig.layout.xaxis.range is not None and fig.layout.yaxis.range is not None
    assert len(fig.frames) == 4


def test_user_colours_override_palette():
    fig, _ = dispatch.render(make("bar", {"x": "region", "y": "sales"}, colors=["#123456"]), sample_df())
    assert fig.data[0].marker.color == "#123456"


def test_default_palette_is_okabe_ito():
    fig, _ = dispatch.render(make("bar", {"x": "region", "y": "sales", "color": "category"}), sample_df())
    assert fig.data[0].marker.color in ("#0072B2",)


def test_labels_keyed_by_role():
    fig, _ = dispatch.render(make("bar", {"x": "region", "y": "sales"}, labels={"x": "Sales region", "y": "Total (USD)"}), sample_df())
    assert fig.layout.xaxis.title.text == "Sales region"
    assert fig.layout.yaxis.title.text == "Total (USD)"


def test_unsupported_args_are_reported_not_fatal():
    _, notes = dispatch.render(make("pie", {"names": "region", "values": "sales", "barmode": "group"}), sample_df())
    assert any("Ignored options" in n for n in notes)


def test_sankey_cycle_rejected():
    df = pd.DataFrame({"s": ["a", "b", "c"], "t": ["b", "c", "a"], "v": [1, 1, 1]})
    with pytest.raises(RecipeError):
        dispatch.render(make("sankey", {"source": "s", "target": "t", "value": "v"}), df)


def test_dumbbell_has_two_marker_series():
    fig, _ = dispatch.render(make("dumbbell"), sample_df())
    assert [t.name for t in fig.data if t.mode == "markers"] == ["before", "after"]


def test_validator_returns_errors_without_raising():
    errors = validate.validate(make("bar", {"x": "ghost", "y": "sales"}), sample_df())
    assert errors and "ghost" in errors[0]


def test_hooks_prettify_labels():
    labels = hooks.normalise_labels({"x": "total_sales"}, None, {"total_sales"})
    assert labels["total_sales"] == "Total sales"


@pytest.mark.parametrize("colors", [["Blues"], ["viridis"], ["blue"], ["#0072B2", "orange"]])
def test_continuous_colour_requests_never_break_the_chart(colors):
    fig, _ = dispatch.render(make("choropleth", {"locations": "state", "color": "sales"}, colors=colors), sample_df())
    assert fig.data[0].locations is not None


@pytest.mark.parametrize("colors", [["Blues"], ["blue"]])
def test_colour_requests_on_categorical_charts(colors):
    fig, _ = dispatch.render(make("bar", {"x": "region", "y": "sales", "color": "category"}, colors=colors), sample_df())
    assert len(fig.data) == 3


def test_unrecognised_colours_fall_back_and_say_so():
    fig, notes = dispatch.render(make("bar", {"x": "region", "y": "sales"}, colors=["notacolour"]), sample_df())
    assert any("not recognised" in n for n in notes)
    assert fig.data[0].marker.color == "#0072B2"


def test_choropleth_coloured_by_a_text_column_is_categorical():
    df = sample_df()
    df["winner"] = ["Party A" if i % 2 else "Party B" for i in range(len(df))]
    fig, _ = dispatch.render(make("choropleth", {"locations": "state", "color": "winner"}), df)
    assert len(fig.data) == 2  # one trace per party, drawn with the categorical palette


# --- fonts and chart text: one stack, shared with the app's UI -----------------------------------------------------------------
from chartbot import theme, ui_theme  # noqa: E402


def _font_families(fig):
    """Every font family a figure sets explicitly (None means "inherit the layout font")."""
    return [fig.layout.font.family, fig.layout.title.font.family, fig.layout.xaxis.title.font.family, fig.layout.xaxis.tickfont.family,
            fig.layout.legend.font.family, fig.layout.hoverlabel.font.family]


def test_the_chart_font_is_the_ui_font_stack():
    assert theme.FONT_FAMILY == ui_theme.FONT_STACK
    fig, _ = dispatch.render(make("bar"), sample_df())
    assert fig.layout.font.family == ui_theme.FONT_STACK and fig.layout.font.color == ui_theme.COLOURS["ink"]
    # title, axes, ticks and colourbar inherit the layout font (None), so none may override it with another family
    for family in (fig.layout.title.font.family, fig.layout.xaxis.title.font.family, fig.layout.xaxis.tickfont.family, fig.layout.yaxis.tickfont.family):
        assert family in (None, ui_theme.FONT_STACK)
    assert fig.layout.legend.font.family == ui_theme.FONT_STACK and fig.layout.hoverlabel.font.family == ui_theme.FONT_STACK


@pytest.mark.parametrize("chart_type", ["scatter", "line", "bar", "pie", "dumbbell", "sankey", "density_heatmap", "imshow"])
def test_no_chart_overrides_the_font_family_with_something_else(chart_type):
    fig, _ = dispatch.render(make(chart_type), frame_for(chart_type))
    for family in _font_families(fig):
        assert family in (None, ui_theme.FONT_STACK)
    for annotation in fig.layout.annotations:
        assert annotation.font.family in (None, ui_theme.FONT_STACK)
    for trace in fig.data:
        for attr in ("textfont", "insidetextfont", "outsidetextfont"):
            font = getattr(trace, attr, None)
            assert font is None or font.family in (None, ui_theme.FONT_STACK)


def test_pie_labels_and_total_use_the_ui_font_explicitly():
    fig, _ = dispatch.render(make("pie", {"names": "region", "values": "sales"}), sample_df())
    assert fig.layout.annotations and all(a.font.family == ui_theme.FONT_STACK for a in fig.layout.annotations)


def test_sankey_labels_use_the_ui_font_explicitly():
    fig, _ = dispatch.render(make("sankey"), sample_df())
    assert fig.data[0].textfont.family == ui_theme.FONT_STACK


def test_the_canvas_stays_white_and_the_grid_uses_warm_tokens():
    fig, _ = dispatch.render(make("bar"), sample_df())
    assert fig.layout.plot_bgcolor == "white" and fig.layout.paper_bgcolor == "white"
    assert fig.layout.xaxis.gridcolor == ui_theme.COLOURS["hairline"] and fig.layout.yaxis.linecolor == ui_theme.COLOURS["sand"]

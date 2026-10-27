"""The labelled donut: outside labels with leader lines, the total in the hole, and when the total is withheld."""
import math

import numpy as np
import pandas as pd
import pytest

from chartbot import prep, theme
from chartbot.config import config
from chartbot.errors import EmptyResult
from chartbot.recipes import dispatch, pie_layout
from chartbot.schema import AggSpec, Args, ChartSpec, PrepStep


def pie_spec(args=None, prep_steps=(), **extra):
    return ChartSpec(chart_type="pie", title="Pie", args=Args(**(args or {"names": "c", "values": "v"})), prep=list(prep_steps), **extra)


def draw(df, spec=None, transformed=False):
    spec = spec or pie_spec()
    return dispatch.render(spec, prep.run_prep(df, spec.prep), transformed)


def frame(names, values):
    return pd.DataFrame({"c": names, "v": values})


def slice_labels(fig):
    """Text of the per-slice labels (everything except the centre text, which sits at x == 0)."""
    return [a for a in fig.layout.annotations if a.x != 0]


def centre(fig):
    return [a for a in fig.layout.annotations if a.x == 0]


def centre_texts(fig):
    return [a.text.replace("<b>", "").replace("</b>", "") for a in sorted(centre(fig), key=lambda a: -a.y)]


CLUSTER = frame(["Big", "Mid", "Small", "One", "Half", "Tiny"], [90.3, 8, 0.6, 1, 0.5, 0.2])
LAUNCHES = pd.DataFrame({"Mission": [f"M{i}" for i in range(499)], "Status": ["Success"] * 440 + ["Failure"] * 48 + ["Partial"] * 11})
COUNT_PREP = [PrepStep(op="group_by", by=["Status"], agg=[AggSpec(column="Mission", func="count", as_name="Launches")])]


# --- labels and leader lines ------------------------------------------------------------------------------------------------
def test_no_text_inside_any_slice():
    fig, _ = draw(CLUSTER)
    trace = fig.data[0]
    assert trace.textposition != "inside" and trace.textinfo == "none"
    assert "inside" not in str(trace.textposition)
    assert not fig.layout.showlegend


@pytest.mark.parametrize("n", [1, 2, 5, 8])
def test_every_slice_has_an_outside_label_and_a_leader_line(n):
    fig, _ = draw(frame([f"Slice {i}" for i in range(n)], list(range(n, 0, -1))))
    assert len(slice_labels(fig)) == n and len(fig.layout.shapes) == n
    radius = pie_layout.ring_radius()
    for shape, label in zip(fig.layout.shapes, slice_labels(fig)):
        points = [tuple(map(float, p.split(","))) for p in shape.path.replace("M", "").replace("L", "").split()]
        assert abs(math.hypot(*points[0]) - radius) <= 2          # starts on the ring's outer edge
        assert math.hypot(*points[-1]) > radius                    # ends outside it, beside the label
        assert (label.x > 0) == (points[-1][0] > 0)                # label is on the side its line ends


def test_label_text_has_name_and_percent_and_hover_has_value():
    fig, _ = draw(frame(["Failure", "Success"], [48, 452]))
    texts = {a.text for a in slice_labels(fig)}
    assert texts == {"Success, 90.4%", "Failure, 9.6%"}
    assert any("452" in a.hovertext for a in slice_labels(fig))
    assert "%{value:,}" in fig.data[0].hovertemplate and "%{label}" in fig.data[0].hovertemplate


def test_tiny_slices_read_less_than_a_tenth():
    fig, _ = draw(frame(["Big", "Speck"], [100000, 5]))
    assert "Speck, <0.1%" in {a.text for a in slice_labels(fig)}


def test_labels_are_dark_neutral_not_slice_colour():
    fig, _ = draw(CLUSTER)
    assert {a.font.color for a in slice_labels(fig)} == {theme.LABEL_TEXT}


def test_thin_slice_cluster_labels_keep_their_gap():
    fig, _ = draw(CLUSTER)
    for side in (1, -1):
        ys = sorted((a.y for a in slice_labels(fig) if (a.x > 0) == (side > 0)), reverse=True)
        assert all(a - b >= pie_layout.LABEL_GAP - 1e-6 for a, b in zip(ys, ys[1:]))
    bound = pie_layout.plot_height() / 2
    assert all(abs(a.y) <= bound for a in slice_labels(fig))


def test_spread_stays_in_bounds_and_in_order():
    ys = pie_layout.spread([240.0] * 9, 24, 326)
    assert all(abs(y) <= 326 for y in ys) and all(a - b >= 24 - 1e-6 for a, b in zip(ys, ys[1:]))
    ys = pie_layout.spread([-240.0] * 9, 24, 326)
    assert min(ys) >= -326 - 1e-6 and all(a - b >= 24 - 1e-6 for a, b in zip(ys, ys[1:]))


def test_long_names_are_truncated_with_full_name_on_hover():
    name = "An extremely long category name that goes on and on"
    fig, _ = draw(frame([name, "Short"], [60, 40]))
    label = next(a for a in slice_labels(fig) if a.text.startswith("An extremely"))
    assert "…" in label.text and len(label.text) <= pie_layout.LABEL_MAX_CHARS + 8
    assert name in label.hovertext
    assert name in list(fig.data[0].labels)


def test_slices_largest_first_with_other_last():
    names = [f"c{i}" for i in range(20)]
    values = [100 - i * 4 for i in range(20)]
    values[19] = 1
    fig, _ = draw(frame(names, values))
    labels = list(fig.data[0].labels)
    assert labels[-1] == "Other" and labels[0] == "c0"
    rest = list(fig.data[0].values)[:-1]
    assert rest == sorted(rest, reverse=True)
    assert fig.data[0].sort is False and fig.data[0].direction == "clockwise" and fig.data[0].rotation == 0


# --- the total in the hole ----------------------------------------------------------------------------------------------------
def test_hole_total_is_the_sum_of_drawn_values_including_other():
    names = [f"c{i}" for i in range(30)]
    values = list(range(1, 31))
    fig, notes = draw(frame(names, values))
    assert any("grouped to the top" in n for n in notes)
    assert math.isclose(sum(fig.data[0].values), sum(values))
    assert centre_texts(fig)[0] == f"{sum(values):,}"
    assert fig.data[0].hole == 0.5


def test_caption_is_rows_for_auto_count_and_the_label_otherwise():
    fig, _ = draw(LAUNCHES[["Status"]], pie_spec({"names": "Status"}))
    assert centre_texts(fig) == ["499", "rows"]
    fig, _ = draw(LAUNCHES, pie_spec({"names": "Status", "values": "Launches"}, COUNT_PREP))
    assert centre_texts(fig) == ["499", "Launches"]
    fig, _ = draw(LAUNCHES, pie_spec({"names": "Status", "values": "Launches"}, COUNT_PREP, labels={"values": "Missions flown"}))
    assert centre_texts(fig) == ["499", "Missions flown"]


@pytest.mark.parametrize("func", ["mean", "median", "min", "max", "nunique"])
def test_no_total_for_non_additive_aggregations(func):
    df = pd.DataFrame({"c": list("ababab"), "v": [1, 2, 3, 4, 5, 6]})
    steps = [PrepStep(op="group_by", by=["c"], agg=[AggSpec(column="v", func=func, as_name="m")])]
    fig, _ = draw(df, pie_spec({"names": "c", "values": "m"}, steps))
    assert centre(fig) == []
    assert len(slice_labels(fig)) == 2  # still labelled


@pytest.mark.parametrize("func", ["sum", "count"])
def test_total_for_additive_aggregations(func):
    df = pd.DataFrame({"c": list("ababab"), "v": [1, 2, 3, 4, 5, 6]})
    steps = [PrepStep(op="group_by", by=["c"], agg=[AggSpec(column="v", func=func, as_name="m")])]
    fig, _ = draw(df, pie_spec({"names": "c", "values": "m"}, steps))
    assert centre_texts(fig)[0] == ("21" if func == "sum" else "6")


def test_additivity_rules():
    sum_step = [PrepStep(op="group_by", by=["c"], agg=[AggSpec(column="v", func="sum", as_name="rate")])]
    assert pie_layout.values_are_additive(sum_step, "rate")            # an explicit sum wins over the name
    assert pie_layout.values_are_additive([], "sales")                 # raw column
    assert not pie_layout.values_are_additive([], "unemployment_rate")  # raw, but named as a rate
    assert not pie_layout.values_are_additive([], "AverageScore")
    assert not pie_layout.values_are_additive([], "metric", transformed=True)   # unknown transform: conservative
    assert pie_layout.values_are_additive([], "total_sales", transformed=True)
    assert not pie_layout.values_are_additive([], "avg_sales", transformed=True)


def test_transform_output_hides_total_unless_clearly_additive():
    df = frame(["a", "b"], [3, 4])
    fig, _ = draw(df, transformed=True)
    assert centre(fig) == []
    fig, _ = draw(df.rename(columns={"v": "total_sales"}), pie_spec({"names": "c", "values": "total_sales"}), transformed=True)
    assert centre_texts(fig)[0] == "7"


def test_dropped_rows_are_reported_and_total_matches_what_is_drawn():
    fig, notes = draw(frame(["a", "b", "c", "d", "e", None], [50, np.nan, -5, 30, 0, 10]))
    assert list(fig.data[0].labels) == ["a", "d"] or set(fig.data[0].labels) == {"a", "d"}
    assert centre_texts(fig)[0] == "80"
    assert any("4 rows" in n and "left out" in n for n in notes)


def test_nothing_drawable_is_an_empty_result():
    with pytest.raises(EmptyResult):
        draw(frame(["a", "b"], [-1, 0]))


def test_user_hole_is_respected_and_tiny_hole_has_no_text():
    fig, _ = dispatch.render(pie_spec(), frame(["a", "b"], [1, 2]))
    assert fig.data[0].hole == 0.5
    from chartbot.recipes import handwritten
    fig, _ = handwritten.pie({"names": "c", "values": "v", "hole": 0.2}, frame(["a", "b"], [1, 2]), {}, "#0072B2", {})
    assert centre(fig) == []


# --- number formatting ---------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("value, text", [
    (499, "499"), (0, "0"), (12345, "12,345"), (999999, "999,999"), (1234567, "1.23M"), (1200000, "1.2M"),
    (4.5e9, "4.5B"), (3.4e9, "3.4B"), (2.5e12, "2.5T"), (1234.5678, "1,234.57"), (12.5, "12.5"), (0.34, "0.34"),
    (0.0034, "0.0034"), (0.000012, "1.2e-5"), (499.00000000001, "499"), (999999.999, "1M"), (999.9999e6, "1B"),
])
def test_format_total(value, text):
    assert pie_layout.format_total(value) == text


@pytest.mark.parametrize("percent, text", [(9.6, "9.6%"), (0.04, "<0.1%"), (0.1, "0.1%"), (100, "100.0%"), (33.333, "33.3%")])
def test_format_percent(percent, text):
    assert pie_layout.format_percent(percent) == text


# --- the text fits the hole ----------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("total", ["499", "1,234.57", "3.4B", "0.0034", "999,999", "1.2e-5", "123.45M"])
@pytest.mark.parametrize("caption", ["rows", "Launches", "A really rather long caption for this column"])
@pytest.mark.parametrize("diameter", [160, 240, 400])
def test_centre_text_fits_inside_the_hole(total, caption, diameter):
    text = pie_layout.centre_text(total, caption, diameter)
    assert text.widest <= 0.8 * diameter
    half_height = (text.total_y - text.caption_y + 0.55 * text.total_size + 0.6 * text.caption_size) / 2
    assert math.hypot(text.widest / 2, half_height) <= diameter / 2


def test_centre_font_scales_with_the_hole():
    small, large = pie_layout.centre_text("499", "rows", 160), pie_layout.centre_text("499", "rows", 320)
    assert large.total_size > small.total_size and large.caption_size >= small.caption_size
    assert pie_layout.centre_text("123.45M", "rows", 240).total_size < pie_layout.centre_text("5", "rows", 240).total_size


def test_extreme_totals_in_a_real_figure():
    for values in ([1.9e9, 1.2e9, 0.3e9], [0.0016, 0.001, 0.0008]):
        fig, _ = draw(frame(["a", "b", "c"], values))
        size = next(a for a in centre(fig) if a.text.startswith("<b>")).font.size
        hole = 2 * pie_layout.ring_radius() * fig.data[0].hole
        text = centre_texts(fig)[0]
        assert len(text) * size * pie_layout.TOTAL_CHAR <= 0.8 * hole


def test_ring_centre_and_text_centre_agree():
    fig, _ = draw(CLUSTER)
    domain = fig.data[0].domain
    assert math.isclose(sum(domain.x) / 2, 0.5) and math.isclose(sum(domain.y) / 2, 0.5)
    assert fig.layout.margin.l == fig.layout.margin.r and fig.layout.margin.autoexpand is False
    assert all(a.x == 0 for a in centre(fig))


# --- colours and the neighbours ----------------------------------------------------------------------------------------------
def test_default_palette_and_grey_other():
    names = [f"c{i}" for i in range(30)]
    fig, _ = draw(frame(names, list(range(30, 0, -1))))
    colours = list(fig.data[0].marker.colors)
    assert colours[:8] == theme.categorical_palette(8)
    assert colours[-1] == theme.OTHER_COLOUR


def test_user_colours_win():
    fig, _ = draw(frame(list("abc"), [3, 2, 1]), pie_spec(colors=["#FF0000", "teal", "navy"]))
    assert list(fig.data[0].marker.colors) == ["#FF0000", "teal", "navy"]


def test_ignored_options_still_reported():
    _, notes = draw(frame(["a", "b"], [1, 2]), pie_spec({"names": "c", "values": "v", "barmode": "group"}))
    assert any("Ignored options" in n for n in notes)


def test_funnel_area_is_unchanged():
    spec = ChartSpec(chart_type="funnel_area", title="F", args=Args(names="c", values="v"))
    fig, _ = dispatch.render(spec, frame(list("abc"), [3, 2, 1]))
    assert fig.data[0].type == "funnelarea" and not fig.layout.annotations and not fig.layout.shapes

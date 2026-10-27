"""Colour and accessibility: CVD-friendly defaults for 2 to 20 categories, a palette safety net for every chart type, and user
colours that always win. The simulation helper lives in tests/cvd.py (test code only)."""
import pandas as pd
import plotly.colors as pc
import plotly.graph_objects as go
import pytest

from chartbot import editor, prompts, theme
from chartbot.recipes import dispatch
from chartbot.schema import CHART_TYPES, ChartSpec, WireSpec, spec_from_wire
from tests import cvd
from tests.fixtures import GOOD_SPECS, pivot_df, sample_df

# Smallest pairwise CIEDE2000 distance, over normal vision AND protan, deutan and tritan simulation (Machado 2009, severity 1).
# ~2.3 is one just-noticeable difference and ~5 reads as "different" when two patches touch; 10 is "different at a glance",
# which is what a legend needs. Measured: Okabe-Ito x8 is 10.9, Safe x10 is 11.5, so up to STRICT_MAX colours must clear 10.
STRICT_MIN_DE = 10
# Beyond STRICT_MAX hue alone cannot do it: 11 Safe colours bottom out at 6.2 and the extended 20 at 9.0. There we require a
# floor of 6 (clearly different side by side) AND a second, non-colour channel or an "Other" bucket, so the colour is never
# the only clue.
RELAXED_MIN_DE = 6
STRICT_MAX = theme.STRICT_MAX
PLOTLY_DEFAULT_COLOURS = {c.lower() for c in pc.qualitative.Plotly} | {c.lower() for c in pc.qualitative.D3}
BANNED_SCALES = {  # rainbow-like or red-green continuous scales
    name: [c.lower() for c in getattr(pc.sequential if hasattr(pc.sequential, name) else pc.diverging, name)]
    for name in ("Rainbow", "Jet", "Turbo", "Hsv", "RdYlGn", "Spectral", "PiYG", "BrBG", "PRGn")
    if hasattr(pc.sequential, name) or hasattr(pc.diverging, name) or hasattr(pc.cyclical, name)
}
BANNED_SCALES["Hsv"] = [c.lower() for c in pc.cyclical.HSV]


def many(n: int, months: int = 6) -> pd.DataFrame:
    """n categories, `months` rows each."""
    rows = [(f"Group {i:02d}", m, 100 + 7 * i + 3 * m, 10 * i + m, (i * 13 + m * 5) % 50) for i in range(n) for m in range(months)]
    df = pd.DataFrame(rows, columns=["group", "month", "value", "x", "y"])
    df["date"] = pd.to_datetime("2024-01-01") + pd.to_timedelta(df["month"] * 30, unit="D")
    return df


def render(chart_type, args, df=None, **extra):
    spec = ChartSpec(chart_type=chart_type, title="t", args=args, **extra)
    return dispatch.render(spec, sample_df() if df is None else df)


# --------------------------------------------------------------------------------------------------------------- palettes
@pytest.mark.parametrize("n", range(2, 21))
def test_palette_for_every_size_is_distinguishable_under_every_vision(n):
    palette = theme.categorical_palette(n)
    assert len(palette) == n == len(set(palette))
    floor = STRICT_MIN_DE if n <= STRICT_MAX else RELAXED_MIN_DE
    assert cvd.worst_case(palette) >= floor, {v: round(cvd.min_pairwise(palette, v), 1) for v in cvd.VISIONS}


def test_two_colours_are_blue_and_orange_and_differ_in_lightness():
    a, b = theme.categorical_palette(2)
    assert (a, b) == ("#0072B2", "#E69F00")
    assert abs(cvd.lab(a)[0] - cvd.lab(b)[0]) > 15


def test_yellow_and_black_are_the_last_picks():
    for n in range(2, 7):
        assert not {"#F0E442", "#000000"} & set(theme.categorical_palette(n))
    assert theme.OKABE_ITO[-2:] == ["#F0E442", "#000000"]


def test_the_other_bucket_is_a_neutral_grey_that_stays_distinct():
    r, g, b = cvd.hex_to_rgb(theme.OTHER_COLOUR)
    assert max(r, g, b) - min(r, g, b) < 0.01
    assert cvd.worst_case(theme.categorical_palette(theme.GROUP_KEEP) + [theme.OTHER_COLOUR]) >= RELAXED_MIN_DE


# ---------------------------------------------------------------------------------------- categorical charts, n = 2 to 20
def _chart_colours(fig):
    out = []
    for trace in fig.data:
        for obj in (trace.marker, getattr(trace, "line", None)):
            colour = getattr(obj, "color", None)
            if isinstance(colour, str):
                out.append(colour)
                break
    return list(dict.fromkeys(out))


def _second_channel(fig, n_shown):
    """How many categories a non-colour channel separates: distinct marker symbols, line dashes or fill patterns."""
    symbols = {t.marker.symbol for t in fig.data if getattr(t, "marker", None) and t.marker.symbol}
    dashes = {t.line.dash for t in fig.data if getattr(t, "line", None) and t.line.dash}
    patterns = {t.fillpattern.shape for t in fig.data if getattr(t, "fillpattern", None) and t.fillpattern.shape is not None}
    return max(len(symbols), len(dashes), len(patterns))


def _assert_distinguishable(fig, n):
    colours = _chart_colours(fig)
    assert len(colours) == len(fig.data), "two categories share a colour"
    names = [t.name for t in fig.data]
    grouped = theme.OTHER_LABEL in names
    if n <= STRICT_MAX:
        assert cvd.worst_case(colours) >= STRICT_MIN_DE
        return
    assert grouped or _second_channel(fig, n) >= 6, "no Other bucket and no second encoding"
    assert cvd.worst_case(colours) >= RELAXED_MIN_DE
    assert len(colours) <= theme.MAX_DISTINCT


@pytest.mark.parametrize("n", range(2, 21))
def test_scatter_with_n_categories(n):
    fig, notes = render("scatter", {"x": "x", "y": "y", "color": "group"}, many(n))
    _assert_distinguishable(fig, n)
    if n > STRICT_MAX:
        assert len(fig.data) == n and any("symbols" in note for note in notes)


@pytest.mark.parametrize("n", range(2, 21))
def test_line_with_n_categories(n):
    fig, notes = render("line", {"x": "date", "y": "value", "color": "group"}, many(n))
    _assert_distinguishable(fig, n)
    if n > STRICT_MAX:
        assert len(fig.data) == n and any("dash" in note for note in notes)


@pytest.mark.parametrize("n", range(2, 21))
def test_bar_with_n_categories(n):
    fig, notes = render("bar", {"x": "month", "y": "value", "color": "group"}, many(n))
    _assert_distinguishable(fig, n)
    if n > STRICT_MAX:
        assert len(fig.data) == theme.GROUP_KEEP + 1 and any("grouped" in note and "Other" in note for note in notes)
        assert {t.name: t.marker.color for t in fig.data}[theme.OTHER_LABEL] == theme.OTHER_COLOUR


@pytest.mark.parametrize("chart_type,args", [
    ("pie", {"names": "group", "values": "value"}),
    ("treemap", {"path": ["group"], "values": "value"}),
    ("sunburst", {"path": ["group", "month"], "values": "value"}),
])
@pytest.mark.parametrize("n", [2, 8, 15, 20])
def test_part_of_whole_charts_group_into_a_grey_other(chart_type, args, n):
    df = many(n)
    df["month"] = df["month"].astype(str)
    fig, notes = render(chart_type, args, df)
    labels = list(fig.data[0].labels)
    fills = list(fig.data[0].marker.colors)
    if n > STRICT_MAX:
        assert theme.OTHER_LABEL in labels and any("Other" in note for note in notes)
        assert fills[labels.index(theme.OTHER_LABEL)] == theme.OTHER_COLOUR
    assert len(set(fills)) <= theme.GROUP_KEEP + 1 if n > STRICT_MAX else len(set(fills)) == n


def test_area_uses_fill_patterns_and_scatter_3d_uses_its_own_symbols():
    fig, _ = render("area", {"x": "date", "y": "value", "color": "group"}, many(15))
    assert len(fig.data) == 15 and _second_channel(fig, 15) >= 6
    fig, _ = render("scatter_3d", {"x": "x", "y": "y", "z": "value", "color": "group"}, many(15))
    assert {t.marker.symbol for t in fig.data} <= set(theme.SYMBOLS_3D)


def test_over_twenty_categories_never_repeat_a_colour():
    for chart_type, args in [("scatter", {"x": "x", "y": "y", "color": "group"}), ("line", {"x": "date", "y": "value", "color": "group"})]:
        fig, notes = render(chart_type, args, many(30))
        colours = _chart_colours(fig)
        assert len(colours) == len(set(colours)) == theme.MAX_DISTINCT == len(fig.data)
        assert theme.OTHER_LABEL in [t.name for t in fig.data] and any("Other" in n for n in notes)


def test_a_free_second_channel_is_not_overwritten():
    fig, notes = render("scatter", {"x": "x", "y": "y", "color": "group", "symbol": "month"}, many(15))
    assert theme.OTHER_LABEL in {n for t in fig.data for n in str(t.name).split(", ")}  # fell back to grouping
    assert not any("symbols were added" in n.lower() for n in notes)


def test_single_colour_charts_use_the_first_palette_colour_explicitly():
    for chart_type, args in [("bar", {"x": "region", "y": "sales"}), ("scatter", {"x": "sales", "y": "profit"}),
                             ("histogram", {"x": "sales"}), ("box", {"x": "category", "y": "sales"})]:
        fig, _ = render(chart_type, args)
        assert fig.data[0].marker.color == theme.OKABE_ITO[0] != "#636efa"
    fig, _ = render("line", {"x": "date", "y": "sales"})
    assert fig.data[0].line.color == theme.OKABE_ITO[0]


# ------------------------------------------------------------------------------------------------------ continuous scales
def _spread(colours):
    return min(cvd.delta_e(colours[0], colours[-1], v) for v in cvd.VISIONS)


def test_default_scales_are_not_rainbow_or_red_green():
    for name in (theme.SEQUENTIAL, theme.SEQUENTIAL_ALT):
        ends = pc.sample_colorscale(name, [0, 1])
        assert name not in BANNED_SCALES
        assert _spread(["#%02x%02x%02x" % tuple(int(v) for v in pc.unlabel_rgb(c)) for c in ends]) > 30
    diverging = [c.lower() for c in theme.DIVERGING]
    assert not any(diverging == banned for banned in BANNED_SCALES.values())
    assert _spread(theme.DIVERGING) > 30, "the two ends of the diverging scale must stay apart under every vision"
    low, high = cvd.lab(theme.DIVERGING[0]), cvd.lab(theme.DIVERGING[-1])
    assert low[2] < 0 < high[2], "blue (negative b*) to orange (positive b*), never red-green"
    lightness = [cvd.lab(c)[0] for c in theme.DIVERGING]
    middle = lightness.index(max(lightness))
    assert lightness[:middle + 1] == sorted(lightness[:middle + 1]) and lightness[middle:] == sorted(lightness[middle:], reverse=True)


def test_continuous_colour_uses_sequential_or_diverging_with_a_zero_midpoint():
    fig, _ = render("scatter", {"x": "sales", "y": "units", "color": "sales"})
    assert [c[1] for c in fig.layout.coloraxis.colorscale] == pc.sequential.Viridis
    fig, _ = render("scatter", {"x": "sales", "y": "units", "color": "profit"})  # profit has both signs
    assert [c[1].lower() for c in fig.layout.coloraxis.colorscale] == [c.lower() for c in theme.DIVERGING]
    assert fig.layout.coloraxis.cmid == 0


def _walk(node, path=()):
    if isinstance(node, dict):
        for key, value in node.items():
            yield from _walk(value, path + (key,))
    elif isinstance(node, (list, tuple)):
        for index, value in enumerate(node):
            yield from _walk(value, path + (index,))
    else:
        yield path, node


def _json(fig):
    return fig.to_plotly_json()


def _rgb_to_hex(text):
    if text.startswith("rgb("):
        return "#%02x%02x%02x" % tuple(int(float(v)) for v in text[4:-1].split(","))
    return text.lower()


def _colour_values(fig):
    for path, value in _walk(_json(fig)["data"]):
        if isinstance(value, str) and path and "color" in str(path[-1]).lower() or (
                isinstance(value, str) and len(path) > 1 and "color" in str(path[-2]).lower() and isinstance(path[-1], int)):
            yield path, _rgb_to_hex(value)


def _scales(fig):
    payload = _json(fig)
    for path, value in _walk({"data": payload["data"], "layout": {k: v for k, v in payload["layout"].items() if k.startswith("coloraxis")}}):
        if path and path[-1] == 1 and "colorscale" in [str(p) for p in path] and isinstance(value, str):
            yield path[:-2], _rgb_to_hex(value)


def _frame(chart_type):
    return pivot_df() if chart_type == "imshow" else sample_df()


@pytest.mark.parametrize("chart_type", CHART_TYPES)
def test_no_chart_type_is_left_on_plotly_defaults(chart_type):
    fig, _ = dispatch.render(ChartSpec(chart_type=chart_type, title="t", args=GOOD_SPECS[chart_type]), _frame(chart_type))
    leaked = [(p, c) for p, c in _colour_values(fig) if c in PLOTLY_DEFAULT_COLOURS]
    assert not leaked, leaked
    assert list(fig.layout.colorway) == theme.categorical_palette(max(len(fig.data), len(theme.OKABE_ITO)))
    assert not {c for _, c in _scales(fig)} & {c for scale in BANNED_SCALES.values() for c in scale}
    assert fig.layout.colorscale.sequential is not None and fig.layout.colorscale.diverging is not None
    assert fig.layout.coloraxis.colorscale is not None


def test_a_bare_figure_still_gets_the_palette():
    fig = theme.apply_layout(go.Figure([go.Bar(y=[1, 2]), go.Bar(y=[2, 3]), go.Heatmap(z=[[1, 2], [3, 4]])]), "t")
    assert list(fig.layout.colorway)[:3] == theme.OKABE_ITO[:3]
    assert fig.layout.colorscale.sequential is not None and fig.layout.colorscale.diverging[0][1].lower() == theme.DIVERGING[0].lower()


# --------------------------------------------------------------------------------------------------------- readable text
def _contrast(a, b):
    def lum(colour):
        return sum(w * theme._linear(c) for w, c in zip((0.2126, 0.7152, 0.0722), theme.parse_colour(colour)))
    hi, lo = sorted((lum(a), lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


@pytest.mark.parametrize("chart_type,args", [
    ("pie", {"names": "region", "values": "sales"}), ("treemap", {"path": ["region", "category"], "values": "sales"}),
    ("sunburst", {"path": ["region", "category"], "values": "sales"}), ("icicle", {"path": ["region", "category"], "values": "sales"}),
    ("funnel_area", {"names": "region", "values": "sales"}),
])
def test_text_on_coloured_fills_has_enough_contrast(chart_type, args):
    for df in (sample_df(), many(8).rename(columns={"group": "region"}).assign(category="c", sales=lambda d: d["value"])):
        fig, _ = render(chart_type, args, df)
        trace = fig.data[0]
        fills = list(trace.marker.colors)
        text = list((trace.insidetextfont if chart_type in ("pie", "funnel_area") else trace.textfont).color)
        assert len(text) == len(fills) and all(_contrast(f, t) >= 4.5 for f, t in zip(fills, text))


def test_text_colour_picks_white_on_dark_and_black_on_light():
    assert theme.text_colour("#0072B2") == "#FFFFFF" and theme.text_colour("#F0E442") == "#000000"
    assert theme.text_colour("#000000") == "#FFFFFF" and theme.text_colour("#FFFFFF") == "#000000"


# ------------------------------------------------------------------------------------------------------- user overrides
USER = ["#123456", "#ABCDEF", "#FEDCBA", "#246810", "#135790", "#A1B2C3", "#3C4D5E", "#6F7E8D", "#C0FFEE", "#BADA55", "#F0F0F0", "#7A3B1E"]
# 12, so that even the Sankey (7 nodes) and the 8-category charts have a user colour for every category
# Chart types where a user colour has nowhere to go: no colour channel exists without a numeric column the spec lacks.
NO_COLOUR_CHANNEL = {"parallel_categories": "draws grey ribbons unless coloured by a number"}


def _prompt_route(chart_type, colours):
    """The model's wire format -> spec, as the pipeline does it."""
    wire = WireSpec(chart_type=chart_type, title="t", args=[f"{k}={v}" for k, v in GOOD_SPECS[chart_type].items() if not isinstance(v, (list, bool))]
                    + [f"{k}={x}" for k, v in GOOD_SPECS[chart_type].items() if isinstance(v, list) for x in v], colors=colours)
    return spec_from_wire(wire)


def _form_route(chart_type, colours):
    """The edit form -> spec payload -> spec."""
    base = ChartSpec(chart_type=chart_type, title="t", args=GOOD_SPECS[chart_type]).model_dump(exclude_none=True)
    roles = {r for r, _ in editor.roles_for(chart_type)}
    payload = editor.apply_form(base, chart_type, "t", editor.colours_text(colours), None, None,
                                {r: v for r, v in GOOD_SPECS[chart_type].items() if r in roles})
    return ChartSpec.model_validate(payload)


@pytest.mark.parametrize("route", [_prompt_route, _form_route], ids=["prompt", "edit-form"])
@pytest.mark.parametrize("chart_type", [t for t in CHART_TYPES if t not in NO_COLOUR_CHANNEL])
def test_user_colours_win_on_every_chart_type(chart_type, route):
    spec = route(chart_type, USER)
    assert spec.colors == USER
    fig, _ = dispatch.render(spec, _frame(chart_type))
    seen = {c for _, c in _colour_values(fig)} | {c for _, c in _scales(fig)}
    assert USER[0].lower() in seen, seen
    assert not seen & {c.lower() for c in theme.OKABE_ITO[:2]}, f"a default colour leaked through: {seen}"


def test_hex_and_css_names_pass_through_unchanged():
    assert theme.user_colours(["#d55e00", "#ABC", "red", "Green", "rgb(1, 2, 3)", "hotpink"]) == ["#d55e00", "#ABC", "red", "Green", "rgb(1, 2, 3)", "hotpink"]
    fig, _ = render("bar", {"x": "region", "y": "sales", "color": "segment"}, colors=["red", "green"])
    assert {t.marker.color for t in fig.data} == {"red", "green"}
    assert theme.user_colours(["sky blue", "navy blue"]) == ["skyblue", "navy"]


def test_a_prompt_wire_colour_is_not_remapped():
    assert spec_from_wire(WireSpec(chart_type="bar", title="t", args=["x=region", "y=sales"], colors=["red", " #D55E00 "])).colors == ["red", "#D55E00"]


def test_too_few_colours_are_topped_up_from_the_palette_without_lookalikes():
    fig, notes = render("scatter", {"x": "sales", "y": "profit", "color": "region"}, colors=["#0072B2"])
    colours = [t.marker.color for t in fig.data]
    assert colours[0] == "#0072B2" and len(set(colours)) == 4
    assert all(cvd.delta_e("#0072B2", c) > 20 for c in colours[1:])
    assert any("1 colour was given for 4 categories" in n for n in notes)


def test_too_many_colours_use_the_first_n():
    fig, notes = render("bar", {"x": "month", "y": "value", "color": "group"}, many(2), colors=USER)
    assert [t.marker.color for t in fig.data] == USER[:2] and not notes


def test_invalid_colours_are_reported_and_valid_ones_kept():
    fig, notes = render("bar", {"x": "month", "y": "value", "color": "group"}, many(2), colors=["glorbple", "#123456"])
    assert any("not recognised" in n and "glorbple" in n for n in notes)
    assert fig.data[0].marker.color == "#123456" and fig.data[1].marker.color in theme.categorical_palette(8)


def test_user_colours_are_never_second_guessed():
    close = ["#0072B2", "#0073B3"]  # near-identical to everyone
    fig, notes = render("bar", {"x": "month", "y": "value", "color": "group"}, many(2), colors=close)
    assert [t.marker.color for t in fig.data] == close and not any("friendly" in n.lower() for n in notes)


def test_a_user_who_colours_every_category_is_not_grouped():
    fig, notes = render("bar", {"x": "month", "y": "value", "color": "group"}, many(12), colors=USER)
    assert len(fig.data) == 12 and not any("grouped" in n for n in notes)


def test_a_scale_name_still_colours_a_continuous_chart():
    fig, _ = render("scatter", {"x": "sales", "y": "units", "color": "sales"}, colors=["Blues"])
    assert [c[1] for c in fig.layout.coloraxis.colorscale] == pc.sequential.Blues


def test_sankey_and_dumbbell_take_css_names_and_fill_gaps():
    df = sample_df()
    fig, _ = render("sankey", {"source": "source", "target": "target", "value": "flow"}, df, colors=["crimson", "teal"])
    assert fig.data[0].node.color[0] == "crimson" and fig.data[0].link.color[0].startswith("rgba(220,20,60")
    assert len(set(fig.data[0].node.color)) == len(fig.data[0].node.color)
    fig, notes = render("dumbbell", {"category": "label", "start": "before", "end": "after"}, df, colors=["crimson"])
    start, end = [t.marker.color for t in fig.data if t.mode == "markers"]
    assert start == "crimson" and end != start and notes


def test_form_colours_round_trip_including_functional_notation():
    text = "#0072B2, rgb(0, 114, 178); orange"
    colours = editor.parse_colours(text)
    assert colours == ["#0072B2", "rgb(0, 114, 178)", "orange"]
    assert editor.parse_colours(editor.colours_text(colours)) == colours
    spec = ChartSpec(chart_type="bar", title="t", args={"x": "region", "y": "sales"}).model_dump(exclude_none=True)
    new = editor.apply_form(spec, "bar", "t", text, None, None, {"x": "region", "y": "sales"})
    assert new["colors"] == colours
    assert "colors" not in editor.apply_form(new, "bar", "t", "", None, None, {"x": "region", "y": "sales"})


# ---------------------------------------------------------------------------------------------------------------- the model
def test_the_model_is_told_to_leave_colours_to_the_app():
    text = prompts.system_prompt()
    assert "Never choose colours yourself" in text and '"colourful"' in text
    assert "Leave out `colors` unless the user's own words name a colour" in text

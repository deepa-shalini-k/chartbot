"""Central look: colour-vision-friendly palettes, white background, height, titles.

Everything about colour lives here: the palettes, how user colours are resolved and filled out, what to do when there are too
many categories for colour alone, and the safety net in apply_layout that no figure can slip past.
"""
import colorsys
import re
from dataclasses import dataclass

import plotly.graph_objects as go
from _plotly_utils.basevalidators import ColorscaleValidator, ColorValidator

from chartbot import ui_theme
from chartbot.config import config

# Okabe-Ito, ordered so the most distinguishable colours come first (the blue/orange pair differs in hue AND lightness and
# survives protan, deutan and tritan vision). Yellow is hard to see on white and black reads as "no data", so both come last.
OKABE_ITO = ["#0072B2", "#E69F00", "#56B4E9", "#D55E00", "#009E73", "#CC79A7", "#F0E442", "#000000"]
SAFE = [
    "#88CCEE", "#CC6677", "#DDCC77", "#117733", "#332288", "#AA4499",
    "#44AA99", "#999933", "#882255", "#661100", "#6699CC",
]
# 12 to 20 categories: Okabe-Ito then twelve more picked greedily for the best worst-case distance under normal vision and the
# three simulated deficiencies, spread over lightness as well as hue. Hue alone cannot separate this many, so charts that keep
# every category also get symbols or dashes (see plan_categories).
EXTENDED = OKABE_ITO + [
    "#880000", "#884466", "#2222AA", "#AACC88", "#226644", "#662244",
    "#AA4400", "#6688EE", "#4422EE", "#EEAACC", "#AA6688", "#CC00AA",
]
MAX_DISTINCT = len(EXTENDED)
OTHER_LABEL = "Other"
OTHER_COLOUR = "#8A8A8A"  # neutral grey: "everything else" must not look like one more category

SEQUENTIAL = "Viridis"
SEQUENTIAL_ALT = "Cividis"
# Blue to orange through a light centre (ColorBrewer Blues and Oranges ends): lightness falls away from the middle on both sides
# and blue/orange survives every common deficiency. Never red-green.
DIVERGING = ["#08519C", "#4292C6", "#C6DBEF", "#F7F7F7", "#FDD0A2", "#F16913", "#A63603"]

# Structure, not data: gridlines, axis lines, connectors and text take the app's warm neutrals (chartbot/ui_theme.py). They are
# never series colours; the data palettes above are unchanged.
FONT_FAMILY = ui_theme.FONT_STACK                  # the same stack as the app, so a chart reads as part of the page
GRID_GREY = ui_theme.COLOURS["hairline"]           # gridlines
AXIS_LINE = ui_theme.COLOURS["sand"]               # axis and zero lines
CONNECTOR_GREY = ui_theme.TOKENS["control_border"]  # dumbbell connectors and arrows, pie leader lines (3:1 on white)
INK_TEXT = ui_theme.COLOURS["ink"]                 # chart text
LABEL_TEXT = INK_TEXT                              # direct labels: readable on white, never the colour of the thing they name
TOTAL_TEXT = INK_TEXT                              # the number in a donut's hole
CAPTION_TEXT = ui_theme.COLOURS["muted"]           # the small line under it

# Words people type that CSS does not define. Everything else (hex, rgb(), CSS names such as red, green, hotpink) reaches Plotly as written.
NAMED_COLOURS = {
    "navy blue": "navy", "burgundy": "#800020", "mint": "#98FF98", "peach": "#FFE5B4", "cream": "#FFFDD0", "lilac": "#C8A2C8",
}

# The 148 CSS colour names Plotly accepts, as name:rrggbb, so a named colour can be turned into rgba() and compared.
_CSS = dict(item.split(":") for item in (
    "aliceblue:f0f8ff,antiquewhite:faebd7,aqua:00ffff,aquamarine:7fffd4,azure:f0ffff,beige:f5f5dc,bisque:ffe4c4,black:000000,blanchedalmond:ffebcd,blue:0000ff,blueviolet:8a2be2,brown:a52a2a,burlywood:deb887,cadetblue:5f9ea0,chartreuse:7fff00,chocolate:d2691e,coral:ff7f50,cornflowerblue:6495ed,cornsilk:fff8dc,crimson:dc143c,cyan:00ffff,darkblue:00008b,darkcyan:008b8b,darkgoldenrod:b8860b,darkgray:a9a9a9,darkgreen:006400,darkgrey:a9a9a9,darkkhaki:bdb76b,darkmagenta:8b008b,darkolivegreen:556b2f,darkorange:ff8c00,darkorchid:9932cc,darkred:8b0000,darksalmon:e9967a,darkseagreen:8fbc8f,darkslateblue:483d8b,darkslategray:2f4f4f,darkslategrey:2f4f4f,darkturquoise:00ced1,darkviolet:9400d3,deeppink:ff1493,deepskyblue:00bfff,dimgray:696969,dimgrey:696969,dodgerblue:1e90ff,firebrick:b22222,floralwhite:fffaf0,forestgreen:228b22,fuchsia:ff00ff,gainsboro:dcdcdc,ghostwhite:f8f8ff,gold:ffd700,goldenrod:daa520,gray:808080,green:008000,greenyellow:adff2f,grey:808080,honeydew:f0fff0,hotpink:ff69b4,indianred:cd5c5c,indigo:4b0082,ivory:fffff0,khaki:f0e68c,lavender:e6e6fa,lavenderblush:fff0f5,lawngreen:7cfc00,lemonchiffon:fffacd,lightblue:add8e6,lightcoral:f08080,lightcyan:e0ffff,lightgoldenrodyellow:fafad2,lightgray:d3d3d3,lightgreen:90ee90,lightgrey:d3d3d3,lightpink:ffb6c1,lightsalmon:ffa07a,lightseagreen:20b2aa,lightskyblue:87cefa,lightslategray:778899,lightslategrey:778899,lightsteelblue:b0c4de,lightyellow:ffffe0,lime:00ff00,limegreen:32cd32,linen:faf0e6,magenta:ff00ff,maroon:800000,mediumaquamarine:66cdaa,mediumblue:0000cd,mediumorchid:ba55d3,mediumpurple:9370db,mediumseagreen:3cb371,mediumslateblue:7b68ee,mediumspringgreen:00fa9a,mediumturquoise:48d1cc,mediumvioletred:c71585,midnightblue:191970,mintcream:f5fffa,mistyrose:ffe4e1,moccasin:ffe4b5,navajowhite:ffdead,navy:000080,oldlace:fdf5e6,olive:808000,olivedrab:6b8e23,orange:ffa500,orangered:ff4500,orchid:da70d6,palegoldenrod:eee8aa,palegreen:98fb98,paleturquoise:afeeee,palevioletred:db7093,papayawhip:ffefd5,peachpuff:ffdab9,peru:cd853f,pink:ffc0cb,plum:dda0dd,powderblue:b0e0e6,purple:800080,rebeccapurple:663399,red:ff0000,rosybrown:bc8f8f,royalblue:4169e1,saddlebrown:8b4513,salmon:fa8072,sandybrown:f4a460,seagreen:2e8b57,seashell:fff5ee,sienna:a0522d,silver:c0c0c0,skyblue:87ceeb,slateblue:6a5acd,slategray:708090,slategrey:708090,snow:fffafa,springgreen:00ff7f,steelblue:4682b4,tan:d2b48c,teal:008080,thistle:d8bfd8,tomato:ff6347,turquoise:40e0d0,violet:ee82ee,wheat:f5deb3,white:ffffff,whitesmoke:f5f5f5,yellow:ffff00,yellowgreen:9acd32"
).split(","))
_HEX = re.compile(r"^#([0-9a-f]{3}|[0-9a-f]{6}|[0-9a-f]{8})$", re.I)
_RGB = re.compile(r"^rgba?\(\s*(\d{1,3})\s*[, ]\s*(\d{1,3})\s*[, ]\s*(\d{1,3})", re.I)
_SCALE_VALIDATOR = ColorscaleValidator("colorscale", "scatter.marker")
_COLOUR_VALIDATOR = ColorValidator("color", "scatter.marker")


# ------------------------------------------------------------------------------------------------ colour parsing
def _is_colour(text: str) -> bool:
    try:
        _COLOUR_VALIDATOR.validate_coerce(text)
        return True
    except ValueError:
        return False


def resolve_colour(text: str) -> str:
    """What the user wrote, unchanged, whenever Plotly can draw it. Only a spaced CSS name ("sky blue") is tidied to "skyblue",
    and the few words in NAMED_COLOURS are translated. Anything else comes back as written, for split_valid_colours to judge."""
    colour = text.strip()
    bare = re.sub(r"[\s_-]+", "", colour).lower()
    if re.fullmatch(r"[A-Za-z][A-Za-z \-_]*", colour) and re.search(r"[\s_-]", colour):
        if colour.lower() in NAMED_COLOURS:
            return NAMED_COLOURS[colour.lower()]
        if bare in _CSS:
            return bare
    return colour if _is_colour(colour) else NAMED_COLOURS.get(colour.lower(), colour)


def user_colours(colors: list[str] | None) -> list[str] | None:
    """User-named colours override every palette, exactly as written."""
    if not colors:
        return None
    return [resolve_colour(c) for c in colors]


def parse_colour(colour: str) -> tuple[int, int, int] | None:
    """(r, g, b) for hex, rgb()/rgba() and CSS names; None for anything else (hsl, say)."""
    text = resolve_colour(colour).lower()
    text = "#" + _CSS[text] if text in _CSS else text
    if _HEX.match(text):
        h = text[1:]
        h = "".join(c * 2 for c in h) if len(h) == 3 else h
        return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    match = _RGB.match(text)
    return (int(match[1]), int(match[2]), int(match[3])) if match else None


def rgba(colour: str, alpha: float) -> str:
    rgb = parse_colour(colour) or (152, 162, 179)  # an unparseable colour (hsl) falls back to the connector grey
    return f"rgba({rgb[0]},{rgb[1]},{rgb[2]},{alpha})"


def _linear(value: int) -> float:
    v = value / 255
    return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4


def text_colour(fill: str) -> str:
    """Black or white, whichever has the higher WCAG contrast ratio against the fill."""
    rgb = parse_colour(fill)
    if rgb is None:
        return "#000000"
    r, g, b = (_linear(c) for c in rgb)
    lum = 0.2126 * r + 0.7152 * g + 0.0722 * b
    return "#000000" if (lum + 0.05) / 0.05 >= 1.05 / (lum + 0.05) else "#FFFFFF"


def _lab(rgb: tuple[int, int, int]) -> tuple[float, float, float]:
    r, g, b = (_linear(c) for c in rgb)
    x = (0.4124564 * r + 0.3575761 * g + 0.1804375 * b) / 0.95047
    y = 0.2126729 * r + 0.7151522 * g + 0.0721750 * b
    z = (0.0193339 * r + 0.1191920 * g + 0.9503041 * b) / 1.08883
    f = [t ** (1 / 3) if t > (6 / 29) ** 3 else t / (3 * (6 / 29) ** 2) + 4 / 29 for t in (x, y, z)]
    return 116 * f[1] - 16, 500 * (f[0] - f[1]), 200 * (f[1] - f[2])


CLOSE_DELTA_E = 20  # CIE76 distance below which two colours look alike at a glance, so a fill-in colour is skipped


def _too_close(colour: str, chosen: list[str]) -> bool:
    rgb = parse_colour(colour)
    if rgb is None:
        return False
    lab = _lab(rgb)
    for other in chosen:
        other_rgb = parse_colour(other)
        if other_rgb is not None and sum((a - b) ** 2 for a, b in zip(lab, _lab(other_rgb))) ** 0.5 < CLOSE_DELTA_E:
            return True
    return False


# ------------------------------------------------------------------------------------------------ palettes
def categorical_palette(n: int) -> list[str]:
    """Exactly n colours: Okabe-Ito up to 8, Safe up to 11, the extended set up to 20. Beyond 20 the extended set is all there
    is: callers group the rest into Other (plan_categories does) instead of repeating colours."""
    n = max(n, 1)
    if n <= len(OKABE_ITO):
        return OKABE_ITO[:n]
    if n <= len(SAFE):
        return SAFE[:n]
    return EXTENDED[:n]


def fill_colours(user: list[str], n: int) -> tuple[list[str], list[str]]:
    """n colours that start with the user's. Extra user colours are dropped; missing ones come from the colour-vision-friendly
    palette, skipping any that look like a colour the user chose. Returns the colours and any notes."""
    if len(user) >= n:
        return user[:n], []
    chosen = list(user)
    for candidate in EXTENDED + SAFE:
        if len(chosen) == n:
            break
        if candidate not in chosen and not _too_close(candidate, chosen):
            chosen.append(candidate)
    while len(chosen) < n:  # more categories than distinct colours: only the Sankey can get here
        chosen.append(EXTENDED[len(chosen) % MAX_DISTINCT])
    plural = len(user) != 1
    return chosen, [f"{len(user)} colour{'s were' if plural else ' was'} given for {n} categories, so the rest use the "
                    f"default colour-vision-friendly palette."]


def colour_map(categories: list, user: list[str] | None = None, grey_other: bool = True) -> tuple[dict, list[str]]:
    """category -> colour. An "Other" bucket is neutral grey (unless the user's own colours should reach it)."""
    other = [c for c in categories if c == OTHER_LABEL] if grey_other else []
    regular = [c for c in categories if c not in other]
    notes: list[str] = []
    if user:
        colours, notes = fill_colours(user, len(regular))
    elif len(regular) > MAX_DISTINCT:
        colours = [EXTENDED[i % MAX_DISTINCT] for i in range(len(regular))]
        notes = [f"There are more than {MAX_DISTINCT} categories, so colours repeat; use the labels to tell them apart."]
    else:
        colours = categorical_palette(len(regular))
    mapping = dict(zip(regular, colours))
    mapping.update({c: OTHER_COLOUR for c in other})
    return mapping, notes


# Too many categories for colour alone ------------------------------------------------------------------------------------
STRICT_MAX = 10   # up to here the palette alone is CVD-distinguishable; beyond it we need grouping or a second channel
GROUP_KEEP = 8    # categories kept before the rest become "Other"
SYMBOLS = ["circle", "square", "diamond", "cross", "x", "triangle-up", "triangle-down", "pentagon", "hexagon", "star",
           "hexagram", "triangle-left", "triangle-right", "star-triangle-up", "diamond-tall", "bowtie", "hourglass",
           "circle-open", "square-open", "diamond-open"]
SYMBOLS_3D = ["circle", "square", "diamond", "cross", "x", "circle-open", "square-open", "diamond-open"]
DASHES = ["solid", "dash", "dot", "dashdot", "longdash", "longdashdot", "8px,3px,2px,3px", "10px,4px", "3px,3px",
          "12px,3px,3px,3px,3px,3px", "6px,6px", "1px,4px"]
PATTERNS = ["", "/", "\\", "x", "+", ".", "-", "|"]
CHANNEL_SEQUENCES = {"symbol": SYMBOLS, "line_dash": DASHES, "pattern_shape": PATTERNS}
CHANNEL_NAMES = {"symbol": "marker symbols", "line_dash": "line dash styles", "pattern_shape": "fill patterns"}
# Chart types where dropping or merging categories would hide data (every line, every point). The rest can group into Other.
KEEP_ALL = {
    "scatter", "line", "area", "scatter_3d", "line_3d", "scatter_polar", "line_polar", "scatter_ternary", "line_ternary",
    "scatter_geo", "line_geo", "scatter_map", "line_map", "scatter_matrix",
}
RANK_BY_SUM = {"bar", "funnel", "funnel_area", "pie", "treemap", "sunburst", "icicle", "bar_polar", "area"}


@dataclass
class CategoryPlan:
    keep: int | None = None                        # group all but the `keep` largest categories into Other
    channel: tuple[str, str, list] | None = None   # (px argument, its *_sequence argument, the sequence)
    note: str | None = None


def _channels(chart_type: str) -> tuple[str, ...]:
    if chart_type.startswith("line"):
        return "line_dash", "symbol"
    if chart_type == "area":
        return "pattern_shape", "symbol"
    return ("symbol",)


def plan_categories(chart_type: str, column: str, n: int, accepted: set, args: dict, fully_specified: bool = False) -> CategoryPlan:
    """What to do about n categories of `column`. Up to 10, nothing: the palette is enough. Beyond that:
    a. chart types that can merge categories keep the 8 largest and group the rest into a grey Other;
    b. chart types that must show every category (lines, points) keep them all, with the extended palette plus a second,
       non-colour channel (symbols, dashes or fill patterns); with no free channel they fall back to (a);
    c. above 20 even (b) would repeat a colour, so it keeps 19 plus Other.
    A user who gave a colour for every category is trusted and left alone."""
    if n <= STRICT_MAX or fully_specified:
        return CategoryPlan()
    if chart_type in KEEP_ALL:
        for channel in _channels(chart_type):
            sequence = f"{channel}_sequence"
            if channel in accepted and sequence in accepted and not args.get(channel):
                options = SYMBOLS_3D if channel == "symbol" and chart_type.endswith("3d") else CHANNEL_SEQUENCES[channel]
                keep = MAX_DISTINCT - 1 if n > MAX_DISTINCT else None
                note = (f"{CHANNEL_NAMES[channel].capitalize()} were added to the categories of '{column}' so they can be told "
                        f"apart without relying on colour.")
                return CategoryPlan(keep, (channel, sequence, options), note)
    return CategoryPlan(GROUP_KEEP)


# ------------------------------------------------------------------------------------------------ layout
def set_express_defaults(px) -> None:
    """Plotly Express bakes its template's default colours into traces it draws without a colour column (a single contour line,
    for one). Pointing its defaults at our palette removes that source of Plotly blue everywhere."""
    px.defaults.color_discrete_sequence = OKABE_ITO
    px.defaults.color_continuous_scale = SEQUENTIAL


def apply_layout(fig: go.Figure, title: str, has_legend_var: bool = False) -> go.Figure:
    palette = categorical_palette(max(len(fig.data), len(OKABE_ITO)))
    fig.update_layout(
        title=title,
        height=config.CHART_HEIGHT,
        plot_bgcolor="white",
        paper_bgcolor="white",
        font={"family": FONT_FAMILY, "color": INK_TEXT},
        legend={"font": {"family": FONT_FAMILY}},
        hoverlabel={"font": {"family": FONT_FAMILY}},
        # Safety net: a trace nobody coloured explicitly still draws in the palette, never in Plotly's default sequence or
        # a rainbow-like default scale.
        colorway=palette,
        **{f"{kind}colorway": palette for kind in ("pie", "funnelarea", "sunburst", "treemap", "icicle")},
        colorscale={"sequential": SEQUENTIAL, "sequentialminus": SEQUENTIAL, "diverging": DIVERGING},
    )
    if fig.layout.coloraxis.colorscale is None:
        fig.update_layout(coloraxis_colorscale=SEQUENTIAL)
    fig.update_geos(bgcolor="white")
    fig.update_polars(bgcolor="white", radialaxis={"gridcolor": GRID_GREY}, angularaxis={"gridcolor": GRID_GREY})
    fig.update_xaxes(gridcolor=GRID_GREY, linecolor=AXIS_LINE, zerolinecolor=AXIS_LINE)
    fig.update_yaxes(gridcolor=GRID_GREY, linecolor=AXIS_LINE, zerolinecolor=AXIS_LINE)
    if not has_legend_var:
        fig.update_layout(showlegend=False if len(fig.data) <= 1 else fig.layout.showlegend)
    _readable_text(fig)
    return fig


def _readable_text(fig: go.Figure) -> None:
    """Labels drawn on coloured slices and tiles get black or white by contrast with their own fill."""
    for trace in fig.data:
        if trace.type not in ("pie", "funnelarea", "sunburst", "treemap", "icicle"):
            continue
        fills = getattr(trace.marker, "colors", None)
        if fills is None or not len(fills) or not all(isinstance(f, str) for f in fills):
            continue  # a continuous scale: Plotly picks black or white per tile itself
        colours = [text_colour(f) for f in fills]
        if trace.type in ("pie", "funnelarea"):
            trace.update(insidetextfont={"color": colours}, textfont={"color": colours})
        else:
            trace.update(textfont={"color": colours})


def named_scale(colors: list[str] | None) -> str | None:
    """A single entry such as "Blues" or "viridis" names a continuous colour scale rather than one colour."""
    if not colors or len(colors) != 1:
        return None
    name = colors[0].strip()
    if _is_colour(resolve_colour(name)):  # "teal" is both; a colour wins
        return None
    try:
        _SCALE_VALIDATOR.validate_coerce(name)
        return name
    except ValueError:
        return None


UNSAFE_SCALES = {"jet", "rainbow", "hsv", "turbo", "rdylgn", "bluered", "picnic", "portland", "electric", "spectral"}


def unsafe_palette_note(colors: list[str] | None) -> str | None:
    """Policy P1: when the user's own words ask for a palette that colour-blind readers cannot use (a rainbow scale such as jet, or red and
    green together), the app draws it as asked and says so. Returns the sentence for the chart's notes, or None."""
    if not colors:
        return None
    scale = named_scale(colors)
    if scale:
        if scale.lower().removesuffix("_r") in UNSAFE_SCALES:
            return (f"The {scale} colour scale is drawn as you asked. Its colours are hard to tell apart with colour-blindness and its "
                    "lightness is uneven; Viridis or Cividis would be safer if the chart is shared widely.")
        return None
    hues = []
    for colour in colors:
        rgb = parse_colour(resolve_colour(colour))
        if rgb:
            hue, saturation, _ = colorsys.rgb_to_hsv(*(v / 255 for v in rgb))
            hues.append((hue, saturation))
    red = any((h <= 0.04 or h >= 0.96) and s >= 0.5 for h, s in hues)
    green = any(0.2 <= h <= 0.45 and s >= 0.4 for h, s in hues)
    if red and green:
        return ("The red and green you asked for are drawn as given. About one reader in twelve with colour-blindness cannot tell them "
                "apart, so the shapes, labels or positions should carry the meaning too.")
    return None


def split_valid_colours(colors: list[str] | None) -> tuple[list[str] | None, list[str]]:
    """Keep the colours Plotly can draw; return the ones it cannot so the user can be told."""
    if not colors:
        return None, []
    good, bad = [], []
    for colour in colors:
        (good if _is_colour(colour) else bad).append(colour)
    return good or None, bad

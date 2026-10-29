"""Colour-vision-deficiency checks on a drawn figure's JSON (`fig.to_dict()`). Programmatic: no image is looked at.

categorical   every colour used for marks is on an explicit allow-list (Okabe-Ito, Paul Tol's Safe, the app's extended palette,
              plus neutrals), so a model-supplied red/green pair or an arbitrary hex fails
continuous    each colour scale is perceptually ordered and its end colours stay far apart under simulated protan, deutan and
              tritan vision; a named reject-list (jet, rainbow, hsv, turbo, red-green diverging scales) fails outright
redundant     marks that differ only by colour also differ by dash, symbol, pattern or carry direct labels
"""
import numpy as np
import plotly.colors as pc
from PIL import ImageColor

from chartbot import theme
from tests.cvd import MACHADO, delta_e2000, lab

ALLOWED_CATEGORICAL = {c.upper() for c in (*theme.OKABE_ITO, *theme.SAFE, *theme.EXTENDED, theme.OTHER_COLOUR, *pc.qualitative.Safe)
                       if c.startswith("#")}
NEUTRALS = {"#000000", "#FFFFFF", "#8A8A8A", "#999999", "#666666", "#333333", "#CCCCCC", "#F7F7F7", "#E5E5E5", "#444444", "#808080", theme.CONNECTOR_GREY.upper()}
REJECT_SCALES = ["Jet", "Rainbow", "Hsv", "Turbo", "Portland", "RdYlGn", "Bluered", "Picnic", "Electric"]
MIN_END_DISTANCE = 25.0   # CIEDE2000 between a scale's end colours, under every simulated vision
LIGHTNESS_SLACK = 3.0     # L* may wobble by this much and still count as monotone


def to_hex(colour) -> str | None:
    """A CSS colour string to '#RRGGBB'; None for anything that is not a colour (numbers, 'rgba(0,0,0,0)', empty)."""
    if not isinstance(colour, str) or not colour.strip():
        return None
    try:
        r, g, b, *a = ImageColor.getcolor(colour.strip(), "RGBA")
    except ValueError:
        return None
    if a and a[0] == 0:
        return None
    return f"#{r:02X}{g:02X}{b:02X}"


def _strings(value) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value]
    try:
        return [v for v in np.asarray(value, dtype=object).ravel().tolist() if isinstance(v, str)]
    except Exception:
        return []


def mark_colours(fig_dict: dict) -> set[str]:
    """Every explicit string colour on marks, lines, fills, pie/sunburst slices, Sankey nodes and links, and the colourway."""
    found: set[str] = set()
    for trace in fig_dict.get("data", []):
        marker, line = trace.get("marker") or {}, trace.get("line") or {}
        for value in (marker.get("color"), marker.get("colors"), line.get("color"), trace.get("fillcolor"), trace.get("fillcolor"),
                      (trace.get("node") or {}).get("color"), (trace.get("link") or {}).get("color"),
                      (trace.get("increasing") or {}).get("line", {}).get("color"), (trace.get("decreasing") or {}).get("line", {}).get("color")):
            for text in _strings(value):
                hexed = to_hex(text)
                if hexed:
                    found.add(hexed)
    return found


def categorical_check(fig_dict: dict) -> tuple[bool, str]:
    used = mark_colours(fig_dict) - NEUTRALS
    bad = sorted(c for c in used if c not in ALLOWED_CATEGORICAL)
    if bad:
        return False, f"colours outside the CVD-safe allow-list: {', '.join(bad[:6])}"
    return True, f"{len(used)} colours, all on the allow-list" if used else "no explicit colours (theme defaults)"


def _scale_colours(scale) -> list[str]:
    """A plotly colorscale (name or [[pos, colour], ...]) as an ordered list of hex colours."""
    if isinstance(scale, str):
        try:
            scale = pc.get_colorscale(scale)
        except Exception:
            return []
    out = []
    for item in scale or []:
        colour = item[1] if isinstance(item, (list, tuple)) else item
        if isinstance(colour, str) and colour.startswith("#"):
            out.append(to_hex(colour))
        elif isinstance(colour, str):
            rgb = pc.unlabel_rgb(colour) if colour.startswith("rgb") else None
            out.append(to_hex(colour) if rgb is None else "#%02X%02X%02X" % tuple(int(round(v)) for v in rgb))
    return [c for c in out if c]


def find_scales(fig_dict: dict) -> list[list[str]]:
    scales = []
    for key, axis in (fig_dict.get("layout") or {}).items():
        if key.startswith("coloraxis") and isinstance(axis, dict) and axis.get("colorscale"):
            scales.append(_scale_colours(axis["colorscale"]))
    for trace in fig_dict.get("data", []):
        for holder in (trace, trace.get("marker") or {}, trace.get("line") or {}):
            if isinstance(holder, dict) and holder.get("colorscale") and not holder.get("coloraxis"):
                scales.append(_scale_colours(holder["colorscale"]))
    return [s for s in scales if len(s) >= 2]


def _matches_named(colours: list[str], name: str) -> bool:
    ref = _scale_colours(name)
    return bool(ref) and to_hex(ref[0]) == colours[0] and to_hex(ref[-1]) == colours[-1]


def continuous_check(colours: list[str]) -> tuple[bool, str]:
    """One colour scale. Lightness must be monotone (sequential) or a single peak/trough (diverging), and the ends far apart."""
    for name in REJECT_SCALES:
        if _matches_named(colours, name):
            return False, f"{name} is on the reject list"
    sample = [colours[int(round(i * (len(colours) - 1) / 8))] for i in range(9)]
    lightness = [float(lab(c)[0]) for c in sample]
    diffs = np.diff(lightness)
    sequential = bool(np.all(diffs >= -LIGHTNESS_SLACK) or np.all(diffs <= LIGHTNESS_SLACK))
    peak = int(np.argmax(lightness)) if lightness[0] < lightness[len(lightness) // 2] else int(np.argmin(lightness))
    left, right = diffs[: max(peak, 1)], diffs[max(peak, 1):]
    diverging = bool((np.all(left >= -LIGHTNESS_SLACK) and np.all(right <= LIGHTNESS_SLACK)) or
                     (np.all(left <= LIGHTNESS_SLACK) and np.all(right >= -LIGHTNESS_SLACK)))
    if not (sequential or diverging):
        return False, "lightness is not ordered (rainbow-like scale)"
    ends = (colours[0], colours[-1])
    worst = min(delta_e2000(lab(ends[0], v), lab(ends[1], v)) for v in ("normal", *MACHADO))
    if worst < MIN_END_DISTANCE:
        return False, f"end colours are only {worst:.0f} apart under simulated colour blindness"
    return True, f"ordered scale, ends >= {worst:.0f} apart under every simulation"


def continuous_checks(fig_dict: dict) -> tuple[bool, str]:
    scales = find_scales(fig_dict)
    if not scales:
        return True, "no continuous colour scale"
    results = [continuous_check(s) for s in scales]
    bad = [msg for ok, msg in results if not ok]
    return (not bad), "; ".join(bad) if bad else f"{len(scales)} scale(s) ok"


def redundant_encoding(fig_dict: dict) -> tuple[bool, str]:
    """True when colour is not the only thing telling marks apart (or there is nothing to tell apart)."""
    traces = fig_dict.get("data", [])
    if len(traces) < 2:
        return True, "single series"
    dashes = {(t.get("line") or {}).get("dash") for t in traces if (t.get("line") or {}).get("dash")}
    symbols = {(t.get("marker") or {}).get("symbol") for t in traces if (t.get("marker") or {}).get("symbol")}
    patterns = {((t.get("marker") or {}).get("pattern") or {}).get("shape") for t in traces
                if ((t.get("marker") or {}).get("pattern") or {}).get("shape")}
    patterns |= {(t.get("fillpattern") or {}).get("shape") for t in traces if (t.get("fillpattern") or {}).get("shape")}
    labelled = [t for t in traces if "text" in str(t.get("mode") or "") or t.get("text") is not None or t.get("texttemplate")]
    notes = (fig_dict.get("layout") or {}).get("annotations") or []
    if len(dashes) > 1 or len(symbols) > 1 or len(patterns) > 1:
        return True, "dash, symbol or pattern differs between series"
    if len(labelled) >= len(traces) or len(notes) >= len(traces):
        return True, "series are labelled directly"
    return False, "series differ by colour only"


def check_figure(fig_dict: dict, want: dict) -> tuple[bool, str]:
    """want: {categorical: bool, continuous: bool, redundant: bool}. Returns (passed, explanation of every failure or pass)."""
    failures, notes = [], []
    for key, fn in (("categorical", categorical_check), ("continuous", continuous_checks), ("redundant", redundant_encoding)):
        if want.get(key):
            ok, msg = fn(fig_dict)
            (notes if ok else failures).append(f"{key}: {msg}")
    return (not failures), "; ".join(failures or notes) or "nothing requested"

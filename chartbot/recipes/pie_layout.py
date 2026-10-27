"""Pie layout maths: number formatting, label columns, leader lines, centre text and which totals are meaningful.

Everything is in pixels with the ring's centre as the origin and y pointing up. handwritten.pie maps that onto the figure with an
invisible cartesian axis pair whose scale is fixed at one unit per pixel, so none of this depends on the width of the chart.
"""
import math
import re
from dataclasses import dataclass

from chartbot.config import config
from chartbot.schema import PrepStep

# --- geometry (pixels) -------------------------------------------------------------------------------------------------
MARGIN = {"l": 20, "r": 20, "t": 90, "b": 30}
RING_FRACTION = 0.30      # outer radius as a share of the chart height: leaves room above and below for fanned-out labels
ELBOW = 14                # leader lines run radially this far past the ring before bending toward the label
COLUMN_OFFSET = 46        # label column's leader end, measured from the ring's edge
TEXT_OFFSET = 6           # gap between the end of the leader line and the label text
LABEL_FONT = 13
LABEL_GAP = 24            # minimum vertical distance between two labels in the same column
LABEL_MAX_CHARS = 26


def ring_radius() -> int:
    return round(config.CHART_HEIGHT * RING_FRACTION)


def plot_height() -> int:
    return config.CHART_HEIGHT - MARGIN["t"] - MARGIN["b"]


def label_bound() -> float:
    """Labels stay inside the plot area, one line-height short of its top and bottom edge."""
    return plot_height() / 2 - LABEL_FONT


# --- number and text formatting ----------------------------------------------------------------------------------------
def _is_whole(x: float) -> bool:
    return abs(x - round(x)) <= 1e-9 * max(1.0, abs(x))


def _trim(text: str) -> str:
    return text.rstrip("0").rstrip(".") if "." in text else text


def format_total(x: float) -> str:
    """Short enough for the hole: thousands separators below a million, 1.2M / 4.5B / 3.4T above, up to two decimals for
    fractions, two significant digits for tiny values."""
    x = float(x)
    if not math.isfinite(x):
        return "–"
    sign, a = ("-" if x < 0 else ""), abs(x)
    if a == 0:
        return "0"
    if a < 0.01:
        mantissa, _, exponent = f"{a:.2g}".partition("e")
        return sign + (f"{float(mantissa):g}e{int(exponent)}" if exponent else mantissa)
    if round(a, 2) < 1e6:
        return sign + (f"{round(a):,}" if _is_whole(a) else _trim(f"{a:,.2f}"))
    for unit, suffix in ((1e6, "M"), (1e9, "B"), (1e12, "T")):
        value = round(a / unit, 2)
        if value < 1000 or suffix == "T":
            return sign + (f"{value:,.0f}" if suffix == "T" and value >= 1000 else _trim(f"{value:.2f}")) + suffix
    raise AssertionError("unreachable")


def format_full(x: float) -> str:
    return f"{x:,.12g}"


def format_percent(percent: float) -> str:
    return "<0.1%" if percent < 0.1 else f"{percent:.1f}%"


def shorten(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: max(limit - 1, 1)].rstrip() + "…"


# --- slices ------------------------------------------------------------------------------------------------------------
def mid_angles(values: list[float]) -> list[float]:
    """Each slice's middle, in radians clockwise from 12 o'clock."""
    total = float(sum(values))
    angles, running = [], 0.0
    for v in values:
        angles.append(2 * math.pi * (running + v / 2) / total)
        running += v
    return angles


def spread(desired: list[float], gap: float, bound: float) -> list[float]:
    """Vertical label positions, in the input order, as close as possible to `desired` but at least `gap` apart and within
    +-bound. `desired` must already be ordered top to bottom (non-increasing); the result keeps that order."""
    n = len(desired)
    y = [min(max(v, -bound), bound) for v in desired]
    for _ in range(2000):
        moved = False
        for k in range(n - 1):
            over = gap - (y[k] - y[k + 1])
            if over > 1e-9:
                y[k] += over / 2
                y[k + 1] -= over / 2
                moved = True
        y = [min(max(v, -bound), bound) for v in y]
        if not moved:
            break
    for k in range(1, n):                   # exact guarantee after the relaxation: push down ...
        y[k] = min(y[k], y[k - 1] - gap)
    if n and y[-1] < -bound:                # ... and, if that ran off the bottom, back up from the bottom
        y[-1] = -bound
        for k in range(n - 2, -1, -1):
            y[k] = max(y[k], y[k + 1] + gap)
    return y


@dataclass
class LabelSlot:
    side: int                        # +1 right column, -1 left column
    edge: tuple[float, float]        # where the leader line meets the ring
    elbow: tuple[float, float]       # end of the radial stub
    end: tuple[float, float]         # end of the leader line, beside the label
    anchor: tuple[float, float]      # where the label text starts


def place_labels(values: list[float], radius: float | None = None, gap: float = LABEL_GAP) -> list[LabelSlot]:
    """A leader line and a text position for every slice. Slices on the right half of the ring label to the right, the rest to
    the left; each column is sorted by the slice's height and fanned out so thin neighbouring slices never share a line."""
    radius = radius if radius is not None else ring_radius()
    angles = mid_angles(values)
    sides = [1 if math.sin(a) >= 0 else -1 for a in angles]
    slots: list[LabelSlot | None] = [None] * len(values)
    for side in (1, -1):
        members = sorted((i for i, s in enumerate(sides) if s == side), key=lambda i: -math.cos(angles[i]))
        heights = spread([(radius + ELBOW) * math.cos(angles[i]) for i in members], gap, label_bound())
        for i, y in zip(members, heights):
            sx, cy = math.sin(angles[i]), math.cos(angles[i])
            slots[i] = LabelSlot(
                side=side,
                edge=((radius - 1) * sx, (radius - 1) * cy),
                elbow=((radius + ELBOW) * sx, (radius + ELBOW) * cy),
                end=(side * (radius + COLUMN_OFFSET), y),
                anchor=(side * (radius + COLUMN_OFFSET + TEXT_OFFSET), y),
            )
    return slots  # type: ignore[return-value]


# --- the total in the hole ---------------------------------------------------------------------------------------------
TOTAL_CHAR = 0.62     # width of a bold digit, as a share of the font size (a conservative estimate)
CAPTION_CHAR = 0.56
MIN_TOTAL_SIZE, MIN_CAPTION_SIZE = 9, 9
MIN_HOLE = 0.3        # below this the hole is too small for text


@dataclass
class CentreText:
    total: str
    caption: str
    total_size: int
    caption_size: int
    total_y: float
    caption_y: float

    @property
    def widest(self) -> float:
        """Estimated width in pixels of the wider of the two lines."""
        return max(len(self.total) * self.total_size * TOTAL_CHAR, len(self.caption) * self.caption_size * CAPTION_CHAR)


def centre_text(total: str, caption: str, hole_diameter: float) -> CentreText:
    """Two lines that fit the hole whatever its size: the font scales with the hole's diameter, shrinks for long numbers, and the
    caption is cut with an ellipsis rather than allowed to touch the ring."""
    d = float(hole_diameter)
    total_size = max(MIN_TOTAL_SIZE, int(min(0.22 * d, 0.76 * d / (TOTAL_CHAR * max(len(total), 1)))))
    caption_size = max(MIN_CAPTION_SIZE, min(18, int(0.075 * d)))
    room = int(0.70 * d / (CAPTION_CHAR * caption_size))
    caption = shorten(caption.strip(), max(room, 2))
    top, bottom = 1.1 * total_size, 1.25 * caption_size
    block = top + 4 + bottom
    return CentreText(total, caption, total_size, caption_size, block / 2 - top / 2, -block / 2 + bottom / 2)


# --- is a total meaningful? --------------------------------------------------------------------------------------------
ADDITIVE_FUNCS = {"sum", "count"}
NON_ADDITIVE_WORDS = {
    "mean", "avg", "average", "median", "rate", "ratio", "percent", "percentage", "pct", "share", "proportion", "per",
    "min", "max", "minimum", "maximum", "std", "stdev", "density", "growth",
}
ADDITIVE_WORDS = {
    "count", "total", "sum", "number", "num", "qty", "quantity", "amount", "revenue", "sales", "volume", "units",
    "population", "cases", "votes", "visits", "launches", "rows",
}


def _words(name: str) -> set[str]:
    spaced = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", str(name))
    return set(re.findall(r"[a-z]+", spaced.lower()))


def _produced_by(prep: list[PrepStep], column: str) -> str | None:
    """The aggregation that made `column` ("sum", "mean", ...), or None when no data step did."""
    for step in reversed(prep):
        if step.op != "group_by":
            continue
        if not step.agg:
            if column == "count":
                return "count"
            continue
        for a in step.agg:
            if (a.as_name or a.column) == column:
                return a.func
    return None


def values_are_additive(prep: list[PrepStep], column: str, label: str | None = None, transformed: bool = False) -> bool:
    """Whether summing the slices says something true.

    1. A group_by that produced the column decides: sum and count add up; mean, median, min, max and nunique do not.
    2. Otherwise the column is raw data, which adds up, unless its name says it is a rate, ratio, average and so on.
    3. If a model-written transform may have produced it (its steps are invisible here), the conservative default applies: no
       total, unless the name positively says it is a count or a sum.
    """
    func = _produced_by(prep, column)
    if func is not None:
        return func in ADDITIVE_FUNCS
    words = _words(column) | (_words(label) if label else set())
    if words & NON_ADDITIVE_WORDS:
        return False
    return bool(words & ADDITIVE_WORDS) if transformed else True

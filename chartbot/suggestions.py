"""Suggestions are validated against the profile, so a click can never lead to another decline."""
import re

from chartbot.config import config
from chartbot.profiler import column_names
from chartbot.schema import Suggestion

UNSUPPORTED_WORDS = re.compile(
    r"\b(forecast|predict|cluster|anomal|candlestick|waterfall|subplot|dashboard|clean|impute|why)\b", re.I
)
GEO_WORDS = re.compile(r"\b(map|choropleth|geographic|geo)\b", re.I)
TIME_WORDS = re.compile(r"\b(over time|trend|timeline|monthly|yearly|weekly|daily|by (month|year|week|day|quarter))\b", re.I)
MAX_LABEL = 60
MAX_PROMPT = 200


def _columns_mentioned(text: str, columns: list[str]) -> list[str]:
    lowered = text.lower()
    return [c for c in columns if re.search(r"(?<![a-z0-9_])" + re.escape(c.lower()) + r"(?![a-z0-9_])", lowered)]


def _kind(prompt: str) -> str:
    for key in ("map", "scatter", "histogram", "pie", "line", "box", "bar", "heatmap", "treemap", "sankey"):
        if key in prompt.lower():
            return key
    return "other"


def is_valid(suggestion: Suggestion, profile: dict) -> bool:
    columns = column_names(profile)
    label, prompt = suggestion.label.strip(), suggestion.prompt.strip()
    if not label or not prompt or len(label) > MAX_LABEL or len(prompt) > MAX_PROMPT:
        return False
    if UNSUPPORTED_WORDS.search(prompt):
        return False
    if not _columns_mentioned(prompt, columns):
        return False
    if GEO_WORDS.search(prompt) and not (profile.get("geo_columns")):
        return False
    if TIME_WORDS.search(prompt) and not profile.get("date_columns"):
        return False
    return True


def fallback_suggestions(profile: dict) -> list[Suggestion]:
    """Profile-derived suggestions: geographic, time, then low-cardinality categories, then distributions."""
    cols = profile["columns"]
    numeric = [c for c in cols if c["kind"] == "numeric" and not c.get("geo")]
    categories = [c for c in cols if c["kind"] in ("text", "boolean") and 1 < c["unique"] <= config.PROFILE_LOW_CARDINALITY and not c.get("geo")]
    dates = [c for c in cols if c.get("is_date")]
    geo = [c for c in cols if c.get("geo") in ("us_state", "country")]
    out: list[Suggestion] = []
    if geo and numeric:
        place = "state" if geo[0]["geo"] == "us_state" else "country"
        out.append(Suggestion(label=f"Map of {numeric[0]['name']} by {place}", prompt=f"Map of total {numeric[0]['name']} by {geo[0]['name']}"))
    if dates and numeric:
        out.append(Suggestion(label=f"{numeric[0]['name']} over time", prompt=f"Line chart of total {numeric[0]['name']} over time using {dates[0]['name']}"))
    if categories and numeric:
        out.append(Suggestion(label=f"{numeric[0]['name']} by {categories[0]['name']}", prompt=f"Bar chart of total {numeric[0]['name']} by {categories[0]['name']}"))
    if numeric:
        out.append(Suggestion(label=f"Distribution of {numeric[0]['name']}", prompt=f"Histogram of {numeric[0]['name']}"))
    if len(numeric) >= 2:
        out.append(Suggestion(label=f"{numeric[0]['name']} vs {numeric[1]['name']}", prompt=f"Scatter plot of {numeric[0]['name']} against {numeric[1]['name']}"))
    if categories and not numeric:
        out.append(Suggestion(label=f"Count by {categories[0]['name']}", prompt=f"Bar chart of the number of rows by {categories[0]['name']}"))
    return out


def finalise(model_suggestions: list[Suggestion], profile: dict) -> list[Suggestion]:
    """Keep valid, diverse model suggestions (max 3), then top up from profile-derived fallbacks."""
    chosen: list[Suggestion] = []
    seen_prompts: set[str] = set()
    seen_kinds: set[str] = set()
    for pool, require_diverse in ((model_suggestions, True), (fallback_suggestions(profile), True), (model_suggestions, False)):
        for s in pool:
            if len(chosen) >= config.MAX_SUGGESTIONS:
                return chosen
            key = s.prompt.strip().lower()
            if key in seen_prompts or not is_valid(s, profile):
                continue
            kind = _kind(s.prompt)
            if require_diverse and kind in seen_kinds and kind != "other":
                continue
            chosen.append(Suggestion(label=s.label.strip(), prompt=s.prompt.strip()))
            seen_prompts.add(key)
            seen_kinds.add(kind)
    return chosen

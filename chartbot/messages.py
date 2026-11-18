"""Decline and error messages. Wording lives in code, never in model output (except the short `detail`)."""

DECLINE_TEMPLATES = {
    "off_topic": "ChaRtBot can only chart the data in your file. Ask for a chart of your dataset and I'll build it.",
    "unsupported_chart": "That chart type isn't supported yet.",
    "unsupported_capability": "ChaRtBot makes one chart per request. It doesn't hand back cleaned data, forecast, cluster or explain why. You can change this chart in the spec editor, or ask for each chart separately.",
    "data_cannot_support": "Your data can't support that chart.",
    "underspecified": "That request is too open-ended to pick a chart. Name the columns or the comparison you care about.",
    "ambiguous_column": "More than one column could match your request, so I can't tell which you meant.",
    "needs_external_data": "That needs data that isn't in your file.",
    "empty_result": "Nothing was left to plot after applying your request.",
}
# `detail` from the model is shown for these only. For off_topic it is never shown, so injected text cannot surface.
DETAIL_REASONS = {
    "unsupported_chart", "data_cannot_support", "underspecified", "ambiguous_column",
    "needs_external_data", "empty_result", "unsupported_capability",
}
MAX_DETAIL_CHARS = 240

ERROR_MESSAGE = "Something went wrong while building your chart. Please try again."
RATE_LIMIT_MESSAGE = "Rate limit exceeded. Please wait a moment and try again."
TIMEOUT_MESSAGE = "The request timed out. Please try again."
SERVICE_MESSAGE = "We're having trouble generating your visualisation."


def decline_message(reason: str, detail: str | None = None) -> str:
    base = DECLINE_TEMPLATES.get(reason, DECLINE_TEMPLATES["underspecified"])
    if detail and reason in DETAIL_REASONS:
        detail = " ".join(detail.split())[:MAX_DETAIL_CHARS]
        return f"{base} {detail}"
    return base

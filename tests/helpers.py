"""Test helpers: build the model's wire format from the rich types."""
from chartbot.schema import (
    ChartSpec, ModelResponse, STEP_SEPARATOR, WireDecline, WirePlot, WireResponse, WireSpec,
)


def _pairs(name, value) -> list[str]:
    if isinstance(value, list):
        return [f"{name}={v}" for v in value]
    if isinstance(value, bool):
        return [f"{name}={'true' if value else 'false'}"]
    return [f"{name}={str(value).replace(STEP_SEPARATOR, chr(92) + STEP_SEPARATOR)}"]


def prep_to_wire(step) -> str:
    data = step.model_dump(exclude_none=True)
    op = data.pop("op")
    aggs = data.pop("agg", [])
    fields = [pair for name, value in data.items() for pair in _pairs(name, value)]
    for agg in aggs:
        fields.append(f"agg={agg['func']}({agg['column']})" + (f" as {agg['as_name']}" if agg.get("as_name") else ""))
    return f"{STEP_SEPARATOR} ".join([op, *fields])


def spec_to_wire(spec: ChartSpec) -> WireSpec:
    return WireSpec(
        chart_type=spec.chart_type,
        title=spec.title,
        args=[pair for name, value in spec.clean_args().items() for pair in _pairs(name, value)],
        prep=[prep_to_wire(step) for step in spec.prep] or None,
        labels=[f"{role}={text}" for role, text in spec.label_dict().items()] or None,
        colors=spec.colors or None,
    )


def to_wire(response: ModelResponse) -> WireResponse:
    if response.outcome == "decline":
        return WireResponse(result=WireDecline(
            outcome="decline", reason=response.reason or "underspecified", detail=response.detail or "",
            suggestions=response.suggestions,
        ))
    return WireResponse(result=WirePlot(
        outcome=response.outcome,
        spec=spec_to_wire(response.spec) if response.spec else None,
        headline=response.headline or None,
        adjustments=response.adjustments or None,
        needs_transform=True if response.needs_transform else None,
        transform_description=response.transform_description or None,
    ))

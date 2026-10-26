"""Test helpers: build the model's wire format from the rich types."""
from chartbot.schema import (
    Args, ChartSpec, ModelResponse, WireAgg, WireItem, WireLabel, WirePrep, WirePrepParam, WireResponse, WireSpec,
)


def _item(model, name, value, cls):
    if isinstance(value, list):
        return cls(name=name, value="", values=[str(v) for v in value])
    if isinstance(value, bool):
        return cls(name=name, value="true" if value else "false", values=[])
    return cls(name=name, value=str(value), values=[])


def spec_to_wire(spec: ChartSpec) -> WireSpec:
    prep = []
    for step in spec.prep:
        data = step.model_dump(exclude_none=True)
        agg = [WireAgg(column=a["column"], func=a["func"], as_name=a.get("as_name") or "") for a in data.pop("agg", [])]
        op = data.pop("op")
        prep.append(WirePrep(op=op, params=[_item(None, k, v, WirePrepParam) for k, v in data.items()], agg=agg))
    return WireSpec(
        chart_type=spec.chart_type,
        title=spec.title,
        args=[_item(Args, k, v, WireItem) for k, v in spec.clean_args().items()],
        labels=[WireLabel(role=k, text=v) for k, v in spec.label_dict().items()],
        colors=spec.colors or [],
        prep=prep,
    )


def to_wire(response: ModelResponse) -> WireResponse:
    return WireResponse(
        outcome=response.outcome,
        headline=response.headline or "",
        adjustments=response.adjustments,
        needs_transform=response.needs_transform,
        transform_description=response.transform_description or "",
        spec=spec_to_wire(response.spec) if response.spec else None,
        reason=response.reason or "none",
        detail=response.detail or "",
        suggestions=response.suggestions,
    )

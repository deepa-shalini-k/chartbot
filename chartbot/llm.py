"""Anthropic calls. One structured call decides the outcome; a second writes a transform only when needed."""
import logging
import os
from typing import Optional

import anthropic
from dotenv import load_dotenv
from pydantic import BaseModel, ConfigDict

from chartbot import messages, prompts
from chartbot import tracing
from chartbot.tracing import enabled as tracing_enabled, traced
from chartbot.config import config
from chartbot.errors import ChartbotError
from chartbot.schema import ChartSpec, ModelResponse, ResponseViolation, WireResponse, response_from_wire

logger = logging.getLogger(__name__)

FALLBACK_BETA = "server-side-fallback-2026-07-01"


class TransformCode(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str
    output_columns: list[str]


_client: Optional[anthropic.Anthropic] = None


def get_client() -> anthropic.Anthropic:
    global _client
    if _client is None:
        load_dotenv()
        key = os.getenv("API_KEY") or os.getenv("ANTHROPIC_API_KEY")
        if not key or key == "your_claude_api_key_here":
            raise ChartbotError(messages.SERVICE_MESSAGE, code="not_configured")
        _client = anthropic.Anthropic(api_key=key, timeout=60.0, max_retries=2)
    return _client


def friendly_error(error: Exception) -> ChartbotError:
    """Map Claude API errors to user-facing messages."""
    if isinstance(error, ChartbotError):
        return error
    if isinstance(error, anthropic.RateLimitError):
        return ChartbotError(messages.RATE_LIMIT_MESSAGE, code="rate_limit")
    if isinstance(error, (anthropic.AuthenticationError, anthropic.PermissionDeniedError)):
        return ChartbotError(messages.SERVICE_MESSAGE, code="auth")
    if isinstance(error, anthropic.APITimeoutError):
        return ChartbotError(messages.TIMEOUT_MESSAGE, code="timeout")
    logger.error("Model call failed: %s: %s", type(error).__name__, error)
    return ChartbotError(messages.ERROR_MESSAGE, code="model_error")


USAGE_FIELDS = ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens", "output_tokens")


class LLM:
    def __init__(self, client=None):
        self._client = client
        self.usage = {name: 0 for name in USAGE_FIELDS}  # token totals over every call made through this instance

    @property
    def client(self):
        return self._client or get_client()

    def _parse(self, model: str, system: list[dict], user: str, output: type[BaseModel], max_tokens: int, span=None,
               profile_text: Optional[str] = None):
        """The API call. `span` (the caller's trace span) receives the request, raw response, parsed output and token counts.
        `profile_text` is the dataset profile as it appears in the prompt; the span refers to it instead of repeating it."""
        kwargs = dict(
            model=model,
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": user}],
            output_format=output,
            output_config={"effort": "low"},
            thinking={"type": "between_tools"} if model == config.MODEL_MAIN else {"type": "adaptive"},
        )
        if config.USE_FALLBACKS:
            kwargs.update(betas=[FALLBACK_BETA], fallbacks="default")
        if span is not None:
            span.set(model=model, system=_system_refs(system), user=_without(user, profile_text), max_tokens=max_tokens, output_schema=output.__name__,
                     thinking=kwargs["thinking"], output_config=kwargs["output_config"])
        try:
            response = self.client.beta.messages.parse(**kwargs)
        except Exception as error:
            raise friendly_error(error) from error
        usage = getattr(response, "usage", None)
        if span is not None:
            _record_response(span, response, usage)
        if usage is not None:
            for name in USAGE_FIELDS:
                count = getattr(usage, name, None)
                if isinstance(count, int):
                    self.usage[name] += count
            logger.info(
                "model=%s input=%s cache_read=%s cache_write=%s output=%s",
                model, getattr(usage, "input_tokens", None), getattr(usage, "cache_read_input_tokens", None),
                getattr(usage, "cache_creation_input_tokens", None), getattr(usage, "output_tokens", None),
            )
        if getattr(response, "stop_reason", None) == "refusal":
            raise ChartbotError(messages.ERROR_MESSAGE, code="refusal")
        parsed = getattr(response, "parsed_output", None)
        if parsed is None:
            raise ChartbotError(messages.ERROR_MESSAGE, code="unparseable")
        return parsed

    def repair(self, user_prompt: str, profile: dict, problem: str) -> ModelResponse:
        """Ask again after the app rejected the spec (a column no step makes, a step out of order). One extra call, only on that path."""
        return self.classify(user_prompt, profile, note=problem)

    def classify(self, user_prompt: str, profile: dict, note: Optional[str] = None) -> ModelResponse:
        """One structured call: plot, plot_adjusted or decline. Static system prompt and the profile are cached.
        `note` is what the app found wrong with an earlier spec for this request (see repair)."""
        system = [
            {"type": "text", "text": prompts.system_prompt(), "cache_control": {"type": "ephemeral", "ttl": "1h"}},
            {"type": "text", "text": prompts.profile_block(profile), "cache_control": {"type": "ephemeral"}},
        ]
        base = prompts.request_block(user_prompt) + (prompts.REPAIR_NOTE.format(problem=note) if note else "")
        user = base
        for attempt in (1, 2):
            with traced("sonnet_call", purpose="classify", attempt=attempt) as span:
                wire = self._parse(config.MODEL_MAIN, system, user, WireResponse,
                                   config.MAX_OUTPUT_TOKENS, span=span)  # the profile is a system block, which _system_refs spots
                try:
                    response = check_response(response_from_wire(wire))
                except (ValueError, TypeError) as error:  # unreadable name=value text, a bad value, or a broken rule
                    violation = str(error) if isinstance(error, ResponseViolation) else f"the spec could not be read: {error}"
                    violation = " ".join(violation.split())[:300]
                    logger.warning("Rejected model response (attempt %s): %s", attempt, violation)
                    span.set(violation=violation)
                    span.outcome = "invalid_response"
                    user = base + prompts.RETRY_NOTE.format(violation=violation, hint=prompts.violation_hint(violation))
                    continue
                span.set(converted=response)
                return response
        raise ChartbotError(messages.ERROR_MESSAGE, code="invalid_response")

    def write_transform(self, user_prompt: str, profile: dict, description: str, spec: ChartSpec) -> TransformCode:
        profile_text = prompts.profile_block(profile)
        task = prompts.TRANSFORM_TASK.format(
            profile=profile_text, request=prompts.request_block(user_prompt),
            description=description, chart_type=spec.chart_type,
        )
        system = [{"type": "text", "text": prompts.TRANSFORM_SYSTEM, "cache_control": {"type": "ephemeral", "ttl": "1h"}}]
        with traced("sonnet_call", purpose="write_transform") as span:
            return self._parse(config.MODEL_MAIN, system, task, TransformCode, config.TRANSFORM_MAX_TOKENS, span=span,
                               profile_text=profile_text)

    def rewrite_transform(self, user_prompt: str, profile: dict, description: str, code: str, error: str) -> TransformCode:
        profile_text = prompts.profile_block(profile)
        task = prompts.TRANSFORM_RETRY.format(
            profile=profile_text, request=prompts.request_block(user_prompt),
            description=description, code=code, error=error[:1500],
        )
        system = [{"type": "text", "text": prompts.TRANSFORM_SYSTEM, "cache_control": {"type": "ephemeral", "ttl": "1h"}}]
        with traced("opus_retry", purpose="rewrite_transform") as span:
            return self._parse(config.MODEL_RETRY, system, task, TransformCode, config.TRANSFORM_MAX_TOKENS, span=span,
                               profile_text=profile_text)


PROFILE_MARK = "<dataset_profile>"


def _system_refs(system: list[dict]) -> list[dict]:
    """System blocks for the trace: a hash and length for each prompt (full text stored once under prompts/), and for the
    dataset profile a reference to the request, whose profile span holds it."""
    refs = []
    for block in system:
        text = block.get("text", "")
        ref = {"profile_ref": tracing.profile_ref(), "length": len(text)} if text.startswith(PROFILE_MARK) else tracing.prompt_ref(text)
        refs.append({"type": block.get("type"), **ref, **({"cache_control": block["cache_control"]} if "cache_control" in block else {})})
    return refs


def _without(user: str, profile_text: Optional[str]) -> str:
    return user.replace(profile_text, f"[dataset profile omitted: see the profile span of request {tracing.profile_ref()}]") if profile_text else user


def _record_response(span, response, usage) -> None:
    """Raw and parsed response, stop reason and token counts. Never raises: tracing must not change the call's result."""
    if not tracing_enabled():
        return
    counts = {name: getattr(usage, name, None) for name in
              ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")} if usage else {}
    try:
        raw = response.model_dump(mode="json") if hasattr(response, "model_dump") else repr(response)
    except Exception:
        raw = repr(response)
    if isinstance(raw, dict):
        raw.pop("parsed_output", None)  # recorded once, below
    span.set(
        raw_response=raw, parsed_output=getattr(response, "parsed_output", None), stop_reason=getattr(response, "stop_reason", None),
        tokens=counts, cache_hit=bool(counts.get("cache_read_input_tokens")),
    )


# Reasons whose decline may come without suggestions (the app tops them up from the profile anyway)
NO_SUGGESTION_REASONS = {"off_topic"}


def check_response(response: ModelResponse) -> ModelResponse:
    """Enforce the rules the JSON schema cannot express. Raises ResponseViolation, naming the rule, on a break."""
    if response.outcome in ("plot", "plot_adjusted"):
        if response.spec is None:
            raise ResponseViolation("a plot needs a spec")
        if response.outcome == "plot_adjusted" and not response.adjustments:
            raise ResponseViolation("plot_adjusted needs at least one entry in adjustments (use outcome plot if nothing was changed)")
        if response.needs_transform and not response.transform_description:
            raise ResponseViolation("needs_transform is true but transform_description is missing")
    else:
        if response.reason is None:
            raise ResponseViolation("a decline needs a valid reason code")
        if response.reason == "empty_result":  # only our code raises this
            response.reason = "underspecified"
        if not response.suggestions and response.reason not in NO_SUGGESTION_REASONS:
            raise ResponseViolation(f"a decline with reason {response.reason} needs at least one suggestion")
    return response

"""Anthropic calls. One structured call decides the outcome; a second writes a transform only when needed."""
import logging
import os
from typing import Optional

import anthropic
from dotenv import load_dotenv
from pydantic import BaseModel, ConfigDict

from chartbot import messages, prompts
from chartbot.config import config
from chartbot.errors import ChartbotError
from chartbot.schema import ChartSpec, ModelResponse, WireResponse, response_from_wire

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


class LLM:
    def __init__(self, client=None):
        self._client = client

    @property
    def client(self):
        return self._client or get_client()

    def _parse(self, model: str, system: list[dict], user: str, output: type[BaseModel], max_tokens: int):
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
        try:
            response = self.client.beta.messages.parse(**kwargs)
        except Exception as error:
            raise friendly_error(error) from error
        usage = getattr(response, "usage", None)
        if usage is not None:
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

    def classify(self, user_prompt: str, profile: dict) -> ModelResponse:
        """One structured call: plot, plot_adjusted or decline. Static system prompt and the profile are cached."""
        system = [
            {"type": "text", "text": prompts.system_prompt(), "cache_control": {"type": "ephemeral", "ttl": "1h"}},
            {"type": "text", "text": prompts.profile_block(profile), "cache_control": {"type": "ephemeral"}},
        ]
        wire = self._parse(config.MODEL_MAIN, system, prompts.request_block(user_prompt), WireResponse, config.MAX_OUTPUT_TOKENS)
        try:
            response = response_from_wire(wire)
        except (ValueError, TypeError) as error:  # a bad argument name or value in the model's spec
            logger.warning("Could not convert model response: %s", error)
            raise ChartbotError(messages.ERROR_MESSAGE, code="unparseable") from error
        return check_response(response)

    def write_transform(self, user_prompt: str, profile: dict, description: str, spec: ChartSpec) -> TransformCode:
        task = prompts.TRANSFORM_TASK.format(
            profile=prompts.profile_block(profile), request=prompts.request_block(user_prompt),
            description=description, chart_type=spec.chart_type,
        )
        system = [{"type": "text", "text": prompts.TRANSFORM_SYSTEM, "cache_control": {"type": "ephemeral", "ttl": "1h"}}]
        return self._parse(config.MODEL_MAIN, system, task, TransformCode, config.TRANSFORM_MAX_TOKENS)

    def rewrite_transform(self, user_prompt: str, profile: dict, description: str, code: str, error: str) -> TransformCode:
        task = prompts.TRANSFORM_RETRY.format(
            profile=prompts.profile_block(profile), request=prompts.request_block(user_prompt),
            description=description, code=code, error=error[:1500],
        )
        system = [{"type": "text", "text": prompts.TRANSFORM_SYSTEM, "cache_control": {"type": "ephemeral", "ttl": "1h"}}]
        return self._parse(config.MODEL_RETRY, system, task, TransformCode, config.TRANSFORM_MAX_TOKENS)


def check_response(response: ModelResponse) -> ModelResponse:
    """Enforce the envelope's own rules, which the JSON schema cannot express."""
    if response.outcome in ("plot", "plot_adjusted"):
        if response.spec is None:
            raise ChartbotError(messages.ERROR_MESSAGE, code="unparseable")
        if response.outcome == "plot_adjusted" and not response.adjustments:
            response.outcome = "plot"
        if response.needs_transform and not response.transform_description:
            raise ChartbotError(messages.ERROR_MESSAGE, code="unparseable")
    else:
        if response.reason is None:
            response.reason = "underspecified"
        if response.reason == "empty_result":  # only our code raises this
            response.reason = "underspecified"
    return response

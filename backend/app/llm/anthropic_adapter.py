"""Anthropic adapter over the official SDK."""

import json
from typing import Any

import anthropic

from app.llm.provider import (
    ChatTurn,
    PermanentLLMError,
    RetryableLLMError,
    StructuredResult,
    Usage,
)


def _map_errors(e: Exception) -> Exception:
    if isinstance(e, anthropic.AuthenticationError):
        return PermanentLLMError("the API key was rejected")
    if isinstance(e, anthropic.PermissionDeniedError):
        return PermanentLLMError("the API key lacks permission for this model")
    if isinstance(e, anthropic.NotFoundError):
        return PermanentLLMError("the model was not found")
    if isinstance(e, anthropic.RateLimitError):
        return RetryableLLMError("rate limited")
    if isinstance(e, anthropic.BadRequestError):
        msg = str(getattr(e, "message", e))
        if "credit" in msg.lower() or "billing" in msg.lower():
            return PermanentLLMError("billing problem: " + msg[:200])
        return PermanentLLMError("request rejected: " + msg[:200])
    if isinstance(e, anthropic.APIStatusError):
        if e.status_code >= 500:
            return RetryableLLMError(f"provider error {e.status_code}")
        return PermanentLLMError(f"provider error {e.status_code}")
    if isinstance(e, anthropic.APIConnectionError):  # includes timeouts
        return RetryableLLMError("could not reach the provider")
    return e


class AnthropicProvider:
    name = "anthropic"

    def __init__(self, api_key: str | None) -> None:
        # max_retries: the SDK already retries 429/5xx with backoff.
        self.client = anthropic.Anthropic(api_key=api_key, max_retries=2, timeout=120)

    def structured(
        self, *, model: str, system: str, user: str, schema: dict[str, Any], max_tokens: int
    ) -> StructuredResult:
        try:
            resp = self.client.messages.create(
                model=model,
                max_tokens=max_tokens,
                # The instructions + tag list form a stable prefix, cached across batches.
                system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
                messages=[{"role": "user", "content": user}],
                output_config={
                    "effort": "low",
                    "format": {"type": "json_schema", "schema": schema},
                },
            )
        except Exception as e:
            raise _map_errors(e) from e
        usage = Usage(resp.usage.input_tokens, resp.usage.output_tokens)
        if resp.stop_reason == "refusal":
            raise RetryableLLMError("the model declined this batch")
        if resp.stop_reason == "max_tokens":
            raise RetryableLLMError("response was cut off")
        text = "".join(b.text for b in resp.content if b.type == "text")
        try:
            return StructuredResult(json.loads(text), usage)
        except json.JSONDecodeError as e:
            raise RetryableLLMError("invalid JSON from the model") from e

    def chat(
        self,
        *,
        model: str,
        system: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        max_tokens: int,
    ) -> ChatTurn:
        try:
            resp = self.client.messages.create(  # type: ignore[call-overload]
                model=model,
                max_tokens=max_tokens,
                system=system,
                messages=messages,  # type: ignore[arg-type]
                tools=tools,  # type: ignore[arg-type]
                output_config={"effort": "low"},
            )
        except Exception as e:
            raise _map_errors(e) from e
        calls = [
            {"id": b.id, "name": b.name, "input": b.input}
            for b in resp.content
            if b.type == "tool_use"
        ]
        text = "".join(b.text for b in resp.content if b.type == "text")
        return ChatTurn(
            content=list(resp.content),
            text=text,
            tool_calls=calls,
            stop_reason=resp.stop_reason or "",
            usage=Usage(resp.usage.input_tokens, resp.usage.output_tokens),
        )

    def count_tokens(self, *, model: str, system: str, user: str) -> int:
        try:
            r = self.client.messages.count_tokens(
                model=model, system=system, messages=[{"role": "user", "content": user}]
            )
            return int(r.input_tokens)
        except Exception:
            return (len(system) + len(user)) // 3  # rough fallback; the estimate is a guard

    def health(self, *, model: str) -> None:
        try:
            self.client.models.retrieve(model)
        except Exception as e:
            raise _map_errors(e) from e

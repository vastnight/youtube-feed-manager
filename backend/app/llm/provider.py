"""Our own small provider interface (plan §6): classify, chat, health. No LiteLLM."""

from dataclasses import dataclass, field
from typing import Any, Protocol


class LLMError(Exception):
    pass


class RetryableLLMError(LLMError):
    """Timeouts, 429, 5xx: the work stays queued and is retried with backoff."""


class PermanentLLMError(LLMError):
    """Bad key, unknown model, billing: AI pauses until the user fixes the setting."""


class AIUnavailable(LLMError):
    """AI is off, paused, or over budget; callers fall back to working without it."""


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0


@dataclass
class StructuredResult:
    data: dict[str, Any]
    usage: Usage


@dataclass
class ChatTurn:
    """One model response in a tool loop."""

    content: list[Any]  # provider content blocks, passed back unchanged
    text: str
    tool_calls: list[dict[str, Any]] = field(default_factory=list)  # {id, name, input}
    stop_reason: str = ""
    usage: Usage = field(default_factory=Usage)


class LLMProvider(Protocol):
    name: str

    def structured(
        self,
        *,
        model: str,
        system: str,
        user: str,
        schema: dict[str, Any],
        max_tokens: int,
    ) -> StructuredResult: ...

    def chat(
        self,
        *,
        model: str,
        system: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        max_tokens: int,
    ) -> ChatTurn: ...

    def count_tokens(self, *, model: str, system: str, user: str) -> int: ...

    def health(self, *, model: str) -> None: ...

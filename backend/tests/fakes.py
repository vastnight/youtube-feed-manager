from collections.abc import Callable
from typing import Any

from app.llm.provider import ChatTurn, StructuredResult, Usage


class FakeProvider:
    name = "fake"

    def __init__(self, respond: Callable[[str], dict[str, Any]] | None = None) -> None:
        self.respond = respond or (lambda user: {})
        self.calls: list[str] = []
        self.chat_script: list[ChatTurn] = []
        self.chat_calls: list[list[dict[str, Any]]] = []
        self.error: Exception | None = None

    def structured(
        self, *, model: str, system: str, user: str, schema: dict[str, Any], max_tokens: int
    ) -> StructuredResult:
        self.calls.append(user)
        if self.error:
            raise self.error
        return StructuredResult(self.respond(user), Usage(1000, 100))

    def chat(
        self,
        *,
        model: str,
        system: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        max_tokens: int,
    ) -> ChatTurn:
        self.chat_calls.append(list(messages))
        return self.chat_script.pop(0)

    def count_tokens(self, *, model: str, system: str, user: str) -> int:
        return (len(system) + len(user)) // 4

    def health(self, *, model: str) -> None:
        return None

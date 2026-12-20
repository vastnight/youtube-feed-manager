"""Local models through Ollama's HTTP API (https://ollama.com), used as a free fallback.

The rest of the app speaks Anthropic-style messages and content blocks; this adapter converts
them to Ollama's chat format and back, so the chat tool loop works unchanged.
"""

import json
import re
import uuid
from typing import Any

import httpx

from app.llm.provider import (
    ChatTurn,
    PermanentLLMError,
    RetryableLLMError,
    StructuredResult,
    Usage,
)

_THINK = re.compile(r"<think>.*?</think>", re.DOTALL)


def _block(b: Any) -> dict[str, Any]:
    """SDK content blocks (pydantic models) or plain dicts, as dicts."""
    if isinstance(b, dict):
        return b
    dump = getattr(b, "model_dump", None)
    return dump() if callable(dump) else {"type": "text", "text": str(b)}


def to_ollama_messages(system: str, messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = [{"role": "system", "content": system}]
    names: dict[str, str] = {}  # tool_use id -> tool name, for tool results
    for m in messages:
        content = m["content"]
        if isinstance(content, str):
            out.append({"role": m["role"], "content": content})
            continue
        texts: list[str] = []
        calls: list[dict[str, Any]] = []
        for raw in content:
            b = _block(raw)
            kind = b.get("type")
            if kind == "text":
                texts.append(b.get("text", ""))
            elif kind == "tool_use":
                names[b["id"]] = b["name"]
                calls.append({"function": {"name": b["name"], "arguments": b.get("input") or {}}})
            elif kind == "tool_result":
                result = b.get("content", "")
                if not isinstance(result, str):
                    result = json.dumps(result, ensure_ascii=False, default=str)
                out.append(
                    {
                        "role": "tool",
                        "content": result,
                        "tool_name": names.get(b.get("tool_use_id", ""), ""),
                    }
                )
        if texts or calls:
            msg: dict[str, Any] = {"role": m["role"], "content": "\n".join(texts)}
            if calls:
                msg["tool_calls"] = calls
            out.append(msg)
    return out


def to_ollama_tools(tools: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "type": "function",
            "function": {
                "name": t["name"],
                "description": t.get("description", ""),
                "parameters": t.get("input_schema", {"type": "object", "properties": {}}),
            },
        }
        for t in tools
    ]


class OllamaProvider:
    name = "ollama"
    is_local = True

    def __init__(
        self,
        model: str,
        base_url: str = "http://127.0.0.1:11434",
        num_ctx: int = 8192,
        timeout: float = 600,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        # The callers pass their Claude model names; a local provider always uses its own.
        self.model = model
        self.num_ctx = num_ctx
        self.client = httpx.Client(base_url=base_url, timeout=timeout, transport=transport)
        self._think = True  # send think=false; dropped if the server or model rejects it

    # --- HTTP -------------------------------------------------------------------------

    def _post(self, body: dict[str, Any], *, think: bool = True) -> dict[str, Any]:
        body = {
            "model": self.model,
            "stream": False,
            **body,
            "options": {"num_ctx": self.num_ctx, **body.get("options", {})},
        }
        if not think and self._think:
            # Reasoning models (qwen3...) tag much faster without it. Tool calling, though,
            # needs it: without thinking, qwen3 writes its reasoning as the answer instead.
            body["think"] = False
        try:
            r = self.client.post("/api/chat", json=body)
            if r.status_code == 400 and "think" in body and "think" in r.text.lower():
                self._think = False
                body.pop("think")
                r = self.client.post("/api/chat", json=body)
        except httpx.TimeoutException as e:
            raise RetryableLLMError("the local model timed out") from e
        except httpx.HTTPError as e:
            raise RetryableLLMError("could not reach Ollama (is it running?)") from e
        if r.status_code == 404:
            raise PermanentLLMError(f"local model not found: run `ollama pull {self.model}`")
        if r.status_code >= 500:
            raise RetryableLLMError(f"Ollama error {r.status_code}: {r.text[:200]}")
        if r.status_code >= 400:
            raise PermanentLLMError(f"Ollama rejected the request: {r.text[:200]}")
        try:
            data: dict[str, Any] = r.json()
        except ValueError as e:
            raise RetryableLLMError("invalid response from Ollama") from e
        return data

    @staticmethod
    def _usage(data: dict[str, Any]) -> Usage:
        return Usage(int(data.get("prompt_eval_count") or 0), int(data.get("eval_count") or 0))

    # --- provider interface -----------------------------------------------------------

    def structured(
        self, *, model: str, system: str, user: str, schema: dict[str, Any], max_tokens: int
    ) -> StructuredResult:
        data = self._post(
            {
                "messages": [
                    {"role": "system", "content": system},
                    {
                        "role": "user",
                        "content": user
                        + "\n\nAnswer only with JSON that follows this schema:\n"
                        + json.dumps(schema),
                    },
                ],
                "format": schema,  # constrained decoding to the schema
                "options": {"temperature": 0, "num_predict": max_tokens},
            },
            think=False,
        )
        if data.get("done_reason") == "length":
            raise RetryableLLMError("response was cut off")
        text = _THINK.sub("", data.get("message", {}).get("content", "")).strip()
        try:
            return StructuredResult(json.loads(text), self._usage(data))
        except json.JSONDecodeError as e:
            raise RetryableLLMError("invalid JSON from the local model") from e

    def chat(
        self,
        *,
        model: str,
        system: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        max_tokens: int,
    ) -> ChatTurn:
        data = self._post(
            {
                "messages": to_ollama_messages(system, messages),
                "tools": to_ollama_tools(tools),
                "options": {"num_predict": max_tokens},
            }
        )
        msg = data.get("message", {})
        text = _THINK.sub("", msg.get("content") or "").strip()
        calls = []
        for c in msg.get("tool_calls") or []:
            fn = c.get("function", {})
            args = fn.get("arguments") or {}
            if isinstance(args, str):
                try:
                    args = json.loads(args)
                except json.JSONDecodeError:
                    args = {}
            calls.append(
                {"id": f"local_{uuid.uuid4().hex[:12]}", "name": fn.get("name", ""), "input": args}
            )
        # Anthropic-style blocks, so the chat loop can pass them back unchanged.
        content: list[Any] = [{"type": "text", "text": text}] if text else []
        content += [{"type": "tool_use", **c} for c in calls]
        if calls:
            stop = "tool_use"
        elif data.get("done_reason") == "length":
            stop = "max_tokens"
        else:
            stop = "end_turn"
        return ChatTurn(
            content=content, text=text, tool_calls=calls, stop_reason=stop, usage=self._usage(data)
        )

    def count_tokens(self, *, model: str, system: str, user: str) -> int:
        return (len(system) + len(user)) // 3  # only used for the budget guard; local is free

    def health(self, *, model: str) -> None:
        try:
            r = self.client.get("/api/tags")
            r.raise_for_status()
        except httpx.HTTPError as e:
            raise RetryableLLMError("could not reach Ollama (is it running?)") from e
        names = {m.get("name") for m in r.json().get("models", [])}
        if self.model not in names and f"{self.model}:latest" not in names:
            raise PermanentLLMError(f"local model not found: run `ollama pull {self.model}`")


class FallbackProvider:
    """Tries the primary provider; on any provider error, switches to the local model for the
    rest of this job or chat question (so a failing API is not hammered batch after batch)."""

    name = "fallback"

    def __init__(self, primary: Any, local: Any, on_primary_failure: Any) -> None:
        self.primary = primary
        self.local = local
        self.on_primary_failure = on_primary_failure  # feeds the circuit breaker
        self.is_local = False

    def force_local(self) -> None:
        self.is_local = True

    def _call(self, method: str, **kw: Any) -> Any:
        from app.llm.provider import LLMError

        if not self.is_local:
            try:
                return getattr(self.primary, method)(**kw)
            except LLMError as e:
                self.on_primary_failure(e)
                self.is_local = True
        return getattr(self.local, method)(**kw)

    def structured(self, **kw: Any) -> StructuredResult:
        result: StructuredResult = self._call("structured", **kw)
        return result

    def chat(self, **kw: Any) -> ChatTurn:
        result: ChatTurn = self._call("chat", **kw)
        return result

    def count_tokens(self, **kw: Any) -> int:
        p = self.local if self.is_local else self.primary
        return int(p.count_tokens(**kw))

    def health(self, **kw: Any) -> None:
        self._call("health", **kw)

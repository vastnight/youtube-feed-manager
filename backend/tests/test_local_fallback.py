import json
from typing import Any

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.llm import service as llm
from app.llm.models import LLMUsage
from app.llm.ollama_adapter import FallbackProvider, OllamaProvider, to_ollama_messages
from app.llm.provider import AIUnavailable, PermanentLLMError, RetryableLLMError, Usage
from app.settings.service import AppSettingsPatch, update_app_settings

from .fakes import FakeProvider


def ollama(handler: Any) -> OllamaProvider:
    return OllamaProvider("qwen3:4b", transport=httpx.MockTransport(handler))


def test_structured_sends_schema_and_parses() -> None:
    seen: dict[str, Any] = {}

    def handler(req: httpx.Request) -> httpx.Response:
        seen.update(json.loads(req.content))
        return httpx.Response(
            200,
            json={
                "message": {"content": '<think></think>{"ok": true}'},
                "done_reason": "stop",
                "prompt_eval_count": 120,
                "eval_count": 8,
            },
        )

    schema = {"type": "object", "properties": {"ok": {"type": "boolean"}}}
    res = ollama(handler).structured(
        model="claude-haiku-5-5", system="sys", user="u", schema=schema, max_tokens=100
    )
    assert res.data == {"ok": True}
    assert (res.usage.input_tokens, res.usage.output_tokens) == (120, 8)
    assert seen["model"] == "qwen3:4b" and seen["format"] == schema and seen["think"] is False


def test_think_dropped_when_rejected() -> None:
    bodies: list[dict[str, Any]] = []

    def handler(req: httpx.Request) -> httpx.Response:
        body = json.loads(req.content)
        bodies.append(body)
        if "think" in body:
            return httpx.Response(400, json={"error": '"gemma3" does not support thinking'})
        return httpx.Response(200, json={"message": {"content": "{}"}, "done_reason": "stop"})

    p = ollama(handler)
    p.structured(model="m", system="s", user="u", schema={}, max_tokens=10)
    p.structured(model="m", system="s", user="u", schema={}, max_tokens=10)
    assert ["think" in b for b in bodies] == [True, False, False]


def test_errors_map() -> None:
    def down(req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused")

    with pytest.raises(RetryableLLMError):
        ollama(down).structured(model="m", system="s", user="u", schema={}, max_tokens=10)
    with pytest.raises(PermanentLLMError, match="ollama pull"):
        ollama(lambda r: httpx.Response(404, json={"error": "model not found"})).structured(
            model="m", system="s", user="u", schema={}, max_tokens=10
        )
    with pytest.raises(PermanentLLMError, match="ollama pull"):
        ollama(lambda r: httpx.Response(200, json={"models": [{"name": "gemma3:4b"}]})).health(
            model="m"
        )


def test_chat_tool_calls_round_trip() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "message": {
                    "content": "",
                    "tool_calls": [{"function": {"name": "watch_history", "arguments": {}}}],
                },
                "done_reason": "stop",
            },
        )

    turn = ollama(handler).chat(
        model="m",
        system="s",
        messages=[{"role": "user", "content": "hi"}],
        tools=[{"name": "watch_history", "description": "d", "input_schema": {"type": "object"}}],
        max_tokens=100,
    )
    assert turn.stop_reason == "tool_use" and turn.tool_calls[0]["name"] == "watch_history"
    call_id = turn.tool_calls[0]["id"]
    msgs = to_ollama_messages(
        "sys",
        [
            {"role": "user", "content": "hi"},
            {"role": "assistant", "content": turn.content},
            {
                "role": "user",
                "content": [{"type": "tool_result", "tool_use_id": call_id, "content": "[]"}],
            },
        ],
    )
    assert msgs[2]["tool_calls"][0]["function"]["name"] == "watch_history"
    assert msgs[3] == {"role": "tool", "content": "[]", "tool_name": "watch_history"}


def test_fallback_switches_and_is_free(db: Session) -> None:
    update_app_settings(db, AppSettingsPatch(ai_enabled=True))
    primary = FakeProvider()
    primary.error = RetryableLLMError("down")
    local = ollama(
        lambda r: httpx.Response(200, json={"message": {"content": "{}"}, "done_reason": "stop"})
    )
    failures: list[Exception] = []
    p = FallbackProvider(primary, local, failures.append)
    p.structured(model="m", system="s", user="u", schema={}, max_tokens=10)
    p.structured(model="m", system="s", user="u", schema={}, max_tokens=10)
    assert len(primary.calls) == 1 and len(failures) == 1  # sticks to local afterwards
    assert llm.served_locally(p)

    llm.record(
        db,
        purpose="video_tags",
        model="claude-haiku-5-5",
        usage=Usage(10**6, 10**6),
        items=1,
        provider=p,
    )
    row = db.scalars(select(LLMUsage)).one()
    assert (row.provider, row.model, row.est_cost) == ("ollama", "qwen3:4b", 0.0)


def test_over_budget_goes_local(db: Session) -> None:
    update_app_settings(db, AppSettingsPatch(ai_enabled=True, daily_budget=0))
    with pytest.raises(AIUnavailable):
        llm.check_budget(db, 1.0, FakeProvider())
    p = FallbackProvider(FakeProvider(), ollama(lambda r: httpx.Response(500)), lambda e: None)
    llm.check_budget(db, 1.0, p)
    assert p.is_local


def test_get_provider_modes(db: Session) -> None:
    update_app_settings(db, AppSettingsPatch(ai_enabled=True, ai_provider="ollama"))
    assert isinstance(llm.get_provider(db), OllamaProvider)

    update_app_settings(db, AppSettingsPatch(ai_provider="anthropic", local_fallback=True))
    llm.set_provider_override(FakeProvider())
    try:
        assert isinstance(llm.get_provider(db), FallbackProvider)
        llm.on_failure(db, PermanentLLMError("bad key"))  # pauses the API
        assert isinstance(llm.get_provider(db), OllamaProvider)
        llm.on_failure(db, RetryableLLMError("ollama down"), llm.get_provider(db))
        assert llm.status(db)["kind"] == "permanent"  # local errors leave the breaker alone
    finally:
        llm.set_provider_override(None)

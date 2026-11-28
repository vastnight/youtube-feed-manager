from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.channels.models import Channel
from app.db import utcnow
from app.llm import service as llm
from app.llm.provider import ChatTurn, Usage
from app.settings.service import AppSettingsPatch, update_app_settings
from app.watch.models import WatchEvent

from .fakes import FakeProvider

CID = "UC" + "k" * 22


def test_chat_tool_loop(client: TestClient, db: Session) -> None:
    db.add(Channel(id=CID, title="Pan Fry"))
    db.add(
        WatchEvent(
            video_id="x0000000001",
            channel_id=CID,
            kind="watched",
            source="takeout",
            occurred_at=utcnow() - timedelta(days=200),
        )
    )
    db.commit()
    assert client.post("/api/chat", json={"message": "hi"}).status_code == 409  # AI off

    update_app_settings(db, AppSettingsPatch(ai_enabled=True))
    fake = FakeProvider()
    fake.chat_script = [
        ChatTurn(
            content=[{"type": "tool_use", "id": "t1", "name": "watch_history", "input": {}}],
            text="",
            stop_reason="tool_use",
            usage=Usage(500, 20),
            tool_calls=[
                {"id": "t1", "name": "watch_history", "input": {"start_date": None, "tag": None}}
            ],
        ),
        ChatTurn(
            content=[],
            text=f"[[channel:{CID}|Pan Fry]]",
            stop_reason="end_turn",
            usage=Usage(700, 30),
        ),
    ]
    llm.set_provider_override(fake)
    try:
        r = client.post("/api/chat", json={"message": "which channel did I watch most?"})
    finally:
        llm.set_provider_override(None)
    assert r.status_code == 200 and CID in r.json()["content"]
    tool_result = fake.chat_calls[1][-1]["content"][0]
    assert "Pan Fry" in tool_result["content"]
    assert [m["role"] for m in client.get("/api/chat").json()] == ["user", "assistant"]
    client.delete("/api/chat")
    assert client.get("/api/chat").json() == []

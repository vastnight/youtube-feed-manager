import re
from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.channels.models import Channel
from app.classification import videos as v_ai
from app.db import utcnow
from app.llm import service as llm
from app.settings.service import AppSettingsPatch, update_app_settings
from app.tags.models import Tag
from app.videos.models import Video

from .fakes import FakeProvider

CID = "UC" + "m" * 22


def respond(user: str) -> dict:
    ids = re.findall(r'"video_id": "([^"]{11})"', user)
    return {
        "videos": [
            {
                "video_id": i,
                "tags": [{"name": "Gardening", "confidence": 0.9}],
                "suggested_new_tags": [],
                "mood": "heavy" if i.endswith("1") else "light",
                "mood_confidence": 0.9 if i.endswith("1") else 0.5,
                "overall_confidence": 0.8,
            }
            for i in ids
        ]
    }


def test_video_tags_mood_cache_and_corrections(client: TestClient, db: Session) -> None:
    db.add_all([Tag(name="Gardening"), Channel(id=CID, title="Plots")])
    db.add_all(
        Video(
            id=f"gardenvid0{i}",
            channel_id=CID,
            title=f"t{i}",
            published_at=utcnow() - timedelta(hours=i),
        )
        for i in (1, 2)
    )
    db.commit()
    update_app_settings(db, AppSettingsPatch(ai_enabled=True, video_ai_enabled=True))
    fake = FakeProvider(respond)
    llm.set_provider_override(fake)
    try:
        noop = lambda *_: None  # noqa: E731
        v_ai.tag_videos(db, v_ai.pending(db, None, None, False), noop)
        assert v_ai.pending(db, None, None, False) == []  # cache hit
        assert len(fake.calls) == 1
    finally:
        llm.set_provider_override(None)

    items = {v["id"]: v for v in client.get("/api/videos").json()["items"]}
    assert items["gardenvid01"]["mood"] == "heavy"
    assert items["gardenvid02"]["mood"] is None  # below the mood threshold: hidden
    assert items["gardenvid01"]["classified"] and items["gardenvid01"]["tag_ids"]
    assert [v["id"] for v in client.get("/api/videos?mood=not_heavy").json()["items"]] == [
        "gardenvid02"
    ]

    client.put("/api/videos/gardenvid01/mood", json={"mood": "light"})
    assert client.get("/api/videos?mood=light").json()["total"] == 1
    client.put("/api/videos/gardenvid01/tags", json={"tag_ids": []})
    one = [v for v in client.get("/api/videos").json()["items"] if v["id"] == "gardenvid01"][0]
    assert one["tag_ids"] == []

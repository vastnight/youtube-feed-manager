from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.channels.models import Channel
from app.db import utcnow
from app.tags import service
from app.tags.models import ChannelTag, Tag, VideoTag
from app.videos.models import Video
from app.watch.models import WatchEvent

A, B = "UC" + "a" * 22, "UC" + "b" * 22
NOW = utcnow()


def seed(db: Session) -> tuple[int, int]:
    t1, t2 = Tag(name="Baking"), Tag(name="Chess Openings")
    db.add_all(
        [
            t1,
            t2,
            Channel(id=A, title="Alpha", last_upload_at=NOW - timedelta(days=100)),
            Channel(id=B, title="Beta", last_upload_at=NOW),
        ]
    )
    db.flush()
    db.add_all(
        [
            Video(id="v0000000001", channel_id=B, published_at=NOW - timedelta(days=1)),
            ChannelTag(channel_id=B, tag_id=t1.id, source="ai", confidence=0.9),
            *[
                WatchEvent(
                    video_id="x0000000001",
                    channel_id=B,
                    kind="opened",
                    source="app",
                    occurred_at=NOW - timedelta(days=40 + i),
                )
                for i in range(3)
            ],
        ]
    )
    db.commit()
    return t1.id, t2.id


def test_resolution_order(db: Session) -> None:
    cooking, chess = seed(db)
    pair = [("v0000000001", B)]
    assert service.resolve_video_tags(db, pair, 0.6)["v0000000001"] == {cooking}
    db.add(VideoTag(video_id="v0000000001", tag_id=chess, source="ai", confidence=0.5))
    db.commit()
    assert chess not in service.resolve_video_tags(db, pair, 0.6)["v0000000001"]
    service.set_video_tags(db, "v0000000001", B, {chess}, 0.6)  # manual wins, cooking rejected
    assert service.resolve_video_tags(db, pair, 0.6)["v0000000001"] == {chess}


def test_channel_views_and_ai_rejection(client: TestClient, db: Session) -> None:
    cooking, _ = seed(db)
    assert [c["title"] for c in client.get("/api/channels?view=quiet").json()] == ["Alpha"]
    assert [c["title"] for c in client.get("/api/channels?view=missed").json()] == ["Beta"]
    assert client.get("/api/channels?sort=az&q=bet").json()[0]["tag_ids"] == [cooking]
    r = client.put(f"/api/channels/{B}/tags", json={"tag_ids": []})
    assert r.json()["tag_ids"] == []
    db.expire_all()
    assert db.get(ChannelTag, (B, cooking)).rejected  # type: ignore[union-attr]


def test_tag_merge(client: TestClient, db: Session) -> None:
    cooking, chess = seed(db)
    assert client.post(f"/api/tags/{cooking}/merge", json={"into_id": chess}).status_code == 204
    assert {t["name"] for t in client.get("/api/tags").json()} >= {"Chess Openings"}
    assert client.get(f"/api/channels?tag_id={chess}").json()[0]["title"] == "Beta"

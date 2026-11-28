import json
from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.channels.models import Channel
from app.db import utcnow
from app.tags.models import ChannelTag, Tag
from app.videos.models import Video
from app.watch.models import WatchEvent

FAV, OTHER = "UC" + "f" * 22, "UC" + "o" * 22
NOW = utcnow()


def seed(db: Session) -> int:
    t = Tag(name="Woodwork")
    db.add_all([t, Channel(id=FAV, title="Fav"), Channel(id=OTHER, title="Other")])
    db.flush()
    db.add_all(
        [
            Video(
                id="favvideo001", channel_id=FAV, title="a", published_at=NOW - timedelta(hours=30)
            ),
            Video(
                id="othvideo001", channel_id=OTHER, title="b", published_at=NOW - timedelta(hours=1)
            ),
            ChannelTag(channel_id=OTHER, tag_id=t.id),
            *[
                WatchEvent(
                    video_id=f"old{i:08d}",
                    channel_id=FAV,
                    kind="watched",
                    source="takeout",
                    occurred_at=NOW - timedelta(days=50 + i),
                )
                for i in range(6)
            ],
        ]
    )
    db.commit()
    return t.id


def test_watch_history_drives_ranking(client: TestClient, db: Session) -> None:
    tag = seed(db)
    items = client.get("/api/videos?sort=relevance").json()["items"]
    assert items[0]["id"] == "favvideo001"  # older, but from a channel you watch
    assert "You often watch Fav" in items[0]["reasons"]
    client.put(f"/api/interests/{tag}", json={"explicit": 1})
    items = client.get("/api/videos?sort=relevance").json()["items"]
    assert "You starred Woodwork" in items[1]["reasons"] or items[0]["id"] == "othvideo001"
    client.patch(f"/api/channels/{OTHER}", json={"less_of_this": True})
    other = [
        v
        for v in client.get("/api/videos?sort=relevance").json()["items"]
        if v["id"] == "othvideo001"
    ][0]
    assert "Ranked lower" in other["reasons"][-1]


def test_takeout_watch_history(client: TestClient, db: Session) -> None:
    seed(db)
    history = [
        {
            "header": "YouTube",
            "title": "Watched a",
            "time": "2026-11-20T10:00:00.000Z",
            "titleUrl": "https://www.youtube.com/watch?v=favvideo001",
            "subtitles": [{"name": "Fav", "url": f"https://www.youtube.com/channel/{FAV}"}],
        },
        {
            "header": "YouTube",
            "title": "evil",
            "time": "2026-11-20T10:00:00Z",
            "titleUrl": "https://evil.example/watch?v=abcdefghijk",
        },
    ]
    raw = json.dumps(history).encode()
    r = client.post("/api/import/takeout", files={"file": ("watch-history.json", raw)}).json()
    assert (r["total"], r["added"]) == (1, 1)
    r = client.post("/api/import/takeout", files={"file": ("watch-history.json", raw)}).json()
    assert r["added"] == 0  # idempotent
    assert client.get("/api/videos?state=watched").json()["items"][0]["id"] == "favvideo001"


def test_precision_at_10(client: TestClient) -> None:
    client.post("/api/feedback/pick", json={"video_id": "favvideo001", "rank": 0, "good": True})
    r = client.post(
        "/api/feedback/pick", json={"video_id": "othvideo001", "rank": 1, "good": False}
    )
    assert r.json()["precision_at_10"] == 0.5

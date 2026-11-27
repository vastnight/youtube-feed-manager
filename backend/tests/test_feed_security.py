from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.channels.models import Channel
from app.config import get_settings
from app.db import utcnow
from app.videos.models import Video

CID = "UC" + "c" * 22
NOW = utcnow()


def seed(db: Session, n: int = 5) -> list[str]:
    db.add(Channel(id=CID, title="Gamma"))
    ids = [f"vid{i:08d}" for i in range(n)]
    db.add_all(
        Video(
            id=i,
            channel_id=CID,
            title=f"Soup recipe {k}",
            published_at=NOW - timedelta(hours=k),
            duration_s=600,
        )
        for k, i in enumerate(ids)
    )
    db.add(Video(id="short000001", channel_id=CID, title="s", published_at=NOW, format="short"))
    db.commit()
    return ids


def test_pagination_and_filters(client: TestClient, db: Session) -> None:
    ids = seed(db)
    p1 = client.get("/api/videos?limit=2").json()
    assert [v["id"] for v in p1["items"]] == ids[:2] and p1["total"] == 5
    p2 = client.get(f"/api/videos?limit=2&cursor={p1['next_cursor']}").json()
    assert [v["id"] for v in p2["items"]] == ids[2:4]
    assert client.get("/api/videos?format=short").json()["total"] == 1
    assert client.get("/api/videos?q=soup").json()["total"] == 5
    assert client.get("/api/videos?q=gamma").json()["total"] == 5  # channel name


def test_opened_undo_and_bulk(client: TestClient, db: Session) -> None:
    ids = seed(db)
    tok = client.post("/api/videos/opened", json={"ids": ids[:2]}).json()["undo_token"]
    assert client.get("/api/videos?state=unwatched").json()["total"] == 3
    assert client.post("/api/videos/opened/undo", json={"undo_token": tok}).json()["count"] == 2
    assert client.get("/api/videos?state=unwatched").json()["total"] == 5
    r = client.post("/api/videos/state", json={"filters": {"q": "soup"}, "watched": True})
    assert r.json()["count"] == 5
    client.patch(f"/api/videos/{ids[0]}/state", json={"hidden": True})
    assert client.get("/api/videos").json()["total"] == 4
    assert client.post("/api/videos/opened", json={"ids": ["../bad"]}).status_code == 422


def test_security(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SUBFEED_DISABLE_APP_TOKEN", "false")
    monkeypatch.setenv("SUBFEED_ALLOWED_HOSTS", '["localhost"]')
    get_settings.cache_clear()
    from app.main import create_app

    with TestClient(create_app(), base_url="http://localhost") as c:
        token = c.get("/api/session").json()["app_token"]
        assert c.put("/api/prefs/feed_layout", json={"value": "grid"}).status_code == 403
        ok = c.put("/api/prefs/feed_layout", json={"value": "grid"}, headers={"X-App-Token": token})
        assert ok.status_code == 200
        assert c.get("/api/health", headers={"Host": "evil.example"}).status_code == 400
        pre = c.options(
            "/api/prefs",
            headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "PUT"},
        )
        assert "access-control-allow-origin" not in pre.headers

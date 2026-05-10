from fastapi.testclient import TestClient


def test_health(client: TestClient) -> None:
    assert client.get("/api/health").json() == {"status": "ok"}


def test_prefs_roundtrip(client: TestClient) -> None:
    assert client.put("/api/prefs/feed_layout", json={"value": "list"}).status_code == 200
    assert client.get("/api/prefs").json() == {"feed_layout": "list"}
    assert client.put("/api/prefs/nope", json={"value": 1}).status_code == 404

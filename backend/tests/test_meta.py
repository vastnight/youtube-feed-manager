from fastapi.testclient import TestClient


def test_health(client: TestClient) -> None:
    assert client.get("/api/health").json() == {"status": "ok"}


def test_prefs_roundtrip(client: TestClient) -> None:
    assert client.put("/api/prefs/feed_layout", json={"value": "list"}).status_code == 200
    assert client.get("/api/prefs").json() == {"feed_layout": "list"}
    assert client.put("/api/prefs/nope", json={"value": 1}).status_code == 404


def test_window_days_setting(client: TestClient) -> None:
    assert client.patch("/api/settings", json={"window_days": 7}).json()["window_days"] == 7
    assert client.patch("/api/settings", json={"window_days": 31}).status_code == 422

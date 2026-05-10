from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app import http
from app.auth import service as auth
from app.config import get_settings
from app.youtube import quota

CID = "UC" + "a" * 22
CSV = f"Channel Id,Channel Url,Channel Title\n{CID},http://x,Low Orbit\nbad,,x\n".encode()


def test_takeout_csv_import(client: TestClient) -> None:
    r = client.post("/api/import/takeout", files={"file": ("subscriptions.csv", CSV)})
    assert r.status_code == 200 and r.json()["added"] == 1
    assert client.get("/api/channels").json()[0]["title"] == "Low Orbit"


def test_quota_limits(db: Session) -> None:
    quota.record(db, "videos.list", 4990)
    quota.check(db, 5, manual=False)
    with pytest.raises(quota.QuotaLimitReached):
        quota.check(db, 20, manual=False)
    quota.check(db, 20, manual=True)  # manual may go up to the hard limit
    quota.pause_until_reset(db)
    with pytest.raises(quota.QuotaPaused):
        quota.check(db, 1, manual=True)


def test_oauth_state_and_invalid_grant(db: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SUBFEED_GOOGLE_CLIENT_ID", "cid")
    monkeypatch.setenv("SUBFEED_GOOGLE_CLIENT_SECRET", "sec")
    get_settings.cache_clear()
    calls: list[dict[str, list[str]]] = []

    def handler(req: httpx.Request) -> httpx.Response:
        body = parse_qs(req.content.decode())
        calls.append(body)
        if body["grant_type"] == ["authorization_code"]:
            return httpx.Response(
                200, json={"access_token": "a", "refresh_token": "r", "expires_in": 0}
            )
        return httpx.Response(400, json={"error": "invalid_grant"})

    http.set_transport(httpx.MockTransport(handler))
    try:
        with pytest.raises(auth.AuthError):
            auth.complete_login(db, "code", "forged-state")
        url = auth.start_login()
        state = parse_qs(urlparse(url).query)["state"][0]
        auth.complete_login(db, "code", state)
        assert "code_verifier" in calls[0]
        assert auth.status(db)["status"] == "signed_in"
        with pytest.raises(auth.AuthExpired):
            auth.access_token(db, force_refresh=True)
        assert auth.status(db)["status"] == "expired"
    finally:
        http.set_transport(None)

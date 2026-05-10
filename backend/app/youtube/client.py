"""The only way the app talks to the YouTube Data API. Each call is checked against the
quota guard first and recorded afterwards (plan §6a)."""

from collections.abc import Iterator
from typing import Any

import httpx
from sqlalchemy.orm import Session

from app import http
from app.auth import service as auth
from app.youtube import quota

API = "https://www.googleapis.com/youtube/v3"


class YouTubeError(Exception):
    pass


class YouTubeClient:
    def __init__(self, db: Session, *, manual: bool = False) -> None:
        self.db = db
        self.manual = manual
        self._http = http.client()

    def close(self) -> None:
        self._http.close()

    def __enter__(self) -> "YouTubeClient":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def _call(self, operation: str, path: str, params: dict[str, Any]) -> dict[str, Any]:
        cost = quota.COSTS[operation]
        quota.check(self.db, cost, manual=self.manual)
        resp = self._request(path, params)
        if resp.status_code == 401:
            resp = self._request(path, params, force_refresh=True)
        # A call that reached YouTube counts against the quota even when it failed.
        quota.record(self.db, operation, cost)
        if resp.status_code == 403 and _reason(resp) in {"quotaExceeded", "dailyLimitExceeded"}:
            quota.pause_until_reset(self.db)
            raise quota.QuotaPaused("YouTube daily quota exceeded.")
        if resp.status_code == 404:
            return {"items": []}
        if resp.status_code != 200:
            raise YouTubeError(f"{operation} failed: HTTP {resp.status_code} {_reason(resp)}")
        data: dict[str, Any] = resp.json()
        return data

    def _request(
        self, path: str, params: dict[str, Any], *, force_refresh: bool = False
    ) -> httpx.Response:
        token = auth.access_token(self.db, force_refresh=force_refresh)
        return self._http.get(
            f"{API}/{path}", params=params, headers={"Authorization": f"Bearer {token}"}
        )

    # --- endpoints -------------------------------------------------------------------

    def my_subscriptions(self) -> Iterator[dict[str, Any]]:
        page: str | None = None
        while True:
            params: dict[str, Any] = {
                "part": "snippet",
                "mine": "true",
                "maxResults": 50,
                "order": "alphabetical",
            }
            if page:
                params["pageToken"] = page
            data = self._call("subscriptions.list", "subscriptions", params)
            yield from data.get("items", [])
            page = data.get("nextPageToken")
            if not page:
                return

    def channels(self, ids: list[str]) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for i in range(0, len(ids), 50):
            data = self._call(
                "channels.list",
                "channels",
                {
                    "part": "snippet,statistics,contentDetails",
                    "id": ",".join(ids[i : i + 50]),
                    "maxResults": 50,
                },
            )
            out.extend(data.get("items", []))
        return out

    def playlist_page(self, playlist_id: str, page_token: str | None = None) -> dict[str, Any]:
        params: dict[str, Any] = {
            "part": "contentDetails",
            "playlistId": playlist_id,
            "maxResults": 50,
        }
        if page_token:
            params["pageToken"] = page_token
        return self._call("playlistItems.list", "playlistItems", params)

    def videos(self, ids: list[str]) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for i in range(0, len(ids), 50):
            data = self._call(
                "videos.list",
                "videos",
                {
                    "part": "snippet,contentDetails,statistics,liveStreamingDetails",
                    "id": ",".join(ids[i : i + 50]),
                    "maxResults": 50,
                },
            )
            out.extend(data.get("items", []))
        return out


def _reason(resp: httpx.Response) -> str:
    try:
        errors = resp.json().get("error", {}).get("errors", [])
        return str(errors[0].get("reason", "")) if errors else ""
    except Exception:
        return ""

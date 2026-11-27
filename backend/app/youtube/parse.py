"""Parsing helpers: ISO-8601 durations, RSS feeds, format detection."""

import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from defusedxml import ElementTree

from app.youtube.ids import is_video_id

_DUR = re.compile(r"^P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?$")
SHORT_MAX_S = 180


def parse_duration(value: str | None) -> int | None:
    if not value:
        return None
    m = _DUR.match(value)
    if not m:
        return None
    d, h, mi, s = (int(x) if x else 0 for x in m.groups())
    return ((d * 24 + h) * 60 + mi) * 60 + s


def parse_dt(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


@dataclass
class RssEntry:
    video_id: str
    title: str
    published_at: datetime
    description: str
    views: int | None


NS = {
    "a": "http://www.w3.org/2005/Atom",
    "yt": "http://www.youtube.com/xml/schemas/2015",
    "media": "http://search.yahoo.com/mrss/",
}


def parse_rss(xml: str) -> list[RssEntry]:
    root = ElementTree.fromstring(xml)
    out: list[RssEntry] = []
    for e in root.findall("a:entry", NS):
        vid = e.findtext("yt:videoId", "", NS)
        published = e.findtext("a:published", "", NS)
        if not is_video_id(vid) or not published:
            continue
        group = e.find("media:group", NS)
        desc = group.findtext("media:description", "", NS) if group is not None else ""
        stats = group.find("media:community/media:statistics", NS) if group is not None else None
        views = stats.get("views") if stats is not None else None
        out.append(
            RssEntry(
                video_id=vid,
                title=(e.findtext("a:title", "", NS) or "")[:300],
                published_at=parse_dt(published),
                description=(desc or "")[:5000],
                views=int(views) if views and views.isdigit() else None,
            )
        )
    return out


def detect_format(item: dict[str, Any], short_ids: set[str]) -> tuple[str, str]:
    """Returns (format, format_source). Shorts playlist membership is authoritative."""
    snippet = item.get("snippet", {})
    live = item.get("liveStreamingDetails")
    if snippet.get("liveBroadcastContent") in {"live", "upcoming"} or live:
        if (
            live
            and not live.get("actualStartTime")
            and snippet.get("liveBroadcastContent") == "upcoming"
        ):
            return "premiere", "api"
        if live:
            return "live", "api"
    if item.get("id") in short_ids:
        return "short", "playlist"
    duration = parse_duration(item.get("contentDetails", {}).get("duration"))
    if duration is not None and duration <= SHORT_MAX_S:
        return "short", "duration"
    return "video", "duration" if duration is not None else "unknown"

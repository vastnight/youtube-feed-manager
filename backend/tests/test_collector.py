from datetime import timedelta

import httpx
from sqlalchemy.orm import Session

from app import http
from app.channels.models import Channel
from app.db import utcnow
from app.jobs import runner, tasks  # noqa: F401  (registers jobs)
from app.jobs.models import Job
from app.videos.models import Video
from app.videos.state import UserVideoState
from app.youtube import sync
from app.youtube.parse import detect_format, parse_duration, parse_rss

CID = "UC" + "b" * 22
NOW = utcnow()


def rss(vid: str, when: str) -> str:
    return f"""<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom"
 xmlns:yt="http://www.youtube.com/xml/schemas/2015" xmlns:media="http://search.yahoo.com/mrss/">
 <entry><yt:videoId>{vid}</yt:videoId><title>Hello</title><published>{when}</published>
 <media:group><media:description>desc</media:description>
 <media:community><media:statistics views="42"/></media:community></media:group></entry></feed>"""


def test_parsers() -> None:
    assert parse_duration("PT1H2M3S") == 3723
    assert parse_duration("P1DT1S") == 86401
    assert parse_duration("bad") is None
    item = {"id": "x", "snippet": {}, "contentDetails": {"duration": "PT59S"}}
    assert detect_format(item, set()) == ("short", "duration")
    assert detect_format(item, {"x"}) == ("short", "playlist")
    entries = parse_rss(rss("abcdefghijk", "2026-11-01T10:00:00+00:00"))
    assert entries[0].views == 42


def test_rss_refresh_job_and_prune(db: Session) -> None:
    db.add(Channel(id=CID, title="C"))
    db.commit()
    when = (NOW - timedelta(days=1)).isoformat()

    async def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text=rss("abcdefghijk", when))

    http.set_transport(None, httpx.MockTransport(handler))
    try:
        job_id = runner.start("sync", wait=True)
    finally:
        http.set_transport(None, None)
    db.expire_all()
    job = db.get(Job, job_id)
    assert job is not None and job.status == "done", job.error
    v = db.get(Video, "abcdefghijk")
    assert v is not None and v.format_source == "rss"
    hit = db.execute(
        __import__("sqlalchemy").text(
            "SELECT video_id FROM videos_fts WHERE videos_fts MATCH 'hello'"
        )
    ).all()
    assert hit == [("abcdefghijk",)]

    # Old videos are pruned unless saved.
    old = NOW - timedelta(days=40)
    db.add_all(
        [
            Video(id="old00000000", channel_id=CID, published_at=old),
            Video(id="old00000001", channel_id=CID, published_at=old),
            UserVideoState(video_id="old00000001", saved_at=NOW),
        ]
    )
    db.commit()
    assert sync.prune(db) == 1
    assert db.get(Video, "old00000001") is not None

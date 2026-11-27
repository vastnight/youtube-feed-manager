"""Tags and how they resolve for a video (plan §5):
manual > rejected (suppressed) > AI above threshold > channel-inherited."""

from collections import defaultdict

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.tags.models import ChannelTag, Tag, TagSuggestion, VideoTag

STARTER_TAGS = [
    "Art & Design",
    "Cars",
    "Comedy",
    "Cooking",
    "DIY & Making",
    "Education",
    "Film & TV",
    "Finance",
    "Fitness",
    "Gaming",
    "History",
    "Music",
    "Nature",
    "News",
    "Politics",
    "Programming",
    "Science",
    "Space",
    "Sports",
    "Tech",
    "Travel",
    "Vlogs",
]


def seed_starter_tags(db: Session) -> None:
    if db.scalar(select(Tag.id).limit(1)) is None:
        db.add_all(Tag(name=n) for n in STARTER_TAGS)
        db.commit()


def channel_tag_map(db: Session, channel_ids: list[str] | None = None) -> dict[str, set[int]]:
    q = select(ChannelTag.channel_id, ChannelTag.tag_id).where(ChannelTag.rejected.is_(False))
    if channel_ids is not None:
        q = q.where(ChannelTag.channel_id.in_(channel_ids))
    out: dict[str, set[int]] = defaultdict(set)
    for cid, tid in db.execute(q):
        out[cid].add(tid)
    return out


def resolve_video_tags(
    db: Session, videos: list[tuple[str, str]], threshold: float
) -> dict[str, set[int]]:
    """videos: (video_id, channel_id) pairs -> effective tag ids per video."""
    chan = channel_tag_map(db, list({c for _, c in videos}))
    rows: dict[str, list[VideoTag]] = defaultdict(list)
    ids = [v for v, _ in videos]
    for i in range(0, len(ids), 900):
        for vt in db.scalars(select(VideoTag).where(VideoTag.video_id.in_(ids[i : i + 900]))):
            rows[vt.video_id].append(vt)
    out: dict[str, set[int]] = {}
    for vid, cid in videos:
        tags = set(chan.get(cid, set()))
        for vt in rows.get(vid, []):
            if vt.rejected:
                tags.discard(vt.tag_id)
            elif vt.source == "manual" or (vt.confidence or 0) >= threshold:
                tags.add(vt.tag_id)
        out[vid] = tags
    return out


def set_channel_tags(db: Session, channel_id: str, tag_ids: set[int]) -> None:
    existing = {
        ct.tag_id: ct
        for ct in db.scalars(select(ChannelTag).where(ChannelTag.channel_id == channel_id))
    }
    for tid, ct in existing.items():
        if tid not in tag_ids and not ct.rejected:
            if ct.source == "ai":
                ct.rejected = True
            else:
                db.delete(ct)
    for tid in tag_ids:
        row = existing.get(tid)
        if row is None:
            db.add(ChannelTag(channel_id=channel_id, tag_id=tid, source="manual"))
        else:
            row.rejected, row.source = False, "manual"
    db.commit()


def set_video_tags(
    db: Session, video_id: str, channel_id: str, tag_ids: set[int], threshold: float
) -> None:
    current = resolve_video_tags(db, [(video_id, channel_id)], threshold)[video_id]
    for tid in current - tag_ids:  # removed: suppress whatever source it came from
        vt = db.get(VideoTag, (video_id, tid))
        if vt is None:
            db.add(VideoTag(video_id=video_id, tag_id=tid, source="manual", rejected=True))
        else:
            vt.rejected = True
    for tid in tag_ids - current:
        vt = db.get(VideoTag, (video_id, tid))
        if vt is None:
            db.add(VideoTag(video_id=video_id, tag_id=tid, source="manual"))
        else:
            vt.rejected, vt.source = False, "manual"
    db.commit()


def merge_tags(db: Session, source_id: int, target_id: int) -> None:
    for model, key in ((ChannelTag, ChannelTag.channel_id), (VideoTag, VideoTag.video_id)):
        have = set(db.scalars(select(key).where(model.tag_id == target_id)))
        db.execute(delete(model).where(model.tag_id == source_id, key.in_(have)))
        db.execute(update(model).where(model.tag_id == source_id).values(tag_id=target_id))
    db.execute(delete(Tag).where(Tag.id == source_id))
    db.commit()


def add_suggestion(db: Session, name: str, example: str) -> None:
    name = name.strip()[:60]
    if not name or db.scalar(select(Tag.id).where(Tag.name.ilike(name))):
        return
    s = db.scalar(select(TagSuggestion).where(TagSuggestion.name.ilike(name)))
    if s is None:
        db.add(TagSuggestion(name=name, example=example[:300]))
    elif s.status == "pending":
        s.count += 1

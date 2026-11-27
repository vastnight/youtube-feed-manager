from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import get_db
from app.tags import service
from app.tags.models import ChannelTag, Tag, TagSuggestion

router = APIRouter(prefix="/api/tags", tags=["tags"])


class TagOut(BaseModel):
    id: int
    name: str
    color: str | None
    description: str
    channel_count: int = 0


class TagIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    color: str | None = Field(None, pattern=r"^#[0-9a-fA-F]{6}$")
    description: str = Field("", max_length=500)


class TagPatch(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=60)
    color: str | None = Field(None, pattern=r"^#[0-9a-fA-F]{6}$")
    description: str | None = Field(None, max_length=500)


class MergeIn(BaseModel):
    into_id: int


class SuggestionOut(BaseModel):
    id: int
    name: str
    count: int
    example: str


@router.get("")
def list_tags(db: Session = Depends(get_db)) -> list[TagOut]:
    counts = dict(
        db.execute(
            select(ChannelTag.tag_id, func.count())
            .where(ChannelTag.rejected.is_(False))
            .group_by(ChannelTag.tag_id)
        ).all()
    )
    return [
        TagOut(
            id=t.id,
            name=t.name,
            color=t.color,
            description=t.description,
            channel_count=counts.get(t.id, 0),
        )
        for t in db.scalars(select(Tag).order_by(Tag.name))
    ]


@router.post("")
def create_tag(body: TagIn, db: Session = Depends(get_db)) -> TagOut:
    tag = Tag(name=body.name.strip(), color=body.color, description=body.description)
    db.add(tag)
    try:
        db.commit()
    except IntegrityError as e:
        raise HTTPException(409, "A tag with that name exists.") from e
    return TagOut(id=tag.id, name=tag.name, color=tag.color, description=tag.description)


@router.patch("/{tag_id}")
def patch_tag(tag_id: int, body: TagPatch, db: Session = Depends(get_db)) -> TagOut:
    tag = db.get(Tag, tag_id)
    if tag is None:
        raise HTTPException(404, "Tag not found")
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(tag, k, v.strip() if k == "name" else v)
    try:
        db.commit()
    except IntegrityError as e:
        raise HTTPException(409, "A tag with that name exists. Merge instead?") from e
    return TagOut(id=tag.id, name=tag.name, color=tag.color, description=tag.description)


@router.delete("/{tag_id}", status_code=204)
def delete_tag(tag_id: int, db: Session = Depends(get_db)) -> None:
    tag = db.get(Tag, tag_id)
    if tag is not None:
        db.delete(tag)
        db.commit()


@router.post("/{tag_id}/merge", status_code=204)
def merge_tag(tag_id: int, body: MergeIn, db: Session = Depends(get_db)) -> None:
    if tag_id == body.into_id or not db.get(Tag, tag_id) or not db.get(Tag, body.into_id):
        raise HTTPException(422, "Pick two different existing tags.")
    service.merge_tags(db, tag_id, body.into_id)


@router.get("/suggestions")
def list_suggestions(db: Session = Depends(get_db)) -> list[SuggestionOut]:
    rows = db.scalars(
        select(TagSuggestion)
        .where(TagSuggestion.status == "pending")
        .order_by(TagSuggestion.count.desc())
    )
    return [SuggestionOut.model_validate(s, from_attributes=True) for s in rows]


@router.post("/suggestions/{sid}/{action}")
def decide_suggestion(sid: int, action: str, db: Session = Depends(get_db)) -> SuggestionOut:
    s = db.get(TagSuggestion, sid)
    if s is None or action not in {"accept", "reject"}:
        raise HTTPException(404, "Suggestion not found")
    s.status = "accepted" if action == "accept" else "rejected"
    if action == "accept" and not db.scalar(select(Tag.id).where(Tag.name.ilike(s.name))):
        db.add(Tag(name=s.name))
    db.commit()
    return SuggestionOut.model_validate(s, from_attributes=True)

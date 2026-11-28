from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.assistant import service
from app.assistant.models import ChatMessage
from app.db import get_db
from app.llm.provider import AIUnavailable

router = APIRouter(prefix="/api/chat", tags=["chat"])


class ChatOut(BaseModel):
    id: int
    role: str
    content: str
    tool_calls: Any
    created_at: datetime


class AskIn(BaseModel):
    message: str = Field(min_length=1, max_length=1000)


def _out(m: ChatMessage) -> ChatOut:
    return ChatOut.model_validate(m, from_attributes=True)


@router.get("")
def get_chat(db: Session = Depends(get_db)) -> list[ChatOut]:
    return [_out(m) for m in service.history(db)]


@router.post("")
def post_chat(body: AskIn, db: Session = Depends(get_db)) -> ChatOut:
    try:
        return _out(service.ask(db, body.message.strip()))
    except AIUnavailable as e:
        raise HTTPException(409, str(e)) from e


@router.delete("", status_code=204)
def clear_chat(db: Session = Depends(get_db)) -> None:
    service.clear(db)

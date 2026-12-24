import uuid
from datetime import datetime

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select

from app.core.auth import CurrentUser, Db
from app.core.config import get_settings
from app.core.ratelimit import rate_limit
from app.generation.chat import stream_answer
from app.models import Chunk, Citation, Conversation, Message

router = APIRouter(prefix="/conversations", tags=["conversations"])


class ConversationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    created_at: datetime


class CitationOut(BaseModel):
    marker: int
    chunk_id: uuid.UUID | None
    # Null once the document is deleted. The copied title, page and text remain.
    document_id: uuid.UUID | None
    document_title: str
    page: int
    quoted_text: str


class MessageOut(BaseModel):
    id: uuid.UUID
    role: str
    content: str
    status: str
    latency_ms: int | None
    citations: list[CitationOut]


class ConversationDetail(ConversationOut):
    messages: list[MessageOut]


class Question(BaseModel):
    content: str = Field(max_length=4000)

    @field_validator("content")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        value = value.replace("\x00", "").strip()
        if not value:
            raise ValueError("Write a question first.")
        return value


async def owned(db: Db, user: CurrentUser, conversation_id: uuid.UUID) -> Conversation:
    conversation = await db.scalar(
        select(Conversation).where(
            Conversation.id == conversation_id, Conversation.user_id == user.id
        )
    )
    if conversation is None:
        raise HTTPException(404, "Conversation not found.")
    return conversation


@router.get("")
async def list_conversations(user: CurrentUser, db: Db) -> list[ConversationOut]:
    rows = await db.scalars(
        select(Conversation)
        .where(Conversation.user_id == user.id)
        .order_by(Conversation.created_at.desc())
        .limit(100)
    )
    return [ConversationOut.model_validate(c) for c in rows]


@router.post("", status_code=201)
async def create(body: Question, user: CurrentUser, db: Db) -> ConversationOut:
    """The first question becomes the title. Send it to /messages to get an answer."""
    title = body.content if len(body.content) <= 80 else body.content[:79].rstrip() + "…"
    conversation = Conversation(user_id=user.id, title=title)
    db.add(conversation)
    await db.commit()
    return ConversationOut.model_validate(conversation)


@router.get("/{conversation_id}")
async def detail(conversation_id: uuid.UUID, user: CurrentUser, db: Db) -> ConversationDetail:
    conversation = await owned(db, user, conversation_id)
    messages = (
        await db.scalars(
            select(Message)
            .where(Message.conversation_id == conversation.id)
            .order_by(Message.created_at)
        )
    ).all()
    rows = await db.execute(
        select(Citation, Chunk.document_id)
        .join(Message, Message.id == Citation.message_id)
        .outerjoin(Chunk, Chunk.id == Citation.chunk_id)
        .where(Message.conversation_id == conversation.id)
        .order_by(Citation.created_at)
    )
    citations: dict[uuid.UUID, list[CitationOut]] = {}
    for c, document_id in rows:
        citations.setdefault(c.message_id, []).append(
            CitationOut(
                marker=c.marker,
                chunk_id=c.chunk_id,
                document_id=document_id,
                document_title=c.document_title,
                page=c.page,
                quoted_text=c.quoted_text,
            )
        )
    return ConversationDetail(
        id=conversation.id,
        title=conversation.title,
        created_at=conversation.created_at,
        messages=[
            MessageOut(
                id=m.id,
                role=m.role,
                content=m.content,
                status=m.status,
                latency_ms=m.latency_ms,
                citations=citations.get(m.id, []),
            )
            for m in messages
        ],
    )


@router.delete("/{conversation_id}", status_code=204)
async def remove(conversation_id: uuid.UUID, user: CurrentUser, db: Db) -> None:
    await db.delete(await owned(db, user, conversation_id))
    await db.commit()


@router.post("/{conversation_id}/messages")
async def ask(
    conversation_id: uuid.UUID, body: Question, user: CurrentUser, db: Db
) -> StreamingResponse:
    """Server-Sent Events: sources, token, done, error. Closing the request cancels the answer."""
    await rate_limit("chat", str(user.id), get_settings().chat_limit_per_minute, 60)
    conversation = await owned(db, user, conversation_id)
    db.add(Message(conversation_id=conversation.id, role="user", content=body.content))
    await db.commit()
    return StreamingResponse(
        stream_answer(user.id, conversation.id, body.content),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )

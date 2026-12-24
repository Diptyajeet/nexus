import uuid
from datetime import datetime
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import Computed, DateTime, ForeignKey, Index, Integer, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

EMBEDDING_DIM = 1024


class Base(DeclarativeBase):
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )


def owner() -> Mapped[uuid.UUID]:
    return mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)


class User(Base):
    __tablename__ = "users"
    email: Mapped[str] = mapped_column(Text, unique=True)
    password_hash: Mapped[str] = mapped_column(Text)


class Session(Base):
    __tablename__ = "sessions"
    user_id: Mapped[uuid.UUID] = owner()
    token_hash: Mapped[str] = mapped_column(Text, unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Document(Base):
    __tablename__ = "documents"
    __table_args__ = (UniqueConstraint("user_id", "file_hash"),)
    user_id: Mapped[uuid.UUID] = owner()
    title: Mapped[str] = mapped_column(Text)
    mime: Mapped[str] = mapped_column(Text)
    storage_path: Mapped[str] = mapped_column(Text)
    file_hash: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, default="queued")
    error: Mapped[str | None] = mapped_column(Text)
    page_count: Mapped[int | None] = mapped_column(Integer)


class Chunk(Base):
    __tablename__ = "chunks"
    __table_args__ = (
        UniqueConstraint("document_id", "ordinal"),
        Index(
            "ix_chunks_embedding",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
        Index("ix_chunks_tsv", "tsv", postgresql_using="gin"),
    )
    document_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"))
    user_id: Mapped[uuid.UUID] = owner()
    ordinal: Mapped[int]
    text: Mapped[str] = mapped_column(Text)
    page_start: Mapped[int]
    page_end: Mapped[int]
    heading: Mapped[str | None] = mapped_column(Text)
    token_count: Mapped[int]
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_DIM))
    embedding_model: Mapped[str] = mapped_column(Text)
    # Set once the knowledge graph has read this chunk, so an interrupted run can continue.
    graph_read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    tsv: Mapped[str] = mapped_column(
        TSVECTOR,
        Computed("to_tsvector('english', coalesce(heading, '') || ' ' || text)", persisted=True),
        deferred=True,
    )


class Conversation(Base):
    __tablename__ = "conversations"
    user_id: Mapped[uuid.UUID] = owner()
    title: Mapped[str] = mapped_column(Text)


class Message(Base):
    __tablename__ = "messages"
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"), index=True
    )
    role: Mapped[str] = mapped_column(Text)
    content: Mapped[str] = mapped_column(Text)
    # complete, cancelled, failed or not_found
    status: Mapped[str] = mapped_column(Text, default="complete")
    model: Mapped[str | None] = mapped_column(Text)
    latency_ms: Mapped[int | None]
    # Assistant messages only: time spent searching, without the model's answer.
    retrieval_ms: Mapped[int | None]


class Citation(Base):
    """Keeps its own copy of the source, so an answer still makes sense after a deletion."""

    __tablename__ = "citations"
    message_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("messages.id", ondelete="CASCADE"), index=True
    )
    chunk_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("chunks.id", ondelete="SET NULL"), index=True
    )
    marker: Mapped[int]
    document_title: Mapped[str] = mapped_column(Text)
    page: Mapped[int]
    quoted_text: Mapped[str] = mapped_column(Text)


class Task(Base):
    """A long model job on one document: a summary, flashcards or graph extraction."""

    __tablename__ = "tasks"
    __table_args__ = (UniqueConstraint("document_id", "kind"),)
    user_id: Mapped[uuid.UUID] = owner()
    document_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(Text)
    # queued, running, ready or failed
    status: Mapped[str] = mapped_column(Text, default="queued")
    error: Mapped[str | None] = mapped_column(Text)
    done: Mapped[int] = mapped_column(default=0)
    total: Mapped[int] = mapped_column(default=0)


class Summary(Base):
    __tablename__ = "summaries"
    user_id: Mapped[uuid.UUID] = owner()
    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), unique=True
    )
    overview: Mapped[str] = mapped_column(Text)
    model: Mapped[str] = mapped_column(Text)


class SummaryPoint(Base):
    __tablename__ = "summary_points"
    summary_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("summaries.id", ondelete="CASCADE"), index=True
    )
    chunk_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("chunks.id", ondelete="CASCADE"), index=True
    )
    ordinal: Mapped[int]
    text: Mapped[str] = mapped_column(Text)


class Flashcard(Base):
    """The scheduling fields hold the review progress, so it survives a restart."""

    __tablename__ = "flashcards"
    user_id: Mapped[uuid.UUID] = owner()
    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), index=True
    )
    # Not nullable: a card without a source cannot exist.
    chunk_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("chunks.id", ondelete="CASCADE"), index=True
    )
    question: Mapped[str] = mapped_column(Text)
    answer: Mapped[str] = mapped_column(Text)
    due_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    interval_days: Mapped[float] = mapped_column(default=0.0)
    ease: Mapped[float] = mapped_column(default=2.5)
    repetitions: Mapped[int] = mapped_column(default=0)
    lapses: Mapped[int] = mapped_column(default=0)
    last_reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Review(Base):
    __tablename__ = "reviews"
    user_id: Mapped[uuid.UUID] = owner()
    flashcard_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("flashcards.id", ondelete="CASCADE"), index=True
    )
    grade: Mapped[str] = mapped_column(Text)


class Entity(Base):
    __tablename__ = "entities"
    __table_args__ = (
        UniqueConstraint("user_id", "key"),
        Index(
            "ix_entities_embedding",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )
    user_id: Mapped[uuid.UUID] = owner()
    name: Mapped[str] = mapped_column(Text)
    # The normalized name. Two spellings with the same key are one entity.
    key: Mapped[str] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(Text)
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_DIM))
    embedding_model: Mapped[str] = mapped_column(Text)


class EntityMention(Base):
    __tablename__ = "entity_mentions"
    __table_args__ = (UniqueConstraint("entity_id", "chunk_id"),)
    entity_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("entities.id", ondelete="CASCADE"))
    chunk_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("chunks.id", ondelete="CASCADE"), index=True
    )


class Relationship(Base):
    __tablename__ = "relationships"
    __table_args__ = (UniqueConstraint("source_id", "target_id", "label"),)
    user_id: Mapped[uuid.UUID] = owner()
    source_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("entities.id", ondelete="CASCADE"))
    target_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("entities.id", ondelete="CASCADE"), index=True
    )
    label: Mapped[str] = mapped_column(Text)


class RelationshipEvidence(Base):
    """The passages that state a relationship. A relationship without any is removed."""

    __tablename__ = "relationship_evidence"
    __table_args__ = (UniqueConstraint("relationship_id", "chunk_id"),)
    relationship_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("relationships.id", ondelete="CASCADE")
    )
    chunk_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("chunks.id", ondelete="CASCADE"), index=True
    )


class ResearchRun(Base):
    __tablename__ = "research_runs"
    user_id: Mapped[uuid.UUID] = owner()
    question: Mapped[str] = mapped_column(Text)
    # queued, running, complete, not_found, cancelled, timed_out or failed
    status: Mapped[str] = mapped_column(Text, default="queued")
    cancel_requested: Mapped[bool] = mapped_column(default=False)
    steps: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    report: Mapped[str] = mapped_column(Text, default="")
    # Copies of the cited passages, like the citations table.
    sources: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    error: Mapped[str | None] = mapped_column(Text)
    latency_ms: Mapped[int | None]

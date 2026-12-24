import uuid
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import func, select

from app.api.documents import owned
from app.api.study import SourceRef, TaskOut
from app.core.auth import CurrentUser, Db
from app.core.config import get_settings
from app.core.ratelimit import rate_limit
from app.graph.query import MAX_NODES, neighbourhood
from app.models import (
    Chunk,
    Document,
    Entity,
    EntityMention,
    Relationship,
    RelationshipEvidence,
    Task,
)
from app.workers.tasks import start_task

router = APIRouter(tags=["graph"])


class NodeOut(BaseModel):
    id: uuid.UUID
    name: str
    kind: str
    degree: int


class EdgeOut(BaseModel):
    id: uuid.UUID
    source: uuid.UUID
    target: uuid.UUID
    label: str


class GraphOut(BaseModel):
    center: uuid.UUID | None
    nodes: list[NodeOut]
    edges: list[EdgeOut]
    total: int


class GraphDocument(BaseModel):
    id: uuid.UUID
    title: str
    read: int
    chunks: int
    task: TaskOut | None


class EvidenceOut(BaseModel):
    source: str
    label: str
    target: str
    passages: list[SourceRef]


@router.get("/graph")
async def graph(
    user: CurrentUser,
    db: Db,
    center: uuid.UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=MAX_NODES)] = 40,
) -> GraphOut:
    if center and not await db.scalar(
        select(Entity.id).where(Entity.id == center, Entity.user_id == user.id)
    ):
        raise HTTPException(404, "This item is not in your graph.")
    found = await neighbourhood(db, user.id, center, limit)
    total = await db.scalar(
        select(func.count()).select_from(Entity).where(Entity.user_id == user.id)
    )
    return GraphOut(
        center=found.center,
        nodes=[NodeOut(id=e.id, name=e.name, kind=e.kind, degree=d) for e, d in found.entities],
        edges=[
            EdgeOut(id=r.id, source=r.source_id, target=r.target_id, label=r.label)
            for r in found.relationships
        ],
        total=total or 0,
    )


@router.get("/graph/entities")
async def find_entities(
    user: CurrentUser, db: Db, q: Annotated[str, Query(max_length=100)] = ""
) -> list[NodeOut]:
    mentions = func.count(EntityMention.id)
    rows = await db.execute(
        select(Entity, mentions)
        .join(EntityMention, EntityMention.entity_id == Entity.id)
        .where(Entity.user_id == user.id, Entity.name.icontains(q, autoescape=True))
        .group_by(Entity.id)
        .order_by(mentions.desc(), Entity.name)
        .limit(12)
    )
    return [NodeOut(id=e.id, name=e.name, kind=e.kind, degree=n) for e, n in rows]


@router.get("/graph/relationships/{relationship_id}")
async def evidence(relationship_id: uuid.UUID, user: CurrentUser, db: Db) -> EvidenceOut:
    link = await db.scalar(
        select(Relationship).where(
            Relationship.id == relationship_id, Relationship.user_id == user.id
        )
    )
    if link is None:
        raise HTTPException(404, "This relationship is not in your graph.")
    names = {
        e.id: e.name
        for e in await db.scalars(
            select(Entity).where(Entity.id.in_([link.source_id, link.target_id]))
        )
    }
    rows = await db.execute(
        select(Chunk, Document.title)
        .join(RelationshipEvidence, RelationshipEvidence.chunk_id == Chunk.id)
        .join(Document, Document.id == Chunk.document_id)
        .where(RelationshipEvidence.relationship_id == link.id)
        .order_by(RelationshipEvidence.created_at)
        .limit(20)
    )
    return EvidenceOut(
        source=names[link.source_id],
        label=link.label,
        target=names[link.target_id],
        passages=[
            SourceRef(
                document_id=c.document_id, document_title=t, page=c.page_start, quoted_text=c.text
            )
            for c, t in rows
        ],
    )


@router.get("/graph/documents")
async def graph_documents(user: CurrentUser, db: Db) -> list[GraphDocument]:
    rows = await db.execute(
        select(Document, func.count(Chunk.id), func.count(Chunk.graph_read_at), Task)
        .join(Chunk, Chunk.document_id == Document.id)
        .outerjoin(Task, (Task.document_id == Document.id) & (Task.kind == "graph"))
        .where(Document.user_id == user.id, Document.status == "ready")
        .group_by(Document.id, Task.id)
        .order_by(Document.created_at.desc())
    )
    return [
        GraphDocument(
            id=d.id,
            title=d.title,
            chunks=chunks,
            read=read,
            task=TaskOut(kind=t.kind, status=t.status, error=t.error, done=t.done, total=t.total)
            if t
            else None,
        )
        for d, chunks, read, t in rows
    ]


@router.post("/documents/{document_id}/graph", status_code=202)
async def add_to_graph(document_id: uuid.UUID, user: CurrentUser, db: Db) -> TaskOut:
    document = await owned(db, user, document_id)
    if document.status != "ready":
        raise HTTPException(409, "This document is not ready yet.")
    await rate_limit("chat", str(user.id), get_settings().chat_limit_per_minute, 60)
    task = await start_task(db, document, "graph")
    return TaskOut(kind="graph", status=task.status, error=None, done=0, total=0)

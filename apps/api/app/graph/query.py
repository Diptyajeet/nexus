import uuid
from dataclasses import dataclass

from sqlalchemy import func, or_, select, union_all
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Entity, Relationship

MAX_NODES = 300


@dataclass
class Neighbourhood:
    center: uuid.UUID | None
    entities: list[tuple[Entity, int]]
    relationships: list[Relationship]


def _degrees(user_id: uuid.UUID):  # type: ignore[no-untyped-def]
    ends = union_all(
        select(Relationship.source_id.label("id")).where(Relationship.user_id == user_id),
        select(Relationship.target_id.label("id")).where(Relationship.user_id == user_id),
    ).subquery()
    return select(ends.c.id, func.count().label("degree")).group_by(ends.c.id).subquery()


async def neighbourhood(
    db: AsyncSession, user_id: uuid.UUID, center: uuid.UUID | None, limit: int
) -> Neighbourhood:
    """Walk outwards from one entity, best-connected neighbours first, until `limit` is reached."""
    degrees = _degrees(user_id)
    if center is None:
        center = await db.scalar(
            select(degrees.c.id).order_by(degrees.c.degree.desc(), degrees.c.id).limit(1)
        )
    if center is None:
        return Neighbourhood(None, [], [])
    chosen = {center}
    edge = [center]
    while edge and len(chosen) < limit:
        links = await db.execute(
            select(Relationship.source_id, Relationship.target_id).where(
                Relationship.user_id == user_id,
                or_(Relationship.source_id.in_(edge), Relationship.target_id.in_(edge)),
            )
        )
        found = {i for pair in links for i in pair} - chosen
        ranked = await db.scalars(
            select(degrees.c.id)
            .where(degrees.c.id.in_(found))
            .order_by(degrees.c.degree.desc(), degrees.c.id)
            .limit(limit - len(chosen))
        )
        edge = list(ranked)
        chosen.update(edge)
    rows = await db.execute(
        select(Entity, func.coalesce(degrees.c.degree, 0))
        .outerjoin(degrees, degrees.c.id == Entity.id)
        .where(Entity.id.in_(chosen), Entity.user_id == user_id)
    )
    relationships = await db.scalars(
        select(Relationship).where(
            Relationship.user_id == user_id,
            Relationship.source_id.in_(chosen),
            Relationship.target_id.in_(chosen),
        )
    )
    return Neighbourhood(center, [(e, d) for e, d in rows], list(relationships))

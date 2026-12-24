import re
import unicodedata
import uuid

from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Entity, EntityMention, Relationship, RelationshipEvidence

# Chosen to merge spelling variants only. See docs/DECISIONS.md.
MERGE_SIMILARITY = 0.92


def normalize(name: str) -> str:
    """Case, accents, punctuation and a leading article do not make a different entity."""
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode() or name
    words = re.sub(r"[\W_]+", " ", plain.lower()).split()
    if len(words) > 1 and words[0] in {"the", "a", "an"}:
        words = words[1:]
    return " ".join(words)


def may_merge(a: str, b: str) -> bool:
    """TG-114 and TG-208 look alike to an embedding, so names with other numbers never merge."""
    return re.findall(r"\d+", a) == re.findall(r"\d+", b)


async def lock_user(db: AsyncSession, user_id: uuid.UUID) -> None:
    """One graph writer per user at a time, so two jobs cannot create the same entity."""
    await db.execute(select(func.pg_advisory_xact_lock(user_id.int % 2**63)))


async def find_or_create(
    db: AsyncSession, user_id: uuid.UUID, name: str, kind: str, vector: list[float], model: str
) -> uuid.UUID:
    key = normalize(name)
    found = await db.scalar(select(Entity.id).where(Entity.user_id == user_id, Entity.key == key))
    if found:
        return found
    distance = Entity.embedding.cosine_distance(vector)
    near = await db.execute(
        select(Entity.id, Entity.name)
        .where(
            Entity.user_id == user_id,
            Entity.kind == kind,
            Entity.embedding_model == model,
            distance <= 1 - MERGE_SIMILARITY,
        )
        .order_by(distance)
        .limit(3)
    )
    for entity_id, other in near:
        if may_merge(name, other):
            return uuid.UUID(str(entity_id))
    entity = Entity(
        id=uuid.uuid4(),
        user_id=user_id,
        name=name,
        key=key,
        kind=kind,
        embedding=vector,
        embedding_model=model,
    )
    db.add(entity)
    await db.flush()
    return entity.id


async def add_mention(db: AsyncSession, entity_id: uuid.UUID, chunk_id: uuid.UUID) -> None:
    await db.execute(
        insert(EntityMention)
        .values(id=uuid.uuid4(), entity_id=entity_id, chunk_id=chunk_id)
        .on_conflict_do_nothing()
    )


async def add_relationship(
    db: AsyncSession,
    user_id: uuid.UUID,
    source: uuid.UUID,
    target: uuid.UUID,
    label: str,
    chunk_id: uuid.UUID,
) -> None:
    await db.execute(
        insert(Relationship)
        .values(id=uuid.uuid4(), user_id=user_id, source_id=source, target_id=target, label=label)
        .on_conflict_do_nothing()
    )
    relationship_id = await db.scalar(
        select(Relationship.id).where(
            Relationship.source_id == source,
            Relationship.target_id == target,
            Relationship.label == label,
        )
    )
    await db.execute(
        insert(RelationshipEvidence)
        .values(id=uuid.uuid4(), relationship_id=relationship_id, chunk_id=chunk_id)
        .on_conflict_do_nothing()
    )


async def prune(db: AsyncSession, user_id: uuid.UUID) -> None:
    """Remove links and entities whose last supporting passage is gone."""
    await db.execute(
        text(
            "DELETE FROM relationships r WHERE r.user_id = :u AND NOT EXISTS"
            " (SELECT 1 FROM relationship_evidence e WHERE e.relationship_id = r.id)"
        ),
        {"u": user_id},
    )
    await db.execute(
        text(
            "DELETE FROM entities e WHERE e.user_id = :u AND NOT EXISTS"
            " (SELECT 1 FROM entity_mentions m WHERE m.entity_id = e.id)"
        ),
        {"u": user_id},
    )

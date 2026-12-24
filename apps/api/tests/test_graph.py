import json
import uuid
from typing import Any

import pytest
from sqlalchemy import func, select

from app.core.db import SessionLocal
from app.graph.extract import EntityOut, Extraction, RelationOut, grounded
from app.graph.store import may_merge, normalize
from app.models import Entity, Relationship, Task
from app.providers.fake import FakeChat, FakeEmbedding
from app.workers.tasks import run
from tests.conftest import NewUser
from tests.helpers import add_document, make_pdf

PDF = make_pdf(
    [
        ("Harbours", ["Ingrid Voll manages Skarholm Harbour with great care."]),
        ("Cranes", ["Norsk Lift Survey inspects the Skarholm harbour crane every March."]),
    ]
)


def test_names_are_normalized() -> None:
    assert normalize("The Skarholm  Harbour!") == normalize("skarholm harbour")
    assert normalize("Müller & Co.") == "muller co"
    assert normalize("東京") == "東京"
    assert may_merge("Harbor office", "Harbour office")
    assert not may_merge("TG-114", "TG-208")


def test_only_names_in_the_passage_are_kept() -> None:
    found = Extraction(
        entities=[
            EntityOut(name="Ingrid Voll", kind="person"),
            EntityOut(name="Skarholm", kind="place"),
            EntityOut(name="Atlantis", kind="place"),
        ],
        relationships=[
            RelationOut(source="Ingrid Voll", label="manages", target="Skarholm"),
            RelationOut(source="Ingrid Voll", label="visits", target="Atlantis"),
        ],
    )
    entities, links = grounded(found, "Ingrid Voll manages Skarholm.")
    assert set(entities) == {"ingrid voll", "skarholm"}
    assert [r.label for r in links] == ["manages"]


@pytest.fixture
def scripted(monkeypatch: pytest.MonkeyPatch) -> None:
    async def complete(self: FakeChat, messages: Any, **_: Any) -> str:
        first = "Ingrid Voll" in messages[-1]["content"]
        who, kind = ("Ingrid Voll", "person") if first else ("Norsk Lift Survey", "organisation")
        place = "Skarholm Harbour" if first else "the Skarholm harbour"
        label = "manages" if first else "Inspects_crane at"
        return json.dumps(
            {
                "entities": [{"name": who, "kind": kind}, {"name": place, "kind": "place"}],
                "relationships": [{"source": who, "label": label, "target": place}],
            }
        )

    monkeypatch.setattr(FakeChat, "complete", complete)


async def build(client: Any, document: str) -> None:
    assert (await client.post(f"/api/documents/{document}/graph")).status_code == 202
    async with SessionLocal() as db:
        task = await db.scalar(select(Task.id).where(Task.document_id == uuid.UUID(document)))
    assert task
    await run(task)


async def test_graph_merges_names_and_keeps_evidence(new_user: NewUser, scripted: None) -> None:
    client = await new_user()
    document = await add_document(client, "harbours.pdf", PDF)
    await build(client, document)
    graph = (await client.get("/api/graph")).json()
    assert sorted(n["name"] for n in graph["nodes"]) == [
        "Ingrid Voll",
        "Norsk Lift Survey",
        "Skarholm Harbour",
    ]
    center = next(n for n in graph["nodes"] if n["id"] == graph["center"])
    assert (center["name"], center["degree"]) == ("Skarholm Harbour", 2)

    edge = next(e for e in graph["edges"] if e["label"] == "inspects crane at")
    proof = (await client.get(f"/api/graph/relationships/{edge['id']}")).json()
    assert proof["source"] == "Norsk Lift Survey"
    assert [p["page"] for p in proof["passages"]] == [2]
    assert "every March" in proof["passages"][0]["quoted_text"]

    # A second run finds nothing left to read, and changes nothing.
    await build(client, document)
    assert (await client.get("/api/graph")).json() == graph
    [listed] = (await client.get("/api/graph/documents")).json()
    assert (listed["read"], listed["chunks"], listed["task"]["status"]) == (2, 2, "ready")


async def test_similar_spellings_merge_by_embedding(
    new_user: NewUser, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def complete(self: FakeChat, messages: Any, **_: Any) -> str:
        name = "Harbour Office" if "Harbour Office" in messages[-1]["content"] else "Harbor Office"
        return json.dumps({"entities": [{"name": name, "kind": "place"}], "relationships": []})

    async def embed(self: FakeEmbedding, texts: list[str]) -> list[list[float]]:
        return [[1.0] + [0.0] * 1023 for _ in texts]

    monkeypatch.setattr(FakeChat, "complete", complete)
    monkeypatch.setattr(FakeEmbedding, "embed", embed)
    client = await new_user()
    pdf = make_pdf([("A", ["The Harbour Office is open."]), ("B", ["The Harbor Office is shut."])])
    await build(client, await add_document(client, "offices.pdf", pdf))
    assert [e["name"] for e in (await client.get("/api/graph/entities")).json()] == [
        "Harbour Office"
    ]


async def test_deleting_a_document_removes_its_graph(new_user: NewUser, scripted: None) -> None:
    client = await new_user()
    user_id = uuid.UUID((await client.get("/api/auth/me")).json()["id"])
    document = await add_document(client, "harbours.pdf", PDF)
    await build(client, document)
    await client.delete(f"/api/documents/{document}")
    async with SessionLocal() as db:
        for table in (Entity, Relationship):
            query = select(func.count()).select_from(table).where(table.user_id == user_id)
            assert await db.scalar(query) == 0


async def test_graph_is_private_and_limited(new_user: NewUser, scripted: None) -> None:
    owner, other = await new_user(), await new_user()
    document = await add_document(owner, "harbours.pdf", PDF)
    await build(owner, document)
    graph = (await owner.get("/api/graph")).json()
    assert (await other.get("/api/graph")).json()["nodes"] == []
    assert (await other.get("/api/graph/entities?q=voll")).json() == []
    attempts = [
        await other.get(f"/api/graph?center={graph['center']}"),
        await other.get(f"/api/graph/relationships/{graph['edges'][0]['id']}"),
        await other.post(f"/api/documents/{document}/graph"),
    ]
    assert [r.status_code for r in attempts] == [404] * 3
    small = (await owner.get("/api/graph?limit=2")).json()
    assert (len(small["nodes"]), len(small["edges"]), small["total"]) == (2, 1, 3)
    assert (await owner.get("/api/graph?limit=301")).status_code == 422

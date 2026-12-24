import asyncio
import random
import uuid

import pytest
from sqlalchemy import func, select, text

from app.core.db import SessionLocal
from app.generation import chat as chat_module
from app.ingestion.reembed import reembed
from app.ingestion.service import ingest
from app.models import Chunk, Citation, Document, Message, User
from app.providers import ProviderError
from app.providers.fake import FakeChat, FakeEmbedding
from app.retrieval.search import search
from tests.conftest import NewUser
from tests.helpers import add_document, ask, make_pdf, upload

BEES = "# Bees\n\nHoneybees communicate the direction of flowers with a waggle dance."


async def test_ingest_twice_makes_no_duplicates(new_user: NewUser) -> None:
    client = await new_user()
    document_id = uuid.UUID(await add_document(client, "bees.md", BEES * 60))
    count = select(func.count()).select_from(Chunk).where(Chunk.document_id == document_id)
    async with SessionLocal() as db:
        first = await db.scalar(count)
    await asyncio.gather(ingest(document_id), ingest(document_id))
    async with SessionLocal() as db:
        assert await db.scalar(count) == first
    assert first
    assert first > 1
    [listed] = (await client.get("/api/documents")).json()
    assert (listed["status"], listed["page_count"]) == ("ready", 1)


async def test_same_file_is_stored_once(new_user: NewUser) -> None:
    client = await new_user()
    first = await upload(client, "a.md", BEES)
    again = await upload(client, "b.md", BEES)
    assert (first.status_code, again.status_code) == (201, 200)
    assert first.json()["id"] == again.json()["id"]


async def test_upload_rejections(new_user: NewUser, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.core.config import get_settings

    client = await new_user()
    res = await upload(client, "../../evil.exe", b"MZ")
    assert res.status_code == 415
    monkeypatch.setattr(get_settings(), "max_upload_mb", 0)
    assert (await upload(client, "a.md", BEES)).status_code == 413
    assert (await client.get("/api/documents")).json() == []


async def test_stored_name_is_generated(new_user: NewUser) -> None:
    client = await new_user()
    res = await upload(client, "..%2F..%2Fnotes.md", BEES)
    assert res.json()["title"] == "notes.md"
    async with SessionLocal() as db:
        document = await db.get(Document, uuid.UUID(res.json()["id"]))
    assert document
    assert len(document.storage_path) == 32


async def test_answer_cites_the_right_page(new_user: NewUser) -> None:
    client = await new_user()
    pages = [(f"Part {i}", [f"Filler about topic number {i}."]) for i in range(1, 6)]
    pages[3] = ("Volcanoes", ["Basalt columns form when thick lava cools slowly."])
    await add_document(client, "rocks.pdf", make_pdf(pages))
    conversation, events = await ask(client, "How do basalt columns form from lava?")

    names = [name for name, _ in events]
    assert names[0] == "sources"
    assert names[-1] == "done"
    assert "token" in names
    done = events[-1][1]
    assert (
        done["content"] == "The sources describe this directly [1]. An invented source is removed."
    )
    assert [(c["marker"], c["page"]) for c in done["citations"]] == [(1, 4)]
    assert "Basalt columns" in done["citations"][0]["quoted_text"]

    saved = (await client.get(f"/api/conversations/{conversation}")).json()["messages"]
    assert [m["role"] for m in saved] == ["user", "assistant"]
    assert saved[1]["citations"] == done["citations"]


async def test_unrelated_question_never_calls_the_model(
    new_user: NewUser, monkeypatch: pytest.MonkeyPatch
) -> None:
    def explode(*_: object, **__: object) -> None:
        raise AssertionError("the model was called")

    monkeypatch.setattr(FakeChat, "stream", explode)
    client = await new_user()
    _, empty = await ask(client, "Anything at all?")
    assert empty[-1][1]["status"] == "not_found"
    await add_document(client, "bees.md", BEES)
    _, events = await ask(client, "Quarterly mortgage refinancing thresholds?")
    assert [name for name, _ in events] == ["done"]
    assert events[0][1]["status"] == "not_found"


async def test_citation_survives_deleting_the_document(new_user: NewUser) -> None:
    client = await new_user()
    document = await add_document(client, "bees.md", BEES)
    conversation, _ = await ask(client, "How do honeybees communicate flowers?")
    assert (await client.delete(f"/api/documents/{document}")).status_code == 204
    messages = (await client.get(f"/api/conversations/{conversation}")).json()["messages"]
    [citation] = messages[1]["citations"]
    assert citation["chunk_id"] is None
    assert citation["document_id"] is None
    assert citation["document_title"] == "bees.md"
    assert "waggle dance" in citation["quoted_text"]


async def test_model_failure_is_reported_and_saved(
    new_user: NewUser, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def offline(*_: object, **__: object):  # type: ignore[no-untyped-def]
        yield "Half an "
        raise ProviderError("Ollama is offline. Start it, then try again.")

    monkeypatch.setattr(FakeChat, "stream", offline)
    client = await new_user()
    await add_document(client, "bees.md", BEES)
    conversation, events = await ask(client, "How do honeybees communicate flowers?")
    assert events[-1] == ("error", {"message": "Ollama is offline. Start it, then try again."})
    messages = (await client.get(f"/api/conversations/{conversation}")).json()["messages"]
    assert (messages[1]["status"], messages[1]["content"]) == ("failed", "Half an")


async def test_closing_the_stream_saves_the_partial_answer(
    new_user: NewUser, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def slow(*_: object, **__: object):  # type: ignore[no-untyped-def]
        yield "First words [1]"
        await asyncio.sleep(60)
        yield "never sent"

    monkeypatch.setattr(FakeChat, "stream", slow)
    client = await new_user()
    await add_document(client, "bees.md", BEES)
    user_id = uuid.UUID((await client.get("/api/auth/me")).json()["id"])
    question = "How do honeybees communicate flowers?"
    created = await client.post("/api/conversations", json={"content": question})
    conversation = uuid.UUID(created.json()["id"])

    stream = chat_module.stream_answer(user_id, conversation, question)
    async for event in stream:
        if event.startswith("event: token"):
            break
    tasks = list(chat_module._running)
    await stream.aclose()  # type: ignore[attr-defined]
    await asyncio.wait_for(asyncio.gather(*tasks), 5)

    async with SessionLocal() as db:
        message = await db.scalar(select(Message).where(Message.conversation_id == conversation))
        assert message
        assert (message.status, message.content) == ("cancelled", "First words [1]")
        assert await db.scalar(
            select(func.count()).select_from(Citation).where(Citation.message_id == message.id)
        )
    assert not chat_module._slots.locked()


async def test_follow_up_is_rewritten(new_user: NewUser, monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[str] = []

    async def rewrite(self: FakeChat, messages: list, **_: object) -> str:  # type: ignore[type-arg]
        seen.append(messages[-1]["content"])
        return "How do honeybees communicate flowers?"

    monkeypatch.setattr(FakeChat, "complete", rewrite)
    client = await new_user()
    await add_document(client, "bees.md", BEES)
    conversation, _ = await ask(client, "How do honeybees communicate flowers?")
    assert seen == []
    _, events = await ask(client, "Why?", conversation)
    assert "Last question: Why?" in seen[0]
    assert events[-1][1]["status"] == "complete"


async def test_one_user_cannot_reach_another_users_data(new_user: NewUser) -> None:
    owner, other = await new_user(), await new_user()
    document = await add_document(owner, "secret.md", BEES)
    conversation, _ = await ask(owner, "How do honeybees communicate flowers?")

    assert (await other.get("/api/documents")).json() == []
    assert (await other.get("/api/conversations")).json() == []
    attempts = [
        await other.get(f"/api/documents/{document}/file"),
        await other.post(f"/api/documents/{document}/retry"),
        await other.delete(f"/api/documents/{document}"),
        await other.get(f"/api/conversations/{conversation}"),
        await other.delete(f"/api/conversations/{conversation}"),
        await other.post(f"/api/conversations/{conversation}/messages", json={"content": "Hi"}),
    ]
    assert [r.status_code for r in attempts] == [404] * 6
    # The other user's search must not see the owner's chunks either.
    _, events = await ask(other, "How do honeybees communicate flowers?")
    assert events[-1][1]["status"] == "not_found"
    assert (await owner.get(f"/api/documents/{document}/file")).text == BEES


async def test_every_data_route_needs_a_session(anon) -> None:  # type: ignore[no-untyped-def]
    key = uuid.uuid4()
    assert (await anon.get("/api/documents")).status_code == 401
    assert (await anon.get(f"/api/documents/{key}/file")).status_code == 401
    assert (await anon.get("/api/conversations")).status_code == 401
    assert (await upload(anon, "a.md", BEES)).status_code == 401


async def test_uploaded_html_is_never_served_as_html(new_user: NewUser) -> None:
    client = await new_user()
    res = await upload(client, "page.html", "<script>alert(1)</script>")
    file = await client.get(f"/api/documents/{res.json()['id']}/file")
    assert file.headers["content-type"].startswith("text/plain")
    assert file.headers["x-content-type-options"] == "nosniff"


async def test_filtered_vector_search_returns_enough_rows(new_user: NewUser) -> None:
    """A small user among many: a plain HNSW scan finds almost none of their rows."""
    client = await new_user()
    small = uuid.UUID((await client.get("/api/auth/me")).json()["id"])
    rng = random.Random(7)

    def vector(shift: float) -> str:
        return str([round(rng.gauss(shift if i < 8 else 0, 1), 3) for i in range(1024)])

    async with SessionLocal() as db:
        big = User(email=f"{uuid.uuid4().hex}@example.com", password_hash="x")
        db.add(big)
        await db.flush()
        query = str([1.0 if i < 8 else 0.01 for i in range(1024)])
        # The big user's vectors sit closer to the query, so they fill the index's first results.
        for owner, n, shift in ((big.id, 600, 6.0), (small, 40, 0.0)):
            doc = Document(
                user_id=owner, title="d", mime="text/plain", storage_path="x", file_hash="h"
            )
            db.add(doc)
            await db.flush()
            await db.execute(
                text(
                    "INSERT INTO chunks (id, document_id, user_id, ordinal, text, page_start,"
                    " page_end, token_count, embedding, embedding_model)"
                    " VALUES (gen_random_uuid(), :d, :u, :o, 'x', 1, 1, 1,"
                    " CAST(:e AS vector), 'fake-embedding')"
                ),
                [{"d": doc.id, "u": owner, "o": i, "e": vector(shift)} for i in range(n)],
            )
        await db.commit()

        sql = text(
            "SELECT count(*) FROM (SELECT id FROM chunks WHERE user_id = :u"
            " ORDER BY embedding <=> CAST(:q AS vector) LIMIT 30) s"
        )
        found = {}
        for scan in ("off", "strict_order"):
            await db.execute(text("SET LOCAL enable_seqscan = off"))
            await db.execute(text("SET LOCAL enable_bitmapscan = off"))
            await db.execute(text("SET LOCAL enable_sort = off"))
            await db.execute(text(f"SET LOCAL hnsw.iterative_scan = {scan}"))
            found[scan] = await db.scalar(sql, {"u": small, "q": query})
            await db.rollback()
    assert found["off"] < 30
    assert found["strict_order"] == 30


async def test_reembed_and_model_isolation(
    new_user: NewUser, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = await new_user()
    await add_document(client, "bees.md", BEES)
    user_id = uuid.UUID((await client.get("/api/auth/me")).json()["id"])
    monkeypatch.setattr(FakeEmbedding, "model", "fake-v2")
    async with SessionLocal() as db:
        assert (await search(db, user_id, "honeybees dance")).hits == []
    assert await reembed() >= 1
    async with SessionLocal() as db:
        assert (await search(db, user_id, "honeybees dance")).hits

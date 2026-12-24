import json
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest
from pydantic import BaseModel
from sqlalchemy import select, update

from app.core.db import SessionLocal
from app.generation.structured import complete_json
from app.models import Flashcard, Task
from app.providers import ProviderError
from app.providers.fake import FakeChat
from app.study.generate import batches, spread
from app.study.schedule import MAX_INTERVAL, MIN_EASE, State, due_after, review
from app.workers.tasks import run
from tests.conftest import NewUser
from tests.helpers import add_document, make_pdf

PDF = make_pdf([("Bees", ["Honeybees dance."]), ("Wasps", ["Wasps build paper nests."])])


async def generate(client: httpx.AsyncClient, document: str, kind: str) -> dict[str, Any]:
    res = await client.post(f"/api/documents/{document}/study/{kind}")
    assert res.status_code == 202, res.text
    async with SessionLocal() as db:
        task = await db.scalar(
            select(Task.id).where(Task.document_id == uuid.UUID(document), Task.kind == kind)
        )
    assert task
    await run(task)
    study: dict[str, Any] = (await client.get(f"/api/documents/{document}/study")).json()
    return study


def test_schedule_grows_and_resets() -> None:
    state = State()
    seen = []
    for _ in range(4):
        state = review(state, "good")
        seen.append(state.interval_days)
    assert seen == [1.0, 6.0, 15.0, 37.5]
    forgotten = review(state, "again")
    assert (forgotten.repetitions, forgotten.lapses) == (0, 1)
    assert due_after(forgotten, datetime.now(UTC)) < datetime.now(UTC) + timedelta(minutes=11)


def test_schedule_orders_grades_and_stays_in_bounds() -> None:
    for state in (State(), State(1, 2.5, 1), State(15, 2.5, 3)):
        hard, good, easy = (review(state, g).interval_days for g in ("hard", "good", "easy"))  # type: ignore[arg-type]
        assert hard <= good < easy
    state = State()
    for _ in range(30):
        state = review(state, "easy")
    assert state.interval_days == MAX_INTERVAL
    for _ in range(30):
        state = review(state, "again")
    assert state.ease == MIN_EASE


class Shape(BaseModel):
    n: int


async def test_invalid_json_is_retried_once(monkeypatch: pytest.MonkeyPatch) -> None:
    replies = ["not json", '{"n": 3}']
    prompts: list[Any] = []

    async def complete(self: FakeChat, messages: Any, **_: Any) -> str:
        prompts.append(messages)
        return replies.pop(0)

    monkeypatch.setattr(FakeChat, "complete", complete)
    assert (await complete_json([{"role": "user", "content": "x"}], Shape)).n == 3
    assert "not valid" in prompts[1][-1]["content"]

    replies[:] = ["bad", "bad again", '{"n": 1}']
    with pytest.raises(ProviderError):
        await complete_json([{"role": "user", "content": "x"}], Shape)
    assert len(replies) == 1


async def test_cards_link_to_their_page_and_keep_progress(
    new_user: NewUser, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def cards(*_: Any, **__: Any) -> str:
        made = [
            {"question": "What do wasps build?", "answer": "Paper nests.", "source": 2},
            {"question": "Invented source?", "answer": "Dropped.", "source": 9},
        ]
        return json.dumps({"cards": made})

    monkeypatch.setattr(FakeChat, "complete", cards)
    client = await new_user()
    document = await add_document(client, "insects.pdf", PDF)
    [card] = (await generate(client, document, "flashcards"))["cards"]
    assert card["source"]["page"] == 2
    assert "paper nests" in card["source"]["quoted_text"]

    due = (await client.get("/api/flashcards/due")).json()
    assert (due["due_count"], due["total"]) == (1, 1)
    res = await client.post(f"/api/flashcards/{card['id']}/review", json={"grade": "good"})
    assert res.json()["interval_days"] == 1.0
    due = (await client.get("/api/flashcards/due")).json()
    assert (due["due_count"], due["total"]) == (0, 1)
    assert due["next_due_at"]

    # Asking again adds nothing that exists, and must not reset the progress.
    study = await generate(client, document, "flashcards")
    assert study["cards"][0]["repetitions"] == 1
    assert study["tasks"][0]["status"] == "failed"


async def test_summary_and_export(new_user: NewUser) -> None:
    client = await new_user()
    document = await add_document(client, "insects.pdf", PDF)
    study = await generate(client, document, "summary")
    assert study["tasks"][0]["status"] == "ready"
    assert study["overview"]
    assert study["points"][0]["source"]["page"] == 1
    # Running it again replaces the summary.
    again = await generate(client, document, "summary")
    assert len(again["points"]) == len(study["points"])

    res = await client.get(f"/api/documents/{document}/export.md")
    assert res.text.startswith("# insects.pdf")
    assert "(page 1)" in res.text
    assert "attachment" in res.headers["content-disposition"]


async def test_study_data_is_private(new_user: NewUser) -> None:
    owner, other = await new_user(), await new_user()
    document = await add_document(owner, "insects.pdf", PDF)
    [card] = (await generate(owner, document, "flashcards"))["cards"]
    attempts = [
        await other.get(f"/api/documents/{document}/study"),
        await other.post(f"/api/documents/{document}/study/summary"),
        await other.get(f"/api/documents/{document}/export.md"),
        await other.post(f"/api/flashcards/{card['id']}/review", json={"grade": "good"}),
        await other.delete(f"/api/flashcards/{card['id']}"),
    ]
    assert [r.status_code for r in attempts] == [404] * 5
    assert (await other.get("/api/flashcards/due")).json()["total"] == 0


async def test_due_cards_come_back(new_user: NewUser) -> None:
    client = await new_user()
    document = await add_document(client, "insects.pdf", PDF)
    [card] = (await generate(client, document, "flashcards"))["cards"]
    await client.post(f"/api/flashcards/{card['id']}/review", json={"grade": "easy"})
    async with SessionLocal() as db:
        past = datetime.now(UTC) - timedelta(minutes=1)
        await db.execute(update(Flashcard).values(due_at=past))
        await db.commit()
    assert (await client.get("/api/flashcards/due")).json()["due"][0]["repetitions"] == 1


def test_long_documents_are_sampled_evenly() -> None:
    from app.retrieval.search import Hit

    hits = [Hit(uuid.uuid4(), uuid.uuid4(), "t", i, None, "x", 100) for i in range(100)]
    picked = spread(hits, 1000)
    assert len(picked) == 10
    assert picked[-1].page >= 90
    assert [len(b) for b in batches(hits[:25], 1000)] == [10, 10, 5]

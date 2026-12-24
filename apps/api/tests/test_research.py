import asyncio
import json
import time
import uuid
from typing import Any

import pytest

from app.core.config import get_settings
from app.providers.fake import FakeChat
from app.research import runner
from app.research.pipeline import select_sources
from app.retrieval.search import Hit
from tests.conftest import NewUser
from tests.helpers import add_document

NOTES = "# Bees\n\nHoneybees dance to show flowers.\n\n# Wasps\n\nWasps build paper nests."


async def start(client: Any, question: str = "How do honeybees show flowers?") -> str:
    res = await client.post("/api/research", json={"content": question})
    assert res.status_code == 202, res.text
    run_id: str = res.json()["id"]
    return run_id


def scripted(monkeypatch: pytest.MonkeyPatch, enough: bool) -> list[str]:
    calls: list[str] = []

    async def complete(self: FakeChat, messages: Any, *, schema: Any = None, **_: Any) -> str:
        calls.append(schema["title"])
        if schema["title"] == "Plan":
            return json.dumps({"questions": ["Honeybees dance flowers?"]})
        missing = [] if enough else [f"Wasps build paper nests {len(calls)}?"]
        return json.dumps({"enough": enough, "missing": missing})

    monkeypatch.setattr(FakeChat, "complete", complete)
    return calls


async def test_report_is_cited_and_steps_are_shown(
    new_user: NewUser, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = scripted(monkeypatch, enough=True)
    client = await new_user()
    await add_document(client, "insects.md", NOTES)
    run_id = await start(client)
    assert (await client.post("/api/research", json={"content": "Another?"})).status_code == 409
    await runner.run(uuid.UUID(run_id))
    out = (await client.get(f"/api/research/{run_id}")).json()
    assert out["status"] == "complete"
    assert [(s["name"], s["state"]) for s in out["steps"]] == [
        ("plan", "done"),
        ("retrieve", "done"),
        ("critique", "done"),
        ("write", "done"),
    ]
    assert [s["marker"] for s in out["sources"]] == [1]
    assert "[99]" not in out["report"]
    assert calls == ["Plan", "Critique"]


async def test_never_more_than_two_rounds(
    new_user: NewUser, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = scripted(monkeypatch, enough=False)
    client = await new_user()
    await add_document(client, "insects.md", NOTES)
    run_id = await start(client)
    await runner.run(uuid.UUID(run_id))
    out = (await client.get(f"/api/research/{run_id}")).json()
    assert out["status"] == "complete"
    assert [s.get("round") for s in out["steps"] if s["name"] == "retrieve"] == [1, 2]
    assert calls == ["Plan", "Critique"]


async def test_nothing_relevant_gives_an_honest_result(
    new_user: NewUser, monkeypatch: pytest.MonkeyPatch
) -> None:
    scripted(monkeypatch, enough=True)
    client = await new_user()
    run_id = await start(client, "Quarterly mortgage thresholds?")
    await runner.run(uuid.UUID(run_id))
    assert (await client.get(f"/api/research/{run_id}")).json()["status"] == "not_found"


@pytest.mark.parametrize("stuck_in", ["plan", "write"])
@pytest.mark.parametrize("reason", ["timed_out", "cancelled"])
async def test_always_stops(
    new_user: NewUser, monkeypatch: pytest.MonkeyPatch, stuck_in: str, reason: str
) -> None:
    scripted(monkeypatch, enough=True)

    async def hang(*_: Any, **__: Any) -> str:
        await asyncio.sleep(60)
        return ""

    async def slow(*_: Any, **__: Any):  # type: ignore[no-untyped-def]
        yield "Partial finding [1]"
        await asyncio.sleep(60)

    if stuck_in == "plan":
        monkeypatch.setattr(FakeChat, "complete", hang)
    else:
        monkeypatch.setattr(FakeChat, "stream", slow)
    if reason == "timed_out":
        monkeypatch.setattr(get_settings(), "research_time_limit_s", 1)
    client = await new_user()
    await add_document(client, "insects.md", NOTES)
    run_id = await start(client)
    began = time.monotonic()
    running = asyncio.create_task(runner.run(uuid.UUID(run_id)))
    if reason == "cancelled":
        await asyncio.sleep(0.8)
        assert (await client.post(f"/api/research/{run_id}/cancel")).status_code == 202
    await asyncio.wait_for(running, 10)
    assert time.monotonic() - began < 5
    out = (await client.get(f"/api/research/{run_id}")).json()
    assert out["status"] == reason
    if stuck_in == "write":
        assert out["report"] == "Partial finding [1]"
        assert len(out["sources"]) == 1


async def test_cancel_before_start_and_privacy(
    new_user: NewUser, monkeypatch: pytest.MonkeyPatch
) -> None:
    scripted(monkeypatch, enough=True)
    owner, other = await new_user(), await new_user()
    run_id = await start(owner)
    attempts = [
        await other.get(f"/api/research/{run_id}"),
        await other.post(f"/api/research/{run_id}/cancel"),
        await other.delete(f"/api/research/{run_id}"),
    ]
    assert [r.status_code for r in attempts] == [404] * 3
    assert (await other.get("/api/research")).json() == []
    await owner.post(f"/api/research/{run_id}/cancel")
    await runner.run(uuid.UUID(run_id))
    assert (await owner.get(f"/api/research/{run_id}")).json()["status"] == "cancelled"


def test_every_sub_question_gets_its_best_passage() -> None:
    def hit(n: int) -> Hit:
        return Hit(uuid.UUID(int=n), uuid.uuid4(), "t", 1, None, "x", 100)

    a, b = [hit(1), hit(2), hit(3)], [hit(4), hit(1)]
    assert [h.chunk_id.int for h in select_sources([a, b], 300)] == [1, 4, 2]

from tests.conftest import NewUser
from tests.helpers import add_document, ask


async def test_analytics_counts_only_your_own_data(new_user: NewUser) -> None:
    owner, other = await new_user(), await new_user()
    await add_document(owner, "bees.md", "Honeybees communicate flowers with a dance.")
    await ask(owner, "How do honeybees communicate flowers?")
    await ask(owner, "Quarterly mortgage thresholds?")
    mine = (await owner.get("/api/analytics")).json()
    assert (mine["documents"], mine["questions"], mine["not_found"]) == (1, 2, 1)
    assert len(mine["retrieval_ms"]) == 2
    assert len(mine["days"]) == 14
    theirs = (await other.get("/api/analytics")).json()
    assert (theirs["documents"], theirs["questions"], theirs["passages"]) == (0, 0, 0)

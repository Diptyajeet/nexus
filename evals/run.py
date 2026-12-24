"""Measure retrieval and answers on the labelled questions, using the real models.

    docker compose --profile evals run --rm evals

Retrieval is compared in three modes. Answers are generated in each mode, checked for the
expected facts, and judged for faithfulness by a local model. Results go to evals/results.
"""

import argparse
import asyncio
import json
import math
import re
import statistics
import time
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, get_args

from sqlalchemy import delete

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.generation.citations import clean_citations
from app.generation.prompts import NOT_FOUND, answer_prompt, format_sources
from app.ingestion.extract import extract
from app.ingestion.service import ingest, save_upload
from app.models import User
from app.providers.ollama import OllamaChat
from app.retrieval.rerank import rerank_scores
from app.retrieval.search import Hit, Mode, SearchResult, search

HERE = Path(__file__).parent
RESULTS = HERE / "results"
EMAIL = "evals@nexus.invalid"
SKIP = {"LICENCES.md"}

JUDGE_PROMPT = """You check whether an answer is supported by its sources.
List each factual claim in the answer. A claim is supported only if the sources state it or it
follows directly from them. Ignore writing style and citation numbers."""
JUDGE_SCHEMA = {
    "type": "object",
    "properties": {
        "claims": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"claim": {"type": "string"}, "supported": {"type": "boolean"}},
                "required": ["claim", "supported"],
            },
        }
    },
    "required": ["claims"],
}


def squash(text: str) -> str:
    return re.sub(r"\W+", "", text).lower()


@dataclass
class Row:
    """One question in one mode."""

    question: dict[str, Any]
    result: SearchResult
    retrieval_ms: float
    answer: str = ""
    status: str = ""
    cited: list[int] = field(default_factory=list)
    first_token_ms: float | None = None
    total_ms: float = 0
    claims: list[dict[str, Any]] = field(default_factory=list)

    @property
    def answerable(self) -> bool:
        return bool(self.question["sources"])

    def ranks(self) -> list[int | None]:
        """The rank of the first hit that contains each labelled passage."""
        return [
            next((i for i, h in enumerate(self.result.hits, 1) if matches(h, source)), None)
            for source in self.question["sources"]
        ]


def matches(hit: Hit, source: dict[str, str]) -> bool:
    return hit.title == source["document"] and squash(source["quote"]) in squash(hit.text)


def load_questions() -> list[dict[str, Any]]:
    lines = (HERE / "questions.jsonl").read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def check_labels(questions: list[dict[str, Any]]) -> None:
    """A label that is not in its document would silently count as a retrieval failure."""
    texts: dict[str, str] = {}
    for question in questions:
        for source in question["sources"]:
            name = source["document"]
            if name not in texts:
                mime = {".pdf": "application/pdf", ".md": "text/markdown"}.get(
                    Path(name).suffix, "text/x-code"
                )
                blocks, _ = extract(HERE / "corpus" / name, mime)
                texts[name] = squash(" ".join(b.text for b in blocks))
            if squash(source["quote"]) not in texts[name]:
                raise SystemExit(f"{question['id']}: {source['quote']!r} is not in {name}")


async def load_corpus() -> tuple[uuid.UUID, int]:
    async with SessionLocal() as db:
        await db.execute(delete(User).where(User.email == EMAIL))
        user = User(email=EMAIL, password_hash="!")  # Not a valid hash, so nobody can sign in.
        db.add(user)
        await db.commit()
        count = 0
        for path in sorted((HERE / "corpus").iterdir()):
            if path.is_dir() or path.name in SKIP:
                continue

            async def body(data: bytes = path.read_bytes()):  # type: ignore[no-untyped-def]
                yield data

            document, _ = await save_upload(db, user.id, path.name, body())
            await ingest(document.id)
            (get_settings().storage_dir / document.storage_path).unlink(missing_ok=True)
            count += 1
        return user.id, count


async def answer(row: Row, chat: OllamaChat) -> None:
    """The same steps as app.generation.chat, without the database writes."""
    started = time.perf_counter()
    if not row.result.relevant:
        row.answer, row.status = NOT_FOUND, "not_found"
    else:
        async for token in chat.stream(
            answer_prompt(row.question["question"], row.result.hits, [])
        ):
            if row.first_token_ms is None:
                row.first_token_ms = (time.perf_counter() - started) * 1000 + row.retrieval_ms
            row.answer += token
        refused = row.answer.strip().startswith(NOT_FOUND)
        row.status = "not_found" if refused else "complete"
        row.answer, row.cited = clean_citations(row.answer, len(row.result.hits))
    row.total_ms = (time.perf_counter() - started) * 1000 + row.retrieval_ms


async def judge(row: Row, chat: OllamaChat) -> None:
    text = f"Sources:\n{format_sources(row.result.hits)}\n\nAnswer:\n{row.answer}"
    reply = await chat.complete(
        [{"role": "system", "content": JUDGE_PROMPT}, {"role": "user", "content": text}],
        schema=JUDGE_SCHEMA,
        max_tokens=800,
    )
    try:
        row.claims = json.loads(reply)["claims"]
    except (ValueError, KeyError):
        row.claims = []


def percentile(values: list[float], share: float) -> float:
    ordered = sorted(values)
    return ordered[max(math.ceil(len(ordered) * share) - 1, 0)] if ordered else float("nan")


def recall(rows: list[Row], top: int = 8) -> float:
    """Mean share of each question's labelled passages found in the first `top` hits."""
    return statistics.mean(
        sum(1 for r in row.ranks() if r and r <= top) / len(row.ranks())
        for row in rows
        if row.answerable
    )


def mrr(rows: list[Row]) -> float:
    best = [min((r for r in row.ranks() if r), default=None) for row in rows if row.answerable]
    return statistics.mean(1 / b if b else 0 for b in best)


def has_facts(row: Row) -> bool:
    return row.status == "complete" and all(
        fact.lower() in row.answer.lower() for fact in row.question["expect"]
    )


def share(values: list[bool]) -> str:
    return (
        f"{sum(values)}/{len(values)} ({100 * sum(values) / len(values):.0f}%)" if values else "-"
    )


def report(
    modes: dict[str, list[Row]], questions: int, documents: int, chat: str, judge_name: str
) -> str:
    settings = get_settings()
    names = list(modes)
    table: dict[str, list[str]] = {}

    def line(label: str, cell: Any) -> None:
        table[label] = [cell(modes[name]) for name in names]

    line("Recall@8", lambda r: f"{recall(r):.3f}")
    line("Recall@3", lambda r: f"{recall(r, 3):.3f}")
    line("MRR", lambda r: f"{mrr(r):.3f}")
    line(
        "Retrieval latency, median",
        lambda r: f"{percentile([x.retrieval_ms for x in r], 0.5):.0f} ms",
    )
    line(
        "Retrieval latency, p95",
        lambda r: f"{percentile([x.retrieval_ms for x in r], 0.95):.0f} ms",
    )
    if any(row.status for rows in modes.values() for row in rows):
        line(
            "Answers with the expected facts",
            lambda r: share([has_facts(x) for x in r if x.answerable]),
        )
        line(
            "Unanswerable questions refused",
            lambda r: share([x.status == "not_found" for x in r if not x.answerable]),
        )
        line(
            "Answerable questions wrongly refused",
            lambda r: share([x.status == "not_found" for x in r if x.answerable]),
        )
        line(
            "Answers with at least one citation",
            lambda r: share([bool(x.cited) for x in r if x.status == "complete"]),
        )
        line(
            "Claims judged supported (automated)",
            lambda r: share([bool(c["supported"]) for x in r for c in x.claims]),
        )
        line(
            "First token, median",
            lambda r: (
                f"{percentile([x.first_token_ms for x in r if x.first_token_ms], 0.5):.0f} ms"
            ),
        )
        line(
            "Full answer, median",
            lambda r: (
                f"{percentile([x.total_ms for x in r if x.status == 'complete'], 0.5):.0f} ms"
            ),
        )
        line(
            "Full answer, p95",
            lambda r: (
                f"{percentile([x.total_ms for x in r if x.status == 'complete'], 0.95):.0f} ms"
            ),
        )

    any_mode = modes[names[0]]
    yes = sorted(r.result.best_similarity for r in any_mode if r.answerable)
    no = sorted(r.result.best_similarity for r in any_mode if not r.answerable)
    out = [
        "# Evaluation results",
        "",
        f"Run on {datetime.now(UTC):%Y-%m-%d %H:%M} UTC. {questions} questions ({len(no)} unanswerable), "
        f"{documents} documents. Chat: `{chat}`. Judge: `{judge_name}`. Embeddings: `{settings.embedding_model}`. "
        f"Reranker: `{settings.rerank_model}` on the CPU. Similarity threshold: {settings.min_similarity}.",
        "",
        "| Measure | " + " | ".join(f"`{n}`" for n in names) + " |",
        "|---|" + "---|" * len(names),
        *(f"| {label} | " + " | ".join(cells) + " |" for label, cells in table.items()),
        "",
        "## Similarity threshold",
        "",
        "The best cosine similarity for each question, which decides whether the model is called at all.",
        "",
        f"- Answerable: lowest {yes[0]:.3f}, median {statistics.median(yes):.3f}",
        f"- Unanswerable: median {statistics.median(no):.3f}, highest {no[-1]:.3f}",
        "",
        "| Threshold | Answerable blocked | Unanswerable blocked |",
        "|---|---|---|",
        *(
            f"| {t:.2f} | {sum(s < t for s in yes)}/{len(yes)} | {sum(s < t for s in no)}/{len(no)} |"
            for t in (0.35, 0.40, 0.45, 0.50, 0.55, 0.60)
        ),
        "",
        "## How to read this",
        "",
        "- One run on one computer. With 40 answerable questions, one question moves a score by 2.5 points.",
        "- `Expected facts` is a plain text match against the labelled facts.",
        "- `Claims judged supported` comes from a small local model, not from a person. "
        "It is unreliable, so treat it as a pointer. Every verdict is in the `-judgements.jsonl` file for review.",
        "",
    ]  # fmt: skip
    return "\n".join(out)


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--retrieval-only", action="store_true", help="skip answers, takes seconds")
    parser.add_argument("--chat-model", help="compare another chat model")
    parser.add_argument("--modes", nargs="+", default=list(get_args(Mode)))
    parser.add_argument("--out", default="results", help="name of the files in evals/results")
    args = parser.parse_args()

    questions = load_questions()
    check_labels(questions)
    user_id, documents = await load_corpus()
    await rerank_scores("warm up", ["warm up"])
    chat = OllamaChat(args.chat_model)
    judge_model = OllamaChat()
    if not args.retrieval_only:
        await chat.complete([{"role": "user", "content": "Hi"}], max_tokens=1)

    modes: dict[str, list[Row]] = {}
    for mode in args.modes:
        rows = []
        for question in questions:
            async with SessionLocal() as db:
                started = time.perf_counter()
                result = await search(db, user_id, question["question"], mode)
                rows.append(Row(question, result, (time.perf_counter() - started) * 1000))
        modes[mode] = rows
        print(f"{mode}: recall@8 {recall(rows):.3f}, MRR {mrr(rows):.3f}", flush=True)
    if not args.retrieval_only:
        for mode, rows in modes.items():
            for row in rows:
                await answer(row, chat)
            print(f"{mode}: answered", flush=True)
        for mode, rows in modes.items():
            for row in rows:
                if row.status == "complete":
                    await judge(row, judge_model)
            print(f"{mode}: judged", flush=True)

    async with SessionLocal() as db:
        await db.execute(delete(User).where(User.id == user_id))
        await db.commit()

    text = report(modes, len(questions), documents, chat.model, judge_model.model)
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / f"{args.out}.md").write_text(text, encoding="utf-8", newline="\n")
    with (RESULTS / f"{args.out}-details.jsonl").open("w", encoding="utf-8", newline="\n") as file:
        for mode, rows in modes.items():
            for row in rows:
                record = {
                    "mode": mode, "id": row.question["id"], "kind": row.question["kind"],
                    "question": row.question["question"], "ranks": row.ranks(),
                    "similarity": round(row.result.best_similarity, 4), "status": row.status,
                    "facts_ok": has_facts(row) if row.answerable and row.status else None,
                    "answer": row.answer,
                }  # fmt: skip
                file.write(json.dumps(record, ensure_ascii=False) + "\n")
    if not args.retrieval_only:
        path = RESULTS / f"{args.out}-judgements.jsonl"
        with path.open("w", encoding="utf-8", newline="\n") as file:
            for mode, rows in modes.items():
                for row in rows:
                    if row.claims:
                        record = {
                            "verdict_by": f"automated: {judge_model.model}", "reviewed_by_human": False,
                            "mode": mode, "id": row.question["id"], "answer": row.answer,
                            "claims": row.claims,
                        }  # fmt: skip
                        file.write(json.dumps(record, ensure_ascii=False) + "\n")
    print(text)


if __name__ == "__main__":
    asyncio.run(main())

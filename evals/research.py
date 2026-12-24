"""Compare research mode with normal chat on 10 complex questions, using the real models.

docker compose --profile evals run --rm --entrypoint "python /evals/research.py" evals
"""

import asyncio
import json
import statistics
import time
from datetime import UTC, datetime
from typing import Any

from run import HERE, RESULTS, Row, answer, judge, load_corpus, percentile
from sqlalchemy import delete

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.models import User
from app.providers.ollama import OllamaChat
from app.research.pipeline import Report, research
from app.retrieval.search import SearchResult, search


def covered(text: str, facts: list[str]) -> list[str]:
    return [f for f in facts if f.lower() in text.lower()]


async def main() -> None:
    lines = (HERE / "complex.jsonl").read_text(encoding="utf-8").splitlines()
    questions = [json.loads(line) for line in lines if line.strip()]
    user_id, _ = await load_corpus()
    chat = OllamaChat()
    await chat.complete([{"role": "user", "content": "Hi"}], max_tokens=1)
    rows: dict[str, list[Row]] = {"chat": [], "research": []}
    rounds: list[int] = []
    limit = get_settings().research_time_limit_s
    for question in questions:
        text = question["question"]
        started = time.perf_counter()
        async with SessionLocal() as db:
            result = await search(db, user_id, text)
        row = Row(question, result, (time.perf_counter() - started) * 1000)
        await answer(row, chat)
        rows["chat"].append(row)

        steps: list[dict[str, Any]] = []

        async def on_step(step: dict[str, Any], log: list[dict[str, Any]] = steps) -> None:
            log.append(step)

        report = Report()
        started = time.perf_counter()
        await asyncio.wait_for(research(user_id, text, on_step, lambda _: None, report), limit)
        row = Row(question, SearchResult(report.sources, 1.0), 0)
        row.answer, row.cited = report.text, report.cited
        row.status = "complete" if report.found else "not_found"
        row.total_ms = (time.perf_counter() - started) * 1000
        rows["research"].append(row)
        rounds.append(max((s.get("round", 0) for s in steps), default=0))
        print(question["id"], "done", flush=True)
    for group in rows.values():
        for row in group:
            if row.status == "complete":
                await judge(row, chat)
    async with SessionLocal() as db:
        await db.execute(delete(User).where(User.id == user_id))
        await db.commit()

    def facts(group: list[Row]) -> str:
        found = sum(len(covered(r.answer, r.question["expect"])) for r in group)
        total = sum(len(r.question["expect"]) for r in group)
        return f"{found}/{total} ({100 * found / total:.0f}%)"

    def complete(group: list[Row]) -> str:
        n = sum(
            len(covered(r.answer, r.question["expect"])) == len(r.question["expect"]) for r in group
        )
        return f"{n}/{len(group)}"

    def supported(group: list[Row]) -> str:
        claims = [bool(c["supported"]) for r in group for c in r.claims]
        return f"{sum(claims)}/{len(claims)} ({100 * sum(claims) / max(len(claims), 1):.0f}%)"

    measures: list[tuple[str, Any]] = [
        ("Expected facts found", facts),
        ("Questions with every expected fact", complete),
        (
            "Distinct sources cited, mean",
            lambda g: f"{statistics.mean(len(r.cited) for r in g):.1f}",
        ),
        ("Claims judged supported (automated)", supported),
        ("Time, median", lambda g: f"{percentile([r.total_ms for r in g], 0.5) / 1000:.1f} s"),
        ("Time, slowest", lambda g: f"{max(r.total_ms for r in g) / 1000:.1f} s"),
    ]
    out = [
        "# Research mode compared with normal chat",
        "",
        f"Run on {datetime.now(UTC):%Y-%m-%d %H:%M} UTC. {len(questions)} complex questions, model `{chat.model}`. "
        f"Research used a second retrieval round on {sum(r == 2 for r in rounds)} of them.",
        "",
        "| Measure | Normal chat | Research mode |",
        "|---|---|---|",
        *(f"| {name} | {cell(rows['chat'])} | {cell(rows['research'])} |" for name, cell in measures),
        "",
        "| Question | Facts, chat | Facts, research | Missing from research |",
        "|---|---|---|---|",
    ]  # fmt: skip
    for a, b in zip(rows["chat"], rows["research"], strict=True):
        expect = a.question["expect"]
        found = covered(b.answer, expect)
        missing = ", ".join(f for f in expect if f not in found) or "-"
        out.append(
            f"| {a.question['question']} | {len(covered(a.answer, expect))}/{len(expect)} "
            f"| {len(found)}/{len(expect)} | {missing} |"
        )
    out += ["", "One run. Facts are matched as plain text. The judge is the same small local model that "
            "wrote the answers, so its verdicts are unreliable. See `research-details.jsonl`.", ""]  # fmt: skip
    (RESULTS / "research.md").write_text("\n".join(out), encoding="utf-8", newline="\n")
    with (RESULTS / "research-details.jsonl").open("w", encoding="utf-8", newline="\n") as file:
        for name, group in rows.items():
            for row in group:
                record = {"mode": name, "id": row.question["id"], "answer": row.answer,
                          "seconds": round(row.total_ms / 1000, 1), "claims": row.claims,
                          "verdict_by": f"automated: {chat.model}", "reviewed_by_human": False}  # fmt: skip
                file.write(json.dumps(record, ensure_ascii=False) + "\n")
    print("\n".join(out))


if __name__ == "__main__":
    asyncio.run(main())

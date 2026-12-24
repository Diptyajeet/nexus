import io
import json
import uuid
from typing import Any

import httpx
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen.canvas import Canvas

from app.ingestion.service import ingest


def make_pdf(pages: list[tuple[str, list[str]]]) -> bytes:
    """Each page is a heading and its lines."""
    buffer = io.BytesIO()
    canvas = Canvas(buffer, pagesize=A4)
    for heading, lines in pages:
        canvas.setFont("Helvetica-Bold", 18)
        canvas.drawString(60, 780, heading)
        canvas.setFont("Helvetica", 11)
        for i, line in enumerate(lines):
            canvas.drawString(60, 740 - i * 14, line)
        canvas.showPage()
    canvas.save()
    return buffer.getvalue()


async def upload(client: httpx.AsyncClient, name: str, content: bytes | str) -> httpx.Response:
    data = content.encode() if isinstance(content, str) else content
    return await client.post("/api/documents", content=data, headers={"X-Filename": name})


async def add_document(client: httpx.AsyncClient, name: str, content: bytes | str) -> str:
    res = await upload(client, name, content)
    assert res.status_code == 201, res.text
    document_id: str = res.json()["id"]
    await ingest(uuid.UUID(document_id))
    return document_id


async def ask(
    client: httpx.AsyncClient, question: str, conversation_id: str | None = None
) -> tuple[str, list[tuple[str, dict[str, Any]]]]:
    if conversation_id is None:
        res = await client.post("/api/conversations", json={"content": question})
        conversation_id = res.json()["id"]
    res = await client.post(
        f"/api/conversations/{conversation_id}/messages", json={"content": question}
    )
    assert res.status_code == 200, res.text
    events = []
    for block in res.text.strip().split("\n\n"):
        name, data = block.split("\n", 1)
        events.append((name.removeprefix("event: "), json.loads(data.removeprefix("data: "))))
    assert conversation_id
    return conversation_id, events

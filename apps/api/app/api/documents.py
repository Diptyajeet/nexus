import re
import uuid
from datetime import datetime
from typing import Annotated
from urllib.parse import quote, unquote

from fastapi import APIRouter, Header, HTTPException, Request, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select

from app.core.auth import CurrentUser, Db
from app.core.config import get_settings
from app.core.ratelimit import rate_limit
from app.graph.store import prune
from app.ingestion.extract import ExtractError
from app.ingestion.service import TooLargeError, file_path, save_upload
from app.models import Document
from app.workers.queue import enqueue

router = APIRouter(prefix="/documents", tags=["documents"])


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    mime: str
    status: str
    error: str | None
    page_count: int | None
    created_at: datetime


async def owned(db: Db, user: CurrentUser, document_id: uuid.UUID) -> Document:
    document = await db.scalar(
        select(Document).where(Document.id == document_id, Document.user_id == user.id)
    )
    if document is None:
        raise HTTPException(404, "Document not found.")
    return document


@router.get("")
async def list_documents(user: CurrentUser, db: Db) -> list[DocumentOut]:
    rows = await db.scalars(
        select(Document).where(Document.user_id == user.id).order_by(Document.created_at.desc())
    )
    return [DocumentOut.model_validate(d) for d in rows]


@router.post("", status_code=201)
async def upload(
    request: Request,
    response: Response,
    user: CurrentUser,
    db: Db,
    x_filename: Annotated[str, Header(max_length=2000)],
) -> DocumentOut:
    """The body is the raw file, so the size limit applies while it is still arriving."""
    settings = get_settings()
    await rate_limit("upload", str(user.id), settings.upload_limit_per_hour, 3600)
    try:
        document, created = await save_upload(db, user.id, unquote(x_filename), request.stream())
    except TooLargeError as error:
        raise HTTPException(
            413, f"This file is larger than the {settings.max_upload_mb} MB limit."
        ) from error
    except ExtractError as error:
        raise HTTPException(415, str(error)) from error
    if created:
        await enqueue("ingest_document", document.id)
    else:
        response.status_code = 200
    return DocumentOut.model_validate(document)


@router.post("/{document_id}/retry", status_code=202)
async def retry(document_id: uuid.UUID, user: CurrentUser, db: Db) -> DocumentOut:
    document = await owned(db, user, document_id)
    if document.status == "failed":
        document.status, document.error = "queued", None
        await db.commit()
        await enqueue("ingest_document", document.id)
    return DocumentOut.model_validate(document)


@router.delete("/{document_id}", status_code=204)
async def remove(document_id: uuid.UUID, user: CurrentUser, db: Db) -> None:
    document = await owned(db, user, document_id)
    path = file_path(document)
    await db.delete(document)
    await db.flush()
    await prune(db, user.id)
    await db.commit()
    path.unlink(missing_ok=True)


@router.get("/{document_id}/file")
async def download(document_id: uuid.UUID, user: CurrentUser, db: Db) -> FileResponse:
    document = await owned(db, user, document_id)
    path = file_path(document)
    if not path.exists():
        raise HTTPException(404, "The file for this document is missing.")
    # Anything but a PDF is served as plain text, so an uploaded page can never run as HTML.
    pdf = document.mime == "application/pdf"
    name = re.sub(r"[\r\n]", "", document.title)
    return FileResponse(
        path,
        media_type="application/pdf" if pdf else "text/plain; charset=utf-8",
        headers={
            "Content-Disposition": f"inline; filename*=UTF-8''{quote(name)}",
            "Cache-Control": "private, max-age=3600",
            "X-Content-Type-Options": "nosniff",
        },
    )

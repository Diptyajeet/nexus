"""Group blocks into chunks of about 500 tokens with about 12% overlap.

A chunk never crosses a page, so the page on a citation is always exact.
"""

import re
from dataclasses import dataclass

from app.core.tokens import estimate_tokens
from app.ingestion.extract import Block

TARGET = 500
OVERLAP = 60
# A new heading starts a new chunk only once the current one is worth keeping on its own.
MIN_SECTION = 80


@dataclass
class ChunkDraft:
    text: str
    page: int
    heading: str | None
    token_count: int


def _pieces(text: str) -> list[str]:
    """Cut an oversized block at sentences, then words, then characters."""
    if estimate_tokens(text) <= TARGET:
        return [text]
    for pattern in (r"(?<=[.!?])\s+|\n", r"\s+"):
        units = [u for u in re.split(pattern, text) if u]
        if len(units) > 1:
            break
    else:
        return [text[i : i + TARGET * 4] for i in range(0, len(text), TARGET * 4)]
    pieces: list[str] = []
    current = ""
    for unit in units:
        joined = f"{current} {unit}" if current else unit
        if estimate_tokens(joined) <= TARGET - OVERLAP:
            current = joined
            continue
        if current:
            pieces.append(current)
        if estimate_tokens(unit) > TARGET:
            pieces.extend(_pieces(unit))
            current = ""
        else:
            current = unit
    if current:
        pieces.append(current)
    return pieces


def _tail(text: str) -> str:
    """The last whole sentences or lines of a chunk, up to OVERLAP tokens."""
    tail = ""
    for unit in reversed(re.split(r"(?<=[.!?])\s+|\n", text)):
        joined = f"{unit} {tail}".strip()
        if estimate_tokens(joined) > OVERLAP:
            break
        tail = joined
    return tail


def chunk_blocks(blocks: list[Block]) -> list[ChunkDraft]:
    chunks: list[ChunkDraft] = []
    parts: list[str] = []
    page = 1
    heading: str | None = None  # The latest heading seen.
    label: str | None = None  # The heading the current chunk is filed under.
    fresh = False  # True once the chunk holds more than overlap from the previous one.

    def flush(overlap: bool) -> None:
        nonlocal parts, fresh
        text = "\n\n".join(parts)
        if fresh:
            chunks.append(ChunkDraft(text, page, label, estimate_tokens(text)))
        tail = _tail(text) if overlap and fresh else ""
        parts = [tail] if tail else []
        fresh = False

    for block in blocks:
        if block.page != page:
            flush(overlap=False)
            page = block.page
        if block.is_heading:
            if estimate_tokens("\n\n".join(parts)) >= MIN_SECTION:
                flush(overlap=False)
            heading = re.sub(r"^#+\s*", "", block.text)
        for piece in _pieces(block.text):
            if fresh and estimate_tokens("\n\n".join([*parts, piece])) > TARGET:
                flush(overlap=True)
            if not fresh:
                label = heading
            parts.append(piece)
            fresh = True
    flush(overlap=False)
    return chunks

"""Turn an uploaded file into blocks of text that remember their page and heading."""

import re
from dataclasses import dataclass
from pathlib import Path
from statistics import median
from typing import Any

import pdfplumber

CODE_EXTENSIONS = {
    ".py", ".js", ".jsx", ".ts", ".tsx", ".java", ".c", ".h", ".cpp", ".hpp", ".cs", ".go", ".rs",
    ".rb", ".php", ".swift", ".kt", ".scala", ".sh", ".ps1", ".sql", ".html", ".css", ".json",
    ".yaml", ".yml", ".toml",
}  # fmt: skip


class ExtractError(Exception):
    """The file cannot be used. The message is shown to the user."""


@dataclass
class Block:
    text: str
    page: int = 1
    is_heading: bool = False


def detect_mime(filename: str, path: Path) -> str:
    """Check the content as well as the extension, so a renamed file is rejected."""
    extension = Path(filename).suffix.lower()
    with path.open("rb") as file:
        head = file.read(1024)
    if not head:
        raise ExtractError("This file is empty.")
    if extension == ".pdf":
        if not head.startswith(b"%PDF-"):
            raise ExtractError("This file is named .pdf but is not a PDF.")
        return "application/pdf"
    if extension in {".md", ".markdown"}:
        mime = "text/markdown"
    elif extension == ".txt":
        mime = "text/plain"
    elif extension in CODE_EXTENSIONS:
        mime = "text/x-code"
    else:
        raise ExtractError("This file type is not supported. Use PDF, Markdown, text or code.")
    if head.startswith(b"%PDF-"):
        raise ExtractError("This file is a PDF with a different extension. Rename it to .pdf.")
    read_text(path)
    return mime


def read_text(path: Path) -> str:
    raw = path.read_bytes()
    if b"\x00" in raw:
        raise ExtractError("This file is not readable text.")
    try:
        return raw.decode("utf-8-sig").replace("\r\n", "\n")
    except UnicodeDecodeError as error:
        raise ExtractError(
            "This file is not UTF-8 text. Save it as UTF-8, then try again."
        ) from error


def extract(path: Path, mime: str) -> tuple[list[Block], int]:
    """Returns the blocks and the page count. Only PDFs have more than one page."""
    if mime == "application/pdf":
        return _pdf(path)
    text = read_text(path)
    if not text.strip():
        raise ExtractError("This file has no text in it.")
    if mime == "text/x-code":
        return [Block(part) for part in split_code(text)], 1
    return (_markdown(text) if mime == "text/markdown" else _paragraphs(text)), 1


def _paragraphs(text: str) -> list[Block]:
    return [Block(p.strip("\n")) for p in re.split(r"\n\s*\n", text) if p.strip()]


def _markdown(text: str) -> list[Block]:
    blocks: list[Block] = []
    lines: list[str] = []
    fenced = False

    def flush() -> None:
        if any(line.strip() for line in lines):
            blocks.append(Block("\n".join(lines).strip("\n")))
        lines.clear()

    for line in text.split("\n"):
        if line.lstrip().startswith(("```", "~~~")):
            fenced = not fenced
        if not fenced and re.match(r"#{1,6}\s+\S", line):
            flush()
            blocks.append(Block(line.strip(), is_heading=True))
        elif not fenced and not line.strip():
            flush()
        else:
            lines.append(line)
    flush()
    return blocks


_DEFINITION = re.compile(
    r"@\w|(?:export\s+|default\s+|public\s+|private\s+|protected\s+|internal\s+|static\s+|"
    r"abstract\s+|final\s+|async\s+|pub(?:\([a-z]+\))?\s+|unsafe\s+)*"
    r"(?:(?:def|class|function|func|fn|interface|struct|enum|trait|impl|type|module|namespace|"
    r"object|record|create)\b|(?:const|let|var)\s+\w+\s*(?::[^=]+)?=\s*(?:async\s*)?"
    r"(?:\(|function\b))",
    re.IGNORECASE,
)


def split_code(text: str) -> list[str]:
    """Split before each unindented function or class. Falls back to groups of 60 lines."""
    parts: list[list[str]] = [[]]
    previous = ""
    for line in text.split("\n"):
        if _DEFINITION.match(line) and not previous.startswith("@"):
            parts.append([])
        parts[-1].append(line)
        previous = line
    pieces: list[str] = []
    for part in parts:
        for start in range(0, len(part), 60):
            piece = "\n".join(part[start : start + 60]).strip("\n")
            if piece.strip():
                pieces.append(piece)
    return pieces


def _pdf(path: Path) -> tuple[list[Block], int]:
    pages: list[tuple[int, list[dict[str, Any]]]] = []
    try:
        with pdfplumber.open(path) as pdf:
            count = len(pdf.pages)
            for page in pdf.pages:
                pages.append((page.page_number, _pdf_lines(page)))
                page.close()  # Frees the parsed layout, which is large for long documents.
    except Exception as error:
        raise ExtractError("This PDF could not be read. It may be damaged or encrypted.") from error
    sizes = [line["size"] for _, lines in pages for line in lines for _ in range(len(line["text"]))]
    if not sizes:
        raise ExtractError("This PDF has no text in it. Scanned PDFs are not supported yet.")
    body = median(sizes)
    blocks = [b for number, lines in pages for b in _pdf_blocks(lines, number, body)]
    return blocks, count


def _pdf_lines(page: Any) -> list[dict[str, Any]]:
    lines = []
    for line in page.extract_text_lines(return_chars=True):
        text = line["text"].replace("\x00", "").strip()
        if text:
            size = median(char["size"] for char in line["chars"])
            lines.append({"text": text, "size": size, "top": line["top"], "bottom": line["bottom"]})
    return lines


def _pdf_blocks(lines: list[dict[str, Any]], page: int, body: float) -> list[Block]:
    """Larger short lines are headings. A wide vertical gap starts a new paragraph."""
    blocks: list[Block] = []
    previous: dict[str, Any] | None = None
    for line in lines:
        heading = line["size"] >= body * 1.15 and len(line["text"]) <= 150
        gap = line["top"] - previous["bottom"] if previous else 0
        joins = (
            previous is not None
            and blocks[-1].is_heading == heading
            and -line["size"] < gap < line["size"] * 0.75
        )
        if joins:
            blocks[-1].text += (" " if heading else "\n") + line["text"]
        else:
            blocks.append(Block(line["text"], page, heading))
        previous = line
    return blocks

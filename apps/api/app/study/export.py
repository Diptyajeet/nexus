from collections.abc import Sequence

from app.models import Flashcard


def to_markdown(
    title: str,
    overview: str | None,
    points: Sequence[tuple[str, int]],
    cards: Sequence[tuple[Flashcard, int]],
) -> str:
    """One document's study notes. Each point and card names the page it came from."""
    lines = [f"# {_line(title)}", ""]
    if overview:
        lines += ["## Summary", "", _line(overview), ""]
        lines += [f"- {_line(text)} (page {page})" for text, page in points]
        lines.append("")
    if cards:
        lines += ["## Flashcards", ""]
        for card, page in cards:
            lines += [f"**{_line(card.question)}**", "", f"{_line(card.answer)} (page {page})", ""]
    if len(lines) == 2:
        lines += ["No summary or flashcards have been made for this document yet.", ""]
    return "\n".join(lines)


def _line(text: str) -> str:
    return " ".join(text.split())

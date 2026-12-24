from itertools import pairwise
from pathlib import Path

import pytest

from app.core.tokens import estimate_tokens
from app.ingestion.chunk import OVERLAP, TARGET, chunk_blocks
from app.ingestion.extract import Block, ExtractError, detect_mime, extract, split_code
from tests.helpers import make_pdf


def sentences(n: int, word: str = "alpha") -> str:
    return " ".join(f"Sentence {i} about {word} says something plain." for i in range(n))


def test_chunks_stay_near_the_target_and_overlap() -> None:
    chunks = chunk_blocks([Block(sentences(40, w)) for w in ("alpha", "beta", "gamma")])
    assert len(chunks) > 2
    assert all(c.token_count <= TARGET + OVERLAP for c in chunks)
    for before, after in pairwise(chunks):
        first_sentence = after.text.split(". ")[0]
        assert first_sentence in before.text


def test_no_text_is_lost() -> None:
    text = sentences(300)
    joined = " ".join(c.text for c in chunk_blocks([Block(text)]))
    assert all(f"Sentence {i} " in joined for i in range(300))


def test_a_chunk_never_crosses_a_page() -> None:
    chunks = chunk_blocks([Block("End of page one.", 1), Block("Start of page two.", 2)])
    assert [(c.page, c.text) for c in chunks] == [
        (1, "End of page one."),
        (2, "Start of page two."),
    ]


def test_headings_label_chunks_and_carry_over_pages() -> None:
    chunks = chunk_blocks(
        [
            Block("# Setup", is_heading=True),
            Block(sentences(15)),
            Block("## Usage", is_heading=True),
            Block(sentences(15, "usage")),
            Block(sentences(5, "more"), page=2),
        ]
    )
    assert [c.heading for c in chunks] == ["Setup", "Usage", "Usage"]


def test_text_without_spaces_is_still_split() -> None:
    chunks = chunk_blocks([Block("x" * 9000)])
    assert all(c.token_count <= TARGET for c in chunks)
    assert sum(c.text.count("x") for c in chunks) >= 9000


def test_token_estimate_is_never_zero_for_text() -> None:
    assert estimate_tokens("a") >= 1


def test_code_splits_at_definitions() -> None:
    python = "import os\n\n@cache\ndef one():\n    return 1\n\nclass Two:\n    def m(self): ...\n"
    parts = split_code(python)
    assert [p.split("\n")[0] for p in parts] == ["import os", "@cache", "class Two:"]
    script = "const a = 1\nexport const go = async () => {\n}\nexport function stop() {}\n"
    assert len(split_code(script)) == 3
    assert len(split_code("\n".join(f"x{i} = {i}" for i in range(150)))) == 3


@pytest.mark.parametrize(
    ("name", "data"),
    [
        ("a.pdf", b"not a pdf"),
        ("a.txt", b"%PDF-1.7 renamed"),
        ("a.txt", b"binary\x00data"),
        ("a.md", b"\xff\xfe\xfa"),
        ("a.exe", b"MZ"),
        ("a.txt", b""),
    ],
)
def test_content_must_match_the_extension(tmp_path: Path, name: str, data: bytes) -> None:
    path = tmp_path / "stored"
    path.write_bytes(data)
    with pytest.raises(ExtractError):
        detect_mime(name, path)


def test_pdf_pages_and_headings(tmp_path: Path) -> None:
    path = tmp_path / "stored"
    path.write_bytes(make_pdf([("Intro", ["First page body."]), ("Method", ["Second body."])]))
    blocks, pages = extract(path, "application/pdf")
    assert pages == 2
    assert [(b.page, b.text, b.is_heading) for b in blocks] == [
        (1, "Intro", True),
        (1, "First page body.", False),
        (2, "Method", True),
        (2, "Second body.", False),
    ]


def test_pdf_without_text_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "stored"
    path.write_bytes(make_pdf([("", [])]))
    with pytest.raises(ExtractError, match="Scanned PDFs are not supported yet"):
        extract(path, "application/pdf")

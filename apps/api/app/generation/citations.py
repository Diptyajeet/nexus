import re

# Matches [1] and [1, 2]. A following "(" means a Markdown link, which is not a citation.
_MARKER = re.compile(r"[ \t]*\[(\d{1,3}(?:\s*,\s*\d{1,3})*)\](?!\()")


def clean_citations(answer: str, source_count: int) -> tuple[str, list[int]]:
    """Remove markers that match no supplied source.

    Returns the cleaned answer and the valid markers in order of first use. This proves that a
    cited source exists. It does not prove that the source supports the claim.
    """
    used: list[int] = []

    def replace(match: re.Match[str]) -> str:
        numbers = [int(n) for n in match.group(1).split(",")]
        valid = [n for n in dict.fromkeys(numbers) if 1 <= n <= source_count]
        used.extend(n for n in valid if n not in used)
        if not valid:
            return ""
        space = re.match(r"[ \t]*", match.group(0))
        return (space.group(0) if space else "") + "".join(f"[{n}]" for n in valid)

    return _MARKER.sub(replace, answer).strip(), used

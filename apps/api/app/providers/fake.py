"""Deterministic providers for CI and tests. They need no model, GPU or network."""

import hashlib
import json
import math
import re
from collections.abc import AsyncIterator
from typing import Any

from app.core.config import get_settings
from app.providers.base import ChatMessage


class FakeEmbedding:
    """Hashed bag of words: texts that share words get similar vectors."""

    model = "fake-embedding"

    async def embed(self, texts: list[str]) -> list[list[float]]:
        return [self._one(text) for text in texts]

    def _one(self, text: str) -> list[float]:
        dim = get_settings().embedding_dim
        vector = [0.0] * dim
        for word in re.findall(r"[a-z0-9]{3,}", text.lower()):
            vector[int(hashlib.md5(word.encode()).hexdigest(), 16) % dim] += 1.0
        norm = math.sqrt(sum(v * v for v in vector))
        if norm == 0:
            vector[0] = norm = 1.0
        return [v / norm for v in vector]


class FakeChat:
    """Answers with the first source and cites it. [99] checks that bad markers are removed."""

    model = "fake-chat"

    async def stream(
        self, messages: list[ChatMessage], *, max_tokens: int | None = None
    ) -> AsyncIterator[str]:
        for word in re.findall(r"\S+\s*", self._answer(messages)):
            yield word

    async def complete(
        self,
        messages: list[ChatMessage],
        *,
        schema: dict[str, Any] | None = None,
        max_tokens: int | None = None,
    ) -> str:
        return json.dumps(_example(schema, schema)) if schema else self._answer(messages)

    def _answer(self, messages: list[ChatMessage]) -> str:
        return "The sources describe this directly [1]. An invented source is removed [99]."


def _example(node: dict[str, Any], root: dict[str, Any]) -> Any:
    """The smallest value that fits a JSON schema. Numbers are 1, so sources point at [1]."""
    if "$ref" in node:
        node = root["$defs"][node["$ref"].rsplit("/", 1)[-1]]
    if "enum" in node:
        return node["enum"][0]
    match node.get("type"):
        case "object":
            return {name: _example(sub, root) for name, sub in node["properties"].items()}
        case "array":
            return [_example(node["items"], root) for _ in range(max(node.get("minItems", 0), 1))]
        case "integer" | "number":
            return 1
        case "boolean":
            return True
    return f"Example {node.get('title', 'text').lower()}"

from collections.abc import AsyncIterator
from typing import Any, Protocol, TypedDict


class ChatMessage(TypedDict):
    role: str
    content: str


class ProviderError(Exception):
    """The model server is unreachable or refused the request. The message is safe to show."""


class ChatProvider(Protocol):
    model: str

    def stream(
        self, messages: list[ChatMessage], *, max_tokens: int | None = None
    ) -> AsyncIterator[str]: ...

    async def complete(
        self,
        messages: list[ChatMessage],
        *,
        schema: dict[str, Any] | None = None,
        max_tokens: int | None = None,
    ) -> str: ...


class EmbeddingProvider(Protocol):
    model: str

    async def embed(self, texts: list[str]) -> list[list[float]]: ...

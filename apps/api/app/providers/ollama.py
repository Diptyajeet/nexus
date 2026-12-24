import json
from collections.abc import AsyncIterator
from typing import Any

import httpx

from app.core.config import get_settings
from app.providers.base import ChatMessage, ProviderError

# Loading a model can take a while, so reads are allowed far longer than connects.
_TIMEOUT = httpx.Timeout(300, connect=5)


def _explain(error: httpx.HTTPError, model: str) -> ProviderError:
    if isinstance(error, httpx.HTTPStatusError):
        if error.response.status_code == 404:
            return ProviderError(f"The model {model} is not installed. Run: ollama pull {model}")
        return ProviderError(f"Ollama returned an error ({error.response.status_code}).")
    if isinstance(error, httpx.ReadTimeout):
        return ProviderError("Ollama took too long to answer.")
    return ProviderError("Ollama is offline. Start it, then try again.")


class OllamaChat:
    def __init__(self, model: str | None = None) -> None:
        self.settings = get_settings()
        self.model = model or self.settings.chat_model

    def _body(
        self, messages: list[ChatMessage], stream: bool, max_tokens: int | None
    ) -> dict[str, Any]:
        return {
            "model": self.model,
            "messages": messages,
            "stream": stream,
            "think": False,
            "keep_alive": "30m",
            "options": {
                # Set explicitly: Ollama can silently cut a prompt that exceeds its default.
                "num_ctx": self.settings.context_length,
                "num_predict": max_tokens or self.settings.max_output_tokens,
                "temperature": 0.2,
            },
        }

    def _use_fallback(self, error: httpx.HTTPError) -> bool:
        """Switch to the smaller model when the main one is not installed. True if it switched."""
        missing = isinstance(error, httpx.HTTPStatusError) and error.response.status_code == 404
        if not missing or self.model != self.settings.chat_model:
            return False
        self.model = self.settings.fallback_chat_model
        return self.model != self.settings.chat_model

    async def stream(
        self, messages: list[ChatMessage], *, max_tokens: int | None = None
    ) -> AsyncIterator[str]:
        url = f"{self.settings.ollama_base_url}/api/chat"
        try:
            async with (
                httpx.AsyncClient(timeout=_TIMEOUT) as client,
                client.stream("POST", url, json=self._body(messages, True, max_tokens)) as res,
            ):
                res.raise_for_status()
                async for line in res.aiter_lines():
                    if not line:
                        continue
                    data = json.loads(line)
                    if data.get("error"):
                        raise ProviderError("Ollama stopped with an error while answering.")
                    if text := data.get("message", {}).get("content"):
                        yield text
        except httpx.HTTPError as error:
            wanted = self.model
            if not self._use_fallback(error):
                raise _explain(error, wanted) from error
        else:
            return
        async for text in self.stream(messages, max_tokens=max_tokens):
            yield text

    async def complete(
        self,
        messages: list[ChatMessage],
        *,
        schema: dict[str, Any] | None = None,
        max_tokens: int | None = None,
    ) -> str:
        body = self._body(messages, False, max_tokens)
        if schema:
            body["format"] = schema
        try:
            async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
                res = await client.post(f"{self.settings.ollama_base_url}/api/chat", json=body)
                res.raise_for_status()
        except httpx.HTTPError as error:
            wanted = self.model
            if self._use_fallback(error):
                return await self.complete(messages, schema=schema, max_tokens=max_tokens)
            raise _explain(error, wanted) from error
        return str(res.json()["message"]["content"])


class OllamaEmbedding:
    def __init__(self) -> None:
        self.settings = get_settings()
        self.model = self.settings.embedding_model

    async def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        try:
            async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
                res = await client.post(
                    f"{self.settings.ollama_base_url}/api/embed",
                    json={"model": self.model, "input": texts},
                )
                res.raise_for_status()
        except httpx.HTTPError as error:
            raise _explain(error, self.model) from error
        vectors: list[list[float]] = res.json()["embeddings"]
        if len(vectors) != len(texts) or len(vectors[0]) != self.settings.embedding_dim:
            raise ProviderError(f"{self.model} returned embeddings with an unexpected shape.")
        return vectors

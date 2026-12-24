import json

import httpx
import pytest

from app.providers import ProviderError
from app.providers.ollama import OllamaChat, OllamaEmbedding

RealClient = httpx.AsyncClient


def serve(monkeypatch: pytest.MonkeyPatch, installed: set[str]) -> list[dict]:  # type: ignore[type-arg]
    seen: list[dict] = []  # type: ignore[type-arg]

    def handle(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        seen.append(body)
        if body["model"] not in installed:
            return httpx.Response(404, json={"error": "model not found"})
        return httpx.Response(200, text=json.dumps({"message": {"content": "Hi"}}) + "\n")

    transport = httpx.MockTransport(handle)
    monkeypatch.setattr(httpx, "AsyncClient", lambda **_: RealClient(transport=transport))
    return seen


async def test_context_length_is_always_sent(monkeypatch: pytest.MonkeyPatch) -> None:
    seen = serve(monkeypatch, {"qwen3:14b"})
    assert await OllamaChat().complete([{"role": "user", "content": "x"}]) == "Hi"
    assert seen[0]["options"]["num_ctx"] == 8192
    assert seen[0]["think"] is False


async def test_missing_model_uses_the_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    serve(monkeypatch, {"qwen3:8b"})
    chat = OllamaChat()
    assert [t async for t in chat.stream([{"role": "user", "content": "x"}])] == ["Hi"]
    assert chat.model == "qwen3:8b"
    assert await OllamaChat().complete([{"role": "user", "content": "x"}]) == "Hi"


async def test_no_model_at_all_explains_the_fix(monkeypatch: pytest.MonkeyPatch) -> None:
    serve(monkeypatch, set())
    with pytest.raises(ProviderError, match="ollama pull"):
        await OllamaChat().complete([{"role": "user", "content": "x"}])


@pytest.mark.ollama
async def test_real_models_answer() -> None:
    """Run with: uv run pytest -m ollama. Needs OLLAMA_BASE_URL=http://127.0.0.1:11434."""
    [vector] = await OllamaEmbedding().embed(["harbour"])
    assert len(vector) == 1024
    reply = await OllamaChat().complete([{"role": "user", "content": "Reply with the word yes."}])
    assert "yes" in reply.lower()

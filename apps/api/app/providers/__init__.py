from app.core.config import get_settings
from app.providers.base import ChatMessage, ChatProvider, EmbeddingProvider, ProviderError
from app.providers.fake import FakeChat, FakeEmbedding
from app.providers.ollama import OllamaChat, OllamaEmbedding

__all__ = [
    "ChatMessage",
    "ChatProvider",
    "EmbeddingProvider",
    "ProviderError",
    "get_chat",
    "get_embedder",
]


def get_chat() -> ChatProvider:
    return FakeChat() if get_settings().provider == "fake" else OllamaChat()


def get_embedder() -> EmbeddingProvider:
    return FakeEmbedding() if get_settings().provider == "fake" else OllamaEmbedding()

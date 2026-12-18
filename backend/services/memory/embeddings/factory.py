"""
Saki Phase 2.2 - Embedding Provider Factory
Resolves the active local embedding provider according to configuration,
environment availability, and privacy policy.
Strictly disallows cloud embedding fallbacks.
"""

import os
from typing import Optional

from backend.services.memory.embeddings.base import BaseEmbeddingProvider
from backend.services.memory.embeddings.local_deterministic import DeterministicLocalEmbeddingProvider
from backend.services.memory.embeddings.ollama_embedding import OllamaEmbeddingProvider


_cached_provider: Optional[BaseEmbeddingProvider] = None


def get_embedding_provider(provider_type: Optional[str] = None, force_refresh: bool = False) -> BaseEmbeddingProvider:
    """
    Returns the configured local embedding provider singleton.
    Provider type options:
    - 'local' or 'deterministic': In-process high-speed deterministic engine (default for sandboxes/tests).
    - 'ollama': Local Ollama embedding service (e.g. nomic-embed-text or bge-small).
    - 'auto': Attempts Ollama if healthy; otherwise falls back to local in-process engine.
    """
    global _cached_provider
    if _cached_provider is not None and not force_refresh and provider_type is None:
        return _cached_provider

    chosen = provider_type or os.environ.get("EMBEDDING_PROVIDER", "auto").lower()

    if chosen == "ollama":
        model = os.environ.get("OLLAMA_EMBEDDING_MODEL", "nomic-embed-text")
        base_url = os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434")
        provider = OllamaEmbeddingProvider(model_name=model, base_url=base_url)
    elif chosen in ("local", "deterministic"):
        dims = int(os.environ.get("EMBEDDING_DIMENSIONS", "384"))
        provider = DeterministicLocalEmbeddingProvider(model_name="saki-local-embed-384", dimensions=dims)
    else:  # 'auto'
        model = os.environ.get("OLLAMA_EMBEDDING_MODEL", "nomic-embed-text")
        base_url = os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434")
        ollama_candidate = OllamaEmbeddingProvider(model_name=model, base_url=base_url)
        if ollama_candidate.is_available():
            provider = ollama_candidate
        else:
            dims = int(os.environ.get("EMBEDDING_DIMENSIONS", "384"))
            provider = DeterministicLocalEmbeddingProvider(model_name="saki-local-embed-384", dimensions=dims)

    _cached_provider = provider
    return provider


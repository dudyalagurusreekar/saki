"""
Saki Phase 2.2 - Embeddings Subsystem Package
"""

from backend.services.memory.embeddings.base import (
    BaseEmbeddingProvider,
    EmbeddingResult,
    EmbeddingStatus,
    l2_normalize
)
from backend.services.memory.embeddings.local_deterministic import (
    DeterministicLocalEmbeddingProvider
)
from backend.services.memory.embeddings.ollama_embedding import (
    OllamaEmbeddingProvider
)
from backend.services.memory.embeddings.factory import (
    get_embedding_provider
)

__all__ = [
    "BaseEmbeddingProvider",
    "EmbeddingResult",
    "EmbeddingStatus",
    "l2_normalize",
    "DeterministicLocalEmbeddingProvider",
    "OllamaEmbeddingProvider",
    "get_embedding_provider"
]


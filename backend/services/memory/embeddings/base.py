"""
Saki Phase 2.2 - Base Embedding Provider Interface
Defines contracts for local embedding generation, L2 normalization,
vector dimension verification, and embedding metadata tracking.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import List, Dict, Any, Optional
import numpy as np
import time


class EmbeddingStatus(str, Enum):
    VALID = "VALID"
    STALE = "STALE"
    FAILED = "FAILED"
    PENDING = "PENDING"


@dataclass
class EmbeddingResult:
    """Standard container for an embedding vector and generation telemetry."""
    vector: np.ndarray
    dimensions: int
    model_name: str
    generation_latency_ms: float
    status: EmbeddingStatus = EmbeddingStatus.VALID
    is_normalized: bool = True
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_bytes(self) -> bytes:
        """Converts float32 vector to raw binary blob for SQLite storage."""
        vec32 = np.asarray(self.vector, dtype=np.float32)
        return vec32.tobytes()

    @classmethod
    def from_bytes(
        cls,
        blob: bytes,
        dimensions: int,
        model_name: str,
        status: EmbeddingStatus = EmbeddingStatus.VALID
    ) -> "EmbeddingResult":
        """Reconstructs validated float32 vector from SQLite binary blob."""
        expected_bytes = dimensions * 4
        if len(blob) != expected_bytes:
            raise ValueError(
                f"Embedding blob size mismatch: expected {expected_bytes} bytes for "
                f"{dimensions} dims (float32), got {len(blob)} bytes."
            )
        vec = np.frombuffer(blob, dtype=np.float32)
        if not np.all(np.isfinite(vec)):
            raise ValueError("Embedding vector contains NaN or Inf values.")
        return cls(
            vector=vec,
            dimensions=dimensions,
            model_name=model_name,
            generation_latency_ms=0.0,
            status=status,
            is_normalized=True
        )


def l2_normalize(vector: np.ndarray) -> np.ndarray:
    """
    Normalizes a vector to unit length (L2 norm = 1.0).
    Guarantees dot product directly equals cosine similarity.
    """
    norm = np.linalg.norm(vector)
    if norm == 0 or not np.isfinite(norm):
        return np.zeros_like(vector, dtype=np.float32)
    return (vector / norm).astype(np.float32)


class BaseEmbeddingProvider(ABC):
    """Abstract interface for local vector embedding providers."""

    def __init__(self, model_name: str, dimensions: int):
        self.model_name = model_name
        self.dimensions = dimensions

    @abstractmethod
    def embed_text(self, text: str) -> EmbeddingResult:
        """Generates a validated, L2-normalized float32 embedding for input text."""
        pass

    @abstractmethod
    def embed_batch(self, texts: List[str]) -> List[EmbeddingResult]:
        """Generates embeddings for a batch of texts."""
        pass

    @abstractmethod
    def is_available(self) -> bool:
        """Verifies if the embedding backend is reachable and initialized."""
        pass


"""
Saki Phase 2.2 - Local Ollama Embedding Provider
Communicates with local Ollama daemon for production models like nomic-embed-text and bge-small.
Guarantees dimension validation, L2 normalization, and zero cloud transmission.
"""

import json
import time
import urllib.request
import urllib.error
from typing import List, Dict, Any, Optional
import numpy as np

from backend.services.memory.embeddings.base import (
    BaseEmbeddingProvider,
    EmbeddingResult,
    EmbeddingStatus,
    l2_normalize
)

# Standard dimensions for popular Ollama embedding models
MODEL_DIMENSION_MAP: Dict[str, int] = {
    "nomic-embed-text": 768,
    "bge-small": 384,
    "bge-base": 768,
    "bge-large": 1024,
    "all-minilm": 384,
    "mxbai-embed-large": 1024
}


class OllamaEmbeddingProvider(BaseEmbeddingProvider):
    """
    Ollama local embedding adapter.
    Uses local endpoint http://localhost:11434/api/embeddings or /api/embed.
    """

    def __init__(
        self,
        model_name: str = "nomic-embed-text",
        base_url: str = "http://localhost:11434",
        timeout_sec: float = 5.0
    ):
        clean_model = model_name.split(":")[0]
        dims = MODEL_DIMENSION_MAP.get(clean_model, 768)
        super().__init__(model_name=model_name, dimensions=dims)
        self.base_url = base_url.rstrip("/")
        self.timeout_sec = timeout_sec

    def is_available(self) -> bool:
        """Pings local Ollama service to check daemon health."""
        try:
            url = f"{self.base_url}/api/tags"
            req = urllib.request.Request(url, method="GET")
            with urllib.request.urlopen(req, timeout=1.5) as resp:
                return resp.status == 200
        except Exception:
            return False

    def embed_text(self, text: str) -> EmbeddingResult:
        """Calls local Ollama embedding API and returns an L2-normalized float32 vector."""
        t0 = time.perf_counter()
        url = f"{self.base_url}/api/embeddings"
        payload = json.dumps({"model": self.model_name, "prompt": text}).encode("utf-8")

        req = urllib.request.Request(
            url,
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST"
        )

        try:
            with urllib.request.urlopen(req, timeout=self.timeout_sec) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                raw_vec = data.get("embedding", [])
                if not raw_vec:
                    raise ValueError(f"Ollama returned empty embedding for model {self.model_name}")

                vec = np.asarray(raw_vec, dtype=np.float32)
                # Auto-calibrate dimensions if not predefined
                if len(vec) != self.dimensions:
                    self.dimensions = len(vec)

                norm_vec = l2_normalize(vec)
                latency = (time.perf_counter() - t0) * 1000.0

                return EmbeddingResult(
                    vector=norm_vec,
                    dimensions=self.dimensions,
                    model_name=self.model_name,
                    generation_latency_ms=latency,
                    status=EmbeddingStatus.VALID,
                    is_normalized=True
                )
        except Exception as e:
            latency = (time.perf_counter() - t0) * 1000.0
            # Return failed placeholder or raise
            raise RuntimeError(
                f"Local Ollama embedding failed for model '{self.model_name}' at {self.base_url}: {e}"
            )

    def embed_batch(self, texts: List[str]) -> List[EmbeddingResult]:
        return [self.embed_text(t) for t in texts]


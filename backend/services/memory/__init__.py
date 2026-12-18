"""
Saki Phase 2.2 - Persistent & Semantic Memory Package
"""

from backend.services.memory.connection import (
    DatabaseConnectionManager,
    db_manager
)
from backend.services.memory.models import (
    MemoryRecord,
    MemoryType,
    MemoryStatus,
    PrivacyLevel,
    SourceType,
    MemorySearchFilter,
    MemoryConflictRecord,
    MemoryAuditRecord,
    ConversationSummaryRecord,
    compute_canonical_hash
)
from backend.services.memory.repository import (
    SQLiteMemoryRepository,
    sanitize_fts5_query
)
from backend.services.memory.migrator import (
    MemoryMigrator,
    MigrationReport,
    MigrationSampleCheck,
    compute_file_sha256
)
from backend.services.memory.embeddings import (
    BaseEmbeddingProvider,
    EmbeddingResult,
    EmbeddingStatus,
    l2_normalize,
    DeterministicLocalEmbeddingProvider,
    OllamaEmbeddingProvider,
    get_embedding_provider
)
from backend.services.memory.retrieval import (
    RetrievalMethod,
    HybridRetrievalConfig,
    RetrievalResultItem,
    MemoryRetrievalEngine
)
from backend.services.memory.shadow import (
    ShadowComparisonReport,
    ShadowMemoryEvaluator,
    shadow_evaluator
)
from backend.services.memory.benchmark import (
    MemoryRetrievalBenchmark,
    BenchmarkModeScore,
    BenchmarkQueryTestCase
)

__all__ = [
    "DatabaseConnectionManager",
    "db_manager",
    "MemoryRecord",
    "MemoryType",
    "MemoryStatus",
    "PrivacyLevel",
    "SourceType",
    "MemorySearchFilter",
    "MemoryConflictRecord",
    "MemoryAuditRecord",
    "ConversationSummaryRecord",
    "compute_canonical_hash",
    "SQLiteMemoryRepository",
    "sanitize_fts5_query",
    "MemoryMigrator",
    "MigrationReport",
    "MigrationSampleCheck",
    "compute_file_sha256",
    "BaseEmbeddingProvider",
    "EmbeddingResult",
    "EmbeddingStatus",
    "l2_normalize",
    "DeterministicLocalEmbeddingProvider",
    "OllamaEmbeddingProvider",
    "get_embedding_provider",
    "RetrievalMethod",
    "HybridRetrievalConfig",
    "RetrievalResultItem",
    "MemoryRetrievalEngine",
    "ShadowComparisonReport",
    "ShadowMemoryEvaluator",
    "shadow_evaluator",
    "MemoryRetrievalBenchmark",
    "BenchmarkModeScore",
    "BenchmarkQueryTestCase"
]


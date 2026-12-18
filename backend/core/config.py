import os
from dotenv import load_dotenv

# Load local environment variables from .env file at startup
load_dotenv()

class Settings:
    """
    Central configuration for the entire backend system.
    Modify values here instead of hardcoding elsewhere.
    """

    # -------------------------
    # APP INFO
    # -------------------------
    APP_NAME = "Saki AI"
    VERSION = "1.0"

    # Project workspace root (auto-detected from config location)
    WORKSPACE_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))))  

    # Frontend origin for CORS
    FRONTEND_ORIGIN = "http://localhost:3000"

    # -------------------------
    # PRIVACY CONTROL
    # -------------------------
    # HIGH → fully private (no external calls)
    # MEDIUM → safe external usage (recommended)
    # LOW → unrestricted
    PRIVACY_MODE = "MEDIUM"

    # -------------------------
    # MODELS (Saki Local Model Orchestrator)
    # -------------------------
    MODEL_PHI3 = "phi3:latest"
    MODEL_HERMES = "nous-hermes2:latest"
    MODEL_QWEN3 = "qwen3:8b"
    MODEL_QWEN = "qwen3:8b"
    MODEL_CODER = "qwen2.5-coder:7b"
    MODEL_GEMMA = "gemma3:4b"

    # Backward compatibility fallbacks
    MODEL_FAST = "phi3:latest"
    MODEL_EMO = "nous-hermes2:latest"
    MODEL_DEFAULT = "qwen3:8b"

    # Model Idle Timeout in seconds (for unloading)
    MODEL_KEEP_ALIVE_SESSION = "5m"
    MODEL_KEEP_ALIVE_UNLOAD = "0s"

    # -------------------------
    # STABLE CORE TRANSLATION FLOW
    # Native multilingual local LLM inference is preferred by default; translation fallback
    # can be re-enabled explicitly via ENABLE_TRANSLATION=true.
    # -------------------------
    ENABLE_TRANSLATION = os.environ.get("ENABLE_TRANSLATION", "false").lower() in ("true", "1", "yes")
    # Benchmark-verified per-language local LLM defaults (en uses SakiModelOrchestrator task routing)
    TRANSLATION_MODEL = os.environ.get("TRANSLATION_MODEL", "gemma3:4b")
    SAKI_LLM_TE = os.environ.get("SAKI_LLM_TE", "gemma3:4b")
    SAKI_LLM_KN = os.environ.get("SAKI_LLM_KN", "qwen3:8b")

    # -------------------------
    # MEMORY CONTROL & PHASE 2.3 CANARY
    # -------------------------
    MAX_MEMORY = 10
    MAX_DURABLE_MEMORIES = 300
    MEMORY_CONTEXT_LIMIT = 6
    SAKI_MEMORY_BACKEND: str = os.environ.get("SAKI_MEMORY_BACKEND", "json").lower().strip()
    CANARY_SESSION_PREFIXES: list[str] = ["canary", "test_canary", "qa_canary", "eval_canary"]

    @property
    def active_memory_backend(self) -> str:
        """Returns validated active memory backend: 'json', 'sqlite', or 'canary'. Default is 'json'."""
        backend = (self.SAKI_MEMORY_BACKEND or "json").lower().strip()
        if backend not in {"json", "sqlite", "canary"}:
            return "json"
        return backend


    # -------------------------
    # AUDIO, VAD & TTS
    # -------------------------
    VAD_SILENCE_TIMEOUT_MS = 2000
    VAD_SPEECH_THRESHOLD = 0.015
    SAKI_TTS_VOICE_EN = "af_heart"
    SAKI_TTS_VOICE_TE = "te_saki"
    SAKI_TTS_VOICE_KN = "kn_saki"
    SAKI_TTS_SPEED_EN = 1.0
    SAKI_TTS_SPEED_TE = 1.0
    SAKI_TTS_SPEED_KN = 1.0

    # -------------------------
    # API KEYS & EXTERNAL PROVIDERS
    # -------------------------
    NEWS_API_KEY = "your_news_api_key_here"
    
    # Provider Orchestration & Reliability (Local-First Offline Defaults)
    PRIMARY_PROVIDER = os.environ.get("PRIMARY_PROVIDER", "ollama")
    FALLBACK_PROVIDER = os.environ.get("FALLBACK_PROVIDER", "none")
    ENABLE_FALLBACK = os.environ.get("ENABLE_FALLBACK", "false").lower() in ("true", "1", "yes")
    OLLAMA_BASE_URL = os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434")
    OLLAMA_CONNECT_TIMEOUT = float(os.environ.get("OLLAMA_CONNECT_TIMEOUT", "2.0"))
    OLLAMA_REQUEST_TIMEOUT = float(os.environ.get("OLLAMA_REQUEST_TIMEOUT", "30.0"))
    GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
    GEMINI_TIMEOUT_SEC = float(os.environ.get("GEMINI_TIMEOUT_SEC", "25.0"))
    MAX_CONTEXT_TURNS = int(os.environ.get("MAX_CONTEXT_TURNS", "8"))
    MAX_CONTEXT_TOKENS = int(os.environ.get("MAX_CONTEXT_TOKENS", "2048"))
    LOCAL_ONLY_MODE = os.environ.get("LOCAL_ONLY_MODE", "true").lower() in ("true", "1", "yes")
    ALLOW_CLOUD_FALLBACK = os.environ.get("ALLOW_CLOUD_FALLBACK", "false").lower() in ("true", "1", "yes")
    CIRCUIT_BREAKER_MAX_FAILURES = int(os.environ.get("CIRCUIT_BREAKER_MAX_FAILURES", "3"))
    CIRCUIT_BREAKER_RESET_TIMEOUT = float(os.environ.get("CIRCUIT_BREAKER_RESET_TIMEOUT", "30.0"))

    # Controlled External Intelligence & Web Provider (disabled by default in local-only mode)
    GEMINI_API_KEY = os.environ.get(
        "GEMINI_API_KEY", 
        "your_gemini_api_key_here"
    )
    GEMINI_SEARCH_MODEL = os.environ.get("GEMINI_SEARCH_MODEL", "gemini-2.5-flash")
    SEARCH_PROVIDER = os.environ.get("SEARCH_PROVIDER", "none")  # "none", "gemini", "duckduckgo", "hybrid"
    ENABLE_GEMINI_SEARCH = os.environ.get("ENABLE_GEMINI_SEARCH", "false").lower() in ("true", "1", "yes")

    @classmethod
    def validate_config(cls) -> dict:
        """Validates provider settings and model availability."""
        issues = []
        primary = os.environ.get("PRIMARY_PROVIDER", "ollama").lower()
        if primary not in ("ollama", "gemini", "mock"):
            issues.append(f"Unknown PRIMARY_PROVIDER: '{primary}'. Supported: ['ollama', 'gemini', 'mock']")
        fallback = os.environ.get("FALLBACK_PROVIDER", cls.FALLBACK_PROVIDER).lower()
        if fallback not in ("ollama", "gemini", "mock", "none"):
            issues.append(f"Unknown FALLBACK_PROVIDER: '{fallback}'. Supported: ['ollama', 'gemini', 'mock', 'none']")

        gemini_key = os.environ.get("GEMINI_API_KEY", "")
        gemini_configured = bool(gemini_key and gemini_key != "your_gemini_api_key_here" and len(gemini_key) > 8)
        if (primary == "gemini" or (fallback == "gemini" and cls.ALLOW_CLOUD_FALLBACK)) and not gemini_configured:
            issues.append("Gemini is configured as active provider, but GEMINI_API_KEY is missing or invalid.")
            
        return {
            "valid": len(issues) == 0,
            "issues": issues,
            "primary_provider": primary,
            "fallback_provider": fallback,
            "gemini_configured": gemini_configured
        }

    # -------------------------
    # EMOTIONAL SUPPORT & HERMES ACTIVATION THRESHOLDS
    # -------------------------
    HERMES_SUPPORT_HIGH_THRESHOLD: float = 0.70
    HERMES_SUPPORT_MODERATE_THRESHOLD: float = 0.50
    HERMES_SUPPORT_LOW_THRESHOLD: float = 0.30
    HERMES_UNCERTAINTY_FALLBACK_MODEL: str = "qwen3:8b"

    # -------------------------
    # LOCAL MULTILINGUAL TTS VOICE CONFIGURATION (Sprint 7)
    # -------------------------
    SAKI_TTS_VOICE_EN: str = os.environ.get("SAKI_TTS_VOICE_EN", "af_heart")
    SAKI_TTS_VOICE_TE: str = os.environ.get("SAKI_TTS_VOICE_TE", "te_saki")
    SAKI_TTS_VOICE_KN: str = os.environ.get("SAKI_TTS_VOICE_KN", "kn_saki")
    SAKI_TTS_SPEED_EN: float = float(os.environ.get("SAKI_TTS_SPEED_EN", "1.0"))
    SAKI_TTS_SPEED_TE: float = float(os.environ.get("SAKI_TTS_SPEED_TE", "1.0"))
    SAKI_TTS_SPEED_KN: float = float(os.environ.get("SAKI_TTS_SPEED_KN", "1.0"))

    # -------------------------
    # CENTRAL AVATAR & CANDIDATE ANIMATION CONFIGURATION (Phase 8E)
    # Candidate GLB + SAKI_* animations are enabled only in non-production environments.
    # -------------------------
    SAKI_ENV: str = os.environ.get("SAKI_ENV", "development").lower().strip()
    USE_CANDIDATE_AVATAR: bool = (
        SAKI_ENV != "production"
        and os.environ.get("SAKI_USE_CANDIDATE_AVATAR", "true").lower() in ("true", "1", "yes")
    )
    AVATAR_ANIMATION_LIBRARY: str = (
        "canonical"
        if SAKI_ENV == "production"
        else os.environ.get(
            "SAKI_ANIMATION_LIBRARY",
            "saki" if USE_CANDIDATE_AVATAR else "canonical",
        ).lower().strip()
    )

    @property
    def use_saki_animation_library(self) -> bool:
        """Authoritative central switch for native SAKI_* command emission."""
        return (
            self.SAKI_ENV != "production"
            and self.USE_CANDIDATE_AVATAR
            and self.AVATAR_ANIMATION_LIBRARY == "saki"
        )


# Global settings instance
settings = Settings()


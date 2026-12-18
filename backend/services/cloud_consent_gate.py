"""
Saki Explicit Privacy Consent Gate (Phase 4 & Phase 8)
====================================================
Default cloud permission: DENIED.
Before any outbound Gemini request:
1. Explains why local processing (Ollama / local RAG / OS clock) is insufficient.
2. Identifies provider ("gemini") and exact tools ("google_search", "google_maps", etc.).
3. Displays the exact sanitized payload to be transmitted.
4. Explicitly excludes unrelated conversation history, private durable memory, raw mic audio, and secrets.
5. Waits for explicit approval; if declined, cancels external transmission with zero HTTP calls.
"""

import hashlib
import json
import logging
import threading
import time
import uuid
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

from backend.core.privacy import PrivacyPolicyEngine
from backend.services.capability_router import CapabilityRouteDecision

consent_audit_logger = logging.getLogger("saki.consent_audit")

EXCLUDED_BY_DEFAULT = [
    "unrelated_conversation_history",
    "private_durable_memory",
    "raw_microphone_audio",
    "secrets_api_keys_and_local_paths",
]


class CloudConsentChallenge(BaseModel):
    consent_id: str = Field(default_factory=lambda: f"consent_{uuid.uuid4().hex[:10]}")
    status: str = Field(default="PENDING_CONSENT")  # PENDING_CONSENT | APPROVED | DECLINED | BLOCKED_BY_PRIVACY
    capability: str
    provider: str = "gemini"
    tools: List[str] = Field(default_factory=list)
    maps_mode: Optional[str] = None
    reason_local_insufficient: str
    transmitted_payload: str
    payload_sha256: str
    excluded_data: List[str] = Field(default_factory=lambda: list(EXCLUDED_BY_DEFAULT))
    explicit_location: Optional[str] = None
    location_permission_required: bool = False
    location_shared: bool = False
    target_language: str = "en"
    request_id: str
    conversation_id: str
    created_at: float = Field(default_factory=time.time)
    decision_at: Optional[float] = None
    removed_pii: List[str] = Field(default_factory=list)
    blocked_secrets: List[str] = Field(default_factory=list)


class CloudConsentManager:
    """Thread-safe consent state & sanitized audit manager (default: DENIED)."""

    def __init__(self, ttl_sec: float = 600.0):
        self._lock = threading.Lock()
        self._records: Dict[str, CloudConsentChallenge] = {}
        self._ttl_sec = ttl_sec

    def _purge_expired(self, now: float) -> None:
        expired = [k for k, v in self._records.items() if now - v.created_at > self._ttl_sec]
        for k in expired:
            del self._records[k]

    def create_challenge(
        self,
        *,
        raw_query: str,
        capability: CapabilityRouteDecision,
        conversation_id: str,
        request_id: str,
    ) -> CloudConsentChallenge:
        now = time.time()
        detected_secrets = PrivacyPolicyEngine.detect_secrets(raw_query or "")
        sanitized, removed_pii = PrivacyPolicyEngine.sanitize_query(raw_query or "")

        # Also redact inline secrets if any slipped into user text
        blocked_names = [desc for desc, _ in detected_secrets]
        payload_text = sanitized.strip()
        if detected_secrets:
            for _, pat in detected_secrets:
                import re as _re
                payload_text = _re.sub(pat, "[REDACTED_SECRET]", payload_text, flags=_re.IGNORECASE).strip()

        status = "BLOCKED_BY_PRIVACY" if len(payload_text) < 2 else "PENDING_CONSENT"
        digest = hashlib.sha256(payload_text.encode("utf-8")).hexdigest()

        challenge = CloudConsentChallenge(
            status=status,
            capability=capability.capability,
            provider=capability.recommended_provider or "gemini",
            tools=list(capability.recommended_tools),
            maps_mode=capability.maps_mode,
            reason_local_insufficient=capability.reason,
            transmitted_payload=payload_text,
            payload_sha256=digest,
            explicit_location=capability.explicit_location,
            location_permission_required=bool(capability.needs_location_permission and not capability.explicit_location),
            target_language=capability.target_language,
            request_id=request_id,
            conversation_id=conversation_id,
            created_at=now,
            removed_pii=removed_pii,
            blocked_secrets=blocked_names,
        )

        with self._lock:
            self._purge_expired(now)
            self._records[challenge.consent_id] = challenge

        self.audit(challenge, provenance="consent_challenge_created")
        return challenge

    def approve(
        self,
        consent_id: str,
        *,
        approved_location: Optional[str] = None,
        share_location: bool = False,
    ) -> Optional[CloudConsentChallenge]:
        with self._lock:
            rec = self._records.get(consent_id)
            if not rec or rec.status == "BLOCKED_BY_PRIVACY":
                return rec
            rec.status = "APPROVED"
            rec.decision_at = time.time()
            if share_location and approved_location and approved_location.strip():
                clean_loc, _ = PrivacyPolicyEngine.sanitize_query(approved_location.strip())
                rec.explicit_location = clean_loc or rec.explicit_location
                rec.location_shared = True
                if rec.explicit_location and rec.explicit_location.lower() not in rec.transmitted_payload.lower():
                    rec.transmitted_payload = f"{rec.transmitted_payload} (Location: {rec.explicit_location})"
                    rec.payload_sha256 = hashlib.sha256(rec.transmitted_payload.encode("utf-8")).hexdigest()
        self.audit(rec, provenance="user_approved_cloud_request")
        return rec

    def decline(self, consent_id: str) -> Optional[CloudConsentChallenge]:
        with self._lock:
            rec = self._records.get(consent_id)
            if not rec:
                return None
            rec.status = "DECLINED"
            rec.decision_at = time.time()
        self.audit(rec, provenance="user_declined_cloud_request")
        return rec

    def get(self, consent_id: str) -> Optional[CloudConsentChallenge]:
        with self._lock:
            return self._records.get(consent_id)

    @staticmethod
    def declined_local_message(challenge: CloudConsentChallenge) -> str:
        lang = challenge.target_language
        if lang == "te":
            return (
                "మీ అనుమతి లేకుండా నేను బయటి క్లౌడ్ సేవలకు ఎటువంటి సమాచారం పంపలేదు. "
                "ఈ ప్రశ్నకు తాజా లైవ్ సమాచారం అవసరం కనుక, బయటి శోధన లేకుండా ఖచ్చితమైన వివరాలను ధృవీకరించలేను."
            )
        if lang == "kn":
            return (
                "ನಿಮ್ಮ ಅನುಮತಿ ಇಲ್ಲದೆ ನಾನು ಬಾಹ್ಯ ಕ್ಲೌಡ್ ಸೇವೆಗೆ ಯಾವುದೇ ಮಾಹಿತಿಯನ್ನು ಕಳುಹಿಸಿಲ್ಲ. "
                "ಈ ಪ್ರಶ್ನೆಗೆ ನೇರ/ತಾಜಾ ಮಾಹಿತಿ ಅಗತ್ಯವಿರುವುದರಿಂದ, ಬಾಹ್ಯ ಪರಿಶೀಲನೆ ಇಲ್ಲದೆ ಖಚಿತ ವಿವರಗಳನ್ನು ದೃಢೀಕರಿಸಲು ಸಾಧ್ಯವಿಲ್ಲ."
            )
        return (
            "Cloud lookup was declined, so zero data was sent externally. "
            "Because this request needs live or external information, I cannot confirm verified real-time details offline."
        )

    @staticmethod
    def audit(record: CloudConsentChallenge, provenance: str = "") -> None:
        """Logs sanitized routing/consent telemetry (no API keys, no unnecessary conversation content)."""
        payload = {
            "provider_selection": record.provider,
            "consent_status": record.status,
            "consent_id": record.consent_id,
            "request_id": record.request_id,
            "capability": record.capability,
            "tool_used": ",".join(record.tools) if record.tools else "none",
            "maps_mode": record.maps_mode,
            "provenance": provenance,
        }
        try:
            consent_audit_logger.info("cloud_consent_audit %s", json.dumps(payload, sort_keys=True))
        except Exception:
            pass


cloud_consent_manager = CloudConsentManager()

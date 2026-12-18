"""
Saki Gemini Cloud Gateway (Phase 3, 6, 7, 8)
============================================
Separate optional external intelligence adapter for Google Search & Google Maps grounding.
- Backend-only API key via `x-goog-api-key` header (supports both AQ.A... and AIzaSy... keys).
- Fail-closed: NEVER sends outbound HTTP unless `consent_record.status == "APPROVED"`.
- Preserves selected output language (TE / KN / EN) cleanly without forced English conversion.
- Extracts groundingMetadata citations, webSearchQueries, retrieval timestamps, and separates
  verified grounded facts from unverified inference.
"""

from datetime import datetime, timezone
import os
from typing import Any, Dict, List, Optional
import urllib.parse
import httpx
from pydantic import BaseModel, Field

from backend.core.config import settings
from backend.services.cloud_consent_gate import CloudConsentChallenge, cloud_consent_manager
from backend.services.temporal_service import IST


GEMINI_API_ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


class GroundedSource(BaseModel):
    title: str
    url: str
    domain: str
    snippet: str = ""
    source_kind: str = "web"  # web | maps


class GroundedCloudResult(BaseModel):
    success: bool = False
    provider: str = "gemini"
    model: str = "gemini-2.5-flash"
    tool_used: str = "google_search"
    request_id: str = ""
    consent_id: str = ""
    retrieved_at_utc: str = ""
    retrieved_at_ist: str = ""
    answer_text: str = ""
    sources: List[GroundedSource] = Field(default_factory=list)
    web_search_queries: List[str] = Field(default_factory=list)
    has_grounding_evidence: bool = False
    error_code: Optional[str] = None
    error_message: Optional[str] = None


class GeminiCloudGateway:
    """Explicit-consent Gemini Search & Maps grounding gateway."""

    @staticmethod
    def _build_system_instruction(challenge: CloudConsentChallenge) -> str:
        lang = challenge.target_language
        if lang == "te":
            lang_line = "Respond strictly in natural Telugu (తెలుగు) script while keeping proper nouns or URLs intact."
        elif lang == "kn":
            lang_line = "Respond strictly in natural Kannada (ಕನ್ನಡ) script while keeping proper nouns or URLs intact."
        else:
            lang_line = "Respond clearly in natural English."

        maps_line = ""
        if challenge.capability == "MAPS":
            if challenge.maps_mode == "route_planning":
                maps_line = (
                    " This is a ROUTE PLANNING query: focus on verified directions, key transit points, "
                    "and estimated travel considerations from grounded results."
                )
            else:
                maps_line = (
                    " This is a PLACE SEARCH query: list grounded places/establishments with verified names, "
                    "areas, and attributes."
                )

        return (
            f"You are Saki delivering a grounded external intelligence answer. {lang_line}{maps_line}\n"
            "STRICT GROUNDING RULES:\n"
            "1. Only state opening hours, ratings, prices, addresses, or event schedules directly supported by retrieved grounding data.\n"
            "2. If details such as current hours, prices, or availability are missing from retrieved results, explicitly state that they cannot be confirmed.\n"
            "3. Never invent citations, URLs, schedules, or unsupported claims."
        )

    @staticmethod
    def _extract_sources(candidate: Dict[str, Any]) -> Dict[str, Any]:
        grounding_meta = candidate.get("groundingMetadata", {}) or {}
        web_queries = list(grounding_meta.get("webSearchQueries", []) or [])
        chunks = grounding_meta.get("groundingChunks", []) or []
        supports = grounding_meta.get("groundingSupports", []) or []

        chunk_snippets: Dict[int, List[str]] = {}
        for s in supports:
            seg = (s.get("segment", {}) or {}).get("text", "")
            for idx in s.get("groundingChunkIndices", []) or []:
                if seg:
                    chunk_snippets.setdefault(idx, []).append(seg)

        sources: List[GroundedSource] = []
        seen_urls = set()
        for idx, ch in enumerate(chunks):
            web_info = ch.get("web") or {}
            maps_info = ch.get("maps") or {}
            uri = str(web_info.get("uri") or maps_info.get("uri") or "").strip()
            title = str(web_info.get("title") or maps_info.get("title") or "Google Grounded Source").strip()
            if not uri or uri in seen_urls:
                continue
            seen_urls.add(uri)
            parsed = urllib.parse.urlparse(uri)
            sources.append(
                GroundedSource(
                    title=title,
                    url=uri,
                    domain=parsed.netloc or "google.com",
                    snippet=" ".join(chunk_snippets.get(idx, [])).strip()[:300],
                    source_kind="maps" if maps_info else "web",
                )
            )
        return {"sources": sources, "web_search_queries": web_queries}

    @classmethod
    def _failure_message(cls, lang: str, err_detail: str) -> str:
        if lang == "te":
            return f"బయటి Gemini సేవ నుండి సమాచారం పొందలేకపోయాను ({err_detail}). ఊహాజనిత సమాధానం ఇవ్వకుండా సురక్షితంగా ఆపుతున్నాను."
        if lang == "kn":
            return f"ಬಾಹ್ಯ Gemini ಸೇವೆಯಿಂದ ಪರಿಶೀಲಿಸಿದ ಮಾಹಿತಿ ಪಡೆಯಲು ಸಾಧ್ಯವಾಗಲಿಲ್ಲ ({err_detail}). ಅಂದಾಜು ಉತ್ತರ ನೀಡದೆ ಸುರಕ್ಷಿತವಾಗಿ ನಿಲ್ಲಿಸುತ್ತಿದ್ದೇನೆ."
        return f"External Gemini lookup failed safely ({err_detail}). Refusing to guess offline without verified sources."

    @classmethod
    def execute_approved(cls, challenge: CloudConsentChallenge) -> GroundedCloudResult:
        now_utc = datetime.now(timezone.utc)
        now_ist = now_utc.astimezone(IST)
        utc_str = now_utc.strftime("%Y-%m-%dT%H:%M:%SZ")
        ist_str = now_ist.strftime("%Y-%m-%d %I:%M %p IST")

        if challenge.status != "APPROVED":
            return GroundedCloudResult(
                success=False,
                request_id=challenge.request_id,
                consent_id=challenge.consent_id,
                retrieved_at_utc=utc_str,
                retrieved_at_ist=ist_str,
                error_code="CONSENT_REQUIRED",
                error_message="Explicit user approval is required before transmitting to Gemini.",
                answer_text=cloud_consent_manager.declined_local_message(challenge),
            )

        api_key = getattr(settings, "GEMINI_API_KEY", "") or os.environ.get("GEMINI_API_KEY", "")
        if not api_key or api_key == "your_gemini_api_key_here" or len(api_key) <= 10:
            err = "GEMINI_API_KEY_UNCONFIGURED"
            return GroundedCloudResult(
                success=False,
                request_id=challenge.request_id,
                consent_id=challenge.consent_id,
                retrieved_at_utc=utc_str,
                retrieved_at_ist=ist_str,
                error_code=err,
                error_message="Gemini API key is not configured.",
                answer_text=cls._failure_message(challenge.target_language, err),
            )

        model = getattr(settings, "GEMINI_SEARCH_MODEL", None) or getattr(settings, "GEMINI_MODEL", "gemini-2.5-flash")
        timeout_sec = float(getattr(settings, "GEMINI_TIMEOUT_SEC", 25.0))
        tool_list: List[Dict[str, Any]] = []
        if "google_maps" in challenge.tools:
            tool_list.append({"google_maps": {}})
        if "google_search" in challenge.tools or not tool_list:
            tool_list.append({"google_search": {}})
        tool_label = "+".join(list(k.keys())[0] for k in tool_list)

        def _post_with_tools(active_tools: List[Dict[str, Any]]) -> httpx.Response:
            payload = {
                "contents": [{"role": "user", "parts": [{"text": challenge.transmitted_payload}]}],
                "system_instruction": {"parts": [{"text": cls._build_system_instruction(challenge)}]},
                "tools": active_tools,
                "generationConfig": {"temperature": 0.2, "maxOutputTokens": 1024},
            }
            with httpx.Client(
                timeout=httpx.Timeout(timeout_sec, connect=5.0),
                headers={"x-goog-api-key": api_key},
            ) as client:
                return client.post(GEMINI_API_ENDPOINT.format(model=model), json=payload)

        last_err = "UNKNOWN_ERROR"
        resp: Optional[httpx.Response] = None
        for attempt in range(2):
            try:
                resp = _post_with_tools(tool_list)
                # If google_maps tool returns 400 invalid argument on an account/model, retry once cleanly with google_search
                if resp.status_code == 400 and len(tool_list) > 1:
                    tool_list = [{"google_search": {}}]
                    tool_label = "google_search"
                    resp = _post_with_tools(tool_list)
                if resp.status_code == 200:
                    break
                if resp.status_code in (401, 403):
                    last_err = f"AUTH_ERROR_HTTP_{resp.status_code}"
                    break
                if resp.status_code == 429:
                    last_err = "QUOTA_EXCEEDED_HTTP_429"
                    break
                if resp.status_code >= 500:
                    last_err = f"PROVIDER_HTTP_{resp.status_code}"
                    continue
                last_err = f"HTTP_{resp.status_code}"
                break
            except (httpx.ConnectError, httpx.ConnectTimeout):
                last_err = "NETWORK_CONNECT_FAILED"
                break
            except (httpx.ReadTimeout, httpx.WriteTimeout, httpx.TimeoutException):
                last_err = "TIMEOUT"
                break
            except Exception as e:
                last_err = f"EXCEPTION_{type(e).__name__}"
                break

        if not resp or resp.status_code != 200:
            cloud_consent_manager.audit(challenge, provenance=f"gemini_failed:{last_err}")
            return GroundedCloudResult(
                success=False,
                provider="gemini",
                model=model,
                tool_used=tool_label,
                request_id=challenge.request_id,
                consent_id=challenge.consent_id,
                retrieved_at_utc=utc_str,
                retrieved_at_ist=ist_str,
                error_code=last_err,
                error_message=f"Gemini request did not succeed ({last_err}).",
                answer_text=cls._failure_message(challenge.target_language, last_err),
            )

        data = resp.json()
        cands = data.get("candidates", []) or []
        if not cands:
            cloud_consent_manager.audit(challenge, provenance="gemini_empty_candidates")
            return GroundedCloudResult(
                success=False,
                provider="gemini",
                model=model,
                tool_used=tool_label,
                request_id=challenge.request_id,
                consent_id=challenge.consent_id,
                retrieved_at_utc=utc_str,
                retrieved_at_ist=ist_str,
                error_code="INSUFFICIENT_EVIDENCE",
                error_message="Gemini returned no grounded candidates.",
                answer_text=cls._failure_message(challenge.target_language, "INSUFFICIENT_EVIDENCE"),
            )

        cand = cands[0]
        parts = (cand.get("content", {}) or {}).get("parts", []) or []
        text = "".join(str(p.get("text", "") or "") for p in parts).strip()
        meta = cls._extract_sources(cand)
        sources = meta["sources"]

        if not text:
            text = cls._failure_message(challenge.target_language, "EMPTY_RESPONSE")
            ok = False
        else:
            ok = True

        cloud_consent_manager.audit(
            challenge,
            provenance=f"gemini_grounded:sources={len(sources)}:retrieved={utc_str}",
        )
        return GroundedCloudResult(
            success=ok,
            provider="gemini",
            model=model,
            tool_used=tool_label,
            request_id=challenge.request_id,
            consent_id=challenge.consent_id,
            retrieved_at_utc=utc_str,
            retrieved_at_ist=ist_str,
            answer_text=text,
            sources=sources,
            web_search_queries=meta["web_search_queries"],
            has_grounding_evidence=len(sources) > 0,
        )

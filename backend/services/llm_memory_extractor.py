"""
Saki LLM-Validated Long-Term Memory Extractor & Classifier
===========================================================
Uses the active LLM provider (local Ollama primary, Gemini fallback) to:
1. Filter out ephemeral chit-chat, greetings, and transient actions.
2. Decide whether a conversation turn contains genuinely important long-term facts.
3. Classify each retained memory into canonical categories matching UI & DB:
   PROJECT | PREFERENCE | DECISION | FACT | SKILL | GOAL | PROGRESS | PATTERN | INSIGHT
4. Safely fall back to deterministic heuristic extraction if the LLM is unavailable or times out.
"""

from __future__ import annotations

import concurrent.futures
import json
import re
from typing import Any, Dict, List, Optional

from backend.core.config import settings
from backend.services.ai_service import call_model_structured
from backend.services.providers import LLMRequest


ALLOWED_MEMORY_TYPES = {
    "PROJECT",
    "PREFERENCE",
    "DECISION",
    "FACT",
    "SKILL",
    "GOAL",
    "PROGRESS",
    "PATTERN",
    "INSIGHT",
}

SENSITIVE_KEYWORDS = (
    "api_key",
    "apikey",
    "password",
    "secret",
    "bearer",
    "token",
    "credential",
    "private_key",
    "ssh-rsa",
)

TRANSIENT_ACTION_PHRASES = (
    "sit down",
    "sit in the chair",
    "sit in chair",
    "stand up",
    "get up",
    "hello",
    "hi saki",
    "good morning",
    "good night",
    "thank you",
    "thanks",
    "okay",
    "ok",
)


def _strip_json_fences(raw: str) -> str:
    txt = (raw or "").strip()
    if "```" in txt:
        match = re.search(r"```(?:json)?\s*([\s\S]*?)```", txt, flags=re.IGNORECASE)
        if match:
            return match.group(1).strip()
    brace_match = re.search(r"\{[\s\S]*\}", txt)
    if brace_match:
        return brace_match.group(0).strip()
    return txt


def _contains_secret(text: str) -> bool:
    low = (text or "").lower()
    return any(k in low for k in SENSITIVE_KEYWORDS)


def _is_trivial_turn(user_input: str) -> bool:
    clean = re.sub(r"\s+", " ", (user_input or "").strip().lower()).strip(" .!?,")
    if len(clean) < 6:
        return True
    if clean in TRANSIENT_ACTION_PHRASES:
        return True
    return False


def parse_llm_memory_json(
    raw_text: str,
    existing_memories: Optional[List[Dict[str, Any]]] = None,
) -> List[Dict[str, Any]]:
    """Parses and validates structured LLM JSON memory output safely."""
    cleaned = _strip_json_fences(raw_text)
    if not cleaned:
        return []

    data = json.loads(cleaned)
    raw_items = data.get("items", []) if isinstance(data, dict) else (data if isinstance(data, list) else [])
    if not isinstance(raw_items, list):
        return []

    existing_canon = {
        re.sub(r"\s+", " ", str(m.get("content", "")).lower().strip())
        for m in (existing_memories or [])
        if isinstance(m, dict)
    }

    validated: List[Dict[str, Any]] = []
    for entry in raw_items:
        if not isinstance(entry, dict):
            continue
        if entry.get("should_save") is False:
            continue

        mem_type = str(entry.get("type", "FACT")).upper().strip()
        if mem_type not in ALLOWED_MEMORY_TYPES:
            # Map common synonym categories cleanly
            synonym_map = {
                "IDENTITY": "FACT",
                "PROFILE": "FACT",
                "HABIT": "PATTERN",
                "MILESTONE": "PROGRESS",
                "LIKE": "PREFERENCE",
                "DISLIKE": "PREFERENCE",
                "ARCHITECTURE": "DECISION",
            }
            mem_type = synonym_map.get(mem_type, "FACT")

        content = re.sub(r"\s+", " ", str(entry.get("content", "")).strip())
        if len(content) < 6 or _contains_secret(content):
            continue

        try:
            importance = int(round(float(entry.get("importance", 7))))
        except Exception:
            importance = 7
        importance = max(1, min(10, importance))

        # Only admit genuinely important long-term memories (importance >= 5)
        if importance < 5:
            continue

        try:
            confidence = float(entry.get("confidence", 0.85))
        except Exception:
            confidence = 0.85
        # Normalize confidence onto 1-10 scale used by memory_service
        if confidence <= 1.0:
            confidence = round(max(1.0, min(10.0, confidence * 10.0)), 2)
        else:
            confidence = round(max(1.0, min(10.0, confidence)), 2)

        canon = content.lower()
        if canon in existing_canon:
            continue
        existing_canon.add(canon)

        validated.append(
            {
                "type": mem_type,
                "content": content[:240],
                "importance": importance,
                "confidence": confidence,
                "source": "llm_validated",
                "metadata": {
                    "llm_validated": True,
                    "reason": str(entry.get("reason", ""))[:160],
                },
            }
        )

    return validated


def _build_extraction_prompt(
    user_input: str,
    assistant_response: str,
    existing_memories: Optional[List[Dict[str, Any]]] = None,
) -> str:
    existing_lines = [
        f"- [{m.get('type', 'FACT')}] {m.get('content', '')}"
        for m in (existing_memories or [])[:12]
        if isinstance(m, dict) and m.get("content")
    ]
    existing_block = "\n".join(existing_lines) if existing_lines else "None yet."

    return (
        "Existing known memories:\n"
        f"{existing_block}\n\n"
        f"Latest User Message:\n{user_input}\n\n"
        f"Assistant Response:\n{(assistant_response or '')[:400]}\n\n"
        "Decide whether ANY genuinely important long-term personal/project facts, preferences, "
        "decisions, skills, goals, milestones, or patterns exist in this turn. "
        "Discard transient chit-chat, greetings, room actions ('sit in chair', 'stand up'), "
        "and duplicates already stored. Return STRICT JSON only:\n"
        '{"items": [{"should_save": true, "type": "PROJECT|PREFERENCE|DECISION|FACT|SKILL|GOAL|PROGRESS|PATTERN|INSIGHT", '
        '"content": "Concise third-person statement", "importance": 5, "confidence": 0.9, "reason": "why important"}]}'
    )


def extract_and_validate_memories_with_llm(
    user_input: str,
    assistant_response: str = "",
    existing_memories: Optional[List[Dict[str, Any]]] = None,
    use_llm: bool = True,
    timeout_seconds: float = 4.5,
) -> List[Dict[str, Any]]:
    """
    Validates and classifies durable long-term memories using the active LLM,
    merging safely with multilingual heuristic rules if LLM is offline/unavailable.
    """
    from backend.services.memory_service import extract_memories as heuristic_extract

    if not user_input or _contains_secret(user_input) or _is_trivial_turn(user_input):
        return []

    heuristic_items = heuristic_extract(user_input, assistant_response)
    if not use_llm:
        return heuristic_items

    prompt = _build_extraction_prompt(user_input, assistant_response, existing_memories)
    system_instruction = (
        "You are a strict long-term memory curator. Output valid JSON only with key 'items'. "
        "Never include secrets, passwords, or ephemeral pleasantries. Support English, Telugu, and Kannada inputs, "
        "normalizing 'content' cleanly."
    )

    def _run_llm() -> Optional[str]:
        req = LLMRequest(
            prompt=prompt,
            system_instruction=system_instruction,
            model=getattr(settings, "MODEL_FAST", "phi3:latest"),
            temperature=0.0,
            max_tokens=320,
            stream=False,
        )
        resp = call_model_structured(req)
        return getattr(resp, "text", None)

    llm_items: List[Dict[str, Any]] = []
    llm_succeeded = False
    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
            fut = pool.submit(_run_llm)
            raw_out = fut.result(timeout=timeout_seconds)
        if raw_out and not str(raw_out).startswith("I am currently unable"):
            llm_items = parse_llm_memory_json(raw_out, existing_memories=existing_memories)
            llm_succeeded = True
    except Exception:
        llm_succeeded = False

    if llm_succeeded:
        # Merge high-confidence explicit heuristic anchors only if LLM missed exact explicit declarations
        seen = {item["content"].lower() for item in llm_items}
        merged = list(llm_items)
        for h in heuristic_items:
            if h.get("importance", 0) >= 9 and h.get("content", "").lower() not in seen:
                merged.append(h)
                seen.add(h["content"].lower())
        return merged

    return heuristic_items

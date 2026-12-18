"""
Safe Minimal Gemini Connectivity Diagnostic Tool (Phase 2).
- By default runs ZERO inference (only local config inspection + optional read-only /v1beta/models metadata check).
- Inference test (:generateContent) ONLY executes when explicitly approved via `--approve-cloud`.
- NEVER prints API keys or raw credentials.
"""
import argparse
import os
import sys
import httpx

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from backend.core.config import settings
from backend.services.providers.gemini_provider import mask_secret


def run_diagnostic(check_metadata: bool = False, approve_cloud_inference: bool = False) -> int:
    key = os.environ.get("GEMINI_API_KEY", "") or getattr(settings, "GEMINI_API_KEY", "")
    is_set = bool(key and key != "your_gemini_api_key_here" and len(key) > 8)
    print(f"Key exists: {is_set} (length={len(key)}, masked={mask_secret(key)})")
    print(f"Configured model: {settings.GEMINI_MODEL}")
    print(f"Local-only flags: LOCAL_ONLY_MODE={settings.LOCAL_ONLY_MODE}, ALLOW_CLOUD_FALLBACK={settings.ALLOW_CLOUD_FALLBACK}, ENABLE_FALLBACK={settings.ENABLE_FALLBACK}, SEARCH_PROVIDER={settings.SEARCH_PROVIDER}")

    if not is_set:
        print("Status: MISSING_API_KEY")
        return 1

    if check_metadata:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{settings.GEMINI_MODEL}"
        r_hdr = httpx.get(url, headers={"x-goog-api-key": key}, timeout=8.0)
        print(f"Read-only model check (x-goog-api-key header): HTTP {r_hdr.status_code}")

    if not approve_cloud_inference:
        print("Inference check SKIPPED: explicit `--approve-cloud` consent required before transmitting a prompt.")
        return 0

    payload = {
        "contents": [{"role": "user", "parts": [{"text": "Respond strictly with OK."}]}],
        "generationConfig": {"maxOutputTokens": 4, "temperature": 0.0},
    }
    resp = httpx.post(
        f"https://generativelanguage.googleapis.com/v1beta/models/{settings.GEMINI_MODEL}:generateContent",
        headers={"x-goog-api-key": key, "Content-Type": "application/json"},
        json=payload,
        timeout=float(getattr(settings, "GEMINI_TIMEOUT_SEC", 25.0)),
    )
    print(f"Approved inference status: HTTP {resp.status_code}")
    return 0 if resp.status_code == 200 else 2


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--metadata", action="store_true", help="Run read-only /models check without inference")
    p.add_argument("--approve-cloud", action="store_true", help="Explicitly approve sending 1 minimal test prompt to Gemini")
    args = p.parse_args()
    raise SystemExit(run_diagnostic(check_metadata=args.metadata, approve_cloud_inference=args.approve_cloud))

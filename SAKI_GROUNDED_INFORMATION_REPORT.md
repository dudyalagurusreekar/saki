# SAKI — GROUNDED INFORMATION & MAPS INTEGRATION REPORT (PHASE 6 & 7)

## 1. Grounding Provenance & Citation Rendering

- **Metadata Preservation**: [GeminiCloudGateway](file:///c:/Users/gurus/work/saki/backend/services/gemini_cloud_gateway.py) parses Gemini `groundingMetadata.groundingChunks` (`web` and `maps` URIs/titles) and `groundingSupports` text spans into `GroundedSource` records, alongside `retrieved_at_utc` and `retrieved_at_ist` timestamps.
- **Anti-Fabrication Directive**: Approved grounding requests include explicit system rules forbidding invented opening hours, ratings, prices, or event schedules; missing details must be disclosed as unconfirmed.
- **UI Citations**: [MessageBubble.tsx](file:///c:/Users/gurus/work/saki/frontend/src/components/MessageBubble.tsx) displays clickable `🔗` / `📍` source pills and the retrieval timestamp below grounded assistant responses.

## 2. Maps Place Search vs Route Planning

- [CapabilityRouter](file:///c:/Users/gurus/work/saki/backend/services/capability_router.py) distinguishes **`place_search`** (restaurants, hotels, hours, landmarks) from **`route_planning`** (directions, distance, travel routes) and sets distinct system framing in `GeminiCloudGateway`.
- Explicit city/region names mentioned in English, Telugu, or Kannada (e.g., `Bengaluru`, `ಬೆಂಗಳೂರು`, `హైదరాబాద్`, `Hyderabad`) are extracted automatically without requesting GPS coordinates. Queries using `"near me"` / `"దగ్గర్లో"` / `"ಹತ್ತಿರದ"` set `location_permission_required=True` until the user opts in via the Consent Card.

## 3. Native Language & Speech Pipeline Preservation

- Grounded responses return directly through Saki's conversation schema ([ChatResponse](file:///c:/Users/gurus/work/saki/backend/models/schemas.py) and [TurnResult](file:///c:/Users/gurus/work/saki/backend/services/conversation/types.py)), preserving the user's selected response language (`te`, `kn`, `en`) and using existing local `piper_indic_onnx` / `kokoro` TTS and avatar synchronization.

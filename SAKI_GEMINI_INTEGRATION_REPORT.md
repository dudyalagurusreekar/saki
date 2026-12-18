# SAKI — LOCAL-FIRST INTELLIGENT CLOUD FALLBACK ARCHITECTURE

This is the final provider-routing policy.

## PRODUCT REQUIREMENT

Saki must use local Ollama models by default.

Gemini is an optional external intelligence provider, used only when:
- The request requires current information.
- The request requires external geographical data.
- The request requires future schedules or current availability.
- Local models and local RAG cannot provide sufficiently supported information.
- A relevant external tool is necessary.

Never use Gemini merely because a local model is slow.

Never silently send user information to Google.

Every cloud request requires explicit user approval before transmission.

## PHASE 1 — REQUEST CAPABILITY ROUTER

Create a centralized capability router.

Support:

- LOCAL_KNOWLEDGE
- LOCAL_RAG
- CURRENT_TIME
- LIVE_WEB
- MAPS
- FUTURE_EVENTS
- LIVE_WEATHER
- EXTERNAL_VERIFICATION
- UNKNOWN

Use deterministic intent and capability classification.

Do not depend exclusively on the local LLM's self-reported confidence.

A request can be answered locally if:
- The information is within the model's knowledge.
- Local documents provide sufficient evidence.
- The system clock provides the required information.
- No live external information is needed.

If external evidence is required, classify the required tool.

## PHASE 2 — LOCAL-FIRST EXECUTION

Execute normal requests using the existing Ollama orchestrator.

Preserve:
- Conversation history.
- Memory.
- RAG.
- Telugu support.
- Kannada support.
- English support.
- Code-mixed conversations.
- Existing local model selection.

Never translate all queries into English merely to invoke Gemini.

## PHASE 3 — GEMINI CLOUD GATEWAY

Implement Gemini as a separate provider adapter.

Keep the API key on the backend only.

Support:
- Google Search grounding.
- Google Maps grounding.
- Structured request IDs.
- Provider timeout.
- Quota handling.
- Error reporting.
- Grounding metadata.
- Source citations.

Do not send a request before explicit user approval.

## PHASE 4 — PRIVACY CONSENT GATE

Before each cloud request:

1. Explain why local processing is insufficient.
2. Identify the provider.
3. Identify which tools will be used.
4. Show the exact information to be transmitted.
5. Exclude unrelated conversation history.
6. Exclude private memory unless specifically necessary and approved.
7. Never transmit raw microphone audio for ordinary text-based grounding.
8. Wait for explicit approval.
9. If declined, cancel the cloud request.

Default cloud permission: DENIED.

A standing consent preference may be implemented later, but only as a separately disclosed user-configured setting.

## PHASE 5 — CURRENT DATE AND TIME

Do not call Gemini to determine today's date or the local time.

Read the operating system clock and configured timezone.

Use external sources only for information such as:
- Future public events.
- Current business hours.
- Current weather.
- Recent news.
- Future schedules.
- Availability.

## PHASE 6 — MAPS

For geographical questions, evaluate Google Maps grounding.

If the user explicitly provides a location, use only that location.

If current location is required, ask for permission to share it.

Do not transmit precise coordinates by default.

Show grounded place information and source attribution.

For route planning, use an appropriate routing capability and distinguish it from place search.

## PHASE 7 — GROUNDED ANSWER

For every external answer:

- Preserve grounding metadata.
- Display sources.
- Identify when the information was retrieved.
- Distinguish verified facts from inference.
- Do not invent opening hours, ratings, prices or event schedules.
- If evidence is insufficient, state that the answer cannot be confirmed.

The answer must return through the normal Saki conversation pipeline.

Preserve the selected response language.

Use existing local TTS and avatar synchronization for speech.

Gemini must not replace the local conversation engine.

## PHASE 8 — FAILURE HANDLING

If the Gemini request fails:
- Report the provider error.
- Do not repeatedly retry indefinitely.
- Do not fall back to unsupported local guesses.
- Preserve the user's original question.
- Keep the rest of Saki functional.

If the user declines consent:
- Continue locally where possible.
- Clearly explain which information cannot be verified.

## PHASE 9 — ACCEPTANCE TESTS

Test:

1. Normal question → local LLM only.
2. Project question → local RAG.
3. Today's date → local system clock.
4. Current news → consent → Google Search grounding.
5. Current restaurant information → consent → Maps grounding.
6. Future public event → consent → Search grounding.
7. Local question with an unknown answer → honest abstention.
8. Cloud request declined → no external transmission.
9. Gemini unavailable → safe failure.
10. Telugu live-information request → native-language response.
11. Kannada live-information request → native-language response.
12. English live-information request → English response.

Log provider selection, consent status, request ID, tool used and response provenance.

Never log secrets or unnecessary conversation content.

## REQUIRED REPORTS

SAKI_CAPABILITY_ROUTER_REPORT.md
SAKI_GEMINI_INTEGRATION_REPORT.md
SAKI_CLOUD_CONSENT_PRIVACY_REPORT.md
SAKI_GROUNDED_INFORMATION_REPORT.md
SAKI_PROVIDER_ROUTING_ACCEPTANCE_REPORT.md

Do not implement this by replacing the existing LLM orchestration.

Extend the current architecture through a separate capability router and Gemini adapter.
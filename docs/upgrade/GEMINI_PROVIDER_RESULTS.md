# Shared Gemini provider foundation

Implemented 1 December 2026. This is a Phase 4 checkpoint, not completion of the
AI workflow, evaluation or budget phases.

## Delivered

All runtime generation/classification and embedding callers now use the pinned
`google-genai==3.6.1` SDK through a shared client factory. The legacy
`google-generativeai` dependency and its process-global key configuration were
removed. Clients are scoped by API key, initialized lazily and closed on API
shutdown. Business services retain their existing response and fallback paths.

The selected provider remains the Gemini Developer API (`vertexai=False`), using
the existing `GEMINI_API_KEY`, `GEMINI_MODEL` and `GEMINI_EMBEDDING_MODEL`. No new
credentials or Google Cloud billing configuration are required. There is no
automatic paid-provider fallback.

Each provider call has a 30-second HTTP timeout and one attempt. Generation has a
2,048-token output cap. Empty, truncated and safety-blocked partial responses are
rejected before they can become a successful answer. These are per-call controls,
not a complete workflow deadline, quota manager or monetary budget. Existing
metadata-only Langfuse observation wrappers remain around the calls.

Embeddings explicitly request 768 dimensions and preserve batch order. The
configured model and existing vector space are unchanged; no automatic reindex
or document-data migration occurs. Invalid vectors or batch lengths fail safely.

## Verification

- Backend: **278 passed, 1 skipped**. Full Ruff and Black checks passed.
- `pip check`: no broken requirements in the local validation environment.
- New regression cases cover key-scoped clients, Developer API selection,
  timeout/attempt limits, output cap, empty/truncated/blocked results, embedding
  batch order and dimensions, missing credentials and shutdown.
- Real Developer API embedding call succeeded and returned one 768-dimensional
  vector for synthetic content. A real generation call returned SDK `ServerError`.
  No provider exception message, key, response text or vector is recorded here.
  Generation availability remains an unresolved external dependency; passing
  mocked tests does not establish reliable live AI replies.
- The preceding ticket release's assignment-options endpoint is deployed on
  Render. `/live`, `/ready` and OpenAPI returned HTTP 200. Authenticated hosted
  workflows still require acceptance testing.

## Still required

The LangGraph workflow, validated citations, durable per-attempt accounting,
concurrent budget reservations, evaluation quality gates and full hosted browser
walkthrough remain unfinished. Existing mocked evaluation scenarios are regression
checks, not a live model-quality benchmark. Do not infer cost savings from the
output cap or sampled telemetry.

SDK reference: [Google Gen AI SDK](https://github.com/googleapis/python-genai).

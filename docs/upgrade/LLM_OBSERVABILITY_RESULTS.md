# LLM observability foundation

Implemented and checked on 1 December 2026. This is the free-service observability
foundation, not completion of the remaining AI, evaluation or deployment phases.

## Implemented behavior

Langfuse SDK 5.2.0 now observes Gemini ticket drafts, knowledge answers, ticket
classification, and single/batch embeddings. Observations include operation,
model, duration, available provider token counts and error class. Ticket drafts
and knowledge answers also include an HMAC-derived tenant reference, without
exporting the organization ID. Embedding/routing observations currently have no
tenant correlation. They are not a tenant-facing analytics API.

No prompts, answers, ticket bodies, knowledge chunks, embedding vectors, API keys
or provider exception messages are passed to Langfuse. Manual observation lifecycle
avoids automatic exception-stack capture. An isolated OpenTelemetry provider keeps
automatic HTTP/SQL/LLM instrumentation out of this exporter. Related routing/draft
logs now omit provider exception messages and invalid model-generated labels.

Tracing is optional, initialized lazily, batched, and sampled at 10% by default.
The custom provider explicitly applies that sampling ratio. Initialization/start/
update/end failures do not retry or break the AI operation; provider failures
retain their existing fallback behavior. API shutdown flushes the tracing client.
Normal generation calls now have a 30-second request deadline and no SDK-level
automatic retries. This does not implement application-level retry/fallback policy.

Provider-reported total minus input accounts for output, including reasoning
tokens. Missing usage remains unknown. No token estimate, billed-cost total,
quality score, savings percentage or free-tier charge is fabricated. Any model
costs inferred by Langfuse are pricing estimates, not proof of actual billing.
Sampling reduces telemetry volume but does not enforce an account usage cap.

## Verified results

- Project credentials authenticated successfully.
- A real 768-dimensional Gemini embedding produced an `EMBEDDING` observation,
  read back using `GET /api/public/v2/observations` with `io`, `usage`, `metrics`
  and metadata fields explicitly requested. Its measured latency was 0.502 seconds.
- The observation was private; input/output were null and the synthetic content
  marker was absent. No embedding vector was exported.
- Two real generation failures were read back as private error observations:
  `DeadlineExceeded` (23.317 seconds) and `ServiceUnavailable` (2.383 seconds).
  Prompt/output were null; error messages and the raw tenant marker were absent.
- The initial readback check used retired trace/observation endpoints, which
  returned 410. Verification was corrected to the current observations V2 API;
  this was not an ingestion failure.
- Token accounting, zero-rate sampling, content exclusion, provider error
  preservation, and fail-open telemetry boundaries are covered by regression tests.
  Actual token-bearing generation readback was not verified in this session
  because Gemini generation failed. A generation connectivity check succeeded
  in the preceding Redis setup session.
- Full backend suite: **244 passed, 1 skipped** (2,499 warnings). Ruff/Black and
  dependency compatibility checks passed. External services remain mocked in
  the regression suite; the live checks above are separate.

## Configuration and inspection

Store these only in ignored backend `.env` or server-side deployment secrets:

```dotenv
LANGFUSE_ENABLED=true
LANGFUSE_PUBLIC_KEY=pk-lf-YOUR_PUBLIC_KEY
LANGFUSE_SECRET_KEY=sk-lf-YOUR_SECRET_KEY
LANGFUSE_BASE_URL=https://cloud.langfuse.com
LANGFUSE_SAMPLE_RATE=0.1
```

Use the host for your account's region. Tracing is disabled by default for
installations without explicit enablement, and forcibly disabled during ordinary
pytest runs. The isolated live verification process sampled 100%; application
configuration retained its default 10% ratio.

In the project, open **Tracing** and filter by `knowledge_embedding` or
`supportdesk_setup_verification` in the development environment. Allow for
ingestion delay. The private synthetic observations were deliberately retained
as setup evidence. No customer data or application database rows were created.

Reference: [Langfuse Python SDK](https://python.reference.langfuse.com/langfuse).

## Still outstanding

This instrumentation observes model calls, not a complete end-to-end RAG trace
tree. Retrieval/cache/tool spans, prompt versions, evaluation datasets and scores,
customer-visible cost budgets, fallback/circuit breaking, deployed worker
execution, private object storage and public hosting remain to be implemented or
verified in their respective phases. No Google Cloud deployment was performed.

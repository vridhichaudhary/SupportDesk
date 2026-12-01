# Request-driven document processing

Implemented 1 December 2026 for the free web-host deployment. Documents no longer
depend on a continuously running Celery worker in the default configuration.

## Behavior

`DOCUMENT_PROCESSING_MODE=request` is the default. Upload stores the object and
QUEUED document without dispatching Celery. The documents page exposes Process /
resume and Stop after this step. While open, it sends authenticated POST requests
to `/api/v1/documents/{id}/process`. Each request embeds at most two chunks and
commits progress. The next request skips chunks already indexed. Closing the page
stops the browser loop; progress persists and is resumable. No hidden background
thread or always-on worker is claimed.

PostgreSQL row locks with NOWAIT reject concurrent processing of the same document.
Savepoints retain the outer lock during a failed batch so marking failure cannot
overwrite another processor's work. Provider failure preserves earlier committed
vectors. Repeated calls on completed documents do not call the embedding provider.
No migration is needed: progress uses existing document/chunk/vector records.

Limits for request processing: 5 MB upload, 100 PDF pages, 20 MB unpacked DOCX
contents, 100,000 extracted characters and 64 chunks. The parser still runs inside
the web process; it is not an isolated parser sandbox. Stored source files are not
discarded when processing fails. Embedding calls have a 30-second provider timeout
without automatic SDK retries. Storage calls retain their 20-second timeout.
These are per-stage timeouts, not a hard deadline for the entire HTTP request.

An existing chunker bug discarded paragraphs at chunk boundaries. That loss is
fixed and oversized paragraphs are split. A regression test verifies character
preservation. Previously indexed documents are not automatically reindexed by
this change; their repair needs an explicit reindex flow.

`DOCUMENT_PROCESSING_MODE=celery` retains the previous worker dispatch option.
Do not mix modes on API/worker instances. Legacy failed uploads still require
operator review if their files were lost from ephemeral local disk.

## Verification

- Backend: **264 passed, 1 skipped**; Ruff and Black passed.
- Frontend lint/build passed.
- Tests cover partial progress, provider failure, resume without duplicated
  vectors, completed delivery no-op, cross-tenant rejection, customer denial,
  request-mode upload without Celery dispatch and chunk-boundary preservation.
- Live Supabase → temporary parser file → Gemini embedding → Prisma vector write
  completed for a synthetic document. Repeating completion kept one vector.
  Test application rows were rolled back; the synthetic remote object was deleted.
- Live service verification is separate from hosted HTTP/browser verification.
  A deployed OpenAPI route alone does not prove a hosted ingestion flow completes.

## Remaining project gaps

This is document processing only. Routing, KB indexing, webhook delivery and
scheduled analytics/SLA tasks still use Celery and need a working executor.
Worker health remains meaningful and must not be marked healthy just because
documents now use requests. Email delivery, full evaluation/budget controls,
bulk-action UI, hosted cross-tenant tests and a complete mobile walkthrough are
not completed by this release. No paid service was provisioned.

## Hosted release check

Commit `bd63355` was pushed directly to main. After deployment, the public backend
OpenAPI includes `/api/v1/documents/{document_id}/process`. The hosted frontend's
document page bundles include Process / resume. An existing hosted saved ticket
view was also confirmed persisted and reapplied the Assigned to me filter.

Authenticated browser upload-to-completion remains unverified: the browser
automation surface returned black screenshots without document controls. The
live service integration above does not replace that hosted HTTP/UI check.
No customer document was uploaded during this verification. A synthetic test
file was prepared for a manual Documents → Upload → Process / resume check.

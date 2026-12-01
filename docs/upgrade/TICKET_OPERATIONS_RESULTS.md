# Ticket operations follow-up

Implemented 1 December 2026. Phase 3 still needs hosted browser/mobile acceptance.

## Delivered

- Page-scoped ticket selection, select-all/clear controls and bulk status/agent/
  team forms. Each result is shown individually; network failures warn that some
  changes may already have committed. No automatic retry of an ambiguous write.
- Omitted assignment fields are preserved under the service's ticket row lock.
  Explicit null clears only the chosen assignment. Empty bulk assignment payloads
  return 422 instead of silently clearing assignments.
- Functional single-ticket assignment form replaces the inert sidebar button.
- Ticket responses now include customer and minimal assignee/team data needed by
  the existing UI. ORM relationships are tenant-checked before serialization,
  including legacy corrupt cross-tenant references; response fields omit secrets.
- Ticket list loads related rows eagerly to avoid per-ticket relationship queries.
- SLA deadline and last recorded routing decision displayed on ticket detail.
  Routing history is bounded, ticket-filterable, and validates the parent tenant.
  No decision is invented if the routing executor has not run.
- Pagination window follows the current page, page numbers clamp after result
  count changes, and stale list responses cannot overwrite newer query results.
- Request-validation errors no longer serialize Python exceptions or return/log
  raw request input. Only error type, location and message are returned.
- SQLite test sessions now use savepoints within a real outer transaction, so
  failed batch items cannot roll back unrelated test fixture rows.
- Root README updated to the actual FastAPI/PostgreSQL architecture and verified
  status, replacing historical Express/MongoDB instructions.

## Verification

Backend: **269 passed, 1 skipped**. Ruff and Black passed. New checks cover omitted
assignment preservation, explicit unassignment, partial foreign-ticket failure,
foreign targets, customer denial, tenant-scoped choices, legacy relationship
masking and bounded routing-history filters.

Frontend lint passed. Turbopack could not bind its local build-worker port under
the sandbox; a clean Webpack production build completed with all 34 pages. The
Webpack intermittently warns about copying the root portal's client-reference
manifest into the local standalone bundle. The build exits successfully and
generates all pages, but that local standalone artifact is not validated for
Docker hosting. Vercel uses its own build/deployment output and must be checked
separately; no standalone-packaging fix is claimed by this release.

Live Prisma/Upstash API smoke checks passed for team assignment, bulk agent
assignment preserving the team, assigned-name serialization and partial bulk
status failure, alongside existing auth/ticket/view/mention checks. Synthetic
application rows were rolled back and the test permission cache removed. Email
and queue dispatch were stubbed; this was not a hosted authenticated API test.

## Acceptance still pending

Hosted bulk selection, assignment, partial results and mobile ticket detail need
an authenticated walkthrough after deployment. The manual hosted document
upload-to-completion result is still unconfirmed. This release does not implement
the remaining shared AI workflow, email delivery or hosted automation executors.

# Phase 3: ticket workflow checkpoint

Implemented on 1 December 2026. Phase 3 remains in progress.

## Delivered

- Validate customer, agent, team and department tenant ownership before ticket writes.
- Server-owned creator identity, customer ownership checks, and internal thread/timeline exclusion.
- Validated ticket text/enums, bounded bulk requests, and explicit bulk success/failure results.
- Server-side sorting across pagination; ticket list now uses that ordering.
- Owner-scoped saved-filter APIs with validated filters and a 100-view limit.
- Idempotent bidirectional related/duplicate links, with self/cross-tenant links rejected.
- Keyword-based similar-subject suggestions, explicitly labeled as keyword matches.
- Ticket detail connection panel supports viewing, adding and removing links.
- Staff-only internal mention notes and personal mention inbox APIs with active tenant-local recipients.
- Row locking for assignment/status/merge operations and same-customer merge validation.
- Additive migration `d2f3a4b5c6d7` applied to Prisma; no existing tables removed.

## Verification

Backend: **247 passed, 1 skipped**, with 2,555 existing/deprecation warnings.
New regression coverage exercises personal saved views, tenant-scoped/idempotent
links and internal mention validation. Copilot API fixtures now create real
tenant-local customers rather than arbitrary nonexistent customer IDs.
Frontend ESLint and production build pass. No browser walkthrough or concurrency
load test has been performed for this checkpoint.

Live Prisma/Upstash checks passed for readiness, signup/login/logout, ticket
create/read/list, analytics, saved view create/list/delete, similar-ticket lookup,
internal mention creation and mention inbox retrieval. Synthetic application rows
were rolled back and the synthetic permission cache removed. Email and queue
dispatch were stubbed; this does not verify deployed workers.

## Still required for Phase 3 completion

Saved-view and mention inbox interfaces, staff mention picker, full bulk-action
interface, routing/SLA presentation, pagination refinements and browser/mobile
walkthroughs remain. Summaries stay deferred to the shared AI workflow phase.
Do not mark the entire project or Phase 3 complete based on this checkpoint.

## Configuration status

Prisma, Upstash and Langfuse credentials are verified. Gemini embeddings work;
generation has both succeeded and returned transient provider failures. Supabase
authentication and the private `supportdesk-documents` bucket are verified. The
local bucket-name mismatch was corrected. The application storage adapter is
still pending: bucket configuration alone does not migrate local uploads.
Public hosting, deployed worker execution, end-to-end evaluation and cost budgets
are still outstanding.

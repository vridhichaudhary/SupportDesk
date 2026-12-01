# Phase 3: ticket workflow checkpoint

Latest follow-up: [bulk actions, assignment forms and routing/SLA presentation](TICKET_OPERATIONS_RESULTS.md).
The remaining UI items listed in earlier checkpoints below have since been
implemented. Hosted/mobile acceptance is still pending; Phase 3 is not marked complete.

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

## Saved-view and mention interface follow-up

The ticket list now supports saving, applying and deleting personal views, plus
mine/unassigned/SLA-overdue filters and a recent mention inbox. Applying a view
restores search, status, priority, category and server sorting. Ticket detail now
offers internal mention notes with a tenant-local active staff picker. The picker
returns names/IDs only, excludes customers, and is covered by an isolation test.
Its first 200 staff are shown; mention inbox returns the latest 50 entries.

Verification: **248 passed, 1 skipped**, frontend lint/build passed. Bulk-action UI,
routing/SLA presentation and browser/mobile verification remain outstanding.

Hosted URLs identified and checked:

- Frontend: https://support-desk-teal-nine.vercel.app (HTTP 200).
- Backend: https://supportdesk-u7pj.onrender.com (`/live` and `/ready` HTTP 200).
- Hosted database and Redis report healthy. Celery reports unhealthy/degraded;
  background jobs are not verified working and must not be represented as complete.
- Credentialed CORS preflight accepts the exact frontend origin.
- Anonymous saved-view requests correctly return 401.
- Render dashboard confirms Free plan, auto-deploy enabled and commit `88ceba7`
  live before this follow-up. Dashboard configuration differs from `render.yaml`.

Pushing code does not itself prove deployment or authenticated behavior; check
the new deployment and perform authenticated browser testing after release.

### Hosted verification of `b52a318`

Vercel reports a successful deployment of this commit. The authenticated Chrome
session displayed the real workspace dashboard and the new ticket-view form,
mention inbox, quick filters and empty ticket table on the production URL.
The hosted backend OpenAPI document includes the new collaborator route, proving
the updated API is deployed rather than merely committed. Liveness/readiness and
credentialed CORS checks passed. Database and Redis report healthy; worker health
remains degraded/unhealthy.

A synthetic saved-view submission was attempted in the user's signed-in
workspace, but persistence/reapplication was not confirmed before browser control
was interrupted and the isolated verification session expired. A synthetic view
may remain with a name beginning `Hosted check`. It was not deleted. Mention
creation through the hosted interface and a mobile walkthrough remain unverified;
the workspace had no tickets. Do not describe all hosted features as working.

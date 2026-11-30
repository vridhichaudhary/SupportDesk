# Phase 2 support operations dashboard

Implemented on 30 November 2026 after Phase 1 commit `e13b310`. The dashboard now displays actual tenant-scoped backend aggregates. No database migration or cloud credentials are required for this phase.

## Delivered functionality

`GET /api/v1/analytics/overview` returns a typed contract with created/resolved counts, active backlog, unassigned queue, first response, resolution duration, SLA compliance/sample size, reviewed AI assistance, zero-filled daily trends, priority/category distributions, team/agent workload, SLA watchlist and recent ticket activity. Staff without the administrative analytics permission receive only their currently assigned tickets. Customer identities cannot access support analytics. Existing executive/manager/agent routes remain available with corrected aggregates or explicit nulls for unmeasured values.

The existing overview screen now uses that endpoint with 7/30/90-day selection, refresh, retry/loading/empty states, line/area/bar/donut charts, real operational signals and matching CSV export. Hardcoded trend percentages, CSAT, knowledge hits, utilization, ratings, escalation counts and routing accuracy are removed from the analytics responses and overview UI. Customer satisfaction explicitly says it has not been collected.

## Metric definitions

- Dates use UTC calendar days, including the current partial day. Backend bounds reporting to 1–365 days. Future records are excluded from the corresponding measured cohorts.
- Created counts/distributions use ticket creation time in the period. Resolved metrics use currently resolved/closed tickets with a resolution timestamp in the period. Deleted and merged source tickets are excluded.
- Active backlog, unassigned queue and workload are current snapshots across all creation dates. Pending and reopened tickets remain active. SLA due-soon means within the next four hours.
- First response averages the earliest public staff reply for tickets created in the period. Internal notes, customer replies and system events do not qualify. The response includes the actual sample count.
- Resolution time is mean ticket lifetime among measured resolutions, excluding invalid negative durations. No measurements return null, not zero hours.
- SLA compliance uses only resolutions with an SLA deadline; no eligible resolutions means null, not 100% compliance.
- Reviewed AI assistance counts distinct resolved tickets with an accepted/edited suggestion and a matching human-review audit before resolution. Multiple drafts count once. Routing and generation alone do not qualify. This is not a claim that AI autonomously resolved or sent a reply.
- Workload charts list the top ten current groups. Personal metrics reflect current assignment, not historical individual-agent attribution; the latter belongs to the workforce phase.
- CSV uses the same scope/date parameters as the screen, serializes structured results, validates export type and protects formula-leading scalar values.

Nightly snapshots now aggregate the previous completed UTC day, tolerate unavailable response/resolution metrics, preserve detailed metrics in JSON and retain idempotent daily replacement.

## Verification

- Full backend suite: **229 passed, 1 skipped**, with 2499 existing/framework deprecation warnings.
- Targeted fixtures verify deleted/merged/future/foreign records, pending backlog, closed resolutions, missing-SLA denominators, duplicate draft reviews, review timestamps, public first response, zero-filled days, role restrictions, export parity, exact UTC start boundaries and daily snapshot null/idempotency behavior.
- Backend lint/format and frontend ESLint/production build pass; frontend generates 34 static pages.
- Browser verification with the local API, SQLite fixture data and real Redis: overview counts, unavailable metrics, charts, seven-day selection and actual CSV download passed. Desktop and 390 × 844 mobile layouts were inspected; the temporary viewport was reset and the test user signed out.
- PostgreSQL/pgvector runtime verification and Google Cloud deployment remain unverified for the reasons recorded in Phase 1. No live Gemini quality or cost claim is introduced.

## Manual verification

1. Deploy the backend and frontend from the same commit. Keep frontend API URL and backend CORS aligned as described in the Phase 1 report.
2. As an Owner/Admin, open Overview, select seven days, refresh and export CSV. Confirm CSV `days`, scope, ticket totals and date buckets match the UI.
3. Create a test ticket, add an internal note and then a public staff reply. Only the public reply should contribute to first response. Assign/unassign it and confirm current backlog/workload changes.
4. Resolve test tickets with an on-time SLA, breached SLA and no SLA. Only the first two belong in the SLA denominator. Soft-deleted/merged tickets must not inflate counts.
5. Repeat as an Agent; personal scope must contain only currently assigned tickets. A Customer must receive 403 for analytics. Empty tenants should see empty charts and unavailable rates.
6. Review and then resolve an AI-assisted ticket when AI is configured. Its review audit must precede resolution to qualify. A merely auto-routed ticket must not qualify.

Phase 3 advanced ticket management is next. Vertex AI, LangGraph, tracing, model-cost accounting and cloud infrastructure remain subsequent phases.

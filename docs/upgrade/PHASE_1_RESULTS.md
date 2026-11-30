# Phase 1 production prerequisites and workspace shell

Implemented on 30 November 2026. Application changes are committed directly to `main` at the user's request. No database migration or live cloud deployment is part of this phase.

## Delivered behavior

- Google/GitHub OAuth cannot produce fabricated identities when credentials are absent, partial or legacy mock values. Both initiation and exchange fail closed; verified provider email is required. Existing state/nonce replay protection remains.
- Suggestion actions join the parent ticket and enforce organization and non-deleted status. Reviewing requires both AI suggestion and reply permissions; acceptance still does not send a customer reply.
- Direct KB routes enforce permission-check results. Customer article reads and AI retrieval include only published public articles. Staff retrieval respects read permissions; restricted team/department articles are limited to author/admin because no explicit audience links exist in the current schema. Older article versions require editing/management permission.
- Uploaded documents are staff-only and no longer served under public `/static`. Authorized downloads validate tenant, read permission, deletion state and local path containment; the document detail page uses an authenticated download.
- Missing, invalid, zero/nonfinite or failed embeddings produce explicit errors instead of fake vectors or successful empty indexing. Raw query/input previews are removed from embedding/retrieval logs.
- The existing admin shell now has grouped support navigation, real organization/profile data, responsive navigation with focus management, real ticket/article search, loading/error states and backend session logout. Existing routes remain available; no unfinished product modules were added as navigation placeholders.
- Typed workspace/search contracts are introduced incrementally through declarations/JSDoc. CSP uses the configured API origin instead of hardcoding local port 8000.
- Lockfile resolves Axios 1.21.1 and Sentry 11.21.0. Sentry collection explicitly excludes customer/user/cookie/header/body/query/GenAI/database/queue data and replay sampling is disabled. Node minimum is 20.19.0, matching the reviewed [Sentry migration requirements](https://github.com/getsentry/sentry-javascript/blob/develop/MIGRATION.md).

## Verification

| Check | Result |
| --- | --- |
| Full backend suite | 222 passed, 1 skipped; 2395 existing/framework deprecation warnings |
| Ruff | Passed |
| Black | Passed across src/tests |
| Python dependency consistency | Passed |
| Frontend ESLint | Passed |
| Next.js production build | Passed, 34 static pages generated |
| npm audit | Zero reported advisories after updates; point-in-time registry result |
| Browser with local API and Redis | Staff login, actual workspace identity, ticket/article search, ticket result navigation and sign-out passed |
| Mobile browser at 390 × 844 | Drawer, focus entry, Escape dismissal and focus return passed; viewport restored |

41 new regression cases cover unconfigured OAuth across environments, cross-tenant draft mutation, deleted-ticket mutation, restricted/public retrieval, corrupted parent tenant associations, revoked reads, customer KB mutations/version access, real chat source filtering, missing/invalid/provider-error embeddings and protected document download. Existing ticket/KB/OAuth suites remain green. The existing staff retrieval test now supplies its actor explicitly; caller-less retrieval defaults to public access.

The browser ran against an isolated SQLite fixture database plus real local Redis with synthetic local ticket/article data. Docker was unavailable; local PostgreSQL initialization was blocked by shared-memory sandbox restrictions. PostgreSQL/pgvector migrations, real OAuth provider exchanges, live Gemini and deployed Cloud Run behavior are not claimed as verified. The live Gemini test remains skipped. An initial development preview failed because the sandbox could not start macOS file-event monitoring; the production build/server was used for browser checks.

## Manual deployment and verification

1. Install frontend dependencies from the committed lockfile with `npm ci` on Node 20.19+ (or the supported Node 22 runtime). Run frontend lint/build and backend tests before redeployment.
2. Set `NEXT_PUBLIC_API_BASE_URL` to the actual API URL when building the frontend. Set backend `FRONTEND_URL`/CORS to the exact frontend origin. The frontend build now derives its CSP API origin from the same setting.
3. For enabled social providers, configure both client ID and secret privately in the deployment environment and register the exact frontend callback URL. Unconfigured providers now return 503 instead of a mock login. Use regular email/password login while social credentials are unavailable.
4. Configure the existing embedding provider credentials before indexing or AI retrieval. Retry failed documents after correcting credentials. Previously stored zero vectors must be audited/reindexed before quality claims; this phase does not silently rewrite existing knowledge data. Vertex provider migration follows in Phase 4.
5. Verify Owner/Agent/Customer accounts in isolated test organizations. Search a known ticket/article, open its result, use mobile navigation, review a draft and sign out. A foreign tenant's suggestion must return 404 without changes. A customer must not read internal/draft/restricted articles or raw documents.
6. Open a staff document detail and download through the new button. Existing public document URLs intentionally no longer work; use the authenticated endpoint. Cloud Storage replaces local file persistence in the knowledge/cloud phases.

## Remaining scope

The current dashboard still contains historical fixed metrics; Phase 2 replaces them. Advanced ticket controls, full automation, Vertex/LangGraph, durable model accounting, cloud traces, live evaluations and Google Cloud deployment remain the subsequent phases. This release improves the existing application; it does not establish whole-product production readiness.

# SupportDesk production AI upgrade

Latest ticket release: [bulk operations, assignment and routing presentation](TICKET_OPERATIONS_RESULTS.md).

Free-host document execution: [request-driven processing results](DOCUMENT_PROCESSING_RESULTS.md).

Private document storage adapter: [implementation, verified results and Render activation](PRIVATE_STORAGE_RESULTS.md).

Latest implementation checkpoint: [Phase 3 ticket workflow progress](PHASE_3_PROGRESS.md).
Phase 3 is in progress; private storage integration and public deployment remain pending.

**Current deployment decision (1 December 2026):** the user selected free services
after the Google Cloud trial ended. Use the Gemini Developer API and existing
Prisma Postgres. The original Google Cloud design below is historical, not a claim
of deployment. See [free service setup and live database verification](FREE_TIER_SETUP.md)
for completed checks, limitations, and the next manual setup gate.
The [LLM observability foundation](LLM_OBSERVABILITY_RESULTS.md) now includes
verified private Langfuse observations for live embedding success and generation
failures. This does not mark the remaining AI/evaluation phases complete.

Phase 0 completed on 23 November 2026 against commit `156d9f4`. Phase 1 security prerequisites and workspace shell were implemented on 30 November 2026; see [Phase 1 results](PHASE_1_RESULTS.md). Phase 2 real support analytics and dashboard are also implemented; see [Phase 2 results](PHASE_2_RESULTS.md). Google Cloud provisioning has not started. This proposal preserves SupportDesk as a customer support product and extends its existing FastAPI and Next.js applications.

## Review order

1. [Repository audit](REPOSITORY_AUDIT.md): verified foundations, defects and baseline checks.
2. [Current architecture](CURRENT_ARCHITECTURE.md): actual entry points and reusable modules.
3. [Target and gaps](TARGET_GAP_ANALYSIS.md): Google Cloud architecture and feature acceptance criteria.
4. [Dependency compatibility](DEPENDENCY_COMPATIBILITY.md): installed versions and migration constraints.
5. [Database change plan](DATABASE_CHANGE_PLAN.md): additive schema and migration strategy.
6. [Google Cloud migration](GCP_MIGRATION_PLAN.md): deployment decisions and account setup steps.
7. [Implementation backlog](IMPLEMENTATION_BACKLOG.md): phases, affected files, verification and exit gates.

The supplied implementation brief says “Prepare a proposed implementation plan and wait for approval before large architectural changes” and specifies documentation only for Phase 0. Approval of this proposal authorizes incremental application implementation through the listed phases; cloud billing, account access and live data migration still require the corresponding account setup and deployment details. Never send credentials in chat.

## Proposed first implementation

Start with production prerequisites: reject unconfigured OAuth in production, scope suggestion actions to the actor's organization, enforce knowledge visibility by caller, remove production mock embeddings, correct dashboard accounting and remediate dependency advisories. Then deliver the shell and operations dashboard before expanding the AI workflow.

Google Cloud target: Cloud Run API, Vertex AI Gemini through Google Gen AI SDK, Cloud SQL with pgvector, Memorystore, private Cloud Storage, Celery on a Cloud Run worker pool where supported, and Cloud Run Jobs for migrations and evaluation. Keep the current frontend deployment and existing support APIs compatible.

## Baseline results

- Backend: 181 passed, 1 skipped; 2018 warnings. Tests use SQLite and mocked external dependencies.
- Frontend: ESLint passed; Next.js production build passed, generating 34 static pages.
- Backend installed requirements: `pip check` passed.
- Alembic: one head, `c1a8f9b2d4e6`; live PostgreSQL migrations not exercised.
- npm audit: 18 advisories: 13 moderate, 4 high, 1 critical. See dependency report.
- No deployed Gemini inference, cloud resources, database migration, load benchmark or billing savings were validated in Phase 0.

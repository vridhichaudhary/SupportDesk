# SupportDesk AI

An AI-assisted, multi-tenant customer support application built with **Next.js,
FastAPI, PostgreSQL/pgvector and Gemini**. The project is being upgraded in phases;
implemented features and hosted verification are tracked separately.

- [Hosted frontend](https://support-desk-teal-nine.vercel.app)
- [Hosted API readiness](https://supportdesk-u7pj.onrender.com/ready)
- [Implementation status and evidence](docs/upgrade/README.md)

## Architecture

```mermaid
flowchart LR
    UI[Next.js on Vercel] --> API[FastAPI on Render]
    API --> DB[Prisma Postgres + pgvector]
    API --> Redis[Upstash Redis]
    API --> Files[Private Supabase Storage]
    API --> Gemini[Gemini Developer API]
    API --> Traces[Langfuse metadata-only traces]
```

The backend uses SQLAlchemy and Alembic. Prisma Postgres is the database host;
SupportDesk does not require Prisma ORM. Authentication and tenant authorization
remain in the FastAPI application. Private documents are downloaded through
permission-checked API endpoints.

The current deployment uses free services. Google Cloud Run and Vertex AI were
part of an earlier proposal and **have not been deployed**. Free-host availability
and provider quotas apply; this is not an always-on production SLA.

## Implemented functionality

- Tenant-scoped tickets, conversations, internal notes, lifecycle transitions,
  assignment, merges and per-ticket bulk results.
- Personal saved ticket views, related/duplicate links, keyword similarity and
  staff mention notes/inbox. Suggestions do not automatically merge tickets.
- Server-sorted ticket pagination, agent/team pickers and recorded routing history.
- Real analytics with consistent UTC filters, CSV export, explicit empty states
  and unavailable metrics instead of fabricated CSAT or resolution values.
- Staff-only document upload/download with private Supabase storage support.
- Bounded request-driven document processing: parse, embed in small batches,
  save progress in PostgreSQL, and resume after interruption. The browser must
  remain open to drive processing; no always-on document worker is required.
- Gemini-backed drafts, knowledge answers and classification with existing
  fallback behavior. Gemini generation availability has been intermittent.
- Optional sampled Langfuse traces for model, latency, available token counts and
  error types. Prompts, answers and document content are excluded from this exporter.

## Current verification

Backend regression suite: **304 passed, 1 skipped**. Frontend lint passes; the
latest production build generated 34 pages using Webpack in the local sandbox.
Tests use isolated SQLite databases and mocked external providers. Separate live
Prisma/Redis API checks and Supabase/Gemini ingestion checks are documented below.

- [Ticket management progress](docs/upgrade/PHASE_3_PROGRESS.md)
- [Private storage results](docs/upgrade/PRIVATE_STORAGE_RESULTS.md)
- [Document execution results](docs/upgrade/DOCUMENT_PROCESSING_RESULTS.md)
- [LLM observability results](docs/upgrade/LLM_OBSERVABILITY_RESULTS.md)
- [Shared Gemini provider results](docs/upgrade/GEMINI_PROVIDER_RESULTS.md)
- [Draft validation results](docs/upgrade/DRAFT_VALIDATION_RESULTS.md)

A passing test suite or deployed endpoint does not prove every hosted workflow.
The manual hosted document upload-to-completion check is still awaiting a result.
Recent bulk/assignment interfaces also require hosted browser/mobile verification.

## Development

Use Python 3.13 and Node.js >=20.19.0. Dependency versions are in the backend
requirements files and frontend lockfile.

Backend, from `support-portal-backend`:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt -r requirements-dev.txt
# Create an ignored .env with your development configuration.
python -m alembic upgrade head
python -m uvicorn src.main:app --reload --port 8000
```

Minimum development configuration:

```dotenv
ENVIRONMENT=development
DATABASE_URL=postgresql://USER:PASSWORD@POOLED_HOST:5432/DATABASE?sslmode=require
DIRECT_URL=postgresql://USER:PASSWORD@DIRECT_HOST:5432/DATABASE?sslmode=require
REDIS_URL=rediss://default:PASSWORD@REDIS_HOST:6379
FRONTEND_URL=http://localhost:3000
```

Configure `GEMINI_API_KEY` and your available `GEMINI_MODEL` for AI operations.
Production requires its own strong, stable `SECRET_KEY`, correct frontend origin,
reachable Redis and the provider credentials. Never commit `.env` or paste secrets
into issues. See [free-service setup](docs/upgrade/FREE_TIER_SETUP.md) for optional
Supabase/Langfuse settings and deployment details.

Frontend, from `support-portal-frontend`:

```sh
npm ci
# Set NEXT_PUBLIC_API_BASE_URL=http://localhost:8000/api/v1 in .env.local.
npm run dev
```

Only public API origin configuration belongs in `NEXT_PUBLIC_` variables. Database,
Gemini, Langfuse and Supabase secret keys belong only on the backend.

## Checks

Backend:

```sh
python -m pytest -q
python -m ruff check src tests
python -m black --check src tests
python -m src.verify_database
```

The database verification command uses your configured database in read-only mode.
Install development dependencies before linting. For frontend checks:

```sh
npm run lint
npm run build
```

If the local sandbox blocks Turbopack build-worker port binding, use
`npm run build -- --webpack`. Hosted deployment must still be checked separately.

## Remaining work

Routing, KB indexing, webhook delivery and scheduled analytics/SLA tasks still
need a working hosted executor. Email currently uses the console provider, so
real email delivery is not verified. The shared Gemini provider migration is
implemented; the AI workflow graph,
comprehensive evaluation datasets and quality gates, budget enforcement, complete
browser/mobile validation, and load testing remain unfinished. Telemetry cost
estimates are not evidence of billed costs or monetary savings.

See the [implementation backlog](docs/upgrade/IMPLEMENTATION_BACKLOG.md) for the
remaining phases and acceptance criteria.

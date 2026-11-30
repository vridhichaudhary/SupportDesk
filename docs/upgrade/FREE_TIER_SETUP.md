# Free service setup and database verification

Updated 1 December 2026. The user's free-service requirement supersedes the paid
Google Cloud deployment proposal. Use the Gemini Developer API and existing Prisma
Postgres database. Cloud Run, Vertex AI, Cloud SQL and Memorystore have not been
deployed. The support product and remaining feature acceptance criteria still apply;
this change of providers does not mark the unfinished phases complete.

## Prisma Postgres: completed

Both private connection URLs were tested successfully. The existing database had
22 tables, migration `35c2593f1959`, no pgvector extension and no application rows.
Some tables existed beyond the recorded migration, preventing a normal upgrade.

The user explicitly approved rebuilding the empty application schema. Before the
rebuild, a private schema snapshot was saved outside the repository. An exclusive
lock and a second emptiness check guarded deletion. The existing public schema and
its permissions were preserved. All repository migrations then completed through
`c1a8f9b2d4e6` using the direct Prisma connection.

Verified against the live database:

- 52 tables, with every current model table and column present.
- Every enum value used by current models exists.
- pgvector 0.8.1, a 768-dimensional knowledge embedding column, and a ready HNSW index.
- A synthetic vector distance query produced the expected result.
- All 41 registered permissions, three system roles (OWNER, ADMIN, AGENT), and 90 role grants.
- Synthetic API checks: owner signup 201, profile 200, ticket creation 201,
  ticket detail/list 200, analytics overview 200, login 200, logout 200.

The API checks used the real FastAPI routes and Prisma Postgres inside an external
transaction with savepoints. All synthetic application data was rolled back.
Redis was replaced with an in-memory test double; email and queue delivery were
stubbed. These checks do not verify live Redis, email, asynchronous processing,
browser behavior, or a public deployment.

Backend regression suite: **229 passed, 1 skipped** with 2,499 warnings. Ruff and
Black passed for the changed Python files.

Keep configuration in the ignored backend `.env` or deployment secret settings:

```dotenv
DATABASE_URL=postgresql://USER:PASSWORD@POOLED_HOST:5432/DATABASE?sslmode=require
DIRECT_URL=postgresql://USER:PASSWORD@DIRECT_HOST:5432/DATABASE?sslmode=require
```

The API uses `DATABASE_URL`. Alembic uses `DIRECT_URL` when configured, falling back
to `DATABASE_URL` for existing installations. URL-encoded credentials are preserved
through Alembic's ConfigParser. No Prisma ORM rewrite is required.

From `support-portal-backend`, run these commands using the project's Python environment:

```sh
python -m alembic upgrade head
python -m src.verify_database
```

The verification command is read-only and checks migration head, model coverage,
enum values, vector extension/dimensions/index readiness, and permission seeds.
It does not compare every constraint/default or prove every application feature.
The destructive one-off rebuild is deliberately not part of normal startup or
deployment commands. Future changes must use additive migrations.

## Gemini: connectivity verified

The configured embedding endpoint returned HTTP 200 with a valid, nonzero,
finite 768-dimensional vector from synthetic input. Text generation with the
configured `gemini-3.8-flash` model initially returned HTTP 503 UNAVAILABLE; one
subsequent attempt timed out. A later call through the application's current
Google generative AI SDK succeeded and returned text (109 total tokens). Model
metadata also confirmed support for `generateContent`. No model substitution or
billing upgrade was made. These are connectivity checks, not evaluation of ticket
classification, draft quality or end-to-end RAG. Keep the API key private and use
synthetic test data.

## Redis: completed

Upstash authenticated successfully over TLS with certificate validation. An
isolated 30-second key passed write, read and TTL checks and was deleted. The API
was then exercised with both real Prisma and real Upstash dependencies:

- `/ready` returned 200 with healthy database/Redis and worker status `not_checked`.
- Signup, authenticated profile, ticket create/read/list, analytics, login and
  logout passed. The real permission cache was populated with a valid expiry.
- Synthetic application data was rolled back, and the synthetic user's Redis
  permission cache was deleted. Email and queue dispatch remained stubbed.
- Celery's configured result backend also passed a TLS PING; no worker, Beat
  scheduler, or background task was started or verified.

Celery now uses the same validated `.env` configuration as the API instead of
silently falling back to localhost. Both Celery Redis transports and the API Redis
pool require certificate verification for `rediss://` URLs. Health failures log
exception types without exposing connection strings.

Set `CELERY_HEALTH_CHECK_ENABLED=false` when no worker is deployed. This setting
was saved locally; it avoids publishing worker-inspection messages during every
readiness request and explicitly reports worker status as `not_checked`. It does
not disable task dispatch, execute queued jobs, or replace the future durable job
execution design. Normal installations retain the existing enabled default.

Regression verification: **234 passed, 1 skipped**, including dotenv/TLS transport
configuration, disabled-probe behavior, and credential-safe health logging. Ruff
passed for all changed Python files; Black formatted them.

### Setup reference

Use an existing free Redis database if available. Otherwise:

1. Sign in to the [Upstash Console](https://console.upstash.com/).
2. Open Redis, choose Create Database, name it `supportdesk-redis`, and select a
   nearby primary region and the Free plan shown in your account.
3. Open the database's connection details. Copy the TCP connection URL with TLS
   and read/write credentials, rather than the HTTPS REST URL or a read-only token.
4. Save the connection URL as `REDIS_URL` in the ignored backend `.env`:

   ```dotenv
   REDIS_URL=rediss://default:YOUR_PASSWORD@YOUR_ENDPOINT:YOUR_PORT
   ```

5. Verify TLS connectivity and a short-lived isolated key before deploying.

See [Upstash setup documentation](https://upstash.com/docs/redis/overall/getstarted).
Do not start continuous Celery polling against a free Redis quota. The hosted job
execution strategy, durable document storage, observability service and free host
deployment still need to be implemented and verified before deployment is complete.

## Langfuse: completed

Project credentials authenticated and the metadata-only tracing integration is
implemented. Live embedding success and generation failures were exported and
read back with content exclusion verified. See [observability results](LLM_OBSERVABILITY_RESULTS.md)
for scope, test evidence and current Gemini availability limitations.

### Setup reference

Create a Langfuse Cloud account and a project named `supportdesk-ai`. Select the
Hobby plan, which currently requires no credit card and includes 50,000 units per
month with 30 days of data access. See [current pricing](https://langfuse.com/pricing).

In the project, open Settings → API Keys and create project credentials. Save
these values in the ignored backend `.env`:

```dotenv
LANGFUSE_PUBLIC_KEY=pk-lf-YOUR_PUBLIC_KEY
LANGFUSE_SECRET_KEY=sk-lf-YOUR_SECRET_KEY
LANGFUSE_BASE_URL=https://cloud.langfuse.com
```

Use the host matching the region selected in your account: the example is EU;
US uses `https://us.cloud.langfuse.com`. See [official credential and region
documentation](https://langfuse.com/docs/api-and-data-platform/features/cli).
Never paste keys in chat or commit `.env`. Set `LANGFUSE_ENABLED=true` to enable
the integration and optionally `LANGFUSE_SAMPLE_RATE=0.1` to sample 10% of calls.

## Next manual gate: private file storage

The current backend saves uploaded documents locally. A free host with ephemeral
disk cannot preserve those uploads across restarts. Use Supabase Storage for
durable private files; Prisma remains the application database. Supabase supplies
a database as part of its project, but SupportDesk will not migrate to it.

1. Create a project on the Free plan in the [Supabase dashboard](https://supabase.com/dashboard).
2. In Storage, create a bucket named `supportdesk-documents`. Keep **Public bucket
   off** and do not add public access policies.
3. Copy the project's HTTPS API URL from its API/connection settings.
4. In Settings → API Keys, create/copy a backend **secret key** (`sb_secret_...`).
   Use the secret key rather than the publishable/anonymous key.
5. Save these values in the ignored backend `.env`:

   ```dotenv
   SUPABASE_URL=https://YOUR_PROJECT_REF.supabase.co
   SUPABASE_SECRET_KEY=sb_secret_YOUR_SECRET_KEY
   SUPABASE_STORAGE_BUCKET=supportdesk-documents
   ```

6. Tell the assistant **done** without sharing the credentials. The next check will
   verify the bucket is private, then implement and test the storage adapter.

Supabase currently includes [1 GB free file storage](https://supabase.com/docs/guides/storage/pricing).
See [private bucket behavior](https://supabase.com/docs/guides/storage/buckets/fundamentals)
and [backend secret keys](https://supabase.com/docs/guides/getting-started/api-keys).
These variables do not change storage behavior until the adapter is implemented.

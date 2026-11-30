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

## Gemini: partially verified

The configured embedding endpoint returned HTTP 200 with a valid, nonzero,
finite 768-dimensional vector from synthetic input. Text generation with the
configured `gemini-3.8-flash` model returned HTTP 503 UNAVAILABLE; one subsequent
attempt timed out. Successful text generation, ticket classification, draft
quality and end-to-end RAG are therefore not yet verified. No model substitution
or billing upgrade was made. Keep the API key private and use synthetic test data.

## Next manual gate: Redis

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

5. Tell the assistant **done**, without pasting the secret. The next check will
   verify TLS connectivity and a short-lived isolated key.

See [Upstash setup documentation](https://upstash.com/docs/redis/overall/getstarted).
Do not start continuous Celery polling against a free Redis quota. The hosted job
execution strategy, durable document storage, observability service and free host
deployment still need to be implemented and verified before deployment is complete.

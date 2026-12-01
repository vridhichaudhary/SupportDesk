# SupportDesk AI Deployment Guide

## Active hosting: Render and Vercel

The current backend runs at https://supportdesk-u7pj.onrender.com and the frontend
at https://support-desk-teal-nine.vercel.app. They deploy using their existing
GitHub integrations. They do not use a separately managed SSH server.

In Render, the existing backend service should be linked to this repository's
`main` branch with auto-deploy enabled. In Vercel, the existing project should
use `main` as its production branch. Keep credentials in each provider's
environment settings. The current `render.yaml` describes an older optional
worker setup; do not apply it to provision paid workers for the free deployment.

After successful main-branch push CI, `.github/workflows/deploy.yml` runs
**Verify Hosted Services**. It checks backend liveness, database/Redis readiness
and frontend HTTP availability, retrying for up to approximately ten minutes to
allow a cold start. A degraded Celery worker is reported explicitly, not treated
as proof that background jobs work. Checks need no SSH secrets or deploy hooks.

Provider Git integrations perform deployment independently of this verification
job. An available URL can still serve an older revision. Check the deployed commit
in Render Events and Vercel Deployments, then perform authenticated feature tests.
If a provider deployment fails, inspect that provider's build/runtime logs.

The old **Deploy to Production** run failed with `missing server host` because it
attempted SSH with an unset `SERVER_HOST`. No SSH server configuration is needed
for the active hosting. Historical failed runs remain in GitHub; new successful
CI runs use the replacement workflow. Rerunning an old run uses its old definition.

Run the same public availability checks locally with Python 3.13:

```bash
python scripts/check_hosted_services.py --wait-seconds 0
```

References: [Render deploys](https://render.com/docs/deploys),
[Vercel Git deployments](https://vercel.com/docs/git).

## Optional self-hosted Docker setup

The remaining sections describe the older Docker Compose option, not the active
Render/Vercel deployment. Its server resources and packaging need independent
validation before adoption.

## Prerequisites

- A Linux server (Ubuntu 22.04 recommended)
- Minimum 4GB RAM, 2 vCPUs (8GB recommended)
- Docker and Docker Compose installed
- A domain name pointing to the server IP

## 1. Initial Setup

Clone the repository and prepare the environment:

```bash
git clone https://github.com/your-org/supportdesk.git /opt/supportdesk
cd /opt/supportdesk
```

Create the production environment file:

```bash
cp .env.example .env.production
nano .env.production
```

**Critical `.env.production` Variables:**
- `SECRET_KEY`: Must be a long, random string (e.g., `openssl rand -hex 32`)
- `POSTGRES_PASSWORD`: Strong database password
- `REDIS_PASSWORD`: Strong Redis password
- `ENVIRONMENT`: Must be set to `production`
- `FRONTEND_URL`: Your public domain (e.g., `https://support.example.com`)
- `NEXT_PUBLIC_API_BASE_URL`: `https://support.example.com/api/v1`

## 2. Generate SSL Certificates

We use Nginx as a reverse proxy. Before starting Nginx, generate SSL certificates using Let's Encrypt:

```bash
sudo apt install certbot
sudo certbot certonly --standalone -d support.example.com
```

Update `docker-compose.prod.yml` to mount the certificates into the Nginx container (uncomment the SSL volume mounts).

## 3. Deploy

Start the production stack:

```bash
docker-compose -f docker-compose.prod.yml up -d
```

Verify everything is running:

```bash
docker-compose -f docker-compose.prod.yml ps
docker-compose -f docker-compose.prod.yml logs -f backend
```

## 4. Run Migrations

Initialize the database schema:

```bash
docker exec -it supportdesk_backend alembic upgrade head
```

## 5. Self-hosted automation

The active workflow does not build/publish GHCR images or deploy Docker Compose
over SSH. If self-hosting is adopted later, implement and verify a separate,
explicitly configured release workflow for that infrastructure.

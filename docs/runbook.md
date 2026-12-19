# Linux server runbook

This runbook deploys the app on one Linux server with Docker Compose and Caddy. GitHub, OpenRouter, and Tavily credentials are supplied by the operator; this repository contains placeholders only.

## 1. Prepare the host

Install Docker Engine and the Docker Compose plugin. Set a DNS `A` record (and `AAAA` only if IPv6 is configured) for the chosen hostname to the server. Allow inbound TCP ports 80 and 443; Caddy uses them to obtain and renew HTTPS certificates. Keep port 8000 and PostgreSQL port 5432 closed to the public internet.

Clone the repository and create the private configuration file:

```sh
cp .env.example .env
chmod 600 .env
```

Edit `.env` and replace every placeholder. Do not commit or paste the file into issue trackers.

## 2. Generate application and database secrets

Generate independent random values locally; do not reuse the session secret as the database password:

```sh
python3 -c 'import secrets; print(secrets.token_urlsafe(48))'
```

Use one generated value for `SESSION_SECRET` and a different generated URL-safe value for `POSTGRES_PASSWORD`. Set the same database password in `DATABASE_URL` if using the URL outside Compose; Compose constructs the container URL from `POSTGRES_USER`, `POSTGRES_PASSWORD`, and `POSTGRES_DB`. The session secret must be at least 32 characters.

## 3. Configure GitHub OAuth

Create a GitHub OAuth App in your account or organization settings. Set its homepage to `https://YOUR_DOMAIN` and callback URL to exactly:

```text
https://YOUR_DOMAIN/api/v1/auth/github/callback
```

Copy its client ID and client secret into `GITHUB_CLIENT_ID` and `GITHUB_CLIENT_SECRET`. The app requests only `read:user`; it does not store the GitHub access token. GitHub account sign-up is open to any account by design. Add infrastructure-level abuse monitoring and review provider usage regularly.

For local development, register a separate OAuth app with callback `http://localhost:8000/api/v1/auth/github/callback` and use `APP_ENV=development`, `SECURE_COOKIES=false`, `FRONTEND_ORIGIN=http://localhost:5173`, and that callback URL.

## 4. Configure model and search providers

- Create an OpenRouter API key and set `OPENROUTER_API_KEY`.
- Select a model available to your OpenRouter account and set its exact identifier in `OPENROUTER_MODEL`.
- Optionally set `GROQ_API_KEY` to enable a fallback through Groq. Set `GROQ_MODEL` to the exact Groq model ID you want to use; `.env.example` uses `qwen/qwen3.8-27b`. Leave the key empty to use OpenRouter only.
- Create a Tavily API key and set `TAVILY_API_KEY`.

NeMo Guardrails runs inside the FastAPI process. Benzene uses OpenRouter by default, and the provider control in the chat header lets an authenticated user choose either configured provider. The selected provider is tried first; the other configured provider is used as fallback if that call fails. The baseline does not require a separate NVIDIA NIM service or NVIDIA API key. Input and output safety rails make additional model calls, so include their latency and cost in provider limits. Answers based on web search must include valid source indices, but citation checks do not prove that every claim is entailed by its source. Groq's Qwen 3.8 27B is currently marked Preview and has free-tier usage limits; check the current Groq rate-limit page before relying on it for sustained traffic.

## 5. Configure production URLs

Set:

```text
APP_ENV=production
SECURE_COOKIES=true
PUBLIC_DOMAIN=YOUR_DOMAIN
FRONTEND_ORIGIN=https://YOUR_DOMAIN
GITHUB_CALLBACK_URL=https://YOUR_DOMAIN/api/v1/auth/github/callback
ACME_EMAIL=you@example.com
```

Use the hostname only for `PUBLIC_DOMAIN`, with no scheme or path. `FRONTEND_ORIGIN` and the callback must use HTTPS. Keep the `DATABASE_URL` driver as `postgresql+asyncpg` and its host will be set to the Compose database service at runtime.

## 6. Start and inspect the stack

```sh
docker compose config --quiet
docker compose up --build -d
docker compose ps
docker compose logs --tail=100 api web db
```

The API container applies Alembic migrations before Uvicorn starts. Check:

```sh
curl --fail https://YOUR_DOMAIN/health/live
curl --fail https://YOUR_DOMAIN/health/ready
```

The ready endpoint verifies PostgreSQL connectivity. Then open `https://YOUR_DOMAIN` and sign in with GitHub. The public API and frontend use the same HTTPS origin.

## 7. Back up and restore PostgreSQL

Run backups outside the database container and store them in an access-controlled location:

```sh
backup_name="chatbot-$(date -u +%Y%m%dT%H%M%SZ).sql"
docker compose exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB"' > "$backup_name"
```

Test restores on a separate database before relying on backups. To restore into a stopped or disposable deployment, pipe a reviewed dump into `psql`:

```sh
docker compose exec -T db sh -c 'psql -U "$POSTGRES_USER" "$POSTGRES_DB"' < backup.sql
```

The database volume survives container replacement but is not a backup. Back up Caddy's `/data` volume if preserving certificate state is useful; it can also obtain certificates again.

## 8. Update and rollback

Before an update, take a database backup and review migration changes. Then:

```sh
git pull
docker compose up --build -d
docker compose ps
curl --fail https://YOUR_DOMAIN/health/ready
```

Alembic upgrades run on API startup. If a release fails, inspect container logs and restore the application image/version first. Restore PostgreSQL only when a migration changed data incompatibly; database restore overwrites newer records.

## 9. Local development

Use Python 3.12+, uv, Node.js 24+, npm, and PostgreSQL. Set development values in a private `.env`, start PostgreSQL locally, then:

```sh
uv sync --project backend --group dev
uv run --project backend alembic -c backend/alembic.ini upgrade head
uv run --project backend uvicorn chatbot.main:app --reload --reload-dir backend/src --reload-include "*.yml" --port 8000 --no-access-log
```

In another terminal:

```sh
npm --prefix frontend ci
npm --prefix frontend run dev
```

Open `http://localhost:5173`. Vite proxies API and health requests to port 8000. Use a separate GitHub OAuth App for local development.

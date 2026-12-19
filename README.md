# Fieldnotes chatbot

Fieldnotes is a source-backed chatbot with a React/TypeScript interface, a FastAPI REST API, PostgreSQL conversation history, GitHub OAuth, OpenRouter generation, Tavily search, and NVIDIA NeMo Guardrails.

Anyone with a GitHub account can sign in. Factual questions are searched with Tavily; answers include source links and citation checks. If search or safety checks fail, the API does not silently return an unchecked factual answer. This improves traceability but cannot guarantee that every generated statement is correct.

## Repository layout

```text
backend/    FastAPI app, SQLAlchemy models, Alembic migrations, tests, Python lockfile
frontend/   React/TypeScript app, Vite build, Caddy static server and reverse proxy
docs/       Architecture and server runbook
docker-compose.yml
.env.example
```

## Server deployment

The supported deployment is Docker Compose on a Linux server. Caddy serves the frontend and obtains HTTPS certificates; PostgreSQL is on an internal Docker network and has a persistent volume. See [the deployment runbook](docs/runbook.md) for the full GitHub, OpenRouter, Tavily, domain, secret, startup, backup, and update procedure.

1. Copy `.env.example` to `.env` and replace every `REPLACE_`, `YOUR_`, and `GENERATE_` value. Never commit `.env`.
2. Register a GitHub OAuth App with callback `https://YOUR_DOMAIN/api/v1/auth/github/callback`.
3. Point the domain to the server and allow inbound TCP ports 80 and 443.
4. Start the stack:

   ```sh
   docker compose up --build -d
   docker compose ps
   ```

5. Confirm readiness at `https://YOUR_DOMAIN/health/ready`.

Compose runs `alembic upgrade head` before starting the API. The database port is not published to the host.

## Local development

Use Python 3.12+, uv, Node.js 24+, npm, and PostgreSQL 17+. Copy `.env.example` to `.env`, then set `APP_ENV=development`, `SECURE_COOKIES=false`, `FRONTEND_ORIGIN=http://localhost:5173`, and a local GitHub callback URL of `http://localhost:8000/api/v1/auth/github/callback`. Configure real GitHub, OpenRouter, and Tavily credentials before starting the app; no working credentials are included in this repository.

Start PostgreSQL, then run the backend:

```sh
uv sync --project backend --group dev
uv run --project backend alembic -c backend/alembic.ini upgrade head
uv run --project backend uvicorn chatbot.main:app --reload --port 8000 --no-access-log
```

In another terminal, start the frontend:

```sh
npm --prefix frontend ci
npm --prefix frontend run dev
```

Vite proxies `/api` and `/health` to FastAPI. Open `http://localhost:5173`.

## REST API

All application routes use `/api/v1`. Resource IDs are UUIDs; list endpoints accept validated `limit` and `offset` query parameters. Cookie-authenticated writes require the CSRF token returned by `GET /api/v1/auth/csrf` in the `X-CSRF-Token` header.

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/auth/github/login` | Start GitHub OAuth |
| `GET` | `/auth/github/callback` | Complete OAuth and create a session |
| `GET` | `/auth/me` | Current signed-in user |
| `GET` | `/auth/csrf` | Get the CSRF request token |
| `POST` | `/auth/logout` | Revoke the current session |
| `GET`, `POST` | `/conversations` | List or create conversations |
| `GET`, `DELETE` | `/conversations/{conversation_id}` | Read or delete an owned conversation |
| `GET`, `POST` | `/conversations/{conversation_id}/messages` | Read history or send a message |
| `GET` | `/health/live`, `/health/ready` | Liveness and readiness checks |

## Checks

```sh
uv run --project backend --no-sync pytest backend/tests -q
uv run --project backend --no-sync ruff check backend/src backend/tests
uv run --project backend --no-sync pip-audit
npm --prefix frontend run typecheck
npm --prefix frontend run test
npm --prefix frontend run build
```

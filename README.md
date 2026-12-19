<div align="center">

<img src="docs/assets/benzene-mark.svg" alt="Benzene logo: a stylized benzene ring" width="76" height="76">

# Benzene

### Research answers with the sources in view.

An evidence-backed chat application that searches the web for factual questions, checks model output, and keeps conversations private to each signed-in account.

</div>

## Why Benzene?

Most chat interfaces make it hard to tell where a factual answer came from. Benzene puts research sources alongside the response: factual and ambiguous questions are searched with Tavily, answers include source links, and the API checks citations before saving a response.

The app is built as a full-stack portfolio project, with an authenticated REST API, persistent conversation history, provider controls, safety checks, and a containerized deployment path. It favors traceability; citations and guardrails reduce risk, but they cannot guarantee that every claim is correct.

## What it does

- **Research chat:** Search web evidence for factual and ambiguous questions, then show the source links with each answer.
- **Conversation history:** Create, revisit, search, and delete personal conversations backed by PostgreSQL.
- **GitHub sign-in:** Use OAuth with PKCE, one-time state validation, server-side sessions, and CSRF protection for writes.
- **Model choice:** Select a configured OpenRouter or Groq provider. Provider availability is shown in the interface.
- **Safety and validation:** Run input and output checks with NVIDIA NeMo Guardrails and reject answers that echo the question or use invalid source indices.
- **Operational controls:** Apply per-user and per-IP request limits, daily search quotas, health checks, and structured logs that omit prompts and credentials.
- **Production deployment:** Serve the frontend and API on one origin through Caddy, with HTTPS and PostgreSQL isolated inside Docker Compose.

## How it works

```mermaid
flowchart LR
    U[Browser: React + TypeScript] -->|HTTPS, same origin| C[Caddy: static site + reverse proxy]
    C -->|/api and /health| A[FastAPI]
    A --> D[(PostgreSQL)]
    A --> O[GitHub OAuth]
    A --> S[Tavily search]
    A --> G[NeMo Guardrails]
    G --> M[OpenRouter or Groq]
```

1. Sign in through GitHub. The backend validates the OAuth callback and creates an opaque, revocable session.
2. Send a question from the browser. The API checks the session, CSRF token, ownership, message limits, and safety policy.
3. For research questions, the backend retrieves bounded search results and treats page snippets as untrusted evidence.
4. The selected model drafts a response. Guardrails and citation-index checks run before the answer and sources are saved.

## Tools and technologies

Select a logo to visit the tool’s project or documentation page.

<table>
  <tr>
    <th colspan="4" align="left">Frontend</th>
  </tr>
  <tr>
    <td align="center" width="150"><a href="https://react.dev/"><img src="https://cdn.simpleicons.org/react/61DAFB" alt="React logo" width="48" height="48"><br><strong>React</strong></a></td>
    <td align="center" width="150"><a href="https://www.typescriptlang.org/"><img src="https://cdn.simpleicons.org/typescript/3178C6" alt="TypeScript logo" width="48" height="48"><br><strong>TypeScript</strong></a></td>
    <td align="center" width="150"><a href="https://vite.dev/"><img src="https://cdn.simpleicons.org/vite/646CFF" alt="Vite logo" width="48" height="48"><br><strong>Vite</strong></a></td>
    <td align="center" width="150"><a href="https://www.npmjs.com/"><img src="https://cdn.simpleicons.org/npm/CB3837" alt="npm logo" width="48" height="48"><br><strong>npm</strong></a></td>
  </tr>
  <tr>
    <th colspan="4" align="left">Backend and data</th>
  </tr>
  <tr>
    <td align="center"><a href="https://www.python.org/"><img src="https://cdn.simpleicons.org/python/3776AB" alt="Python logo" width="48" height="48"><br><strong>Python</strong></a></td>
    <td align="center"><a href="https://fastapi.tiangolo.com/"><img src="https://cdn.simpleicons.org/fastapi/009688" alt="FastAPI logo" width="48" height="48"><br><strong>FastAPI</strong></a></td>
    <td align="center"><a href="https://www.sqlalchemy.org/"><img src="https://cdn.simpleicons.org/sqlalchemy/D71F00" alt="SQLAlchemy logo" width="48" height="48"><br><strong>SQLAlchemy</strong></a></td>
    <td align="center"><a href="https://www.postgresql.org/"><img src="https://cdn.simpleicons.org/postgresql/4169E1" alt="PostgreSQL logo" width="48" height="48"><br><strong>PostgreSQL</strong></a></td>
  </tr>
  <tr>
    <th colspan="4" align="left">AI and research</th>
  </tr>
  <tr>
    <td align="center"><a href="https://openrouter.ai/"><img src="https://cdn.simpleicons.org/openrouter/6467F2" alt="OpenRouter logo" width="48" height="48"><br><strong>OpenRouter</strong></a></td>
    <td align="center"><a href="https://groq.com/"><img src="https://cdn.simpleicons.org/groq/F55036" alt="Groq logo" width="48" height="48"><br><strong>Groq</strong></a></td>
    <td align="center"><a href="https://www.tavily.com/"><img src="https://www.tavily.com/logos/tavily-mark-black.svg" alt="Tavily logo" width="48" height="48"><br><strong>Tavily</strong></a></td>
    <td align="center"><a href="https://docs.nvidia.com/nemo/guardrails/latest/"><img src="https://cdn.simpleicons.org/nvidia/76B900" alt="NVIDIA logo" width="48" height="48"><br><strong>NeMo Guardrails</strong></a></td>
  </tr>
  <tr>
    <th colspan="4" align="left">Identity and delivery</th>
  </tr>
  <tr>
    <td align="center"><a href="https://docs.github.com/en/apps/oauth-apps/building-oauth-apps/creating-an-oauth-app"><img src="https://cdn.simpleicons.org/github/181717" alt="GitHub logo" width="48" height="48"><br><strong>GitHub OAuth</strong></a></td>
    <td align="center"><a href="https://www.docker.com/"><img src="https://cdn.simpleicons.org/docker/2496ED" alt="Docker whale logo" width="48" height="48"><br><strong>Docker</strong></a></td>
    <td align="center"><a href="https://docs.docker.com/compose/"><img src="https://cdn.simpleicons.org/docker/2496ED" alt="Docker Compose logo" width="48" height="48"><br><strong>Docker Compose</strong></a></td>
    <td align="center"><a href="https://caddyserver.com/"><img src="https://cdn.simpleicons.org/caddy/1F88C0" alt="Caddy logo" width="48" height="48"><br><strong>Caddy</strong></a></td>
  </tr>
  <tr>
    <th colspan="4" align="left">Automation and quality</th>
  </tr>
  <tr>
    <td align="center"><a href="https://github.com/features/actions"><img src="https://cdn.simpleicons.org/githubactions/2088FF" alt="GitHub Actions logo" width="48" height="48"><br><strong>GitHub Actions</strong></a></td>
    <td align="center"><a href="https://docs.pytest.org/"><img src="https://cdn.simpleicons.org/pytest/0A9EDC" alt="pytest logo" width="48" height="48"><br><strong>pytest</strong></a></td>
    <td align="center"><a href="https://vitest.dev/"><img src="https://cdn.simpleicons.org/vitest/6E9F18" alt="Vitest logo" width="48" height="48"><br><strong>Vitest</strong></a></td>
    <td align="center"><a href="https://testing-library.com/"><img src="https://cdn.simpleicons.org/testinglibrary/E33332" alt="Testing Library logo" width="48" height="48"><br><strong>Testing Library</strong></a></td>
  </tr>
</table>

<table>
  <tr>
    <th colspan="2" align="left">Python tooling</th>
  </tr>
  <tr>
    <td align="center" width="150"><a href="https://docs.astral.sh/uv/"><img src="https://raw.githubusercontent.com/astral-sh/uv/main/assets/svg/Astral.svg" alt="Astral logo for uv" width="48"><br><strong>uv</strong></a></td>
    <td align="center" width="150"><a href="https://astral.sh/ruff"><img src="https://cdn.simpleicons.org/ruff/D7FF64" alt="Ruff logo" width="48" height="48"><br><strong>Ruff</strong></a></td>
  </tr>
</table>

Other project tooling includes Alembic, `pip-audit`, and `npm audit`.

## Run locally

### Prerequisites

- Python 3.12 or newer and [uv](https://docs.astral.sh/uv/)
- Node.js 24 or newer and npm
- PostgreSQL 17 or newer
- GitHub OAuth, OpenRouter, and Tavily credentials

### Configure

Copy `.env.example` to `.env`, then configure the local database and provider credentials. For local development, set:

```dotenv
APP_ENV=development
SECURE_COOKIES=false
FRONTEND_ORIGIN=http://localhost:5173
GITHUB_CALLBACK_URL=http://localhost:8000/api/v1/auth/github/callback
```

Register a GitHub OAuth App with that callback URL. Keep `.env` private; it is ignored by Git.

### Start the backend

With PostgreSQL running and the backend environment configured:

```sh
uv sync --project backend --group dev
uv run --project backend alembic -c backend/alembic.ini upgrade head
uv run --project backend uvicorn chatbot.main:app --reload --reload-dir backend/src --reload-include "*.yml" --port 8000 --no-access-log
```

### Start the frontend

In another terminal:

```sh
npm --prefix frontend ci
npm --prefix frontend run dev
```

Open [http://localhost:5173](http://localhost:5173). Vite proxies `/api` and `/health` to the backend.

## Deploy with Docker Compose

The supported server deployment uses Docker Compose on Linux. Caddy serves the built frontend and manages HTTPS; PostgreSQL is not published to the host. Follow the [deployment runbook](docs/runbook.md) for DNS, secrets, OAuth, backups, and updates.

After configuring `.env` with production values and pointing your domain at the server:

```sh
docker compose config --quiet
docker compose up --build -d
docker compose ps
```

Check readiness at `https://YOUR_DOMAIN/health/ready`.

## API overview

All application routes are under `/api/v1`.

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/auth/github/login` | Start GitHub sign-in |
| `GET` | `/auth/github/callback` | Complete sign-in and create a session |
| `GET` | `/auth/me` | Get the signed-in user |
| `GET` | `/auth/csrf` | Get a CSRF token for writes |
| `POST` | `/auth/logout` | Revoke the current session |
| `GET`, `POST` | `/conversations` | List or create conversations |
| `GET`, `DELETE` | `/conversations/{id}` | Read or delete an owned conversation |
| `GET`, `POST` | `/conversations/{id}/messages` | Read history or send a message |
| `GET` | `/providers` | List configured model providers |

Health endpoints are `/health/live` and `/health/ready`.

## Checks

Run the checks used by CI:

```sh
uv run --project backend --no-sync ruff check backend/src backend/tests
uv run --project backend --no-sync pytest backend/tests -q
uv run --project backend --no-sync pip-audit
npm --prefix frontend run typecheck
npm --prefix frontend run test
npm --prefix frontend run build
```

GitHub Actions also audits npm dependencies and builds both Docker images on pushes and pull requests.

## Security notes

- Provider keys and session secrets stay on the server; browser authentication uses an HTTP-only cookie.
- GitHub access tokens are not persisted. Only the requested `read:user` scope is used.
- Conversation access is scoped to the authenticated owner. Deleting a conversation removes its messages.
- Retrieved web content is treated as untrusted input, and API logs omit prompts, headers, and query strings.
- Source-index validation checks that citations refer to returned sources. It does **not** verify that a source entails every claim; inspect sources before relying on consequential answers.

For architecture and deployment details, see [Architecture](docs/architecture.md) and the [Linux server runbook](docs/runbook.md).

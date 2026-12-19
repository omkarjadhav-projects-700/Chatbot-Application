# Architecture

## Runtime shape

```text
Browser
  └─ HTTPS → Caddy (static React app, TLS, security headers)
                └─ /api and /health → FastAPI
                                       ├─ PostgreSQL
                                       ├─ GitHub OAuth
                                       ├─ OpenRouter + embedded NeMo Guardrails
                                       └─ Tavily search
```

The browser and API share one public origin. Caddy alone publishes ports 80/443. FastAPI and PostgreSQL have no host-published ports; PostgreSQL is reachable only over the internal Compose data network.

## Backend modules

- `backend/src/chatbot/api/` defines versioned REST routes, request dependencies, authentication, and ownership checks.
- `backend/src/chatbot/services/` orchestrates chat and conversation history.
- `backend/src/chatbot/llm/` connects OpenRouter through NeMo Guardrails and retrieves Tavily sources.
- `backend/src/chatbot/db/` defines the async SQLAlchemy engine and relational models. Alembic owns schema migrations under `backend/migrations/`.
- `frontend/src/` contains the Vite React client. It uses same-origin fetch requests and stores no credentials in browser storage.

## Request sequence

1. GitHub login creates a short-lived state and PKCE S256 transaction in PostgreSQL, and binds the state to a short-lived `HttpOnly` browser cookie. The callback checks both and consumes the transaction once before exchanging the code server-side.
2. The server creates a random opaque session token and stores only its SHA-256 digest. The browser receives it in an `HttpOnly`, `SameSite=Lax` cookie; production requires `Secure`. Mutating requests also send a session-bound CSRF token and must match the configured origin.
3. A message request verifies the session, CSRF token, owner, input length, and per-user/IP rate buckets. NeMo input checks run before search so blocked requests are not sent to Tavily.
4. Factual and ambiguous questions are searched. Search result URLs are limited to HTTP(S) public addresses, snippets are size-bounded, and retrieved text is explicitly treated as untrusted evidence.
5. The selected model provider generates the answer. NeMo applies output safety checks, and the API rejects question echoes or factual answers without valid source indices. Search/provider/guardrail failures do not bypass validation.
6. The user and assistant messages are stored together only after the answer passes checks. Source metadata is saved with the assistant message.

## Database ownership

`users` own `sessions` and `conversations`; conversations own ordered `messages`. Foreign keys cascade on deletion. Every REST query includes the authenticated owner. Conversation deletion removes its messages, and history is retained until that action. OAuth state rows expire and are consumed during callback. Rate buckets store keyed hashes rather than raw IP addresses or account IDs.

## Security boundaries

- GitHub, OpenRouter, Tavily, and database credentials stay in server environment variables.
- OAuth uses authorization code, state, and PKCE S256. GitHub access tokens are not persisted.
- The API is same-origin behind Caddy; no permissive CORS policy is enabled.
- API errors omit provider exception details. Structured request logs include only method, path without query strings, status, and duration; they omit bodies, headers, prompts, and credentials. Uvicorn access logs are disabled so OAuth callback codes are not logged.
- Chat output is rendered as escaped plain text. Source links open with `noopener noreferrer`.
- NeMo input and output safety checks plus citation validation reduce risk, but citations do not prove that each claim is entailed by its source. Users should inspect sources for consequential decisions.

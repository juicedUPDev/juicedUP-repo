# Security Policy

## Reporting a Vulnerability

If you discover a security vulnerability in **ejesse.com** (`juicedUPDev/juicedUP-repo`), please report it privately via GitHub Security Advisories on this repository rather than opening a public issue.

We aim to acknowledge reports within 48 hours and publish a fix or mitigation promptly.

## Security Architecture & Guardrails

- **Cost-Abuse Protection (`/api/chat/*`)**:
  - Whenever `GEMINI_API_KEY` is set, `/api/chat/stream` and `/api/chat/cache` **fail closed** (`HTTP 503`) unless `CHAT_API_KEY` (or `API_KEY`) is also configured.
  - Requests must present a valid `Authorization: Bearer <token>` or `X-API-Key: <token>` header validated via constant-time comparison (`hmac.compare_digest`).
  - Only allowlisted Gemini models (`gemini-2.5-flash`, `gemini-2.5-pro`, `gemini-2.0-flash`, `gemini-1.5-flash`, `gemini-1.5-pro`) are accepted; arbitrary caller model strings return `HTTP 400`.
  - Strict Pydantic payload limits and a per-IP sliding-window rate limiter (`CHAT_RATE_LIMIT_PER_MINUTE`) prevent denial-of-wallet abuse.
- **CORS & Response Headers**:
  - Explicit origin allowlist (`https://ejesse.com`, `https://www.ejesse.com`, `https://prompts.ejesse.com`, local dev, and optional `CORS_ALLOW_ORIGINS` / `RENDER_EXTERNAL_URL`).
  - Defence-in-depth headers applied at the FastAPI middleware layer, with `vercel.json` repeating the static ones (`Strict-Transport-Security`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy`). The enforcing `Content-Security-Policy` comes from the FastAPI middleware only (nonce + strict-dynamic sitewide and on the FastAPI docs routes; tailored script/connect rules for the static agentic bundle); the `vercel.json` CSP header is report-only and carries no nonce.
- **Container & CI Hygiene**:
  - The Docker image executes as non-root `appuser` (UID `10001`).
  - CI enforces strict `black`, `isort`, `flake8`, `pytest`, and `bandit -ll` gates with zero `|| true` bypasses.
- **Rollback Readiness**:
  - Every verified deployment is tracked in `.release/history.json` and tagged as `last-known-good`. See [`docs/ROLLBACK.md`](docs/ROLLBACK.md).

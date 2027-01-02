# Architecture Overview

This document describes the actual runtime architecture of **ejesse.com** (`juicedUPDev/juicedUP-repo`), a Python 3.12 FastAPI application deployable to **Render** (`render.yaml`), **Vercel** (`vercel.json` with Fluid Compute), or **Docker** (`Dockerfile`, non-root `appuser`).

```mermaid
flowchart LR
  subgraph Client["Browser & API Clients"]
    WEB["Web UI (index.html + Prompt Studio)"]
    CLI["curl / SDK / Smoke Verifier"]
  end

  subgraph Edge["Edge & Hosting Layer (Render / Vercel)"]
    CDN["HTTPS + Security Headers + CDN Cache"]
    ASGI["FastAPI ASGI App (src/main.py -> backend/app.py)"]
  end

  subgraph Routes["Application Routers"]
    PROMPTS["/api/prompts/* (446-entry SST: 395 prompts + 51 skills) Search & Render"]
    V1["/api/v1/* (Consultation & Submission Intake)"]
    CHAT["/api/chat/* (Auth-Gated + Rate-Limited Gemini SSE)"]
    OPS["/health & /api/release (Release Provenance)"]
  end

  subgraph Data["Data & External Services"]
    SST["backend/data/prompt_library_master_manifest.json (SHA-256)"]
    FS["Neon Postgres lead store (DATABASE_URL; in-memory fallback)"]
    GEMINI["Google Gemini API (google-genai; optional)"]
    LEDGER[".release/current.json & .release/history.json"]
  end

  WEB --> CDN
  CLI --> CDN
  CDN --> ASGI

  ASGI --> PROMPTS
  ASGI --> V1
  ASGI --> CHAT
  ASGI --> OPS

  PROMPTS --> SST
  V1 --> FS
  CHAT --> GEMINI
  OPS --> LEDGER
```

## Core Components

- **ASGI Entrypoint (`src/main.py` → `backend/app.py`)**: Single native FastAPI application exporting `app` (no legacy Mangum wrapper). Installs explicit CORS allowlisting and defence-in-depth security headers (`Strict-Transport-Security`, `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`, enforcing `Content-Security-Policy` with per-request nonces (report-only only for `/docs`, `/redoc`, `/static/agentic/*`)).
- **Prompt Catalog & Renderer (`backend/routes/prompts.py`)**: Loads the SHA-256-verified JSON bundle synchronized from `hockhocking/master-prompt-library`, providing full-text search, category/ecosystem filters, cached stats (`Cache-Control: s-maxage=3600`), and server-side `{{variable}}` interpolation.
- **Consultation & Submission Intake (`backend/routes/v1.py`)**: Bounded Pydantic v2 models persisting to Neon Postgres when `DATABASE_URL` is configured (live 2026-12-26, `mode: "postgres"`), with deterministic in-memory reference fallback otherwise. Lead flow diagram (Live vs Planned): [docs/PROCESS_DAG.md](docs/PROCESS_DAG.md); canon: [docs/LEAD_SCORING.md](docs/LEAD_SCORING.md).
- **Lead Governance (`backend/lead_*.py`, `backend/routes/v1.py`)**: scoring bands and 4.50x draft gate, nurture re-score, capped card-progress signal, quarantine/human review, draft-only proposal approval loop (approve never sends), manual outcome recording, report-only Learn report, and counts-only admin summary. Admin surfaces are `LEADS_API_KEY`-gated, fail-closed. Enterprise alerts go out via Resend + IFTTT; direct Sheets logging is built but not yet verified live (webhook token env var pending). Still Planned: verified Masterlist/XP card sync, Learn auto-tuning, human-review manual/nurture branches.
- **PWA (`/sw.js`, `/offline`)**: service worker with offline fallback, network-first HTML for key pages, cache-first versioned static assets; `/api/`, `/admin`, `/health`, `/docs`, `/redoc`, non-GET and cross-origin requests are never cached.
- **Hardened Gemini Streaming (`backend/routes/chat.py`)**: Uses `google-genai` with fail-closed Bearer/`X-API-Key` authentication when `GEMINI_API_KEY` is active, a strict model allowlist, payload bounds, and per-IP sliding-window rate limiting.
- **Release & Rollback Control Plane (`.release/`, `scripts/rollback.py`, `scripts/verify_live.py`, `.github/workflows/rollback.yml`)**: Tracks immutable Git baseline tags (`last-known-good`, `last-working-vercel-2026-07-07`, `pre-fix-2026-12-06`) and executes automated post-deploy smoke checks plus instant Render/Vercel/Git rollbacks.

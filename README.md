# ejesse.com — Master Prompt Library & AI Systems Consulting Platform

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Python 3.12](https://img.shields.io/badge/Python-3.12-blue.svg)](.python-version)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.128-009688.svg)](backend/app.py)
[![Release v2.2.0](https://img.shields.io/badge/Version-2.2.0-informational.svg)](.release/current.json)

Production FastAPI web portal and REST API for **[ejesse.com](https://ejesse.com)**, engineered and maintained by **Jesse Campbell** (renamed *LEROY* (originally scaffolded as *Maypo*) under `juicedUPDev/juicedUP-repo`).

It serves the SHA-256-verified **Master Prompt Library** (389 canonical prompts, 1,339 governed variables, 1,076 offline evaluations) synchronized from [`hockhocking/master-prompt-library`](https://github.com/hockhocking/master-prompt-library), an interactive Prompt Studio modal, consultation intake endpoints, and an auth-gated Gemini streaming router.

---

## What Runs Live vs. Optional Integrations

- **Live out of the box (no external keys required):**
  - Web UI & interactive Prompt Studio (`/`) with CDN `Cache-Control` headers, native `<dialog>`, light/dark system theme, and JSON-LD metadata.
  - Full Master Prompt Library search, filter, stats, and server-side `{{variable}}` template rendering (`/api/prompts/*`).
  - Release provenance & health endpoints (`/health`, `/api/release`), plus `/robots.txt`, `/sitemap.xml`, and `/favicon.ico`.
- **Durable lead persistence (`/api/v1/*`):**
  - When `DATABASE_URL` is configured, consultations/leads persist to Neon Postgres (`mode: "postgres"`, live in production since 2026-12-26).
  - Without a database, `/api/v1/*` falls back to deterministic in-memory reference mode (`mode: "reference-memory"`).
- **Auth-gated Gemini streaming (`/api/chat/*`):**
  - Uses the official `google-genai` SDK with strict model allowlisting, Pydantic payload bounds, and per-IP rate limiting (`CHAT_RATE_LIMIT_PER_MINUTE`).
  - **Fail-closed:** if `GEMINI_API_KEY` is set without `CHAT_API_KEY`, `/api/chat/*` returns `HTTP 503` to prevent unauthorized billing spend. When `GEMINI_API_KEY` is unset, endpoints return an explicit deterministic `mode: "demo"` response.

---

## Quick Start (Python 3.12)

```bash
git clone https://github.com/hockhocking/juicedUP-repo.git
cd juicedUP-repo

python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt

cp .env.example .env
uvicorn src.main:app --reload --port 8000
```

Open `http://127.0.0.1:8000` (interactive UI) or `http://127.0.0.1:8000/docs` (OpenAPI).

### Example API Calls

```bash
# 1. Inspect health & release provenance
curl -s http://127.0.0.1:8000/health | jq .

# 2. Search the 389-prompt canonical catalog
curl -s "http://127.0.0.1:8000/api/prompts/?q=architecture&limit=2" | jq .

# 3. Render a governed template server-side
curl -s -X POST "http://127.0.0.1:8000/api/prompts/meta.gem-arch-001/render" \
  -H "Content-Type: application/json" \
  -d '{"variables":{"skill_name":"ejesse.com Router"},"use_examples_as_fallback":true}' | jq .

# 4. Submit a consultation intake
curl -s -X POST "http://127.0.0.1:8000/api/v1/consultations" \
  -H "Content-Type: application/json" \
  -d '{"topic":"System Architecture","query":"Standardize prompt CI/CD and rollback gates"}' | jq .
```

---

## Verification & Rollback to Last Working Version

This repository includes a multi-layer rollback system across **Render**, **Vercel**, **Git**, and **GitHub Actions** (see [`docs/ROLLBACK.md`](docs/ROLLBACK.md) for the complete runbook):

```bash
# Check local git tags, last-known-good SHA, and release ledger
python3 scripts/rollback.py --mode status

# Run post-deploy smoke & security invariants against any URL
python3 scripts/verify_live.py https://ejesse.com

# Preview (dry-run) or execute instant Render rollback
RENDER_SERVICE_ID=<srv-id> python3 scripts/rollback.py --mode render
RENDER_SERVICE_ID=<srv-id> python3 scripts/rollback.py --mode render --execute

# Preview (dry-run) or execute instant Vercel edge alias rollback
python3 scripts/rollback.py --mode vercel --domain ejesse.com
python3 scripts/rollback.py --mode vercel --domain ejesse.com --execute

# Create a non-destructive Git revert branch to last-known-good
python3 scripts/rollback.py --mode git --target-ref last-known-good --execute
```

You can also trigger a one-click rollback directly from GitHub under **Actions → Emergency Rollback to Last Working Version** (`.github/workflows/rollback.yml`).

---

## Quality Gates & Testing

```bash
black --check backend/ src/ scripts/ tests/
isort --check-only --profile black backend/ src/ scripts/ tests/
flake8 backend/ src/ scripts/ --max-complexity=10 --max-line-length=127
pytest tests/ -v --cov=backend
bandit -r backend/ src/ scripts/ -ll
```

## Documentation & Ecosystem Links

- [Architecture Overview](ARCHITECTURE.md)
- [Process DAG — Live vs Planned](docs/PROCESS_DAG.md)
- [Lead Scoring Canon](docs/LEAD_SCORING.md)
- [Release & Rollback Runbook](docs/ROLLBACK.md)
- [Security Policy](SECURITY.md)
- [Vercel Deployment Notes](VERCEL_DEPLOYMENT.md)
- [Master Prompt Library Workbench](https://prompts.ejesse.com)
- [MIT License](LICENSE)

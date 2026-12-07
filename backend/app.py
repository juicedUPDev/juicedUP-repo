"""ejesse.com FastAPI application — Master Prompt Library & AI Consulting Platform."""

from __future__ import annotations

import json
import os
import secrets
from pathlib import Path
from typing import Any, Dict, List

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

REPO_ROOT = Path(__file__).resolve().parent.parent
RELEASE_CURRENT_PATH = REPO_ROOT / ".release" / "current.json"
RELEASE_HISTORY_PATH = REPO_ROOT / ".release" / "history.json"

_DEFAULT_CORS_ORIGINS = [
    "https://ejesse.com",
    "https://www.ejesse.com",
    "https://prompts.ejesse.com",
    "http://localhost:8000",
    "http://127.0.0.1:8000",
]

MAX_CSP_REPORT_BYTES = 8192
MAX_CSP_DIRECTIVE_BUCKETS = 64
_CSP_VIOLATION_SUMMARY: Dict[str, int] = {}


def _build_csp_policy(nonce: str) -> str:
    return (
        "default-src 'self'; "
        f"script-src 'self' 'nonce-{nonce}' 'strict-dynamic' 'report-sample'; "
        "style-src 'self' https://fonts.googleapis.com; "
        "font-src 'self' https://fonts.gstatic.com; "
        "img-src 'self' data:; "
        "connect-src 'self'; "
        "object-src 'none'; "
        "base-uri 'none'; "
        "form-action 'self'; "
        "frame-ancestors 'none'; "
        "report-to default"
    )


_FAVICON_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
    '<rect width="64" height="64" rx="14" fill="#0f6b56"/>'
    '<text x="50%" y="54%" dominant-baseline="middle" text-anchor="middle" '
    'fill="#faf9f6" font-family="system-ui,sans-serif" font-size="34" font-weight="700">e</text>'
    "</svg>"
)


def _get_allowed_origins() -> List[str]:
    raw = os.getenv("CORS_ALLOW_ORIGINS", "").strip()
    origins = (
        [origin.strip() for origin in raw.split(",") if origin.strip()]
        if raw
        else list(_DEFAULT_CORS_ORIGINS)
    )
    render_url = os.getenv("RENDER_EXTERNAL_URL", "").strip().rstrip("/")
    if render_url and render_url not in origins:
        origins.append(render_url)
    return origins


def _docs_enabled() -> bool:
    raw = os.getenv("ENABLE_OPENAPI_DOCS", "true").strip().lower()
    return raw not in {"0", "false", "no", "off"}


def _detect_platform() -> str:
    if os.getenv("VERCEL") == "1":
        return "vercel"
    if os.getenv("RENDER") == "true" or os.getenv("RENDER_SERVICE_ID"):
        return "render"
    return "local"


def _load_release_metadata() -> Dict[str, Any]:
    data: Dict[str, Any] = {
        "version": "2.2.0",
        "tag": "v2.2.0-recursive-heal",
        "last_known_good_tag": "last-known-good",
        "previous_working_vercel_sha": "1c2fd1d43125fff5c6af0c9a0ab5ebf709855e6b",
        "previous_working_vercel_tag": "last-working-vercel-2026-07-07",
        "updated_at": "",
    }
    if RELEASE_CURRENT_PATH.exists():
        try:
            loaded = json.loads(RELEASE_CURRENT_PATH.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                data.update(loaded)
        except (OSError, json.JSONDecodeError):
            pass

    git_sha = (
        os.getenv("VERCEL_GIT_COMMIT_SHA")
        or os.getenv("RENDER_GIT_COMMIT")
        or os.getenv("GIT_COMMIT_SHA")
        or "local-dev"
    )
    data["git_sha"] = git_sha
    data["git_sha_short"] = git_sha[:7] if git_sha != "local-dev" else git_sha
    data["platform"] = _detect_platform()
    return data


def _load_release_history() -> Dict[str, Any]:
    if RELEASE_HISTORY_PATH.exists():
        try:
            return json.loads(RELEASE_HISTORY_PATH.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            pass
    return {"schema_version": 1, "releases": []}


def _load_catalog_overview() -> Dict[str, Any]:
    data_dir = Path(__file__).parent / "data"
    manifest_path = data_dir / "prompt_library_master_manifest.json"
    sync_path = data_dir / "sync_state.json"
    overview: Dict[str, Any] = {
        "prompt_count": 386,
        "variable_count": 1330,
        "eval_count": 1076,
        "avg_quality_score": 100.0,
        "catalog_status": "VERIFIED_LOCKED_CANON_100",
        "bundle_sha256": "",
        "bundle_sha_short": "verified",
    }
    if manifest_path.exists():
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            prompts = manifest.get("prompts", [])
            overview["prompt_count"] = len(prompts)
            overview["variable_count"] = sum(
                len(p.get("variables", [])) for p in prompts
            )
            overview["avg_quality_score"] = float(
                manifest.get("avg_quality_score", 100.0)
            )
            overview["catalog_status"] = manifest.get(
                "catalog_status", "VERIFIED_LOCKED_CANON_100"
            )
            sha = str(manifest.get("bundle_sha256", ""))
            overview["bundle_sha256"] = sha
            overview["bundle_sha_short"] = sha[:12] if sha else "verified"
        except (OSError, json.JSONDecodeError):
            pass
    if sync_path.exists():
        try:
            sync = json.loads(sync_path.read_text(encoding="utf-8"))
            if "eval_count" in sync:
                overview["eval_count"] = int(sync["eval_count"])
        except (OSError, json.JSONDecodeError, ValueError):
            pass
    return overview


_RELEASE = _load_release_metadata()
_SHOW_DOCS = _docs_enabled()

app = FastAPI(
    title="ejesse.com — AI Consulting & Master Prompt Library",
    description=(
        "Canonical Master Prompt Library and AI systems consulting API for "
        "ejesse.com, juicedUP, and HustleHack."
    ),
    version=_RELEASE["version"],
    docs_url="/docs" if _SHOW_DOCS else None,
    redoc_url="/redoc" if _SHOW_DOCS else None,
    openapi_url="/openapi.json" if _SHOW_DOCS else None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_get_allowed_origins(),
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-API-Key", "X-Request-ID"],
)


@app.middleware("http")
async def apply_security_headers(request: Request, call_next):
    """Apply defence-in-depth security headers with per-request CSP nonces."""
    nonce = secrets.token_urlsafe(16)
    request.state.csp_nonce = nonce
    response = await call_next(request)
    response.headers.setdefault(
        "Strict-Transport-Security", "max-age=63072000; includeSubDomains; preload"
    )
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault(
        "Permissions-Policy",
        "camera=(), microphone=(), geolocation=()",
    )
    response.headers.setdefault(
        "Cross-Origin-Opener-Policy", "same-origin-allow-popups"
    )
    response.headers.setdefault("Cross-Origin-Resource-Policy", "same-origin")
    response.headers.setdefault("Reporting-Endpoints", 'default="/api/csp-report"')
    response.headers.setdefault(
        "Content-Security-Policy-Report-Only", _build_csp_policy(nonce)
    )
    return response


def _extract_csp_directive(payload: Any) -> str:
    candidate: Any = payload[0] if isinstance(payload, list) and payload else payload
    if not isinstance(candidate, dict):
        return "unknown"
    body = candidate.get("body") or candidate.get("csp-report") or candidate
    if not isinstance(body, dict):
        return "unknown"
    raw = body.get("effectiveDirective") or body.get("violated-directive") or "unknown"
    return str(raw).split()[0][:48]


def _record_csp_directive(payload: Any) -> None:
    directive = _extract_csp_directive(payload)
    if (
        directive not in _CSP_VIOLATION_SUMMARY
        and len(_CSP_VIOLATION_SUMMARY) >= MAX_CSP_DIRECTIVE_BUCKETS
    ):
        oldest_key = next(iter(_CSP_VIOLATION_SUMMARY))
        _CSP_VIOLATION_SUMMARY.pop(oldest_key, None)
    _CSP_VIOLATION_SUMMARY[directive] = _CSP_VIOLATION_SUMMARY.get(directive, 0) + 1


@app.post("/api/csp-report", status_code=204, include_in_schema=False)
async def receive_csp_report(request: Request) -> Response:
    """Ingest CSP violation reports into bounded PII-free directive counters."""
    raw = await request.body()
    if raw and len(raw) <= MAX_CSP_REPORT_BYTES:
        try:
            _record_csp_directive(json.loads(raw.decode("utf-8", errors="ignore")))
        except (ValueError, TypeError):
            _record_csp_directive({})
    return Response(status_code=204)


backend_path = Path(__file__).parent
static_path = backend_path / "static"
templates_path = backend_path / "templates"

static_path.mkdir(exist_ok=True)
templates_path.mkdir(exist_ok=True)

app.mount("/static", StaticFiles(directory=str(static_path)), name="static")
templates = Jinja2Templates(directory=str(templates_path))


@app.get("/", response_class=HTMLResponse)
async def root(request: Request):
    """Serve the main ejesse.com portal with CDN caching headers."""
    overview = _load_catalog_overview()
    release = _load_release_metadata()
    response = templates.TemplateResponse(
        request,
        "index.html",
        {
            "overview": overview,
            "release": release,
            "is_vercel": release["platform"] == "vercel",
            "csp_nonce": getattr(request.state, "csp_nonce", ""),
        },
    )
    response.headers["Cache-Control"] = (
        "public, max-age=120, s-maxage=86400, stale-while-revalidate=604800"
    )
    return response


@app.get("/cards", response_class=HTMLResponse)
async def hustlehack_cards_page(request: Request):
    """Serve the HustleHack 138-Card Database & Stack Engine UI."""
    release = _load_release_metadata()
    response = templates.TemplateResponse(
        request=request,
        name="cards.html",
        context={
            "release": release,
            "csp_nonce": getattr(request.state, "csp_nonce", ""),
        },
    )
    response.headers["Cache-Control"] = (
        "public, max-age=120, s-maxage=86400, stale-while-revalidate=604800"
    )
    return response


@app.get("/favicon.ico", include_in_schema=False)
async def favicon():
    """Serve an inline SVG favicon to avoid browser 404 errors."""
    return Response(
        content=_FAVICON_SVG,
        media_type="image/svg+xml",
        headers={"Cache-Control": "public, max-age=86400, s-maxage=604800"},
    )


@app.get("/robots.txt", include_in_schema=False)
async def robots_txt():
    """Serve crawl guidance and sitemap pointer."""
    body = (
        "User-agent: *\n"
        "Allow: /\n"
        "Disallow: /api/chat/\n"
        "Sitemap: https://ejesse.com/sitemap.xml\n"
    )
    return PlainTextResponse(
        content=body,
        headers={"Cache-Control": "public, max-age=3600, s-maxage=86400"},
    )


@app.get("/sitemap.xml", include_in_schema=False)
async def sitemap_xml():
    """Serve canonical XML sitemap for ejesse.com."""
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        "  <url>\n"
        "    <loc>https://ejesse.com/</loc>\n"
        "    <lastmod>2026-12-06</lastmod>\n"
        "    <changefreq>weekly</changefreq>\n"
        "    <priority>1.0</priority>\n"
        "  </url>\n"
        "  <url>\n"
        "    <loc>https://ejesse.com/cards</loc>\n"
        "    <lastmod>2026-12-06</lastmod>\n"
        "    <changefreq>weekly</changefreq>\n"
        "    <priority>0.9</priority>\n"
        "  </url>\n"
        "</urlset>\n"
    )
    return Response(
        content=xml,
        media_type="application/xml",
        headers={"Cache-Control": "public, max-age=3600, s-maxage=86400"},
    )


@app.get("/health")
async def health_check():
    """Health check endpoint with release provenance and catalog verification."""
    release = _load_release_metadata()
    overview = _load_catalog_overview()
    return {
        "status": "healthy",
        "message": "ejesse.com AI Consulting & Master Prompt Library is running",
        "version": release["version"],
        "release_tag": release["tag"],
        "git_sha": release["git_sha"],
        "platform": release["platform"],
        "last_known_good_tag": release["last_known_good_tag"],
        "prompt_count": overview["prompt_count"],
        "bundle_sha256": overview["bundle_sha256"],
    }


@app.get("/api/release")
async def release_provenance():
    """Read-only release provenance and rollback ledger metadata."""
    return {
        "current": _load_release_metadata(),
        "history": _load_release_history(),
    }


@app.get("/ads.txt", include_in_schema=False)
async def ads_txt():
    """Serve Google AdSense ads.txt snippet."""
    return PlainTextResponse(
        "google.com, pub-7390267678780075, DIRECT, f08c47fec0942fa0",
        headers={"Cache-Control": "public, max-age=3600, s-maxage=86400"},
    )


try:
    try:
        from backend.routes.prompts import router as prompts_router
    except ImportError:
        from routes.prompts import router as prompts_router
    app.include_router(prompts_router)
except ImportError as e:
    print(f"Warning: Could not import prompts router: {e}")

try:
    try:
        from backend.routes.consulting import router as consulting_router
    except ImportError:
        from routes.consulting import router as consulting_router
    app.include_router(consulting_router)
except ImportError as e:
    print(f"Warning: Could not import consulting router: {e}")

try:
    try:
        from backend.routes.analytics import router as analytics_router
    except ImportError:
        from routes.analytics import router as analytics_router
    app.include_router(analytics_router)
except ImportError as e:
    print(f"Warning: Could not import analytics router: {e}")

try:
    try:
        from backend.routes.v1 import v1_router
    except ImportError:
        from routes.v1 import v1_router
    app.include_router(v1_router)
except ImportError as e:
    print(f"Warning: Could not import v1 router: {e}")

try:
    try:
        from backend.routes.chat import router as chat_router
    except ImportError:
        from routes.chat import router as chat_router
    app.include_router(chat_router)
except ImportError as e:
    print(f"Warning: Could not import chat router: {e}")

try:
    try:
        from backend.routes.cards import router as cards_router
    except ImportError:
        from routes.cards import router as cards_router
    app.include_router(cards_router)
except ImportError as e:
    print(f"Warning: Could not import cards router: {e}")


if __name__ == "__main__":
    import uvicorn

    host = os.getenv("HOST", "127.0.0.1")
    port = int(os.getenv("PORT", 8000))
    uvicorn.run(app, host=host, port=port)

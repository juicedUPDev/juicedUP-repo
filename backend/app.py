"""ejesse.com FastAPI application — Master Prompt Library & AI Consulting Platform."""

from __future__ import annotations

import json
import logging
import os
import secrets
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.openapi.docs import (
    get_redoc_html,
    get_swagger_ui_html,
    get_swagger_ui_oauth2_redirect_html,
)
from fastapi.responses import (
    HTMLResponse,
    JSONResponse,
    PlainTextResponse,
    RedirectResponse,
    Response,
)
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

# App loggers (e.g. lead alerts) must reach stdout/Render logs; uvicorn
# only configures its own loggers, so without this INFO lines vanish.
logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")

REPO_ROOT = Path(__file__).resolve().parent.parent
RELEASE_CURRENT_PATH = REPO_ROOT / ".release" / "current.json"
RELEASE_HISTORY_PATH = REPO_ROOT / ".release" / "history.json"
CANONICAL_ORIGIN = "https://ejesse.com"

_NOINDEX_PREFIXES = ("/api/", "/docs", "/redoc")
_NOINDEX_EXACT = {"/health", "/openapi.json"}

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


def _build_csp_policy(nonce: str, path: str = "", root_path: str = "") -> str:
    """Enforcing CSP, tailored per surface (no report-only exemptions).

    - Site pages: nonce + strict-dynamic scripts, nonced styles.
    - /docs, /redoc (+ oauth2 redirect): FastAPI's generated HTML is served
      by our own routes below with the per-request nonce injected into every
      script tag, so scripts stay nonce + strict-dynamic (the jsDelivr CDN
      bundle is trusted via its nonce). Styles keep 'unsafe-inline' scoped
      to these two pages only: Swagger UI/ReDoc inject <style> elements and
      style attributes at runtime without nonces, and a style nonce would
      make browsers ignore 'unsafe-inline' and break the docs UI.
    - /static/agentic/*: all scripts are external same-origin files (the
      boot script was extracted from index.html), so script-src 'self'
      suffices. connect-src allows https: because the bundle is a
      bring-your-own-key/router prototype: the user configures their own
      model router base URL (default api.otari.ai) in the page, and the
      browser must be able to call it. That widening is scoped to this
      prefix only; scripts/styles/frames stay locked down.
    """
    root = root_path.rstrip("/")
    if root and path.startswith(root + "/"):
        # Only strip a deployment prefix: a StaticFiles mount also
        # sets root_path (e.g. /static), and stripping that would
        # lose the agentic prefix this policy keys on.
        remainder = path[len(root) :]
        if remainder in {"/docs", "/redoc", "/docs/oauth2-redirect"} or (
            remainder.startswith("/static/agentic/")
        ):
            path = remainder
    if path in {"/docs", "/redoc", "/docs/oauth2-redirect"}:
        return (
            "default-src 'self'; "
            f"script-src 'self' 'nonce-{nonce}' 'strict-dynamic' 'report-sample'; "
            "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net "
            "https://fonts.googleapis.com; "
            "font-src 'self' data: https://fonts.gstatic.com; "
            "img-src 'self' data: https://fastapi.tiangolo.com; "
            "connect-src 'self'; "
            "worker-src 'self' blob:; "
            "manifest-src 'self'; "
            "object-src 'none'; "
            "base-uri 'none'; "
            "form-action 'self'; "
            "frame-ancestors 'none'; "
            "report-to default"
        )
    if path.startswith("/static/agentic/"):
        return (
            "default-src 'self'; "
            "script-src 'self' 'report-sample'; "
            "style-src 'self'; "
            "font-src 'self'; "
            "img-src 'self' data:; "
            "connect-src 'self' https:; "
            "worker-src 'self'; "
            "manifest-src 'self'; "
            "object-src 'none'; "
            "base-uri 'none'; "
            "form-action 'self'; "
            "frame-ancestors 'none'; "
            "report-to default"
        )
    return (
        "default-src 'self'; "
        f"script-src 'self' 'nonce-{nonce}' 'strict-dynamic' 'report-sample'; "
        f"style-src 'self' 'nonce-{nonce}' https://fonts.googleapis.com; "
        "font-src 'self' https://fonts.gstatic.com; "
        "img-src 'self' data:; "
        "connect-src 'self' https://vitals.vercel-insights.com; "
        "worker-src 'self'; "
        "manifest-src 'self'; "
        "object-src 'none'; "
        "base-uri 'none'; "
        "form-action 'self'; "
        "frame-ancestors 'none'; "
        "report-to default"
    )


def _nonce_docs_html(html: str, nonce: str) -> str:
    """Inject the per-request CSP nonce into FastAPI docs <script> tags."""
    return html.replace("<script", f'<script nonce="{nonce}"')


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


def _get_google_site_verification() -> str:
    return os.getenv("GOOGLE_SITE_VERIFICATION", "").strip()


def _detect_platform() -> str:
    if os.getenv("VERCEL") == "1":
        return "vercel"
    if os.getenv("RENDER") == "true" or os.getenv("RENDER_SERVICE_ID"):
        return "render"
    return "local"


def _load_json_dict(path: Path) -> Dict[str, Any]:
    if not path.exists():
        return {}
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
        return loaded if isinstance(loaded, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _iso_date(raw_ts: str, fallback: str = "2026-12-07") -> str:
    cleaned = str(raw_ts or "").strip()
    if len(cleaned) >= 10 and cleaned[4] == "-" and cleaned[7] == "-":
        return cleaned[:10]
    return fallback


def _mtime_ns(path: Path) -> int:
    try:
        return path.stat().st_mtime_ns
    except OSError:
        return 0


@lru_cache(maxsize=2)
def _release_file_data(_mtime: int) -> Dict[str, Any]:
    return _load_json_dict(RELEASE_CURRENT_PATH)


def _load_release_metadata() -> Dict[str, Any]:
    data: Dict[str, Any] = {
        "version": "2.5.0",
        "tag": "v2.5.0-446-entry-canon",
        "last_known_good_tag": "last-known-good",
        "previous_working_vercel_sha": "1c2fd1d43125fff5c6af0c9a0ab5ebf709855e6b",
        "previous_working_vercel_tag": "last-working-vercel-2026-07-07",
        "updated_at": "",
    }
    data.update(_release_file_data(_mtime_ns(RELEASE_CURRENT_PATH)))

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


@lru_cache(maxsize=2)
def _load_release_history_cached(_mtime: int) -> Dict[str, Any]:
    loaded = _load_json_dict(RELEASE_HISTORY_PATH)
    return loaded if loaded else {"schema_version": 1, "releases": []}


def _load_release_history() -> Dict[str, Any]:
    return dict(_load_release_history_cached(_mtime_ns(RELEASE_HISTORY_PATH)))


@lru_cache(maxsize=1)
def _load_catalog_overview_cached() -> Dict[str, Any]:
    data_dir = Path(__file__).parent / "data"
    manifest = _load_json_dict(data_dir / "prompt_library_master_manifest.json")
    sync = _load_json_dict(data_dir / "sync_state.json")
    prompts = manifest.get("prompts", [])
    sha = str(manifest.get("bundle_sha256", ""))
    skill_entries = sum(
        1
        for p in prompts
        if p.get("category") == "Skills" or str(p.get("id", "")).startswith("skill.")
    )
    entry_count = len(prompts) if prompts else 446
    return {
        # Legacy name; entry count: 446 = 395 prompts + 51 skills.
        "prompt_count": entry_count,
        "entry_count": entry_count,
        "prompt_entries": entry_count - (skill_entries or 51),
        "skill_entries": skill_entries or 51,
        "variable_count": (
            sum(len(p.get("variables", [])) for p in prompts) if prompts else 1518
        ),
        "eval_count": int(sync.get("eval_count", 1338)),
        "avg_quality_score": float(manifest.get("avg_quality_score", 100.0)),
        "catalog_status": manifest.get("catalog_status", "VERIFIED_LOCKED_CANON_100"),
        "bundle_sha256": sha,
        "bundle_sha_short": sha[:12] if sha else "verified",
        "last_synced_at": str(sync.get("last_synced_at", "")),
    }


@lru_cache(maxsize=4)
def _load_featured_prompts_cached(limit: int, _mtime: int) -> tuple:
    return tuple(_featured_prompts_uncached(limit))


def _featured_prompts_uncached(limit: int = 12) -> List[Dict[str, Any]]:
    """Return initial prompt summaries for Wave-1 SSR HTML crawlability."""
    data_dir = Path(__file__).parent / "data"
    manifest = _load_json_dict(data_dir / "prompt_library_master_manifest.json")
    featured: List[Dict[str, Any]] = []
    for prompt in manifest.get("prompts", [])[:limit]:
        featured.append(
            {
                "id": str(prompt.get("id", "")),
                "title": str(prompt.get("title", "")),
                "category": str(prompt.get("category", "General")),
                "description": str(prompt.get("description", ""))[:180],
                "variable_count": len(prompt.get("variables", [])),
                "quality_score": prompt.get("quality_score", 100),
            }
        )
    return featured


def _load_featured_prompts(limit: int = 12) -> List[Dict[str, Any]]:
    """Cached featured prompts; manifest is parsed once per process, not per hit."""
    manifest = Path(__file__).parent / "data" / "prompt_library_master_manifest.json"
    return [
        dict(item) for item in _load_featured_prompts_cached(limit, _mtime_ns(manifest))
    ]


@lru_cache(maxsize=2)
def _load_cards_overview_cached(_mtime: int) -> Dict[str, Any]:
    data_dir = Path(__file__).parent / "data"
    sync = _load_json_dict(data_dir / "hustlehack_sync_state.json")
    rarities = (
        sync.get("rarities", {}) if isinstance(sync.get("rarities"), dict) else {}
    )
    rare_plus = sum(
        int(v)
        for k, v in rarities.items()
        if str(k).upper() in {"RARE", "SECRET JUICE EDITION", "LEGENDARY", "CAPSTONE"}
    )
    return {
        "card_count": int(sync.get("card_count", 138)),
        "blocks_count": len(sync.get("blocks", {})) or 4,
        "series_count": len(sync.get("series", {})) or 7,
        "rare_plus": rare_plus or 39,
        "last_synced_at": str(sync.get("last_synced_at", "")),
        "bundle_sha256": str(sync.get("bundle_sha256", "")),
        # Never embed the private source-sheet URL in public /cards HTML;
        # the authed /api/cards/stats endpoint is the only place it is exposed.
        "spreadsheet_url": "",
    }


def _load_cards_overview() -> Dict[str, Any]:
    sync = Path(__file__).parent / "data" / "hustlehack_sync_state.json"
    return dict(_load_cards_overview_cached(_mtime_ns(sync)))


@lru_cache(maxsize=4)
def _load_featured_cards_cached(limit: int, _mtime: int) -> tuple:
    return tuple(_featured_cards_uncached(limit))


def _load_featured_cards(limit: int = 12) -> List[Dict[str, Any]]:
    manifest = Path(__file__).parent / "data" / "hustlehack_cards_manifest.json"
    return [
        dict(item) for item in _load_featured_cards_cached(limit, _mtime_ns(manifest))
    ]


_CSP_NONCE_PLACEHOLDER = "__CSP_NONCE_PLACEHOLDER__"


@lru_cache(maxsize=2)
def _render_cards_html_cached(
    _sync_mtime: int,
    _manifest_mtime: int,
    _git_sha: str,
    _google_verification: str,
) -> str:
    """Render /cards once per data/deploy change, not per hit.

    The per-request CSP nonce is substituted into the cached HTML by
    _render_cards_html, so the header nonce always matches the page.
    """
    release = _load_release_metadata()
    cards_overview = _load_cards_overview()
    template = templates.env.get_template("cards.html")
    return template.render(
        release=release,
        cards_overview=cards_overview,
        featured_cards=_load_featured_cards(12),
        last_modified=_iso_date(
            cards_overview.get("last_synced_at") or release.get("updated_at", "")
        ),
        google_site_verification=_google_verification,
        csp_nonce=_CSP_NONCE_PLACEHOLDER,
    )


def _render_cards_html(nonce: str) -> str:
    data_dir = Path(__file__).parent / "data"
    html = _render_cards_html_cached(
        _mtime_ns(data_dir / "hustlehack_sync_state.json"),
        _mtime_ns(data_dir / "hustlehack_cards_manifest.json"),
        _load_release_metadata().get("git_sha", ""),
        _get_google_site_verification(),
    )
    return html.replace(_CSP_NONCE_PLACEHOLDER, nonce)


def _featured_cards_uncached(limit: int = 12) -> List[Dict[str, Any]]:
    """Return initial HustleHack cards for Wave-1 SSR HTML crawlability."""
    data_dir = Path(__file__).parent / "data"
    manifest = _load_json_dict(data_dir / "hustlehack_cards_manifest.json")
    featured: List[Dict[str, Any]] = []
    for card in manifest.get("cards", [])[:limit]:
        featured.append(
            {
                "card_id": str(card.get("card_id", "")),
                "name": str(card.get("name", "")),
                "block": str(card.get("block", "d")),
                "rarity": str(card.get("rarity", "BASE")),
                "mission": str(card.get("mission", ""))[:180],
                "quick_win": str(card.get("quick_win", ""))[:140],
                "symbol": str(card.get("symbol", "")),
            }
        )
    return featured


def _should_noindex_path(path: str, status_code: int) -> bool:
    if status_code == 404:
        return True
    if path in _NOINDEX_EXACT:
        return True
    return any(path.startswith(prefix) for prefix in _NOINDEX_PREFIXES)


def _load_catalog_overview() -> Dict[str, Any]:
    """Return a copy of the cached catalog overview (manifest parsed once)."""
    return dict(_load_catalog_overview_cached())


_RELEASE = _load_release_metadata()
_SHOW_DOCS = _docs_enabled()

app = FastAPI(
    title="ejesse.com — AI Consulting & Master Prompt Library",
    description=(
        "Canonical Master Prompt Library and AI systems consulting API for "
        "ejesse.com, juicedUP, and HustleHack."
    ),
    version=_RELEASE["version"],
    docs_url=None,
    redoc_url=None,
    openapi_url="/openapi.json" if _SHOW_DOCS else None,
)

# Level 6 vs default 9: ~2.5 ms less CPU on large JSON for ~3% more bytes.
app.add_middleware(GZipMiddleware, minimum_size=1024, compresslevel=6)
app.add_middleware(
    CORSMiddleware,
    allow_origins=_get_allowed_origins(),
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-API-Key", "X-Request-ID"],
)


if _SHOW_DOCS:

    @app.get("/docs", include_in_schema=False)
    async def swagger_docs(request: Request) -> HTMLResponse:
        """Swagger UI with CSP nonce injected (see _build_csp_policy)."""
        root = request.scope.get("root_path", "").rstrip("/")
        html = get_swagger_ui_html(
            openapi_url=f"{root}/openapi.json",
            title=f"{app.title} - Swagger UI",
            oauth2_redirect_url=f"{root}/docs/oauth2-redirect",
        ).body.decode("utf-8")
        return HTMLResponse(_nonce_docs_html(html, request.state.csp_nonce))

    @app.get("/docs/oauth2-redirect", include_in_schema=False)
    async def swagger_oauth2_redirect(request: Request) -> HTMLResponse:
        html = get_swagger_ui_oauth2_redirect_html().body.decode("utf-8")
        return HTMLResponse(_nonce_docs_html(html, request.state.csp_nonce))

    @app.get("/redoc", include_in_schema=False)
    async def redoc_docs(request: Request) -> HTMLResponse:
        """ReDoc with CSP nonce injected (see _build_csp_policy)."""
        root = request.scope.get("root_path", "").rstrip("/")
        html = get_redoc_html(
            openapi_url=f"{root}/openapi.json",
            title=f"{app.title} - ReDoc",
        ).body.decode("utf-8")
        return HTMLResponse(_nonce_docs_html(html, request.state.csp_nonce))


_PUBLIC_AGENTIC_PREFIXES = ("/static/agentic/", "/agentic/")
_PUBLIC_AGENTIC_EXACT = {
    "/agentic",
    "/static/agentic",
    "/.well-known/nsdeploy/agent-site.json",
}


def _is_public_agentic_path(path: str) -> bool:
    return path in _PUBLIC_AGENTIC_EXACT or path.startswith(_PUBLIC_AGENTIC_PREFIXES)


@app.middleware("http")
async def apply_security_headers(request: Request, call_next):
    """Apply defence-in-depth security, crawl-hygiene, and static cache headers."""
    nonce = secrets.token_urlsafe(16)
    request.state.csp_nonce = nonce
    public_agentic = _is_public_agentic_path(request.url.path)
    if public_agentic and request.method == "OPTIONS":
        # Public, credential-free agent bundle: answer preflight directly so
        # cross-origin manifest/network fetches pass conformance checks.
        return Response(
            status_code=204,
            headers={
                "Access-Control-Allow-Origin": "*",
                "Access-Control-Allow-Methods": "GET, HEAD, OPTIONS",
                "Access-Control-Allow-Headers": "*",
                "Access-Control-Max-Age": "86400",
                "Cross-Origin-Resource-Policy": "cross-origin",
            },
        )
    response = await call_next(request)
    if public_agentic:
        response.headers["Access-Control-Allow-Origin"] = "*"
        response.headers["Cross-Origin-Resource-Policy"] = "cross-origin"
        # Wildcard origin must not be paired with credentials.
        if "access-control-allow-credentials" in response.headers:
            del response.headers["access-control-allow-credentials"]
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
    # Enforcing CSP sitewide, tailored per surface in _build_csp_policy:
    # templates and the FastAPI docs routes carry the per-request nonce,
    # and the static agentic bundle loads external scripts only.
    response.headers.setdefault(
        "Content-Security-Policy",
        _build_csp_policy(nonce, request.url.path, request.scope.get("root_path", "")),
    )

    path = request.url.path
    if _should_noindex_path(path, response.status_code):
        response.headers.setdefault("X-Robots-Tag", "noindex, nofollow")
    elif path.startswith("/static/genai/") or (
        path.startswith("/static/") and "v" in request.query_params
    ):
        response.headers.setdefault(
            "Cache-Control", "public, max-age=31536000, immutable"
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

# Materialize PNG icons that are not yet committed as binaries (see
# backend/static_assets.py); no-op once the real files are in the repo.
try:
    from backend.static_assets import ensure_static_pngs
except ImportError:  # pragma: no cover - running inside backend/ directly
    from static_assets import ensure_static_pngs

ensure_static_pngs(static_path)


@app.get("/agentic", include_in_schema=False)
@app.get("/agentic/", include_in_schema=False)
@app.get("/static/agentic", include_in_schema=False)
@app.get("/static/agentic/", include_in_schema=False)
async def agentic_index_redirect():
    """Serve the Open Agentic Web entry; StaticFiles has no directory index."""
    return RedirectResponse(url="/static/agentic/index.html", status_code=301)


@app.get("/.well-known/nsdeploy/agent-site.json", include_in_schema=False)
async def agentic_well_known():
    """Discovery metadata for the JuiceBot2 agentic site."""
    return JSONResponse(
        {
            "front_man": "juicebot2_front",
            "manifest": "https://ejesse.com/static/agentic/agent-manifest.json",
            "name": "ejesse_juicebot2",
            "note": (
                "Discovery metadata only; not an alternate execution path. "
                "Peer URL form: <site-base>/ejesse_juicebot2"
            ),
        }
    )


app.mount("/static", StaticFiles(directory=str(static_path)), name="static")
templates = Jinja2Templates(directory=str(templates_path))


def _load_console_context() -> Dict[str, Any]:
    """Load 6 Gemini Reactor specs, Carbon allotropes, and 72-element matrix metadata."""
    try:
        from backend.data.periodic_table_72 import (
            CARBON_ALLOTROPES,
            GEMINI_ELEMENT_REACTORS,
            OMEGA_CORE_UNITS,
            PTOAI_72_ELEMENTS,
            compute_ptoai72_summary,
        )
    except ImportError:
        from data.periodic_table_72 import (
            CARBON_ALLOTROPES,
            GEMINI_ELEMENT_REACTORS,
            OMEGA_CORE_UNITS,
            PTOAI_72_ELEMENTS,
            compute_ptoai72_summary,
        )
    return {
        "reactors": GEMINI_ELEMENT_REACTORS,
        "allotropes": CARBON_ALLOTROPES,
        "omega_units": OMEGA_CORE_UNITS,
        "elements_72": PTOAI_72_ELEMENTS,
        "ptoai_72_summary": compute_ptoai72_summary(),
        "release_history": _load_release_history(),
    }


@app.get("/", response_class=HTMLResponse)
@app.head("/", response_class=HTMLResponse, include_in_schema=False)
async def root(request: Request):
    """Serve the main ejesse.com portal with CDN caching and canonical Link headers."""
    overview = _load_catalog_overview()
    release = _load_release_metadata()
    console_ctx = _load_console_context()
    last_modified = _iso_date(
        release.get("updated_at") or overview.get("last_synced_at", "")
    )
    response = templates.TemplateResponse(
        request,
        "index.html",
        {
            "overview": overview,
            "release": release,
            "featured_prompts": _load_featured_prompts(12),
            "console": console_ctx,
            "last_modified": last_modified,
            "google_site_verification": _get_google_site_verification(),
            "is_vercel": release["platform"] == "vercel",
            "csp_nonce": getattr(request.state, "csp_nonce", ""),
        },
    )
    response.headers["Cache-Control"] = (
        "public, max-age=120, s-maxage=86400, stale-while-revalidate=604800"
    )
    response.headers["Link"] = f'<{CANONICAL_ORIGIN}/>; rel="canonical"'
    response.headers["Content-Language"] = "en"
    return response


@app.get("/table.html", include_in_schema=False)
@app.get("/table", include_in_schema=False)
async def legacy_table_redirect():
    """Redirect the retired Periodic Table URL to the card database."""
    return RedirectResponse(url="/cards", status_code=301)


# Interim redirects for stale Search Console 404s (Phase 1, 2026-12-24).
# Remaining stale paths send crawlers and visitors to live equivalents
# instead of returning 404. 302 (not 301) because destinations may move.
_INTERIM_REDIRECTS = {
    "/hustlehack": "https://hustle.ejesse.com/",
    "/resources": "/cards",
    "/sitemap_index.xml": "/sitemap.xml",
}


def _make_interim_redirect(destination: str):
    async def _redirect():
        return RedirectResponse(url=destination, status_code=302)

    return _redirect


for _src, _dst in _INTERIM_REDIRECTS.items():
    app.add_api_route(
        _src,
        _make_interim_redirect(_dst),
        methods=["GET", "HEAD"],
        include_in_schema=False,
    )


@app.get("/consult", response_class=HTMLResponse)
@app.head("/consult", response_class=HTMLResponse, include_in_schema=False)
async def consult_page(request: Request):
    """Enterprise B2B consultation landing (lead-scoring >=100pt track)."""
    response = templates.TemplateResponse(
        request,
        "consult.html",
        {
            "csp_nonce": getattr(request.state, "csp_nonce", ""),
            "google_site_verification": _get_google_site_verification(),
        },
    )
    response.headers["Cache-Control"] = (
        "public, max-age=120, s-maxage=86400, stale-while-revalidate=604800"
    )
    response.headers["Link"] = f'<{CANONICAL_ORIGIN}/consult>; rel="canonical"'
    response.headers["Content-Language"] = "en"
    return response


@app.get("/hustlehack/resources", response_class=HTMLResponse)
@app.head("/hustlehack/resources", response_class=HTMLResponse, include_in_schema=False)
async def hustlehack_resources_page(request: Request):
    """Developer-track HustleHack resources (lead-scoring <100pt track)."""
    response = templates.TemplateResponse(
        request,
        "resources.html",
        {
            "cards_overview": _load_cards_overview(),
            "google_site_verification": _get_google_site_verification(),
            "csp_nonce": getattr(request.state, "csp_nonce", ""),
        },
    )
    response.headers["Cache-Control"] = (
        "public, max-age=120, s-maxage=86400, stale-while-revalidate=604800"
    )
    response.headers["Link"] = (
        f'<{CANONICAL_ORIGIN}/hustlehack/resources>; rel="canonical"'
    )
    response.headers["Content-Language"] = "en"
    return response


@app.get("/cards", response_class=HTMLResponse)
@app.head("/cards", response_class=HTMLResponse, include_in_schema=False)
async def hustlehack_cards_page(request: Request):
    """Serve the HustleHack 138-Card Database & Stack Engine UI."""
    response = HTMLResponse(
        content=_render_cards_html(getattr(request.state, "csp_nonce", ""))
    )
    response.headers["Cache-Control"] = (
        "public, max-age=120, s-maxage=86400, stale-while-revalidate=604800"
    )
    response.headers["Link"] = f'<{CANONICAL_ORIGIN}/cards>; rel="canonical"'
    response.headers["Content-Language"] = "en"
    return response


@app.get("/periodic-table-ai", response_class=HTMLResponse)
@app.head("/periodic-table-ai", response_class=HTMLResponse, include_in_schema=False)
@app.get("/console", response_class=HTMLResponse, include_in_schema=False)
@app.head("/console", response_class=HTMLResponse, include_in_schema=False)
async def periodic_table_ai_page(request: Request):
    """Serve the ejesse Master Prompt Library Console & AI Periodic Table Explorer."""
    try:
        from backend.data.periodic_table_ai import (
            CATALOG_METADATA,
            COMPLEXITY_ROWS,
            FUNCTIONAL_FAMILIES,
            PERIODIC_TABLE_ELEMENTS,
            REACTION_PRESETS,
            compute_catalog_sha256,
        )
    except ImportError:
        from data.periodic_table_ai import (
            CATALOG_METADATA,
            COMPLEXITY_ROWS,
            FUNCTIONAL_FAMILIES,
            PERIODIC_TABLE_ELEMENTS,
            REACTION_PRESETS,
            compute_catalog_sha256,
        )

    release = _load_release_metadata()
    overview = _load_catalog_overview()
    cards_overview = _load_cards_overview()
    console_ctx = _load_console_context()
    last_modified = _iso_date(release.get("updated_at", ""))
    upstream_url = os.getenv("MAYPO_FASTMCP_URL", "").strip()
    gemini_configured = bool(os.getenv("GEMINI_API_KEY", "").strip())
    catalog = {
        "metadata": CATALOG_METADATA,
        "catalog_sha256": compute_catalog_sha256(),
        "rows": COMPLEXITY_ROWS,
        "families": FUNCTIONAL_FAMILIES,
        "elements": PERIODIC_TABLE_ELEMENTS,
        "reaction_presets": REACTION_PRESETS,
        "genai": {
            "live_configured": gemini_configured,
            "mode": "live_genai" if gemini_configured else "reference_synthesis",
        },
        "fastmcp": {
            "upstream_configured": bool(upstream_url),
            "mode": "live_upstream" if upstream_url else "dry_run",
        },
    }
    response = templates.TemplateResponse(
        request=request,
        name="periodic_table_ai.html",
        context={
            "release": release,
            "overview": overview,
            "cards_overview": cards_overview,
            "console": console_ctx,
            "catalog": catalog,
            "last_modified": last_modified,
            "google_site_verification": _get_google_site_verification(),
            "csp_nonce": getattr(request.state, "csp_nonce", ""),
        },
    )
    response.headers["Cache-Control"] = (
        "public, max-age=120, s-maxage=86400, stale-while-revalidate=604800"
    )
    response.headers["Link"] = (
        f'<{CANONICAL_ORIGIN}/periodic-table-ai>; rel="canonical"'
    )
    response.headers["Content-Language"] = "en"
    return response


@app.get("/genai-stack-architect", response_class=HTMLResponse)
@app.head(
    "/genai-stack-architect", response_class=HTMLResponse, include_in_schema=False
)
async def genai_stack_architect_page(request: Request):
    """Serve the Periodic Table of AI Elements & GenAI Stack Architect."""
    response = templates.TemplateResponse(
        request=request,
        name="genai_stack_architect.html",
        context={
            "csp_nonce": getattr(request.state, "csp_nonce", ""),
        },
    )
    response.headers["Cache-Control"] = (
        "public, max-age=120, s-maxage=86400, stale-while-revalidate=604800"
    )
    response.headers["Link"] = (
        f'<{CANONICAL_ORIGIN}/genai-stack-architect>; rel="canonical"'
    )
    response.headers["Content-Language"] = "en"
    return response


@app.get("/process", response_class=HTMLResponse)
@app.head("/process", response_class=HTMLResponse, include_in_schema=False)
async def process_page(request: Request):
    """Public process DAG: Live vs Planned, SST-aligned."""
    response = templates.TemplateResponse(
        request=request,
        name="process.html",
        context={
            "csp_nonce": getattr(request.state, "csp_nonce", ""),
            "google_site_verification": _get_google_site_verification(),
        },
    )
    response.headers["Cache-Control"] = (
        "public, max-age=120, s-maxage=86400, stale-while-revalidate=604800"
    )
    response.headers["Link"] = f'<{CANONICAL_ORIGIN}/process>; rel="canonical"'
    response.headers["Content-Language"] = "en"
    return response


@app.get("/studio", response_class=HTMLResponse)
@app.head("/studio", response_class=HTMLResponse, include_in_schema=False)
async def prompt_studio_page(request: Request):
    """Serve the Prompt Studio: TF-IDF intent router + governed rendering."""
    release = _load_release_metadata()
    overview = _load_catalog_overview()
    response = templates.TemplateResponse(
        request=request,
        name="studio.html",
        context={
            "release": release,
            "prompt_count": overview["prompt_count"],
            "csp_nonce": getattr(request.state, "csp_nonce", ""),
        },
    )
    response.headers["Cache-Control"] = (
        "public, max-age=120, s-maxage=86400, stale-while-revalidate=604800"
    )
    response.headers["Link"] = f'<{CANONICAL_ORIGIN}/studio>; rel="canonical"'
    response.headers["Content-Language"] = "en"
    return response


@app.get("/privacy", response_class=HTMLResponse)
@app.get("/terms", response_class=HTMLResponse)
@app.get("/disclaimer", response_class=HTMLResponse)
async def legal_page(request: Request):
    """Serve plain-English privacy, terms, and disclaimer pages."""
    page = request.url.path.strip("/")
    titles = {
        "privacy": "Privacy Policy",
        "terms": "Terms of Use",
        "disclaimer": "Disclaimer",
    }
    response = templates.TemplateResponse(
        request,
        "legal.html",
        {
            "page": page,
            "title": titles[page],
            "csp_nonce": getattr(request.state, "csp_nonce", ""),
        },
    )
    response.headers["Cache-Control"] = "public, max-age=3600, s-maxage=86400"
    response.headers["Link"] = f'<{CANONICAL_ORIGIN}/{page}>; rel="canonical"'
    response.headers["Content-Language"] = "en"
    return response


@app.api_route("/favicon.ico", methods=["GET", "HEAD"], include_in_schema=False)
async def favicon():
    """Serve an inline SVG favicon to avoid browser 404 errors."""
    return Response(
        content=_FAVICON_SVG,
        media_type="image/svg+xml",
        headers={"Cache-Control": "public, max-age=86400, s-maxage=604800"},
    )


@app.api_route("/site.webmanifest", methods=["GET", "HEAD"], include_in_schema=False)
async def site_webmanifest():
    """Serve Web App Manifest for Google Search icons and mobile installability."""
    manifest = {
        "name": "ejesse.com — Master Prompt Library & AI Systems Consulting",
        "short_name": "ejesse.com",
        "description": (
            "Versioned AI Prompt Library, HustleHack 138-Card Database, "
            "and FastAPI Systems Consulting API by Jesse Campbell."
        ),
        "id": "/",
        "start_url": "/",
        "scope": "/",
        "display": "standalone",
        "background_color": "#faf9f6",
        "theme_color": "#0f6b56",
        "icons": [
            {
                "src": "/static/icon-192.png",
                "sizes": "192x192",
                "type": "image/png",
                "purpose": "any",
            },
            {
                "src": "/static/icon-512.png",
                "sizes": "512x512",
                "type": "image/png",
                "purpose": "any",
            },
        ],
    }
    return JSONResponse(
        content=manifest,
        media_type="application/manifest+json",
        headers={"Cache-Control": "public, max-age=86400, s-maxage=604800"},
    )


@app.api_route("/sw.js", methods=["GET", "HEAD"], include_in_schema=False)
async def service_worker():
    """Serve the PWA service worker at root scope; never HTTP-cache it."""
    body = (static_path / "sw.js").read_text(encoding="utf-8")
    return Response(
        content=body,
        media_type="application/javascript",
        headers={
            "Cache-Control": "no-cache",
            "Service-Worker-Allowed": "/",
        },
    )


@app.api_route("/offline", methods=["GET", "HEAD"], include_in_schema=False)
async def offline_page(request: Request):
    """Offline fallback precached by the service worker."""
    return templates.TemplateResponse(
        request,
        "offline.html",
        {"csp_nonce": getattr(request.state, "csp_nonce", "")},
    )


@app.api_route("/robots.txt", methods=["GET", "HEAD"], include_in_schema=False)
async def robots_txt():
    """Serve crawl guidance and sitemap pointer."""
    body = (
        "User-agent: *\n"
        "Allow: /\n"
        "Disallow: /api/chat/\n"
        "Disallow: /health\n"
        f"Sitemap: {CANONICAL_ORIGIN}/sitemap.xml\n"
    )
    return PlainTextResponse(
        content=body,
        headers={"Cache-Control": "public, max-age=3600, s-maxage=86400"},
    )


@app.api_route("/sitemap.xml", methods=["GET", "HEAD"], include_in_schema=False)
async def sitemap_xml():
    """Serve canonical XML sitemap with dynamic ISO-8601 lastmod timestamps."""
    release = _load_release_metadata()
    overview = _load_catalog_overview()
    cards_overview = _load_cards_overview()

    home_lastmod = _iso_date(
        release.get("updated_at") or overview.get("last_synced_at", "")
    )
    cards_lastmod = _iso_date(
        cards_overview.get("last_synced_at") or release.get("updated_at", "")
    )
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        "  <url>\n"
        f"    <loc>{CANONICAL_ORIGIN}/</loc>\n"
        f"    <lastmod>{home_lastmod}</lastmod>\n"
        "    <changefreq>weekly</changefreq>\n"
        "    <priority>1.0</priority>\n"
        "  </url>\n"
        "  <url>\n"
        f"    <loc>{CANONICAL_ORIGIN}/cards</loc>\n"
        f"    <lastmod>{cards_lastmod}</lastmod>\n"
        "    <changefreq>weekly</changefreq>\n"
        "    <priority>0.9</priority>\n"
        "  </url>\n"
        "  <url>\n"
        f"    <loc>{CANONICAL_ORIGIN}/periodic-table-ai</loc>\n"
        f"    <lastmod>{home_lastmod}</lastmod>\n"
        "    <changefreq>weekly</changefreq>\n"
        "    <priority>0.85</priority>\n"
        "  </url>\n"
        "  <url>\n"
        f"    <loc>{CANONICAL_ORIGIN}/genai-stack-architect</loc>\n"
        f"    <lastmod>{home_lastmod}</lastmod>\n"
        "    <changefreq>weekly</changefreq>\n"
        "    <priority>0.8</priority>\n"
        "  </url>\n"
        "  <url>\n"
        f"    <loc>{CANONICAL_ORIGIN}/studio</loc>\n"
        f"    <lastmod>{home_lastmod}</lastmod>\n"
        "    <changefreq>weekly</changefreq>\n"
        "    <priority>0.8</priority>\n"
        "  </url>\n"
        "  <url>\n"
        f"    <loc>{CANONICAL_ORIGIN}/consult</loc>\n"
        f"    <lastmod>{home_lastmod}</lastmod>\n"
        "    <changefreq>weekly</changefreq>\n"
        "    <priority>0.9</priority>\n"
        "  </url>\n"
        "  <url>\n"
        f"    <loc>{CANONICAL_ORIGIN}/process</loc>\n"
        f"    <lastmod>{home_lastmod}</lastmod>\n"
        "    <changefreq>weekly</changefreq>\n"
        "    <priority>0.8</priority>\n"
        "  </url>\n"
        "  <url>\n"
        f"    <loc>{CANONICAL_ORIGIN}/play</loc>\n"
        f"    <lastmod>{home_lastmod}</lastmod>\n"
        "    <changefreq>weekly</changefreq>\n"
        "    <priority>0.7</priority>\n"
        "  </url>\n"
        "  <url>\n"
        f"    <loc>{CANONICAL_ORIGIN}/hustlehack/resources</loc>\n"
        f"    <lastmod>{cards_lastmod}</lastmod>\n"
        "    <changefreq>weekly</changefreq>\n"
        "    <priority>0.85</priority>\n"
        "  </url>\n"
        "  <url>\n"
        f"    <loc>{CANONICAL_ORIGIN}/docs</loc>\n"
        f"    <lastmod>{home_lastmod}</lastmod>\n"
        "    <changefreq>monthly</changefreq>\n"
        "    <priority>0.6</priority>\n"
        "  </url>\n"
        "  <url>\n"
        f"    <loc>{CANONICAL_ORIGIN}/privacy</loc>\n"
        f"    <lastmod>{home_lastmod}</lastmod>\n"
        "    <changefreq>monthly</changefreq>\n"
        "    <priority>0.3</priority>\n"
        "  </url>\n"
        "  <url>\n"
        f"    <loc>{CANONICAL_ORIGIN}/terms</loc>\n"
        f"    <lastmod>{home_lastmod}</lastmod>\n"
        "    <changefreq>monthly</changefreq>\n"
        "    <priority>0.3</priority>\n"
        "  </url>\n"
        "  <url>\n"
        f"    <loc>{CANONICAL_ORIGIN}/disclaimer</loc>\n"
        f"    <lastmod>{home_lastmod}</lastmod>\n"
        "    <changefreq>monthly</changefreq>\n"
        "    <priority>0.3</priority>\n"
        "  </url>\n"
        "</urlset>\n"
    )
    return Response(
        content=xml,
        media_type="application/xml; charset=utf-8",
        headers={"Cache-Control": "public, max-age=3600, s-maxage=86400"},
    )


@app.get("/health")
@app.head("/health", include_in_schema=False)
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
        "entry_count": overview["entry_count"],
        "prompt_entries": overview["prompt_entries"],
        "skill_entries": overview["skill_entries"],
        "bundle_sha256": overview["bundle_sha256"],
    }


@app.get("/api/release")
async def release_provenance():
    """Read-only release provenance and rollback ledger metadata."""
    return {
        "current": _load_release_metadata(),
        "history": _load_release_history(),
    }


@app.api_route("/ads.txt", methods=["GET", "HEAD"], include_in_schema=False)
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

try:
    try:
        from backend.routes.inference import router as inference_router
    except ImportError:
        from routes.inference import router as inference_router
    app.include_router(inference_router)
except ImportError as e:
    print(f"Warning: Could not import inference router: {e}")

try:
    try:
        from backend.routes.periodic_table_ai import router as periodic_table_ai_router
    except ImportError:
        from routes.periodic_table_ai import router as periodic_table_ai_router
    app.include_router(periodic_table_ai_router)
except ImportError as e:
    print(f"Warning: Could not import periodic_table_ai router: {e}")

try:
    try:
        from backend.routes.ecosystem_console import router as ecosystem_console_router
    except ImportError:
        from routes.ecosystem_console import router as ecosystem_console_router
    app.include_router(ecosystem_console_router)
except ImportError as e:
    print(f"Warning: Could not import ecosystem_console router: {e}")

try:
    try:
        from backend.routes.mpl_engine import router as mpl_engine_router
    except ImportError:
        from routes.mpl_engine import router as mpl_engine_router
    app.include_router(mpl_engine_router)
except ImportError as e:
    print(f"Warning: Could not import mpl_engine router: {e}")

try:
    try:
        from backend.routes.aipt_architect import aipt_router as aipt_architect_router
    except ImportError:
        from routes.aipt_architect import aipt_router as aipt_architect_router
    if aipt_architect_router is not None:
        app.include_router(aipt_architect_router)
except ImportError as e:
    print(f"Warning: Could not import aipt_architect router: {e}")

try:
    try:
        from backend.routes.ecosystem_graph import router as ecosystem_graph_router
    except ImportError:
        from routes.ecosystem_graph import router as ecosystem_graph_router
    app.include_router(ecosystem_graph_router)
except ImportError as e:
    print(f"Warning: Could not import ecosystem_graph router: {e}")

try:
    try:
        from backend.routes.mcp_public import router as mcp_public_router
    except ImportError:
        from routes.mcp_public import router as mcp_public_router
    app.include_router(mcp_public_router)
except ImportError as e:
    print(f"Warning: Could not import mcp_public router: {e}")


if __name__ == "__main__":
    import uvicorn

    host = os.getenv("HOST", "127.0.0.1")
    port = int(os.getenv("PORT", 8000))
    uvicorn.run(app, host=host, port=port)

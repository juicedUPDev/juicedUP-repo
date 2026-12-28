"""PWA service worker: offline fallback, safe caching, CSP-safe registration."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
APP = (ROOT / "backend" / "app.py").read_text(encoding="utf-8")
SW = (ROOT / "backend" / "static" / "sw.js").read_text(encoding="utf-8")
REGISTER = (ROOT / "backend" / "static" / "register-sw.js").read_text(
    encoding="utf-8"
)
INDEX = (ROOT / "backend" / "templates" / "index.html").read_text(encoding="utf-8")
OFFLINE = (ROOT / "backend" / "templates" / "offline.html").read_text(
    encoding="utf-8"
)


def test_root_scope_service_worker_route():
    assert '"/sw.js"' in APP
    assert '"Service-Worker-Allowed": "/"' in APP
    assert '"Cache-Control": "no-cache"' in APP


def test_offline_fallback_page():
    assert '"/offline"' in APP
    assert "You are offline" in OFFLINE
    assert 'nonce="{{ csp_nonce }}"' in OFFLINE
    assert '"/offline"' in SW  # precached


def test_never_caches_api_admin_or_non_get():
    for prefix in ('"/api/"', '"/admin"', '"/health"', '"/docs"'):
        assert prefix in SW
    assert 'request.method !== "GET"' in SW
    assert "url.origin !== self.location.origin" in SW


def test_caching_strategies():
    assert "networkFirstPage" in SW
    assert "cacheFirst" in SW
    assert "staleWhileRevalidate" in SW
    assert 'url.searchParams.has("v")' in SW
    for page in ('"/consult"', '"/process"', '"/cards"'):
        assert page in SW


def test_registration_and_csp():
    assert "register-sw.js" in INDEX
    assert 'navigator.serviceWorker.register("/sw.js"' in REGISTER
    assert "worker-src 'self'" in APP
    assert "manifest-src 'self'" in APP
    assert '"scope": "/"' in APP

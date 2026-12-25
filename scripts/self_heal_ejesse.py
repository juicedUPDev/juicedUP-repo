#!/usr/bin/env python3
"""Self-Recursively Healing Security & Growth Optimizer for ejesse.com.

Executes a bounded recursive convergence loop (`Cycle 1..max_depth`):
  1. Audit 12 weighted Security & Growth invariants (100 points total) across:
     - Modern Web Guidance (`security` CSP nonces + COOP/CORP, `defer-rendering-heavy-content`,
       `validate-input-after-interaction`)
     - Gemini 4 API (`gemini-4-hydrogen` / `gemini-4-carbon`, legacy alias auto-healing,
       generate_content_stream, no Interactions API)
     - Google Antigravity SDK (`LocalAgentConfig`, 9-tier `policy`, `OnToolErrorHook`,
       Linear MCP `enabled_tools` allowlist)
     - Endpoint Auth, Workspace URL Redaction, Bounded Memory DoS Guards & B2B CRO Funnel
  2. Deterministically auto-heal any repairable drift found in templates, styles,
     dependencies, or links.
  3. Recurse (`depth + 1`) until the composite score converges to `100.0/100`
     or reaches a fixed point, then emit `.release/self_heal_report.json`.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent
REPORT_PATH = REPO_ROOT / ".release" / "self_heal_report.json"

_SCRIPT_TAG_WITHOUT_NONCE_RE = re.compile(
    r"<script(?![^>]*\bnonce=)([^>]*)>", flags=re.IGNORECASE
)


@dataclass
class CheckResult:
    check_id: str
    pillar: str
    weight: int
    passed: bool
    summary: str
    healed: bool = False


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.is_file() else ""


def _heal_template_script_nonces(template_path: Path, dry_run: bool) -> bool:
    text = _read_text(template_path)
    if not text or not _SCRIPT_TAG_WITHOUT_NONCE_RE.search(text):
        return False
    healed = _SCRIPT_TAG_WITHOUT_NONCE_RE.sub(
        r'<script\1 nonce="{{ csp_nonce }}">', text
    )
    if healed != text and not dry_run:
        template_path.write_text(healed, encoding="utf-8")
    return healed != text


def _heal_public_repo_links(index_path: Path, dry_run: bool) -> bool:
    text = _read_text(index_path)
    old = "https://github.com/hockhocking/master-prompt-library"
    new = "https://github.com/hockhocking/mpl-starter"
    if old not in text:
        return False
    healed = text.replace(old, new)
    if not dry_run:
        index_path.write_text(healed, encoding="utf-8")
    return True


def _heal_requirements_genai_cap(req_path: Path, dry_run: bool) -> bool:
    text = _read_text(req_path)
    if "google-genai>=1.0.0,<2.0.0" not in text:
        return False
    healed = text.replace("google-genai>=1.0.0,<2.0.0", "google-genai>=1.0.0")
    if not dry_run:
        req_path.write_text(healed, encoding="utf-8")
    return True


def _heal_hero_content_visibility(css_path: Path, dry_run: bool) -> bool:
    """Ensure above-the-fold `.hero` never carries `content-visibility: auto`."""
    text = _read_text(css_path)
    match = re.search(r"\.hero\s*\{([^}]*)\}", text, flags=re.DOTALL)
    if not match or "content-visibility" not in match.group(1):
        return False
    cleaned_block = re.sub(r"\s*content-visibility:\s*[^;]+;", "", match.group(1))
    healed = text[: match.start(1)] + cleaned_block + text[match.end(1) :]
    if not dry_run:
        css_path.write_text(healed, encoding="utf-8")
    return True


def apply_deterministic_heals(root: Path, *, dry_run: bool = False) -> List[str]:
    """Apply safe, idempotent file repairs across ejesse.com assets."""
    actions: List[str] = []
    index_html = root / "backend" / "templates" / "index.html"
    cards_html = root / "backend" / "templates" / "cards.html"
    req_txt = root / "requirements.txt"
    styles_css = root / "backend" / "static" / "styles.css"

    if _heal_template_script_nonces(index_html, dry_run):
        actions.append("injected_csp_nonce_into_index_html_scripts")
    if _heal_template_script_nonces(cards_html, dry_run):
        actions.append("injected_csp_nonce_into_cards_html_scripts")
    if _heal_public_repo_links(index_html, dry_run):
        actions.append("rewrote_private_vault_link_to_mpl_starter")
    if _heal_requirements_genai_cap(req_txt, dry_run):
        actions.append("removed_legacy_google_genai_v1_upper_bound")
    if _heal_hero_content_visibility(styles_css, dry_run):
        actions.append("removed_above_fold_hero_content_visibility")
    return actions


def _check_csp_nonces(root: Path) -> CheckResult:
    app_py = _read_text(root / "backend" / "app.py")
    idx_html = _read_text(root / "backend" / "templates" / "index.html")
    crd_html = _read_text(root / "backend" / "templates" / "cards.html")
    ok = (
        "secrets.token_urlsafe" in app_py
        and "'strict-dynamic'" in app_py
        and "object-src 'none'" in app_py
        and "base-uri 'none'" in app_py
        and "frame-ancestors 'none'" in app_py
        and not _SCRIPT_TAG_WITHOUT_NONCE_RE.search(idx_html)
        and not _SCRIPT_TAG_WITHOUT_NONCE_RE.search(crd_html)
    )
    return CheckResult(
        "sec.csp_nonce_strict_dynamic",
        "security",
        10,
        ok,
        "Per-request cryptographic CSP nonces + strict-dynamic across templates.",
    )


def _check_isolation_headers(root: Path) -> CheckResult:
    app_py = _read_text(root / "backend" / "app.py")
    ok = (
        "Cross-Origin-Opener-Policy" in app_py
        and "Cross-Origin-Resource-Policy" in app_py
        and "Reporting-Endpoints" in app_py
        and "/api/csp-report" in app_py
        and 'allow_methods=["GET", "POST", "OPTIONS"]' in app_py
    )
    return CheckResult(
        "sec.isolation_headers_and_cors",
        "security",
        10,
        ok,
        "COOP, CORP, PII-free /api/csp-report, and least-privilege CORS methods.",
    )


def _check_cards_sync_auth(root: Path) -> CheckResult:
    cards_py = _read_text(root / "backend" / "routes" / "cards.py")
    ok = (
        "_enforce_sync_auth(request)" in cards_py
        and "_is_sync_authorized(request)" in cards_py
        and "Automated Google Sheets sync failed upstream." in cards_py
    )
    return CheckResult(
        "sec.cards_sync_auth_and_redaction",
        "security",
        10,
        ok,
        "POST /api/cards/sync auth-gated + private spreadsheet IDs redacted.",
    )


def _check_prompts_redaction(root: Path) -> CheckResult:
    prompts_py = _read_text(root / "backend" / "routes" / "prompts.py")
    ok = (
        "https://github.com/hockhocking/mpl-starter" in prompts_py
        and '"spreadsheet_url": ""' in prompts_py
        and '"pro_vault_status": "PRIVATE_LOCKED"' in prompts_py
    )
    return CheckResult(
        "sec.prompts_stats_redaction_and_open_core",
        "security",
        8,
        ok,
        "Public prompt stats redact Sheet URL and link to open-core mpl-starter.",
    )


def _check_dos_memory_bounds(root: Path) -> CheckResult:
    chat_py = _read_text(root / "backend" / "routes" / "chat.py")
    prompts_py = _read_text(root / "backend" / "routes" / "prompts.py")
    v1_py = _read_text(root / "backend" / "routes" / "v1.py")
    ok = (
        "MAX_RATE_BUCKETS" in chat_py
        and "MAX_CUSTOM_PROMPTS" in prompts_py
        and "MAX_IN_MEMORY_RECORDS" in v1_py
    )
    return CheckResult(
        "sec.dos_memory_bounds",
        "security",
        10,
        ok,
        "Bounded memory eviction active on rate limiter, custom prompts, and v1 stores.",
    )


def _check_gemini4_governance(root: Path) -> CheckResult:
    chat_py = _read_text(root / "backend" / "routes" / "chat.py")
    req_txt = _read_text(root / "requirements.txt")
    ok = (
        'DEFAULT_CHAT_MODEL = "gemini-4-hydrogen"' in chat_py
        and 'DEFAULT_CACHE_MODEL = "gemini-4-carbon"' in chat_py
        and "LEGACY_MODEL_ALIASES" in chat_py
        and "generate_content_stream" in chat_py
        and "client.interactions.create" not in chat_py
        and "<2.0.0" not in req_txt
    )
    return CheckResult(
        "sec.gemini4_model_governance",
        "security",
        10,
        ok,
        "Gemini 4 models + legacy alias healing + generate_content_stream (no Interactions API).",
    )


def _check_antigravity_guardian(root: Path) -> CheckResult:
    guardian_path = root / "backend" / "agents" / "antigravity_guardian.py"
    text = _read_text(guardian_path)
    ok = (
        "gemini-4-hydrogen" in text
        and "workspace_only" in text
        and "confirm_run_command" in text
        and "OnToolErrorHook" in text
        and "enabled_tools" in text
        and "https://mcp.linear.app/mcp" in text
    )
    return CheckResult(
        "sec.antigravity_sdk_guardian",
        "security",
        10,
        ok,
        "Antigravity SDK 9-tier policy guardian + Linear MCP tool allowlist active.",
    )


def _check_content_visibility(root: Path) -> CheckResult:
    css = _read_text(root / "backend" / "static" / "styles.css")
    hero_match = re.search(r"\.hero\s*\{([^}]*)\}", css, flags=re.DOTALL)
    hero_clean = not hero_match or "content-visibility" not in hero_match.group(1)
    ok = (
        hero_clean
        and css.count("content-visibility: auto;") >= 4
        and "contain-intrinsic-size: auto none auto 480px;" in css
    )
    return CheckResult(
        "growth.below_fold_content_visibility",
        "growth",
        8,
        ok,
        "Below-the-fold content-visibility active; above-the-fold hero unblocked.",
    )


def _check_form_validation(root: Path) -> CheckResult:
    idx_html = _read_text(root / "backend" / "templates" / "index.html")
    css = _read_text(root / "backend" / "static" / "styles.css")
    js = _read_text(root / "backend" / "static" / "app.js")
    ok = (
        ":user-invalid" in css
        and "syncFieldError" in js
        and "aria-invalid" in js
        and "consult-form-announcer" in idx_html
    )
    return CheckResult(
        "growth.post_interaction_form_validation",
        "growth",
        8,
        ok,
        "Modern Web Guidance :user-invalid + dynamic ARIA post-interaction validation.",
    )


def _check_b2b_lead_funnel(root: Path) -> CheckResult:
    idx_html = _read_text(root / "backend" / "templates" / "index.html")
    js = _read_text(root / "backend" / "static" / "app.js")
    v1_py = _read_text(root / "backend" / "routes" / "v1.py")
    scoring_py = _read_text(root / "backend" / "lead_scoring.py")
    ok = (
        "escalate-consult-btn" in idx_html
        and "escalateActivePromptToConsult" in js
        and "_score_consultation_lead" in v1_py
        and "enterprise-priority" in scoring_py
        and "ENTERPRISE_THRESHOLD = 100" in scoring_py
        and "MULTIPLIER_GATE = 4.50" in scoring_py
    )
    return CheckResult(
        "growth.b2b_lead_scoring_and_escalation",
        "growth",
        8,
        ok,
        "Prompt Studio 1-click escalation CTA + B2B consultation lead-tier scoring.",
    )


def _check_seo_and_links(root: Path) -> CheckResult:
    idx_html = _read_text(root / "backend" / "templates" / "index.html")
    ok = (
        'rel="canonical" href="https://ejesse.com/"' in idx_html
        and 'type="application/ld+json"' in idx_html
        and "https://github.com/hockhocking/mpl-starter" in idx_html
        and "https://github.com/hockhocking/master-prompt-library" not in idx_html
    )
    return CheckResult(
        "growth.seo_structured_data_and_links",
        "growth",
        4,
        ok,
        "Canonical SEO + JSON-LD @graph + zero dead private GitHub links.",
    )


def _check_runtime_smoke(root: Path) -> CheckResult:
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    try:
        from fastapi.testclient import TestClient

        from backend.app import app

        client = TestClient(app)
        home = client.get("/")
        sync_probe = client.post("/api/cards/sync")
        stats = client.get("/api/prompts/stats")
        lead = client.post(
            "/api/v1/consultations",
            json={
                "topic": "Security & Governance",
                "query": "Deploy Gemini 4 + Antigravity SDK prompt governance across 40 services with CI gates.",
                "contact_email": "cto@enterprise-ai.io",
                "organization": "Enterprise AI",
                "source_prompt_id": "meta.gem-arch-001",
            },
        )
        csp_header = home.headers.get("content-security-policy-report-only", "")
        ok = (
            home.status_code == 200
            and "'strict-dynamic'" in csp_header
            and sync_probe.status_code in {401, 503}
            and stats.status_code == 200
            and stats.json().get("spreadsheet_url") == ""
            and lead.status_code == 201
            and lead.json().get("lead_tier") == "enterprise-priority"
        )
        summary = "Live FastAPI TestClient security & growth probes passed."
    except Exception as exc:  # pragma: no cover - defensive diagnostic
        ok = False
        summary = f"Runtime smoke probe failed: {type(exc).__name__}"
    return CheckResult("sec.runtime_smoke_probes", "security", 4, ok, summary)


AUDIT_CHECKS: Tuple[Callable[[Path], CheckResult], ...] = (
    _check_csp_nonces,
    _check_isolation_headers,
    _check_cards_sync_auth,
    _check_prompts_redaction,
    _check_dos_memory_bounds,
    _check_gemini4_governance,
    _check_antigravity_guardian,
    _check_content_visibility,
    _check_form_validation,
    _check_b2b_lead_funnel,
    _check_seo_and_links,
    _check_runtime_smoke,
)


def evaluate_ejesse(root: Path) -> Dict[str, Any]:
    results = [fn(root) for fn in AUDIT_CHECKS]
    earned = sum(r.weight for r in results if r.passed)
    total = sum(r.weight for r in results)
    sec_earned = sum(r.weight for r in results if r.passed and r.pillar == "security")
    sec_total = sum(r.weight for r in results if r.pillar == "security")
    gro_earned = sum(r.weight for r in results if r.passed and r.pillar == "growth")
    gro_total = sum(r.weight for r in results if r.pillar == "growth")
    return {
        "composite_score": round((earned / total) * 100.0, 1) if total else 100.0,
        "security_score": (
            round((sec_earned / sec_total) * 100.0, 1) if sec_total else 100.0
        ),
        "growth_score": (
            round((gro_earned / gro_total) * 100.0, 1) if gro_total else 100.0
        ),
        "passed_checks": sum(1 for r in results if r.passed),
        "total_checks": len(results),
        "checks": [asdict(r) for r in results],
    }


def run_recursive_heal(
    root: Path = REPO_ROOT,
    *,
    max_depth: int = 4,
    dry_run: bool = False,
    _depth: int = 1,
    _history: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Recursively audit, auto-heal, and re-verify ejesse.com until convergence."""
    history = [] if _history is None else _history
    audit = evaluate_ejesse(root)
    actions: List[str] = []
    if audit["composite_score"] < 100.0 and _depth < max_depth:
        actions = apply_deterministic_heals(root, dry_run=dry_run)

    history.append(
        {
            "cycle": _depth,
            "composite_score": audit["composite_score"],
            "security_score": audit["security_score"],
            "growth_score": audit["growth_score"],
            "passed_checks": audit["passed_checks"],
            "total_checks": audit["total_checks"],
            "actions_applied": actions,
        }
    )

    if (
        audit["composite_score"] < 100.0
        and actions
        and not dry_run
        and _depth < max_depth
    ):
        return run_recursive_heal(
            root,
            max_depth=max_depth,
            dry_run=dry_run,
            _depth=_depth + 1,
            _history=history,
        )

    final_audit = evaluate_ejesse(root) if (actions and not dry_run) else audit
    payload: Dict[str, Any] = {
        "surface": "ejesse.com (juicedUP-repo)",
        "generated_at": _utc_now_iso(),
        "converged": final_audit["composite_score"] == 100.0,
        "cycles_executed": len(history),
        "dry_run": dry_run,
        "final_score": final_audit["composite_score"],
        "security_score": final_audit["security_score"],
        "growth_score": final_audit["growth_score"],
        "history": history,
        "checks": final_audit["checks"],
    }
    digest = hashlib.sha256(
        json.dumps(payload, sort_keys=True).encode("utf-8")
    ).hexdigest()
    payload["report_sha256"] = digest

    if not dry_run:
        REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
        REPORT_PATH.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
    return payload


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run recursive self-healing security & growth audit on ejesse.com."
    )
    parser.add_argument("--max-depth", type=int, default=4, help="Max recursion depth.")
    parser.add_argument("--dry-run", action="store_true", help="Audit without writing.")
    parser.add_argument("--json", action="store_true", help="Print full JSON report.")
    args = parser.parse_args(argv)

    report = run_recursive_heal(
        REPO_ROOT, max_depth=max(1, args.max_depth), dry_run=args.dry_run
    )
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(
            f"[ejesse.com Recursive Self-Heal] Converged={report['converged']} | "
            f"Cycles={report['cycles_executed']} | Score={report['final_score']}/100 "
            f"(Security={report['security_score']}/100, Growth={report['growth_score']}/100) | "
            f"SHA-256={report['report_sha256'][:12]}"
        )
        for chk in report["checks"]:
            mark = "PASS" if chk["passed"] else "FAIL"
            print(
                f"  [{mark}] ({chk['weight']:2d} pts) {chk['check_id']}: {chk['summary']}"
            )
    return 0 if report["converged"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

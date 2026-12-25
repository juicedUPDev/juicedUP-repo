#!/usr/bin/env python3
"""Deterministic post-deploy smoke & invariant verifier for ejesse.com.

Usage:
    python3 scripts/verify_live.py https://ejesse.com
    python3 scripts/verify_live.py http://127.0.0.1:8000 --json
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass
from typing import Dict, List, Optional, Tuple


@dataclass
class CheckResult:
    """Single smoke check assertion result."""

    name: str
    passed: bool
    status_code: Optional[int]
    detail: str


def _validate_url(url: str) -> str:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError(f"Unsupported URL (expected http/https): {url}")
    return url.rstrip("/")


def _http_request(
    url: str,
    method: str = "GET",
    headers: Optional[Dict[str, str]] = None,
    body: Optional[bytes] = None,
    timeout: float = 15.0,
) -> Tuple[int, Dict[str, str], str]:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        raise ValueError(f"Unsafe URL scheme: {parsed.scheme}")
    req_headers = {"User-Agent": "ejesse-release-verifier/2.1"}
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, data=body, headers=req_headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # nosec B310
            resp_headers = {k.lower(): v for k, v in resp.headers.items()}
            text = resp.read().decode("utf-8", errors="replace")
            return resp.status, resp_headers, text
    except urllib.error.HTTPError as err:
        resp_headers = {k.lower(): v for k, v in err.headers.items()}
        text = err.read().decode("utf-8", errors="replace")
        return err.code, resp_headers, text


def run_smoke_suite(
    base_url: str, timeout: float = 15.0, baseline_only: bool = False
) -> List[CheckResult]:
    """Execute end-to-end production readiness and security invariants."""
    root = _validate_url(base_url)
    results: List[CheckResult] = []

    # 1. Homepage HTML + security headers + JSON-LD + caching
    code, headers, body = _http_request(f"{root}/", timeout=timeout)
    required_headers = [
        "x-content-type-options",
        "x-frame-options",
        "referrer-policy",
        "permissions-policy",
        "content-security-policy-report-only",
    ]
    missing_hdrs = [h for h in required_headers if h not in headers]
    home_ok = (
        code == 200
        and "ejesse.com" in body
        and "application/ld+json" in body
        and "Master Prompt Library" in body
        and not missing_hdrs
    )
    results.append(
        CheckResult(
            name="homepage_and_security_headers",
            passed=home_ok,
            status_code=code,
            detail=(
                "200 OK with JSON-LD & security headers"
                if home_ok
                else f"code={code}, missing_headers={missing_hdrs}"
            ),
        )
    )

    # 2. Health check & release provenance
    code, _, body = _http_request(f"{root}/health", timeout=timeout)
    health_ok = False
    health_detail = f"code={code}"
    if code == 200:
        try:
            payload = json.loads(body)
            health_ok = (
                payload.get("status") == "healthy"
                and int(payload.get("prompt_count", 0)) >= 380
                and bool(payload.get("version"))
            )
            health_detail = (
                f"v{payload.get('version')} sha={payload.get('git_sha')} "
                f"prompts={payload.get('prompt_count')} platform={payload.get('platform')}"
            )
        except (ValueError, TypeError) as exc:
            health_detail = f"invalid JSON: {exc}"
    results.append(CheckResult("health_provenance", health_ok, code, health_detail))

    # 3. Canonical Prompt Library API
    code, headers, body = _http_request(f"{root}/api/prompts/stats", timeout=timeout)
    stats_ok = False
    stats_detail = f"code={code}"
    if code == 200:
        try:
            payload = json.loads(body)
            stats_ok = (
                int(payload.get("canonical_prompts", 0)) >= 380
                and float(payload.get("avg_quality_score", 0)) == 100.0
                and bool(payload.get("bundle_sha256"))
            )
            stats_detail = (
                f"canonical={payload.get('canonical_prompts')} "
                f"vars={payload.get('total_variables')} "
                f"cache={headers.get('cache-control', 'none')}"
            )
        except (ValueError, TypeError) as exc:
            stats_detail = f"invalid JSON: {exc}"
    results.append(CheckResult("prompts_catalog_stats", stats_ok, code, stats_detail))

    # 4. Release provenance endpoint
    code, _, body = _http_request(f"{root}/api/release", timeout=timeout)
    rel_ok = code == 200 and '"last_known_good_tag"' in body
    results.append(
        CheckResult(
            name="release_ledger_endpoint",
            passed=rel_ok,
            status_code=code,
            detail="200 OK with rollback ledger" if rel_ok else f"code={code}",
        )
    )

    # 5. SEO & static endpoints (robots.txt, sitemap.xml, favicon.ico)
    for path, token in [
        ("/robots.txt", "Sitemap:"),
        ("/sitemap.xml", "https://ejesse.com/periodic-table-ai"),
        ("/favicon.ico", "<svg"),
        ("/periodic-table-ai", "03.GENAI / BIB-710.PT72"),
        ("/api/v1/mcp/periodic-table-ai", '"element_count":17'),
    ] + (
        []
        if baseline_only
        else [
            ("/console", "03.GENAI / BIB-710.PT72"),
            ("/api/v1/console/state", '"elements_72":72'),
        ]
    ):
        code, _, body = _http_request(f"{root}{path}", timeout=timeout)
        ok = code == 200 and token in body
        results.append(
            CheckResult(
                name=f"asset_{path.lstrip('/').replace('.', '_')}",
                passed=ok,
                status_code=code,
                detail="200 OK" if ok else f"code={code}",
            )
        )

    # 6. Chat endpoint rejects unallowed models (cost/security guard)
    bad_payload = json.dumps(
        {
            "model": "unauthorized-expensive-model",
            "messages": [{"role": "user", "parts": [{"text": "ping"}]}],
        }
    ).encode("utf-8")
    code, _, _ = _http_request(
        f"{root}/api/chat/stream",
        method="POST",
        headers={"Content-Type": "application/json"},
        body=bad_payload,
        timeout=timeout,
    )
    chat_guard_ok = code in {400, 401, 403, 503}
    results.append(
        CheckResult(
            name="chat_model_and_auth_guard",
            passed=chat_guard_ok,
            status_code=code,
            detail=f"rejected invalid model with HTTP {code}",
        )
    )

    # 7. CORS rejects untrusted origin
    code, headers, _ = _http_request(
        f"{root}/health",
        method="OPTIONS",
        headers={
            "Origin": "https://untrusted.invalid",
            "Access-Control-Request-Method": "GET",
        },
        timeout=timeout,
    )
    cors_ok = headers.get("access-control-allow-origin") is None
    results.append(
        CheckResult(
            name="cors_rejects_untrusted_origin",
            passed=cors_ok,
            status_code=code,
            detail=(
                "untrusted origin blocked"
                if cors_ok
                else f"leaked ACAO={headers.get('access-control-allow-origin')}"
            ),
        )
    )

    return results


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Verify live ejesse.com deployment health, security, and SEO invariants."
    )
    parser.add_argument("base_url", help="Target base URL (e.g. https://ejesse.com)")
    parser.add_argument("--timeout", type=float, default=15.0)
    parser.add_argument("--json", action="store_true", dest="as_json")
    parser.add_argument(
        "--baseline-only",
        action="store_true",
        help="Skip console-feature checks (verifying a restored older release).",
    )
    args = parser.parse_args(argv)

    try:
        results = run_smoke_suite(
            args.base_url, timeout=args.timeout, baseline_only=args.baseline_only
        )
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    all_passed = all(r.passed for r in results)
    if args.as_json:
        print(
            json.dumps(
                {
                    "base_url": args.base_url,
                    "passed": all_passed,
                    "checks": [asdict(r) for r in results],
                },
                indent=2,
            )
        )
    else:
        for r in results:
            mark = "PASS" if r.passed else "FAIL"
            print(f"[{mark}] {r.name} (HTTP {r.status_code}): {r.detail}")
        print(
            f"\nSummary: {sum(r.passed for r in results)}/{len(results)} checks passed."
        )

    return 0 if all_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())

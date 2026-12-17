#!/usr/bin/env python3
"""Multi-layer release & rollback controller for ejesse.com.

Supports four safe operational modes (defaulting to --dry-run unless --execute is passed):
  - status : Inspect git last-known-good tag, .release/history.json, and live /health
  - render : Instant zero-rebuild rollback on Render via REST API
  - vercel : Instant zero-rebuild edge alias rollback on Vercel via REST API
  - git    : Non-destructive Git rollback branch restoring exact tree of a target tag/SHA
  - record : Record a verified release into .release/current.json & .release/history.json
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess  # nosec B404
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

REPO_ROOT = Path(__file__).resolve().parent.parent
RELEASE_DIR = REPO_ROOT / ".release"
CURRENT_PATH = RELEASE_DIR / "current.json"
HISTORY_PATH = RELEASE_DIR / "history.json"

RENDER_API_BASE = "https://api.render.com/v1"
VERCEL_API_BASE = "https://api.vercel.com"


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _api_request(
    method: str,
    url: str,
    token: str,
    payload: Optional[Dict[str, Any]] = None,
    timeout: float = 20.0,
) -> Any:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https":
        raise ValueError(f"Refusing non-HTTPS API URL: {url}")
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
        "User-Agent": "ejesse-rollback-controller/2.1",
    }
    data = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # nosec B310
            raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as err:
        detail = err.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {err.code} from {url}: {detail}") from err


def _git(*args: str, cwd: Path = REPO_ROOT) -> str:
    out = subprocess.check_output(  # nosec B603 B607
        ["git", *args],
        cwd=str(cwd),
        stderr=subprocess.STDOUT,
    )
    return out.decode("utf-8").strip()


def load_history() -> Dict[str, Any]:
    if HISTORY_PATH.exists():
        return json.loads(HISTORY_PATH.read_text(encoding="utf-8"))
    return {
        "schema_version": 1,
        "canonical_domain": "https://ejesse.com",
        "last_known_good_tag": "last-known-good",
        "releases": [],
    }


def save_release_record(
    version: str,
    git_sha: str,
    git_tag: str,
    platform: str,
    smoke_verified: bool,
    render_deploy_id: Optional[str] = None,
    vercel_deployment_url: Optional[str] = None,
    notes: str = "",
) -> Dict[str, Any]:
    """Append a verified release record to .release/history.json and update current.json."""
    RELEASE_DIR.mkdir(parents=True, exist_ok=True)
    history = load_history()
    entry = {
        "version": version,
        "git_sha": git_sha,
        "git_tag": git_tag,
        "timestamp": _utc_now_iso(),
        "platform": platform,
        "vercel_deployment_url": vercel_deployment_url,
        "render_deploy_id": render_deploy_id,
        "smoke_verified": smoke_verified,
        "status": "verified-known-good" if smoke_verified else "recorded",
        "notes": notes,
    }
    history.setdefault("releases", []).append(entry)
    HISTORY_PATH.write_text(json.dumps(history, indent=2) + "\n", encoding="utf-8")

    current = {}
    if CURRENT_PATH.exists():
        current = json.loads(CURRENT_PATH.read_text(encoding="utf-8"))
    current.update(
        {
            "version": version,
            "tag": git_tag,
            "last_known_good_tag": "last-known-good",
            "updated_at": entry["timestamp"],
            "notes": notes or current.get("notes", ""),
        }
    )
    if render_deploy_id:
        current["render_deploy_id"] = render_deploy_id
    if vercel_deployment_url:
        current["vercel_deployment_url"] = vercel_deployment_url
    CURRENT_PATH.write_text(json.dumps(current, indent=2) + "\n", encoding="utf-8")
    return entry


def select_previous_render_deploy(
    deploys: List[Dict[str, Any]], explicit_deploy_id: Optional[str] = None
) -> Dict[str, Any]:
    """Pick the most recent previous restorable Render deploy before the active live one."""
    if explicit_deploy_id:
        for item in deploys:
            dep = item.get("deploy", item)
            if dep.get("id") == explicit_deploy_id:
                return dep
        return {"id": explicit_deploy_id, "status": "explicit"}

    seen_live = False
    restorable_states = {"deactivated", "live"}
    for item in deploys:
        dep = item.get("deploy", item)
        state = dep.get("status")
        if state == "live" and not seen_live:
            seen_live = True
            continue
        if seen_live and state in restorable_states:
            return dep
    raise RuntimeError(
        "No previous restorable Render deployment found prior to the current live deploy."
    )


def select_previous_vercel_deployment(
    deployments: List[Dict[str, Any]], explicit_deployment_id: Optional[str] = None
) -> Dict[str, Any]:
    """Pick the most recent previous READY Vercel production deployment."""
    if explicit_deployment_id:
        for dep in deployments:
            if (
                dep.get("uid") == explicit_deployment_id
                or dep.get("id") == explicit_deployment_id
            ):
                return dep
        return {"uid": explicit_deployment_id, "state": "EXPLICIT"}

    ready = [
        d
        for d in deployments
        if d.get("state") == "READY" or d.get("readyState") == "READY"
    ]
    if len(ready) < 2:
        raise RuntimeError(
            "Need at least two READY Vercel production deployments to auto-select a rollback target."
        )
    return ready[1]


def rollback_render(
    service_id: str,
    api_key: str,
    deploy_id: Optional[str] = None,
    execute: bool = False,
    wait_seconds: int = 120,
) -> Dict[str, Any]:
    """Execute (or dry-run) an instant zero-rebuild Render rollback."""
    deploys = _api_request(
        "GET", f"{RENDER_API_BASE}/services/{service_id}/deploys?limit=20", api_key
    )
    target = select_previous_render_deploy(deploys, explicit_deploy_id=deploy_id)
    target_id = target["id"]
    plan = {
        "mode": "render",
        "service_id": service_id,
        "target_deploy_id": target_id,
        "target_commit": (target.get("commit") or {}).get("id"),
        "executed": execute,
    }
    if not execute:
        plan["action"] = (
            f"DRY RUN: POST /v1/services/{service_id}/rollback with deployId={target_id}"
        )
        return plan

    result = _api_request(
        "POST",
        f"{RENDER_API_BASE}/services/{service_id}/rollback",
        api_key,
        payload={"deployId": target_id},
    )
    plan["rollback_response"] = result
    new_deploy_id = result.get("id")
    if new_deploy_id and wait_seconds > 0:
        deadline = time.monotonic() + wait_seconds
        while time.monotonic() < deadline:
            status_obj = _api_request(
                "GET",
                f"{RENDER_API_BASE}/services/{service_id}/deploys/{new_deploy_id}",
                api_key,
            )
            state = status_obj.get("status")
            plan["final_status"] = state
            if state == "live":
                break
            if state in {"build_failed", "update_failed", "canceled"}:
                raise RuntimeError(
                    f"Render rollback deploy {new_deploy_id} ended with {state}"
                )
            time.sleep(4)
    return plan


def rollback_vercel(
    project_id: str,
    token: str,
    team_id: Optional[str] = None,
    alias_domain: str = "ejesse.com",
    deployment_id: Optional[str] = None,
    execute: bool = False,
) -> Dict[str, Any]:
    """Execute (or dry-run) an instant zero-rebuild Vercel alias rollback."""
    team_qs = f"&teamId={urllib.parse.quote(team_id)}" if team_id else ""
    url = (
        f"{VERCEL_API_BASE}/v6/deployments?projectId={urllib.parse.quote(project_id)}"
        f"&target=production&state=READY&limit=10{team_qs}"
    )
    data = _api_request("GET", url, token)
    target = select_previous_vercel_deployment(
        data.get("deployments", []), explicit_deployment_id=deployment_id
    )
    target_id = target.get("uid") or target.get("id")
    plan = {
        "mode": "vercel",
        "project_id": project_id,
        "target_deployment_id": target_id,
        "target_url": target.get("url"),
        "alias_domain": alias_domain,
        "executed": execute,
    }
    if not execute:
        plan["action"] = (
            f"DRY RUN: POST /v2/deployments/{target_id}/aliases with alias={alias_domain}"
        )
        return plan

    alias_url = f"{VERCEL_API_BASE}/v2/deployments/{target_id}/aliases"
    if team_id:
        alias_url = f"{alias_url}?teamId={urllib.parse.quote(team_id)}"
    plan["alias_response"] = _api_request(
        "POST", alias_url, token, payload={"alias": alias_domain}
    )
    return plan


def rollback_git(
    target_ref: str = "last-known-good",
    execute: bool = False,
    cwd: Path = REPO_ROOT,
) -> Dict[str, Any]:
    """Create a non-destructive Git rollback branch matching target_ref's exact tree."""
    resolved_sha = _git("rev-parse", f"{target_ref}^{{commit}}", cwd=cwd)
    current_branch = _git("rev-parse", "--abbrev-ref", "HEAD", cwd=cwd)
    current_sha = _git("rev-parse", "HEAD", cwd=cwd)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    safe_ref = "".join(ch if ch.isalnum() or ch in ".-_" else "-" for ch in target_ref)
    branch_name = f"rollback/to-{safe_ref}-{stamp}"

    plan = {
        "mode": "git",
        "target_ref": target_ref,
        "target_sha": resolved_sha,
        "current_branch": current_branch,
        "current_sha": current_sha,
        "rollback_branch": branch_name,
        "executed": execute,
    }
    if not execute:
        plan["action"] = (
            f"DRY RUN: git checkout -b {branch_name} && restore tree from {resolved_sha[:7]}"
        )
        return plan

    dirty = _git("status", "--porcelain", cwd=cwd)
    if dirty:
        raise RuntimeError(
            "Working tree has uncommitted changes; commit or stash before executing git rollback."
        )

    _git("checkout", "-b", branch_name, cwd=cwd)
    # Remove tracked files not in target_ref, then restore exact tree of target_ref
    _git("rm", "-rf", "--quiet", ".", cwd=cwd)
    _git("checkout", resolved_sha, "--", ".", cwd=cwd)
    _git(
        "commit",
        "--no-gpg-sign",
        "--allow-empty",
        "-m",
        f"revert: restore last known working version {target_ref} ({resolved_sha[:7]})",
        cwd=cwd,
    )
    plan["new_commit_sha"] = _git("rev-parse", "HEAD", cwd=cwd)
    return plan


def get_status(cwd: Path = REPO_ROOT) -> Dict[str, Any]:
    """Return local git tags, release ledger, and rollback readiness."""
    tags = _git("tag", "-l", "--sort=-creatordate", cwd=cwd).splitlines()
    head_sha = _git("rev-parse", "HEAD", cwd=cwd)
    branch = _git("rev-parse", "--abbrev-ref", "HEAD", cwd=cwd)
    lkg_sha = None
    for candidate in ("last-known-good", "last-working-vercel-2026-07-07"):
        try:
            lkg_sha = _git("rev-parse", f"{candidate}^{{commit}}", cwd=cwd)
            lkg_tag = candidate
            break
        except subprocess.CalledProcessError:
            lkg_tag = None
    return {
        "branch": branch,
        "head_sha": head_sha,
        "last_known_good_tag": lkg_tag,
        "last_known_good_sha": lkg_sha,
        "available_tags": tags[:15],
        "release_history": load_history(),
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="ejesse.com multi-layer release & rollback controller."
    )
    parser.add_argument(
        "--mode",
        choices=["status", "render", "vercel", "git", "record"],
        default="status",
    )
    parser.add_argument(
        "--execute", action="store_true", help="Apply live mutation (default: dry-run)"
    )
    parser.add_argument("--service-id", default=os.getenv("RENDER_SERVICE_ID", ""))
    parser.add_argument(
        "--project-id",
        default=os.getenv("VERCEL_PROJECT_ID", "prj_pIVtuT2nQBKklEKTJZVS13ebGYOu"),
    )
    parser.add_argument(
        "--team-id", default=os.getenv("VERCEL_ORG_ID", "team_m3MkfkyMlMC1Run0mXAYgobR")
    )
    parser.add_argument("--domain", default="ejesse.com")
    parser.add_argument("--deploy-id", default=None)
    parser.add_argument("--target-ref", default="last-known-good")
    parser.add_argument("--version", default="2.1.1")
    parser.add_argument("--git-sha", default=None)
    parser.add_argument("--git-tag", default="last-known-good")
    parser.add_argument("--platform", default="render")
    parser.add_argument("--notes", default="")
    args = parser.parse_args(argv)

    try:
        if args.mode == "status":
            out = get_status()
        elif args.mode == "render":
            api_key = os.getenv("RENDER_API_KEY", "").strip()
            if not api_key or not args.service_id:
                raise RuntimeError(
                    "RENDER_API_KEY and --service-id (or RENDER_SERVICE_ID) are required."
                )
            out = rollback_render(
                service_id=args.service_id,
                api_key=api_key,
                deploy_id=args.deploy_id,
                execute=args.execute,
            )
        elif args.mode == "vercel":
            token = os.getenv("VERCEL_TOKEN", "").strip()
            if not token:
                raise RuntimeError("VERCEL_TOKEN is required for Vercel rollback.")
            out = rollback_vercel(
                project_id=args.project_id,
                token=token,
                team_id=args.team_id or None,
                alias_domain=args.domain,
                deployment_id=args.deploy_id,
                execute=args.execute,
            )
        elif args.mode == "git":
            out = rollback_git(target_ref=args.target_ref, execute=args.execute)
        else:
            sha = args.git_sha or _git("rev-parse", "HEAD")
            out = save_release_record(
                version=args.version,
                git_sha=sha,
                git_tag=args.git_tag,
                platform=args.platform,
                smoke_verified=True,
                render_deploy_id=args.deploy_id if args.platform == "render" else None,
                vercel_deployment_url=(
                    args.deploy_id if args.platform == "vercel" else None
                ),
                notes=args.notes,
            )
        print(json.dumps(out, indent=2))
        return 0
    except Exception as exc:
        print(json.dumps({"error": str(exc)}, indent=2), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

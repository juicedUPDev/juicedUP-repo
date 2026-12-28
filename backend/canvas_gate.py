"""Canvas render safety gate v1: pure checks, no rendering, no posting.

Canvas build step 3 of docs/CANVAS_ENGINE.md (gate built ahead of the
renderer). Runs claims, rights, and brand checks over a validated scene
spec and returns a structured hold / ready-for-human-review verdict.

Zero-trust, same as proposal drafts: a passing gate never publishes.
``publishable`` is always False, human approval is always required, and
even an approved decision only marks ``approved_to_publish`` --
``outbound_sent`` stays False because no publish adapter exists.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Mapping, Optional

from backend.canvas_scene import validate_scene

# Minimum safe-zone insets (%) so copy clears platform UI chrome.
MIN_SAFE_ZONES = {"top_pct": 8, "bottom_pct": 12, "side_pct": 4}

# Copy may only point at ejesse.com; any other host is a brand hold.
ALLOWED_LINK_HOSTS = ("ejesse.com", "www.ejesse.com")
_URL_RE = re.compile(
    r"(?:https?://)?([a-z0-9-]+(?:\.[a-z0-9-]+)*\.[a-z]{2,})", re.IGNORECASE
)

# Claims that can never clear on copy alone, whatever the source says.
_BANNED_CLAIM_PHRASES = (
    "guaranteed",
    "risk-free",
    "risk free",
    "get rich",
    "passive income",
)


def _hold(holds: List[Dict[str, str]], check: str, code: str, message: str) -> None:
    holds.append({"check": check, "code": code, "message": message})


def evaluate_gate(
    spec: Any,
    claim_sources: Optional[Mapping[str, str]] = None,
) -> Dict[str, Any]:
    """Run claims/rights/brand checks over one scene spec.

    ``claim_sources`` maps each claim string to a verifiable source
    (a shipped PR, a production page). A claim with no source holds
    the render; the gate never invents or infers a source.

    Returns ``{"status": "held"|"ready_for_human_review", "holds": [...],
    "checks": {...}, "spec_hash": str|None, "publishable": False,
    "human_approval_required": True, "approved_to_publish": False,
    "outbound_sent": False}``.
    """
    holds: List[Dict[str, str]] = []
    verdict = validate_scene(spec)
    if not verdict["valid"]:
        for error in verdict["errors"]:
            _hold(
                holds,
                "scene",
                error["code"],
                f"{error['field']}: {error['message']}",
            )
        return _result(holds, None)

    scene = verdict["scene"]
    _check_claims(scene, claim_sources or {}, holds)
    _check_rights(scene, holds)
    _check_brand(scene, holds)
    return _result(holds, verdict["spec_hash"])


def _result(holds: List[Dict[str, str]], spec_hash: Any) -> Dict[str, Any]:
    checks = {
        name: not any(hold["check"] == name for hold in holds)
        for name in ("scene", "claims", "rights", "brand")
    }
    return {
        "status": "held" if holds else "ready_for_human_review",
        "holds": holds,
        "checks": checks,
        "spec_hash": spec_hash,
        "publishable": False,
        "human_approval_required": True,
        "approved_to_publish": False,
        "outbound_sent": False,
    }


def _check_claims(
    scene: Dict[str, Any],
    claim_sources: Mapping[str, str],
    holds: List[Dict[str, str]],
) -> None:
    for claim in scene["claims"]:
        lowered = claim.lower()
        for phrase in _BANNED_CLAIM_PHRASES:
            if phrase in lowered:
                _hold(
                    holds,
                    "claims",
                    "banned_claim",
                    f"claim {claim!r} contains banned phrase {phrase!r}",
                )
        source = claim_sources.get(claim)
        if not isinstance(source, str) or not source.strip():
            _hold(
                holds,
                "claims",
                "claim_unverified",
                f"claim {claim!r} has no verifiable source",
            )


def _check_rights(scene: Dict[str, Any], holds: List[Dict[str, str]]) -> None:
    rights = scene["rights"]
    if scene["board"] not in rights["assets"]:
        _hold(
            holds,
            "rights",
            "board_not_in_rights",
            f"board {scene['board']!r} is not listed in rights.assets",
        )
    # Human-only flag: the gate reads it, never flips it. Unchecked
    # rights quarantine the render, exactly as a quarantined lead.
    if rights["license_checked"] is not True:
        _hold(
            holds,
            "rights",
            "license_unchecked",
            "rights.license_checked is false; human review required",
        )


def _check_brand(scene: Dict[str, Any], holds: List[Dict[str, str]]) -> None:
    zones = scene["safe_zones"]
    for name, minimum in MIN_SAFE_ZONES.items():
        if float(zones[name]) < minimum:
            _hold(
                holds,
                "brand",
                "safe_zone_too_small",
                f"safe_zones.{name} must be >= {minimum} to clear platform UI",
            )
    for segment in scene["copy"]:
        text = segment["text"]
        for host in _URL_RE.findall(text):
            if host.lower() not in ALLOWED_LINK_HOSTS:
                _hold(
                    holds,
                    "brand",
                    "unapproved_link",
                    f"copy links to unapproved host {host!r}",
                )
        letters = [char for char in text if char.isalpha()]
        if len(letters) >= 12 and all(char.isupper() for char in letters):
            _hold(
                holds,
                "brand",
                "shouting_copy",
                "copy segment is all-caps; brand voice is sentence case",
            )


def apply_human_decision(
    gate_result: Mapping[str, Any], decision: str, note: str = ""
) -> Dict[str, Any]:
    """Record a human decision on a gate result. Never posts anything.

    ``approve`` requires ``ready_for_human_review`` and only marks
    ``approved_to_publish``; publishing stays manual and
    ``outbound_sent`` stays False. ``reject`` keeps the hold.
    """
    if decision not in ("approve", "reject"):
        raise ValueError("decision must be 'approve' or 'reject'")
    if decision == "approve" and gate_result.get("status") != (
        "ready_for_human_review"
    ):
        raise ValueError("cannot approve a held render; clear holds first")
    result = dict(gate_result)
    result["human_decision"] = decision
    result["human_note"] = note
    result["approved_to_publish"] = decision == "approve"
    result["publishable"] = False
    result["outbound_sent"] = False
    return result

"""HMAC proof verification for HustleHack card progress.

Proof-of-progress layer only: an issuer that knows the shared secret
(a future Masterlist/XP sync job, not wired yet) signs a canonical
message binding the contact email, the exact card ids, and the claimed
count. Intake verifies the signature and only then marks progress
``verified``. Without ``CARD_PROGRESS_PROOF_SECRET`` configured, or
without a valid signature, progress stays self-reported -- fail
closed, never verified by default.

Scoring is unchanged either way: verified and self-reported progress
earn the same capped points (see backend/lead_scoring.py). The flag
is a trust label for follow-up, not a points multiplier.
"""

from __future__ import annotations

import hashlib
import hmac
import os
from typing import Any, Dict, Iterable, Optional

try:
    from backend.lead_scoring import validate_card_ids
except ImportError:  # pragma: no cover - flat backend/ import layout
    from lead_scoring import validate_card_ids  # type: ignore[no-redef]

PROOF_SECRET_ENV = "CARD_PROGRESS_PROOF_SECRET"
PROOF_VERSION = "v1"


def canonical_proof_message(
    contact_email: Optional[str],
    card_ids: Iterable[str],
    cards_implemented: int,
) -> str:
    """Exact string an issuer signs; any change invalidates the proof."""
    ids = validate_card_ids(list(card_ids))
    email = (contact_email or "").strip().lower()
    return "\n".join(
        [
            f"card-progress-proof-{PROOF_VERSION}",
            email,
            ",".join(ids),
            str(int(cards_implemented or 0)),
        ]
    )


def sign_card_progress_proof(
    contact_email: Optional[str],
    card_ids: Iterable[str],
    cards_implemented: int,
    secret: str,
) -> str:
    """Issuer-side helper (future Masterlist/XP sync); returns v1.<hex>."""
    message = canonical_proof_message(contact_email, card_ids, cards_implemented)
    digest = hmac.new(
        secret.encode("utf-8"), message.encode("utf-8"), hashlib.sha256
    ).hexdigest()
    return f"{PROOF_VERSION}.{digest}"


def verify_card_progress_proof(
    contact_email: Optional[str],
    card_ids: Iterable[str],
    cards_implemented: int,
    proof: Optional[str],
    secret: Optional[str] = None,
) -> Dict[str, Any]:
    """Verify a presented proof; fail closed to unverified.

    Statuses: ``verified``, ``missing_proof``, ``invalid_proof``, or
    ``not_configured`` (secret unset -- nothing can verify).
    """
    configured = (
        secret if secret is not None else os.getenv(PROOF_SECRET_ENV) or ""
    ).strip()
    if not configured:
        return {"verified": False, "status": "not_configured"}
    presented = (proof or "").strip()
    if not presented:
        return {"verified": False, "status": "missing_proof"}
    try:
        expected = sign_card_progress_proof(
            contact_email, card_ids, cards_implemented, configured
        )
    except ValueError:
        return {"verified": False, "status": "invalid_proof"}
    # Accept the bare hex digest as well as the versioned form.
    candidates = {expected, expected.split(".", 1)[1]}
    if any(hmac.compare_digest(presented, candidate) for candidate in candidates):
        return {"verified": True, "status": "verified"}
    return {"verified": False, "status": "invalid_proof"}

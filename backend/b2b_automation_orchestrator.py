"""Unified B2B Lead Scoring & 6-Pillar Cross-Surface Automation Orchestrator.

Bridges:
1. Live `backend/lead_scoring.py` (`Fit + Intent + Velocity - Risk`, `>=100 pts`
   -> `/consult` + `b2b-escalation`, `60-99 pts` -> `morning-priority`,
   `<60 pts` -> `/hustlehack/resources`, `>=4.50x` / `45000_bps` proposal gate).
2. JuiceBot2 Revenue Router (`03.PROMPT-SYS-139` / `ejesse-deal-underwriter`):
   100-point rubric (`org_scale` 0-25, `regulatory_urgency` 0-30,
   `review_volume` 0-25, `stack_authority` 0-20) with `UNVERIFIED_TELEMETRY`
   honesty and `WIP <= 3` capacity circuit breaker (`WAITLIST_NEXT_SPRINT`).
3. HustleHack Loadout `LD-01` Deal Underwriting (`HH009 >= 3` comps,
   `HH024 >= 3500_bps` net margin, `HH104 >= 30000_bps` reward-to-risk).
4. Zero-Trust `DRAFT_ONLY` staging across all 6 ecosystem pillars from
   `B2B Lead Scoring Automation-2026-12-23-141733.pdf` (`@Gmail`, `@Google Docs`,
   `AppSheet`, `@Google Tasks`, `@Airtable`, `@Linear`, `@Canva`), enforcing
   ZEMT-1 redaction and `approval_required_for_outbound = True` (`TIER_1_HITL`).
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Sequence

try:
    from backend.aipt_paradigm_architect import (
        DEFAULT_SYNERGY_GATE_BPS,
        audit_aipt_architecture,
        multiplier_to_bps,
        sanitize_sheet_cell,
        sanitize_untrusted_xml_payload,
    )
    from backend.lead_scoring import (
        ENTERPRISE_THRESHOLD,
        MULTIPLIER_GATE,
        WARM_THRESHOLD,
        LeadSignals,
        score_lead,
    )
except ImportError:
    from aipt_paradigm_architect import (  # type: ignore[no-redef]
        DEFAULT_SYNERGY_GATE_BPS,
        audit_aipt_architecture,
        multiplier_to_bps,
        sanitize_sheet_cell,
        sanitize_untrusted_xml_payload,
    )
    from lead_scoring import (  # type: ignore[no-redef]
        ENTERPRISE_THRESHOLD,
        MULTIPLIER_GATE,
        WARM_THRESHOLD,
        LeadSignals,
        score_lead,
    )

MAX_ACTIVE_WIP_SLOTS = 3
LD01_MIN_COMPS = 3
LD01_MIN_MARGIN_BPS = 3_500  # 35.00%
LD01_MIN_RR_BPS = 30_000  # 3.00x (1:3 Risk:Reward)

# Canonical HustleHack Synergy Stack Multipliers in integer basis points (_bps)
CANONICAL_SYNERGY_STACKS_BPS: Dict[str, Dict[str, Any]] = {
    "LDT-HH-401": {
        "cards": ["HH005", "HH009", "HH012"],
        "multiplier_bps": 82_400,  # 8.24x
        "label": "B2B Escalation Power Combo (Commerce x Expansion x Tech)",
    },
    "LD-01": {
        "cards": ["HH009", "HH024", "HH104"],
        "multiplier_bps": 46_500,  # 4.65x
        "label": "Sourcing & Deal Underwriting Gatekeeper",
    },
    "APEX-JUICE": {
        "cards": ["HH001", "HH080", "HH126"],
        "multiplier_bps": 112_500,  # 11.25x
        "label": "Juice Mode Institutional Leverage (Requires HH050)",
    },
    "STARTER-3": {
        "cards": ["HH002", "HH003", "HH004"],
        "multiplier_bps": 30_000,  # 3.00x (below 45000_bps gate)
        "label": "Period 1 Foundation Triage",
    },
}

_ZEMT1_PATTERNS = (
    re.compile(r"\bsk-[A-Za-z0-9_\-]{12,}\b"),
    re.compile(r"\bBearer\s+[A-Za-z0-9\-._~+/]+=*\b", re.IGNORECASE),
    re.compile(r"\$\s*\d+(?:\.\d+)?\s*/\s*(?:gal|yd3|hr|ton|sqft)\b", re.IGNORECASE),
)


def scrub_zemt1_text(text: str) -> tuple[str, bool]:
    """Redact ZEMT-1 secrets and raw supplier unit rates into `[ZEMT-1-REDACTED]`."""
    cleaned = str(text or "")
    redacted = False
    for pat in _ZEMT1_PATTERNS:
        if pat.search(cleaned):
            cleaned = pat.sub("[ZEMT-1-REDACTED]", cleaned)
            redacted = True
    return cleaned, redacted


@dataclass(frozen=True)
class DualFunnelSignals:
    """Observable firmographic signals for `03.PROMPT-SYS-139` (`JuiceBot2_RevenueRouter`)."""

    org_staff: Optional[int] = None
    regulatory_mandate: bool = False
    monthly_reviews: Optional[int] = None
    enterprise_stack: bool = False


def score_vertex_dual_funnel(
    signals: DualFunnelSignals,
    *,
    active_wip_count: int = 1,
) -> Dict[str, Any]:
    """Compute `03.PROMPT-SYS-139` 0-100 rubric with `UNVERIFIED_TELEMETRY` guard."""
    if signals.org_staff is None:
        org_pts = 5
    elif signals.org_staff >= 100:
        org_pts = 25
    elif signals.org_staff >= 25:
        org_pts = 12
    else:
        org_pts = 5

    reg_pts = 30 if signals.regulatory_mandate else 15

    if signals.monthly_reviews is None:
        vol_pts = 5
        annual_hours_saved: Any = "UNVERIFIED_TELEMETRY"
    else:
        rev = max(0, int(signals.monthly_reviews))
        vol_pts = 25 if rev >= 40 else 12 if rev >= 10 else 5
        # Conservative 1.5h reclaimed per governed monthly workflow review
        annual_hours_saved = int(round(rev * 12 * 1.5))

    stack_pts = 20 if signals.enterprise_stack else 10
    total = org_pts + reg_pts + vol_pts + stack_pts
    route_target = "juicedUP" if total >= 75 else "HustleHack"
    capacity_status = (
        "WAITLIST_NEXT_SPRINT"
        if int(active_wip_count) >= MAX_ACTIVE_WIP_SLOTS
        else "CAPACITY_AVAILABLE"
    )

    return {
        "agent_id": "X-Funnel-139.VertexLeadRouter",
        "registry_id": "03.PROMPT-SYS-139",
        "routing_score": total,
        "rubric_breakdown": {
            "org_scale": org_pts,
            "regulatory_urgency": reg_pts,
            "review_volume": vol_pts,
            "stack_authority": stack_pts,
        },
        "route_target": route_target,
        "booking_endpoint": (
            "/consult" if route_target == "juicedUP" else "/hustlehack/resources"
        ),
        "estimated_annual_hours_saved": annual_hours_saved,
        "active_wip_count": int(active_wip_count),
        "max_wip_cap": MAX_ACTIVE_WIP_SLOTS,
        "capacity_status": capacity_status,
        "hitl_required": route_target == "juicedUP"
        or capacity_status == "WAITLIST_NEXT_SPRINT",
    }


def underwrite_ld01_deal(
    *,
    buy_price_cents: int,
    expected_sale_cents: int,
    fees_cents: int,
    comps_count: int,
    max_loss_cents: int,
) -> Dict[str, Any]:
    """Evaluate HustleHack Loadout `LD-01` (`HH009`, `HH024`, `HH104`) in integer cents & `_bps`."""
    if (
        expected_sale_cents <= 0
        or buy_price_cents < 0
        or fees_cents < 0
        or max_loss_cents <= 0
    ):
        raise ValueError("Deal amounts must be positive integer cents (fees/buy >= 0).")

    net_profit_cents = int(expected_sale_cents) - int(buy_price_cents) - int(fees_cents)
    net_margin_bps = int(
        round((net_profit_cents / float(expected_sale_cents)) * 10_000)
    )
    rr_bps = int(round((max(0, net_profit_cents) / float(max_loss_cents)) * 10_000))

    hh009_pass = int(comps_count) >= LD01_MIN_COMPS
    hh024_pass = net_margin_bps >= LD01_MIN_MARGIN_BPS
    hh104_pass = rr_bps >= LD01_MIN_RR_BPS
    all_pass = hh009_pass and hh024_pass and hh104_pass

    return {
        "loadout_id": "LD-01",
        "verdict": "APPROVED_FOR_LOG" if all_pass else "REJECTED_LD01_GATE",
        "net_profit_cents": net_profit_cents,
        "net_margin_bps": net_margin_bps,
        "min_margin_bps": LD01_MIN_MARGIN_BPS,
        "risk_reward_bps": rr_bps,
        "min_risk_reward_bps": LD01_MIN_RR_BPS,
        "comps_count": int(comps_count),
        "min_comps": LD01_MIN_COMPS,
        "gates": {
            "HH009_comps": hh009_pass,
            "HH024_margin": hh024_pass,
            "HH104_risk_reward": hh104_pass,
        },
        "tier_1_hitl_required": True,
    }


def orchestrate_b2b_lead_automation(
    lead_signals: LeadSignals,
    *,
    dual_funnel_signals: Optional[DualFunnelSignals] = None,
    stack_preset_id: str = "LDT-HH-401",
    active_wip_count: int = 1,
    aipt_elements: Optional[Sequence[str]] = None,
    hh050_cleared: bool = True,
    tier_1_hitl: bool = True,
) -> Dict[str, Any]:
    """Run full end-to-end B2B Lead Scoring, AIPT 17-Element Audit, and 6-Pillar Draft Staging."""
    scrubbed_query, q_redacted = scrub_zemt1_text(lead_signals.query)
    scrubbed_ctx, c_redacted = scrub_zemt1_text(lead_signals.context)
    zemt1_redacted = q_redacted or c_redacted

    clean_signals = LeadSignals(
        query=scrubbed_query,
        topic=lead_signals.topic,
        context=scrubbed_ctx,
        contact_email=lead_signals.contact_email,
        organization=lead_signals.organization,
        source_prompt_id=lead_signals.source_prompt_id,
        role=lead_signals.role,
        company_size=lead_signals.company_size,
        timeline=lead_signals.timeline,
        source_channel=lead_signals.source_channel,
        signals_24h=lead_signals.signals_24h,
        estimated_value_usd=lead_signals.estimated_value_usd,
        estimated_delivery_cost_usd=lead_signals.estimated_delivery_cost_usd,
    )

    primary_score = score_lead(clean_signals)
    vertex_router = score_vertex_dual_funnel(
        dual_funnel_signals or DualFunnelSignals(),
        active_wip_count=active_wip_count,
    )

    chosen_elements = list(
        aipt_elements
        or [
            "PR",
            "EM",
            "LG",
            "FC",
            "VX",
            "RG",
            "GR",
            "SM",
            "FW",
            "AG",
            "RT",
            "MA",
            "IN",
            "TH",
        ]
    )
    aipt_audit = audit_aipt_architecture(
        chosen_elements,
        architecture_payload=f"{scrubbed_query} | {scrubbed_ctx}",
        hh050_cleared=hh050_cleared,
        tier_1_hitl=tier_1_hitl,
    )

    preset = CANONICAL_SYNERGY_STACKS_BPS.get(
        stack_preset_id,
        CANONICAL_SYNERGY_STACKS_BPS["STARTER-3"],
    )
    value_mult = primary_score.get("value_multiplier")
    value_mult_bps = multiplier_to_bps(value_mult) if value_mult is not None else 0
    stack_synergy_bps = int(preset["multiplier_bps"])
    effective_multiplier_bps = (
        max(value_mult_bps, stack_synergy_bps) if value_mult_bps > 0 else value_mult_bps
    )

    # Canon: >=100 pts AND >=4.50x (45,000 bps) value multiplier AND AIPT not GA-01 BLOCKED
    enterprise_qualified = int(primary_score["priority_score"]) >= ENTERPRISE_THRESHOLD
    multiplier_cleared = (
        value_mult_bps >= DEFAULT_SYNERGY_GATE_BPS if value_mult is not None else False
    )
    proposal_draft_allowed = (
        enterprise_qualified
        and multiplier_cleared
        and not aipt_audit["ga01_blocked"]
        and vertex_router["capacity_status"] == "CAPACITY_AVAILABLE"
    )

    lead_hash = hashlib.sha256(
        f"{clean_signals.organization}|{clean_signals.contact_email}|{scrubbed_query}".encode(
            "utf-8"
        )
    ).hexdigest()[:10]
    lead_record_id = f"lead_{lead_hash}"
    now_iso = datetime.now(timezone.utc).isoformat()

    org_safe = sanitize_sheet_cell(clean_signals.organization or "Unspecified Org")
    role_safe = sanitize_sheet_cell(clean_signals.role or "Practitioner")

    # Stage strictly DRAFT_ONLY payloads across Workspace & External tools
    staged_actions: Dict[str, Any] = {
        "neon_postgres_store": {
            "record_id": lead_record_id,
            "mode": "postgres_staged",
            "priority_score": primary_score["priority_score"],
            "escalation_queue": primary_score["escalation_queue"],
            "created_at": now_iso,
        },
        "gmail_draft": {
            "execution_mode": "DRAFT_ONLY",
            "to": clean_signals.contact_email or "UNPROVIDED_CONTACT",
            "from_alias": "jesse@ejesse.com",
            "subject": (
                f"[DRAFT · HITL REVIEW] ejesse.com Architecture Triage — {org_safe}"
                if enterprise_qualified
                else f"[DRAFT · HITL REVIEW] HustleHack Quick-Win Resources — {org_safe}"
            ),
            "ai_disclosure_displayed": True,
            "approval_required_for_outbound": True,
        },
        "google_docs_proposal": {
            "execution_mode": (
                "DRAFT_ONLY" if proposal_draft_allowed else "BLOCKED_BY_GATE"
            ),
            "allowed": proposal_draft_allowed,
            "required_multiplier_bps": DEFAULT_SYNERGY_GATE_BPS,
            "observed_value_multiplier_bps": value_mult_bps,
            "target_folder": "01_Ecosystem_Core / Staged_Proposals",
            "pricing_disclaimer": "DRAFT_ONLY starting estimate subject to TIER_1_HITL operator sign-off.",
        },
        "appsheet_ops_row": {
            "table": "Engagements",
            "record_id": f"ENG-{lead_hash[:6].upper()}",
            "assigned_owner_fk": "TM-001",
            "linked_prompt_fk": clean_signals.source_prompt_id or "PRM-001",
            "organization_cell": org_safe,
            "role_cell": role_safe,
            "status": (
                "Audit & Canon Lock" if enterprise_qualified else "Discovery Triage"
            ),
            "score": primary_score["priority_score"],
        },
        "google_tasks_item": {
            "execution_mode": "DRAFT_ONLY",
            "list_name": (
                "B2B Escalation Queue (<=4h SLA)"
                if enterprise_qualified
                else "Morning Priority · 24h Quick Wins"
            ),
            "title": f"Triage {org_safe} ({primary_score['priority_score']} pts · {primary_score['route_band']})",
        },
        "external_multi_tool_ops": {
            "airtable_pipeline": {
                "execution_mode": "DRAFT_ONLY",
                "queue": primary_score["escalation_queue"],
                "lead_score": primary_score["priority_score"],
                "effective_multiplier_bps": effective_multiplier_bps,
            },
            "linear_issue": {
                "execution_mode": (
                    "DRAFT_ONLY" if enterprise_qualified else "SKIPPED_BELOW_100"
                ),
                "project_key": "P-JUI-3",
                "title": f"[B2B-{lead_hash[:6]}] Architecture Intake: {org_safe}",
            },
            "canva_pitch_deck": {
                "execution_mode": "DRAFT_ONLY",
                "pre_stage_canva_deck": int(primary_score["priority_score"])
                >= WARM_THRESHOLD,
            },
        },
    }

    return {
        "lead_id": lead_record_id,
        "generated_at": now_iso,
        "ai_disclosure_displayed": True,
        "zemt1_redacted": zemt1_redacted,
        "approval_required_for_outbound": True,
        "human_handoff_triggered": enterprise_qualified
        or aipt_audit["ga01_blocked"]
        or zemt1_redacted,
        "primary_lead_scoring": primary_score,
        "vertex_dual_funnel": vertex_router,
        "stack_synergy": {
            "preset_id": stack_preset_id,
            "cards": preset["cards"],
            "stack_synergy_bps": stack_synergy_bps,
            "value_multiplier_bps": value_mult_bps,
            "synergy_gate_bps": DEFAULT_SYNERGY_GATE_BPS,
            "proposal_draft_allowed": proposal_draft_allowed,
        },
        "aipt_paradigm_audit": {
            "directive_id": aipt_audit["directive_id"],
            "registry_id": aipt_audit["registry_id"],
            "verdict": aipt_audit["verdict"],
            "ga01_blocked": aipt_audit["ga01_blocked"],
            "computed_synergy_bps": aipt_audit["computed_synergy_bps"],
            "trinity_mosaic": aipt_audit["trinity_mosaic"],
            "plan_sha256": aipt_audit["skill_stack_plan"]["plan_sha256"],
            "recursion_budget": aipt_audit["skill_stack_plan"]["recursion_budget"],
            "quarantined_brief_preview": sanitize_untrusted_xml_payload(scrubbed_query)[
                :180
            ],
        },
        "staged_actions": staged_actions,
    }

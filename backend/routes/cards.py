"""HustleHack 138-Card Database & Stack Engine API routes.

Loads the SHA-256-verified canonical manifest synced from the Google Sheet
`Periodic Table of Hustle - 138-Card Master Sheet` and exposes:
  - Search & multi-facet filtering (`GET /api/cards`)
  - Telemetry & aggregations (`GET /api/cards/stats`)
  - Sync state inspection (`GET /api/cards/sync/status`)
  - Live automated re-sync from Google Sheets (`POST /api/cards/sync`)
  - Stack Engine synergy multiplier calculator (`POST /api/cards/loadout/calculate`)
  - Preset loadouts (`GET /api/cards/presets`)
  - Individual card inspection with synergy pairings (`GET /api/cards/{card_id}`)
"""

from __future__ import annotations

import hmac
import json
import logging
import os
import sys
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Query, Request, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

logger = logging.getLogger("ejesse.cards")
router = APIRouter(prefix="/api/cards", tags=["hustlehack-cards"])

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = BACKEND_DIR.parent
DATA_DIR = BACKEND_DIR / "data"
MANIFEST_PATH = DATA_DIR / "hustlehack_cards_manifest.json"
SYNC_STATE_PATH = DATA_DIR / "hustlehack_sync_state.json"

_PUBLIC_CACHE = "public, max-age=60, s-maxage=3600, stale-while-revalidate=86400"

PRESET_LOADOUTS: List[Dict[str, Any]] = [
    {
        "id": "arbitrage-sprint",
        "name": "Arbitrage Sprint",
        "description": "High-velocity inventory flipping and market inefficiency capture.",
        "card_ids": ["HH005", "HH006", "HH013", "HH027", "HH101"],
    },
    {
        "id": "burnout-shield",
        "name": "Burnout Shield",
        "description": "Sustainable ambition, deep sleep, and emotional discipline stack.",
        "card_ids": ["HH007", "HH023", "HH040", "HH065", "HH080"],
    },
    {
        "id": "juice-mode",
        "name": "Juice Mode (Apex)",
        "description": "Capstone + Secret Juice Edition + Legendary institutional leverage.",
        "card_ids": ["HH001", "HH080", "HH132", "HH136", "HH138"],
    },
]


class LoadoutRequest(BaseModel):
    """Request payload for Stack Engine synergy calculation."""

    card_ids: List[str] = Field(
        ...,
        min_length=1,
        max_length=5,
        description="Between 1 and 5 HustleHack card IDs (e.g. ['HH001', 'HH005', 'HH080']).",
    )


@lru_cache(maxsize=1)
def _load_manifest() -> Dict[str, Any]:
    if not MANIFEST_PATH.exists():
        return {
            "schema_version": "unavailable",
            "title": "HustleHack 138-Card Database",
            "spreadsheet_id": "",
            "spreadsheet_url": "",
            "synced_at": "",
            "sheet_digest_sha256": "",
            "bundle_sha256": "",
            "total_cards": 0,
            "aggregations": {
                "blocks": {},
                "rarities": {},
                "series": {},
                "periods": {},
                "categories": {},
            },
            "cards": [],
        }
    return json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def _load_sync_state() -> Dict[str, Any]:
    if not SYNC_STATE_PATH.exists():
        return {}
    return json.loads(SYNC_STATE_PATH.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def _card_index() -> Dict[str, Dict[str, Any]]:
    manifest = _load_manifest()
    return {
        c["card_id"].upper(): c for c in manifest.get("cards", []) if "card_id" in c
    }


@lru_cache(maxsize=1)
def _card_search_rows() -> tuple:
    """Precomputed lowercase filter/search fields, rebuilt after a sync."""
    rows = []
    for card in _load_manifest().get("cards", []):
        # Newline separator keeps per-field substring semantics for q.
        haystack = "\n".join(
            str(card.get(field, ""))
            for field in (
                "card_id",
                "card_name",
                "unified_index",
                "elemental_symbol",
                "mission",
                "quick_win",
                "category",
                "series_label",
            )
        ).lower()
        rows.append(
            (
                card,
                card.get("block", "").lower(),
                card.get("rarity_tier", "").upper(),
                str(card.get("series", "")),
                card.get("category", "").lower(),
                haystack,
            )
        )
    return tuple(rows)


def clear_card_caches() -> None:
    """Clear LRU caches after a live sync updates the JSON manifest."""
    _load_manifest.cache_clear()
    _load_sync_state.cache_clear()
    _card_index.cache_clear()
    _card_search_rows.cache_clear()
    _recommended_pairings_cached.cache_clear()


def _tier_from_multiplier(multiplier: float) -> str:
    if multiplier >= 5.0:
        return "Apex Juice Tier"
    if multiplier >= 3.5:
        return "Legendary Stack Tier"
    if multiplier >= 2.2:
        return "Rare Synergy Tier"
    return "Standard Tier"


def calculate_loadout_synergy(cards: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Calculate compounding Stack Engine synergy multiplier for 1-5 cards."""
    if not cards:
        return {
            "card_count": 0,
            "base_multiplier": 1.0,
            "block_diversity_bonus": 0.0,
            "series_harmony_bonus": 0.0,
            "compound_multiplier": 1.0,
            "tier": "Standard Tier",
            "blocks_covered": [],
            "cards": [],
        }

    # Geometric-style weighted average of rarity multipliers scaled by stack size
    rarity_sum = sum(float(c.get("rarity_multiplier", 1.0)) for c in cards)
    base_multiplier = round(
        1.0 + (rarity_sum / max(len(cards), 1) - 0.5) * (0.45 + 0.25 * len(cards)), 2
    )

    blocks = sorted({c.get("block", "") for c in cards if c.get("block")})
    series_list = [c.get("series", "") for c in cards if c.get("series")]

    # Cross-block diversity rewards balanced stacks (s + d + p + f)
    block_diversity_bonus = round(max(0, len(blocks) - 1) * 0.45, 2)
    # Series harmony rewards pairing cards from the same operational series
    repeated_series = len(series_list) - len(set(series_list))
    series_harmony_bonus = round(repeated_series * 0.25, 2)
    # Secret Juice / Capstone apex bonus
    apex_bonus = round(
        sum(
            0.35
            for c in cards
            if c.get("rarity_tier") in {"CAPSTONE", "LEGENDARY", "SECRET JUICE EDITION"}
        ),
        2,
    )

    compound = round(
        base_multiplier + block_diversity_bonus + series_harmony_bonus + apex_bonus, 2
    )

    return {
        "card_count": len(cards),
        "base_multiplier": base_multiplier,
        "block_diversity_bonus": block_diversity_bonus,
        "series_harmony_bonus": series_harmony_bonus,
        "apex_bonus": apex_bonus,
        "compound_multiplier": compound,
        "tier": _tier_from_multiplier(compound),
        "blocks_covered": blocks,
        "cards": [
            {
                "card_id": c["card_id"],
                "card_name": c["card_name"],
                "block": c["block"],
                "rarity_tier": c["rarity_tier"],
                "rarity_multiplier": c["rarity_multiplier"],
                "elemental_symbol": c["elemental_symbol"],
            }
            for c in cards
        ],
    }


_BLOCK_KEYWORD_BOOSTS = (
    ("d", 4, ("prompt", "api", "fastapi", "agent", "auto", "system", "code", "tech")),
    (
        "p",
        4,
        (
            "cost",
            "flip",
            "monetiz",
            "revenue",
            "ebay",
            "arbitrage",
            "market",
            "capital",
        ),
    ),
    (
        "d",
        3,
        (
            "cost",
            "flip",
            "monetiz",
            "revenue",
            "ebay",
            "arbitrage",
            "market",
            "capital",
        ),
    ),
    (
        "s",
        4,
        (
            "security",
            "governance",
            "burnout",
            "focus",
            "mindset",
            "discipline",
            "sleep",
        ),
    ),
    (
        "f",
        4,
        ("hustle", "card", "loadout", "juice", "scale", "enterprise", "institutional"),
    ),
)


def _compute_topic_block_boosts(combined: str) -> Dict[str, int]:
    boosts: Dict[str, int] = {}
    for block, pts, keywords in _BLOCK_KEYWORD_BOOSTS:
        if any(k in combined for k in keywords):
            boosts[block] = max(boosts.get(block, 0), pts)
    return boosts


def _score_consultation_card(
    card: Dict[str, Any],
    tokens: set,
    topic_block_boosts: Dict[str, int],
) -> int:
    haystack = " ".join(
        [
            card.get("card_id", ""),
            card.get("card_name", ""),
            card.get("series_label", ""),
            card.get("category", ""),
            card.get("mission", ""),
            card.get("quick_win", ""),
            card.get("success_metric", ""),
        ]
    ).lower()
    score = topic_block_boosts.get(card.get("block", ""), 0)
    score += 3 * sum(1 for tok in tokens if tok in haystack)
    rarity = card.get("rarity_tier")
    if rarity in {"CAPSTONE", "LEGENDARY", "SECRET JUICE EDITION"}:
        score += 2
    elif rarity == "RARE":
        score += 1
    return score


def _select_diverse_cards(scored: List[tuple], limit: int) -> List[Dict[str, Any]]:
    selected: List[Dict[str, Any]] = []
    used_blocks = set()
    for _, card in scored:
        if len(selected) >= limit:
            return selected
        if (
            len(selected) < limit - 1
            and card["block"] in used_blocks
            and len(used_blocks) < 3
        ):
            continue
        selected.append(card)
        used_blocks.add(card["block"])

    selected_ids = {c["card_id"] for c in selected}
    for _, card in scored:
        if len(selected) >= limit:
            break
        if card["card_id"] not in selected_ids:
            selected.append(card)
            selected_ids.add(card["card_id"])
    return selected


def recommend_cards_for_consultation(
    topic: str,
    query: str,
    limit: int = 3,
) -> Dict[str, Any]:
    """Match a consultation topic & query to top HustleHack cards + Stack Engine loadout."""
    all_cards = _load_manifest().get("cards", [])
    if not all_cards:
        return {"cards": [], "loadout": calculate_loadout_synergy([])}

    combined = f"{topic} {query}".lower()
    tokens = {
        tok
        for tok in combined.replace("-", " ").replace("/", " ").split()
        if len(tok) >= 3
    }
    topic_block_boosts = _compute_topic_block_boosts(combined)
    scored = [
        (_score_consultation_card(card, tokens, topic_block_boosts), card)
        for card in all_cards
    ]
    scored.sort(key=lambda item: (-item[0], item[1]["card_id"]))
    selected = _select_diverse_cards(scored, limit)

    loadout = calculate_loadout_synergy(selected)
    return {
        "cards": [
            {
                "card_id": c["card_id"],
                "card_name": c["card_name"],
                "block": c["block"],
                "block_label": c["block_label"],
                "rarity_tier": c["rarity_tier"],
                "rarity_multiplier": c["rarity_multiplier"],
                "elemental_symbol": c["elemental_symbol"],
                "quick_win": c["quick_win"],
                "mission": c["mission"],
            }
            for c in selected
        ],
        "loadout": {
            "card_ids": [c["card_id"] for c in selected],
            "compound_multiplier": loadout["compound_multiplier"],
            "tier": loadout["tier"],
            "blocks_covered": loadout["blocks_covered"],
            "cards_url": f"/cards?loadout={','.join(c['card_id'] for c in selected)}",
        },
    }


@lru_cache(maxsize=256)
def _recommended_pairings_cached(card_id: str, limit: int = 3) -> tuple:
    card = _card_index().get(card_id)
    if card is None:
        return ()
    return tuple(_recommended_pairings_uncached(card, limit))


def _recommended_pairings(card: Dict[str, Any], limit: int = 3) -> List[Dict[str, Any]]:
    return [dict(item) for item in _recommended_pairings_cached(card["card_id"], limit)]


def _recommended_pairings_uncached(
    card: Dict[str, Any], limit: int = 3
) -> List[Dict[str, Any]]:
    """Suggest complementary cards in the same series or complementary blocks."""
    all_cards = _load_manifest().get("cards", [])
    scored = []
    for candidate in all_cards:
        if candidate["card_id"] == card["card_id"]:
            continue
        score = 0
        if candidate.get("series") == card.get("series"):
            score += 3
        if candidate.get("block") != card.get("block"):
            score += 2
        if candidate.get("period") == card.get("period"):
            score += 1
        if candidate.get("rarity_tier") in {
            "CAPSTONE",
            "LEGENDARY",
            "SECRET JUICE EDITION",
        }:
            score += 1
        scored.append((score, candidate))
    scored.sort(key=lambda item: (-item[0], item[1]["card_id"]))
    return [
        {
            "card_id": c["card_id"],
            "card_name": c["card_name"],
            "block": c["block"],
            "series": c["series"],
            "rarity_tier": c["rarity_tier"],
            "elemental_symbol": c["elemental_symbol"],
        }
        for _, c in scored[:limit]
    ]


def _get_sync_api_key() -> str:
    return (
        os.getenv("SYNC_API_KEY")
        or os.getenv("CHAT_API_KEY")
        or os.getenv("API_KEY")
        or ""
    ).strip()


def _extract_sync_token(request: Request) -> str:
    header_key = request.headers.get("x-api-key", "").strip()
    if header_key:
        return header_key
    auth = request.headers.get("authorization", "").strip()
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return ""


def _is_sync_authorized(request: Request) -> bool:
    expected = _get_sync_api_key()
    provided = _extract_sync_token(request)
    return bool(expected and provided and hmac.compare_digest(provided, expected))


def _enforce_sync_auth(request: Request) -> None:
    expected = _get_sync_api_key()
    if not expected:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Live Google Sheets sync is disabled until SYNC_API_KEY or "
                "CHAT_API_KEY is configured."
            ),
        )
    if not _is_sync_authorized(request):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Valid Authorization Bearer token or X-API-Key header required.",
            headers={"WWW-Authenticate": "Bearer"},
        )


@router.get("/stats")
async def get_card_stats(request: Request):
    """Return live telemetry and facet aggregations for the 138-card database."""
    manifest = _load_manifest()
    sync_state = _load_sync_state()
    authed = _is_sync_authorized(request)
    return {
        "title": manifest.get("title"),
        "schema_version": manifest.get("schema_version"),
        "total_cards": manifest.get("total_cards", 0),
        "synced_at": manifest.get("synced_at") or sync_state.get("last_synced_at", ""),
        "sheet_digest_sha256": manifest.get("sheet_digest_sha256", ""),
        "bundle_sha256": manifest.get("bundle_sha256", ""),
        "spreadsheet_id": manifest.get("spreadsheet_id", "") if authed else "",
        "spreadsheet_url": manifest.get("spreadsheet_url", "") if authed else "",
        "aggregations": manifest.get("aggregations", {}),
    }


@router.get("/sync/status")
async def get_sync_status(request: Request):
    """Return the latest Google Sheets synchronization state."""
    state = dict(_load_sync_state())
    if not _is_sync_authorized(request):
        state["spreadsheet_id"] = ""
        state["spreadsheet_url"] = ""
    return state


@router.post("/sync")
async def trigger_sync(request: Request):
    """Trigger an authenticated live sync from the Google Sheet into backend/data/."""
    _enforce_sync_auth(request)
    scripts_dir = str(REPO_ROOT / "scripts")
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    try:
        import sync_hustlehack_cards  # type: ignore

        result = sync_hustlehack_cards.run_sync()
        clear_card_caches()
        return result
    except Exception as exc:
        logger.exception("Automated Google Sheets sync failed")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Automated Google Sheets sync failed upstream.",
        ) from exc


@router.get("/presets")
async def get_preset_loadouts():
    """Return curated Stack Engine loadout presets with pre-calculated synergy."""
    index = _card_index()
    enriched = []
    for preset in PRESET_LOADOUTS:
        resolved = [index[cid] for cid in preset["card_ids"] if cid in index]
        synergy = calculate_loadout_synergy(resolved)
        enriched.append(
            {
                **preset,
                "compound_multiplier": synergy["compound_multiplier"],
                "tier": synergy["tier"],
            }
        )
    return JSONResponse(
        content={"presets": enriched}, headers={"Cache-Control": _PUBLIC_CACHE}
    )


@router.post("/loadout/calculate")
async def calculate_loadout(payload: LoadoutRequest):
    """Calculate Stack Engine synergy multiplier for 1-5 selected card IDs."""
    index = _card_index()
    seen = set()
    selected: List[Dict[str, Any]] = []
    missing: List[str] = []

    for raw_id in payload.card_ids:
        cid = raw_id.strip().upper()
        if cid in seen:
            continue
        seen.add(cid)
        card = index.get(cid)
        if card is None:
            missing.append(cid)
        else:
            selected.append(card)

    if missing:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Unknown card ID(s): {', '.join(missing)}",
        )

    return calculate_loadout_synergy(selected)


@router.get("")
@router.get("/")
async def list_cards(
    q: Optional[str] = Query(
        default=None,
        description="Full-text search across ID, name, mission, quick win, symbol",
    ),
    block: Optional[str] = Query(
        default=None, description="Filter by periodic block (s, d, p, f)"
    ),
    rarity: Optional[str] = Query(
        default=None, description="Filter by rarity pool tier"
    ),
    series: Optional[str] = Query(
        default=None, description="Filter by series code (100-700)"
    ),
    period: Optional[int] = Query(
        default=None, ge=1, le=7, description="Filter by periodic table period"
    ),
    group: Optional[int] = Query(
        default=None, ge=1, le=18, description="Filter by periodic table group"
    ),
    category: Optional[str] = Query(default=None, description="Filter by category"),
    limit: int = Query(default=138, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
):
    """Search and filter the HustleHack 138-Card Database."""
    manifest = _load_manifest()
    block_lower = block.strip().lower() if block else ""
    rarity_upper = rarity.strip().upper() if rarity else ""
    series_str = series.strip() if series else ""
    category_lower = category.strip().lower() if category else ""
    needle = q.strip().lower() if q else ""

    cards = []
    for (
        card,
        row_block,
        row_rarity,
        row_series,
        row_category,
        haystack,
    ) in _card_search_rows():
        if block_lower and row_block != block_lower:
            continue
        if rarity_upper and row_rarity != rarity_upper:
            continue
        if series_str and row_series != series_str:
            continue
        if period is not None and card.get("period") != period:
            continue
        if group is not None and card.get("group") != group:
            continue
        if category_lower and category_lower not in row_category:
            continue
        if needle and needle not in haystack:
            continue
        cards.append(card)

    total = len(cards)
    sliced = cards[offset : offset + limit]
    # JSONResponse bypasses FastAPI's jsonable_encoder walk over plain
    # dict/list/str payloads (measured ~5 ms on this 82 KB list).
    return JSONResponse(
        content={
            "total": total,
            "limit": limit,
            "offset": offset,
            "synced_at": manifest.get("synced_at", ""),
            "cards": sliced,
        },
        headers={"Cache-Control": _PUBLIC_CACHE},
    )


@router.get("/{card_id}")
async def get_card_detail(card_id: str):
    """Fetch a single HustleHack card by ID along with recommended synergy pairings."""
    card = _card_index().get(card_id.strip().upper())
    if card is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Card '{card_id}' not found in HustleHack 138-Card Database.",
        )
    return JSONResponse(
        content={**card, "recommended_pairings": _recommended_pairings(card)},
        headers={"Cache-Control": _PUBLIC_CACHE},
    )

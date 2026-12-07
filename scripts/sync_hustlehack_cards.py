#!/usr/bin/env python3
"""Automated sync pipeline for the HustleHack 138-Card Database.

Exports the canonical Google Sheet ("Periodic Table of Hustle - 138-Card Master Sheet")
via the `gdrive` CLI (or reads a local CSV via `--csv`), validates and normalizes
all 138 cards (HH001-HH138), computes a SHA-256 integrity digest, and writes:
  - backend/data/hustlehack_cards_manifest.json
  - backend/data/hustlehack_sync_state.json

Usage:
  python3 scripts/sync_hustlehack_cards.py
  python3 scripts/sync_hustlehack_cards.py --check
  python3 scripts/sync_hustlehack_cards.py --csv /tmp/periodic_table_138.csv
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import subprocess
import sys
import tempfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

SPREADSHEET_ID = "1KyXw0iL7kmoeLXrQi97A1aKupuNKwU3mkyeac13Hha0"
SPREADSHEET_URL = f"https://docs.google.com/spreadsheets/d/{SPREADSHEET_ID}/edit"
DRIVE_FOLDER_ID = "1d8lLhAr5kizkZeQnfg9RUePFFIBE2QMp"

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = REPO_ROOT / "backend" / "data"
MANIFEST_PATH = DATA_DIR / "hustlehack_cards_manifest.json"
SYNC_STATE_PATH = DATA_DIR / "hustlehack_sync_state.json"

RARITY_MULTIPLIERS: Dict[str, float] = {
    "BASE": 1.00,
    "RARE": 1.35,
    "SECRET JUICE EDITION": 2.00,
    "LEGENDARY": 2.25,
    "CAPSTONE": 2.50,
}

BLOCK_COLORS: Dict[str, str] = {
    "s": "emerald",
    "d": "cyan",
    "p": "amber",
    "f": "fuchsia",
}


def _clean(value: Optional[str]) -> str:
    if not value:
        return ""
    cleaned = value.strip()
    return "" if cleaned in {"—", "-", "N/A"} else cleaned


def _parse_int(value: Optional[str], default: int = 0) -> int:
    try:
        return int((value or "").strip())
    except ValueError:
        return default


def export_sheet_to_csv(spreadsheet_id: str = SPREADSHEET_ID) -> Path:
    """Export the Google Sheet to a temporary CSV file using the gdrive CLI."""
    tmp = tempfile.NamedTemporaryFile(
        prefix="hustlehack_138_", suffix=".csv", delete=False
    )
    tmp.close()
    out_path = Path(tmp.name)
    cmd = [
        "gdrive",
        "readonly",
        "export",
        spreadsheet_id,
        str(out_path),
        "--format",
        "csv",
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        out_path.unlink(missing_ok=True)
        raise RuntimeError(
            f"gdrive export failed (exit {proc.returncode}): {proc.stderr.strip() or proc.stdout.strip()}"
        )
    return out_path


def parse_cards_csv(csv_path: Path) -> Tuple[List[Dict[str, Any]], str]:
    """Parse and validate HustleHack card rows from CSV and compute SHA-256 digest."""
    raw_bytes = csv_path.read_bytes()
    digest = hashlib.sha256(raw_bytes).hexdigest()

    cards: List[Dict[str, Any]] = []
    seen_ids = set()

    with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            card_id = (row.get("Card ID") or "").strip().upper()
            if not card_id.startswith("HH"):
                continue
            if card_id in seen_ids:
                continue
            seen_ids.add(card_id)

            rarity_tier = (row.get("Rarity Pool Tier") or "BASE").strip().upper()
            block = (row.get("Block") or "").strip().lower()
            series = (row.get("Series") or "").strip()

            card: Dict[str, Any] = {
                "card_id": card_id,
                "unified_index": (row.get("Unified Index") or "").strip(),
                "card_name": (row.get("Card Name") or "").strip(),
                "rarity_display": (
                    row.get("Rarity Display Label") or rarity_tier
                ).strip(),
                "rarity_tier": rarity_tier,
                "rarity_multiplier": RARITY_MULTIPLIERS.get(rarity_tier, 1.00),
                "series": series,
                "series_label": (row.get("Series Label") or series).strip(),
                "period": _parse_int(row.get("Period"), 1),
                "group": _parse_int(row.get("Group"), 1),
                "block": block,
                "block_label": (row.get("Block Label") or block).strip(),
                "block_theme": BLOCK_COLORS.get(block, "slate"),
                "elemental_symbol": (row.get("Elemental Symbol") or "").strip(),
                "category": (row.get("Category") or "").strip(),
                "mission": (row.get("Mission") or "").strip(),
                "quick_win": (row.get("Quick Win") or "").strip(),
                "success_metric": (row.get("Success Metric") or "").strip(),
                "linked_skill": _clean(row.get("Linked Skill Call Number")),
                "card_image_title": _clean(row.get("Card Image Title")),
            }
            cards.append(card)

    cards.sort(
        key=lambda c: (
            int(c["card_id"].replace("HH", "")) if c["card_id"][2:].isdigit() else 9999
        )
    )
    return cards, digest


def build_manifest(
    cards: List[Dict[str, Any]],
    sheet_digest: str,
    spreadsheet_id: str = SPREADSHEET_ID,
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Build canonical manifest and sync_state payloads."""
    synced_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    block_counts = dict(Counter(c["block"] for c in cards))
    rarity_counts = dict(Counter(c["rarity_tier"] for c in cards))
    series_counts = dict(sorted(Counter(c["series"] for c in cards).items()))
    period_counts = dict(sorted(Counter(str(c["period"]) for c in cards).items()))
    category_counts = dict(
        sorted(Counter(c["category"] for c in cards if c["category"]).items())
    )

    canonical_json = json.dumps(cards, sort_keys=True, separators=(",", ":")).encode(
        "utf-8"
    )
    bundle_sha256 = hashlib.sha256(canonical_json).hexdigest()

    manifest = {
        "schema_version": "1.0.0",
        "title": "Periodic Table of Hustle — 138-Card Master Database",
        "spreadsheet_id": spreadsheet_id,
        "spreadsheet_url": f"https://docs.google.com/spreadsheets/d/{spreadsheet_id}/edit",
        "drive_folder_id": DRIVE_FOLDER_ID,
        "synced_at": synced_at,
        "sheet_digest_sha256": sheet_digest,
        "bundle_sha256": bundle_sha256,
        "total_cards": len(cards),
        "aggregations": {
            "blocks": block_counts,
            "rarities": rarity_counts,
            "series": series_counts,
            "periods": period_counts,
            "categories": category_counts,
        },
        "cards": cards,
    }

    sync_state = {
        "spreadsheet_id": spreadsheet_id,
        "spreadsheet_url": f"https://docs.google.com/spreadsheets/d/{spreadsheet_id}/edit",
        "drive_folder_id": DRIVE_FOLDER_ID,
        "last_synced_at": synced_at,
        "sheet_digest_sha256": sheet_digest,
        "bundle_sha256": bundle_sha256,
        "card_count": len(cards),
        "blocks": block_counts,
        "rarities": rarity_counts,
        "series": series_counts,
    }
    return manifest, sync_state


def run_sync(
    csv_path: Optional[Path] = None,
    spreadsheet_id: str = SPREADSHEET_ID,
    dry_run: bool = False,
    check_only: bool = False,
) -> Dict[str, Any]:
    """Execute a full sync from Google Sheets (or local CSV) into backend/data/."""
    temp_file: Optional[Path] = None
    try:
        if csv_path is None:
            temp_file = export_sheet_to_csv(spreadsheet_id)
            source_path = temp_file
        else:
            source_path = csv_path

        cards, sheet_digest = parse_cards_csv(source_path)
        if not cards:
            raise ValueError("No valid HH* card rows found in source CSV.")

        manifest, sync_state = build_manifest(cards, sheet_digest, spreadsheet_id)

        previous_digest = ""
        if SYNC_STATE_PATH.exists():
            try:
                previous_digest = json.loads(
                    SYNC_STATE_PATH.read_text(encoding="utf-8")
                ).get("bundle_sha256", "")
            except json.JSONDecodeError:
                previous_digest = ""

        changed = previous_digest != sync_state["bundle_sha256"]

        if not dry_run and not check_only:
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            MANIFEST_PATH.write_text(
                json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
            SYNC_STATE_PATH.write_text(
                json.dumps(sync_state, indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )

        return {
            "status": "drift_detected" if (check_only and changed) else "synced",
            "changed": changed,
            "card_count": len(cards),
            "sheet_digest_sha256": sheet_digest,
            "bundle_sha256": sync_state["bundle_sha256"],
            "last_synced_at": sync_state["last_synced_at"],
            "spreadsheet_id": spreadsheet_id,
            "manifest_path": str(MANIFEST_PATH),
        }
    finally:
        if temp_file is not None:
            temp_file.unlink(missing_ok=True)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Sync HustleHack 138-Card Master Sheet into backend/data/."
    )
    parser.add_argument(
        "--spreadsheet-id", default=SPREADSHEET_ID, help="Google Sheet file ID"
    )
    parser.add_argument(
        "--csv",
        type=Path,
        default=None,
        help="Optional local CSV path instead of live gdrive export",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Parse and validate without writing files",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Exit with code 2 if remote sheet differs from local manifest",
    )
    args = parser.parse_args()

    result = run_sync(
        csv_path=args.csv,
        spreadsheet_id=args.spreadsheet_id,
        dry_run=args.dry_run,
        check_only=args.check,
    )
    print(json.dumps(result, indent=2))
    if args.check and result["changed"]:
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())

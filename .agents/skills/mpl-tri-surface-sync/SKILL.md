---
name: mpl-tri-surface-sync
description: Synchronize canonical Prompts, Variables, Evaluations, and SHA-256 manifests across GitHub SST, Google Sheets, Google Docs Master Index, Webflow CMS, and juicedUP-repo.
allowed-tools: mpl gsheets gdocs gdrive gh
---

# Tri-Surface SST Synchronizer (`/mpl-tri-surface-sync`)

## Summary

Maintain bidirectional drift-guarded synchronization between the GitHub SST (`hockhocking/master-prompt-library`), the 10-tab [Master Prompt Library Google Sheet](https://docs.google.com/spreadsheets/d/1Zi28iwPxxbpyb2XHrcUDhlnZ0l9BXus9ThGxwVK9usY/edit), the [Master Index Google Doc](https://docs.google.com/document/d/1xcdwmDXARIjG_pVpfYpMrfnZjojKfS_xn71B2321byM/edit), and downstream `ejesse.com` / `juicedUP` manifests.

## When to Use

- Invoke `/mpl-tri-surface-sync` before publishing local YAML prompt edits to Google Sheets or pulling collaborator Sheet edits back into GitHub.
- Use when updating `exports/prompt_library_master_manifest.json` and syncing `juicedUP-repo/backend/data/`.

## Workflow

1. **Pull Remote Google Sheet Edits First**:

```bash
python3 -m mpl pull --dry-run
python3 -m mpl pull
```

2. **Heal, Lint, Evaluate & Export Canonical Manifests**:

```bash
python3 -m mpl heal
python3 -m mpl check --strict
python3 -m mpl eval --save
python3 -m mpl sync-downstream
```

3. **Validate Drift Guard or Publish to Google Sheets (Tier 1 HITL)**:

```bash
python3 -m mpl publish --dry-run
```

## Guardrails

- Never pass `--force` to `mpl publish` without operator approval if `SheetDriftError` triggers.
- Inspect `gdocs readonly list-comments 1xcdwmDXARIjG_pVpfYpMrfnZjojKfS_xn71B2321byM --json` before editing the Master Index Doc; use Granular Safe Mode (`--tab`) whenever comments or Smart Chips exist.

## Gotchas

- Google Sheets coerces decimal strings like `'4.50'` to `'4.5'`; `sheets_sync.py` normalizes scalar decimals automatically during digest calculation and `mpl pull`.

## Verification

- Confirm `python3 -m mpl pull --dry-run` reports `0 updated, 0 added` when in sync and `exports/prompt_library_master_manifest.json` matches `sync_state.json` counts.

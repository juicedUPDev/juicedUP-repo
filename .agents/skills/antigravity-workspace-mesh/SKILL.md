---
name: antigravity-workspace-mesh
description: Orchestrate read-first reconnaissance across Google Drive, Docs, Sheets, Gmail, Calendar, and GitHub CLIs while respecting Focus Time schedules and Tier 1 HITL mutation gates.
allowed-tools: gdrive gdocs gsheets gmail gcalendar gh mpl
---

# Antigravity Workspace & GitHub Mesh (`/antigravity-workspace-mesh`)

## Summary

Execute coordinated, read-first multi-surface discovery across `gdrive`, `gdocs`, `gsheets`, `gmail`, `gcalendar`, and `gh` CLIs to harvest prompt/skill specifications, audit cross-surface sync state, and schedule work around Calendar Focus Time blocks.

## When to Use

- Invoke `/antigravity-workspace-mesh` when scanning Google Drive folders, Docs, Sheets, Gmail threads, Calendar schedules, and GitHub repositories for Prompt Library updates or drift.

## Workflow

1. **Verify CLI Authentication Status First**:

```bash
gdrive auth status && gdocs auth status && gsheets auth status && gmail auth status && gcalendar auth status && gh auth status
```

2. **Run Unified Read-Only Mesh Scan**:

```bash
python3 -m mpl scan --online --save
```

3. **Targeted Read-Only Surface Queries**:

```bash
gdrive readonly ls 1d14bTQXAdSNOFgMyEsPsVhh2r9yrZq0X --max 30 --json
gcalendar readonly today --json
gmail readonly search "Master Prompt Library" --max 5
gh pr list -R hockhocking/master-prompt-library --state open --limit 10
```

## Guardrails

- Always use `readonly` subcommands for discovery; never send emails (`gmail mutate send`), delete files/events, or widen Drive sharing without explicit user instruction.
- Never pipe `gmail` CLI output to `grep` or `awk`; use native Gmail query operators and `--max N` (never `--limit` or `-n`).

## Gotchas

- Pass `--max N` on `gdrive readonly ls` and `--limit N` on `gh` list commands to prevent large listings from flooding context.
- Resolve relative dates into concrete RFC3339 timestamps before querying `gcalendar readonly events` or `freebusy`.

## Verification

- Confirm `python3 -m mpl scan --online --json` reports `connected: true` across active plugin surfaces and saves `exports/scan_latest.json`.

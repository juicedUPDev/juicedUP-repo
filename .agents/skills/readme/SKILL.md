---
name: readme
description: Drop raw Markdown specifications, SOP notes, meeting extracts, legacy workflows, or candidate `SKILL.md` drafts (`*.md`) into this directory for autonomous compilation into the Master Prompt Library Single Source of Truth (`hockhocking/master-prompt-library`).
---

# Autonomous Growth Inbox (`library/inbox/`)


## Summary

Drop raw Markdown specifications, SOP notes, meeting extracts, legacy workflows, or candidate `SKILL.md` drafts (`*.md`) into this directory for autonomous compilation into the Master Prompt Library Single Source of Truth (`hockhocking/master-prompt-library`).

Drop raw Markdown specifications, SOP notes, meeting extracts, legacy workflows, or candidate `SKILL.md` drafts (`*.md`) into this directory for autonomous compilation into the Master Prompt Library Single Source of Truth (`hockhocking/master-prompt-library`).

## How It Works

When `python3 -m mpl evolve` runs (locally or via `.github/workflows/perpetual-evolution.yml`):

1. **Classification**: Files with `type: skill` in YAML frontmatter, `*-skill.md` naming, or `## When to Use` sections compile into governed `library/skills/<name>/SKILL.md` packages (and materialize to `.agents/skills/<name>/SKILL.md`). All other `.md` files compile into 100/100 Zero-Trust XML `PromptDefinition` entries in `library/prompts/autonomous_grown.yaml`.
2. **Quality & Quarantine Gate**: Every synthesized artifact must score `100/100` on `mpl check --strict` / `mpl skills check --strict`, pass `mpl eval` (`100%`), and trigger `0` `canon:quarantine-alert` flags; otherwise the cycle automatically rolls back.
3. **Idempotent Archival**: Successfully ingested files move to `library/inbox/processed/` and record a SHA-256 chained audit entry in `library/state/evolution_ledger.json`.

## When to Use

- Invoke `/readme` when executing or auditing autonomous growth inbox (`library/inbox/`) tasks.
- Use when synchronizing outputs with the Master Prompt Library SST.


## Workflow

1. Inspect current repository and target surface state in read-only mode first.
2. Apply scoped, deterministic updates following the patterns documented in this skill.
3. Run verification checks before committing or publishing changes.


## Gotchas

- Verify drift status before overwriting downstream mirrors; fall back to `--dry-run` on conflict.

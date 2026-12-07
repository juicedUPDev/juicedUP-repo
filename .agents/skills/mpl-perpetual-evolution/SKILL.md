---
name: mpl-perpetual-evolution
description: Execute closed-loop self-recursive scanning, cleaning, self-healing, collision repair, and autonomous growth of Prompts and SKILL.md skills using hockhocking/master-prompt-library as the SST.
allowed-tools: mpl gh gdrive gdocs gsheets gmail gcalendar pytest
---

# Master Prompt Library Perpetual Evolution (`/mpl-perpetual-evolution`)

## Summary

Autonomously scan connected Workspace and GitHub surfaces, clean formatting and duplicate anomalies, self-heal degraded Prompts and Skills to `100/100`, grow new canonical entries from `library/inbox/` and discovered specs, and synchronize downstream consumers from the GitHub SST (`hockhocking/master-prompt-library`).

## When to Use

- Invoke `/mpl-perpetual-evolution` when auditing, healing, cleaning, or growing the Master Prompt Library and governed Skills catalog.
- Use after dropping raw SOPs, conversation exports, or Google Drive specs into `library/inbox/` or `docs/drive_specs/`.
- Use before opening a release PR to guarantee `100/100` lint scores, `100%` eval pass rate, and `0` quarantine alerts.

## Workflow

1. **Recursive Multi-Surface Scan (Read-Only)**:

```bash
python3 -m mpl scan --online --save
```

2. **Execute Closed-Loop ATOTATR Evolution Cycle**:

```bash
python3 -m mpl evolve --online --distill-skills --sync-downstream
```

3. **Run Strict CI & Quarantine Gate**:

```bash
make ci
```

## Guardrails

- Keep `hockhocking/master-prompt-library` on GitHub as the Single Source of Truth (SST); never bypass `SheetDriftError` without running `python3 -m mpl pull` first.
- All plugin reconnaissance (`gdrive`, `gdocs`, `gsheets`, `gmail`, `gcalendar`, `gh`) executes strictly under `readonly` subcommands during discovery.
- Automatic snapshot rollback restores `library/prompts/` and `library/skills/` if post-cycle composite fitness regresses or any quarantine alert triggers.

## Gotchas

- Google Docs with unresolved comments require Granular Safe Mode (`gdocs mutate sync --tab` or `mutate sed`); never run full-document replacement on active review docs.
- Raw files in `library/inbox/*.md` move to `library/inbox/processed/` once compiled so repeated `mpl evolve` runs remain idempotent.

## Verification

- Verify `python3 -m mpl check --strict`, `python3 -m mpl skills check --strict`, `python3 -m mpl heal --check`, `python3 -m mpl eval`, and `pytest -v` all exit `0`.

---
name: mpl-skill-forge
description: Author, transpile, lint, auto-heal, materialize, and migrate legacy workflows into 100/100 governed SKILL.md packages across library/skills/ and .agents/skills/.
allowed-tools: mpl pytest
---

# Master Prompt Library Skill Forge (`/mpl-skill-forge`)

## Summary

Compile, lint, auto-heal, and materialize production-grade `SKILL.md` packages across the 6-Phase Skill Building Lifecycle and migrate legacy `.agents/workflows/*.md` or `.skills/` directories into the canonical SST (`library/skills/`).

## When to Use

- Invoke `/mpl-skill-forge` when creating a new agent skill, auditing `SKILL.md` quality, or migrating legacy workflow `.md` files.
- Use when synchronizing `library/skills/<name>/SKILL.md` into `.agents/skills/<name>/SKILL.md` for slash-command discovery.

## Workflow

1. **Migrate Legacy Workflows & `.skills/` Packages Idempotently**:

```bash
python3 -m mpl skills migrate
```

2. **Run 8-Dimension Skill Forge Linter & Auto-Healer**:

```bash
python3 -m mpl skills heal
python3 -m mpl skills check --strict
```

3. **Render the Skill Forge Master Prompt for Custom Transpilation**:

```bash
python3 -m mpl render meta.skill-forge-master   -v target_skill_slug="my-new-skill"   -v raw_workflow_source="SOP steps to compile"
```

## Guardrails

- Never overwrite an existing target `.agents/skills/<name>/SKILL.md` during legacy workflow migration; archive source workflows non-destructively as `.md.bak`.
- Enforce lowercase kebab-case `name` (`<= 64` chars), action-verb `description` (`20..1024` chars), balanced code fences, and body `< 500` lines.

## Gotchas

- Missing `.agents/skills/<name>/SKILL.md` materializations fail `mpl skills check --strict`; run `python3 -m mpl skills materialize` to restore workspace symlinks/files.

## Verification

- Confirm `python3 -m mpl skills check --strict` reports `100.0/100` average quality and exits with code `0`.

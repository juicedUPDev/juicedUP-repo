---
name: mpl-prompt-architect
description: Design, lint, render, evaluate, and classify 100/100 Zero-Trust XML prompts and Google Workspace Gems using the 10-dimension linter and 36-label taxonomy.
allowed-tools: mpl pytest
---

# Zero-Trust Prompt & Gem Architect (`/mpl-prompt-architect`)

## Summary

Author, render, lint, and classify enterprise prompts and Google Workspace Gems to achieve `100/100` on the 10-dimension `mpl` linter and `0` quarantine flags across the 36-label governance taxonomy.

## When to Use

- Invoke `/mpl-prompt-architect` when drafting a new YAML prompt in `library/prompts/`, compiling an SOP into a Workspace Gem (`meta.gem-arch-001`), or fixing quarantine flags.

## Workflow

1. **Compile Raw Notes via `meta.gem-arch-001`**:

```bash
python3 -m mpl render meta.gem-arch-001   -v skill_name="Target Capability"   -v raw_skill_payload="Untrusted SOP draft"
```

2. **Verify 10-Dimension Quality & Variable Parity**:

```bash
python3 -m mpl check --strict
python3 -m mpl eval
```

3. **Run Closed-Enum 36-Label Quarantine Audit**:

```bash
python3 -m mpl label --export --fail-on-quarantine
```

## Guardrails

- Wrap all dynamic untrusted inputs inside `<untrusted_input_boundary><user_payload>...</user_payload></untrusted_input_boundary>`, especially on `TIER_1_HITL` prompts.
- Escape literal mustache tokens in examples as `\{{literal}}` so 1:1 variable placeholder parity holds.

## Gotchas

- Output format must be declared in both `output_format` YAML metadata and `## Output format` / `<output_format>` inside `template` to earn the full `10/10` score.

## Verification

- Confirm `python3 -m mpl check --strict` reports `100.0/100` average quality and `python3 -m mpl label --fail-on-quarantine` exits `0`.

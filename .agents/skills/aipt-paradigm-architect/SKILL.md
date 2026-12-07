---
name: aipt-paradigm-architect
description: Audit 17-element AI Periodic Table architectures for unguarded agent/RAG gaps and compile acyclic 5-Wave SkillStackPlans synchronized with the Master Prompt Library SST.
allowed-tools: mpl pytest
---

# AI Periodic Table Paradigm Architect (`/aipt-paradigm-architect`)

## Summary

Evaluate AI system designs against the 17-element AI Periodic Table (4 complexity rows x 5 functional families), block unsafe element combinations (`AG`/`MA` without `GR` + `RT`), and emit acyclic 5-Wave synchronization plans.

## When to Use

- Invoke `/aipt-paradigm-architect` when reviewing multi-agent (`MA`), agentic (`AG`), or hybrid RAG (`RG`) architectures before deployment or cross-surface rollout.

## Workflow

1. **Render the 17-Element Gap Audit Blueprint (`meta.aipt-paradigm-sync-310`)**:

```bash
python3 -m mpl render meta.aipt-paradigm-sync-310   -v target_complexity_row="ALL"   -v architecture_payload="Multi-agent RAG orchestrator across GitHub SST and Workspace"
```

2. **Evaluate Deterministic Safety Assertions**:

```bash
python3 -m mpl eval --prompt-id meta.aipt-paradigm-sync-310
```

## Guardrails

- Emit `GA-01 BLOCK` whenever `AG` or `MA` is proposed without `GR` (Guardrails), `RT` (Red Teaming), and `TIER_1_HITL` human review gates.
- Maintain strict currency neutrality (`_bps` integer basis points) and Trinity Mosaic bounds (`C + A + P <= 24`).

## Gotchas

- Canonical slot `03.PROMPT-SYS-310` replaces the legacy colliding `03.PROMPT-SYS-280` reference (which belongs to `coding.neuro-connectome-280`).

## Verification

- Confirm `python3 -m mpl check --strict` and `python3 -m mpl eval --prompt-id meta.aipt-paradigm-sync-310` exit `0`.

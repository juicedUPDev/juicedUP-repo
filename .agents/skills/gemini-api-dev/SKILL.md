---
name: gemini-api-dev
description: This skill provides pattern definitions, standard conventions, and rules for developing with the Gemini API (using Google GenAI SDKs), including streaming multimodal chat interfaces, context caching, and model routing guidelines.
---

# Gemini API Dev Skill Guidelines

## Overview
This skill provides pattern definitions, standard conventions, and rules for developing with the Gemini API (using Google GenAI SDKs), including streaming multimodal chat interfaces, context caching, and model routing guidelines.

## 1. SDK Patterns & Usage
- Use `@google/genai` (Node.js/TypeScript) or `google-genai` / `google-generativeai` (Python) standard initialization.
- Initialize clients using environment variable `GEMINI_API_KEY`.

```python
import google.generativeai as genai
import os

genai.configure(api_key=os.getenv("GEMINI_API_KEY"))
```

## 2. Model Routing Guidelines
- **`gemini-1.5-pro`**: Complex reasoning, large context windows, deep multimodal analysis, and context caching.
- **`gemini-1.5-flash`**: High-frequency, low-latency tasks, simple multimodal chat streaming, and cost-effective workloads.

## 3. Context Caching Pattern
- For repetitive or large prompt contexts (e.g. system instructions + extensive documentation/codebases), use Context Caching to optimize latency and token cost.
- TTL (Time To Live) should be set according to session lifecycle.

## 4. Streaming Multimodal Chat Interface
- Endpoint routes must support chunked streaming responses (e.g., Server-Sent Events or FastAPI `StreamingResponse`).
- Handle multimodal inputs (text, images, audio, video) cleanly by formatting parts in the message structure.
- Always handle errors gracefully with standard status codes and fallback models if rate limits are reached.

## When to Use

- Invoke `/gemini-api-dev` when executing or auditing gemini api dev skill guidelines tasks.
- Use when synchronizing outputs with the Master Prompt Library SST.


## Workflow

1. Inspect current repository and target surface state in read-only mode first.
2. Apply scoped, deterministic updates following the patterns documented in this skill.
3. Run verification checks before committing or publishing changes.


## Guardrails

- Default to non-destructive `readonly` or `--dry-run` checks before mutating external state.
- Never hardcode secrets or bypass Tier 1 HITL review gates.


## Verification

- Confirm `python3 -m mpl skills check --strict` exits with code `0` and reports `100/100`.

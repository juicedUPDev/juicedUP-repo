# ejesse.com Process DAG

How a lead moves through JuicedUP / HustleHack / ejesse.com. This page is
split into **Live** (verified in production) and **Planned** (not built yet)
so the diagram never presents planned work as fact — the same discipline as
the prompt SST.

## Canon

| Source | What it governs |
|---|---|
| [docs/LEAD_SCORING.md](LEAD_SCORING.md) | Lead-scoring canon: gates, bands, calibration |
| [`GET /api/v1/lead-scoring/rules`](https://ejesse.com/api/v1/lead-scoring/rules) | Live rules: enterprise threshold 100, warm threshold 60, multiplier gate 4.5, outbound approval required |
| [ARCHITECTURE.md](../ARCHITECTURE.md) | Runtime architecture; prompt SST is `backend/data/prompt_library_master_manifest.json` (SHA-256, 446 entries: 395 prompts + 51 governed SKILL.md packages; 446 is the entry count, not a prompt count) |
| `docs/diagrams/ejesse-process-dag.mmd` | Mermaid source copy of the Live diagram below |

Canon gates, preserved exactly:

- **>=100 pts -> Enterprise B2B track -> `/consult`** + `b2b-escalation` queue
- **60-99 pts -> warm -> `morning-priority`** queue, developer track
- **<60 pts -> self-serve** developer track (`/hustlehack/resources`)
- **>=4.50x value multiplier** required before an automated enterprise
  proposal *draft* is allowed
- **Zero-trust:** drafting may be automated, sending never is —
  `approval_required_for_outbound` is always `true`

## Live (verified in production through 2027-01-02)

Ecosystem graph + /play (`GET /api/graph.jsonld`, `GET /play`) are live with the 446-entry canon (395 prompts + 51 governed SKILL.md packages). B2B orchestrate/underwrite engines are admin-gated code, not a live public surface, and pgvector/RRF RAG remains Planned (migration not run).

Admin console summary (`GET /api/v1/admin/console-summary`, counts-only, `LEADS_API_KEY` fail-closed) is live; it aggregates quarantine, nurture-due, proposal-draft, Learn-proposal, and Sheets-log queues with canvas-gate and MCP status, no PII.

Production healthy at `a5bafec` (2027-01-02, release 2.5.0 / v2.5.0-446-entry-canon), 446 entries (395 prompts + 51 governed SKILL.md packages). Since 2.3.1, live in production: CSP enforcing on `/docs`, `/redoc`, `/static/agentic/*` (#168); canvas deterministic SVG preview renderer, admin-only, publishable always false (#169); Sheets-log outcome persistence, admin retry, and idempotency (#170) — Sheets logging itself still **not live** (401, below); Learn tuning proposals, report-only (#171); manual warm-lead nurture queue, draft-only (#172); CubeUI durable operator snapshots in Neon, selection-restore only, not true rollback (#174); card-progress HMAC proof verification (#175); public read-only MCP proof `POST /mcp` (#176, partial). Inference router is live (#163 public consult chat, #164 Prompt Finder signals, #166 review fixes): safety HOLD guards, clarify on low confidence, pricing to the consult desk, matched-term ranking, bounded metrics wait, and unrouted-chat fallback on router failure. Dependabot batch #149-#153 and httpx CI fix #165 are merged and deployed; test lead returned `mode: postgres` on the upgraded psycopg. Durable lead store is Neon
Postgres via `DATABASE_URL` (test consultation returned `mode: "postgres"`,
2026-12-26); in-memory is fallback only. Enterprise (>=100) alerts are live
via Resend (`alerts@ejesse.com`) + IFTTT push (verified 2026-12-27 after IFTTT app sign-in). Sheets lead log is built and both Render webhook vars are set, but test leads still fail with Apps Script webhook HTTP 401 and no row has landed — **not live** until the script is redeployed as a new version (same URL) and a test row is verified, see LEAD_SCORING.md. Pricing: Consult $250/hr,
Audit/Architecture Sprint $2,500 fixed, Build Sprint from $5,000, Retainer
$12,500/mo. HustleHack: 138 cards. Nurture re-score is live for
email-matched return briefs: same `contact_email` within 30 days adds
repeat-brief velocity, appends score history, and alerts once on first
crossing to >=100. Card-progress signal is live in production: optional self-reported `cards_implemented` / `card_ids`
(HH001-HH138 validated) adds capped intent points (5/10/15, cap 15)
and best prior progress carries into nurture re-scores. A proof
layer is live in production (partial): an HMAC signature over email +
card_ids + count under `CARD_PROGRESS_PROOF_SECRET` can mark
progress verified (same capped points, fail-closed unverified when
the secret is unset), but the Masterlist/XP sync that would issue
proofs remains Planned and no sheet sync is live. Outcome
recording is live in production: Juice manually records
`won` / `lost` / `override` per lead via admin
`POST /api/v1/leads/{id}/outcome` (`LEADS_API_KEY`), append-only in Neon
`lead_outcomes` with latest fields on the lead record. Learn feedback v1 is live in production: admin
`GET /api/v1/lead-scoring/learn-report` aggregates outcomes by
tier / score band / route with override rate and report-only
weight suggestions. Tuning proposals are live in production (partial):
admin `GET /api/v1/lead-scoring/learn-proposals` proposes capped
per-rule deltas with evidence and confidence for human approval
and applies nothing; automatic tuning from outcomes is still
Planned. Quarantine / human review is live in production: disposable email, missing organization
and role, or repeat spam velocity (3+ priors/24h) holds a lead in
the `quarantine` tier with alerts suppressed; admin approve restores
the pre-quarantine route (and enterprise alert), reject keeps it
held. The proposal draft approval loop is live in production: >=100-pt enterprise leads clearing the 4.50x gate get a
draft-only `proposal_draft` record (`pending_approval`, versioned);
admin approve/revise/reject drives it, revise regenerates a new
version, and approve only marks `approved_to_send` -- nothing is
sent outbound, Juice sends manually. The admin summary endpoint is
live in production: `GET /api/v1/lead-scoring/summary`
(`LEADS_API_KEY`) returns counts-only last-24h / last-7d volume by
tier / route / quarantine, pending review and draft queues, outcomes,
and alert / Sheets-log delivery counts over the Neon-backed records
-- no PII, built for the daily State of the Union.

```mermaid
flowchart LR
  subgraph DEMAND["DEMAND"]
    A[JuicedUP<br/>creates demand]
  end
  subgraph QUALIFY["QUALIFY"]
    B[HustleHack<br/>qualifies + educates<br/>138 cards]
    H[Developer track<br/>/hustlehack/resources]
    R[Return brief<br/>same contact email<br/>re-score + history]
    W[Warm 60-99<br/>morning-priority queue]
    S[Self-serve <60<br/>developer resources]
  end
  subgraph CONVERT["CONVERT + GOVERN - ejesse.com"]
    D[Lead intake<br/>/consult - 446 entries: 395 prompts + 51 skills]
    E[Score lead<br/>Fit + Intent + Velocity - Risk]
    F{Score >= 100?}
    G[Enterprise B2B track<br/>/consult + b2b-escalation]
    I{Value >= 4.50x?}
    J[Proposal draft record<br/>pending_approval - versioned]
    K[No auto-draft<br/>human review]
    L[Zero-trust approval loop<br/>approve / revise / reject<br/>approve never sends]
    M[Alerts >=100 only<br/>Resend alerts@ejesse.com<br/>+ IFTTT push]
    O[Consult $250/hr - Audit $2,500<br/>Build from $5,000<br/>Retainer $12,500/mo]
  end
  subgraph STORE["SYSTEM OF RECORD"]
    N[(Neon Postgres<br/>durable lead store<br/>DATABASE_URL)]
  end
  A --> D
  B --> D
  D --> E
  E --> Q{Risk signal?<br/>disposable / no org+role<br/>spam velocity}
  Q -- yes --> QR[Quarantine<br/>human-review queue<br/>no alerts]
  QR -- admin approve --> F
  QR -- admin reject --> QR
  Q -- no --> F
  F -- ">=100" --> G
  F -- "60-99" --> W
  F -- "<60" --> S
  W --> H
  S --> H
  H --> R
  R -- re-score --> E
  G --> I
  G --> M
  I -- yes --> J
  I -- no --> K
  J --> L
  L -- revise --> J
  L -- approve marks only --> O
  E --> N
  M --> N
  L --> OC[Outcome won / lost / override<br/>manual admin recording]
  OC --> N
  OC --> LR[Learn report<br/>report-only suggestions<br/>no auto-tuning]
  N --> SUM[Admin summary<br/>counts only, no PII<br/>State of the Union]
  classDef demand fill:#FFE156,stroke:#12131A,color:#12131A
  classDef qualify fill:#BFE3FF,stroke:#12131A,color:#12131A
  classDef convert fill:#FFD9C7,stroke:#FF5C1A,color:#12131A
  classDef store fill:#CFF5DD,stroke:#1FC16B,color:#12131A
  class A demand
  class B,H,W,S,R qualify
  class D,E,F,G,I,J,K,L,M,O,OC,Q,QR,LR,SUM convert
  class N store
```

## Planned (not live)

These nodes are design intent from the ecosystem blueprint / Phase 2 list in
[docs/LEAD_SCORING.md](LEAD_SCORING.md). They are **not** in production:
verified HustleHack card progress issuance (Masterlist/XP sync; the
self-reported capped signal is Live and the HMAC proof-verification
layer is live, partial -- no issuer, no sheet sync live), automatic Learn / scoring-weight tuning
from outcomes (the report-only Learn report is Live, above),
automated nurture sending/sequencing (the manual warm-lead nurture queue with draft-only messages and approve/reject is live, partial; outbound sending stays manual), manual proposal branches beyond the draft loop, canvas video renderer/publish adapters (spec/validator/gate/admin validate + SVG preview renderer live; publishable stays false), direct Sheets lead logging verification (401 above; not live), pgvector/RRF RAG (migration not run, no vector store wired in production), and the full MCP surface beyond the public read-only proof endpoint (`POST /mcp`, live, partial: stateless JSON-RPC `initialize`/`ping`/`tools/list`/`tools/call` over prompt search/count, public scoring rules, and Live/Planned status; no writes, no PII, per-IP rate limited; no SSE/sessions, resources, prompts primitives, or auth yet).
(The counts-only admin summary reading Neon-backed leads moved to
Live above.) (The proposal draft
approve/revise/reject loop moved to Live above; outbound sending
stays manual by design, not Planned automation.) (Manual won/lost/override
recording and the report-only Learn report moved to Live above;
automatic Learn tuning from it has not.)

```mermaid
flowchart LR
  H[Developer track] --> Nurture[Verified card progress<br/>Masterlist/XP sync]
  Nurture -- planned signal --> E[Score lead]
  Review[Human review] --> Manual[Manual proposal]
  Review --> Nurture
  Outcome[Recorded outcomes<br/>won / lost / override - Live] --> Learn[Learn auto-tuning<br/>report + proposals partial]
  Learn -.-> E
```

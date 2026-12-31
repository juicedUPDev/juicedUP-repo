# Headless Short-Form Canvas Engine — Spec

Status: **design spec, 2026-12-28; build steps 1-4 plus an SVG preview renderer (scene-spec validator, caption-track generator, render safety gate, render bundle manifest, deterministic SVG frames) built in code.** The video renderer and publish path described here are **Planned**.
The proof pieces it builds on are **Live** on ejesse.com and are labeled as
such below. Nothing in this document claims a render farm, client metrics,
or automated posting.

One line: **scene spec in → frames rendered without a human in an editor →
gated publish out.** A render is a lead, not a post, until it clears the gate.

Related: [Process DAG — Live vs Planned](PROCESS_DAG.md) ·
[Lead Scoring Canon](LEAD_SCORING.md) ·
live proof surface: [/genai-stack-architect](https://ejesse.com/genai-stack-architect) ·
[/process](https://ejesse.com/process)

## Why this shape

Short-form video normally needs a human dragging clips in an editor. The
canvas engine removes the editor, not the judgment: a declarative scene spec
defines the board, copy, timing, and safe zones; a headless renderer produces
vertical frames plus a caption track; a safety gate checks claims, rights,
and brand before anything external happens. That is the same architecture as
the lead pipeline — score it, gate it, hold anything external for a human —
applied to renders instead of leads.

## Live today (proof pieces, verified in production)

These shipped on ejesse.com and are the substrate the engine would reuse.
They are not, by themselves, a canvas engine.

| Piece | State | Evidence |
|---|---|---|
| Phone-light board assets | Live | GenAI/PTOAI gallery boards serve WebP srcset (640/1024/2048w, JPG fallback), PR #148, prod `9078419`; ~1.48 MB of JPG → ~138 KB at phone width |
| Static shell, no runtime CSS | Live | Static CSS replaced the 106 KB Tailwind runtime on `/genai-stack-architect`, PR #124 |
| Offline-tolerant shell | Live | Service worker + `/offline` fallback, PR #134; API/admin/health never cached |
| Gate before external action | Live (for leads) | Lead scoring bands, 4.50x proposal gate, quarantine/human review, zero-trust draft approval — see [LEAD_SCORING.md](LEAD_SCORING.md) and [/process](https://ejesse.com/process) |
| Durable append-only record | Live (for leads) | Neon Postgres lead store, `mode: "postgres"` verified in production since 2026-12-26 |
| Enforcing CSP + nonces | Live | Sitewide enforcing Content-Security-Policy, including `/docs`, `/redoc`, `/static/agentic/*` (tailored policies), PR #127 + CSP follow-up |
| Scene-spec validator | Live in code (not wired to any surface) | Pure module `backend/canvas_scene.py` + tests: known-board, timing, safe-zone, claims-coverage, and rights-shape checks; verdict always `publishable: False` in v1. No renderer, gate, or publish adapter exists yet |
| Caption-track generator | Live in code (not wired to any surface) | Pure module `backend/canvas_captions.py` + tests: WebVTT/SRT strings derived from validated copy timing, markup escaped, invalid scenes rejected via the validator, `publishable: False`. No renderer or publish adapter exists yet |
| Render safety gate | Live in code (not wired to any surface) | Pure module `backend/canvas_gate.py` + tests: claims need a verifiable source (banned phrases held), unchecked rights quarantine, brand holds for small safe zones / unapproved links / shouting copy; verdict `held` or `ready_for_human_review`, always `publishable: False`, human approval required, approval marks `approved_to_publish` only with `outbound_sent: False`. Built ahead of the renderer; no publish adapter exists yet |
| Render bundle manifest | Live in code (not wired to any surface) | Pure module `backend/canvas_bundle.py` + tests: one deterministic manifest dict from validated scene + caption track (WebVTT/SRT with SHA-256) + gate verdict + board asset paths, `bundle_hash` over the content (timestamp excluded, tamper-evident via `verify_bundle_hash`); held/invalid scenes still produce a manifest recording the hold. `render.status` is always `not_rendered` with no frames/video, `publishable: False`, human approval required, `outbound_sent: False`. Built ahead of the renderer; no publish adapter exists yet |
| SVG preview renderer | Live in code (admin-only, not deployed yet) | Pure module `backend/canvas_render.py` + tests: one deterministic SVG frame per copy segment (aspect canvas, safe-zone guides, escaped caption text, progress bar, per-frame SHA-256); held scenes watermarked, invalid scenes render nothing; `POST /api/v1/canvas/render-preview` admin-only. No video, no asset bytes, nothing stored/published, `publishable: False` |
| Canvas admin API | Live in code (admin-only, not deployed yet) | `POST /api/v1/canvas/validate`, fail-closed `LEADS_API_KEY` (503 unconfigured / 401 bad key): scene spec + optional `claim_sources` in, render bundle manifest out (held scenes included). Nothing rendered, stored, or published; `publishable: False`, human approval required. No renderer or publish adapter exists yet |

## Planned (not built, not live)

- Video frame renderer / muxing (SVG preview frames exist in code; no video yet).
- Publish adapters to any platform. **No automated posting exists.**
- Render/publish decision log (append-only, modeled on the lead store).
- Any public page describing the engine as a product. Until the renderer
  exists and is verified live, public copy must label this Planned,
  per the Live/Planned rule on [/process](https://ejesse.com/process).

## Proposed contract

### Input: scene spec (JSON)

```json
{
  "scene_id": "drop-2026-12-28-canvas-engines",
  "board": "ptoai-framework",
  "aspect": "9:16",
  "duration_s": 30,
  "copy": [
    {"t_start_s": 0, "t_end_s": 4, "text": "Spec in, frames out."}
  ],
  "safe_zones": {"top_pct": 12, "bottom_pct": 18, "side_pct": 6},
  "claims": ["gallery ~91% lighter on phone"],
  "rights": {"assets": ["ptoai-framework"], "license_checked": false}
}
```

Rules:

- `board` must reference a known asset; unknown boards are rejected, never
  substituted silently.
- Every quantitative statement in `copy` must appear in `claims` so the gate
  can check it against a source. Unlisted numbers fail the gate.
- `rights.license_checked` starts `false`; only a human review can set it
  true. The renderer never flips it.

### Output: render bundle

- Vertical frames (or a muxed vertical video) at the spec's aspect.
- Caption track derived from `copy` timing, not transcribed after the fact.
- A render record: spec hash, asset ids, gate verdict, timestamps. The
  record is append-only; re-renders create new records, never edits.
  The manifest half of this record exists in code
  (`backend/canvas_bundle.py`): scene, captions, asset paths, and gate
  verdict under one `bundle_hash`, with `render.status: not_rendered`
  until a renderer actually produces frames.

### Gate: before anything external

Modeled on lead governance, in order:

1. **Claims check** — each claim matches a live, verifiable source
   (for example a shipped PR or a production page), or the render is held.
2. **Rights check** — every asset is owned or licensed; unchecked rights
   hold the render in quarantine, exactly as a quarantined lead is held
   with alerts suppressed.
3. **Brand check** — copy and layout inside safe zones, approved palette
   and type, no unapproved logos or likenesses.
4. **Human approval** — zero-trust, same as proposal drafts: approval marks
   `approved_to_publish`; it does not post. Publishing stays manual until
   a separate, explicit decision changes that, and `outbound_sent`-style
   honesty applies: the record says what actually happened.

A held render is not a failure state to hide. It is the system working:
internal routing changes, the outside world sees nothing.

## Build order (when picked up)

1. ~~Scene-spec schema + validator + tests (pure, no rendering).~~ Done in code: `backend/canvas_scene.py`, verdict `publishable: False`.
2. ~~Caption-track generator (WebVTT/SRT from validated copy).~~ Done in code: `backend/canvas_captions.py`, `publishable: False`.
3. Renderer behind a flag, local-only output, render records to a table
   modeled on `lead_outcomes` (append-only). Partial: deterministic SVG
   preview renderer in code (`backend/canvas_render.py`, admin
   render-preview endpoint); video output and render records remain Planned.
4. ~~Gate checks 1–3 as pure functions with the same report-only honesty as
   the Learn report: suggestions and holds, no silent auto-fixes.~~ Done in
   code ahead of the renderer (build step 3): `backend/canvas_gate.py`,
   `publishable: False`, human approval required.
4b. ~~Render bundle manifest (scene + captions + gate verdict -> one
   hashable record, no rendering).~~ Done in code ahead of the renderer
   (build step 4): `backend/canvas_bundle.py`, `publishable: False`,
   `render.status: not_rendered`.
5. ~~Admin review surface reusing the `LEADS_API_KEY` fail-closed pattern.~~
   API half done in code: `POST /api/v1/canvas/validate` returns the bundle
   manifest admin-only; a visual review page remains Planned.
6. Only then: publish adapter, behind human approval, one platform first.

Each step ships with its Live/Planned label updated in this doc and on
[/process](https://ejesse.com/process) in the same PR, so the repository
never carries two truths.

## Non-goals

- No claimed render farm, throughput numbers, or client results.
- No automated posting, scheduling, or engagement automation.
- No likeness, voice, or rights clearance by inference — human-checked only.
- No new public page until the renderer and gate are verified live.

# B2B Lead-Scoring Router v1

Plan → design → build → test → optimize for the ejesse.com / juicedUP /
HustleHack ecosystem map (`B2B_Lead_Scoring_Automation`, 2026-12-23).
Canon preserved exactly:

- **≥100 pts → Enterprise B2B track → `/consult`** + `b2b-escalation` queue
- **<100 pts → Developer track → `/hustlehack/resources`**
  (60–99 warm → `morning-priority` queue; <60 self-serve)
- **≥4.50x value multiplier** required before an automated enterprise
  proposal *draft* is allowed
- **Zero-trust:** drafting may be automated, sending never is —
  `approval_required_for_outbound` is always `true`

## What was wrong before (audit, 2026-12-25, production `76bf027`)

1. The live scorer started every lead at 50, capped at 100, and called
   **≥80** enterprise — so the map's ≥100 gate was unreachable as a real
   threshold and weak leads scored 50+.
2. No explanation: a score with no rule trace, no route, no queue, no gate.
3. `GET /api/v1/consultations` and `/{id}` were public — anyone could list
   every lead's query/topic. Contact email was filtered, the brief was not.
4. No idempotency: a retried submit created a duplicate lead.
5. Intake captured no role/company-size/timeline, so fit was guesswork.

## Design

- `backend/lead_scoring.py` — pure, deterministic, no I/O. Score =
  **Fit + Intent + Velocity − Risk**, floored at 0, uncapped. Every point is
  a named `ScoreEvent` in `score_breakdown`; the breakdown sums to the score.
- `POST /api/v1/consultations` — same endpoint, backward compatible. New
  optional signals: `role`, `company_size`, `timeline`, `source_channel`,
  `signals_24h`, `estimated_value_usd`, `estimated_delivery_cost_usd`
  (self-reported in v1, bounded, capped contribution). Response adds
  `scoring_version`, `score_breakdown`, `route_track/band/url`,
  `escalation_queue`, `value_multiplier`, `multiplier_gate`,
  `proposal_draft_allowed`. `lead_tier`/`priority_score`/`next_step_cta`
  keep their names; `priority_score` is now points, not a /100 grade.
- `GET /api/v1/lead-scoring/rules` — public, PII-free scoring contract.
- Lead read-back (`GET /api/v1/consultations*`, legacy `/history`) is
  admin-only and **fails closed**: set a dedicated `LEADS_API_KEY` in the
  deploy environment (never reuse sync/chat/rollback keys), then send
  `X-API-Key` or `Authorization: Bearer …`. Unset → 503, wrong → 401.
- `Idempotency-Key` header: same key + payload returns the original record;
  same key + different payload → 409. Works on Postgres and in-memory
  because the record ID is derived from the key hash.
- Storage: **Neon Postgres is live** (2026-12-26, PR #114, production
  `d6009d5`). When `DATABASE_URL` is set, leads persist durably in Neon
  (`mode: "postgres"`, verified with a test consultation 2026-12-26) with
  alert outcome written back to the row; bounded in-memory is fallback
  only when no database is configured. See [PROCESS_DAG.md](PROCESS_DAG.md).
- `/consult` form now asks optional role/company-size/timeline and shows
  the score, gate, route, and the why-breakdown to the submitter.
- **Nurture re-score (live):** a repeat brief with the same
  `contact_email` (case-insensitive, 30-day window) is matched to prior
  leads in Neon/Firestore/in-memory and re-scored with server-observed
  velocity (`velocity.repeat_brief`: +10 for a prior brief within 24h,
  +15 for 2+, +5 within 30d; replaces self-reported `signals_24h`
  points, velocity stays capped at 15). The new record carries
  `submission_count`, `previous_priority_score`, and append-only
  `score_history` (last 20) in the record JSONB — no schema migration —
  and prior records get `latest_priority_score`/tier/route/history
  written back. Crossing to ≥100 fires the enterprise alert **once**;
  repeats of an already queued/sent enterprise lead return
  `alert_status: "already_alerted"` instead of re-alerting (a prior
  failed/not-configured alert does not suppress). No-email leads are
  unchanged.
- **Card-progress signal (live in production):** intake
  accepts optional `cards_implemented` (0-138) and `card_ids`
  (strict canon check: unknown or duplicate `HH001`-`HH138` ids 422).
  Effective progress is the larger of the claimed count and distinct
  valid ids, worth `intent.card_progress` 5 pts at 1+ cards, 10 at
  5+, 15 at 15+, hard-capped at 15. Best prior progress (max count,
  union of ids) carries into email-matched nurture re-scores, so
  progress reported once is not lost.
- **Card-progress proof (partial, built in code):** intake also
  accepts `card_progress_proof` (`v1.<hex>`), an HMAC-SHA256
  signature over `email + card_ids + cards_implemented` under
  `CARD_PROGRESS_PROOF_SECRET` (env name only; value never in repo
  or chat). A valid signature sets `card_progress_verified: true`;
  secret unset (`not_configured`), proof missing, or signature wrong
  all fail closed to self-reported. Verified earns **no extra
  points** -- same 15-pt cap -- and a larger unverified claim on top
  of verified progress demotes the label to `partially_verified`.
  The Masterlist/XP sync that would issue proofs is **not wired**:
  no sheet sync is live, and until an issuer exists and the secret
  is configured, nothing verifies in production.

## Calibration (measured against the shipped rules)

| Archetype | Score | Route |
|---|---:|---|
| Existing enterprise test brief (org + corp email + scale signals) | 105 | enterprise `/consult` |
| Full enterprise (CTO, 1000+, immediate, 3 signals/24h, $45k/$10k) | 185 | enterprise, gate passed, draft allowed |
| Org + corporate email, generic brief | 65 | developer warm, morning-priority |
| Solo freemail, substantive brief (no org/role) | 35 | quarantine (human review) |
| No contact, short performance query (no org/role) | 30 | quarantine (human review) |
| Disposable email, thin brief | 0 | quarantine (human review) |

Scoring cost: ~21 µs/lead locally (10k scores ≈ 0.21 s) — no caching needed.

## Test

`tests/unit/test_lead_scoring.py` covers the 100-pt gate, warm/self-serve
bands, breakdown-sum invariant, disposable-email floor, 4.50x gate
(pass/fail/not-evaluated), public rules endpoint, contact-detail redaction,
fail-closed admin read-back, idempotency dedupe/conflict, and input bounds.
Full suite: **134 passed** (2026-12-25). The self-heal B2B funnel check now
verifies the canon constants in `backend/lead_scoring.py`.

## Optimize next (Phase 2, in priority order)

1. **Server-side velocity (partially built):** email-matched repeat
   briefs now count as server-observed velocity (nurture re-score,
   above) and self-reported HustleHack card progress adds capped
   intent points. Remaining: real Signal events (prompt render, API,
   video click-through) and verified card progress (Masterlist/XP
   sync) keyed by email/domain identity resolution; decay intent
   after 14/30 days.
2. **Alerts (built, Phase 2):** ≥100-pt leads dispatch in a background
   task via webhook (`LEAD_ALERT_WEBHOOK_URL` + optional HMAC secret)
   and/or email (`LEAD_ALERT_EMAIL_TO` + `RESEND_API_KEY` HTTPS API, preferred where SMTP ports are blocked, or `SMTP_*`), 3 bounded
   retries, outcome recorded on the lead (`alert_status`
   queued/sent/failed/not_configured) and listed for admins at
   `GET /api/v1/lead-scoring/alerts`. Intake never blocks on alerts;
   idempotent replays never re-alert. **Destinations are live**
   (2026-12-25): Resend HTTPS email from `alerts@ejesse.com` (domain
   verified in Resend) + IFTTT push (applet `ejesse enterprise lead
   alert`), both verified end-to-end with a 180-pt test lead. Gmail SMTP
   cannot work from Render's free tier (outbound SMTP ports blocked), so
   Resend is the email leg.
7. **Sheets log (direct, replaces IFTTT applet):** every accepted lead
   appends one row (timestamp, id, email, org, score, tier, route,
   mode, alert_status) to Google Sheets (`backend/lead_sheets_log.py`),
   dispatched in a daemon thread off the intake path. Optional/off
   unless configured; unconfigured records carry
   `sheets_log_status: "not_configured"`, failures log the lead id
   only and never fail intake. This replaces the IFTTT "Log new
   ejesse things to Google Sheets" applet, whose custom ejesse
   trigger endpoint fails IFTTT's hourly polling; retire that applet
   after a test lead row is verified in the sheet. Every attempt
   persists `sheets_log_status` / `sheets_log_error` (sanitized) /
   `sheets_log_attempts` / `sheets_log_attempted_at` /
   `sheets_log_idempotency_key` (`sheets-log:<lead_id>`, stable
   across retries) on the lead record. Admin
   `POST /api/v1/lead-scoring/sheets-log/retry` (`LEADS_API_KEY`,
   optional `lead_id`, `limit` <= 50) re-appends failed/queued
   leads only and skips already-sent ones. This is resilience
   only: Sheets logging is **not live** until the Apps Script is
   redeployed as a new version and a test row is verified.

   **Preferred setup — Apps Script webhook (no key file):** in the
   "ejesse Leads Log" sheet, Extensions → Apps Script, replace the
   editor contents with the script below, changing `CHANGE_ME` to a
   long random token Juice invents (never paste it in chat). Deploy
   → New deployment → Web app → Execute as: Me → Who has access:
   Anyone → Deploy, authorize, copy the web-app URL. In Render set
   `GOOGLE_SHEETS_WEBHOOK_URL` to that URL and
   `GOOGLE_SHEETS_WEBHOOK_TOKEN` to the same token, then Save,
   rebuild, and deploy. Fire a test lead and confirm the row lands.
   (Access "Anyone" is required for the server to POST; the token
   check in the script is what protects the endpoint.)

   ```javascript
   const TOKEN = 'CHANGE_ME_LONG_RANDOM_TOKEN';
   function doPost(e) {
     const data = JSON.parse(e.postData.contents);
     if (data.token !== TOKEN) {
       return ContentService.createTextOutput(
         JSON.stringify({ok: false, error: 'bad token'}))
         .setMimeType(ContentService.MimeType.JSON);
     }
     const sheet = SpreadsheetApp.getActiveSpreadsheet()
       .getSheetByName('Leads');
     // Idempotency: retries carry the same lead id; never append a
     // second row for a lead already in the sheet (id is column B).
     const lock = LockService.getScriptLock();
     lock.waitLock(10000);
     try {
       const ids = sheet.getRange('B2:B').getValues().flat();
       if (data.lead_id && ids.indexOf(data.lead_id) !== -1) {
         return ContentService.createTextOutput(
           JSON.stringify({ok: true, duplicate: true}))
           .setMimeType(ContentService.MimeType.JSON);
       }
       sheet.appendRow(data.row);
     } finally {
       lock.releaseLock();
     }
     return ContentService.createTextOutput(
       JSON.stringify({ok: true}))
       .setMimeType(ContentService.MimeType.JSON);
   }
   ```

   **Alternative setup — service account:** create a Google Sheet
   with a `Leads` tab and header row `created_at,id,contact_email,
   organization,priority_score,lead_tier,route,mode,alert_status`;
   in Google Cloud create a service account, enable the Sheets API,
   download its JSON key; share the sheet with the service account's
   `client_email` as Editor; in Render set `GOOGLE_SHEETS_LEAD_LOG_ID`
   to the spreadsheet ID and `GOOGLE_SERVICE_ACCOUNT_JSON` to the key
   JSON, then Save, rebuild, and deploy. Webhook mode takes
   precedence when both are configured. Note: an API key alone
   cannot write to a private sheet, and OAuth refresh tokens need
   the same file handling as a service-account key, so neither is
   supported.
3. **Override / outcome loop (recording live in production, manual use):**
   `POST /api/v1/leads/{id}/outcome` (admin, `LEADS_API_KEY`) records
   Juice's `won` / `lost` / `override` call per lead, with optional
   note and `value_usd`. Events are append-only in Neon
   `lead_outcomes`; latest fields (`outcome_status`, `outcome_at`,
   `outcome_history`, last 20) merge onto the lead record and show in
   admin read-back. `GET /api/v1/lead-scoring/outcomes` (admin)
   summarizes counts, win rate, and won value. Recording is manual
   in production. Learn feedback v1 is live in production: `GET /api/v1/lead-scoring/learn-report`
   (admin) aggregates latest outcomes by tier, score band
   (0-59 / 60-99 / 100-149 / 150+), and route, with override rate
   and suggested scoring-weight adjustments gated on minimum
   samples (5 decided per segment, 10 overall). It is report-only:
   `auto_tuning` is always false and no suggestion is ever
   auto-applied; Juice decides and edits weights by hand. Tuning
   proposals (partial): `GET /api/v1/lead-scoring/learn-proposals`
   (admin) turns per-rule won/lost evidence into capped (+/-5)
   weight proposals with counts, effect, and confidence; gates
   100/60/4.50x and caps are never proposed for change, human
   approval is required, and the endpoint applies nothing.
   Automatic tuning remains Planned. Re-score is free (pure function).
4. **Proposal draft approval loop (live in production):** >=100-pt enterprise leads clearing the 4.50x multiplier
   gate (outside quarantine; a quarantine-approved enterprise lead
   gets its draft at review time) receive a deterministic,
   draft-only `proposal_draft` record on the lead
   (`pending_approval`, version 1, body kept per version). Admin
   `GET /api/v1/leads/{id}/proposal-draft` reads it;
   `POST /api/v1/leads/{id}/proposal-draft/decision` (`LEADS_API_KEY`)
   records Juice's `approve` / `revise` / `reject` with an optional
   note (required for revise, which regenerates the draft as a new
   version and returns it to `pending_approval`). Approve/reject
   require `pending_approval` (409 otherwise). Events are
   append-only in Neon `proposal_draft_events`. Zero-trust is
   preserved: `approve` only marks the draft `approved_to_send`
   (`outbound_sent` always false) -- no outbound message is sent by
   this code; Juice sends manually.
5. **Data store (done for leads):** Neon Postgres lead store is live
   (above). Remaining Phase-2 work: Signal/ScoreEvent tables and
   pgvector when signal volume justifies it; never a second truth.
6. **Quarantine / human review (live in production):**
   any one risk signal holds the lead in the `quarantine` tier /
   `human-review` queue with alerts suppressed and no proposal draft:
   disposable email domain (small conservative list in
   `backend/lead_scoring.py`), missing organization **and** role, or
   repeat spam velocity (3+ prior briefs from the same email inside
   24h, server-observed). Score is unchanged and the pre-quarantine
   route is preserved on the record (`pre_quarantine_route`,
   `quarantine_reasons`). Admins list held leads at
   `GET /api/v1/lead-scoring/quarantine` and decide via
   `POST /api/v1/leads/{id}/review` (`LEADS_API_KEY`): `approve`
   restores the pre-quarantine route and fires the enterprise alert
   if that route is enterprise; `reject` keeps quarantine. The
   submitter still gets the HustleHack resources door. Remaining
   abuse work: rate-limit public intake per IP/email domain; extend
   the disposable-domain list from observed abuse only.
7. **Admin summary / State of the Union (live in production):** `GET /api/v1/lead-scoring/summary` (admin,
   `LEADS_API_KEY`, fail-closed) returns counts only over merged
   lead records (Neon durable store plus fallback copies, cap
   1000): last-24h / last-7d volume by tier, route, and quarantine
   status, pending quarantine-review and proposal-draft queues,
   recorded outcomes (counts, win rate, won value), and alert /
   Sheets-log delivery status counts. No PII (email, organization,
   query, notes, draft bodies) is included, so the daily State of
   the Union can quote it directly.
8. **Manual nurture branches (built, partial):** warm 60-99 leads
   become due for manual follow-up 48 hours after their brief when
   no won/lost outcome is recorded and they are outside quarantine;
   only the newest brief per contact email queues, so a nurture
   re-score supersedes older records. Admin
   `GET /api/v1/lead-scoring/nurture-queue` (`LEADS_API_KEY`) lists
   due leads oldest-first, each with a deterministic draft-only
   message and a suggested branch by score (`resource_nudge`
   60-69, `resource_plus_checkin` 70-84, `consult_invite` 85-99).
   `POST /api/v1/leads/{id}/nurture-decision` records Juice's
   `approve` / `reject`: approve only marks the draft
   `approved_to_send` (`outbound_sent` always false) -- no outbound
   message is sent by this code; Juice sends manually. Either
   decision removes the lead from the queue. Automated nurture
   sending/sequencing remains Planned (not built).

9. **Admin console summary (built in code, this PR):**
   `GET /api/v1/admin/console-summary` (admin, `LEADS_API_KEY`,
   fail-closed: 401 without the key, 503 until configured)
   aggregates the governed systems in one counts-only read:
   quarantine-review count, manual nurture due, proposal drafts
   pending, Learn tuning proposals pending, Sheets-log
   failed/queued/retryable counts, canvas gate posture
   (`publishable` always false, video/publish Planned), and public
   MCP read-only status/tool list, plus windows/outcomes/delivery
   from the admin summary and concrete next actions for non-empty
   queues. No PII is included; it applies and sends nothing.
   Sheets logging itself remains not verified live (webhook HTTP
   401, no row) -- the console reports `logging_verified_live:
   false` until Juice confirms a row landed and sets
   `SHEETS_LOGGING_VERIFIED_LIVE=true` in Render (a 2xx webhook
   status alone does not prove a row was appended).

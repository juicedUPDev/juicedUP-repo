# ejesse.com Release & Rollback Runbook

This runbook documents the verified, multi-layer rollback capability for **ejesse.com** (`hockhocking/juicedUP-repo` / `juicedUPDev/juicedUP-repo`), enabling recovery to the last working version in seconds across hosting platforms and Git.

## 1. Immutable Git Baseline Tags

| Tag | Commit SHA | Purpose |
| --- | --- | --- |
| `last-known-good` | Updated on every verified release | Rolling pointer to the latest smoke-tested production commit |
| `last-working-vercel-2026-07-07` | `1c2fd1d43125fff5c6af0c9a0ab5ebf709855e6b` | Historical last successful Vercel build prior to the 2026-07-08 `vercel.json` conflict |
| `pre-fix-2026-12-06` | `cc279875102f526df1a9af79e536ea6df19c3706` | Preserved pre-restoration `main` snapshot |

All verified releases are also recorded in [`.release/history.json`](../.release/history.json), and the running application exposes its active release metadata at:

- `GET /health` (`version`, `release_tag`, `git_sha`, `platform`, `last_known_good_tag`, `prompt_count`, `bundle_sha256`)
- `GET /api/release` (active release + rollback history ledger)

---

## 2. Inspect Current Status (Read-Only)

```bash
python3 scripts/rollback.py --mode status
python3 scripts/verify_live.py https://ejesse.com
```

---

## 3. Instant Hosting Rollbacks (Zero Rebuild)

All rollback commands default to **dry-run**. Pass `--execute` to apply the live rollback.

### Layer A — Render Instant Rollback (< 30s)

```bash
# Preview the previous live deploy that will be restored
RENDER_SERVICE_ID=<srv-id> python3 scripts/rollback.py --mode render

# Execute instant rollback to the previous live deploy
RENDER_SERVICE_ID=<srv-id> python3 scripts/rollback.py --mode render --execute

# Or roll back to a specific deploy ID
RENDER_SERVICE_ID=<srv-id> python3 scripts/rollback.py --mode render --deploy-id dep-xxxx --execute

# Verify restored live instance
python3 scripts/verify_live.py https://ejesse.com
```

### Layer B — Vercel Instant Edge Alias Rollback (< 10s)

```bash
# Preview target READY production deployment
python3 scripts/rollback.py --mode vercel --domain ejesse.com

# Execute instant alias cutover (requires active VERCEL_TOKEN)
python3 scripts/rollback.py --mode vercel --domain ejesse.com --execute

# Equivalent Vercel CLI command
vercel rollback <deployment-url-or-id>
```

---

## 4. Non-Destructive Git Rollback (Audit Trail Preserved)

Never force-push `main`. Create an auditable rollback branch restoring the exact tree of `last-known-good` (or any tag/SHA):

```bash
# Dry-run preview
python3 scripts/rollback.py --mode git --target-ref last-known-good

# Create rollback branch & commit
python3 scripts/rollback.py --mode git --target-ref last-known-good --execute

# Push & open PR
git push -u origin <rollback-branch>
gh pr create --base main --head <rollback-branch> --title "revert: restore last-known-good"
```

---

## 5. One-Click GitHub Actions Rollback

Open **Actions → Emergency Rollback to Last Working Version → Run workflow**:
1. Choose `target_platform`: `render`, `vercel`, or `git-revert-pr`.
2. Keep `target_ref` at `last-known-good` (or provide a specific deploy ID / git tag).
3. Run once with `dry_run: true` to confirm the target, then `dry_run: false` to execute and run automated post-rollback smoke verification.

---

## 6. Hosting Failover (Vercel HTTP 402 `Deployment Paused` → Render)

If Vercel blocks or pauses deployments (`HTTP 402 Deployment Paused`), traffic can cut over cleanly to the Render service (`render.yaml`) via IONOS DNS:

1. In IONOS DNS for `ejesse.com`:
   - Update apex `@` `A` record from `76.76.21.21` (Vercel) to the Render static IP shown in Render Custom Domains (`216.24.57.1`).
   - Update `www` to a `CNAME` pointing to `<service-slug>.onrender.com`.
2. Verify HTTPS certificate issuance and run:
   ```bash
   python3 scripts/verify_live.py https://ejesse.com
   ```
3. To revert DNS back to Vercel after unblocking, restore `@` `A 76.76.21.21` and `www` `CNAME cname.vercel-dns.com`.

---

## 7. CubeUI Console Snapshots (Selection-Restore Only)

Operator Air-Gap snapshots (`POST /api/v1/console/snapshots/admin`,
`GET /api/v1/console/snapshots/admin`,
`POST /api/v1/console/snapshots/admin/{id}/restore-selection`, all
guarded by the separate `ROLLBACK_API_KEY`) persist in Neon Postgres
(`console_snapshots` table) when `DATABASE_URL` is configured, so they
survive restarts/redeploys; without it they fall back to process memory
and are labeled `storage: memory`, `durable: false`. Retention is the
newest 16 operator snapshots.

A snapshot records a console selection (reactor, allotrope, staged
elements, bundle hashes). Restoring one replays that selection only
(`true_rollback: false`) — it does not roll back synced card data,
shared state, or hosting. True release rollback remains Layer 2
(sections 3–5 above) with its dry-run preview and explicit target.

# CI tests

## Why unit tests were not running in CI

`.github/workflows/cicd.yml` already defines a `test` job
(`pytest tests/unit/` + `tests/integration/`), but it declared
`needs: lint-and-format`. The repo-wide Lint & Format baseline was red
(black/isort/flake8 over `backend/ src/ scripts/ tests/`), so the test
job — and the `security-scan` job, which had the same gate — was
skipped on every PR. Tests only ever ran locally.

Two fixes:

1. **This PR:** `httpx` added to `requirements-dev.txt`.
   `fastapi.testclient.TestClient` (used across `tests/unit/`) requires
   httpx; without it pytest collection fails before any test runs.
2. **Manual workflow edit (needs repo admin):** the Muse GitHub App
   does not have the `workflows` permission, so it cannot push changes
   under `.github/workflows/` (403 on both push and contents API).
   In `.github/workflows/cicd.yml`, delete the `needs: lint-and-format`
   line from both the `test` and `security-scan` jobs. Lint still
   reports as its own check, and `deploy-and-verify` still requires
   `[lint-and-format, test, security-scan]`, so nothing deploys on a
   red lint — tests and security just stop being held hostage by it.

## Update 2026-12-28

The repo-wide lint cleanup landed in scoped passes (lead modules,
tests + `backend/app.py`, intake complexity refactor, final sweep),
so Lint & Format is expected green and the `needs: lint-and-format`
gate should no longer skip the test/security jobs — the manual
workflow edit above is now optional decoupling, not a prerequisite.
The first PR after the cleanup is the check of record: confirm Lint
& Format passes and Run Tests / Security Scan actually execute
instead of showing skipped.

## Expected result

- PRs show three checks: Lint & Format, Run Tests & Config
  Validation, and Security Scan.
- A green test check then means the unit suite actually collected and
  passed in CI, not merely that it was skipped.

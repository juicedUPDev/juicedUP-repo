"""Direct Google Sheets lead log: mocked HTTP, no network."""

import json
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from backend.lead_sheets_log import (  # noqa: E402
    append_lead_to_sheet,
    build_row,
    configured,
    idempotency_key,
    initial_status,
)

RECORD = {
    "id": "c_test123",
    "created_at": "2026-12-27T21:30:00Z",
    "contact_email": "lead@example.com",
    "organization": "Acme",
    "priority_score": 110,
    "lead_tier": "enterprise-priority",
    "route_band": "enterprise",
    "route_url": "/consult",
    "mode": "postgres",
    "alert_status": "queued",
}
ENV = {
    "GOOGLE_SHEETS_LEAD_LOG_ID": "sheet-abc",
    "GOOGLE_SERVICE_ACCOUNT_JSON": json.dumps(
        {"type": "service_account", "client_email": "sa@example.com"}
    ),
}


def test_unconfigured_is_noop():
    assert configured({}) is False
    assert initial_status({}) == "not_configured"
    calls = []
    outcome = append_lead_to_sheet(
        RECORD, env={}, http_post=lambda *a: calls.append(a) or 200
    )
    assert outcome["sheets_log_status"] == "not_configured"
    assert outcome["sheets_log_attempts"] == 0
    assert calls == []


def test_append_payload_and_user_agent():
    seen = {}

    def fake_post(url, body, headers):
        seen.update(url=url, body=json.loads(body), headers=headers)
        return 200

    outcome = append_lead_to_sheet(
        RECORD,
        env=ENV,
        http_post=fake_post,
        token_provider=lambda info: "tok-123",
    )
    assert outcome["sheets_log_status"] == "sent"
    assert outcome["sheets_log_error"] is None
    assert outcome["sheets_log_attempts"] == 1
    assert outcome["sheets_log_idempotency_key"] == "sheets-log:c_test123"
    assert "spreadsheets/sheet-abc/values/Leads%21A%3AI:append" in seen["url"]
    assert "valueInputOption=RAW" in seen["url"]
    assert seen["headers"]["Authorization"] == "Bearer tok-123"
    assert seen["headers"]["User-Agent"] == "ejesse-lead-sheets-log/1.0"
    assert seen["body"]["values"] == [build_row(RECORD)]
    assert seen["body"]["values"][0][1] == "c_test123"
    assert seen["body"]["values"][0][4] == 110


def test_failure_logged_not_raised(caplog):
    def boom(url, body, headers):
        raise RuntimeError("network down")

    with caplog.at_level(logging.WARNING, logger="backend.lead_sheets_log"):
        outcome = append_lead_to_sheet(
            RECORD,
            env=ENV,
            http_post=boom,
            token_provider=lambda info: "tok",
        )
    assert outcome["sheets_log_status"] == "failed"
    assert outcome["sheets_log_error"]
    assert "c_test123" in caplog.text
    assert "lead@example.com" not in caplog.text  # no PII in logs


def test_http_error_status_is_failure():
    outcome = append_lead_to_sheet(
        RECORD,
        env=ENV,
        http_post=lambda *a: 403,
        token_provider=lambda info: "tok",
    )
    assert outcome["sheets_log_status"] == "failed"
    assert outcome["sheets_log_error"]


WEBHOOK_ENV = {
    "GOOGLE_SHEETS_WEBHOOK_URL": "https://script.google.com/macros/s/abc/exec",
    "GOOGLE_SHEETS_WEBHOOK_TOKEN": "test-token-123",
}


def test_webhook_configured_without_service_account():
    assert configured(WEBHOOK_ENV) is True
    assert initial_status(WEBHOOK_ENV) == "queued"
    # token alone / url alone is not enough
    assert configured({"GOOGLE_SHEETS_WEBHOOK_TOKEN": "x"}) is False
    assert (
        configured({"GOOGLE_SHEETS_WEBHOOK_URL": "https://script.google.com/x"})
        is False
    )
    # non-https rejected
    assert (
        configured(
            {
                "GOOGLE_SHEETS_WEBHOOK_URL": "http://x.test",
                "GOOGLE_SHEETS_WEBHOOK_TOKEN": "t",
            }
        )
        is False
    )


def test_webhook_payload_token_and_row():
    seen = {}

    def fake_post(url, body, headers):
        seen.update(url=url, body=json.loads(body), headers=headers)
        return 200

    outcome = append_lead_to_sheet(RECORD, env=WEBHOOK_ENV, http_post=fake_post)
    assert outcome["sheets_log_status"] == "sent"
    assert outcome["sheets_log_error"] is None
    assert outcome["sheets_log_attempts"] == 1
    assert outcome["sheets_log_idempotency_key"] == "sheets-log:c_test123"
    assert seen["url"] == WEBHOOK_ENV["GOOGLE_SHEETS_WEBHOOK_URL"]
    assert seen["body"]["token"] == "test-token-123"
    assert seen["body"]["row"] == build_row(RECORD)
    assert seen["body"]["lead_id"] == "c_test123"
    assert seen["body"]["idempotency_key"] == idempotency_key(RECORD)
    assert seen["headers"]["X-Idempotency-Key"] == "sheets-log:c_test123"
    assert seen["headers"]["User-Agent"] == "ejesse-lead-sheets-log/1.0"


def test_webhook_preferred_over_service_account():
    env = dict(ENV, **WEBHOOK_ENV)
    urls = []
    outcome = append_lead_to_sheet(
        RECORD,
        env=env,
        http_post=lambda u, b, h: urls.append(u) or 200,
        token_provider=lambda info: "tok",
    )
    assert outcome["sheets_log_status"] == "sent"
    assert outcome["sheets_log_error"] is None
    assert outcome["sheets_log_attempts"] == 1
    assert outcome["sheets_log_idempotency_key"] == "sheets-log:c_test123"
    assert urls == [WEBHOOK_ENV["GOOGLE_SHEETS_WEBHOOK_URL"]]


def test_webhook_failure_logged_not_raised(caplog):
    with caplog.at_level(logging.WARNING, logger="backend.lead_sheets_log"):
        outcome = append_lead_to_sheet(
            RECORD, env=WEBHOOK_ENV, http_post=lambda *a: 403
        )
    assert outcome["sheets_log_status"] == "failed"
    assert outcome["sheets_log_error"]
    assert "c_test123" in caplog.text
    assert "test-token-123" not in caplog.text  # secret never logged
    assert "lead@example.com" not in caplog.text


def test_retry_attempts_increment_and_key_stable():
    record = dict(RECORD, sheets_log_attempts=2, sheets_log_status="failed")
    seen = []
    outcome = append_lead_to_sheet(
        record,
        env=WEBHOOK_ENV,
        http_post=lambda u, b, h: seen.append(json.loads(b)) or 401,
    )
    assert outcome["sheets_log_status"] == "failed"
    assert outcome["sheets_log_attempts"] == 3
    assert outcome["sheets_log_error"] == "RuntimeError: Sheets webhook HTTP 401"
    assert outcome["sheets_log_attempted_at"]
    # Same key on every retry: receiver dedupes, no duplicate row.
    assert seen[0]["idempotency_key"] == idempotency_key(RECORD)
    assert outcome["sheets_log_idempotency_key"] == seen[0]["idempotency_key"]
    assert "test-token-123" not in outcome["sheets_log_error"]

"""Phase 2: >=100-pt enterprise lead alerts (webhook + email, fail-visible)."""

from __future__ import annotations

import hashlib
import hmac
import json
import sys
from pathlib import Path

from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[2]
for candidate in (str(REPO_ROOT), str(REPO_ROOT / "backend")):
    if candidate not in sys.path:
        sys.path.insert(0, candidate)

from backend.app import app  # noqa: E402
from backend.lead_alerts import dispatch_alert  # noqa: E402
from backend.routes import v1 as v1_routes  # noqa: E402

client = TestClient(app)

RECORD = {
    "id": "c_alert123",
    "created_at": "2026-12-25T16:30:00Z",
    "priority_score": 105,
    "enterprise_threshold": 100,
    "lead_tier": "enterprise-priority",
    "route_url": "/consult",
    "escalation_queue": "b2b-escalation",
    "organization": "Acme Enterprise AI",
    "contact_email": "vp-eng@acme-enterprise.ai",
    "role": "VP Engineering",
    "topic": "Security & Governance",
    "query": "Private deployment across squads",
    "score_breakdown": [
        {"rule_id": "intent.brief_submitted", "points": 25, "explanation": "Brief"}
    ],
    "multiplier_gate": "not_evaluated",
    "proposal_draft_allowed": False,
}

ENTERPRISE_PAYLOAD = {
    "topic": "Security & Governance",
    "query": (
        "We need private 389-prompt SST vault deployment, Gemini 4 migration, "
        "and Antigravity SDK 9-tier policy hooks across 12 engineering squads."
    ),
    "contact_email": "vp-eng@acme-enterprise.ai",
    "organization": "Acme Enterprise AI",
    "source_prompt_id": "meta.gem-arch-001",
}

NO_SLEEP = lambda _seconds: None  # noqa: E731


def test_not_configured_is_visible_not_silent():
    result = dispatch_alert(RECORD, env={}, sleep=NO_SLEEP)
    assert result["alert_status"] == "not_configured"
    assert "LEAD_ALERT_WEBHOOK_URL" in result["alert_detail"]


def test_webhook_sends_signed_payload():
    seen = {}

    def fake_post(url, body, headers):
        seen.update(url=url, body=body, headers=headers)
        return 200

    env = {
        "LEAD_ALERT_WEBHOOK_URL": "https://hooks.example.test/lead",
        "LEAD_ALERT_WEBHOOK_SECRET": "test-secret",
    }
    result = dispatch_alert(RECORD, env=env, http_post=fake_post, sleep=NO_SLEEP)
    assert result["alert_status"] == "sent"
    assert result["alert_attempts"] == 1
    assert result["alerted_at"]
    payload = json.loads(seen["body"])
    assert payload["event"] == "lead.enterprise_threshold_crossed"
    assert payload["priority_score"] == 105
    assert payload["contact_email"] == "vp-eng@acme-enterprise.ai"
    # IFTTT simple-trigger ingredients, no filter code required.
    assert payload["value1"] == "105 pts enterprise lead — Acme Enterprise AI"
    assert payload["value2"].startswith("vp-eng@acme-enterprise.ai")
    assert payload["value3"].startswith("Security & Governance:")
    expected = hmac.new(b"test-secret", seen["body"], hashlib.sha256).hexdigest()
    assert seen["headers"]["X-Ejesse-Signature"] == f"sha256={expected}"


def test_webhook_retries_then_surfaces_failure():
    calls = {"n": 0}

    def flaky_post(url, body, headers):
        calls["n"] += 1
        return 500

    env = {"LEAD_ALERT_WEBHOOK_URL": "https://hooks.example.test/lead"}
    result = dispatch_alert(RECORD, env=env, http_post=flaky_post, sleep=NO_SLEEP)
    assert calls["n"] == 3
    assert result["alert_status"] == "failed"
    assert result["alert_channels"][0]["error"] == "HTTP 500"


def test_email_channel_sends_actionable_alert():
    sent = {}

    def fake_smtp(env, message):
        sent["subject"] = message["Subject"]
        sent["to"] = message["To"]
        sent["reply_to"] = message["Reply-To"]
        sent["body"] = message.get_content()

    env = {
        "LEAD_ALERT_EMAIL_TO": "juice@example.test",
        "SMTP_HOST": "smtp.example.test",
        "SMTP_USER": "alerts@example.test",
        "SMTP_PASSWORD": "not-a-real-password",
    }
    result = dispatch_alert(RECORD, env=env, smtp_send=fake_smtp, sleep=NO_SLEEP)
    assert result["alert_status"] == "sent"
    assert "105 pts" in sent["subject"]
    assert sent["reply_to"] == "vp-eng@acme-enterprise.ai"
    assert "b2b-escalation" in sent["body"]


def test_enterprise_intake_queues_and_records_alert_outcome(monkeypatch):
    for name in (
        "LEAD_ALERT_WEBHOOK_URL",
        "LEAD_ALERT_EMAIL_TO",
        "SMTP_HOST",
    ):
        monkeypatch.delenv(name, raising=False)
    res = client.post("/api/v1/consultations", json=ENTERPRISE_PAYLOAD)
    assert res.status_code == 201
    body = res.json()
    assert body["priority_score"] >= 100
    assert body["alert_status"] == "queued"
    # Alert dispatch runs in a daemon thread; wait for it to record.
    import time as _time

    for _ in range(100):
        if v1_routes.CONSULTATIONS[body["id"]].get("alert_status") != "queued":
            break
        _time.sleep(0.05)
    # Background task ran under TestClient: outcome recorded, fail-visible.
    stored = v1_routes.CONSULTATIONS[body["id"]]
    assert stored["alert_status"] == "not_configured"
    assert stored["alert_detail"]


def test_below_threshold_never_alerts():
    res = client.post(
        "/api/v1/consultations",
        json={
            "topic": "performance",
            "query": "Optimize prompt latency",
            "organization": "Acme",
        },
    )
    assert res.status_code == 201
    assert res.json()["alert_status"] == "not_required"


def test_alerts_queue_is_admin_only(monkeypatch):
    monkeypatch.setenv("LEADS_API_KEY", "test-leads-key")
    assert client.get("/api/v1/lead-scoring/alerts").status_code == 401
    ok = client.get(
        "/api/v1/lead-scoring/alerts", headers={"X-API-Key": "test-leads-key"}
    )
    assert ok.status_code == 200
    body = ok.json()
    assert "configured_channels" in body
    assert all(item["priority_score"] >= 100 for item in body["data"])


def test_smtp_password_whitespace_is_stripped(monkeypatch):
    """Google shows app passwords grouped with spaces; pasting them verbatim
    must not break SMTP login."""
    import backend.lead_alerts as la

    seen = {}

    class FakeSMTP:
        def __init__(self, host, port, timeout=None):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def starttls(self):
            pass

        def login(self, user, password):
            seen["password"] = password

        def send_message(self, message):
            pass

    monkeypatch.setattr(la.smtplib, "SMTP", FakeSMTP)
    from email.message import EmailMessage

    la._smtp_send(
        {
            "SMTP_HOST": "smtp.gmail.com",
            "SMTP_USER": "hustlehack@www.ejesse.com",
            "SMTP_PASSWORD": "abcd efgh ijkl mnop",
        },
        EmailMessage(),
    )
    assert seen["password"] == "abcdefghijklmnop"


def test_email_channel_prefers_resend_https(monkeypatch):
    import io

    import backend.lead_alerts as alerts

    captured = {}

    class FakeResp(io.BytesIO):
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def fake_urlopen(request, timeout=None):
        captured["url"] = request.full_url
        captured["auth"] = request.headers.get("Authorization")
        captured["ua"] = request.headers.get("User-agent")
        captured["body"] = json.loads(request.data)
        return FakeResp(b'{"id":"email_123"}')

    monkeypatch.setattr(alerts.urllib.request, "urlopen", fake_urlopen)
    env = {
        "LEAD_ALERT_EMAIL_TO": "juice@example.test",
        "RESEND_API_KEY": "re_test_key",
        "SMTP_HOST": "smtp.gmail.com",
    }
    result = dispatch_alert(RECORD, env=env, sleep=NO_SLEEP)
    assert result["alert_status"] == "sent"
    assert captured["url"] == "https://api.resend.com/emails"
    assert captured["auth"] == "Bearer re_test_key"
    assert captured["ua"] == "ejesse-lead-alerts/1.0"
    assert captured["body"]["to"] == ["juice@example.test"]
    assert "Enterprise lead" in captured["body"]["subject"]

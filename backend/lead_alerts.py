"""Enterprise lead alerts: fire when a lead crosses the >=100-pt gate.

Channels are configured by environment, never hard-coded:
  * Webhook:  LEAD_ALERT_WEBHOOK_URL (+ optional LEAD_ALERT_WEBHOOK_SECRET
    for an HMAC-SHA256 `X-Ejesse-Signature` header). Works with Zapier,
    IFTTT, Slack/Discord incoming webhooks, HubSpot workflows, etc.
  * Email:    LEAD_ALERT_EMAIL_TO + RESEND_API_KEY (HTTPS API, preferred;
    works where outbound SMTP ports are blocked, e.g. Render free tier;
    optional RESEND_FROM, default onboarding@resend.dev) or SMTP_HOST /
    SMTP_USER / SMTP_PASSWORD (+ optional SMTP_PORT, SMTP_FROM).

Design rules:
  * Alerts never block or fail intake. Dispatch runs in a background task
    and this module never raises.
  * Failure is visible, never silent: the result (sent / failed /
    not_configured, per-channel detail, attempt count) is recorded on the
    lead record and exposed to admins via GET /api/v1/lead-scoring/alerts.
  * Bounded retries (3 attempts, short backoff) with hard timeouts.
  * No new dependencies: urllib + smtplib from the standard library.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
import smtplib
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from email.message import EmailMessage
from typing import Any, Callable, Dict, List, Mapping, Optional

ALERT_EVENT = "lead.enterprise_threshold_crossed"
logger = logging.getLogger(__name__)
_MAX_ATTEMPTS = 3
_BACKOFF_SECONDS = (0.5, 1.5)
_HTTP_TIMEOUT = 5
_SMTP_TIMEOUT = 10


def build_alert_payload(record: Mapping[str, Any]) -> Dict[str, Any]:
    """Actionable alert payload for Juice's own destination systems."""
    org = record.get("organization") or "Unknown organization"
    contact = record.get("contact_email") or "no contact email"
    brief = (record.get("query") or "").strip()
    if len(brief) > 240:
        brief = brief[:237] + "..."
    return {
        # IFTTT "Receive a web request" ingredients (no filter code needed):
        # Value1 = headline, Value2 = contact, Value3 = brief excerpt.
        # Full structured payload follows for JSON-payload triggers.
        "value1": f"{record.get('priority_score')} pts enterprise lead — {org}",
        "value2": f"{contact} ({record.get('role') or 'role n/a'})",
        "value3": f"{record.get('topic')}: {brief}",
        "event": ALERT_EVENT,
        "lead_id": record.get("id"),
        "created_at": record.get("created_at"),
        "priority_score": record.get("priority_score"),
        "enterprise_threshold": record.get("enterprise_threshold", 100),
        "lead_tier": record.get("lead_tier"),
        "route_url": record.get("route_url"),
        "escalation_queue": record.get("escalation_queue"),
        "organization": record.get("organization"),
        "contact_email": record.get("contact_email"),
        "role": record.get("role"),
        "company_size": record.get("company_size"),
        "timeline": record.get("timeline"),
        "topic": record.get("topic"),
        "query": record.get("query"),
        "source_channel": record.get("source_channel"),
        "score_breakdown": record.get("score_breakdown", []),
        "value_multiplier": record.get("value_multiplier"),
        "multiplier_gate": record.get("multiplier_gate"),
        "proposal_draft_allowed": record.get("proposal_draft_allowed", False),
        "approval_required_for_outbound": True,
        "next_step": (
            "Human review in the b2b-escalation queue. Draft only if the "
            "4.50x gate clears; nothing sends without approval."
        ),
    }


def _http_post(url: str, body: bytes, headers: Dict[str, str]) -> int:
    # Webhook URL is operator-configured; refuse non-HTTPS schemes so a
    # misconfigured value can never turn urlopen into a file/custom read.
    if urllib.parse.urlparse(url).scheme != "https":
        raise ValueError("lead alert webhook URL must use https")
    request = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        # Scheme validated https above (Bandit B310).
        with urllib.request.urlopen(  # nosec B310
            request, timeout=_HTTP_TIMEOUT
        ) as response:
            return int(response.status)
    except urllib.error.HTTPError as exc:
        return int(exc.code)


def _send_webhook(
    payload: Dict[str, Any],
    env: Mapping[str, str],
    http_post: Callable[[str, bytes, Dict[str, str]], int],
    sleep: Callable[[float], None],
) -> Dict[str, Any]:
    url = (env.get("LEAD_ALERT_WEBHOOK_URL") or "").strip()
    body = json.dumps(payload, sort_keys=True).encode("utf-8")
    headers = {"Content-Type": "application/json", "X-Ejesse-Event": ALERT_EVENT}
    secret = (env.get("LEAD_ALERT_WEBHOOK_SECRET") or "").strip()
    if secret:
        signature = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
        headers["X-Ejesse-Signature"] = f"sha256={signature}"
    last_error = ""
    for attempt in range(1, _MAX_ATTEMPTS + 1):
        try:
            status = http_post(url, body, headers)
            if 200 <= status < 300:
                return {"channel": "webhook", "status": "sent", "attempts": attempt}
            last_error = f"HTTP {status}"
        except Exception as exc:  # network/DNS/timeout: retry, then surface
            last_error = f"{type(exc).__name__}: {exc}"[:200]
        if attempt < _MAX_ATTEMPTS:
            sleep(_BACKOFF_SECONDS[attempt - 1])
    return {
        "channel": "webhook",
        "status": "failed",
        "attempts": _MAX_ATTEMPTS,
        "error": last_error,
    }


def _smtp_send(env: Mapping[str, str], message: EmailMessage) -> None:
    host = (env.get("SMTP_HOST") or "").strip()
    port = int(env.get("SMTP_PORT") or 587)
    user = (env.get("SMTP_USER") or "").strip()
    # Google displays app passwords grouped with spaces; accept either form.
    password = "".join((env.get("SMTP_PASSWORD") or "").split())
    with smtplib.SMTP(host, port, timeout=_SMTP_TIMEOUT) as server:
        server.starttls()
        if user:
            server.login(user, password)
        server.send_message(message)


def _send_email(
    payload: Dict[str, Any],
    env: Mapping[str, str],
    smtp_send: Callable[[Mapping[str, str], EmailMessage], None],
    sleep: Callable[[float], None],
) -> Dict[str, Any]:
    to_addr = (env.get("LEAD_ALERT_EMAIL_TO") or "").strip()
    org = payload.get("organization") or "Unknown organization"
    subject = f"[ejesse] Enterprise lead {payload.get('priority_score')} pts — {org}"
    why = "\n".join(
        f"  {e.get('points', 0):+d} {e.get('explanation', '')}"
        for e in payload.get("score_breakdown", [])
    )
    body = (
        "A lead crossed the >=100-pt enterprise gate on ejesse.com.\n\n"
        f"Lead: {payload.get('lead_id')}  Score: {payload.get('priority_score')} pts\n"
        f"Organization: {org}\n"
        f"Contact: {payload.get('contact_email') or 'not provided'}"
        f"  Role: {payload.get('role') or '-'}\n"
        f"Company size: {payload.get('company_size') or '-'}"
        f"  Timeline: {payload.get('timeline') or '-'}\n"
        f"Topic: {payload.get('topic')}\n"
        f"Brief: {payload.get('query')}\n\n"
        f"Why this score:\n{why}\n\n"
        f"Multiplier gate: {payload.get('multiplier_gate')}"
        f"  Proposal draft allowed: {payload.get('proposal_draft_allowed')}\n"
        "Next: human review in the b2b-escalation queue. Nothing sends "
        "without your approval.\n"
    )
    if (env.get("RESEND_API_KEY") or "").strip():
        return _send_email_resend(payload, env, subject, body, sleep)
    from_addr = (env.get("SMTP_FROM") or env.get("SMTP_USER") or "").strip()
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = from_addr
    message["To"] = to_addr
    if payload.get("contact_email"):
        message["Reply-To"] = str(payload["contact_email"])
    message.set_content(body)
    last_error = ""
    for attempt in range(1, _MAX_ATTEMPTS + 1):
        try:
            smtp_send(env, message)
            return {"channel": "email", "status": "sent", "attempts": attempt}
        except Exception as exc:
            last_error = f"{type(exc).__name__}: {exc}"[:200]
        if attempt < _MAX_ATTEMPTS:
            sleep(_BACKOFF_SECONDS[attempt - 1])
    return {
        "channel": "email",
        "status": "failed",
        "attempts": _MAX_ATTEMPTS,
        "error": last_error,
    }


def _send_email_resend(payload, env, subject, body, sleep):
    """Email via Resend HTTPS API (port 443; SMTP ports may be blocked)."""
    api_key = (env.get("RESEND_API_KEY") or "").strip()
    to_addr = (env.get("LEAD_ALERT_EMAIL_TO") or "").strip()
    from_addr = (env.get("RESEND_FROM") or "onboarding@resend.dev").strip()
    data = {
        "from": from_addr,
        "to": [to_addr],
        "subject": subject,
        "text": body,
    }
    if payload.get("contact_email"):
        data["reply_to"] = str(payload["contact_email"])
    request = urllib.request.Request(
        "https://api.resend.com/emails",
        data=json.dumps(data).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
            # Resend sits behind Cloudflare, which 403s (error 1010)
            # requests with the default Python-urllib user agent.
            "User-Agent": "ejesse-lead-alerts/1.0",
        },
        method="POST",
    )
    last_error = ""
    for attempt in range(1, _MAX_ATTEMPTS + 1):
        try:
            # Fixed https://api.resend.com URL above (Bandit B310).
            with urllib.request.urlopen(  # nosec B310
                request, timeout=_HTTP_TIMEOUT
            ) as resp:
                if 200 <= int(resp.status) < 300:
                    return {"channel": "email", "status": "sent", "attempts": attempt}
                last_error = f"HTTP {resp.status}"
        except urllib.error.HTTPError as exc:
            detail = exc.read()[:160].decode("utf-8", "replace")
            last_error = f"HTTP {exc.code}: {detail}"[:200]
        except Exception as exc:
            last_error = f"{type(exc).__name__}: {exc}"[:200]
        if attempt < _MAX_ATTEMPTS:
            sleep(_BACKOFF_SECONDS[attempt - 1])
    return {
        "channel": "email",
        "status": "failed",
        "attempts": _MAX_ATTEMPTS,
        "error": last_error,
    }


def configured_channels(env: Mapping[str, str]) -> List[str]:
    channels = []
    if (env.get("LEAD_ALERT_WEBHOOK_URL") or "").strip():
        channels.append("webhook")
    if (env.get("LEAD_ALERT_EMAIL_TO") or "").strip() and (
        (env.get("RESEND_API_KEY") or "").strip()
        or (env.get("SMTP_HOST") or "").strip()
    ):
        channels.append("email")
    return channels


def dispatch_alert(
    record: Mapping[str, Any],
    env: Optional[Mapping[str, str]] = None,
    http_post: Optional[Callable[[str, bytes, Dict[str, str]], int]] = None,
    smtp_send: Optional[Callable[[Mapping[str, str], EmailMessage], None]] = None,
    sleep: Callable[[float], None] = time.sleep,
) -> Dict[str, Any]:
    """Dispatch one enterprise alert. Never raises; result is recordable."""
    env = os.environ if env is None else env
    channels = configured_channels(env)
    if not channels:
        return {
            "alert_status": "not_configured",
            "alert_channels": [],
            "alert_attempts": 0,
            "alerted_at": None,
            "alert_detail": (
                "No alert channel configured: set LEAD_ALERT_WEBHOOK_URL "
                "or LEAD_ALERT_EMAIL_TO + RESEND_API_KEY/SMTP_* in the deploy environment."
            ),
        }
    payload = build_alert_payload(record)
    results: List[Dict[str, Any]] = []
    if "webhook" in channels:
        results.append(_send_webhook(payload, env, http_post or _http_post, sleep))
    if "email" in channels:
        results.append(_send_email(payload, env, smtp_send or _smtp_send, sleep))
    for r in results:
        logger.info(
            "lead alert %s channel=%s status=%s attempts=%s error=%s",
            record.get("id"),
            r["channel"],
            r["status"],
            r["attempts"],
            r.get("error", ""),
        )
    sent = [r for r in results if r["status"] == "sent"]
    return {
        "alert_status": "sent" if sent else "failed",
        "alert_channels": results,
        "alert_attempts": sum(r["attempts"] for r in results),
        "alerted_at": (
            datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
            if sent
            else None
        ),
        "alert_detail": (
            "Delivered via " + ", ".join(r["channel"] for r in sent)
            if sent
            else "All configured channels failed; see alert_channels."
        ),
    }

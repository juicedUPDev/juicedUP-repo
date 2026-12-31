"""Direct Google Sheets lead log: replaces the broken IFTTT applet.

Optional and off unless configured in the deploy environment.
Preferred mode (no key file to download/paste): Apps Script webhook
  * GOOGLE_SHEETS_WEBHOOK_URL      deployed Apps Script web-app URL
  * GOOGLE_SHEETS_WEBHOOK_TOKEN    shared secret Juice invents; also
                                   pasted into the script (docs/LEAD_SCORING.md)
Alternative mode: Sheets API with a service account
  * GOOGLE_SHEETS_LEAD_LOG_ID      spreadsheet ID to append to
  * GOOGLE_SERVICE_ACCOUNT_JSON    service-account key JSON (inline), or
  * GOOGLE_SERVICE_ACCOUNT_PATH / FIREBASE_CREDENTIALS_PATH
                                   path to that key file (existing pattern)
  * GOOGLE_SHEETS_LEAD_LOG_RANGE   optional, default "Leads!A:I"

Design rules (same as lead_alerts):
  * Never blocks or fails intake; dispatch runs in a daemon thread and
    this module never raises.
  * Unconfigured is an explicit no-op: status "not_configured", no
    credential lookup, no ambient application-default credentials.
  * HTTPS Sheets API via urllib, explicit User-Agent, hard timeout.
  * Failures are logged with the lead id only (no email/org/PII).
"""

from __future__ import annotations

import json
import logging
import os
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Mapping, Optional

logger = logging.getLogger(__name__)
_HTTP_TIMEOUT = 5
_USER_AGENT = "ejesse-lead-sheets-log/1.0"
_SCOPE = "https://www.googleapis.com/auth/spreadsheets"
_DEFAULT_RANGE = "Leads!A:I"
HEADER = [
    "created_at",
    "id",
    "contact_email",
    "organization",
    "priority_score",
    "lead_tier",
    "route",
    "mode",
    "alert_status",
]


def _credentials_info(env: Mapping[str, str]) -> Optional[Dict[str, Any]]:
    raw = (env.get("GOOGLE_SERVICE_ACCOUNT_JSON") or "").strip()
    if raw:
        try:
            info = json.loads(raw)
        except ValueError:
            logger.warning("sheets lead log: GOOGLE_SERVICE_ACCOUNT_JSON invalid JSON")
            return None
        if not isinstance(info, dict):
            logger.warning("sheets lead log: GOOGLE_SERVICE_ACCOUNT_JSON not an object")
            return None
        return info
    for key in ("GOOGLE_SERVICE_ACCOUNT_PATH", "FIREBASE_CREDENTIALS_PATH"):
        path = (env.get(key) or "").strip()
        if path and os.path.isfile(path):
            try:
                with open(path, encoding="utf-8") as handle:
                    info = json.load(handle)
            except (OSError, ValueError):
                return None
            return info if isinstance(info, dict) else None
    return None


def _webhook_config(env: Mapping[str, str]) -> Optional[tuple]:
    url = (env.get("GOOGLE_SHEETS_WEBHOOK_URL") or "").strip()
    token = (env.get("GOOGLE_SHEETS_WEBHOOK_TOKEN") or "").strip()
    if url and token and urllib.parse.urlparse(url).scheme == "https":
        return (url, token)
    return None


def configured(env: Optional[Mapping[str, str]] = None) -> bool:
    env = os.environ if env is None else env
    if _webhook_config(env):
        return True
    return bool(
        (env.get("GOOGLE_SHEETS_LEAD_LOG_ID") or "").strip() and _credentials_info(env)
    )


def initial_status(env: Optional[Mapping[str, str]] = None) -> str:
    return "queued" if configured(env) else "not_configured"


def idempotency_key(record: Mapping[str, Any]) -> str:
    """Stable per-lead key: retries of one lead carry the same key.

    The Apps Script receiver dedupes on it (docs/LEAD_SCORING.md), so
    an admin retry after a timeout/401 cannot append a second row for
    a lead whose first append actually landed.
    """
    return f"sheets-log:{record.get('id') or 'unknown'}"


def _attempts(record: Mapping[str, Any]) -> int:
    try:
        return max(0, int(record.get("sheets_log_attempts") or 0))
    except (TypeError, ValueError):
        return 0


def _outcome(
    record: Mapping[str, Any], status: str, error: Optional[str] = None
) -> Dict[str, Any]:
    """Persistable outcome: status + sanitized error + attempt count."""
    return {
        "sheets_log_status": status,
        "sheets_log_error": error,
        "sheets_log_attempts": _attempts(record) + 1,
        "sheets_log_attempted_at": datetime.now(timezone.utc).isoformat(),
        "sheets_log_idempotency_key": idempotency_key(record),
    }


def _safe_error(exc: Exception, secret: str = "") -> str:
    """Error text safe to persist/log: no secret, no PII, bounded."""
    text = f"{type(exc).__name__}: {exc}"
    if secret:
        text = text.replace(secret, "[redacted]")
    return text[:300]


def build_row(record: Mapping[str, Any]) -> List[Any]:
    route = record.get("route_band") or ""
    if record.get("route_url"):
        route = f"{route} {record['route_url']}".strip()
    return [
        record.get("created_at") or "",
        record.get("id") or "",
        record.get("contact_email") or "",
        record.get("organization") or "",
        record.get("priority_score", 0),
        record.get("lead_tier") or "",
        route,
        record.get("mode") or "",
        record.get("alert_status") or "",
    ]


def _access_token(info: Dict[str, Any]) -> str:
    # Lazy import: google-auth ships with firebase-admin/google-genai,
    # but intake must not pay for it when Sheets logging is off.
    from google.auth.transport.requests import Request
    from google.oauth2 import service_account

    creds = service_account.Credentials.from_service_account_info(info, scopes=[_SCOPE])
    creds.refresh(Request())
    return str(creds.token)


class _PostRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Apps Script web apps answer POST with a 302 to a result URL.

    urllib refuses POST redirects by default; follow 301/302/303 as GET
    (the row append already happened server-side before the redirect).
    """

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if code in (301, 302, 303) and req.get_method() == "POST":
            return urllib.request.Request(
                newurl, headers={"User-Agent": _USER_AGENT}, method="GET"
            )
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _http_post(url: str, body: bytes, headers: Dict[str, str]) -> int:
    if urllib.parse.urlparse(url).scheme != "https":
        raise ValueError("Sheets log URL must use https")
    request = urllib.request.Request(url, data=body, headers=headers, method="POST")
    opener = urllib.request.build_opener(_PostRedirectHandler)
    try:
        with opener.open(request, timeout=_HTTP_TIMEOUT) as response:
            return int(response.status)
    except urllib.error.HTTPError as exc:
        return int(exc.code)


def append_lead_to_sheet(
    record: Mapping[str, Any],
    env: Optional[Mapping[str, str]] = None,
    http_post: Optional[Callable[[str, bytes, Dict[str, str]], int]] = None,
    token_provider: Optional[Callable[[Dict[str, Any]], str]] = None,
) -> Dict[str, Any]:
    """Append one lead row; returns outcome dict, never raises."""
    env = os.environ if env is None else env
    webhook = _webhook_config(env)
    if webhook:
        url, token = webhook
        try:
            # Apps Script cannot read custom headers, so the shared
            # secret travels in the JSON body; header sent as well.
            body = json.dumps(
                {
                    "token": token,
                    "row": build_row(record),
                    "lead_id": record.get("id"),
                    "idempotency_key": idempotency_key(record),
                }
            ).encode("utf-8")
            headers = {
                "Content-Type": "application/json",
                "User-Agent": _USER_AGENT,
                "X-Lead-Log-Token": token,
                "X-Idempotency-Key": idempotency_key(record),
            }
            status = (http_post or _http_post)(url, body, headers)
            if 200 <= status < 300:
                return _outcome(record, "sent")
            raise RuntimeError(f"Sheets webhook HTTP {status}")
        except Exception as exc:  # logged, never raised into intake
            logger.warning(
                "sheets lead log webhook failed for lead %s: %s: %s",
                record.get("id"),
                type(exc).__name__,
                str(exc)[:300],
            )
            return _outcome(record, "failed", _safe_error(exc, token))
    sheet_id = (env.get("GOOGLE_SHEETS_LEAD_LOG_ID") or "").strip()
    info = _credentials_info(env)
    if not sheet_id or not info:
        return {
            "sheets_log_status": "not_configured",
            "sheets_log_error": None,
            "sheets_log_attempts": _attempts(record),
            "sheets_log_attempted_at": record.get("sheets_log_attempted_at"),
            "sheets_log_idempotency_key": idempotency_key(record),
        }
    try:
        token = (token_provider or _access_token)(info)
        range_name = (env.get("GOOGLE_SHEETS_LEAD_LOG_RANGE") or _DEFAULT_RANGE).strip()
        url = (
            "https://sheets.googleapis.com/v4/spreadsheets/"
            f"{urllib.parse.quote(sheet_id, safe='')}/values/"
            f"{urllib.parse.quote(range_name, safe='')}:append"
            "?valueInputOption=RAW&insertDataOption=INSERT_ROWS"
        )
        body = json.dumps(
            {
                "range": range_name,
                "majorDimension": "ROWS",
                "values": [build_row(record)],
            }
        ).encode("utf-8")
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": _USER_AGENT,
            "X-Idempotency-Key": idempotency_key(record),
        }
        status = (http_post or _http_post)(url, body, headers)
        if 200 <= status < 300:
            return _outcome(record, "sent")
        raise RuntimeError(f"Sheets API HTTP {status}")
    except Exception as exc:  # logged, never raised into intake
        logger.warning(
            "sheets lead log failed for lead %s: %s: %s",
            record.get("id"),
            type(exc).__name__,
            str(exc)[:300],
        )
        return _outcome(record, "failed", _safe_error(exc))

"""Direct Google Sheets lead log: replaces the broken IFTTT applet.

Optional and off unless configured in the deploy environment:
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
            return None
        return info if isinstance(info, dict) else None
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


def configured(env: Optional[Mapping[str, str]] = None) -> bool:
    env = os.environ if env is None else env
    return bool(
        (env.get("GOOGLE_SHEETS_LEAD_LOG_ID") or "").strip()
        and _credentials_info(env)
    )


def initial_status(env: Optional[Mapping[str, str]] = None) -> str:
    return "queued" if configured(env) else "not_configured"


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

    creds = service_account.Credentials.from_service_account_info(
        info, scopes=[_SCOPE]
    )
    creds.refresh(Request())
    return str(creds.token)


def _http_post(url: str, body: bytes, headers: Dict[str, str]) -> int:
    if urllib.parse.urlparse(url).scheme != "https":
        raise ValueError("Sheets API URL must use https")
    request = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(  # nosec B310 - https checked above
            request, timeout=_HTTP_TIMEOUT
        ) as response:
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
    sheet_id = (env.get("GOOGLE_SHEETS_LEAD_LOG_ID") or "").strip()
    info = _credentials_info(env)
    if not sheet_id or not info:
        return {"sheets_log_status": "not_configured"}
    try:
        token = (token_provider or _access_token)(info)
        range_name = (
            env.get("GOOGLE_SHEETS_LEAD_LOG_RANGE") or _DEFAULT_RANGE
        ).strip()
        url = (
            "https://sheets.googleapis.com/v4/spreadsheets/"
            f"{urllib.parse.quote(sheet_id, safe='')}/values/"
            f"{urllib.parse.quote(range_name, safe='')}:append"
            "?valueInputOption=RAW&insertDataOption=INSERT_ROWS"
        )
        body = json.dumps(
            {"range": range_name, "majorDimension": "ROWS",
             "values": [build_row(record)]}
        ).encode("utf-8")
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": _USER_AGENT,
        }
        status = (http_post or _http_post)(url, body, headers)
        if 200 <= status < 300:
            return {"sheets_log_status": "sent"}
        raise RuntimeError(f"Sheets API HTTP {status}")
    except Exception as exc:  # logged, never raised into intake
        logger.warning(
            "sheets lead log failed for lead %s: %s: %s",
            record.get("id"),
            type(exc).__name__,
            str(exc)[:300],
        )
        return {"sheets_log_status": "failed"}

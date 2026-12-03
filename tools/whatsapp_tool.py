import json
import os
import re
import uuid
from datetime import datetime
from pathlib import Path

import requests
from dotenv import load_dotenv

from tools.audit_tool import log_audit_event

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent
WHATSAPP_LOG_FILE = BASE_DIR / "data" / "whatsapp_logs.json"


def _load_wa_logs():
    if not WHATSAPP_LOG_FILE.exists():
        return []
    try:
        with open(WHATSAPP_LOG_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except (OSError, ValueError):
        return []


def _save_wa_logs(rows):
    WHATSAPP_LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = WHATSAPP_LOG_FILE.with_suffix(".json.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(rows, f, indent=4, ensure_ascii=False)
    os.replace(tmp, WHATSAPP_LOG_FILE)


def get_whatsapp_config_status():
    """Inspect whether real Meta WhatsApp Cloud API credentials are present (never fakes setup)."""
    pid = os.getenv("WHATSAPP_PHONE_NUMBER_ID", "").strip()
    tok = os.getenv("WHATSAPP_ACCESS_TOKEN", "").strip()
    ver = os.getenv("WHATSAPP_API_VERSION", "v20.0").strip() or "v20.0"

    # Reject obvious placeholder strings cleanly
    bad_markers = ("your_", "placeholder", "example", "changeme")
    pid_ok = bool(pid and not any(m in pid.lower() for m in bad_markers))
    tok_ok = bool(tok and len(tok) >= 16 and not any(m in tok.lower() for m in bad_markers))
    configured = pid_ok and tok_ok

    return {
        "configured": configured,
        "phone_number_id_present": pid_ok,
        "access_token_present": tok_ok,
        "api_version": ver,
        "status_label": (
            "Configured (Meta WhatsApp Cloud API Credentials Detected)"
            if configured
            else "Not Configured (Set WHATSAPP_PHONE_NUMBER_ID and WHATSAPP_ACCESS_TOKEN in .env)"
        ),
    }


def is_whatsapp_configured():
    return bool(get_whatsapp_config_status()["configured"])


def _normalize_e164_india(phone):
    digits = re.sub(r"\D", "", str(phone or ""))
    if re.fullmatch(r"[6-9]\d{9}", digits):
        return f"91{digits}"
    if re.fullmatch(r"91[6-9]\d{9}", digits):
        return digits
    return None


def send_whatsapp_text(recipient_phone, message_text, category="transactional"):
    """Send a WhatsApp message strictly via Meta Cloud API when configured, enforcing consent for outreach."""
    cfg = get_whatsapp_config_status()
    to_e164 = _normalize_e164_india(recipient_phone)
    now = datetime.now().isoformat()

    if not to_e164:
        return {"success": False, "configured": cfg["configured"], "error": "Enter a valid 10-digit Indian mobile number."}
    if not str(message_text or "").strip():
        return {"success": False, "configured": cfg["configured"], "error": "Message body is required."}

    if category in ("marketing", "abandoned_cart_recovery", "abandoned_cart", "promotional"):
        from tools.abandoned_cart_tool import get_customer_reminder_consent

        raw10 = to_e164[-10:]
        if not get_customer_reminder_consent(raw10):
            return {
                "success": False,
                "configured": cfg["configured"],
                "error": "Blocked: Customer has not granted reminder/promotional opt-in consent.",
            }

    logs = _load_wa_logs()
    if not cfg["configured"]:
        err_msg = "WhatsApp Business API credentials are not configured in .env. No external message was sent."
        logs.append(
            {
                "log_id": "WA-" + uuid.uuid4().hex[:8].upper(),
                "recipient": to_e164[-10:],
                "category": category,
                "status": "not_configured",
                "detail": err_msg,
                "created_at": now,
            }
        )
        _save_wa_logs(logs)
        return {"success": False, "configured": False, "error": err_msg}

    url = f"https://graph.facebook.com/{cfg['api_version']}/{os.getenv('WHATSAPP_PHONE_NUMBER_ID', '').strip()}/messages"
    headers = {
        "Authorization": f"Bearer {os.getenv('WHATSAPP_ACCESS_TOKEN', '').strip()}",
        "Content-Type": "application/json",
    }
    payload = {
        "messaging_product": "whatsapp",
        "to": to_e164,
        "type": "text",
        "text": {"body": str(message_text).strip()[:1024]},
    }
    try:
        resp = requests.post(url, headers=headers, json=payload, timeout=15)
        resp.raise_for_status()
        body = resp.json() if resp.content else {}
        logs.append(
            {
                "log_id": "WA-" + uuid.uuid4().hex[:8].upper(),
                "recipient": to_e164[-10:],
                "category": category,
                "status": "sent",
                "detail": f"Meta API HTTP {resp.status_code}",
                "created_at": now,
            }
        )
        _save_wa_logs(logs)
        return {"success": True, "configured": True, "message": "Sent via Meta WhatsApp Cloud API.", "api_response": body}
    except requests.RequestException as exc:
        logs.append(
            {
                "log_id": "WA-" + uuid.uuid4().hex[:8].upper(),
                "recipient": to_e164[-10:],
                "category": category,
                "status": "failed",
                "detail": str(exc),
                "created_at": now,
            }
        )
        _save_wa_logs(logs)
        return {"success": False, "configured": True, "error": f"WhatsApp Cloud API request failed: {exc}"}


def admin_get_whatsapp_overview(auth_session):
    from tools.admin_tool import _require_admin

    denied = _require_admin(auth_session, required_perm="settings")
    if denied:
        return denied
    return {
        "success": True,
        "status": get_whatsapp_config_status(),
        "logs": list(reversed(_load_wa_logs()))[:30],
    }


def admin_send_whatsapp_message(auth_session, phone, message_text, category="transactional"):
    from tools.admin_tool import _require_admin

    denied = _require_admin(auth_session, required_perm="orders")
    if denied:
        return denied
    res = send_whatsapp_text(phone, message_text, category=category)
    log_audit_event(auth_session.get("username"), auth_session.get("role", "admin"), "whatsapp_send_attempt", phone, status="success" if res.get("success") else "skipped")
    return res

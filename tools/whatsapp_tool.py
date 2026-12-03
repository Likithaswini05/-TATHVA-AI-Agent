"""Meta WhatsApp Cloud API Provider Abstraction, Consent Enforcement & Lifecycle Messaging."""

import os
import re
import uuid
from abc import ABC, abstractmethod
from datetime import datetime
from pathlib import Path

import requests
from dotenv import load_dotenv

from tools.audit_tool import log_audit_event
from tools.file_utils import atomic_write_json, locked_read_json

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent
WHATSAPP_LOG_FILE = BASE_DIR / "data" / "whatsapp_logs.json"

MARKETING_CATEGORIES = {"marketing", "abandoned_cart_recovery", "abandoned_cart", "promotional", "offer_notification"}
TRANSACTIONAL_CATEGORIES = {"transactional", "order_confirmation", "order_update", "dispatch_notification", "delivery_update", "customer_support", "inventory_alert"}


def _load_wa_logs():
    return locked_read_json(WHATSAPP_LOG_FILE, [])


def _save_wa_logs(rows):
    atomic_write_json(WHATSAPP_LOG_FILE, rows, indent=4, ensure_ascii=False)


class BaseWhatsAppProvider(ABC):
    @abstractmethod
    def is_configured(self) -> bool: ...

    @abstractmethod
    def send_text(self, to_e164: str, body: str) -> dict: ...


class MetaCloudWhatsAppProvider(BaseWhatsAppProvider):
    """Official Meta WhatsApp Cloud API adapter (fails closed when credentials are absent)."""

    def __init__(self, phone_number_id: str, access_token: str, api_version: str = "v20.0"):
        self.phone_number_id = (phone_number_id or "").strip()
        self.access_token = (access_token or "").strip()
        self.api_version = (api_version or "v20.0").strip() or "v20.0"

    def is_configured(self) -> bool:
        bad_markers = ("your_", "placeholder", "example", "changeme")
        pid_ok = bool(self.phone_number_id and not any(m in self.phone_number_id.lower() for m in bad_markers))
        tok_ok = bool(self.access_token and len(self.access_token) >= 16 and not any(m in self.access_token.lower() for m in bad_markers))
        return pid_ok and tok_ok

    def send_text(self, to_e164: str, body: str) -> dict:
        if not self.is_configured():
            return {"success": False, "configured": False, "error": "WhatsApp Business API credentials are not configured in .env. No external message was sent."}
        url = f"https://graph.facebook.com/{self.api_version}/{self.phone_number_id}/messages"
        headers = {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json",
        }
        payload = {
            "messaging_product": "whatsapp",
            "to": to_e164,
            "type": "text",
            "text": {"body": str(body).strip()[:1024]},
        }
        resp = requests.post(url, headers=headers, json=payload, timeout=15)
        resp.raise_for_status()
        res_body = resp.json() if resp.content else {}
        return {"success": True, "configured": True, "http_status": resp.status_code, "api_response": res_body}


def get_whatsapp_provider() -> BaseWhatsAppProvider:
    return MetaCloudWhatsAppProvider(
        os.getenv("WHATSAPP_PHONE_NUMBER_ID", ""),
        os.getenv("WHATSAPP_ACCESS_TOKEN", ""),
        os.getenv("WHATSAPP_API_VERSION", "v20.0"),
    )


def get_whatsapp_config_status():
    """Inspect whether real Meta WhatsApp Cloud API credentials are present (never fakes setup)."""
    pid = os.getenv("WHATSAPP_PHONE_NUMBER_ID", "").strip()
    tok = os.getenv("WHATSAPP_ACCESS_TOKEN", "").strip()
    ver = os.getenv("WHATSAPP_API_VERSION", "v20.0").strip() or "v20.0"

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


def set_customer_whatsapp_preferences(customer_id, *, marketing_opt_in=None, transactional_opt_out=None):
    from tools.customer_memory import _write_memory, load_memory

    cid = str(customer_id or "").strip()
    if not re.fullmatch(r"[6-9]\d{9}", cid):
        return {"success": False, "error": "Valid 10-digit customer mobile number is required."}
    mem = load_memory()
    prof = mem.setdefault(cid, {})
    if marketing_opt_in is not None:
        prof["marketing_consent"] = bool(marketing_opt_in)
    if transactional_opt_out is not None:
        prof["whatsapp_transactional_opt_out"] = bool(transactional_opt_out)
    prof["consent_updated_at"] = datetime.now().isoformat()
    prof["last_updated"] = datetime.now().isoformat()
    _write_memory(mem)
    return {
        "success": True,
        "marketing_opt_in": bool(prof.get("marketing_consent", False)),
        "transactional_opt_out": bool(prof.get("whatsapp_transactional_opt_out", False)),
    }


def get_customer_whatsapp_preferences(customer_id):
    from tools.customer_memory import get_customer_memory

    prof = get_customer_memory(customer_id)
    if not isinstance(prof, dict):
        return {"marketing_opt_in": False, "transactional_opt_out": False}
    return {
        "marketing_opt_in": bool(prof.get("marketing_consent", False)),
        "transactional_opt_out": bool(prof.get("whatsapp_transactional_opt_out", False)),
    }


def send_whatsapp_text(recipient_phone, message_text, category="transactional", *, provider=None):
    """Send a WhatsApp message strictly via provider when configured, enforcing opt-in/opt-out consent."""
    cfg = get_whatsapp_config_status()
    to_e164 = _normalize_e164_india(recipient_phone)
    now = datetime.now().isoformat()

    if not to_e164:
        return {"success": False, "configured": cfg["configured"], "error": "Enter a valid 10-digit Indian mobile number."}
    if not str(message_text or "").strip():
        return {"success": False, "configured": cfg["configured"], "error": "Message body is required."}

    raw10 = to_e164[-10:]
    if category in MARKETING_CATEGORIES:
        from tools.abandoned_cart_tool import get_customer_reminder_consent

        if not get_customer_reminder_consent(raw10):
            return {
                "success": False,
                "configured": cfg["configured"],
                "error": "Blocked: Customer has not granted reminder/promotional opt-in consent.",
            }
    elif category != "inventory_alert":
        prefs = get_customer_whatsapp_preferences(raw10)
        if prefs.get("transactional_opt_out"):
            return {
                "success": False,
                "configured": cfg["configured"],
                "error": "Blocked: Customer opted out of WhatsApp transactional updates.",
            }

    logs = _load_wa_logs()
    active_provider = provider or get_whatsapp_provider()
    if not active_provider.is_configured():
        err_msg = "WhatsApp Business API credentials are not configured in .env. No external message was sent."
        logs.append(
            {
                "log_id": "WA-" + uuid.uuid4().hex[:8].upper(),
                "recipient": raw10,
                "category": category,
                "status": "not_configured",
                "detail": err_msg,
                "created_at": now,
            }
        )
        _save_wa_logs(logs)
        return {"success": False, "configured": False, "error": err_msg}

    try:
        res = active_provider.send_text(to_e164, str(message_text).strip()[:1024])
        if not res.get("success"):
            raise requests.RequestException(res.get("error", "Provider failed"))
        body = res.get("api_response", {})
        http_code = res.get("http_status", 200)
        logs.append(
            {
                "log_id": "WA-" + uuid.uuid4().hex[:8].upper(),
                "recipient": raw10,
                "category": category,
                "status": "sent",
                "detail": f"Meta API HTTP {http_code}",
                "created_at": now,
            }
        )
        _save_wa_logs(logs)
        return {"success": True, "configured": True, "message": "Sent via Meta WhatsApp Cloud API.", "api_response": body}
    except requests.RequestException as exc:
        logs.append(
            {
                "log_id": "WA-" + uuid.uuid4().hex[:8].upper(),
                "recipient": raw10,
                "category": category,
                "status": "failed",
                "detail": str(exc),
                "created_at": now,
            }
        )
        _save_wa_logs(logs)
        return {"success": False, "configured": True, "error": f"WhatsApp Cloud API request failed: {exc}"}


def send_order_lifecycle_whatsapp(auth_session, order, event_type, custom_note=""):
    """Build and send a compliant order lifecycle notification via Meta Cloud API."""
    from tools.admin_tool import _require_admin

    denied = _require_admin(auth_session, required_perm="orders")
    if denied:
        return denied
    if not isinstance(order, dict) or not order.get("order_id"):
        return {"success": False, "error": "Valid order record is required."}

    oid = order.get("order_id")
    cname = order.get("customer_name", "Valued Patron")
    pname = order.get("product_name", "your couture piece")
    phone = order.get("phone", "")
    awb = order.get("tracking_awb", "")
    courier = order.get("courier_partner", "")

    templates = {
        "order_confirmation": (
            f"Namaste {cname}! Your TATHVA order {oid} for {pname} "
            f"(Total INR {float(order.get('total_price', 0)):,.2f}) is {order.get('status', 'Confirmed')}.",
            "order_confirmation",
        ),
        "dispatch_notification": (
            f"Good news {cname}! Your TATHVA order {oid} ({pname}) has been dispatched"
            + (f" via {courier}" if courier else "")
            + (f" (AWB: {awb})" if awb else "")
            + ".",
            "dispatch_notification",
        ),
        "delivery_update": (
            f"TATHVA Delivery Update for {oid}: Status is now '{order.get('dispatch_status') or order.get('status')}'. "
            + (custom_note or ""),
            "delivery_update",
        ),
        "customer_support": (
            f"TATHVA Care Update regarding Order {oid}: {custom_note or 'Our stylist care team is assisting you.'}",
            "customer_support",
        ),
    }
    if event_type not in templates:
        return {"success": False, "error": f"Unsupported lifecycle event '{event_type}'."}

    msg_text, cat = templates[event_type]
    return admin_send_whatsapp_message(auth_session, phone, msg_text.strip(), category=cat)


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

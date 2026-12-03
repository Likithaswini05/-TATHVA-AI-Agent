"""Secure Customer Authentication (MSG91 SMS OTP + PIN, rate limiting, lockouts, expiring sessions)."""

import hashlib
import hmac
import os
import re
import secrets
from datetime import datetime, timedelta
from pathlib import Path

import requests
from dotenv import load_dotenv

from tools.audit_tool import log_audit_event
from tools.file_utils import atomic_write_json, locked_read_json
from tools.session_store import (
    create_session,
    revoke_session,
    revoke_subject_sessions,
    validate_session,
)

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent
CUSTOMER_AUTH_FILE = BASE_DIR / "memory" / "customer_auth.json"

MSG91_SEND_OTP_URL = "https://control.msg91.com/api/v5/otp"
MSG91_VERIFY_OTP_URL = "https://control.msg91.com/api/v5/otp/verify"
MSG91_RETRY_OTP_URL = "https://control.msg91.com/api/v5/otp/retry"

OTP_LENGTH = 6
OTP_EXPIRY_SECONDS = 300
OTP_MAX_ATTEMPTS = 5
OTP_COOLDOWN_SECONDS = 30
OTP_MAX_PER_HOUR = 5
OTP_MAX_RESENDS = 2
PIN_MAX_ATTEMPTS = 5
LOCKOUT_SECONDS = 900
DEFAULT_CUSTOMER_SESSION_TTL_MINUTES = 480

_PLACEHOLDER_MARKERS = ("your_", "placeholder", "example", "changeme", "paste_")


def normalize_indian_mobile(phone) -> str | None:
    """Normalize 10-digit, 91XXXXXXXXXX, or +91XXXXXXXXXX Indian mobile to canonical 10-digit ID."""
    cleaned = re.sub(r"[\s\-()]", "", str(phone or "").strip())
    if cleaned.startswith("+"):
        cleaned = cleaned[1:]
    if re.fullmatch(r"91[6-9]\d{9}", cleaned):
        return cleaned[2:]
    if re.fullmatch(r"[6-9]\d{9}", cleaned):
        return cleaned
    return None


def format_indian_e164(phone) -> str | None:
    """Format an Indian mobile number in +91 international format (e.g. +919876543210)."""
    cid = normalize_indian_mobile(phone)
    return f"+91{cid}" if cid else None


def _msg91_mobile(cid: str) -> str:
    """Return international India number without '+' as required by MSG91 SendOTP v5 API."""
    return f"91{cid}"


def is_valid_mobile(phone) -> bool:
    return normalize_indian_mobile(phone) is not None


def mask_mobile(phone: str) -> str:
    cid = normalize_indian_mobile(phone) or str(phone or "").strip()
    if len(cid) == 10:
        return f"+91{cid[:2]}XXXXXX{cid[-2:]}"
    return "****"


def is_dev_auth_mode_enabled(override=None) -> bool:
    if override is not None:
        return bool(override)
    return os.getenv("TATHVA_DEV_AUTH_MODE", "").strip().lower() in ("1", "true", "yes")


def _is_real_credential(val: str, min_len: int = 8) -> bool:
    s = str(val or "").strip()
    if len(s) < min_len:
        return False
    low = s.lower()
    return not any(marker in low for marker in _PLACEHOLDER_MARKERS)


def _get_msg91_credentials() -> tuple[str, str, int]:
    auth_key = os.getenv("MSG91_AUTH_KEY", "").strip()
    template_id = os.getenv("MSG91_OTP_TEMPLATE_ID", "").strip()
    try:
        expiry_mins = max(1, min(15, int(os.getenv("MSG91_OTP_EXPIRY_MINUTES", str(OTP_EXPIRY_SECONDS // 60)))))
    except ValueError:
        expiry_mins = OTP_EXPIRY_SECONDS // 60
    return auth_key, template_id, expiry_mins


def is_msg91_configured() -> bool:
    auth_key, template_id, _ = _get_msg91_credentials()
    return _is_real_credential(auth_key, min_len=12) and _is_real_credential(template_id, min_len=6)


def get_otp_provider_status(dev_mode_override=None) -> dict:
    """Inspect configured OTP delivery channels without fabricating external delivery."""
    from tools.whatsapp_tool import is_whatsapp_configured

    msg91_ok = is_msg91_configured()
    wa_ok = is_whatsapp_configured()
    webhook_url = os.getenv("TATHVA_OTP_WEBHOOK_URL", "").strip()
    webhook_ok = bool(webhook_url.startswith(("https://", "http://")))
    dev_ok = is_dev_auth_mode_enabled(dev_mode_override)

    if msg91_ok:
        channel = "msg91_sms"
    elif wa_ok:
        channel = "whatsapp_cloud"
    elif webhook_ok:
        channel = "otp_webhook"
    else:
        channel = "none"

    return {
        "provider_configured": msg91_ok or wa_ok or webhook_ok,
        "channel": channel,
        "msg91_configured": msg91_ok,
        "whatsapp_configured": wa_ok,
        "webhook_configured": webhook_ok,
        "dev_mode_enabled": dev_ok,
    }


def _hash_secret(secret_text: str, salt_hex: str | None = None) -> tuple[str, str]:
    salt = bytes.fromhex(salt_hex) if salt_hex else os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", secret_text.encode("utf-8"), salt, 200_000)
    return salt.hex(), digest.hex()


def _hash_otp(otp_code: str, salt_hex: str) -> str:
    return hashlib.sha256(f"{salt_hex}:{otp_code}".encode("utf-8")).hexdigest()


def _load_auth_store() -> dict:
    data = locked_read_json(CUSTOMER_AUTH_FILE, {"customers": {}})
    if not isinstance(data.get("customers"), dict):
        data["customers"] = {}
    return data


def _save_auth_store(store: dict):
    atomic_write_json(CUSTOMER_AUTH_FILE, store)


def _session_ttl_minutes() -> int:
    try:
        return max(5, int(os.getenv("TATHVA_CUSTOMER_SESSION_TTL_MINUTES", DEFAULT_CUSTOMER_SESSION_TTL_MINUTES)))
    except ValueError:
        return DEFAULT_CUSTOMER_SESSION_TTL_MINUTES


def _sanitize_error_text(text: str, *secrets_to_mask: str) -> str:
    out = str(text or "")
    for sec in secrets_to_mask:
        if sec and len(sec) >= 4:
            out = out.replace(sec, "[REDACTED]")
    return out


def _msg91_send_otp(cid: str) -> tuple[bool, str, int]:
    """Call MSG91 v5 Send OTP API using mobile in international format (91XXXXXXXXXX)."""
    auth_key, template_id, expiry_mins = _get_msg91_credentials()
    if not (_is_real_credential(auth_key, 12) and _is_real_credential(template_id, 6)):
        return False, "MSG91 SMS OTP credentials are not configured.", expiry_mins * 60

    headers = {
        "authkey": auth_key,
        "Content-Type": "application/json",
        "accept": "application/json",
    }
    params = {
        "template_id": template_id,
        "mobile": _msg91_mobile(cid),
        "otp_length": OTP_LENGTH,
        "otp_expiry": expiry_mins,
    }
    try:
        resp = requests.post(MSG91_SEND_OTP_URL, headers=headers, params=params, json={}, timeout=15)
        resp.raise_for_status()
        body = resp.json() if resp.content else {}
        if str(body.get("type", "")).lower() != "success":
            err_msg = _sanitize_error_text(body.get("message") or "MSG91 could not send OTP.", auth_key, template_id)
            return False, f"SMS OTP delivery failed: {err_msg}", expiry_mins * 60
        return True, f"SMS OTP sent to {mask_mobile(cid)}.", expiry_mins * 60
    except (requests.RequestException, ValueError) as exc:
        safe_err = _sanitize_error_text(str(exc), auth_key, template_id)
        return False, f"MSG91 SendOTP service error: {safe_err}", expiry_mins * 60


def _msg91_verify_otp(cid: str, otp_code: str) -> tuple[bool, str, bool]:
    """Call MSG91 v5 Verify OTP API; checks JSON `type` as well as HTTP status.
    Returns (verified_ok, message, is_expired).
    """
    auth_key, template_id, _ = _get_msg91_credentials()
    if not _is_real_credential(auth_key, 12):
        return False, "MSG91 SMS OTP credentials are not configured.", False

    headers = {
        "authkey": auth_key,
        "accept": "application/json",
    }
    params = {
        "mobile": _msg91_mobile(cid),
        "otp": otp_code,
    }
    try:
        resp = requests.get(MSG91_VERIFY_OTP_URL, headers=headers, params=params, timeout=15)
        resp.raise_for_status()
        body = resp.json() if resp.content else {}
        rtype = str(body.get("type", "")).lower()
        msg = _sanitize_error_text(str(body.get("message") or ""), auth_key, template_id)
        if rtype == "success":
            return True, msg or "OTP verified.", False
        is_exp = "expired" in msg.lower()
        return False, msg or "Invalid or expired OTP.", is_exp
    except (requests.RequestException, ValueError) as exc:
        safe_err = _sanitize_error_text(str(exc), auth_key, template_id)
        return False, f"MSG91 VerifyOTP service error: {safe_err}", False


def _msg91_retry_otp(cid: str) -> tuple[bool, str]:
    """Call MSG91 v5 Retry/Resend OTP API via SMS (`retrytype=text`)."""
    auth_key, template_id, _ = _get_msg91_credentials()
    if not _is_real_credential(auth_key, 12):
        return False, "MSG91 SMS OTP credentials are not configured."

    headers = {
        "authkey": auth_key,
        "accept": "application/json",
    }
    params = {
        "mobile": _msg91_mobile(cid),
        "retrytype": "text",
    }
    try:
        resp = requests.get(MSG91_RETRY_OTP_URL, headers=headers, params=params, timeout=15)
        resp.raise_for_status()
        body = resp.json() if resp.content else {}
        rtype = str(body.get("type", "")).lower()
        msg = _sanitize_error_text(str(body.get("message") or ""), auth_key, template_id)
        if rtype != "success":
            return False, f"SMS OTP resend failed: {msg or 'Retry rejected by provider.'}"
        return True, f"SMS OTP resent to {mask_mobile(cid)}."
    except (requests.RequestException, ValueError) as exc:
        safe_err = _sanitize_error_text(str(exc), auth_key, template_id)
        return False, f"MSG91 ResendOTP service error: {safe_err}"


def _deliver_otp(cid: str, otp_code: str, provider_info: dict) -> tuple[bool, str]:
    channel = provider_info.get("channel")
    if channel == "whatsapp_cloud":
        from tools.whatsapp_tool import send_whatsapp_text

        msg = (
            f"Your TATHVA verification OTP is {otp_code}. "
            f"Valid for {OTP_EXPIRY_SECONDS // 60} minutes. Do not share this code with anyone."
        )
        res = send_whatsapp_text(cid, msg, category="transactional")
        if res.get("success"):
            return True, f"OTP sent via WhatsApp to {mask_mobile(cid)}."
        return False, res.get("error", "WhatsApp OTP delivery failed.")

    if channel == "otp_webhook":
        url = os.getenv("TATHVA_OTP_WEBHOOK_URL", "").strip()
        token = os.getenv("TATHVA_OTP_WEBHOOK_TOKEN", "").strip()
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        try:
            resp = requests.post(
                url,
                json={"phone": format_indian_e164(cid), "otp": otp_code, "ttl_seconds": OTP_EXPIRY_SECONDS},
                headers=headers,
                timeout=10,
            )
            resp.raise_for_status()
            return True, f"OTP dispatched via configured OTP provider to {mask_mobile(cid)}."
        except requests.RequestException as exc:
            return False, f"OTP provider delivery failed: {_sanitize_error_text(str(exc), token)}"

    return False, "No OTP provider configured."


def _check_lockout(rec: dict, now: datetime) -> str | None:
    locked_until = rec.get("locked_until")
    if not locked_until:
        return None
    try:
        until_dt = datetime.fromisoformat(str(locked_until))
    except ValueError:
        return None
    if now < until_dt:
        rem = int((until_dt - now).total_seconds()) + 1
        return f"Account temporarily locked due to too many failed attempts. Try again in {rem}s."
    rec["locked_until"] = ""
    return None


def _prune_hourly_requests(rec: dict, now: datetime) -> list[datetime]:
    hour_ago = now - timedelta(hours=1)
    recent = []
    for ts in rec.get("otp_requests", []):
        try:
            dt = datetime.fromisoformat(str(ts))
            if dt >= hour_ago:
                recent.append(dt)
        except ValueError:
            pass
    return recent


def request_customer_otp(phone: str, *, now_override: datetime | None = None, dev_mode_override=None) -> dict:
    """Issue a time-limited, rate-limited 6-digit OTP via MSG91 (or fallback provider / dev mode)."""
    cid = normalize_indian_mobile(phone)
    if not cid:
        return {"success": False, "error": "Enter a valid 10-digit Indian mobile number (with or without +91)."}

    provider = get_otp_provider_status(dev_mode_override=dev_mode_override)
    if not provider["provider_configured"] and not provider["dev_mode_enabled"]:
        log_audit_event(mask_mobile(cid), "customer", "otp_request_blocked", cid, details="no_otp_provider", status="denied")
        return {
            "success": False,
            "provider_configured": False,
            "dev_mode": False,
            "error": (
                "SMS OTP provider is not configured (fail-closed). Configure MSG91_AUTH_KEY and "
                "MSG91_OTP_TEMPLATE_ID in .env, sign in with your PIN, or enable Development Auth Mode "
                "(TATHVA_DEV_AUTH_MODE=1) for local testing."
            ),
        }

    now = now_override or datetime.now()
    store = _load_auth_store()
    rec = store["customers"].setdefault(cid, {})

    lock_err = _check_lockout(rec, now)
    if lock_err:
        return {"success": False, "error": lock_err}

    recent_reqs = _prune_hourly_requests(rec, now)
    if recent_reqs:
        last_dt = max(recent_reqs)
        elapsed = (now - last_dt).total_seconds()
        if elapsed < OTP_COOLDOWN_SECONDS:
            wait_s = int(OTP_COOLDOWN_SECONDS - elapsed) + 1
            return {"success": False, "error": f"Please wait {wait_s}s before requesting another OTP."}

    if len(recent_reqs) >= OTP_MAX_PER_HOUR:
        return {"success": False, "error": "OTP rate limit reached (max 5 requests per hour). Please try later."}

    channel = provider["channel"]
    if channel == "msg91_sms":
        ok, msg, ttl_sec = _msg91_send_otp(cid)
        if not ok:
            log_audit_event(mask_mobile(cid), "customer", "otp_delivery_failed", cid, details="msg91_send_error", status="error")
            return {"success": False, "provider_configured": True, "channel": "msg91_sms", "error": msg}

        rec["otp_provider"] = "msg91_sms"
        rec["otp_hash"] = ""
        rec["otp_salt"] = ""
        rec["otp_expires_at"] = (now + timedelta(seconds=ttl_sec)).isoformat()
        rec["otp_attempts"] = 0
        rec["otp_resend_count"] = 0
        recent_reqs.append(now)
        rec["otp_requests"] = [dt.isoformat() for dt in recent_reqs]
        rec["updated_at"] = now.isoformat()
        _save_auth_store(store)

        log_audit_event(mask_mobile(cid), "customer", "otp_issued", cid, details="msg91_sms")
        return {
            "success": True,
            "provider_configured": True,
            "dev_mode": False,
            "channel": "msg91_sms",
            "phone_e164": format_indian_e164(cid),
            "expires_in_seconds": ttl_sec,
            "message": msg,
        }

    # Local OTP generation (for whatsapp_cloud, otp_webhook, or explicit development_only mode)
    otp_code = f"{secrets.randbelow(900000) + 100000}"
    otp_salt = os.urandom(16).hex()
    otp_hash = _hash_otp(otp_code, otp_salt)

    if provider["provider_configured"]:
        ok, msg = _deliver_otp(cid, otp_code, provider)
        if not ok:
            log_audit_event(mask_mobile(cid), "customer", "otp_delivery_failed", cid, details=channel, status="error")
            return {"success": False, "provider_configured": True, "channel": channel, "error": msg}

    rec["otp_provider"] = channel if provider["provider_configured"] else "development_only"
    rec["otp_hash"] = otp_hash
    rec["otp_salt"] = otp_salt
    rec["otp_expires_at"] = (now + timedelta(seconds=OTP_EXPIRY_SECONDS)).isoformat()
    rec["otp_attempts"] = 0
    rec["otp_resend_count"] = 0
    recent_reqs.append(now)
    rec["otp_requests"] = [dt.isoformat() for dt in recent_reqs]
    rec["updated_at"] = now.isoformat()
    _save_auth_store(store)

    if provider["provider_configured"]:
        log_audit_event(mask_mobile(cid), "customer", "otp_issued", cid, details=channel)
        return {
            "success": True,
            "provider_configured": True,
            "dev_mode": False,
            "channel": channel,
            "phone_e164": format_indian_e164(cid),
            "expires_in_seconds": OTP_EXPIRY_SECONDS,
            "message": f"Verification OTP sent to {mask_mobile(cid)}.",
        }

    # Explicit Development-Only Auth Mode
    log_audit_event(mask_mobile(cid), "customer", "otp_issued_dev_mode", cid, details="TATHVA_DEV_AUTH_MODE")
    return {
        "success": True,
        "provider_configured": False,
        "dev_mode": True,
        "channel": "development_only",
        "phone_e164": format_indian_e164(cid),
        "dev_otp_preview": otp_code,
        "expires_in_seconds": OTP_EXPIRY_SECONDS,
        "warning": "DEVELOPMENT-ONLY MODE ACTIVE: OTP shown locally because no external OTP provider is configured.",
        "message": f"[DEV MODE] OTP generated for {mask_mobile(cid)}.",
    }


def resend_customer_otp(phone: str, *, now_override: datetime | None = None, dev_mode_override=None) -> dict:
    """Resend an active OTP (uses MSG91 Retry API when MSG91 issued the active OTP)."""
    cid = normalize_indian_mobile(phone)
    if not cid:
        return {"success": False, "error": "Enter a valid 10-digit Indian mobile number (with or without +91)."}

    now = now_override or datetime.now()
    store = _load_auth_store()
    rec = store["customers"].get(cid)
    if not isinstance(rec, dict) or not rec.get("otp_expires_at"):
        return request_customer_otp(cid, now_override=now, dev_mode_override=dev_mode_override)

    lock_err = _check_lockout(rec, now)
    if lock_err:
        return {"success": False, "error": lock_err}

    recent_reqs = _prune_hourly_requests(rec, now)
    if recent_reqs:
        elapsed = (now - max(recent_reqs)).total_seconds()
        if elapsed < OTP_COOLDOWN_SECONDS:
            wait_s = int(OTP_COOLDOWN_SECONDS - elapsed) + 1
            return {"success": False, "error": f"Please wait {wait_s}s before resending OTP."}
    if len(recent_reqs) >= OTP_MAX_PER_HOUR:
        return {"success": False, "error": "OTP rate limit reached (max 5 requests per hour). Please try later."}

    try:
        exp_dt = datetime.fromisoformat(str(rec["otp_expires_at"]))
    except ValueError:
        exp_dt = now - timedelta(seconds=1)

    if now > exp_dt:
        return request_customer_otp(cid, now_override=now, dev_mode_override=dev_mode_override)

    resends = int(rec.get("otp_resend_count", 0) or 0)
    if resends >= OTP_MAX_RESENDS:
        return {"success": False, "error": f"Maximum OTP resend limit ({OTP_MAX_RESENDS}) reached. Request a new OTP after expiry."}

    if rec.get("otp_provider") == "msg91_sms" and is_msg91_configured():
        ok, msg = _msg91_retry_otp(cid)
        if not ok:
            log_audit_event(mask_mobile(cid), "customer", "otp_resend_failed", cid, details="msg91_retry_error", status="error")
            return {"success": False, "channel": "msg91_sms", "error": msg}
        rec["otp_resend_count"] = resends + 1
        recent_reqs.append(now)
        rec["otp_requests"] = [dt.isoformat() for dt in recent_reqs]
        rec["updated_at"] = now.isoformat()
        _save_auth_store(store)
        log_audit_event(mask_mobile(cid), "customer", "otp_resent", cid, details="msg91_sms")
        return {
            "success": True,
            "channel": "msg91_sms",
            "phone_e164": format_indian_e164(cid),
            "message": msg,
        }

    return request_customer_otp(cid, now_override=now, dev_mode_override=dev_mode_override)


def verify_customer_otp(phone: str, otp_code: str, *, now_override: datetime | None = None) -> dict:
    """Verify a customer OTP via MSG91 Verify OTP API or local hash with strict expiry and lockouts."""
    cid = normalize_indian_mobile(phone)
    code = str(otp_code or "").strip()
    if not cid:
        return {"success": False, "error": "Enter a valid 10-digit Indian mobile number (with or without +91)."}
    if not re.fullmatch(r"\d{4,8}", code):
        return {"success": False, "error": "Enter the numeric OTP received on your mobile."}

    now = now_override or datetime.now()
    store = _load_auth_store()
    rec = store["customers"].get(cid)
    if not isinstance(rec, dict):
        return {"success": False, "error": "No pending OTP found. Please request an OTP first."}

    lock_err = _check_lockout(rec, now)
    if lock_err:
        _save_auth_store(store)
        return {"success": False, "error": lock_err}

    otp_provider = rec.get("otp_provider", "")
    is_msg91 = otp_provider == "msg91_sms"
    if not rec.get("otp_expires_at") or (not is_msg91 and not rec.get("otp_hash")):
        return {"success": False, "error": "No active OTP. Please request a new OTP."}

    try:
        exp_dt = datetime.fromisoformat(str(rec["otp_expires_at"]))
    except ValueError:
        rec["otp_hash"] = ""
        rec["otp_expires_at"] = ""
        _save_auth_store(store)
        return {"success": False, "error": "OTP record invalid. Please request a new OTP."}

    if now > exp_dt:
        rec["otp_hash"] = ""
        rec["otp_salt"] = ""
        rec["otp_expires_at"] = ""
        rec["otp_provider"] = ""
        _save_auth_store(store)
        return {"success": False, "error": "OTP has expired. Please request a new OTP."}

    if is_msg91:
        ok, prov_msg, prov_expired = _msg91_verify_otp(cid, code)
        if not ok:
            if prov_expired:
                rec["otp_expires_at"] = ""
                rec["otp_provider"] = ""
                _save_auth_store(store)
                return {"success": False, "error": "OTP has expired. Please request a new OTP."}
            attempts = int(rec.get("otp_attempts", 0) or 0) + 1
            rec["otp_attempts"] = attempts
            if attempts >= OTP_MAX_ATTEMPTS:
                rec["otp_expires_at"] = ""
                rec["otp_provider"] = ""
                rec["locked_until"] = (now + timedelta(seconds=LOCKOUT_SECONDS)).isoformat()
                _save_auth_store(store)
                log_audit_event(mask_mobile(cid), "customer", "otp_lockout", cid, status="denied")
                return {"success": False, "error": "Too many incorrect OTP attempts. Account locked for 15 minutes."}
            _save_auth_store(store)
            rem = OTP_MAX_ATTEMPTS - attempts
            log_audit_event(mask_mobile(cid), "customer", "otp_verify_failed", cid, details=f"msg91_attempts={attempts}", status="denied")
            return {"success": False, "error": f"{prov_msg} ({rem} attempt(s) remaining)."}
    else:
        cand_hash = _hash_otp(code, str(rec.get("otp_salt", "")))
        if not hmac.compare_digest(cand_hash, str(rec.get("otp_hash", ""))):
            attempts = int(rec.get("otp_attempts", 0) or 0) + 1
            rec["otp_attempts"] = attempts
            if attempts >= OTP_MAX_ATTEMPTS:
                rec["otp_hash"] = ""
                rec["otp_salt"] = ""
                rec["otp_expires_at"] = ""
                rec["otp_provider"] = ""
                rec["locked_until"] = (now + timedelta(seconds=LOCKOUT_SECONDS)).isoformat()
                _save_auth_store(store)
                log_audit_event(mask_mobile(cid), "customer", "otp_lockout", cid, status="denied")
                return {"success": False, "error": "Too many incorrect OTP attempts. Account locked for 15 minutes."}
            _save_auth_store(store)
            rem = OTP_MAX_ATTEMPTS - attempts
            log_audit_event(mask_mobile(cid), "customer", "otp_verify_failed", cid, details=f"attempts={attempts}", status="denied")
            return {"success": False, "error": f"Incorrect OTP. {rem} attempt(s) remaining."}

    # Success: consume OTP (single-use)
    rec["otp_hash"] = ""
    rec["otp_salt"] = ""
    rec["otp_expires_at"] = ""
    rec["otp_provider"] = ""
    rec["otp_attempts"] = 0
    rec["otp_resend_count"] = 0
    rec["locked_until"] = ""
    rec["last_verified_at"] = now.isoformat()
    _save_auth_store(store)

    auth_method = "msg91_sms_otp" if is_msg91 else "otp"
    session = create_session(
        "customer",
        cid,
        "customer",
        ttl_minutes=_session_ttl_minutes(),
        metadata={"auth_method": auth_method, "masked_phone": mask_mobile(cid)},
    )
    log_audit_event(mask_mobile(cid), "customer", "customer_login_otp", cid, details=auth_method)
    return {
        "success": True,
        "session": session,
        "has_pin": bool(rec.get("pin_hash")),
        "message": "Mobile number verified successfully.",
    }


def has_customer_pin(phone: str) -> bool:
    cid = normalize_indian_mobile(phone)
    if not cid:
        return False
    rec = _load_auth_store()["customers"].get(cid)
    return bool(isinstance(rec, dict) and rec.get("pin_hash"))


def set_customer_pin(phone: str, pin: str, *, auth_session=None) -> dict:
    """Set or update a customer's salted PBKDF2 PIN (requires an active verified customer session)."""
    cid = normalize_indian_mobile(phone)
    if not cid:
        return {"success": False, "error": "Enter a valid 10-digit Indian mobile number."}
    if not verify_customer_session(auth_session, expected_customer_id=cid):
        return {"success": False, "error": "Unauthorized: Verify your mobile via OTP or active session before setting a PIN."}

    clean_pin = str(pin or "").strip()
    if not re.fullmatch(r"\d{4,8}", clean_pin):
        return {"success": False, "error": "PIN must be 4 to 8 digits."}
    if len(set(clean_pin)) == 1:
        return {"success": False, "error": "PIN cannot consist of a single repeated digit."}

    salt_hex, hash_hex = _hash_secret(clean_pin)
    store = _load_auth_store()
    rec = store["customers"].setdefault(cid, {})
    rec["pin_salt"] = salt_hex
    rec["pin_hash"] = hash_hex
    rec["pin_attempts"] = 0
    rec["pin_updated_at"] = datetime.now().isoformat()
    _save_auth_store(store)

    log_audit_event(mask_mobile(cid), "customer", "customer_pin_updated", cid)
    return {"success": True, "message": "Customer security PIN saved."}


def authenticate_customer_pin(phone: str, pin: str, *, now_override: datetime | None = None) -> dict:
    """Authenticate an existing customer using their 4–8 digit PIN with lockout protection."""
    cid = normalize_indian_mobile(phone)
    clean_pin = str(pin or "").strip()
    if not cid or not re.fullmatch(r"\d{4,8}", clean_pin):
        return {"success": False, "error": "Valid Indian mobile number and 4–8 digit PIN are required."}

    now = now_override or datetime.now()
    store = _load_auth_store()
    rec = store["customers"].get(cid)
    if not isinstance(rec, dict) or not rec.get("pin_hash"):
        return {"success": False, "error": "PIN sign-in is not configured for this number. Sign in with OTP first."}

    lock_err = _check_lockout(rec, now)
    if lock_err:
        _save_auth_store(store)
        return {"success": False, "error": lock_err}

    _, cand_hash = _hash_secret(clean_pin, rec.get("pin_salt"))
    if not hmac.compare_digest(cand_hash, str(rec.get("pin_hash", ""))):
        attempts = int(rec.get("pin_attempts", 0) or 0) + 1
        rec["pin_attempts"] = attempts
        if attempts >= PIN_MAX_ATTEMPTS:
            rec["locked_until"] = (now + timedelta(seconds=LOCKOUT_SECONDS)).isoformat()
            _save_auth_store(store)
            log_audit_event(mask_mobile(cid), "customer", "pin_lockout", cid, status="denied")
            return {"success": False, "error": "Too many incorrect PIN attempts. Account locked for 15 minutes."}
        _save_auth_store(store)
        rem = PIN_MAX_ATTEMPTS - attempts
        log_audit_event(mask_mobile(cid), "customer", "pin_login_failed", cid, status="denied")
        return {"success": False, "error": f"Incorrect PIN. {rem} attempt(s) remaining."}

    rec["pin_attempts"] = 0
    rec["locked_until"] = ""
    rec["last_verified_at"] = now.isoformat()
    _save_auth_store(store)

    session = create_session(
        "customer",
        cid,
        "customer",
        ttl_minutes=_session_ttl_minutes(),
        metadata={"auth_method": "pin", "masked_phone": mask_mobile(cid)},
    )
    log_audit_event(mask_mobile(cid), "customer", "customer_login_pin", cid)
    return {"success": True, "session": session, "message": "Signed in with security PIN."}


def verify_customer_session(auth_session, expected_customer_id: str | None = None) -> bool:
    exp_cid = normalize_indian_mobile(expected_customer_id) if expected_customer_id is not None else None
    if expected_customer_id is not None and exp_cid is None:
        return False
    return validate_session(
        auth_session,
        "customer",
        allowed_roles={"customer"},
        expected_subject=exp_cid,
    )


def logout_customer(auth_session) -> dict:
    if isinstance(auth_session, dict):
        cid = auth_session.get("customer_id", "")
        revoke_session(auth_session)
        if cid:
            log_audit_event(mask_mobile(cid), "customer", "customer_logout", cid)
    return {"success": True, "message": "Signed out safely."}


def revoke_all_customer_sessions(phone: str) -> int:
    cid = normalize_indian_mobile(phone)
    if not cid:
        return 0
    return revoke_subject_sessions("customer", cid)

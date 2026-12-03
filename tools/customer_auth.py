"""Secure Customer Authentication (OTP + PIN, rate limiting, attempt lockouts, expiring sessions)."""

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

OTP_EXPIRY_SECONDS = 300
OTP_MAX_ATTEMPTS = 5
OTP_COOLDOWN_SECONDS = 30
OTP_MAX_PER_HOUR = 5
PIN_MAX_ATTEMPTS = 5
LOCKOUT_SECONDS = 900
DEFAULT_CUSTOMER_SESSION_TTL_MINUTES = 480


def is_valid_mobile(phone) -> bool:
    return bool(re.fullmatch(r"[6-9]\d{9}", str(phone or "").strip()))


def mask_mobile(phone: str) -> str:
    cid = str(phone or "").strip()
    if len(cid) == 10:
        return f"{cid[:2]}XXXXXX{cid[-2:]}"
    return "****"


def is_dev_auth_mode_enabled(override=None) -> bool:
    if override is not None:
        return bool(override)
    return os.getenv("TATHVA_DEV_AUTH_MODE", "").strip().lower() in ("1", "true", "yes")


def get_otp_provider_status(dev_mode_override=None) -> dict:
    """Inspect configured OTP delivery channels without fabricating external delivery."""
    from tools.whatsapp_tool import is_whatsapp_configured

    wa_ok = is_whatsapp_configured()
    webhook_url = os.getenv("TATHVA_OTP_WEBHOOK_URL", "").strip()
    webhook_ok = bool(webhook_url.startswith(("https://", "http://")))
    dev_ok = is_dev_auth_mode_enabled(dev_mode_override)

    if wa_ok:
        channel = "whatsapp_cloud"
    elif webhook_ok:
        channel = "otp_webhook"
    else:
        channel = "none"

    return {
        "provider_configured": wa_ok or webhook_ok,
        "channel": channel,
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


def _deliver_otp(phone: str, otp_code: str, provider_info: dict) -> tuple[bool, str]:
    channel = provider_info.get("channel")
    if channel == "whatsapp_cloud":
        from tools.whatsapp_tool import send_whatsapp_text

        msg = (
            f"Your TATHVA verification OTP is {otp_code}. "
            f"Valid for {OTP_EXPIRY_SECONDS // 60} minutes. Do not share this code with anyone."
        )
        res = send_whatsapp_text(phone, msg, category="transactional")
        if res.get("success"):
            return True, "OTP sent via WhatsApp."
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
                json={"phone": f"91{phone}", "otp": otp_code, "ttl_seconds": OTP_EXPIRY_SECONDS},
                headers=headers,
                timeout=10,
            )
            resp.raise_for_status()
            return True, "OTP dispatched via configured OTP provider."
        except requests.RequestException as exc:
            return False, f"OTP provider delivery failed: {exc}"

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


def request_customer_otp(phone: str, *, now_override: datetime | None = None, dev_mode_override=None) -> dict:
    """Issue a time-limited, rate-limited 6-digit OTP (fails closed if no provider and dev mode is off)."""
    cid = str(phone or "").strip()
    if not is_valid_mobile(cid):
        return {"success": False, "error": "Enter a valid 10-digit Indian mobile number (starts with 6–9)."}

    provider = get_otp_provider_status(dev_mode_override=dev_mode_override)
    if not provider["provider_configured"] and not provider["dev_mode_enabled"]:
        log_audit_event(mask_mobile(cid), "customer", "otp_request_blocked", cid, details="no_otp_provider", status="denied")
        return {
            "success": False,
            "provider_configured": False,
            "dev_mode": False,
            "error": (
                "OTP provider is not configured (fail-closed). Configure Meta WhatsApp Cloud API or "
                "TATHVA_OTP_WEBHOOK_URL in .env, sign in with your PIN, or enable Development Auth Mode "
                "(TATHVA_DEV_AUTH_MODE=1) for local testing."
            ),
        }

    now = now_override or datetime.now()
    store = _load_auth_store()
    rec = store["customers"].setdefault(cid, {})

    lock_err = _check_lockout(rec, now)
    if lock_err:
        return {"success": False, "error": lock_err}

    # Prune request timestamps older than 1 hour
    hour_ago = now - timedelta(hours=1)
    recent_reqs = []
    for ts in rec.get("otp_requests", []):
        try:
            dt = datetime.fromisoformat(str(ts))
            if dt >= hour_ago:
                recent_reqs.append(dt)
        except ValueError:
            pass

    if recent_reqs:
        last_dt = max(recent_reqs)
        elapsed = (now - last_dt).total_seconds()
        if elapsed < OTP_COOLDOWN_SECONDS:
            wait_s = int(OTP_COOLDOWN_SECONDS - elapsed) + 1
            return {"success": False, "error": f"Please wait {wait_s}s before requesting another OTP."}

    if len(recent_reqs) >= OTP_MAX_PER_HOUR:
        return {"success": False, "error": "OTP rate limit reached (max 5 requests per hour). Please try later."}

    otp_code = f"{secrets.randbelow(900000) + 100000}"
    otp_salt = os.urandom(16).hex()
    otp_hash = _hash_otp(otp_code, otp_salt)

    if provider["provider_configured"]:
        ok, msg = _deliver_otp(cid, otp_code, provider)
        if not ok:
            log_audit_event(mask_mobile(cid), "customer", "otp_delivery_failed", cid, details=msg, status="error")
            return {"success": False, "provider_configured": True, "error": msg}

    rec["otp_hash"] = otp_hash
    rec["otp_salt"] = otp_salt
    rec["otp_expires_at"] = (now + timedelta(seconds=OTP_EXPIRY_SECONDS)).isoformat()
    rec["otp_attempts"] = 0
    recent_reqs.append(now)
    rec["otp_requests"] = [dt.isoformat() for dt in recent_reqs]
    rec["updated_at"] = now.isoformat()
    _save_auth_store(store)

    if provider["provider_configured"]:
        log_audit_event(mask_mobile(cid), "customer", "otp_issued", cid, details=provider["channel"])
        return {
            "success": True,
            "provider_configured": True,
            "dev_mode": False,
            "channel": provider["channel"],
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
        "dev_otp_preview": otp_code,
        "expires_in_seconds": OTP_EXPIRY_SECONDS,
        "warning": "DEVELOPMENT-ONLY MODE ACTIVE: OTP shown locally because no external OTP provider is configured.",
        "message": f"[DEV MODE] OTP generated for {mask_mobile(cid)}.",
    }


def verify_customer_otp(phone: str, otp_code: str, *, now_override: datetime | None = None) -> dict:
    """Verify a customer OTP with strict expiry, attempt limits, and lockout protection."""
    cid = str(phone or "").strip()
    code = str(otp_code or "").strip()
    if not is_valid_mobile(cid):
        return {"success": False, "error": "Enter a valid 10-digit Indian mobile number."}
    if not re.fullmatch(r"\d{6}", code):
        return {"success": False, "error": "Enter the 6-digit numeric OTP."}

    now = now_override or datetime.now()
    store = _load_auth_store()
    rec = store["customers"].get(cid)
    if not isinstance(rec, dict):
        return {"success": False, "error": "No pending OTP found. Please request an OTP first."}

    lock_err = _check_lockout(rec, now)
    if lock_err:
        _save_auth_store(store)
        return {"success": False, "error": lock_err}

    if not rec.get("otp_hash") or not rec.get("otp_expires_at"):
        return {"success": False, "error": "No active OTP. Please request a new OTP."}

    try:
        exp_dt = datetime.fromisoformat(str(rec["otp_expires_at"]))
    except ValueError:
        rec["otp_hash"] = ""
        _save_auth_store(store)
        return {"success": False, "error": "OTP record invalid. Please request a new OTP."}

    if now > exp_dt:
        rec["otp_hash"] = ""
        rec["otp_salt"] = ""
        rec["otp_expires_at"] = ""
        _save_auth_store(store)
        return {"success": False, "error": "OTP has expired. Please request a new OTP."}

    cand_hash = _hash_otp(code, str(rec.get("otp_salt", "")))
    if not hmac.compare_digest(cand_hash, str(rec.get("otp_hash", ""))):
        attempts = int(rec.get("otp_attempts", 0) or 0) + 1
        rec["otp_attempts"] = attempts
        if attempts >= OTP_MAX_ATTEMPTS:
            rec["otp_hash"] = ""
            rec["otp_salt"] = ""
            rec["otp_expires_at"] = ""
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
    rec["otp_attempts"] = 0
    rec["locked_until"] = ""
    rec["last_verified_at"] = now.isoformat()
    _save_auth_store(store)

    session = create_session(
        "customer",
        cid,
        "customer",
        ttl_minutes=_session_ttl_minutes(),
        metadata={"auth_method": "otp", "masked_phone": mask_mobile(cid)},
    )
    log_audit_event(mask_mobile(cid), "customer", "customer_login_otp", cid)
    return {
        "success": True,
        "session": session,
        "has_pin": bool(rec.get("pin_hash")),
        "message": "Mobile number verified successfully.",
    }


def has_customer_pin(phone: str) -> bool:
    cid = str(phone or "").strip()
    if not is_valid_mobile(cid):
        return False
    rec = _load_auth_store()["customers"].get(cid)
    return bool(isinstance(rec, dict) and rec.get("pin_hash"))


def set_customer_pin(phone: str, pin: str, *, auth_session=None) -> dict:
    """Set or update a customer's salted PBKDF2 PIN (requires an active authenticated customer session)."""
    cid = str(phone or "").strip()
    if not is_valid_mobile(cid):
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
    cid = str(phone or "").strip()
    clean_pin = str(pin or "").strip()
    if not is_valid_mobile(cid) or not re.fullmatch(r"\d{4,8}", clean_pin):
        return {"success": False, "error": "Valid mobile number and 4–8 digit PIN are required."}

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
    return validate_session(
        auth_session,
        "customer",
        allowed_roles={"customer"},
        expected_subject=expected_customer_id,
    )


def logout_customer(auth_session) -> dict:
    if isinstance(auth_session, dict):
        cid = auth_session.get("customer_id", "")
        revoke_session(auth_session)
        if cid:
            log_audit_event(mask_mobile(cid), "customer", "customer_logout", cid)
    return {"success": True, "message": "Signed out safely."}


def revoke_all_customer_sessions(phone: str) -> int:
    return revoke_subject_sessions("customer", str(phone or "").strip())

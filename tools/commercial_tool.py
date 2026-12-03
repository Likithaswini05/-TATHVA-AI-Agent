import hashlib
import hmac
import io
import json
import os
import re
import secrets
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path

from dotenv import load_dotenv
from PIL import Image, ImageDraw, ImageFont

from tools.audit_tool import log_audit_event

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent
OWNER_AUTH_FILE = BASE_DIR / "memory" / "owner_auth.json"
ENQUIRY_FILE = BASE_DIR / "memory" / "enquiries.json"
QUOTATION_FILE = BASE_DIR / "memory" / "quotations.json"
ONBOARDING_FILE = BASE_DIR / "memory" / "onboarding.json"

_ACTIVE_OWNER_SESSIONS = {}

ENQUIRY_STATUSES = [
    "New",
    "Contacted",
    "Demo Scheduled",
    "Requirements Collected",
    "Quotation Prepared",
    "Negotiation",
    "Accepted",
    "Rejected",
]

QUOTATION_STATUSES = [
    "Draft",
    "Sent to Dealer",
    "Negotiation",
    "Accepted",
    "Expired",
    "Rejected",
]

ONBOARDING_STEPS = [
    "1. Dealer enquiry",
    "2. Requirement discussion",
    "3. Live demo",
    "4. Private quotation",
    "5. Negotiation",
    "6. Purchase agreement",
    "7. Payment verification",
    "8. Domain and hosting setup",
    "9. Business branding",
    "10. Product upload",
    "11. Payment configuration",
    "12. Delivery configuration",
    "13. Admin account setup",
    "14. Functional testing",
    "15. Dealer training",
    "16. Final handover",
]

HANDOVER_CHECKLIST = [
    "Dedicated Customer Storefront deployed & verified",
    "Private Admin Dashboard credentials created & tested",
    "Business branding, logo & store policies configured",
    "Initial product catalogue & seller photos uploaded",
    "COD & Direct UPI ID configured with manual verification SOP",
    "Delivery & Smart Location geocoding verified",
    "Groq AI & Whisper keys configured securely in .env",
    "SQLite/PostgreSQL database backup & restore verified",
    "Dealer Admin training & documentation handed over",
    "Signed one-time license agreement & handover acknowledgement",
]


def _read_json(path, default):
    if not path.exists():
        return default
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4, ensure_ascii=False)
    os.replace(tmp, path)


# ============================================================
# OWNER AUTHENTICATION (STRICTLY SEPARATE ROLE = 'owner')
# ============================================================


def _hash_pw(password, salt_hex=None):
    salt = bytes.fromhex(salt_hex) if salt_hex else os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 200_000)
    return salt.hex(), digest.hex()


def has_owner_account():
    if os.getenv("TATHVA_OWNER_USERNAME", "").strip() and os.getenv("TATHVA_OWNER_PASSWORD", "").strip():
        return True
    rec = _read_json(OWNER_AUTH_FILE, {})
    return bool(rec.get("owners"))


def setup_initial_owner(username, password):
    if has_owner_account():
        return {"success": False, "error": "TATHVA Owner account already exists."}
    uname = (username or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_.-]{3,32}", uname):
        return {"success": False, "error": "Owner username must be 3–32 characters."}
    if not isinstance(password, str) or len(password) < 8:
        return {"success": False, "error": "Owner password must be at least 8 characters."}

    salt_hex, hash_hex = _hash_pw(password)
    _write_json(
        OWNER_AUTH_FILE,
        {
            "owners": {
                uname: {
                    "username": uname,
                    "role": "owner",
                    "salt": salt_hex,
                    "password_hash": hash_hex,
                    "created_at": datetime.now().isoformat(),
                }
            }
        },
    )
    log_audit_event(uname, "owner", "owner_account_created", uname)
    return {"success": True, "message": f"Owner account '{uname}' created successfully."}


def authenticate_owner(username, password):
    uname = (username or "").strip()
    pwd = password or ""
    if not uname or not pwd:
        return {"success": False, "error": "Username and password are required."}

    env_u = os.getenv("TATHVA_OWNER_USERNAME", "").strip()
    env_p = os.getenv("TATHVA_OWNER_PASSWORD", "").strip()
    if env_u and env_p and hmac.compare_digest(uname, env_u) and hmac.compare_digest(pwd, env_p):
        tok = secrets.token_urlsafe(32)
        sess = {"authenticated": True, "username": uname, "role": "owner", "token": tok, "login_at": datetime.now().isoformat()}
        _ACTIVE_OWNER_SESSIONS[tok] = sess
        log_audit_event(uname, "owner", "owner_login")
        return {"success": True, "session": sess}

    recs = _read_json(OWNER_AUTH_FILE, {}).get("owners", {})
    rec = recs.get(uname)
    if rec and rec.get("role") == "owner":
        _, cand = _hash_pw(pwd, rec.get("salt"))
        if hmac.compare_digest(cand, rec.get("password_hash", "")):
            tok = secrets.token_urlsafe(32)
            sess = {"authenticated": True, "username": uname, "role": "owner", "token": tok, "login_at": datetime.now().isoformat()}
            _ACTIVE_OWNER_SESSIONS[tok] = sess
            log_audit_event(uname, "owner", "owner_login")
            return {"success": True, "session": sess}

    log_audit_event(uname or "unknown", "owner", "owner_login_failed", status="denied")
    return {"success": False, "error": "Invalid TATHVA Owner credentials."}


def logout_owner(owner_session):
    if isinstance(owner_session, dict):
        tok = owner_session.get("token")
        if tok:
            _ACTIVE_OWNER_SESSIONS.pop(tok, None)
            log_audit_event(owner_session.get("username", "owner"), "owner", "owner_logout")
    return {"success": True, "message": "Signed out of Owner Portal."}


def verify_owner_session(owner_session):
    if not isinstance(owner_session, dict):
        return False
    if owner_session.get("role") != "owner" or owner_session.get("authenticated") is not True:
        return False
    tok = owner_session.get("token")
    return bool(tok and tok in _ACTIVE_OWNER_SESSIONS)


def _require_owner(owner_session):
    if not verify_owner_session(owner_session):
        return {"success": False, "error": "Unauthorized: Valid TATHVA Owner authentication required."}
    return None


# ============================================================
# PUBLIC DEALER ENQUIRY SUBMISSION
# ============================================================


def submit_dealer_enquiry(
    *,
    business_name,
    dealer_name,
    phone,
    email,
    location,
    business_type,
    challenges="",
    required_features=None,
    preferred_contact_method="Phone / Call",
    additional_requirements="",
    inquiry_type="Quote Request",
):
    if not all(isinstance(x, str) and x.strip() for x in (business_name, dealer_name, location)):
        return {"success": False, "error": "Business name, dealer name, and location are required."}

    cleaned_phone = re.sub(r"[\s+\-()]", "", str(phone or ""))
    if not re.fullmatch(r"\d{10,15}", cleaned_phone):
        return {"success": False, "error": "Enter a valid 10–15 digit contact phone number."}

    cleaned_email = (email or "").strip()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", cleaned_email):
        return {"success": False, "error": "Enter a valid business email address."}

    enquiries = _read_json(ENQUIRY_FILE, [])
    enq_id = "ENQ-" + uuid.uuid4().hex[:8].upper()
    now = datetime.now().isoformat()

    record = {
        "enquiry_id": enq_id,
        "inquiry_type": inquiry_type,
        "business_name": business_name.strip(),
        "dealer_name": dealer_name.strip(),
        "phone": cleaned_phone,
        "email": cleaned_email,
        "location": location.strip(),
        "business_type": (business_type or "Fashion Boutique").strip(),
        "challenges": (challenges or "").strip(),
        "required_features": list(required_features or []),
        "preferred_contact_method": preferred_contact_method,
        "additional_requirements": (additional_requirements or "").strip(),
        "status": "New",
        "owner_notes": "",
        "created_at": now,
        "updated_at": now,
    }
    enquiries.append(record)
    _write_json(ENQUIRY_FILE, enquiries)
    log_audit_event(dealer_name.strip(), "public_dealer", "submit_enquiry", enq_id)

    return {
        "success": True,
        "enquiry_id": enq_id,
        "message": (
            f"Thank you! Your enquiry ({enq_id}) has been received. "
            "Pricing is personalized and available on request — the TATHVA owner will contact you privately."
        ),
    }


# ============================================================
# OWNER-ONLY ENQUIRY, QUOTATION & PDF GENERATION
# ============================================================


def owner_list_enquiries(owner_session):
    denied = _require_owner(owner_session)
    if denied:
        return denied
    enquiries = _read_json(ENQUIRY_FILE, [])
    return {"success": True, "enquiries": list(reversed(enquiries))}


def owner_update_enquiry(owner_session, enquiry_id, new_status, owner_notes=None):
    denied = _require_owner(owner_session)
    if denied:
        return denied
    if new_status not in ENQUIRY_STATUSES:
        return {"success": False, "error": "Invalid enquiry status."}

    enquiries = _read_json(ENQUIRY_FILE, [])
    target = next((e for e in enquiries if e.get("enquiry_id") == enquiry_id), None)
    if not target:
        return {"success": False, "error": "Enquiry not found."}

    target["status"] = new_status
    if owner_notes is not None:
        target["owner_notes"] = owner_notes.strip()
    target["updated_at"] = datetime.now().isoformat()
    _write_json(ENQUIRY_FILE, enquiries)
    log_audit_event(owner_session["username"], "owner", "update_enquiry", enquiry_id, f"status={new_status}")
    return {"success": True, "message": f"Updated enquiry {enquiry_id} to '{new_status}'.", "enquiry": target}


def owner_create_quotation(
    owner_session,
    *,
    enquiry_id,
    negotiated_amount,
    selected_features,
    installation_training_cost=0,
    optional_maintenance_cost=0,
    third_party_costs_note="",
    validity_days=14,
    notes="",
):
    denied = _require_owner(owner_session)
    if denied:
        return denied

    enquiries = _read_json(ENQUIRY_FILE, [])
    enq = next((e for e in enquiries if e.get("enquiry_id") == enquiry_id), None)
    if not enq:
        return {"success": False, "error": "Referenced dealer enquiry not found."}

    try:
        base_amt = float(negotiated_amount)
        setup_amt = float(installation_training_cost or 0)
        maint_amt = float(optional_maintenance_cost or 0)
        val_days = int(validity_days or 14)
        if base_amt <= 0 or setup_amt < 0 or maint_amt < 0 or val_days < 1:
            raise ValueError
    except (TypeError, ValueError):
        return {"success": False, "error": "Enter valid non-negative amounts and positive validity days."}

    qid = "QT-" + uuid.uuid4().hex[:8].upper()
    valid_until = (date.today() + timedelta(days=val_days)).isoformat()
    now = datetime.now().isoformat()

    quote = {
        "quotation_id": qid,
        "enquiry_id": enquiry_id,
        "business_name": enq["business_name"],
        "dealer_name": enq["dealer_name"],
        "dealer_email": enq["email"],
        "dealer_phone": enq["phone"],
        "negotiated_software_amount": round(base_amt, 2),
        "installation_training_cost": round(setup_amt, 2),
        "optional_maintenance_cost": round(maint_amt, 2),
        "total_agreed_onetime": round(base_amt + setup_amt, 2),
        "selected_features": list(selected_features or []),
        "third_party_costs_note": (
            third_party_costs_note.strip()
            or "Hosting, domain renewal, Groq/AI API usage, SMS/WhatsApp, and payment gateway fees are billed separately at actuals."
        ),
        "validity_days": val_days,
        "valid_until": valid_until,
        "notes": (notes or "").strip(),
        "status": "Draft",
        "created_by": owner_session["username"],
        "created_at": now,
        "updated_at": now,
    }

    quotes = _read_json(QUOTATION_FILE, [])
    quotes.append(quote)
    _write_json(QUOTATION_FILE, quotes)

    enq["status"] = "Quotation Prepared"
    enq["updated_at"] = now
    _write_json(ENQUIRY_FILE, enquiries)

    log_audit_event(owner_session["username"], "owner", "create_quotation", qid, f"enquiry={enquiry_id}")
    return {"success": True, "message": f"Private quotation {qid} created for {enq['business_name']}.", "quotation": quote}


def owner_list_quotations(owner_session, enquiry_id=None):
    denied = _require_owner(owner_session)
    if denied:
        return denied
    quotes = _read_json(QUOTATION_FILE, [])
    if enquiry_id:
        quotes = [q for q in quotes if q.get("enquiry_id") == enquiry_id]
    return {"success": True, "quotations": list(reversed(quotes))}


def owner_update_quotation_status(owner_session, quotation_id, new_status, accepted_confirmed=False):
    denied = _require_owner(owner_session)
    if denied:
        return denied
    if new_status not in QUOTATION_STATUSES:
        return {"success": False, "error": "Invalid quotation status."}
    if new_status == "Accepted" and accepted_confirmed is not True:
        return {"success": False, "error": "Explicit confirmation is required before marking a deal as Accepted."}

    quotes = _read_json(QUOTATION_FILE, [])
    q = next((x for x in quotes if x.get("quotation_id") == quotation_id), None)
    if not q:
        return {"success": False, "error": "Quotation not found."}

    now = datetime.now().isoformat()
    q["status"] = new_status
    q["updated_at"] = now
    _write_json(QUOTATION_FILE, quotes)

    if new_status == "Accepted":
        enquiries = _read_json(ENQUIRY_FILE, [])
        for e in enquiries:
            if e.get("enquiry_id") == q["enquiry_id"]:
                e["status"] = "Accepted"
                e["updated_at"] = now
        _write_json(ENQUIRY_FILE, enquiries)
        _ensure_onboarding_record(q)

    log_audit_event(owner_session["username"], "owner", "update_quotation_status", quotation_id, f"status={new_status}")
    return {"success": True, "message": f"Quotation {quotation_id} updated to '{new_status}'.", "quotation": q}


def generate_quotation_pdf_bytes(owner_session, quotation_id):
    """Generate a private PDF quotation document for an authorized owner."""
    denied = _require_owner(owner_session)
    if denied:
        return denied

    quotes = _read_json(QUOTATION_FILE, [])
    q = next((x for x in quotes if x.get("quotation_id") == quotation_id), None)
    if not q:
        return {"success": False, "error": "Quotation not found."}

    # Render clean A4-proportioned PDF page via Pillow
    width, height = 1240, 1754
    img = Image.new("RGB", (width, height), (250, 248, 245))
    draw = ImageDraw.Draw(img)
    font = ImageFont.load_default()

    # Header bar
    draw.rectangle([0, 0, width, 150], fill=(109, 23, 72))
    draw.rectangle([0, 150, width, 158], fill=(214, 166, 60))
    draw.text((60, 45), "TATHVA - PRIVATE COMMERCIAL QUOTATION", fill=(255, 255, 255), font=font)
    draw.text((60, 85), f"Quotation ID: {q['quotation_id']}   |   Status: {q['status']}   |   Valid Until: {q['valid_until']}", fill=(250, 248, 245), font=font)

    y = 200
    lines = [
        f"Prepared For Business : {q['business_name']}",
        f"Dealer Contact Name   : {q['dealer_name']}",
        f"Phone / Email         : {q['dealer_phone']} | {q['dealer_email']}",
        f"Linked Enquiry ID     : {q['enquiry_id']}",
        "--------------------------------------------------------------------------------",
        "ONE-TIME SOFTWARE & INSTALLATION BREAKDOWN (CONFIDENTIAL)",
        f"Agreed Software License Amount : INR {q['negotiated_software_amount']:,.2f}",
        f"Installation & Training Cost   : INR {q['installation_training_cost']:,.2f}",
        f"Total One-Time Payable         : INR {q['total_agreed_onetime']:,.2f}",
        f"Optional Annual Maintenance    : INR {q['optional_maintenance_cost']:,.2f} / year (optional)",
        "--------------------------------------------------------------------------------",
        "AGREED FEATURES INCLUDED:",
    ]
    for feat in q.get("selected_features") or ["Standard TATHVA Platform"]:
        lines.append(f"  * {feat}")

    lines.extend([
        "--------------------------------------------------------------------------------",
        "RECURRING & THIRD-PARTY OPERATING COSTS (SEPARATE FROM ONE-TIME PURCHASE):",
        q.get("third_party_costs_note", ""),
        "Note: One-time software license does not include free lifetime hosting, domain renewal,",
        "AI API consumption, SMS/WhatsApp, or payment gateway charges.",
    ])
    if q.get("notes"):
        lines.extend(["--------------------------------------------------------------------------------", "NOTES:", q["notes"]])

    for line in lines:
        # Simple wrap for long lines
        while len(line) > 95:
            draw.text((60, y), line[:95], fill=(17, 24, 39), font=font)
            line = line[95:]
            y += 28
        draw.text((60, y), line, fill=(17, 24, 39), font=font)
        y += 32

    draw.rectangle([0, height - 80, width, height], fill=(237, 229, 218))
    draw.text((60, height - 50), "TATHVA Private Quotation - Strictly Confidential to Named Dealer", fill=(31, 41, 55), font=font)

    buf = io.BytesIO()
    img.save(buf, format="PDF", resolution=150.0)
    log_audit_event(owner_session["username"], "owner", "export_quotation_pdf", quotation_id)
    return {"success": True, "pdf_bytes": buf.getvalue(), "filename": f"{q['quotation_id']}_{q['business_name'].replace(' ', '_')}.pdf"}


# ============================================================
# 16-STEP DEALER ONBOARDING & HANDOVER
# ============================================================


def _ensure_onboarding_record(quotation):
    records = _read_json(ONBOARDING_FILE, [])
    eid = quotation["enquiry_id"]
    if any(r.get("enquiry_id") == eid for r in records):
        return
    now = datetime.now().isoformat()
    rec = {
        "onboarding_id": "ONB-" + uuid.uuid4().hex[:6].upper(),
        "enquiry_id": eid,
        "quotation_id": quotation["quotation_id"],
        "business_name": quotation["business_name"],
        "dealer_name": quotation["dealer_name"],
        "completed_steps": ["1. Dealer enquiry", "2. Requirement discussion", "3. Live demo", "4. Private quotation", "5. Negotiation", "6. Purchase agreement"],
        "handover_checklist": {item: False for item in HANDOVER_CHECKLIST},
        "install_notes": "",
        "updated_at": now,
    }
    records.append(rec)
    _write_json(ONBOARDING_FILE, records)


def owner_list_onboarding(owner_session):
    denied = _require_owner(owner_session)
    if denied:
        return denied
    return {"success": True, "records": list(reversed(_read_json(ONBOARDING_FILE, [])))}


def owner_update_onboarding(owner_session, onboarding_id, completed_steps, checklist_dict, install_notes=""):
    denied = _require_owner(owner_session)
    if denied:
        return denied
    records = _read_json(ONBOARDING_FILE, [])
    rec = next((r for r in records if r.get("onboarding_id") == onboarding_id), None)
    if not rec:
        return {"success": False, "error": "Onboarding record not found."}
    rec["completed_steps"] = [s for s in completed_steps if s in ONBOARDING_STEPS]
    rec["handover_checklist"] = {k: bool(v) for k, v in (checklist_dict or {}).items()}
    rec["install_notes"] = (install_notes or "").strip()
    rec["updated_at"] = datetime.now().isoformat()
    _write_json(ONBOARDING_FILE, records)
    log_audit_event(owner_session["username"], "owner", "update_onboarding", onboarding_id)
    return {"success": True, "message": "Onboarding progress & handover checklist updated.", "record": rec}

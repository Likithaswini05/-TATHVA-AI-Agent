import json
import os
import re
import uuid
from datetime import datetime, timedelta
from pathlib import Path

from tools.audit_tool import log_audit_event
from tools.cart_tool import load_cart
from tools.customer_memory import _write_memory, get_customer_memory, load_memory
from tools.file_utils import atomic_write_json, locked_read_json
from tools.offers_tool import get_active_dealer_id
from tools.order_tool import get_customer_orders


def _require_admin(auth_session, perm="offers"):
    from tools.admin_tool import _require_admin as _core_require_admin

    return _core_require_admin(auth_session, required_perm=perm)

BASE_DIR = Path(__file__).resolve().parent.parent
ABANDONED_FILE = BASE_DIR / "data" / "abandoned_carts.json"


def _load_abandoned_logs():
    return locked_read_json(ABANDONED_FILE, [])


def _save_abandoned_logs(rows):
    atomic_write_json(ABANDONED_FILE, rows, indent=4, ensure_ascii=False)


def set_customer_reminder_consent(customer_id, consent_given):
    """Explicit opt-in / opt-out per customer for cart & restock reminders."""
    cid = str(customer_id or "").strip()
    if not re.fullmatch(r"[6-9]\d{9}", cid):
        return {"success": False, "error": "Valid 10-digit customer mobile number is required."}
    memory = load_memory()
    prof = memory.setdefault(cid, {})
    prof["marketing_consent"] = bool(consent_given)
    prof["consent_updated_at"] = datetime.now().isoformat()
    prof["last_updated"] = datetime.now().isoformat()
    _write_memory(memory)
    return {
        "success": True,
        "consent": bool(consent_given),
        "message": "Cart & restock reminder preference saved.",
    }


def get_customer_reminder_consent(customer_id):
    prof = get_customer_memory(customer_id)
    if not isinstance(prof, dict):
        return False
    return bool(prof.get("marketing_consent", False))


def admin_scan_abandoned_carts(auth_session, min_inactive_minutes=30, cooldown_hours=24, dealer_id=None, now_override=None):
    denied = _require_admin(auth_session)
    if denied:
        return denied
    did = get_active_dealer_id(dealer_id)
    now = now_override or datetime.now()
    cutoff = now - timedelta(minutes=max(0, int(min_inactive_minutes)))
    cooldown_cutoff = now - timedelta(hours=max(1, int(cooldown_hours)))

    cart_data = load_cart()
    logs = _load_abandoned_logs()

    eligible_with_consent = []
    skipped_no_consent = []
    skipped_cooldown = []

    for cid, items_map in cart_data.items():
        if not isinstance(items_map, dict) or not items_map:
            continue
        item_list = list(items_map.values())
        # Determine most recent cart activity timestamp
        latest_ts = None
        for it in item_list:
            raw_ts = it.get("updated_at") or it.get("added_at")
            if raw_ts:
                try:
                    dt = datetime.fromisoformat(str(raw_ts))
                    if latest_ts is None or dt > latest_ts:
                        latest_ts = dt
                except ValueError:
                    pass
        if latest_ts is None:
            latest_ts = now - timedelta(minutes=min_inactive_minutes + 1)

        if latest_ts > cutoff:
            continue  # Cart is still active

        # Exclude customers who completed an order after latest cart activity
        orders = get_customer_orders(cid)
        purchased_after = False
        for o in orders:
            if str(o.get("status", "")).lower() == "cancelled":
                continue
            try:
                odt = datetime.fromisoformat(str(o.get("order_date", "")))
                if odt >= latest_ts:
                    purchased_after = True
                    break
            except ValueError:
                pass
        if purchased_after:
            continue

        total_val = round(sum(float(i.get("unit_price", 0)) * int(i.get("quantity", 1)) for i in item_list), 2)
        summary_str = ", ".join(f"{i.get('product_name')} x{i.get('quantity', 1)}" for i in item_list)
        rec = {
            "customer_id": cid,
            "items_count": len(item_list),
            "cart_total": total_val,
            "summary": summary_str,
            "last_activity": latest_ts.isoformat(),
            "dealer_id": did,
        }

        if not get_customer_reminder_consent(cid):
            skipped_no_consent.append(rec)
            continue

        recent_sent = any(
            l.get("customer_id") == cid
            and get_active_dealer_id(l.get("dealer_id")) == did
            and datetime.fromisoformat(l["created_at"]) >= cooldown_cutoff
            for l in logs
            if l.get("created_at")
        )
        if recent_sent:
            skipped_cooldown.append(rec)
        else:
            eligible_with_consent.append(rec)

    return {
        "success": True,
        "eligible_with_consent": eligible_with_consent,
        "skipped_no_consent": skipped_no_consent,
        "skipped_cooldown": skipped_cooldown,
        "logs": [l for l in reversed(logs) if get_active_dealer_id(l.get("dealer_id")) == did],
    }


def admin_send_abandoned_cart_reminder(auth_session, customer_id, coupon_code="", dealer_id=None):
    denied = _require_admin(auth_session)
    if denied:
        return denied
    cid = str(customer_id or "").strip()
    if not get_customer_reminder_consent(cid):
        return {"success": False, "error": f"Cannot send recovery reminder to {cid}: customer has NOT consented."}

    did = get_active_dealer_id(dealer_id)
    cart_items = list((load_cart().get(cid) or {}).values())
    if not cart_items:
        return {"success": False, "error": "Customer cart is now empty."}

    item_names = ", ".join(i.get("product_name", "Item") for i in cart_items)
    promo_note = f" Use coupon {coupon_code.strip().upper()} at checkout." if coupon_code and coupon_code.strip() else ""
    msg = f"Namaste from TATHVA! Your selected outfit(s) ({item_names}) are waiting in your cart.{promo_note}"

    channel = "manual_log_only"
    delivery_status = "logged_pending_channel"
    detail = "WhatsApp API credentials not configured in .env; logged cleanly without sending external message."
    try:
        from tools.whatsapp_tool import is_whatsapp_configured, send_whatsapp_text

        if is_whatsapp_configured():
            wa_res = send_whatsapp_text(cid, msg, category="abandoned_cart_recovery")
            channel = "whatsapp_cloud"
            if wa_res.get("success"):
                delivery_status = "sent"
                detail = wa_res.get("message", "Sent via WhatsApp Cloud API.")
            else:
                delivery_status = "failed"
                detail = wa_res.get("error", "WhatsApp API send failed.")
    except ImportError:
        pass

    logs = _load_abandoned_logs()
    entry = {
        "recovery_id": "REC-" + uuid.uuid4().hex[:8].upper(),
        "dealer_id": did,
        "customer_id": cid,
        "coupon_code": coupon_code.strip().upper() if coupon_code else "",
        "message_preview": msg,
        "channel": channel,
        "delivery_status": delivery_status,
        "detail": detail,
        "triggered_by": auth_session.get("username", "admin"),
        "created_at": datetime.now().isoformat(),
    }
    logs.append(entry)
    _save_abandoned_logs(logs)
    log_audit_event(auth_session.get("username"), "admin", "abandoned_cart_reminder", cid, details=delivery_status)
    return {"success": True, "entry": entry, "message": detail}


def admin_get_abandoned_cart_attribution(auth_session, dealer_id=None):
    """Attribute post-reminder orders and coupon redemptions to abandoned cart recovery logs."""
    from tools.order_tool import _load_orders

    denied = _require_admin(auth_session)
    if denied:
        return denied
    did = get_active_dealer_id(dealer_id)
    logs = [l for l in _load_abandoned_logs() if get_active_dealer_id(l.get("dealer_id")) == did]
    orders = [
        o for o in _load_orders()
        if get_active_dealer_id(o.get("dealer_id")) == did and str(o.get("status", "")).lower() != "cancelled"
    ]

    attributed = []
    recovered_revenue = 0.0
    coupon_attributed_count = 0
    for rec in logs:
        cid = rec.get("customer_id", "")
        rec_ts = rec.get("created_at", "")
        rec_cpn = str(rec.get("coupon_code") or "").strip().upper()
        try:
            rec_dt = datetime.fromisoformat(str(rec_ts))
        except ValueError:
            continue

        matched_ord = None
        for o in orders:
            if str(o.get("phone", "")).strip() != cid:
                continue
            try:
                odt = datetime.fromisoformat(str(o.get("order_date", "")))
            except ValueError:
                continue
            if odt >= rec_dt:
                matched_ord = o
                break

        if matched_ord:
            used_cpn = str(matched_ord.get("applied_coupon_code") or "").strip().upper()
            cpn_matched = bool(rec_cpn and used_cpn == rec_cpn)
            if cpn_matched:
                coupon_attributed_count += 1
            amt = float(matched_ord.get("total_price", 0) or 0)
            recovered_revenue = round(recovered_revenue + amt, 2)
            attributed.append(
                {
                    "recovery_id": rec.get("recovery_id"),
                    "customer_id": cid,
                    "order_id": matched_ord.get("order_id"),
                    "recovery_coupon": rec_cpn,
                    "used_coupon": used_cpn,
                    "coupon_matched": cpn_matched,
                    "recovered_amount": amt,
                }
            )

    return {
        "success": True,
        "dealer_id": did,
        "total_reminders_logged": len(logs),
        "recovered_orders": len(attributed),
        "coupon_attributed_orders": coupon_attributed_count,
        "recovered_revenue": recovered_revenue,
        "attributions": attributed,
    }

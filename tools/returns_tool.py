import json
import os
import re
import uuid
from datetime import datetime, timedelta
from pathlib import Path

from tools.audit_tool import log_audit_event
from tools.offers_tool import get_active_dealer_id, revert_order_redemption
from tools.order_tool import _load_orders, get_customer_orders
from tools.product_tool import load_products, save_products

BASE_DIR = Path(__file__).resolve().parent.parent
RETURNS_FILE = BASE_DIR / "data" / "returns.json"

RETURN_TYPES = ["Return & Refund", "Size Exchange", "Product Exchange"]
RETURN_STATUSES = [
    "Requested",
    "Approved - Pickup Scheduled",
    "Received & Inspected",
    "Exchange Dispatched",
    "Refund Processed",
    "Completed",
    "Rejected",
]
REFUND_STATUSES = [
    "Pending Review",
    "Not Applicable (Exchange)",
    "Refund Pending",
    "Refund Completed",
    "Rejected",
]


def _load_returns():
    if not RETURNS_FILE.exists():
        return []
    try:
        with open(RETURNS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except (OSError, ValueError):
        return []


def _save_returns(rows):
    RETURNS_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = RETURNS_FILE.with_suffix(".json.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(rows, f, indent=4, ensure_ascii=False)
    os.replace(tmp, RETURNS_FILE)


def _require_staff_perm(auth_session, perm="returns"):
    from tools.admin_tool import _require_admin

    return _require_admin(auth_session, required_perm=perm)


def request_return_or_exchange(
    customer_id,
    order_id,
    request_type,
    reason,
    requested_size="",
    exchange_notes="",
    return_window_days=7,
    dealer_id=None,
):
    cid = str(customer_id or "").strip()
    if not re.fullmatch(r"[6-9]\d{9}", cid):
        return {"success": False, "error": "Valid 10-digit customer mobile number is required."}

    if request_type not in RETURN_TYPES:
        return {"success": False, "error": f"Request type must be one of: {', '.join(RETURN_TYPES)}."}
    if not str(reason or "").strip():
        return {"success": False, "error": "Please describe the reason for your return or exchange."}
    if "exchange" in request_type.lower() and not (str(requested_size or "").strip() or str(exchange_notes or "").strip()):
        return {"success": False, "error": "Please specify requested exchange size or replacement details."}

    orders = get_customer_orders(cid)
    order = next((o for o in orders if str(o.get("order_id", "")).upper() == str(order_id or "").strip().upper()), None)
    if not order:
        return {"success": False, "error": "Order not found under your customer mobile number."}

    if str(order.get("status", "")).lower() == "cancelled":
        return {"success": False, "error": "Cancelled orders are not eligible for return or exchange."}

    is_delivered = (
        str(order.get("dispatch_status", "")).lower() == "delivered"
        or str(order.get("status", "")).lower() == "delivered"
    )
    if not is_delivered:
        return {
            "success": False,
            "error": "Returns and exchanges can be requested only after order delivery (use Cancel Order prior to dispatch).",
        }

    deliv_str = order.get("delivered_at") or order.get("order_date")
    if deliv_str and int(return_window_days or 7) > 0:
        try:
            deliv_dt = datetime.fromisoformat(str(deliv_str))
            if datetime.now() > deliv_dt + timedelta(days=int(return_window_days)):
                return {
                    "success": False,
                    "error": f"The {return_window_days}-day return/exchange window from delivery has elapsed.",
                }
        except ValueError:
            pass

    returns = _load_returns()
    existing_open = next(
        (
            r for r in returns
            if r.get("order_id") == order["order_id"]
            and r.get("status") not in ("Completed", "Rejected")
        ),
        None,
    )
    if existing_open:
        return {
            "success": False,
            "error": f"An active return/exchange request ({existing_open['return_id']}) already exists for this order.",
        }

    did = get_active_dealer_id(dealer_id or order.get("dealer_id"))
    now = datetime.now().isoformat()
    rec = {
        "return_id": "RMA-" + uuid.uuid4().hex[:8].upper(),
        "dealer_id": did,
        "order_id": order["order_id"],
        "customer_id": cid,
        "product_name": order.get("product_name", ""),
        "product_id": order.get("product_id", ""),
        "ordered_size": order.get("size", ""),
        "quantity": int(order.get("quantity", 1) or 1),
        "order_total": float(order.get("total_price", 0) or 0),
        "request_type": request_type,
        "reason": str(reason).strip(),
        "requested_size": str(requested_size or "").strip(),
        "exchange_notes": str(exchange_notes or "").strip(),
        "status": "Requested",
        "refund_status": "Not Applicable (Exchange)" if "Exchange" in request_type else "Pending Review",
        "refund_amount": 0.0,
        "restocked": False,
        "admin_note": "",
        "created_at": now,
        "updated_at": now,
    }
    returns.append(rec)
    _save_returns(returns)
    return {
        "success": True,
        "message": f"Return/Exchange request {rec['return_id']} submitted for boutique review.",
        "request": rec,
    }


def get_customer_returns(customer_id):
    cid = str(customer_id or "").strip()
    if not re.fullmatch(r"[6-9]\d{9}", cid):
        return []
    rows = [r for r in _load_returns() if r.get("customer_id") == cid]
    rows.sort(key=lambda r: r.get("created_at", ""), reverse=True)
    return rows


def admin_list_returns(auth_session, dealer_id=None):
    denied = _require_staff_perm(auth_session, perm="returns")
    if denied:
        return denied
    did = get_active_dealer_id(dealer_id)
    rows = [r for r in _load_returns() if get_active_dealer_id(r.get("dealer_id")) == did]
    rows.sort(key=lambda r: r.get("created_at", ""), reverse=True)
    return {"success": True, "returns": rows}


def admin_update_return_status(
    auth_session,
    return_id,
    new_status,
    refund_status=None,
    refund_amount=None,
    admin_note="",
    restore_stock=False,
    dealer_id=None,
):
    denied = _require_staff_perm(auth_session, perm="returns")
    if denied:
        return denied
    if new_status not in RETURN_STATUSES:
        return {"success": False, "error": "Invalid return/exchange status."}

    did = get_active_dealer_id(dealer_id)
    rows = _load_returns()
    target = next(
        (r for r in rows if r.get("return_id") == return_id and get_active_dealer_id(r.get("dealer_id")) == did),
        None,
    )
    if not target:
        return {"success": False, "error": "Return/Exchange request not found."}

    if refund_status:
        if refund_status not in REFUND_STATUSES:
            return {"success": False, "error": "Invalid refund status."}
        target["refund_status"] = refund_status

    if refund_amount is not None:
        try:
            ramt = round(float(refund_amount), 2)
            max_amt = float(target.get("order_total", 0) or 0)
            if ramt < 0 or ramt > max_amt:
                return {"success": False, "error": f"Refund amount must be between ₹0 and order total (₹{max_amt:,.2f})."}
            target["refund_amount"] = ramt
        except (TypeError, ValueError):
            return {"success": False, "error": "Invalid refund amount."}

    if restore_stock and not target.get("restocked"):
        prods = load_products(include_drafts=True)
        for p in prods:
            if p.get("name", "").lower() == str(target.get("product_name", "")).lower():
                p["stock"] = int(p.get("stock", 0) or 0) + int(target.get("quantity", 1) or 1)
                save_products(prods)
                target["restocked"] = True
                break

    if target.get("refund_status") == "Refund Completed" and target.get("request_type") == "Return & Refund":
        revert_order_redemption(target["order_id"])

    target["status"] = new_status
    if admin_note is not None:
        target["admin_note"] = str(admin_note).strip()
    target["updated_by"] = auth_session.get("username", "admin")
    target["updated_at"] = datetime.now().isoformat()
    _save_returns(rows)
    log_audit_event(auth_session.get("username"), auth_session.get("role", "admin"), "update_return", return_id, details=new_status)
    return {"success": True, "message": f"Updated {return_id} to '{new_status}'.", "request": target}

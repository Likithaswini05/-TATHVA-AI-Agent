"""Return Merchandise Authorization (RMA), Inspection, Exchange & Refund Tracking."""

import re
import uuid
from datetime import datetime, timedelta
from pathlib import Path

from tools.audit_tool import log_audit_event
from tools.db_store import sync_order_to_db, sync_return_to_db
from tools.file_utils import atomic_write_json, locked_read_json
from tools.offers_tool import get_active_dealer_id, revert_order_redemption
from tools.order_tool import _load_orders, _write_orders, get_customer_orders
from tools.product_tool import load_products, save_products

BASE_DIR = Path(__file__).resolve().parent.parent
RETURNS_FILE = BASE_DIR / "data" / "returns.json"
RETURN_IMG_DIR = BASE_DIR / "memory" / "return_images"

RETURN_TYPES = ["Return & Refund", "Size Exchange", "Product Exchange"]
RETURN_REASONS = [
    "Size / Fit Issue",
    "Colour / Shade Mismatch",
    "Damaged / Defective on Arrival",
    "Wrong Item Received",
    "Quality Not as Expected",
    "Other",
]
INSPECTION_STATUSES = [
    "Pending Inspection",
    "Passed - Unused & Tags Intact",
    "Failed - Damaged / Used",
]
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
    "Refund Initiated",
    "Refund Completed",
    "Rejected",
]

_RETURN_TO_ORDER_STATUS = {
    "Requested": "Return Requested",
    "Approved - Pickup Scheduled": "Return Approved",
    "Received & Inspected": "Returned",
    "Exchange Dispatched": "Exchange Completed",
    "Refund Processed": "Refunded",
    "Completed": None,  # derived from request_type
    "Rejected": "Delivered",
}

_ALLOWED_RETURN_TRANSITIONS = {
    "Requested": {"Requested", "Approved - Pickup Scheduled", "Received & Inspected", "Exchange Dispatched", "Refund Processed", "Completed", "Rejected"},
    "Approved - Pickup Scheduled": {"Approved - Pickup Scheduled", "Received & Inspected", "Exchange Dispatched", "Refund Processed", "Completed", "Rejected"},
    "Received & Inspected": {"Received & Inspected", "Exchange Dispatched", "Refund Processed", "Completed", "Rejected"},
    "Exchange Dispatched": {"Exchange Dispatched", "Completed"},
    "Refund Processed": {"Refund Processed", "Completed"},
    "Completed": {"Completed"},
    "Rejected": {"Rejected"},
}


def _load_returns():
    return locked_read_json(RETURNS_FILE, [])


def _save_returns(rows):
    atomic_write_json(RETURNS_FILE, rows, indent=4, ensure_ascii=False)
    for r in rows:
        try:
            sync_return_to_db(r)
        except Exception:
            pass


def _require_staff_perm(auth_session, perm="returns"):
    from tools.admin_tool import _require_admin as _core_require_admin

    return _core_require_admin(auth_session, required_perm=perm)


def _sync_order_rma_status(order_id: str, rma_rec: dict):
    orders = _load_orders()
    target = next((o for o in orders if o.get("order_id") == order_id), None)
    if not target:
        return
    rma_st = rma_rec.get("status", "Requested")
    rf_st = rma_rec.get("refund_status", "")
    if rma_st == "Completed":
        if "Exchange" in str(rma_rec.get("request_type", "")):
            mapped = "Exchange Completed"
        elif rf_st == "Refund Completed":
            mapped = "Refunded"
        else:
            mapped = "Returned"
    elif rf_st == "Refund Initiated" and rma_st != "Refund Processed":
        mapped = "Refund Initiated"
    else:
        mapped = _RETURN_TO_ORDER_STATUS.get(rma_st, "Return Requested")

    if mapped and str(target.get("status", "")).lower() != mapped.lower():
        target["status"] = mapped
        target["rma_id"] = rma_rec.get("return_id", "")
        target.setdefault("tracking_history", []).append(
            {
                "stage": mapped,
                "timestamp": datetime.now().isoformat(),
                "note": f"RMA {rma_rec.get('return_id')} ({rma_st})",
            }
        )
        _write_orders(orders)
        sync_order_to_db(target)


def request_return_or_exchange(
    customer_id,
    order_id,
    request_type,
    reason,
    requested_size="",
    exchange_notes="",
    return_window_days=7,
    dealer_id=None,
    evidence_bytes=None,
    evidence_filename="",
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

    orders = get_customer_orders(cid, dealer_id=dealer_id)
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

    rma_id = "RMA-" + uuid.uuid4().hex[:8].upper()
    evidence_rel_path = ""
    if evidence_bytes:
        from tools.style_studio_tool import validate_image_upload

        val = validate_image_upload(evidence_bytes, evidence_filename or "evidence.jpg")
        if not val.get("success"):
            return {"success": False, "error": val.get("error", "Invalid return evidence image.")}
        cust_dir = (RETURN_IMG_DIR / cid).resolve()
        if RETURN_IMG_DIR.resolve() not in cust_dir.parents:
            return {"success": False, "error": "Invalid evidence storage directory."}
        cust_dir.mkdir(parents=True, exist_ok=True)
        out_path = cust_dir / f"{rma_id}.jpg"
        im = val["image"].copy()
        im.thumbnail((1200, 1200))
        im.save(out_path, format="JPEG", quality=88)
        evidence_rel_path = str(out_path.relative_to(BASE_DIR)).replace("\\", "/")

    did = get_active_dealer_id(dealer_id or order.get("dealer_id"))
    now = datetime.now().isoformat()
    rec = {
        "return_id": rma_id,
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
        "evidence_image_path": evidence_rel_path,
        "inspection_status": "Pending Inspection",
        "inspection_notes": "",
        "status": "Requested",
        "refund_status": "Not Applicable (Exchange)" if "Exchange" in request_type else "Pending Review",
        "refund_amount": 0.0,
        "refund_mode": "Manual Record (Authorized Approval Required)",
        "restocked": False,
        "admin_note": "",
        "created_at": now,
        "updated_at": now,
    }
    returns.append(rec)
    _save_returns(returns)
    _sync_order_rma_status(order["order_id"], rec)
    return {
        "success": True,
        "message": f"Return/Exchange request {rec['return_id']} submitted for boutique review.",
        "request": rec,
    }


def get_customer_returns(customer_id, dealer_id=None):
    cid = str(customer_id or "").strip()
    if not re.fullmatch(r"[6-9]\d{9}", cid):
        return []
    rows = [r for r in _load_returns() if r.get("customer_id") == cid]
    if dealer_id:
        did = get_active_dealer_id(dealer_id)
        rows = [r for r in rows if get_active_dealer_id(r.get("dealer_id")) == did]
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
    inspection_status=None,
    inspection_notes=None,
    refund_approved=None,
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

    cur_status = target.get("status", "Requested")
    allowed_next = _ALLOWED_RETURN_TRANSITIONS.get(cur_status, set(RETURN_STATUSES))
    if new_status not in allowed_next:
        return {"success": False, "error": f"Invalid RMA transition from '{cur_status}' to '{new_status}'."}

    if inspection_status is not None:
        if inspection_status not in INSPECTION_STATUSES:
            return {"success": False, "error": "Invalid inspection status."}
        target["inspection_status"] = inspection_status
        target["inspected_by"] = auth_session.get("username", "admin")
        target["inspected_at"] = datetime.now().isoformat()
    if inspection_notes is not None:
        target["inspection_notes"] = str(inspection_notes).strip()

    if refund_status:
        if refund_status not in REFUND_STATUSES:
            return {"success": False, "error": "Invalid refund status."}
        if refund_status in ("Refund Initiated", "Refund Completed") and refund_approved is False:
            return {"success": False, "error": "Explicit admin approval is required before initiating or recording a refund."}
        if refund_status in ("Refund Initiated", "Refund Completed") and target.get("inspection_status") == "Failed - Damaged / Used":
            return {"success": False, "error": "Cannot approve refund when product failed inspection."}
        target["refund_status"] = refund_status
        if refund_status in ("Refund Initiated", "Refund Completed"):
            target["refund_approved_by"] = auth_session.get("username", "admin")
            target["refund_recorded_at"] = datetime.now().isoformat()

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
        if target.get("inspection_status") == "Failed - Damaged / Used":
            return {"success": False, "error": "Cannot restock items that failed return inspection."}
        prods = load_products(include_drafts=True)
        matched = next(
            (
                p for p in prods
                if (target.get("product_id") and p.get("id", "").lower() == str(target.get("product_id", "")).lower())
                or p.get("name", "").lower() == str(target.get("product_name", "")).lower()
            ),
            None,
        )
        if matched:
            before_stk = int(matched.get("stock", 0) or 0)
            qty = max(1, int(target.get("quantity", 1) or 1))
            after_stk = before_stk + qty
            matched["stock"] = after_stk
            save_products(prods)
            target["restocked"] = True
            try:
                from tools.inventory_tool import record_stock_movement

                record_stock_movement(
                    product_id=matched.get("id", ""),
                    product_name=matched.get("name", ""),
                    delta=qty,
                    stock_before=before_stk,
                    stock_after=after_stk,
                    reason="return_restock",
                    reference_id=return_id,
                    actor=auth_session.get("username", "admin"),
                    dealer_id=did,
                )
            except Exception:
                pass

    if target.get("refund_status") == "Refund Completed" and target.get("request_type") == "Return & Refund":
        revert_order_redemption(target["order_id"])

    target["status"] = new_status
    if admin_note is not None:
        target["admin_note"] = str(admin_note).strip()
    target["updated_by"] = auth_session.get("username", "admin")
    target["updated_at"] = datetime.now().isoformat()
    _save_returns(rows)
    _sync_order_rma_status(target["order_id"], target)
    log_audit_event(auth_session.get("username"), auth_session.get("role", "admin"), "update_return", return_id, details=new_status)
    return {"success": True, "message": f"Updated {return_id} to '{new_status}'.", "request": target}

import json
import os
import uuid
from datetime import datetime
from pathlib import Path

from tools.audit_tool import log_audit_event
from tools.db_store import sync_stock_movement_to_db
from tools.file_utils import atomic_write_json, locked_read_json
from tools.offers_tool import get_active_public_offers, get_active_dealer_id
from tools.product_tool import load_products


def _require_admin(auth_session, perm="inventory"):
    from tools.admin_tool import _require_admin as _core_require_admin

    return _core_require_admin(auth_session, required_perm=perm)

BASE_DIR = Path(__file__).resolve().parent.parent
ALERTS_FILE = BASE_DIR / "data" / "inventory_alerts.json"
STOCK_MOVEMENTS_FILE = BASE_DIR / "data" / "stock_movements.json"


def _load_alerts_store():
    data = locked_read_json(ALERTS_FILE, {"alerts": [], "notification_log": []})
    return {
        "alerts": data.get("alerts", []) if isinstance(data.get("alerts"), list) else [],
        "notification_log": data.get("notification_log", []) if isinstance(data.get("notification_log"), list) else [],
    }


def _save_alerts_store(store):
    atomic_write_json(ALERTS_FILE, store, indent=4, ensure_ascii=False)


def record_stock_movement(
    *,
    product_id,
    product_name,
    delta,
    stock_before,
    stock_after,
    reason,
    reference_id="",
    actor="system",
    dealer_id=None,
    note="",
):
    did = get_active_dealer_id(dealer_id)
    entry = {
        "movement_id": "STK-" + uuid.uuid4().hex[:8].upper(),
        "dealer_id": did,
        "product_id": str(product_id or ""),
        "product_name": str(product_name or ""),
        "delta": int(delta or 0),
        "stock_before": int(stock_before or 0),
        "stock_after": int(stock_after or 0),
        "reason": str(reason or "adjustment"),
        "reference_id": str(reference_id or ""),
        "actor": str(actor or "system"),
        "note": str(note or ""),
        "created_at": datetime.now().isoformat(),
    }
    rows = locked_read_json(STOCK_MOVEMENTS_FILE, [])
    rows.append(entry)
    atomic_write_json(STOCK_MOVEMENTS_FILE, rows, indent=4, ensure_ascii=False)
    try:
        sync_stock_movement_to_db(entry)
    except Exception:
        pass
    return entry


def evaluate_inventory_alerts(products, default_threshold=3, dealer_id=None):
    """Evaluate out-of-stock & low-stock items without inventing missing thresholds."""
    did = get_active_dealer_id(dealer_id)
    out_of_stock = []
    low_stock = []
    healthy = []

    for p in products or []:
        stock = int(p.get("stock", 0) or 0)
        thr = int(p.get("low_stock_threshold", default_threshold) or default_threshold)
        entry = {
            "product_id": p.get("id", ""),
            "product_name": p.get("name", ""),
            "category": p.get("category", ""),
            "stock": stock,
            "threshold": thr,
            "dealer_id": did,
        }
        if stock <= 0:
            entry["severity"] = "OUT_OF_STOCK"
            out_of_stock.append(entry)
        elif stock <= thr:
            entry["severity"] = "LOW_STOCK"
            low_stock.append(entry)
        else:
            entry["severity"] = "HEALTHY"
            healthy.append(entry)

    return {
        "dealer_id": did,
        "out_of_stock": out_of_stock,
        "low_stock": low_stock,
        "healthy": healthy,
        "total_alerts": len(out_of_stock) + len(low_stock),
    }


def admin_scan_and_record_alerts(auth_session, default_threshold=3, dealer_id=None, notify_whatsapp=False, admin_phone=""):
    denied = _require_admin(auth_session)
    if denied:
        return denied

    did = get_active_dealer_id(dealer_id)
    products = load_products(include_drafts=True)
    eval_res = evaluate_inventory_alerts(products, default_threshold=default_threshold, dealer_id=did)

    store = _load_alerts_store()
    now = datetime.now().isoformat()
    active_by_pid = {
        a.get("product_id"): a
        for a in store["alerts"]
        if get_active_dealer_id(a.get("dealer_id")) == did and a.get("status") == "open"
    }

    current_alert_pids = set()
    created_count = 0
    for item in eval_res["out_of_stock"] + eval_res["low_stock"]:
        pid = item["product_id"]
        current_alert_pids.add(pid)
        existing = active_by_pid.get(pid)
        if existing:
            existing["stock"] = item["stock"]
            existing["threshold"] = item["threshold"]
            existing["severity"] = item["severity"]
            existing["updated_at"] = now
        else:
            store["alerts"].append(
                {
                    "alert_id": "ALT-" + uuid.uuid4().hex[:8].upper(),
                    "dealer_id": did,
                    "product_id": pid,
                    "product_name": item["product_name"],
                    "category": item["category"],
                    "stock": item["stock"],
                    "threshold": item["threshold"],
                    "severity": item["severity"],
                    "status": "open",
                    "created_at": now,
                    "updated_at": now,
                }
            )
            created_count += 1

    # Auto-resolve previously open alerts if restocked above threshold
    resolved_count = 0
    for a in store["alerts"]:
        if get_active_dealer_id(a.get("dealer_id")) == did and a.get("status") == "open":
            if a.get("product_id") not in current_alert_pids:
                a["status"] = "resolved"
                a["resolved_at"] = now
                resolved_count += 1

    notif_status = {"attempted": False, "sent": False, "message": "In-dashboard alert recorded."}
    if notify_whatsapp and (eval_res["out_of_stock"] or eval_res["low_stock"]):
        try:
            from tools.whatsapp_tool import is_whatsapp_configured, send_whatsapp_text
        except ImportError:
            is_whatsapp_configured = lambda: False
            send_whatsapp_text = None

        notif_status["attempted"] = True
        if send_whatsapp_text and is_whatsapp_configured() and admin_phone:
            summary_txt = (
                f"TATHVA Inventory Alert ({did}): {len(eval_res['out_of_stock'])} out of stock, "
                f"{len(eval_res['low_stock'])} low stock."
            )
            wa_res = send_whatsapp_text(admin_phone, summary_txt, category="inventory_alert")
            notif_status["sent"] = bool(wa_res.get("success"))
            notif_status["message"] = wa_res.get("message", wa_res.get("error", ""))
        else:
            notif_status["message"] = "WhatsApp notifications not sent: WhatsApp Cloud API credentials or admin phone not configured."
        store["notification_log"].append({"timestamp": now, "dealer_id": did, **notif_status})

    _save_alerts_store(store)
    return {
        "success": True,
        **eval_res,
        "alerts_list": [a for a in store["alerts"] if get_active_dealer_id(a.get("dealer_id")) == did],
        "new_alerts_logged": created_count,
        "auto_resolved": resolved_count,
        "notification": notif_status,
    }


def admin_acknowledge_alert(auth_session, alert_id, dealer_id=None):
    denied = _require_admin(auth_session)
    if denied:
        return denied
    did = get_active_dealer_id(dealer_id)
    store = _load_alerts_store()
    target = next(
        (a for a in store["alerts"] if a.get("alert_id") == alert_id and get_active_dealer_id(a.get("dealer_id")) == did),
        None,
    )
    if not target:
        return {"success": False, "error": "Inventory alert not found."}
    target["status"] = "acknowledged"
    target["acknowledged_by"] = auth_session.get("username", "admin")
    target["acknowledged_at"] = datetime.now().isoformat()
    _save_alerts_store(store)
    log_audit_event(auth_session.get("username"), "admin", "ack_inventory_alert", alert_id)
    return {"success": True, "message": f"Acknowledged alert {alert_id}."}


def admin_set_product_threshold(auth_session, product_id, threshold):
    from tools.admin_tool import admin_update_product

    denied = _require_admin(auth_session)
    if denied:
        return denied
    try:
        thr = int(threshold)
        if thr < 0:
            raise ValueError
    except (TypeError, ValueError):
        return {"success": False, "error": "Threshold must be a non-negative integer."}
    return admin_update_product(auth_session, product_id, {"low_stock_threshold": thr})


def admin_restock_product(auth_session, product_id, added_quantity, note="", dealer_id=None):
    """Restock a product safely, record stock movement ledger, and resolve open alerts if above threshold."""
    from tools.product_tool import save_products

    denied = _require_admin(auth_session, perm="inventory")
    if denied:
        return denied
    try:
        qty = int(added_quantity)
        if qty <= 0:
            raise ValueError
    except (TypeError, ValueError):
        return {"success": False, "error": "Added restock quantity must be a positive whole number."}

    did = get_active_dealer_id(dealer_id)
    products = load_products(include_drafts=True)
    target = next(
        (p for p in products if str(p.get("id", "")).lower() == str(product_id or "").strip().lower() and get_active_dealer_id(p.get("dealer_id")) == did),
        None,
    )
    if not target:
        return {"success": False, "error": f"Product '{product_id}' not found for dealer '{did}'."}

    before_stk = int(target.get("stock", 0) or 0)
    after_stk = before_stk + qty
    target["stock"] = after_stk
    if target.get("basic", {}).get("status") == "Out of Stock" and after_stk > 0:
        target["basic"]["status"] = "Active"
    save_products(products)

    mv = record_stock_movement(
        product_id=target.get("id", ""),
        product_name=target.get("name", ""),
        delta=qty,
        stock_before=before_stk,
        stock_after=after_stk,
        reason="manual_restock",
        reference_id=target.get("id", ""),
        actor=auth_session.get("username", "admin"),
        dealer_id=did,
        note=str(note or "").strip(),
    )
    admin_scan_and_record_alerts(auth_session, dealer_id=did)
    log_audit_event(auth_session.get("username"), auth_session.get("role", "admin"), "restock_product", target.get("id", ""), details=f"+{qty} ({before_stk}->{after_stk})")
    return {
        "success": True,
        "message": f"Restocked '{target.get('name')}' by +{qty} (Stock: {before_stk} → {after_stk}).",
        "product": target,
        "movement": mv,
    }


def admin_get_stock_movements(auth_session, product_id=None, limit=100, dealer_id=None):
    """Return chronological stock movement history for reporting and audit."""
    import csv
    import io

    denied = _require_admin(auth_session, perm="inventory_read")
    if denied:
        # fallback check for legacy 'inventory' permission
        denied_w = _require_admin(auth_session, perm="inventory")
        if denied_w:
            return denied
    did = get_active_dealer_id(dealer_id)
    rows = locked_read_json(STOCK_MOVEMENTS_FILE, [])
    filtered = [
        r for r in rows
        if get_active_dealer_id(r.get("dealer_id")) == did
        and (not product_id or str(r.get("product_id", "")).lower() == str(product_id).strip().lower())
    ]
    filtered.sort(key=lambda r: r.get("created_at", ""), reverse=True)
    limited = filtered[: max(1, int(limit or 100))]

    buf = io.StringIO()
    cols = ["movement_id", "created_at", "product_id", "product_name", "reason", "delta", "stock_before", "stock_after", "reference_id", "actor", "note"]
    writer = csv.DictWriter(buf, fieldnames=cols)
    writer.writeheader()
    for r in limited:
        writer.writerow({c: r.get(c, "") for c in cols})

    return {"success": True, "movements": limited, "csv": buf.getvalue()}

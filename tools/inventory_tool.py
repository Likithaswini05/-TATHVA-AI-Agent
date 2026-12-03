import json
import os
import uuid
from datetime import datetime
from pathlib import Path

from tools.audit_tool import log_audit_event
from tools.offers_tool import get_active_public_offers, get_active_dealer_id
from tools.product_tool import load_products


def _require_admin(auth_session, perm="inventory"):
    from tools.admin_tool import _require_admin as _core_require_admin

    return _core_require_admin(auth_session, required_perm=perm)

BASE_DIR = Path(__file__).resolve().parent.parent
ALERTS_FILE = BASE_DIR / "data" / "inventory_alerts.json"


def _load_alerts_store():
    if not ALERTS_FILE.exists():
        return {"alerts": [], "notification_log": []}
    try:
        with open(ALERTS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            return {"alerts": [], "notification_log": []}
        return {
            "alerts": data.get("alerts", []) if isinstance(data.get("alerts"), list) else [],
            "notification_log": data.get("notification_log", []) if isinstance(data.get("notification_log"), list) else [],
        }
    except (OSError, ValueError):
        return {"alerts": [], "notification_log": []}


def _save_alerts_store(store):
    ALERTS_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = ALERTS_FILE.with_suffix(".json.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(store, f, indent=4, ensure_ascii=False)
    os.replace(tmp, ALERTS_FILE)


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

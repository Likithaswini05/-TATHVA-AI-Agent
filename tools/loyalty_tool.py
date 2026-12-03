import copy
import hashlib
import json
import os
import re
import uuid
from datetime import datetime
from pathlib import Path

from tools.audit_tool import log_audit_event
from tools.file_utils import atomic_write_json, locked_read_json
from tools.offers_tool import get_active_dealer_id


def _require_admin(auth_session, perm="loyalty"):
    from tools.admin_tool import _require_admin as _core_require_admin

    return _core_require_admin(auth_session, required_perm=perm)

BASE_DIR = Path(__file__).resolve().parent.parent
LOYALTY_FILE = BASE_DIR / "data" / "loyalty.json"

DEFAULT_LOYALTY_CONFIG = {
    "active": True,
    "points_per_100_inr": 2,
    "point_value_inr": 1.0,
    "min_redeem_points": 50,
    "max_redeem_percent": 25.0,
    "referral_bonus_referrer": 100,
    "referral_bonus_referee": 50,
    "tier_silver_points": 500,
    "tier_gold_points": 2000,
    "tier_royal_points": 5000,
}


def compute_loyalty_tier(lifetime_earned: int, cfg: dict | None = None) -> dict:
    """Determine customer loyalty tier from lifetime earned points."""
    c = cfg or DEFAULT_LOYALTY_CONFIG
    pts = max(0, int(lifetime_earned or 0))
    s_thr = int(c.get("tier_silver_points", 500) or 500)
    g_thr = int(c.get("tier_gold_points", 2000) or 2000)
    r_thr = int(c.get("tier_royal_points", 5000) or 5000)
    if pts >= r_thr:
        return {"tier": "Royal Couture", "next_tier": None, "points_to_next": 0}
    if pts >= g_thr:
        return {"tier": "Gold", "next_tier": "Royal Couture", "points_to_next": r_thr - pts}
    if pts >= s_thr:
        return {"tier": "Silver", "next_tier": "Gold", "points_to_next": g_thr - pts}
    return {"tier": "Bronze", "next_tier": "Silver", "points_to_next": s_thr - pts}


def _empty_loyalty_store():
    return {"configs": {}, "accounts": {}, "transactions": []}


def load_loyalty_store():
    data = locked_read_json(LOYALTY_FILE, _empty_loyalty_store())
    return {
        "configs": data.get("configs", {}) if isinstance(data.get("configs"), dict) else {},
        "accounts": data.get("accounts", {}) if isinstance(data.get("accounts"), dict) else {},
        "transactions": data.get("transactions", []) if isinstance(data.get("transactions"), list) else [],
    }


def save_loyalty_store(store):
    atomic_write_json(LOYALTY_FILE, store, indent=4, ensure_ascii=False)


def get_dealer_loyalty_config(dealer_id=None, loyalty_store=None):
    did = get_active_dealer_id(dealer_id)
    store = loyalty_store if isinstance(loyalty_store, dict) else load_loyalty_store()
    cfg = copy.deepcopy(DEFAULT_LOYALTY_CONFIG)
    saved = (store.get("configs") or {}).get(did)
    if isinstance(saved, dict):
        cfg.update(saved)
    return cfg


def _account_key(did, customer_id):
    return f"{did}::{str(customer_id or '').strip()}"


def _generate_referral_code(did, customer_id):
    digest = hashlib.sha256(f"{did}:{customer_id}".encode("utf-8")).hexdigest()[:6].upper()
    return f"TATHVA-{digest}"


def _ensure_account(store, did, customer_id):
    cid = str(customer_id or "").strip()
    akey = _account_key(did, cid)
    acc = store["accounts"].get(akey)
    if not isinstance(acc, dict):
        acc = {
            "dealer_id": did,
            "customer_id": cid,
            "points_balance": 0,
            "lifetime_earned": 0,
            "lifetime_redeemed": 0,
            "referral_code": _generate_referral_code(did, cid),
            "referred_by": "",
            "created_at": datetime.now().isoformat(),
            "updated_at": datetime.now().isoformat(),
        }
        store["accounts"][akey] = acc
    return acc


def get_customer_loyalty(customer_id, dealer_id=None, loyalty_store=None):
    cid = str(customer_id or "").strip()
    if not re.fullmatch(r"[6-9]\d{9}", cid):
        return {"success": False, "error": "Valid 10-digit customer mobile number is required."}
    did = get_active_dealer_id(dealer_id)
    store = loyalty_store if isinstance(loyalty_store, dict) else load_loyalty_store()
    existed = _account_key(did, cid) in store["accounts"]
    acc = _ensure_account(store, did, cid)
    if not existed and loyalty_store is None:
        save_loyalty_store(store)
    txs = [
        t for t in store.get("transactions", [])
        if get_active_dealer_id(t.get("dealer_id")) == did and t.get("customer_id") == cid
    ]
    txs.sort(key=lambda t: t.get("created_at", ""), reverse=True)
    cfg_now = get_dealer_loyalty_config(did, store)
    tier_info = compute_loyalty_tier(acc.get("lifetime_earned", 0), cfg_now)
    acc_out = copy.deepcopy(acc)
    acc_out["tier"] = tier_info["tier"]
    acc_out["next_tier"] = tier_info["next_tier"]
    acc_out["points_to_next_tier"] = tier_info["points_to_next"]
    return {
        "success": True,
        "dealer_id": did,
        "account": acc_out,
        "config": cfg_now,
        "transactions": txs,
    }


def apply_referral_code(customer_id, referral_code, dealer_id=None, loyalty_store=None):
    cid = str(customer_id or "").strip()
    if not re.fullmatch(r"[6-9]\d{9}", cid):
        return {"success": False, "error": "Valid 10-digit customer mobile number is required."}
    code = str(referral_code or "").strip().upper()
    if not code:
        return {"success": False, "error": "Enter a referral code."}

    did = get_active_dealer_id(dealer_id)
    store = loyalty_store if isinstance(loyalty_store, dict) else load_loyalty_store()
    cfg = get_dealer_loyalty_config(did, store)
    if not cfg.get("active", True):
        return {"success": False, "error": "Loyalty & referral rewards are currently paused."}

    referee = _ensure_account(store, did, cid)
    if referee.get("referred_by"):
        return {"success": False, "error": f"You already claimed a referral code ({referee['referred_by']})."}
    if referee.get("referral_code") == code:
        return {"success": False, "error": "Self-referral is not allowed."}

    referrer = next(
        (
            a for a in store["accounts"].values()
            if get_active_dealer_id(a.get("dealer_id")) == did and a.get("referral_code") == code
        ),
        None,
    )
    if not referrer:
        return {"success": False, "error": f"Referral code '{code}' was not found for this boutique."}

    now = datetime.now().isoformat()
    b_referee = max(0, int(cfg.get("referral_bonus_referee", 50) or 0))
    b_referrer = max(0, int(cfg.get("referral_bonus_referrer", 100) or 0))
    referee["referred_by"] = code
    referee["points_balance"] += b_referee
    referee["lifetime_earned"] += b_referee
    referee["updated_at"] = now

    referrer["points_balance"] += b_referrer
    referrer["lifetime_earned"] += b_referrer
    referrer["updated_at"] = now

    store["transactions"].append(
        {
            "tx_id": "LTX-" + uuid.uuid4().hex[:8].upper(),
            "dealer_id": did,
            "customer_id": cid,
            "tx_type": "referral_referee_bonus",
            "points": b_referee,
            "order_id": "",
            "note": f"Joined using referral {code}",
            "created_at": now,
        }
    )
    store["transactions"].append(
        {
            "tx_id": "LTX-" + uuid.uuid4().hex[:8].upper(),
            "dealer_id": did,
            "customer_id": referrer["customer_id"],
            "tx_type": "referral_referrer_bonus",
            "points": b_referrer,
            "order_id": "",
            "note": f"Referred customer {cid[:2]}XXXX{cid[-4:]}",
            "created_at": now,
        }
    )
    if loyalty_store is None:
        save_loyalty_store(store)
    return {
        "success": True,
        "message": f"Referral code applied! You earned {b_referee} bonus points.",
        "bonus_points": b_referee,
    }


def validate_loyalty_redemption(customer_id, requested_points, remaining_subtotal, dealer_id=None, loyalty_store=None):
    try:
        req_pts = int(requested_points or 0)
    except (TypeError, ValueError):
        return {"success": False, "error": "Points to redeem must be a whole number."}
    if req_pts <= 0:
        return {"success": True, "points_redeemed": 0, "discount_inr": 0.0}

    cid = str(customer_id or "").strip()
    if not cid:
        return {"success": False, "error": "Customer mobile number is required to redeem points."}

    did = get_active_dealer_id(dealer_id)
    store = loyalty_store if isinstance(loyalty_store, dict) else load_loyalty_store()
    cfg = get_dealer_loyalty_config(did, store)
    if not cfg.get("active", True):
        return {"success": False, "error": "Loyalty program is currently paused."}

    acc = _ensure_account(store, did, cid)
    bal = int(acc.get("points_balance", 0) or 0)
    min_pts = int(cfg.get("min_redeem_points", 50) or 0)
    if req_pts < min_pts:
        return {"success": False, "error": f"Minimum {min_pts} points required to redeem."}
    if req_pts > bal:
        return {"success": False, "error": f"Insufficient loyalty points (available balance: {bal})."}

    sub_rem = max(0.0, float(remaining_subtotal or 0))
    if sub_rem <= 0:
        return {"success": True, "points_redeemed": 0, "discount_inr": 0.0}

    pt_val = max(0.01, float(cfg.get("point_value_inr", 1.0) or 1.0))
    max_pct = min(100.0, max(1.0, float(cfg.get("max_redeem_percent", 25.0) or 25.0)))
    max_inr = round(min(sub_rem, sub_rem * (max_pct / 100.0)), 2)

    raw_inr = req_pts * pt_val
    used_inr = round(min(raw_inr, max_inr), 2)
    used_pts = min(req_pts, int(round(used_inr / pt_val)))
    if used_pts <= 0:
        return {"success": False, "error": "Order value is too low to redeem points."}

    return {
        "success": True,
        "points_redeemed": used_pts,
        "discount_inr": round(used_pts * pt_val, 2),
        "available_balance": bal,
    }


def record_order_loyalty_events(
    customer_id,
    order_id,
    paid_subtotal,
    points_redeemed=0,
    dealer_id=None,
    loyalty_store=None,
):
    cid = str(customer_id or "").strip()
    if not cid or not order_id:
        return {"points_earned": 0, "points_redeemed": 0}
    did = get_active_dealer_id(dealer_id)
    store = loyalty_store if isinstance(loyalty_store, dict) else load_loyalty_store()
    cfg = get_dealer_loyalty_config(did, store)
    acc = _ensure_account(store, did, cid)
    now = datetime.now().isoformat()

    # Idempotency check
    existing_txs = {
        (t.get("order_id"), t.get("tx_type"))
        for t in store["transactions"]
        if get_active_dealer_id(t.get("dealer_id")) == did
    }

    redeemed_done = 0
    if int(points_redeemed or 0) > 0 and (order_id, "order_redeem") not in existing_txs:
        pts_d = min(int(points_redeemed), int(acc.get("points_balance", 0) or 0))
        acc["points_balance"] -= pts_d
        acc["lifetime_redeemed"] += pts_d
        acc["updated_at"] = now
        redeemed_done = pts_d
        store["transactions"].append(
            {
                "tx_id": "LTX-" + uuid.uuid4().hex[:8].upper(),
                "dealer_id": did,
                "customer_id": cid,
                "tx_type": "order_redeem",
                "points": -pts_d,
                "order_id": order_id,
                "note": f"Redeemed on order {order_id}",
                "created_at": now,
            }
        )

    earned_done = 0
    if cfg.get("active", True) and (order_id, "order_earn") not in existing_txs:
        rate = max(0, int(cfg.get("points_per_100_inr", 2) or 0))
        earned = int((max(0.0, float(paid_subtotal or 0)) // 100) * rate)
        if earned > 0:
            acc["points_balance"] += earned
            acc["lifetime_earned"] += earned
            acc["updated_at"] = now
            earned_done = earned
            store["transactions"].append(
                {
                    "tx_id": "LTX-" + uuid.uuid4().hex[:8].upper(),
                    "dealer_id": did,
                    "customer_id": cid,
                    "tx_type": "order_earn",
                    "points": earned,
                    "order_id": order_id,
                    "note": f"Earned from order {order_id}",
                    "created_at": now,
                }
            )

    if loyalty_store is None:
        save_loyalty_store(store)
    return {"points_earned": earned_done, "points_redeemed": redeemed_done}


def revert_order_loyalty(customer_id, order_id, dealer_id=None, loyalty_store=None):
    """Restore redeemed points and reverse earned points if an order is cancelled."""
    cid = str(customer_id or "").strip()
    if not cid or not order_id:
        return False
    did = get_active_dealer_id(dealer_id)
    store = loyalty_store if isinstance(loyalty_store, dict) else load_loyalty_store()
    if any(t.get("order_id") == order_id and t.get("tx_type") == "order_cancel_revert" for t in store["transactions"]):
        return False

    order_txs = [
        t for t in store["transactions"]
        if get_active_dealer_id(t.get("dealer_id")) == did and t.get("order_id") == order_id and t.get("customer_id") == cid
    ]
    if not order_txs:
        return False

    net_delta = sum(int(t.get("points", 0) or 0) for t in order_txs)
    acc = _ensure_account(store, did, cid)
    acc["points_balance"] = max(0, int(acc.get("points_balance", 0)) - net_delta)
    acc["updated_at"] = datetime.now().isoformat()
    store["transactions"].append(
        {
            "tx_id": "LTX-" + uuid.uuid4().hex[:8].upper(),
            "dealer_id": did,
            "customer_id": cid,
            "tx_type": "order_cancel_revert",
            "points": -net_delta,
            "order_id": order_id,
            "note": f"Reverted loyalty on cancelled order {order_id}",
            "created_at": datetime.now().isoformat(),
        }
    )
    if loyalty_store is None:
        save_loyalty_store(store)
    return True


def admin_get_loyalty_overview(auth_session, dealer_id=None):
    denied = _require_admin(auth_session)
    if denied:
        return denied
    did = get_active_dealer_id(dealer_id)
    store = load_loyalty_store()
    accs = [a for a in store["accounts"].values() if get_active_dealer_id(a.get("dealer_id")) == did]
    txs = [t for t in store["transactions"] if get_active_dealer_id(t.get("dealer_id")) == did]
    txs.sort(key=lambda t: t.get("created_at", ""), reverse=True)
    return {
        "success": True,
        "config": get_dealer_loyalty_config(did, store),
        "accounts": accs,
        "transactions": txs,
    }


def admin_save_loyalty_config(auth_session, cfg_payload, dealer_id=None):
    denied = _require_admin(auth_session)
    if denied:
        return denied
    did = get_active_dealer_id(dealer_id)
    store = load_loyalty_store()
    cleaned = {
        "active": bool(cfg_payload.get("active", True)),
        "points_per_100_inr": max(0, int(cfg_payload.get("points_per_100_inr", 2) or 0)),
        "point_value_inr": max(0.1, float(cfg_payload.get("point_value_inr", 1.0) or 1.0)),
        "min_redeem_points": max(0, int(cfg_payload.get("min_redeem_points", 50) or 0)),
        "max_redeem_percent": min(100.0, max(1.0, float(cfg_payload.get("max_redeem_percent", 25.0) or 25.0))),
        "referral_bonus_referrer": max(0, int(cfg_payload.get("referral_bonus_referrer", 100) or 0)),
        "referral_bonus_referee": max(0, int(cfg_payload.get("referral_bonus_referee", 50) or 0)),
    }
    store["configs"][did] = cleaned
    save_loyalty_store(store)
    log_audit_event(auth_session.get("username"), "admin", "update_loyalty_config", did)
    return {"success": True, "message": "Loyalty configuration updated.", "config": cleaned}


def admin_adjust_customer_points(auth_session, customer_id, delta_points, note="", dealer_id=None):
    denied = _require_admin(auth_session)
    if denied:
        return denied
    cid = str(customer_id or "").strip()
    if not re.fullmatch(r"[6-9]\d{9}", cid):
        return {"success": False, "error": "Enter a valid 10-digit customer mobile number."}
    delta = int(delta_points or 0)
    if delta == 0:
        return {"success": False, "error": "Point adjustment must be non-zero."}
    did = get_active_dealer_id(dealer_id)
    store = load_loyalty_store()
    acc = _ensure_account(store, did, cid)
    new_bal = int(acc["points_balance"]) + delta
    if new_bal < 0:
        return {"success": False, "error": f"Adjustment would make customer balance negative ({new_bal})."}
    acc["points_balance"] = new_bal
    if delta > 0:
        acc["lifetime_earned"] += delta
    acc["updated_at"] = datetime.now().isoformat()
    store["transactions"].append(
        {
            "tx_id": "LTX-" + uuid.uuid4().hex[:8].upper(),
            "dealer_id": did,
            "customer_id": cid,
            "tx_type": "admin_adjustment",
            "points": delta,
            "order_id": "",
            "note": (note or "").strip() or f"Manual adjustment by {auth_session.get('username')}",
            "created_at": datetime.now().isoformat(),
        }
    )
    save_loyalty_store(store)
    log_audit_event(auth_session.get("username"), "admin", "adjust_loyalty_points", cid, details=f"delta={delta}")
    return {"success": True, "message": f"Updated loyalty balance for {cid} to {new_bal} points.", "balance": new_bal}

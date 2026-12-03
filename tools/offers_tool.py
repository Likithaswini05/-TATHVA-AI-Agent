import copy
import json
import os
import re
import uuid
from datetime import date, datetime
from pathlib import Path

from tools.audit_tool import log_audit_event
from tools.product_schema import effective_price

BASE_DIR = Path(__file__).resolve().parent.parent
OFFERS_FILE = BASE_DIR / "data" / "offers.json"


def get_active_dealer_id(dealer_id=None):
    if isinstance(dealer_id, str) and dealer_id.strip():
        clean = re.sub(r"[^A-Za-z0-9_-]", "", dealer_id.strip())
        return clean or "tathva_default"
    env_did = os.getenv("TATHVA_DEALER_ID", "").strip()
    if env_did:
        clean = re.sub(r"[^A-Za-z0-9_-]", "", env_did)
        if clean:
            return clean
    return "tathva_default"


def _empty_store():
    return {"offers": [], "coupons": [], "redemptions": []}


def load_offers_store():
    if not OFFERS_FILE.exists():
        return _empty_store()
    try:
        with open(OFFERS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            return _empty_store()
        return {
            "offers": data.get("offers", []) if isinstance(data.get("offers"), list) else [],
            "coupons": data.get("coupons", []) if isinstance(data.get("coupons"), list) else [],
            "redemptions": data.get("redemptions", []) if isinstance(data.get("redemptions"), list) else [],
        }
    except (OSError, ValueError):
        return _empty_store()


def save_offers_store(store):
    OFFERS_FILE.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "offers": list(store.get("offers") or []),
        "coupons": list(store.get("coupons") or []),
        "redemptions": list(store.get("redemptions") or []),
    }
    tmp = OFFERS_FILE.with_suffix(".json.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=4, ensure_ascii=False)
    os.replace(tmp, OFFERS_FILE)


def _require_admin(auth_session, perm="offers"):
    from tools.admin_tool import _require_admin as _core_require_admin

    return _core_require_admin(auth_session, required_perm=perm)


def _parse_iso_date(val):
    s = str(val or "").strip()
    if not s:
        return None
    try:
        return date.fromisoformat(s[:10])
    except ValueError:
        return None


def _clean_code(code):
    return re.sub(r"\s+", "", str(code or "")).upper()


def _matches_scope(rule, product):
    scope = (rule.get("scope_type") or "storewide").strip().lower()
    if scope == "storewide":
        return True
    if not isinstance(product, dict):
        return False
    if scope == "category":
        cats = {str(c).strip().lower() for c in (rule.get("target_categories") or []) if c}
        return (product.get("category") or "").strip().lower() in cats
    if scope == "product":
        pids = {str(x).strip().lower() for x in (rule.get("target_products") or []) if x}
        return (
            str(product.get("id", "")).strip().lower() in pids
            or str(product.get("name", "")).strip().lower() in pids
        )
    return False


def _is_within_date_window(rule, today=None):
    ref_day = today or date.today()
    s_date = _parse_iso_date(rule.get("start_date"))
    e_date = _parse_iso_date(rule.get("expiry_date"))
    if s_date and ref_day < s_date:
        return False, f"Promotion starts on {s_date.isoformat()}."
    if e_date and ref_day > e_date:
        return False, f"Promotion expired on {e_date.isoformat()}."
    return True, ""


def _compute_raw_discount(rule, subtotal, unit_price, quantity):
    rtype = (rule.get("discount_type") or rule.get("offer_type") or "percentage").strip().lower()
    val = float(rule.get("discount_value", 0) or 0)
    cap = float(rule.get("max_discount_cap", 0) or 0)

    if rtype == "percentage":
        raw = subtotal * (min(max(val, 0.0), 100.0) / 100.0)
        if cap > 0:
            raw = min(raw, cap)
        label = f"{val:g}% OFF"
    elif rtype == "fixed":
        raw = max(0.0, val)
        if cap > 0:
            raw = min(raw, cap)
        label = f"₹{val:,.0f} OFF"
    elif rtype == "bxgy":
        buy_q = max(1, int(rule.get("buy_qty", 1) or 1))
        get_q = max(1, int(rule.get("get_qty", 1) or 1))
        disc_pct = min(100.0, max(1.0, float(rule.get("bxgy_discount_percent", 100.0) or 100.0)))
        group = buy_q + get_q
        free_units = (int(quantity) // group) * get_q
        raw = free_units * float(unit_price) * (disc_pct / 100.0)
        if cap > 0:
            raw = min(raw, cap)
        label = f"Buy {buy_q} Get {get_q} ({disc_pct:g}% Off)"
    else:
        raw = 0.0
        label = "Offer"

    bounded = round(min(max(0.0, raw), float(subtotal)), 2)
    return bounded, label


def format_rule_summary(rule):
    rtype = (rule.get("discount_type") or rule.get("offer_type") or "percentage").strip().lower()
    val = float(rule.get("discount_value", 0) or 0)
    if rtype == "percentage":
        base = f"{val:g}% OFF"
    elif rtype == "fixed":
        base = f"₹{val:,.0f} Flat OFF"
    else:
        bx = int(rule.get("buy_qty", 2) or 2)
        gy = int(rule.get("get_qty", 1) or 1)
        pct = float(rule.get("bxgy_discount_percent", 100) or 100)
        base = f"Buy {bx} Get {gy} {'FREE' if pct >= 100 else f'at {pct:g}% OFF'}"

    parts = [base]
    min_v = float(rule.get("min_order_value", 0) or 0)
    cap = float(rule.get("max_discount_cap", 0) or 0)
    if min_v > 0:
        parts.append(f"Min order ₹{min_v:,.0f}")
    if cap > 0 and rtype == "percentage":
        parts.append(f"Max ₹{cap:,.0f}")

    scope = (rule.get("scope_type") or "storewide").lower()
    if scope == "category" and rule.get("target_categories"):
        parts.append(f"Categories: {', '.join(rule['target_categories'])}")
    elif scope == "product" and rule.get("target_products"):
        parts.append(f"Products: {', '.join(rule['target_products'])}")
    return " · ".join(parts)


# ============================================================
# ADMIN CRUD — OFFERS & COUPONS
# ============================================================


def _validate_rule_payload(payload, is_coupon=False):
    if not isinstance(payload, dict):
        return None, "Invalid payload."
    title = str(payload.get("title", "")).strip()
    if not title:
        return None, "Offer/Coupon title is required."

    rtype = str(payload.get("discount_type") or payload.get("offer_type") or "percentage").strip().lower()
    if rtype not in ("percentage", "fixed", "bxgy"):
        return None, "Discount type must be 'percentage', 'fixed', or 'bxgy'."

    discount_value = float(payload.get("discount_value", 0) or 0)
    buy_qty = int(payload.get("buy_qty", 2) or 2)
    get_qty = int(payload.get("get_qty", 1) or 1)
    bxgy_pct = float(payload.get("bxgy_discount_percent", 100.0) or 100.0)

    if rtype == "percentage" and not (0 < discount_value <= 90):
        return None, "Percentage discount must be greater than 0 and at most 90%."
    if rtype == "fixed" and discount_value <= 0:
        return None, "Fixed discount amount must be greater than ₹0."
    if rtype == "bxgy" and (buy_qty < 1 or get_qty < 1 or not (1 <= bxgy_pct <= 100)):
        return None, "Buy X Get Y requires positive Buy/Get quantities and 1–100% reward discount."

    min_order = float(payload.get("min_order_value", 0) or 0)
    max_cap = float(payload.get("max_discount_cap", 0) or 0)
    if min_order < 0 or max_cap < 0:
        return None, "Minimum order value and maximum discount cap cannot be negative."

    start_s = str(payload.get("start_date") or date.today().isoformat()).strip()
    exp_s = str(payload.get("expiry_date") or "").strip()
    s_dt = _parse_iso_date(start_s)
    e_dt = _parse_iso_date(exp_s)
    if not s_dt:
        return None, "Valid start date (YYYY-MM-DD) is required."
    if exp_s and not e_dt:
        return None, "Expiry date must follow YYYY-MM-DD format."
    if e_dt and e_dt < s_dt:
        return None, "Expiry date cannot be earlier than start date."

    scope = str(payload.get("scope_type") or "storewide").strip().lower()
    if scope not in ("storewide", "category", "product"):
        scope = "storewide"
    target_cats = [str(x).strip() for x in (payload.get("target_categories") or []) if str(x).strip()]
    target_prods = [str(x).strip() for x in (payload.get("target_products") or []) if str(x).strip()]
    if scope == "category" and not target_cats:
        return None, "Select at least one category for category-specific offers."
    if scope == "product" and not target_prods:
        return None, "Select at least one product for product-specific offers."

    cleaned = {
        "title": title,
        "description": str(payload.get("description", "")).strip(),
        "scope_type": scope,
        "target_categories": target_cats if scope == "category" else [],
        "target_products": target_prods if scope == "product" else [],
        "min_order_value": round(min_order, 2),
        "max_discount_cap": round(max_cap, 2),
        "start_date": s_dt.isoformat(),
        "expiry_date": e_dt.isoformat() if e_dt else "",
        "active": bool(payload.get("active", True)),
        "buy_qty": buy_qty,
        "get_qty": get_qty,
        "bxgy_discount_percent": round(bxgy_pct, 2),
        "discount_value": round(discount_value, 2),
    }

    if is_coupon:
        code = _clean_code(payload.get("code"))
        if not re.fullmatch(r"[A-Z0-9_-]{3,24}", code):
            return None, "Coupon code must be 3–24 characters using A–Z, 0–9, _, or -."
        tot_lim = int(payload.get("total_usage_limit", 0) or 0)
        cust_lim = int(payload.get("per_customer_limit", 1) or 0)
        if tot_lim < 0 or cust_lim < 0:
            return None, "Usage limits cannot be negative (use 0 for unlimited)."
        cleaned["code"] = code
        cleaned["discount_type"] = rtype
        cleaned["total_usage_limit"] = tot_lim
        cleaned["per_customer_limit"] = cust_lim
    else:
        cleaned["offer_type"] = rtype

    return cleaned, None


def admin_list_offers(auth_session, dealer_id=None):
    denied = _require_admin(auth_session)
    if denied:
        return denied
    did = get_active_dealer_id(dealer_id)
    store = load_offers_store()
    items = [o for o in store["offers"] if get_active_dealer_id(o.get("dealer_id")) == did]
    return {"success": True, "offers": items, "dealer_id": did}


def admin_save_offer(auth_session, payload, offer_id=None, dealer_id=None):
    denied = _require_admin(auth_session)
    if denied:
        return denied
    did = get_active_dealer_id(dealer_id)
    cleaned, err = _validate_rule_payload(payload, is_coupon=False)
    if err:
        return {"success": False, "error": err}

    store = load_offers_store()
    now = datetime.now().isoformat()
    if offer_id:
        idx = next(
            (
                i for i, o in enumerate(store["offers"])
                if o.get("offer_id") == offer_id and get_active_dealer_id(o.get("dealer_id")) == did
            ),
            None,
        )
        if idx is None:
            return {"success": False, "error": "Offer not found for this dealer."}
        existing = store["offers"][idx]
        existing.update(cleaned)
        existing["updated_at"] = now
        saved = existing
        action = "update_offer"
    else:
        saved = {
            "offer_id": "OFR-" + uuid.uuid4().hex[:8].upper(),
            "dealer_id": did,
            **cleaned,
            "created_at": now,
            "updated_at": now,
        }
        store["offers"].append(saved)
        action = "create_offer"

    save_offers_store(store)
    log_audit_event(auth_session.get("username"), "admin", action, saved["offer_id"], details=saved["title"])
    return {"success": True, "offer": saved, "message": f"Offer '{saved['title']}' saved."}


def admin_toggle_offer(auth_session, offer_id, active, dealer_id=None):
    denied = _require_admin(auth_session)
    if denied:
        return denied
    did = get_active_dealer_id(dealer_id)
    store = load_offers_store()
    target = next(
        (o for o in store["offers"] if o.get("offer_id") == offer_id and get_active_dealer_id(o.get("dealer_id")) == did),
        None,
    )
    if not target:
        return {"success": False, "error": "Offer not found for this dealer."}
    target["active"] = bool(active)
    target["updated_at"] = datetime.now().isoformat()
    save_offers_store(store)
    log_audit_event(auth_session.get("username"), "admin", "toggle_offer", offer_id, details=f"active={bool(active)}")
    return {"success": True, "message": f"Offer {offer_id} {'activated' if active else 'deactivated'}."}


def admin_delete_offer(auth_session, offer_id, confirmed=False, dealer_id=None):
    denied = _require_admin(auth_session)
    if denied:
        return denied
    if confirmed is not True:
        return {"success": False, "error": "Explicit confirmation required to delete an offer."}
    did = get_active_dealer_id(dealer_id)
    store = load_offers_store()
    before = len(store["offers"])
    store["offers"] = [
        o for o in store["offers"]
        if not (o.get("offer_id") == offer_id and get_active_dealer_id(o.get("dealer_id")) == did)
    ]
    if len(store["offers"]) == before:
        return {"success": False, "error": "Offer not found for this dealer."}
    save_offers_store(store)
    log_audit_event(auth_session.get("username"), "admin", "delete_offer", offer_id)
    return {"success": True, "message": f"Offer {offer_id} deleted."}


def admin_list_coupons(auth_session, dealer_id=None):
    denied = _require_admin(auth_session)
    if denied:
        return denied
    did = get_active_dealer_id(dealer_id)
    store = load_offers_store()
    items = [c for c in store["coupons"] if get_active_dealer_id(c.get("dealer_id")) == did]
    return {"success": True, "coupons": items, "dealer_id": did}


def admin_save_coupon(auth_session, payload, coupon_id=None, dealer_id=None):
    denied = _require_admin(auth_session)
    if denied:
        return denied
    did = get_active_dealer_id(dealer_id)
    cleaned, err = _validate_rule_payload(payload, is_coupon=True)
    if err:
        return {"success": False, "error": err}

    store = load_offers_store()
    dup = next(
        (
            c for c in store["coupons"]
            if get_active_dealer_id(c.get("dealer_id")) == did
            and c.get("code") == cleaned["code"]
            and c.get("coupon_id") != coupon_id
        ),
        None,
    )
    if dup:
        return {"success": False, "error": f"Coupon code '{cleaned['code']}' already exists for this boutique."}

    now = datetime.now().isoformat()
    if coupon_id:
        idx = next(
            (
                i for i, c in enumerate(store["coupons"])
                if c.get("coupon_id") == coupon_id and get_active_dealer_id(c.get("dealer_id")) == did
            ),
            None,
        )
        if idx is None:
            return {"success": False, "error": "Coupon not found for this dealer."}
        existing = store["coupons"][idx]
        existing.update(cleaned)
        existing["updated_at"] = now
        saved = existing
        action = "update_coupon"
    else:
        saved = {
            "coupon_id": "CPN-" + uuid.uuid4().hex[:8].upper(),
            "dealer_id": did,
            "usage_count": 0,
            **cleaned,
            "created_at": now,
            "updated_at": now,
        }
        store["coupons"].append(saved)
        action = "create_coupon"

    save_offers_store(store)
    log_audit_event(auth_session.get("username"), "admin", action, saved["coupon_id"], details=saved["code"])
    return {"success": True, "coupon": saved, "message": f"Coupon '{saved['code']}' saved."}


def admin_toggle_coupon(auth_session, coupon_id, active, dealer_id=None):
    denied = _require_admin(auth_session)
    if denied:
        return denied
    did = get_active_dealer_id(dealer_id)
    store = load_offers_store()
    target = next(
        (c for c in store["coupons"] if c.get("coupon_id") == coupon_id and get_active_dealer_id(c.get("dealer_id")) == did),
        None,
    )
    if not target:
        return {"success": False, "error": "Coupon not found for this dealer."}
    target["active"] = bool(active)
    target["updated_at"] = datetime.now().isoformat()
    save_offers_store(store)
    log_audit_event(auth_session.get("username"), "admin", "toggle_coupon", coupon_id, details=f"active={bool(active)}")
    return {"success": True, "message": f"Coupon {target['code']} {'activated' if active else 'deactivated'}."}


def admin_delete_coupon(auth_session, coupon_id, confirmed=False, dealer_id=None):
    denied = _require_admin(auth_session)
    if denied:
        return denied
    if confirmed is not True:
        return {"success": False, "error": "Explicit confirmation required to delete a coupon."}
    did = get_active_dealer_id(dealer_id)
    store = load_offers_store()
    before = len(store["coupons"])
    store["coupons"] = [
        c for c in store["coupons"]
        if not (c.get("coupon_id") == coupon_id and get_active_dealer_id(c.get("dealer_id")) == did)
    ]
    if len(store["coupons"]) == before:
        return {"success": False, "error": "Coupon not found for this dealer."}
    save_offers_store(store)
    log_audit_event(auth_session.get("username"), "admin", "delete_coupon", coupon_id)
    return {"success": True, "message": f"Coupon {coupon_id} deleted."}


def admin_get_coupon_analytics(auth_session, dealer_id=None):
    denied = _require_admin(auth_session)
    if denied:
        return denied
    did = get_active_dealer_id(dealer_id)
    store = load_offers_store()
    offers = [o for o in store["offers"] if get_active_dealer_id(o.get("dealer_id")) == did]
    coupons = [c for c in store["coupons"] if get_active_dealer_id(c.get("dealer_id")) == did]
    redemptions = [r for r in store["redemptions"] if get_active_dealer_id(r.get("dealer_id")) == did]

    applied = [r for r in redemptions if r.get("status") == "applied"]
    total_discount_given = round(sum(float(r.get("discount_amount", 0) or 0) for r in applied), 2)
    today = date.today()
    active_offers = sum(1 for o in offers if o.get("active") and _is_within_date_window(o, today)[0])
    active_coupons = sum(1 for c in coupons if c.get("active") and _is_within_date_window(c, today)[0])

    return {
        "success": True,
        "summary": {
            "total_offers": len(offers),
            "active_offers": active_offers,
            "total_coupons": len(coupons),
            "active_coupons": active_coupons,
            "total_redemptions": len(applied),
            "total_discount_given": total_discount_given,
        },
        "coupons": coupons,
        "redemptions": list(reversed(redemptions)),
    }


# ============================================================
# CUSTOMER-FACING DISCOVERY & SERVER-SIDE PRICING ENGINE
# ============================================================


def get_active_public_offers(dealer_id=None, product=None, offers_store=None, today=None):
    did = get_active_dealer_id(dealer_id)
    store = offers_store if isinstance(offers_store, dict) else load_offers_store()
    ref_day = today or date.today()
    out = []
    for o in store.get("offers", []):
        if get_active_dealer_id(o.get("dealer_id")) != did:
            continue
        if not o.get("active"):
            continue
        if not _is_within_date_window(o, ref_day)[0]:
            continue
        if product is not None and not _matches_scope(o, product):
            continue
        out.append(o)
    return out


def _customer_coupon_usage_count(redemptions, coupon_id, customer_id, dealer_id):
    cid = str(customer_id or "").strip()
    if not cid:
        return 0
    return sum(
        1
        for r in redemptions
        if get_active_dealer_id(r.get("dealer_id")) == dealer_id
        and r.get("coupon_id") == coupon_id
        and str(r.get("customer_id", "")).strip() == cid
        and r.get("status") == "applied"
    )


def get_available_public_coupons(dealer_id=None, customer_id="", product=None, offers_store=None, today=None):
    did = get_active_dealer_id(dealer_id)
    store = offers_store if isinstance(offers_store, dict) else load_offers_store()
    redemptions = store.get("redemptions", [])
    ref_day = today or date.today()
    out = []
    for c in store.get("coupons", []):
        if get_active_dealer_id(c.get("dealer_id")) != did:
            continue
        if not c.get("active"):
            continue
        if not _is_within_date_window(c, ref_day)[0]:
            continue
        tot_lim = int(c.get("total_usage_limit", 0) or 0)
        used = int(c.get("usage_count", 0) or 0)
        if tot_lim > 0 and used >= tot_lim:
            continue
        if product is not None and not _matches_scope(c, product):
            continue
        cust_lim = int(c.get("per_customer_limit", 0) or 0)
        cust_used = _customer_coupon_usage_count(redemptions, c.get("coupon_id"), customer_id, did)
        if cust_lim > 0 and cust_used >= cust_lim:
            continue
        item = copy.deepcopy(c)
        item["customer_uses_remaining"] = max(0, cust_lim - cust_used) if cust_lim > 0 else None
        out.append(item)
    return out


def calculate_delivery_charge(discounted_subtotal, business_config=None):
    cfg = business_config or {}
    std_fee = max(0.0, float(cfg.get("delivery_charge", 0) or 0))
    free_above = max(0.0, float(cfg.get("free_delivery_threshold", 0) or 0))
    if std_fee <= 0:
        return 0.0
    if free_above > 0 and float(discounted_subtotal) >= free_above:
        return 0.0
    return round(std_fee, 2)


def validate_and_price_order(
    product,
    quantity,
    *,
    customer_id="",
    coupon_code="",
    dealer_id=None,
    offers_store=None,
    business_config=None,
    today=None,
):
    """
    Authoritative server-side pricing calculator.
    Never trusts browser discounts; rejects invalid/expired/exhausted/below-min coupons;
    prevents negative totals and non-stackable double-discounting.
    """
    if not isinstance(product, dict):
        return {"success": False, "error": "Invalid product specified."}
    try:
        qty = int(quantity)
        if qty < 1:
            raise ValueError
    except (TypeError, ValueError):
        return {"success": False, "error": "Quantity must be a positive integer."}

    eff_unit, _ = effective_price(product)
    subtotal = round(float(eff_unit) * qty, 2)
    did = get_active_dealer_id(dealer_id)
    store = offers_store if isinstance(offers_store, dict) else load_offers_store()
    ref_day = today or date.today()

    # 1. Evaluate best automatic active offer (cannot stack with coupon)
    best_offer = None
    best_offer_disc = 0.0
    best_offer_label = ""
    for ofr in get_active_public_offers(dealer_id=did, product=product, offers_store=store, today=ref_day):
        min_v = float(ofr.get("min_order_value", 0) or 0)
        if subtotal < min_v:
            continue
        disc, lbl = _compute_raw_discount(ofr, subtotal, eff_unit, qty)
        if disc > best_offer_disc:
            best_offer_disc = disc
            best_offer = ofr
            best_offer_label = f"{ofr.get('title')} ({lbl})"

    # 2. Validate & apply explicit coupon code if given
    clean_code = _clean_code(coupon_code)
    applied_coupon = None
    coupon_disc = 0.0
    coupon_label = ""

    if clean_code:
        cpn = next(
            (
                c for c in store.get("coupons", [])
                if get_active_dealer_id(c.get("dealer_id")) == did
                and str(c.get("code", "")).upper() == clean_code
            ),
            None,
        )
        if not cpn:
            return {"success": False, "error": f"Coupon code '{clean_code}' is invalid."}
        if not cpn.get("active"):
            return {"success": False, "error": f"Coupon '{clean_code}' is currently inactive."}

        in_win, win_err = _is_within_date_window(cpn, ref_day)
        if not in_win:
            return {"success": False, "error": f"Coupon '{clean_code}': {win_err}"}

        if not _matches_scope(cpn, product):
            return {"success": False, "error": f"Coupon '{clean_code}' does not apply to {product.get('name')}."}

        min_v = float(cpn.get("min_order_value", 0) or 0)
        if subtotal < min_v:
            return {
                "success": False,
                "error": f"Minimum order value of ₹{min_v:,.0f} is required for coupon '{clean_code}' (your subtotal is ₹{subtotal:,.0f}).",
            }

        tot_lim = int(cpn.get("total_usage_limit", 0) or 0)
        used = int(cpn.get("usage_count", 0) or 0)
        if tot_lim > 0 and used >= tot_lim:
            return {"success": False, "error": f"Coupon '{clean_code}' has reached its maximum redemption limit."}

        cust_lim = int(cpn.get("per_customer_limit", 0) or 0)
        if cust_lim > 0:
            if not str(customer_id or "").strip():
                return {"success": False, "error": "Valid customer mobile number is required to validate per-customer coupon limit."}
            cust_used = _customer_coupon_usage_count(store.get("redemptions", []), cpn.get("coupon_id"), customer_id, did)
            if cust_used >= cust_lim:
                return {
                    "success": False,
                    "error": f"You have already used coupon '{clean_code}' ({cust_used}/{cust_lim} time(s)).",
                }

        coupon_disc, c_lbl = _compute_raw_discount(cpn, subtotal, eff_unit, qty)
        if coupon_disc <= 0 and (cpn.get("discount_type") == "bxgy"):
            bx = int(cpn.get("buy_qty", 2) or 2)
            gy = int(cpn.get("get_qty", 1) or 1)
            return {
                "success": False,
                "error": f"Coupon '{clean_code}' requires at least {bx + gy} units for Buy {bx} Get {gy}.",
            }
        applied_coupon = cpn
        coupon_label = f"{cpn.get('code')} ({c_lbl})"

    # 3. Anti-stacking: choose single best discount (coupon wins on tie if explicitly entered)
    if applied_coupon is not None:
        if best_offer_disc > coupon_disc:
            final_discount = best_offer_disc
            discount_source = "offer"
            discount_label = f"{best_offer_label} (Auto-offer beats coupon; no stacking)"
            final_coupon = None
            final_offer = best_offer
        else:
            final_discount = coupon_disc
            discount_source = "coupon"
            discount_label = coupon_label
            final_coupon = applied_coupon
            final_offer = None
    elif best_offer is not None and best_offer_disc > 0:
        final_discount = best_offer_disc
        discount_source = "offer"
        discount_label = best_offer_label
        final_coupon = None
        final_offer = best_offer
    else:
        final_discount = 0.0
        discount_source = "none"
        discount_label = "No discount applied"
        final_coupon = None
        final_offer = None

    final_discount = round(min(max(0.0, final_discount), subtotal), 2)
    discounted_subtotal = round(max(0.0, subtotal - final_discount), 2)
    delivery_charge = calculate_delivery_charge(discounted_subtotal, business_config)
    final_total = round(max(0.0, discounted_subtotal + delivery_charge), 2)

    return {
        "success": True,
        "dealer_id": did,
        "unit_price": round(float(eff_unit), 2),
        "quantity": qty,
        "subtotal": subtotal,
        "discount_amount": final_discount,
        "discount_source": discount_source,
        "discount_label": discount_label,
        "applied_coupon_code": final_coupon.get("code") if final_coupon else "",
        "applied_coupon_id": final_coupon.get("coupon_id") if final_coupon else "",
        "applied_offer_id": final_offer.get("offer_id") if final_offer else "",
        "delivery_charge": delivery_charge,
        "final_total": final_total,
    }


def record_redemption(pricing, customer_id, order_id, idempotency_key="", offers_store=None):
    """Record coupon/offer redemption safely (idempotent against retries/refreshes)."""
    if not pricing or float(pricing.get("discount_amount", 0) or 0) <= 0 and not pricing.get("applied_coupon_id"):
        return None
    store = offers_store if isinstance(offers_store, dict) else load_offers_store()
    did = get_active_dealer_id(pricing.get("dealer_id"))

    # Duplicate check by order_id or idempotency_key
    for existing in store["redemptions"]:
        if existing.get("order_id") == order_id or (idempotency_key and existing.get("idempotency_key") == idempotency_key):
            return existing

    cpn_id = pricing.get("applied_coupon_id", "")
    if cpn_id:
        for c in store["coupons"]:
            if c.get("coupon_id") == cpn_id and get_active_dealer_id(c.get("dealer_id")) == did:
                c["usage_count"] = int(c.get("usage_count", 0) or 0) + 1
                break

    entry = {
        "redemption_id": "RDM-" + uuid.uuid4().hex[:8].upper(),
        "dealer_id": did,
        "coupon_id": cpn_id,
        "coupon_code": pricing.get("applied_coupon_code", ""),
        "offer_id": pricing.get("applied_offer_id", ""),
        "customer_id": str(customer_id or "").strip(),
        "order_id": order_id,
        "idempotency_key": idempotency_key or "",
        "subtotal": pricing.get("subtotal", 0.0),
        "discount_amount": pricing.get("discount_amount", 0.0),
        "delivery_charge": pricing.get("delivery_charge", 0.0),
        "final_total": pricing.get("final_total", 0.0),
        "status": "applied",
        "redeemed_at": datetime.now().isoformat(),
    }
    store["redemptions"].append(entry)
    if offers_store is None:
        save_offers_store(store)
    return entry


def revert_order_redemption(order_id, offers_store=None):
    """Revert coupon redemption & restore usage count when an order is cancelled."""
    store = offers_store if isinstance(offers_store, dict) else load_offers_store()
    changed = False
    for r in store["redemptions"]:
        if r.get("order_id") == order_id and r.get("status") == "applied":
            r["status"] = "reverted"
            r["reverted_at"] = datetime.now().isoformat()
            cpn_id = r.get("coupon_id")
            if cpn_id:
                for c in store["coupons"]:
                    if c.get("coupon_id") == cpn_id:
                        c["usage_count"] = max(0, int(c.get("usage_count", 0) or 0) - 1)
                        break
            changed = True
    if changed and offers_store is None:
        save_offers_store(store)
    return changed

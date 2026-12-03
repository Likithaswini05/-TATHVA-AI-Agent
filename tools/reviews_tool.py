import json
import os
import uuid
from datetime import datetime
from pathlib import Path

from tools.audit_tool import log_audit_event
from tools.offers_tool import get_active_dealer_id
from tools.order_tool import get_customer_orders


def _require_admin(auth_session, perm="reviews"):
    from tools.admin_tool import _require_admin as _core_require_admin

    return _core_require_admin(auth_session, required_perm=perm)

BASE_DIR = Path(__file__).resolve().parent.parent
REVIEWS_FILE = BASE_DIR / "data" / "reviews.json"


def _load_reviews():
    if not REVIEWS_FILE.exists():
        return []
    try:
        with open(REVIEWS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except (OSError, ValueError):
        return []


def _save_reviews(rows):
    REVIEWS_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = REVIEWS_FILE.with_suffix(".json.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(rows, f, indent=4, ensure_ascii=False)
    os.replace(tmp, REVIEWS_FILE)


def get_verified_eligible_orders_for_product(customer_id, product_id="", product_name="", reviews_list=None):
    """Return non-cancelled orders proving the customer actually purchased this outfit."""
    orders = get_customer_orders(customer_id)
    eligible = []
    for o in orders:
        if str(o.get("status", "")).lower() == "cancelled":
            continue
        match_id = product_id and str(o.get("product_id", "")).strip().lower() == str(product_id).strip().lower()
        match_name = product_name and str(o.get("product_name", "")).strip().lower() == str(product_name).strip().lower()
        if match_id or match_name:
            eligible.append(o)
    return eligible


def submit_verified_review(
    customer_id,
    order_id,
    product_id,
    product_name,
    rating,
    title="",
    comment="",
    fit_feedback="True to Size",
    reviewer_name="",
    dealer_id=None,
    reviews_override=None,
):
    """Record a verified-purchase product review only after server-side ownership & order verification."""
    cid = str(customer_id or "").strip()
    try:
        rat = int(rating)
        if not (1 <= rat <= 5):
            raise ValueError
    except (TypeError, ValueError):
        return {"success": False, "error": "Rating must be an integer between 1 and 5."}

    if not str(comment or "").strip() and not str(title or "").strip():
        return {"success": False, "error": "Please enter a review headline or comment."}

    did = get_active_dealer_id(dealer_id)
    if reviews_override is not None:
        # Demo sandbox bypass only when caller explicitly supplies isolated demo list
        eligible_oid = order_id or "DEMO-VERIFIED"
        reviews = reviews_override
    else:
        eligible = get_verified_eligible_orders_for_product(cid, product_id=product_id, product_name=product_name)
        matching = next((o for o in eligible if o.get("order_id") == order_id), None)
        if not matching:
            return {
                "success": False,
                "error": "Only verified purchasers with a non-cancelled order for this outfit can submit a verified review.",
            }
        eligible_oid = matching["order_id"]
        reviews = _load_reviews()

    dup = next(
        (
            r for r in reviews
            if get_active_dealer_id(r.get("dealer_id")) == did
            and r.get("customer_id") == cid
            and r.get("order_id") == eligible_oid
            and str(r.get("product_id", "")).lower() == str(product_id or "").lower()
        ),
        None,
    )
    if dup:
        return {"success": False, "error": "You have already reviewed this order item."}

    now = datetime.now().isoformat()
    rec = {
        "review_id": "REV-" + uuid.uuid4().hex[:8].upper(),
        "dealer_id": did,
        "customer_id": cid,
        "reviewer_name": (reviewer_name or "").strip() or f"Verified Buyer ({cid[:2]}XXXX{cid[-4:]})" if len(cid) >= 6 else "Verified Buyer",
        "order_id": eligible_oid,
        "product_id": str(product_id or "").strip(),
        "product_name": str(product_name or "").strip(),
        "rating": rat,
        "fit_feedback": fit_feedback or "True to Size",
        "title": str(title or "").strip(),
        "comment": str(comment or "").strip(),
        "verified_purchase": True,
        "status": "approved",
        "admin_reply": "",
        "created_at": now,
    }
    reviews.append(rec)
    if reviews_override is None:
        _save_reviews(reviews)
    return {"success": True, "message": "Thank you! Your verified purchase review has been published.", "review": rec}


def get_product_reviews_summary(product_id="", product_name="", dealer_id=None, reviews_override=None):
    did = get_active_dealer_id(dealer_id)
    rows = reviews_override if isinstance(reviews_override, list) else _load_reviews()
    approved = [
        r for r in rows
        if get_active_dealer_id(r.get("dealer_id")) == did
        and r.get("status") == "approved"
        and (
            (product_id and str(r.get("product_id", "")).lower() == str(product_id).lower())
            or (product_name and str(r.get("product_name", "")).lower() == str(product_name).lower())
        )
    ]
    approved.sort(key=lambda r: r.get("created_at", ""), reverse=True)
    count = len(approved)
    avg = round(sum(int(r.get("rating", 0)) for r in approved) / count, 1) if count else 0.0
    fit_true = sum(1 for r in approved if "true" in str(r.get("fit_feedback", "")).lower())
    fit_pct = round((fit_true / count) * 100) if count else 0
    return {
        "count": count,
        "average_rating": avg,
        "fit_true_percent": fit_pct,
        "reviews": approved,
    }


def admin_list_reviews(auth_session, dealer_id=None):
    denied = _require_admin(auth_session)
    if denied:
        return denied
    did = get_active_dealer_id(dealer_id)
    rows = [r for r in _load_reviews() if get_active_dealer_id(r.get("dealer_id")) == did]
    rows.sort(key=lambda r: r.get("created_at", ""), reverse=True)
    return {"success": True, "reviews": rows}


def admin_moderate_review(auth_session, review_id, status="approved", admin_reply="", dealer_id=None):
    denied = _require_admin(auth_session)
    if denied:
        return denied
    if status not in ("approved", "hidden"):
        return {"success": False, "error": "Status must be 'approved' or 'hidden'."}
    did = get_active_dealer_id(dealer_id)
    rows = _load_reviews()
    target = next(
        (r for r in rows if r.get("review_id") == review_id and get_active_dealer_id(r.get("dealer_id")) == did),
        None,
    )
    if not target:
        return {"success": False, "error": "Review not found."}
    target["status"] = status
    target["admin_reply"] = (admin_reply or "").strip()
    target["moderated_by"] = auth_session.get("username", "admin")
    target["moderated_at"] = datetime.now().isoformat()
    _save_reviews(rows)
    log_audit_event(auth_session.get("username"), "admin", "moderate_review", review_id, details=status)
    return {"success": True, "message": f"Review {review_id} updated ({status})."}

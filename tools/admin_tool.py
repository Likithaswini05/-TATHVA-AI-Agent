import hashlib
import hmac
import json
import os
import re
import secrets
import shutil
import uuid
from datetime import datetime, timedelta
from pathlib import Path

from dotenv import load_dotenv

from tools.audit_tool import log_audit_event
from tools.customer_memory import _write_memory, load_memory
from tools.db_store import sync_order_to_db
from tools.file_utils import atomic_write_json, locked_read_json
from tools.order_tool import (
    _load_orders,
    _write_orders,
    apply_order_cancellation,
    validate_order_status_transition,
)
from tools.product_schema import STANDARD_IMAGE_VIEWS, normalize_product
from tools.product_tool import load_products, save_products
from tools.session_store import (
    create_session,
    revoke_session,
    revoke_subject_sessions,
    validate_session,
)
from tools.style_studio_tool import validate_image_upload

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent
ADMIN_AUTH_FILE = BASE_DIR / "memory" / "admin_auth.json"
PRODUCT_IMG_DIR = BASE_DIR / "data" / "product_images"
PRODUCT_FILE = BASE_DIR / "data" / "products.json"

DEFAULT_ADMIN_SESSION_TTL_MINUTES = 720

STAFF_ROLES = [
    "super_admin",
    "store_owner",
    "catalogue_manager",
    "order_manager",
    "dispatcher",
    "payment_verifier",
    "customer_support",
    "read_only_staff",
    # Backward-compatible legacy role identifiers
    "store_manager",
    "order_dispatcher",
    "finance_billing",
    "catalogue_editor",
]

_ALL_PERMS = {
    "catalogue", "catalogue_read",
    "orders", "orders_read", "dispatch_update", "payment_verify",
    "offers", "loyalty",
    "inventory", "inventory_read",
    "reviews", "consultations",
    "returns", "returns_read",
    "customers", "customers_read",
    "gst_billing", "analytics", "analytics_read",
    "settings", "staff_manage", "backups",
}

ROLE_PERMISSIONS = {
    "super_admin": set(_ALL_PERMS),
    "admin": set(_ALL_PERMS),
    "store_owner": set(_ALL_PERMS),
    "store_manager": set(_ALL_PERMS) - {"staff_manage", "backups"},
    "catalogue_manager": {
        "catalogue", "catalogue_read", "inventory", "inventory_read", "reviews", "offers",
    },
    "catalogue_editor": {
        "catalogue", "catalogue_read", "inventory", "inventory_read", "reviews",
    },
    "order_manager": {
        "orders", "orders_read", "dispatch_update", "payment_verify",
        "returns", "returns_read", "inventory_read", "customers_read",
    },
    "dispatcher": {
        "orders_read", "dispatch_update", "inventory_read", "returns_read",
    },
    "order_dispatcher": {
        "orders", "orders_read", "dispatch_update",
        "returns", "returns_read", "inventory", "inventory_read",
    },
    "payment_verifier": {
        "orders_read", "payment_verify", "gst_billing", "analytics_read",
    },
    "finance_billing": {
        "orders", "orders_read", "payment_verify", "gst_billing", "analytics", "analytics_read", "offers",
    },
    "customer_support": {
        "orders_read", "returns", "returns_read", "customers_read", "reviews", "consultations", "loyalty",
    },
    "read_only_staff": {
        "catalogue_read", "orders_read", "inventory_read", "returns_read", "customers_read", "analytics_read",
    },
}


def _hash_password(password, salt_hex=None):
    salt = bytes.fromhex(salt_hex) if salt_hex else os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 200_000)
    return salt.hex(), digest.hex()


def _load_admin_records():
    return locked_read_json(ADMIN_AUTH_FILE, {})


def _save_admin_records(records):
    atomic_write_json(ADMIN_AUTH_FILE, records, indent=4, ensure_ascii=False)


def _admin_session_ttl_minutes():
    try:
        return max(5, int(os.getenv("TATHVA_ADMIN_SESSION_TTL_MINUTES", DEFAULT_ADMIN_SESSION_TTL_MINUTES)))
    except ValueError:
        return DEFAULT_ADMIN_SESSION_TTL_MINUTES


def has_admin_account():
    env_user = os.getenv("TATHVA_ADMIN_USERNAME", "").strip()
    env_pass = os.getenv("TATHVA_ADMIN_PASSWORD", "").strip()
    if env_user and env_pass:
        return True
    records = _load_admin_records()
    return bool(records.get("admins"))


def setup_initial_admin(username, password):
    """Create the initial administrator account only if no admin exists yet."""
    if has_admin_account():
        return {"success": False, "error": "Administrator account already exists."}

    uname = (username or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_.-]{3,32}", uname):
        return {
            "success": False,
            "error": "Admin username must be 3–32 characters (letters, numbers, _, ., -).",
        }
    if not isinstance(password, str) or len(password) < 8:
        return {"success": False, "error": "Admin password must be at least 8 characters."}

    salt_hex, hash_hex = _hash_password(password)
    records = {
        "admins": {
            uname: {
                "username": uname,
                "role": "admin",
                "salt": salt_hex,
                "password_hash": hash_hex,
                "created_at": datetime.now().isoformat(),
            }
        }
    }
    _save_admin_records(records)
    return {"success": True, "message": f"Administrator '{uname}' created successfully."}


def authenticate_admin(username, password):
    uname = (username or "").strip()
    pwd = password or ""
    if not uname or not pwd:
        return {"success": False, "error": "Username and password are required."}

    # 1. Check .env configured admin if present
    env_user = os.getenv("TATHVA_ADMIN_USERNAME", "").strip()
    env_pass = os.getenv("TATHVA_ADMIN_PASSWORD", "").strip()
    if env_user and env_pass:
        if hmac.compare_digest(uname, env_user) and hmac.compare_digest(pwd, env_pass):
            session = create_session(
                "admin",
                uname,
                "admin",
                ttl_minutes=_admin_session_ttl_minutes(),
                metadata={"permissions": sorted(ROLE_PERMISSIONS["admin"])},
            )
            log_audit_event(uname, "admin", "admin_login", uname)
            return {"success": True, "session": session}

    # 2. Check PBKDF2 hash stored in memory/admin_auth.json (admins + staff accounts)
    records = _load_admin_records()
    admin_rec = (records.get("admins") or {}).get(uname)
    staff_rec = (records.get("staff") or {}).get(uname)
    rec = admin_rec if isinstance(admin_rec, dict) else (staff_rec if isinstance(staff_rec, dict) else None)
    if rec and rec.get("active", True) is True:
        role_name = rec.get("role", "admin")
        if role_name in ROLE_PERMISSIONS:
            _, candidate_hash = _hash_password(pwd, rec.get("salt"))
            if hmac.compare_digest(candidate_hash, rec.get("password_hash", "")):
                session = create_session(
                    "admin",
                    uname,
                    role_name,
                    ttl_minutes=_admin_session_ttl_minutes(),
                    metadata={"permissions": sorted(ROLE_PERMISSIONS[role_name])},
                )
                log_audit_event(uname, role_name, "admin_login", uname)
                return {"success": True, "session": session}

    log_audit_event(uname or "unknown", "admin", "admin_login_failed", uname or "", status="denied")
    return {"success": False, "error": "Invalid or inactive administrator/staff credentials."}


def logout_admin(auth_session):
    if isinstance(auth_session, dict):
        revoke_session(auth_session)
        if auth_session.get("username"):
            log_audit_event(auth_session.get("username"), auth_session.get("role", "admin"), "admin_logout", auth_session.get("username"))
    return {"success": True, "message": "Signed out of Admin Dashboard."}


def verify_admin_session(auth_session):
    if not isinstance(auth_session, dict):
        return False
    return validate_session(
        auth_session,
        "admin",
        allowed_roles=set(ROLE_PERMISSIONS.keys()),
    )


def has_staff_permission(auth_session, perm):
    if not verify_admin_session(auth_session):
        return False
    role = auth_session.get("role", "")
    return perm in ROLE_PERMISSIONS.get(role, set())


def _require_admin(auth_session, required_perm=None):
    if not verify_admin_session(auth_session):
        return {"success": False, "error": "Unauthorized: Valid administrator login and role required."}
    if required_perm and not has_staff_permission(auth_session, required_perm):
        return {"success": False, "error": f"Forbidden: Role '{auth_session.get('role')}' lacks '{required_perm}' permission."}
    return None


def _next_product_id(products):
    nums = []
    for p in products:
        m = re.fullmatch(r"T(\d+)", str(p.get("id", "")).upper())
        if m:
            nums.append(int(m.group(1)))
    nxt = (max(nums) + 1) if nums else (len(products) + 1)
    return f"T{nxt:03d}"


def _find_duplicate_sku(products, sku_val, exclude_product_id=None):
    target_sku = str(sku_val or "").strip().lower()
    if not target_sku:
        return None
    for p in products or []:
        if exclude_product_id and p.get("id") == exclude_product_id:
            continue
        existing_sku = str((p.get("basic") or {}).get("sku") or "").strip().lower()
        if existing_sku and existing_sku == target_sku:
            return p.get("id")
    return None


def admin_add_product(auth_session, product_data):
    denied = _require_admin(auth_session, required_perm="catalogue")
    if denied:
        return denied

    if not isinstance(product_data, dict):
        return {"success": False, "error": "Invalid product data."}

    name = (product_data.get("name") or "").strip()
    category = (product_data.get("category") or "").strip()
    color = (product_data.get("color") or "").strip()
    sizes = [s.strip() for s in (product_data.get("sizes") or []) if str(s).strip()]

    if not name or not category or not color or not sizes:
        return {
            "success": False,
            "error": "Product name, category, primary colour, and at least one size are required.",
        }

    try:
        price = float(product_data.get("price", 0))
        stock = int(product_data.get("stock", 0))
        if price <= 0 or stock < 0:
            raise ValueError
    except (TypeError, ValueError):
        return {"success": False, "error": "Price must be > 0 and stock must be >= 0."}

    products = load_products(include_drafts=True)
    pid = (product_data.get("id") or "").strip() or _next_product_id(products)
    if any(p.get("id", "").lower() == pid.lower() for p in products):
        return {"success": False, "error": f"Product ID '{pid}' already exists."}

    basic_in = dict(product_data.get("basic") or {})
    sku_candidate = (product_data.get("sku") or basic_in.get("sku") or pid).strip()
    dup_pid = _find_duplicate_sku(products, sku_candidate)
    if dup_pid:
        return {"success": False, "error": f"SKU '{sku_candidate}' already exists on product '{dup_pid}'."}
    basic_in["sku"] = sku_candidate

    new_prod = normalize_product(
        {
            **product_data,
            "id": pid,
            "name": name,
            "category": category,
            "color": color,
            "sizes": sizes,
            "price": price,
            "stock": stock,
            "basic": basic_in,
        }
    )
    products.append(new_prod)
    save_products(products)
    return {"success": True, "message": f"Added product '{name}' ({pid}).", "product": new_prod}


def admin_update_product(auth_session, product_id, updated_fields):
    denied = _require_admin(auth_session, required_perm="catalogue")
    if denied:
        return denied

    products = load_products(include_drafts=True)
    idx = next((i for i, p in enumerate(products) if p.get("id") == product_id), None)
    if idx is None:
        return {"success": False, "error": f"Product '{product_id}' not found."}

    existing = products[idx]
    for key, val in (updated_fields or {}).items():
        if key in ("basic", "fabric", "measurements", "design", "care", "verification") and isinstance(val, dict):
            existing.setdefault(key, {}).update(val)
        else:
            existing[key] = val

    normalized = normalize_product(existing)
    if not normalized.get("name") or float(normalized.get("price", 0) or 0) <= 0:
        return {"success": False, "error": "Product name and positive price are required."}

    sku_val = (normalized.get("basic") or {}).get("sku", "")
    dup_pid = _find_duplicate_sku(products, sku_val, exclude_product_id=product_id)
    if dup_pid:
        return {"success": False, "error": f"SKU '{sku_val}' already exists on product '{dup_pid}'."}

    products[idx] = normalized
    save_products(products)
    return {"success": True, "message": f"Updated product '{normalized['name']}' ({product_id}).", "product": normalized}


def admin_delete_product(auth_session, product_id, confirmed=False):
    denied = _require_admin(auth_session, required_perm="catalogue")
    if denied:
        return denied

    if confirmed is not True:
        return {"success": False, "error": "Explicit confirmation is required to delete a product."}

    products = load_products(include_drafts=True)
    target = next((p for p in products if p.get("id") == product_id), None)
    if not target:
        return {"success": False, "error": "Product not found."}

    remaining = [p for p in products if p.get("id") != product_id]
    save_products(remaining)

    img_dir = (PRODUCT_IMG_DIR / product_id).resolve()
    if PRODUCT_IMG_DIR.resolve() in img_dir.parents and img_dir.exists():
        shutil.rmtree(img_dir, ignore_errors=True)

    return {"success": True, "message": f"Deleted product '{target.get('name')}' ({product_id})."}


def admin_upload_product_image(auth_session, product_id, file_bytes, filename, view_label="Front view"):
    denied = _require_admin(auth_session, required_perm="catalogue")
    if denied:
        return denied

    if view_label not in STANDARD_IMAGE_VIEWS:
        view_label = "Additional detail"

    validated = validate_image_upload(file_bytes, filename)
    if not validated.get("success"):
        return validated

    products = load_products(include_drafts=True)
    target = next((p for p in products if p.get("id") == product_id), None)
    if not target:
        return {"success": False, "error": "Product not found."}

    prod_dir = (PRODUCT_IMG_DIR / product_id).resolve()
    if PRODUCT_IMG_DIR.resolve() not in prod_dir.parents:
        return {"success": False, "error": "Invalid product image directory."}
    prod_dir.mkdir(parents=True, exist_ok=True)

    img_id = "IMG-" + uuid.uuid4().hex[:8].upper()
    out_path = prod_dir / f"{img_id}.jpg"
    img = validated["image"].copy()
    img.thumbnail((1400, 1400))
    img.save(out_path, format="JPEG", quality=90)

    rel_path = str(out_path.relative_to(BASE_DIR)).replace("\\", "/")
    image_entry = {
        "image_id": img_id,
        "label": view_label,
        "path": rel_path,
        "source": "seller_uploaded",
        "uploaded_at": datetime.now().isoformat(),
    }
    target.setdefault("images", []).append(image_entry)
    save_products(products)
    return {"success": True, "message": f"Uploaded '{view_label}' image.", "image": image_entry}


def admin_delete_product_image(auth_session, product_id, image_id, confirmed=False):
    denied = _require_admin(auth_session, required_perm="catalogue")
    if denied:
        return denied
    if confirmed is not True:
        return {"success": False, "error": "Confirmation is required to delete a product image."}

    products = load_products(include_drafts=True)
    target = next((p for p in products if p.get("id") == product_id), None)
    if not target:
        return {"success": False, "error": "Product not found."}

    imgs = target.get("images", [])
    img_rec = next((i for i in imgs if i.get("image_id") == image_id), None)
    if not img_rec:
        return {"success": False, "error": "Image not found."}

    img_path = (BASE_DIR / img_rec.get("path", "")).resolve()
    if (PRODUCT_IMG_DIR / product_id).resolve() in img_path.parents and img_path.exists():
        try:
            img_path.unlink()
        except OSError:
            pass

    target["images"] = [i for i in imgs if i.get("image_id") != image_id]
    save_products(products)
    return {"success": True, "message": "Product image deleted."}


def admin_set_verification(
    auth_session,
    product_id,
    seller_verified,
    verified_sections,
    origin="",
    authenticity_note="",
):
    denied = _require_admin(auth_session, required_perm="catalogue")
    if denied:
        return denied

    verification_payload = {
        "seller_verified": bool(seller_verified),
        "verified_sections": dict(verified_sections or {}),
        "verified_by": auth_session.get("username", "admin") if seller_verified else "",
        "verified_at": datetime.now().isoformat() if seller_verified else "",
        "origin": (origin or "").strip(),
        "authenticity_note": (authenticity_note or "").strip(),
    }
    return admin_update_product(auth_session, product_id, {"verification": verification_payload})


def admin_list_orders(auth_session):
    if has_staff_permission(auth_session, "orders") or has_staff_permission(auth_session, "orders_read"):
        return {"success": True, "orders": list(reversed(_load_orders()))}
    return _require_admin(auth_session, required_perm="orders_read")


def admin_update_order(
    auth_session,
    order_id,
    status=None,
    payment_status=None,
    dispatch_status=None,
    dispatch_note=None,
    courier_partner=None,
    tracking_awb=None,
    estimated_delivery=None,
):
    if not verify_admin_session(auth_session):
        return {"success": False, "error": "Unauthorized: Valid administrator login and role required."}

    orders = _load_orders()
    target = next((o for o in orders if o.get("order_id") == order_id), None)
    if not target:
        return {"success": False, "error": f"Order '{order_id}' not found."}

    has_full_orders = has_staff_permission(auth_session, "orders")
    has_dispatch = has_staff_permission(auth_session, "dispatch_update")
    has_pay = has_staff_permission(auth_session, "payment_verify")

    if not (has_full_orders or has_dispatch or has_pay):
        return {"success": False, "error": f"Forbidden: Role '{auth_session.get('role')}' lacks order modification permission."}

    if payment_status is not None and payment_status != target.get("payment_status"):
        if not (has_full_orders or has_pay):
            return {"success": False, "error": f"Forbidden: Role '{auth_session.get('role')}' lacks 'payment_verify' permission."}

    if status is not None and status != target.get("status"):
        if not has_full_orders:
            # Dispatchers may advance order status to Shipped / Dispatched / Delivered only
            if not (has_dispatch and str(status).lower() in ("shipped", "dispatched", "delivered", "packed", "processing")):
                return {"success": False, "error": f"Forbidden: Role '{auth_session.get('role')}' cannot change order status to '{status}'."}

    if any(x is not None for x in (dispatch_status, dispatch_note, courier_partner, tracking_awb, estimated_delivery)):
        if not (has_full_orders or has_dispatch):
            return {"success": False, "error": f"Forbidden: Role '{auth_session.get('role')}' lacks 'dispatch_update' permission."}

    prev_status = str(target.get("status", "")).lower()
    if status:
        ok_trans, trans_err = validate_order_status_transition(target.get("status", ""), status)
        if not ok_trans:
            return {"success": False, "error": trans_err}

    if status:
        target["status"] = status
    if payment_status:
        target["payment_status"] = payment_status
    if dispatch_status:
        target["dispatch_status"] = dispatch_status
        if dispatch_status.lower() == "delivered" and not target.get("delivered_at"):
            target["delivered_at"] = datetime.now().isoformat()
    if dispatch_note is not None:
        target["dispatch_note"] = dispatch_note.strip()
    if courier_partner is not None:
        target["courier_partner"] = courier_partner.strip()
    if tracking_awb is not None:
        target["tracking_awb"] = tracking_awb.strip()
    if estimated_delivery is not None:
        target["estimated_delivery"] = estimated_delivery.strip()

    target["updated_by"] = auth_session.get("username", "admin")
    target["updated_at"] = datetime.now().isoformat()

    # Idempotently restore stock & revert coupon/loyalty if transitioning an active order into Cancelled
    if status and str(status).lower() == "cancelled":
        apply_order_cancellation(
            target,
            orders,
            actor=auth_session.get("username", "admin"),
            role=auth_session.get("role", "admin"),
            reason=target.get("dispatch_note") or "Cancelled by store staff",
        )
    else:
        target.setdefault("tracking_history", []).append(
            {
                "stage": target.get("dispatch_status") or target.get("status", "Updated"),
                "timestamp": datetime.now().isoformat(),
                "note": target.get("dispatch_note") or target.get("tracking_awb") or "Updated by store staff",
            }
        )
        _write_orders(orders)
        sync_order_to_db(target)

    return {"success": True, "message": f"Updated order {order_id}.", "order": target}


def admin_list_consultations(auth_session):
    denied = _require_admin(auth_session, required_perm="consultations")
    if denied:
        return denied
    mem = load_memory()
    rows = []
    for cid, prof in mem.items():
        if not isinstance(prof, dict):
            continue
        for req in prof.get("consultations", []):
            rows.append({"customer_id": cid, **req})
    rows.sort(key=lambda r: r.get("created_at", ""), reverse=True)
    return {"success": True, "consultations": rows}


def admin_update_consultation_status(auth_session, customer_id, request_id, new_status):
    denied = _require_admin(auth_session, required_perm="consultations")
    if denied:
        return denied
    mem = load_memory()
    prof = mem.get(customer_id, {})
    reqs = prof.get("consultations", [])
    target = next((r for r in reqs if r.get("request_id") == request_id), None)
    if not target:
        return {"success": False, "error": "Consultation request not found."}
    target["status"] = new_status
    target["reviewed_by"] = auth_session.get("username", "admin")
    target["reviewed_at"] = datetime.now().isoformat()
    _write_memory(mem)
    return {"success": True, "message": f"Updated request {request_id} status to '{new_status}'."}


def admin_export_products_json(auth_session):
    if not (has_staff_permission(auth_session, "catalogue") or has_staff_permission(auth_session, "catalogue_read")):
        return _require_admin(auth_session, required_perm="catalogue_read")

    products = load_products(include_drafts=True)
    return {
        "success": True,
        "json_text": json.dumps(products, indent=4, ensure_ascii=False),
        "count": len(products),
    }


def admin_import_products_json(auth_session, raw_json_text):
    denied = _require_admin(auth_session, required_perm="catalogue")
    if denied:
        return denied

    try:
        parsed = json.loads(raw_json_text)
    except ValueError as exc:
        return {"success": False, "error": f"Invalid JSON: {exc}"}

    if not isinstance(parsed, list) or not parsed:
        return {"success": False, "error": "Imported JSON must be a non-empty list of products."}

    normalized = []
    for item in parsed:
        if not isinstance(item, dict) or not item.get("id") or not item.get("name"):
            return {"success": False, "error": "Every imported product must include 'id' and 'name'."}
        normalized.append(normalize_product(item))

    # Backup before overwriting
    if PRODUCT_FILE.exists():
        backup_path = PRODUCT_FILE.with_name(f"products_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json")
        shutil.copy2(PRODUCT_FILE, backup_path)

    save_products(normalized)
    log_audit_event(auth_session.get("username", "admin"), "admin", "import_products", f"{len(normalized)} items")
    return {"success": True, "message": f"Imported {len(normalized)} products safely.", "count": len(normalized)}


def admin_list_customers(auth_session):
    if not (has_staff_permission(auth_session, "customers") or has_staff_permission(auth_session, "customers_read")):
        return _require_admin(auth_session, required_perm="customers_read")
    mem = load_memory()
    orders = _load_orders()
    order_counts = {}
    spend_totals = {}
    for o in orders:
        ph = str(o.get("phone", "")).strip()
        order_counts[ph] = order_counts.get(ph, 0) + 1
        if str(o.get("status", "")).lower() != "cancelled":
            spend_totals[ph] = spend_totals.get(ph, 0.0) + float(o.get("total_price", 0) or 0)

    rows = []
    for cid, prof in mem.items():
        if not isinstance(prof, dict):
            continue
        rows.append(
            {
                "Customer ID": cid,
                "Name": prof.get("customer_name", "Not set"),
                "City": (prof.get("delivery_address") or {}).get("city", "Not set"),
                "Orders": order_counts.get(cid, 0),
                "Total Spend (₹)": round(spend_totals.get(cid, 0.0), 2),
                "Wardrobe Items": len(prof.get("wardrobe_items", [])),
                "Consultations": len(prof.get("consultations", [])),
                "Last Updated": str(prof.get("last_updated", ""))[:19],
            }
        )
    return {"success": True, "customers": rows}


def admin_get_analytics(auth_session):
    if not (has_staff_permission(auth_session, "analytics") or has_staff_permission(auth_session, "analytics_read")):
        return _require_admin(auth_session, required_perm="analytics_read")
    products = load_products(include_drafts=True)
    orders = _load_orders()
    mem = load_memory()

    active_orders = [o for o in orders if str(o.get("status", "")).lower() != "cancelled"]
    cancelled_orders = [o for o in orders if str(o.get("status", "")).lower() == "cancelled"]
    pending_orders = [o for o in active_orders if str(o.get("status", "")).lower() in ("pending", "awaiting payment verification", "confirmed", "processing")]
    pending_upi = [o for o in active_orders if "pending" in str(o.get("payment_status", "")).lower()]
    actual_sales = sum(float(o.get("total_price", 0) or 0) for o in active_orders)

    return {
        "success": True,
        "metrics": {
            "total_products": len(products),
            "total_stock": sum(int(p.get("stock", 0) or 0) for p in products),
            "verified_products": sum(1 for p in products if (p.get("verification") or {}).get("seller_verified")),
            "total_orders": len(orders),
            "pending_orders": len(pending_orders),
            "pending_upi": len(pending_upi),
            "cancelled_orders": len(cancelled_orders),
            "actual_sales": round(actual_sales, 2),
            "total_customers": len(mem),
        },
    }


def admin_list_staff(auth_session):
    denied = _require_admin(auth_session, required_perm="staff_manage")
    if denied:
        return denied
    records = _load_admin_records()
    rows = []
    for uname, info in (records.get("admins") or {}).items():
        rows.append({"username": uname, "full_name": info.get("full_name", uname), "role": info.get("role", "admin"), "active": info.get("active", True), "created_at": info.get("created_at", "")})
    for uname, info in (records.get("staff") or {}).items():
        rows.append({"username": uname, "full_name": info.get("full_name", uname), "role": info.get("role", "order_dispatcher"), "active": info.get("active", True), "created_at": info.get("created_at", "")})
    return {"success": True, "staff": rows}


def admin_create_staff(auth_session, username, password, role, full_name=""):
    denied = _require_admin(auth_session, required_perm="staff_manage")
    if denied:
        return denied
    uname = (username or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_.-]{3,32}", uname):
        return {"success": False, "error": "Username must be 3–32 characters (letters, numbers, _, ., -)."}
    if not isinstance(password, str) or len(password) < 8:
        return {"success": False, "error": "Password must be at least 8 characters."}
    if role not in STAFF_ROLES:
        return {"success": False, "error": f"Role must be one of: {', '.join(STAFF_ROLES)}."}

    records = _load_admin_records()
    if uname in (records.get("admins") or {}) or uname in (records.get("staff") or {}):
        return {"success": False, "error": f"Staff username '{uname}' already exists."}

    salt_hex, hash_hex = _hash_password(password)
    records.setdefault("staff", {})[uname] = {
        "username": uname,
        "full_name": (full_name or "").strip() or uname,
        "role": role,
        "salt": salt_hex,
        "password_hash": hash_hex,
        "active": True,
        "created_by": auth_session.get("username", "admin"),
        "created_at": datetime.now().isoformat(),
    }
    _save_admin_records(records)
    log_audit_event(auth_session.get("username"), auth_session.get("role", "admin"), "create_staff", uname, details=role)
    return {"success": True, "message": f"Created staff user '{uname}' with role '{role}'."}


def admin_update_staff(auth_session, username, role=None, active=None):
    denied = _require_admin(auth_session, required_perm="staff_manage")
    if denied:
        return denied
    uname = (username or "").strip()
    records = _load_admin_records()
    rec = (records.get("staff") or {}).get(uname)
    if not rec:
        return {"success": False, "error": "Managed staff user not found (primary admin cannot be modified here)."}
    if role is not None:
        if role not in STAFF_ROLES:
            return {"success": False, "error": "Invalid staff role."}
        rec["role"] = role
    if active is not None:
        rec["active"] = bool(active)
    rec["updated_at"] = datetime.now().isoformat()
    _save_admin_records(records)
    # Revoke live tokens for deactivated/re-roled user cleanly
    revoke_subject_sessions("admin", uname)
    log_audit_event(auth_session.get("username"), auth_session.get("role", "admin"), "update_staff", uname, details=f"role={rec['role']} active={rec['active']}")
    return {"success": True, "message": f"Updated staff '{uname}'."}


def _apply_password_hash_update(records, rec, uname, new_password):
    salt_hex, hash_hex = _hash_password(new_password)
    rec["salt"] = salt_hex
    rec["password_hash"] = hash_hex
    rec["password_updated_at"] = datetime.now().isoformat()
    _save_admin_records(records)
    revoke_subject_sessions("admin", uname)


def reset_admin_password(username, new_password):
    """Reset the password for an existing administrator account in memory/admin_auth.json."""
    uname = (username or "").strip()
    if not uname:
        return {"success": False, "error": "Administrator username is required."}
    if not isinstance(new_password, str) or len(new_password) < 8:
        return {"success": False, "error": "New password must be at least 8 characters."}

    records = _load_admin_records()
    admins = records.get("admins")
    if not isinstance(admins, dict) or uname not in admins or not isinstance(admins.get(uname), dict):
        return {"success": False, "error": f"Existing administrator account '{uname}' not found."}

    rec = admins[uname]
    _apply_password_hash_update(records, rec, uname, new_password)
    log_audit_event(uname, rec.get("role", "admin"), "admin_password_reset", uname, details="local_admin_reset")
    return {
        "success": True,
        "username": uname,
        "message": f"Password updated for administrator '{uname}'. Existing admin sessions revoked.",
    }


def change_own_password(auth_session, current_password, new_password):
    """Allow an authenticated admin or staff user to change their own password (revokes active sessions)."""
    if not verify_admin_session(auth_session):
        return {"success": False, "error": "Unauthorized: Valid login session required."}
    uname = str(auth_session.get("username") or "").strip()
    cur_pwd = current_password or ""
    new_pwd = new_password or ""
    if not isinstance(new_pwd, str) or len(new_pwd) < 8:
        return {"success": False, "error": "New password must be at least 8 characters."}

    env_user = os.getenv("TATHVA_ADMIN_USERNAME", "").strip()
    if env_user and uname == env_user:
        return {"success": False, "error": "Environment-configured admin password must be updated in `.env`."}

    records = _load_admin_records()
    rec = (records.get("admins") or {}).get(uname) or (records.get("staff") or {}).get(uname)
    if not isinstance(rec, dict):
        return {"success": False, "error": "Account record not found."}

    _, cand = _hash_password(cur_pwd, rec.get("salt"))
    if not hmac.compare_digest(cand, rec.get("password_hash", "")):
        log_audit_event(uname, auth_session.get("role", "staff"), "password_change_failed", uname, status="denied")
        return {"success": False, "error": "Current password is incorrect."}

    _apply_password_hash_update(records, rec, uname, new_pwd)
    log_audit_event(uname, auth_session.get("role", "staff"), "password_changed", uname)
    return {"success": True, "message": "Password changed successfully. Please sign in again with your new password."}


def admin_reset_staff_password(auth_session, username, new_password):
    """Allow Super Admin / Store Owner to reset a staff user's password and revoke their sessions."""
    denied = _require_admin(auth_session, required_perm="staff_manage")
    if denied:
        return denied
    uname = (username or "").strip()
    if not isinstance(new_password, str) or len(new_password) < 8:
        return {"success": False, "error": "New password must be at least 8 characters."}

    records = _load_admin_records()
    rec = (records.get("staff") or {}).get(uname)
    if not isinstance(rec, dict):
        return {"success": False, "error": "Managed staff user not found."}

    _apply_password_hash_update(records, rec, uname, new_password)
    log_audit_event(auth_session.get("username"), auth_session.get("role", "admin"), "reset_staff_password", uname)
    return {"success": True, "message": f"Reset password and revoked active sessions for '{uname}'."}


def get_role_permissions_matrix():
    """Return a clean tabular view of roles and granted permissions."""
    return [
        {"Role": role, "Permissions": ", ".join(sorted(perms))}
        for role, perms in ROLE_PERMISSIONS.items()
    ]

import re
import uuid
from datetime import datetime
from pathlib import Path

from tools.audit_tool import log_audit_event
from tools.business_config import load_business_config
from tools.db_store import sync_order_to_db, sync_orders_to_db
from tools.file_utils import atomic_write_json, locked_read_json
from tools.loyalty_tool import record_order_loyalty_events, revert_order_loyalty, validate_loyalty_redemption
from tools.offers_tool import (
    calculate_delivery_charge,
    get_active_dealer_id,
    record_redemption,
    revert_order_redemption,
    validate_and_price_order,
)
from tools.product_tool import load_products, save_products
from tools.sheets_tool import send_order_to_sheet

BASE_DIR = Path(__file__).resolve().parent.parent

ORDER_FILE = BASE_DIR / "data" / "orders.json"
PRODUCT_FILE = BASE_DIR / "data" / "products.json"

ORDER_LIFECYCLE_STATUSES = [
    "Ordered",
    "Confirmed",
    "Processing",
    "Shipped",
    "Delivered",
    "Return Requested",
    "Return Approved",
    "Returned",
    "Refund Initiated",
    "Refunded",
    "Exchange Completed",
    "Cancelled",
]

_LEGACY_PRE_SHIP = {"ordered", "pending", "awaiting payment verification", "confirmed", "processing", "packed"}
_SHIPPED_GROUP = {"shipped", "dispatched", "out for delivery"}
_POST_DELIVERY_GROUP = {
    "delivered",
    "return requested",
    "return approved",
    "returned",
    "refund initiated",
    "refunded",
    "exchange completed",
}


def validate_order_status_transition(prev_status: str, new_status: str) -> tuple[bool, str]:
    """Enforce safe order lifecycle transitions while preserving legacy status compatibility."""
    prev = str(prev_status or "").strip().lower()
    nxt = str(new_status or "").strip().lower()
    if not nxt or prev == nxt:
        return True, ""
    if prev == "cancelled":
        return False, "Cancelled orders cannot transition to another status."
    if nxt == "cancelled":
        if prev in _POST_DELIVERY_GROUP:
            return False, "Delivered or post-delivery orders cannot be cancelled; use Returns & Exchanges (RMA)."
        return True, ""
    if prev in _LEGACY_PRE_SHIP and nxt in (_POST_DELIVERY_GROUP - {"delivered"}):
        return False, f"Cannot move order from '{prev_status}' to '{new_status}' before delivery."
    if prev in ("refunded", "exchange completed") and nxt not in ("refunded", "exchange completed"):
        return False, f"Completed RMA order ('{prev_status}') cannot transition back to '{new_status}'."
    return True, ""


def _load_orders():
    return locked_read_json(ORDER_FILE, [])


def _write_orders(orders):
    atomic_write_json(ORDER_FILE, orders, indent=4, ensure_ascii=False)
    try:
        sync_orders_to_db(orders)
    except Exception:
        pass


def save_order(
    customer_name,
    phone,
    house_number,
    street,
    city,
    state,
    pincode,
    product_name,
    size,
    quantity,
    customer_confirmed,
    payment_method="COD",
    upi_transaction_ref="",
    gift_options=None,
    coupon_code="",
    idempotency_key="",
    dealer_id=None,
    loyalty_points_to_redeem=0,
):
    # Require explicit customer confirmation
    if customer_confirmed is not True:
        return {"error": "Customer confirmation is required."}

    # Validate customer name
    if not isinstance(customer_name, str) or not customer_name.strip():
        return {"error": "Customer full name is required."}

    # Validate Indian mobile number
    if not isinstance(phone, str) or not re.fullmatch(r"[6-9]\d{9}", phone):
        return {"error": "Enter a valid 10-digit Indian mobile number."}

    # Validate delivery address
    address_fields = [house_number, street, city, state]
    if not all(isinstance(field, str) and field.strip() for field in address_fields):
        return {"error": "Complete delivery address is required."}

    # Validate PIN code
    if not isinstance(pincode, str) or not re.fullmatch(r"[1-9]\d{5}", pincode):
        return {"error": "Enter a valid 6-digit Indian PIN code."}

    # Validate quantity
    if type(quantity) is not int or quantity < 1:
        return {"error": "Quantity must be a positive whole number."}

    # Validate product and size
    if not isinstance(product_name, str) or not isinstance(size, str):
        return {"error": "Valid product name and size are required."}

    # Validate payment method (COD or Direct UPI with manual payment verification)
    pm = (payment_method or "COD").strip().upper()
    if pm not in ("COD", "UPI"):
        return {"error": "Supported payment methods are COD and Direct UPI."}

    upi_ref = (upi_transaction_ref or "").strip()
    if pm == "UPI" and not re.fullmatch(r"[A-Za-z0-9._-]{6,40}", upi_ref):
        return {
            "error": "Enter a valid UPI Transaction / UTR Reference ID (6–40 characters) for manual payment verification."
        }

    # Load product catalogue (respecting dealer isolation when configured)
    biz_cfg = load_business_config()
    eff_dealer = get_active_dealer_id(dealer_id or biz_cfg.get("dealer_id"))
    all_products = load_products(include_drafts=True)
    scoped_products = [
        item for item in all_products
        if get_active_dealer_id(item.get("dealer_id")) == eff_dealer
    ]

    product = next(
        (
            item for item in scoped_products
            if item["name"].lower() == product_name.strip().lower()
        ),
        None,
    )
    if not product:
        return {"error": "Product not found in the catalogue."}

    available_size = next(
        (
            available for available in product.get("sizes", [])
            if available.lower() == size.strip().lower()
        ),
        None,
    )
    if not available_size:
        return {"error": "Selected size is unavailable."}

    if quantity > int(product.get("stock", 0) or 0):
        return {"error": f"Only {product.get('stock', 0)} items are currently available."}

    orders = _load_orders()

    # Prevent duplicate order / double discount on refresh or retry
    clean_idem = str(idempotency_key or "").strip()
    if clean_idem:
        dup_order = next(
            (
                o for o in orders
                if o.get("idempotency_key") == clean_idem
                and str(o.get("phone", "")).strip() == phone
                and str(o.get("status", "")).lower() != "cancelled"
            ),
            None,
        )
        if dup_order:
            return {
                **dup_order,
                "idempotent_replay": True,
                "sheets_sync": {"success": True, "message": "Duplicate retry prevented; existing order returned."},
            }

    # Authoritative server-side coupon validation & total calculation (never trusts client values)
    pricing = validate_and_price_order(
        product,
        quantity,
        customer_id=phone,
        coupon_code=coupon_code,
        dealer_id=eff_dealer,
        business_config=biz_cfg,
    )
    if not pricing.get("success"):
        return {"error": pricing.get("error", "Coupon or pricing validation failed.")}

    post_coupon_sub = max(0.0, round(pricing["subtotal"] - pricing["discount_amount"], 2))
    loy_res = validate_loyalty_redemption(
        phone,
        loyalty_points_to_redeem,
        post_coupon_sub,
        dealer_id=pricing["dealer_id"],
    )
    if not loy_res.get("success"):
        return {"error": loy_res.get("error", "Loyalty redemption validation failed.")}

    loy_pts = int(loy_res.get("points_redeemed", 0) or 0)
    loy_disc = float(loy_res.get("discount_inr", 0.0) or 0.0)
    net_after_all = max(0.0, round(post_coupon_sub - loy_disc, 2))
    del_charge = calculate_delivery_charge(net_after_all, biz_cfg)
    pre_tax_payable = round(max(0.0, net_after_all + del_charge), 2)

    from tools.gst_billing_tool import calculate_gst_breakdown, make_invoice_number, validate_gstin

    prod_hsn = str(product.get("hsn_code", "6204") or "6204").strip()
    prod_gst_rate = float(product.get("gst_rate", 5.0) or 5.0)
    prod_tax_cls = str(product.get("tax_classification", "Taxable") or "Taxable").strip()
    raw_gstin = str(biz_cfg.get("gstin", "") or "").strip()
    gst_ok, clean_gstin = validate_gstin(raw_gstin)
    is_gst_reg = bool(gst_ok and clean_gstin) or bool(biz_cfg.get("gst_registered") and clean_gstin)
    gst_info = calculate_gst_breakdown(
        pre_tax_payable,
        gst_rate=prod_gst_rate,
        customer_state=state.strip(),
        store_state=biz_cfg.get("store_state", "Telangana"),
        tax_mode=biz_cfg.get("gst_tax_mode", "inclusive"),
        gst_registered=is_gst_reg,
        tax_classification=prod_tax_cls,
        store_state_code=biz_cfg.get("state_code", ""),
    )
    final_payable = gst_info["gross_total"]
    invoice_number = make_invoice_number(
        biz_cfg.get("invoice_prefix", "TATHVA-INV"),
        dealer_id=pricing["dealer_id"],
        doc_type="invoice",
    )

    if pm == "UPI":
        payment_status = "Pending Manual Verification"
        order_status = "Awaiting Payment Verification"
    else:
        payment_status = "Cash on Delivery"
        order_status = "Confirmed"

    oid = "TATHVA-" + uuid.uuid4().hex[:8].upper()
    loy_events = record_order_loyalty_events(
        phone,
        oid,
        net_after_all,
        points_redeemed=loy_pts,
        dealer_id=pricing["dealer_id"],
    )

    order = {
        "order_id": oid,
        "dealer_id": pricing["dealer_id"],
        "customer_name": customer_name.strip(),
        "phone": phone,
        "delivery_address": {
            "house_number": house_number.strip(),
            "street": street.strip(),
            "city": city.strip(),
            "state": state.strip(),
            "pincode": pincode,
        },
        "product_name": product["name"],
        "product_id": product.get("id", ""),
        "size": available_size,
        "quantity": quantity,
        "unit_price": pricing["unit_price"],
        "subtotal": pricing["subtotal"],
        "discount_amount": pricing["discount_amount"],
        "discount_label": pricing["discount_label"],
        "applied_coupon_code": pricing["applied_coupon_code"],
        "applied_offer_id": pricing["applied_offer_id"],
        "loyalty_points_redeemed": loy_events.get("points_redeemed", 0),
        "loyalty_discount_inr": loy_disc,
        "loyalty_points_earned": loy_events.get("points_earned", 0),
        "delivery_charge": del_charge,
        "total_price": final_payable,
        "invoice_number": invoice_number,
        "hsn_code": prod_hsn,
        "tax_classification": prod_tax_cls,
        "gst_registered_at_sale": is_gst_reg,
        "gst_rate": gst_info["gst_rate"],
        "gst_tax_mode": gst_info["tax_mode"],
        "taxable_value": gst_info["taxable_value"],
        "cgst_amount": gst_info["cgst_amount"],
        "sgst_amount": gst_info["sgst_amount"],
        "igst_amount": gst_info["igst_amount"],
        "total_gst": gst_info["total_gst"],
        "tax_supply_type": gst_info["supply_type"],
        "idempotency_key": clean_idem,
        "payment_method": pm,
        "payment_status": payment_status,
        "upi_transaction_ref": upi_ref if pm == "UPI" else "",
        "dispatch_status": "Pending Dispatch",
        "dispatch_note": "",
        "courier_partner": "",
        "tracking_awb": "",
        "estimated_delivery": "",
        "tracking_history": [
            {"stage": order_status, "timestamp": datetime.now().isoformat(), "note": "Order placed"}
        ],
        "order_date": datetime.now().isoformat(),
        "status": order_status,
    }
    if isinstance(gift_options, dict) and gift_options:
        order["gift_options"] = gift_options

    orders.append(order)

    # Deduct inventory safely and sync products + orders + SQLite
    prev_stock = int(product.get("stock", 0) or 0)
    product["stock"] = prev_stock - quantity
    save_products(all_products)

    _write_orders(orders)
    sync_order_to_db(order)

    record_redemption(pricing, phone, order["order_id"], idempotency_key=clean_idem)

    try:
        from tools.inventory_tool import record_stock_movement

        record_stock_movement(
            product_id=product.get("id", ""),
            product_name=product.get("name", ""),
            delta=-quantity,
            stock_before=prev_stock,
            stock_after=product["stock"],
            reason="order_sale",
            reference_id=order["order_id"],
            actor=phone,
            dealer_id=pricing["dealer_id"],
        )
    except Exception:
        pass

    sheet_result = send_order_to_sheet(order)
    sheets_ok = isinstance(sheet_result, dict) and sheet_result.get("success") is True
    sheets_msg = (
        sheet_result.get("message", "Synced to Google Sheets.")
        if isinstance(sheet_result, dict)
        else "Unexpected Google Sheets response."
    )

    if sheets_ok:
        print("Order successfully synced to Google Sheets!")
    else:
        print("Google Sheets sync failed:", sheets_msg)

    return {
        **order,
        "sheets_sync": {
            "success": sheets_ok,
            "message": sheets_msg,
        },
    }


def get_customer_orders(customer_id, dealer_id=None):
    """Return only orders belonging to the specified customer phone number (and optional dealer)."""
    if not isinstance(customer_id, str) or not re.fullmatch(r"[6-9]\d{9}", customer_id.strip()):
        return []
    cid = customer_id.strip()
    orders = _load_orders()
    matched = [o for o in orders if str(o.get("phone", "")).strip() == cid]
    if dealer_id:
        target_did = get_active_dealer_id(dealer_id)
        matched = [o for o in matched if get_active_dealer_id(o.get("dealer_id")) == target_did]
    return matched


def get_order_status(customer_id, order_id="", dealer_id=None):
    orders = get_customer_orders(customer_id, dealer_id=dealer_id)
    if not orders:
        return {"success": True, "orders": [], "message": "No orders found for your mobile number."}

    if order_id and order_id.strip():
        target = order_id.strip().upper()
        matched = [o for o in orders if str(o.get("order_id", "")).upper() == target]
        if not matched:
            return {"success": False, "orders": [], "message": f"Order '{order_id}' was not found under your mobile number."}
        return {"success": True, "orders": matched}

    return {"success": True, "orders": list(reversed(orders))}


def apply_order_cancellation(order, orders_list, *, actor="system", role="system", reason="Order cancelled"):
    """Idempotently cancel an order, restore stock once, and revert coupon & loyalty once."""
    if not isinstance(order, dict):
        return {"success": False, "error": "Invalid order record."}

    oid = str(order.get("order_id", "")).strip()
    now = datetime.now().isoformat()

    # 1. Restore stock idempotently (match by product_id first, fallback to product_name)
    if not order.get("stock_restored"):
        products = load_products(include_drafts=True)
        oid_prod_id = str(order.get("product_id", "")).strip().lower()
        oid_prod_name = str(order.get("product_name", "")).strip().lower()
        order_did = get_active_dealer_id(order.get("dealer_id"))
        qty = max(0, int(order.get("quantity", 0) or 0))
        matched_prod = None
        if oid_prod_id:
            matched_prod = next(
                (p for p in products if str(p.get("id", "")).strip().lower() == oid_prod_id and get_active_dealer_id(p.get("dealer_id")) == order_did),
                None,
            )
        if not matched_prod and oid_prod_name:
            matched_prod = next(
                (p for p in products if str(p.get("name", "")).strip().lower() == oid_prod_name and get_active_dealer_id(p.get("dealer_id")) == order_did),
                None,
            )
        if matched_prod and qty > 0:
            before_stk = int(matched_prod.get("stock", 0) or 0)
            after_stk = before_stk + qty
            matched_prod["stock"] = after_stk
            save_products(products)
            order["stock_restored"] = True
            order["stock_restored_at"] = now
            try:
                from tools.inventory_tool import record_stock_movement

                record_stock_movement(
                    product_id=matched_prod.get("id", ""),
                    product_name=matched_prod.get("name", ""),
                    delta=qty,
                    stock_before=before_stk,
                    stock_after=after_stk,
                    reason="cancellation_restore",
                    reference_id=oid,
                    actor=actor,
                    dealer_id=order_did,
                )
            except Exception:
                pass
        elif qty == 0:
            order["stock_restored"] = True

    # 2. Revert coupon redemption idempotently
    if not order.get("coupon_reverted"):
        try:
            revert_order_redemption(oid)
            order["coupon_reverted"] = True
            order["coupon_reverted_at"] = now
        except Exception as exc:
            log_audit_event(actor, role, "coupon_reversal_error", oid, details=str(exc), status="error")

    # 3. Revert loyalty points idempotently
    if not order.get("loyalty_reverted"):
        try:
            revert_order_loyalty(order.get("phone", ""), oid, dealer_id=order.get("dealer_id"))
            order["loyalty_reverted"] = True
            order["loyalty_reverted_at"] = now
        except Exception as exc:
            log_audit_event(actor, role, "loyalty_reversal_error", oid, details=str(exc), status="error")

    # 4. Persist cancelled order state & sync SQLite
    order["status"] = "Cancelled"
    if not order.get("cancelled_at"):
        order["cancelled_at"] = now
    if not order.get("credit_note_number") and order.get("invoice_number"):
        try:
            from tools.gst_billing_tool import make_invoice_number

            biz_cfg = load_business_config()
            order["credit_note_number"] = make_invoice_number(
                biz_cfg.get("invoice_prefix", "TATHVA-INV"),
                dealer_id=order.get("dealer_id", "tathva_default"),
                doc_type="credit_note",
            )
            order["credit_note_date"] = now
        except Exception:
            pass
    order["cancelled_by"] = actor
    hist = order.setdefault("tracking_history", [])
    if not hist or hist[-1].get("stage") != "Cancelled":
        hist.append({"stage": "Cancelled", "timestamp": now, "note": reason or f"Cancelled by {actor}"})

    _write_orders(orders_list)
    sync_order_to_db(order)
    log_audit_event(actor, role, "cancel_order", oid, details=reason)
    return {"success": True, "order": order}


def cancel_customer_order(customer_id, order_id, customer_confirmed=False):
    """Cancel an un-dispatched customer order only after explicit confirmation."""
    if customer_confirmed is not True:
        return {"success": False, "message": "Explicit customer confirmation is required to cancel an order."}

    if not isinstance(customer_id, str) or not re.fullmatch(r"[6-9]\d{9}", customer_id.strip()):
        return {"success": False, "message": "Valid 10-digit customer mobile number is required."}

    cid = customer_id.strip()
    target_id = (order_id or "").strip().upper()
    orders = _load_orders()

    order = next(
        (o for o in orders if str(o.get("order_id", "")).upper() == target_id and str(o.get("phone", "")).strip() == cid),
        None,
    )
    if not order:
        return {"success": False, "message": "Order not found under your mobile number."}

    if str(order.get("status", "")).lower() == "cancelled":
        return {"success": False, "message": "This order is already cancelled."}

    dispatch = str(order.get("dispatch_status", "")).lower()
    if dispatch in ("dispatched", "out for delivery", "delivered") or str(order.get("status", "")).lower() in ("shipped", "delivered"):
        return {"success": False, "message": f"Order cannot be cancelled because it is already {order.get('dispatch_status') or order.get('status')}."}

    apply_order_cancellation(order, orders, actor=cid, role="customer", reason="Customer cancelled prior to dispatch")
    return {"success": True, "message": f"Order {order['order_id']} has been cancelled.", "order": order}

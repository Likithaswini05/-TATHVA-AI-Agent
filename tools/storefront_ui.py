import os
import re
import uuid
from contextlib import nullcontext

import streamlit as st

from tools.business_config import load_business_config
from tools.cart_tool import add_to_cart, clear_cart, remove_from_cart, view_cart
from tools.companion_ui import render_companion_page
from tools.customer_auth import (
    authenticate_customer_pin,
    get_otp_provider_status,
    has_customer_pin,
    logout_customer,
    mask_mobile,
    request_customer_otp,
    request_demo_customer_otp,
    resend_customer_otp,
    resend_demo_customer_otp,
    revoke_demo_mentor_unlock,
    set_customer_pin,
    verify_customer_otp,
    verify_customer_session,
    verify_demo_mentor_code,
)

_DEMO_SESSION_EXPLICIT_KEYS = (
    "cust_dev_otp_preview",
    "cust_demo_otp_preview",
    "cust_demo_otp_phone",
    "cust_demo_auth_phone",
    "cust_demo_auth_code",
    "cust_mentor_demo_unlocked",
    "cust_mentor_demo_code",
    "cust_mentor_demo_token",
    "cust_mentor_demo_code_input",
)


def clear_demo_auth_session_state(session_state=None) -> None:
    """Clear all mentor demo / OTP preview / unlock session keys without touching customer_auth_session."""
    state = st.session_state if session_state is None else session_state
    for key in list(state.keys()):
        if key in _DEMO_SESSION_EXPLICIT_KEYS or str(key).startswith(("cust_mentor_demo_", "cust_demo_otp_")):
            state.pop(key, None)
from tools.customer_memory import (
    get_customer_memory,
    get_delivery_address,
    save_delivery_address,
)
from tools.demo_data import DEMO_BOUTIQUE_CONFIG, build_fresh_demo_state
from tools.favourites_tool import (
    add_to_favourites,
    clear_favourites,
    remove_from_favourites,
    view_favourites,
)
from tools.location_tool import reverse_geocode, search_location
from tools.loyalty_tool import (
    apply_referral_code,
    get_customer_loyalty,
    record_order_loyalty_events,
    revert_order_loyalty,
    validate_loyalty_redemption,
)
from tools.abandoned_cart_tool import get_customer_reminder_consent, set_customer_reminder_consent
from tools.offers_tool import (
    calculate_delivery_charge,
    format_rule_summary,
    get_active_public_offers,
    get_available_public_coupons,
    record_redemption,
    revert_order_redemption,
    validate_and_price_order,
)
from tools.order_tool import cancel_customer_order, get_order_status, save_order
from tools.product_detail_ui import render_product_detail_page
from tools.product_schema import get_price_display
from tools.gst_billing_tool import generate_order_invoice_pdf_bytes
from tools.returns_tool import RETURN_REASONS, RETURN_TYPES, get_customer_returns, request_return_or_exchange
from tools.reviews_tool import get_product_reviews_summary
from tools.trend_advisor_tool import get_customer_fashion_recommendations, get_public_trending_products
from tools.product_tool import (
    get_product_by_identifier,
    get_similar_products,
    get_similar_products_in_list,
    load_products,
    search_products,
    search_products_in_list,
)
from tools.style_studio_tool import BASE_DIR, generate_many_looks
from tools.style_studio_ui import render_style_studio_page
from tools.ui_components import (
    render_geolocation_button,
    render_live_speech_button,
    render_voice_speaker,
)
from tools.voice_agent import (
    execute_pending_confirmation,
    run_assistant_turn,
    transcribe_audio,
)
from tools.wishlist_tool import (
    add_to_wishlist,
    clear_wishlist,
    remove_from_wishlist,
    view_wishlist,
)

NAV_PAGES = [
    "🏠 Home",
    "👗 Products",
    "✨ My Style Studio",
    "💫 Fashion Companion",
    "🎙️ TATHVA AI Voice",
    "🛍️ My Cart",
    "💖 Wishlist",
    "⭐ Favourites",
    "📦 Checkout",
    "🎁 Loyalty & Rewards",
]

COLOUR_HEX = {
    "royal blue": "#1E3A8A",
    "royal wine": "#6D1748",
    "vibrant pink": "#E94E91",
    "peacock teal": "#087E78",
    "antique gold": "#D6A63C",
    "pink": "#E94E91",
    "green": "#087E78",
    "wine": "#6D1748",
    "gold": "#D6A63C",
}

LIVE_STOREFRONT_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Playfair+Display:wght@500;600;700&family=Poppins:wght@300;400;500;600&display=swap');

:root {
    --royal-wine: #6D1748;
    --vibrant-pink: #E94E91;
    --antique-gold: #D6A63C;
    --peacock-teal: #087E78;
    --warm-ivory: #FAF6F0;
    --ivory-card: #FFFDF9;
}

html, body, [class*="css"] {
    font-family: 'Poppins', sans-serif;
    color: #000000 !important;
}

.stApp {
    background: linear-gradient(160deg, #FAF6F0 0%, #FFFDF9 55%, #FDF4F8 100%);
    color: #000000 !important;
}

h1, h2, h3, h4, h5, h6 {
    font-family: 'Playfair Display', serif !important;
    color: #000000 !important;
}

.stApp p,
.stApp span,
.stApp label,
.stApp li,
.stApp small,
.stMarkdown,
.stMarkdown p,
.stMarkdown span,
.stMarkdown li,
[data-testid="stMetricLabel"],
[data-testid="stMetricValue"],
[data-testid="stCaptionContainer"] {
    color: #000000 !important;
}

[data-testid="stSidebar"] {
    background: linear-gradient(180deg, #FFFDF9 0%, #FAF2EE 100%);
    border-right: 3px solid #D6A63C;
}

[data-testid="stSidebar"] * {
    color: #000000 !important;
}

.sidebar-brand {
    background: #FFFDF9;
    border: 2px solid #6D1748;
    border-top: 6px solid #D6A63C;
    border-radius: 16px;
    padding: 16px 12px;
    text-align: center;
    box-shadow: 0 4px 14px rgba(109, 23, 72, 0.08);
}

.sidebar-brand h1 {
    font-size: 26px !important;
    margin: 0 !important;
    letter-spacing: 2px;
}

.sidebar-brand .tagline {
    font-size: 12px;
    font-weight: 600;
    margin-top: 4px;
    color: #6D1748 !important;
}

.hero-frame {
    background: linear-gradient(125deg, #6D1748 0%, #E94E91 45%, #D6A63C 78%, #087E78 100%);
    padding: 4px;
    border-radius: 24px;
    margin-bottom: 24px;
    box-shadow: 0 12px 30px rgba(109, 23, 72, 0.14);
}

.hero-inner {
    background: linear-gradient(135deg, #FFFDF9 0%, #FAF6F0 70%, #FFF5F8 100%);
    border-radius: 20px;
    padding: 44px 36px;
    text-align: center;
}

.hero-kicker {
    display: inline-block;
    padding: 5px 14px;
    border-radius: 999px;
    border: 1px solid #D6A63C;
    background: #FAF6F0;
    font-size: 12px;
    font-weight: 600;
    letter-spacing: 1.4px;
    text-transform: uppercase;
    margin-bottom: 12px;
}

.hero-inner h1 {
    font-size: 46px !important;
    margin: 4px 0 10px 0 !important;
    letter-spacing: 1.5px;
}

.hero-inner p {
    font-size: 16px;
    max-width: 680px;
    margin: 0 auto;
    line-height: 1.6;
}

.section-title {
    font-family: 'Playfair Display', serif;
    font-size: 28px;
    font-weight: 700;
    color: #000000 !important;
    border-bottom: 2px solid #D6A63C;
    padding-bottom: 6px;
    margin: 12px 0 18px 0;
}

.couture-card {
    background: #FFFDF9;
    border: 1.5px solid #E6D2C4;
    border-top: 4px solid #6D1748;
    border-radius: 16px;
    padding: 20px;
    margin-bottom: 14px;
    box-shadow: 0 6px 18px rgba(109, 23, 72, 0.06);
}

.couture-card h3 {
    margin: 6px 0 8px 0 !important;
    font-size: 22px !important;
}

.category-pill {
    display: inline-block;
    background: #FAF6F0;
    border: 1px solid #D6A63C;
    border-radius: 999px;
    padding: 3px 11px;
    font-size: 11.5px;
    font-weight: 600;
}

.stock-pill {
    display: inline-block;
    background: #EDF8F7;
    border: 1px solid #087E78;
    border-radius: 999px;
    padding: 3px 11px;
    font-size: 11.5px;
    font-weight: 600;
    margin-left: 6px;
}

.stock-pill.low {
    background: #FFF2F7;
    border-color: #E94E91;
}

.price-tag {
    font-family: 'Playfair Display', serif;
    font-size: 24px;
    font-weight: 700;
    color: #000000 !important;
    margin: 8px 0;
}

.colour-dot {
    display: inline-block;
    width: 11px;
    height: 11px;
    border-radius: 50%;
    border: 1px solid #000000;
    vertical-align: middle;
    margin-right: 6px;
}

div.stButton > button,
div.stFormSubmitButton > button {
    background: linear-gradient(90deg, #6D1748, #E94E91);
    color: #FFFFFF !important;
    border: 1px solid #6D1748;
    border-radius: 10px;
    font-weight: 600;
    padding: 8px 16px;
    transition: all 0.2s ease;
}

div.stButton > button span,
div.stButton > button p,
div.stFormSubmitButton > button span,
div.stFormSubmitButton > button p {
    color: #FFFFFF !important;
}

div.stButton > button:hover,
div.stFormSubmitButton > button:hover {
    background: #087E78;
    border-color: #D6A63C;
    color: #FFFFFF !important;
}

div.stButton > button:disabled {
    opacity: 0.5;
}

.stTextInput input,
.stNumberInput input,
.stSelectbox div[data-baseweb="select"],
.stTextArea textarea {
    background-color: #FFFFFF !important;
    color: #000000 !important;
    border-radius: 10px !important;
}

div[data-testid="stMetric"] {
    background: #FFFDF9;
    padding: 14px;
    border-radius: 14px;
    border: 1.5px solid #D6A63C;
}

hr {
    border-color: #E6D2C4;
}

.assistant-banner {
    background: #FFFDF9;
    border: 1.5px solid #D6A63C;
    border-left: 5px solid #087E78;
    border-radius: 14px;
    padding: 14px 18px;
    margin-bottom: 14px;
}

.confirm-box {
    background: #FFF8EC;
    border: 2px solid #D6A63C;
    border-left: 6px solid #6D1748;
    border-radius: 14px;
    padding: 16px;
    margin: 12px 0;
}
</style>
"""

DEMO_STOREFRONT_SCOPED_CSS = """
<style>
.hero-frame {
    background: linear-gradient(125deg, #6D1748 0%, #E94E91 45%, #D6A63C 78%, #087E78 100%);
    padding: 4px;
    border-radius: 22px;
    margin-bottom: 20px;
}
.hero-inner {
    background: #FFFDF9;
    border-radius: 18px;
    padding: 30px 24px;
    text-align: center;
}
.hero-kicker {
    display: inline-block;
    padding: 4px 13px;
    border-radius: 999px;
    border: 1px solid #D6A63C;
    background: #FAF6F0;
    color: #6D1748 !important;
    font-size: 11.5px;
    font-weight: 700;
    letter-spacing: 1.2px;
    text-transform: uppercase;
    margin-bottom: 8px;
}
.hero-inner h1 {
    font-size: 34px !important;
    color: #111827 !important;
    margin: 4px 0 8px 0 !important;
}
.hero-inner p {
    font-size: 14.5px;
    color: #1F2937 !important;
    max-width: 680px;
    margin: 0 auto;
}
.couture-card {
    background: #FFFDF9;
    border: 1.5px solid #E6D2C4;
    border-top: 4px solid #6D1748;
    border-radius: 14px;
    padding: 16px;
    margin-bottom: 12px;
}
.category-pill {
    display: inline-block;
    background: #FAF6F0;
    border: 1px solid #D6A63C;
    color: #111827 !important;
    border-radius: 999px;
    padding: 2px 10px;
    font-size: 11px;
    font-weight: 600;
}
.stock-pill {
    display: inline-block;
    background: #EDF8F7;
    border: 1px solid #087E78;
    color: #111827 !important;
    border-radius: 999px;
    padding: 2px 10px;
    font-size: 11px;
    font-weight: 600;
    margin-left: 4px;
}
.stock-pill.low {
    background: #FFF2F7;
    border-color: #E94E91;
}
.price-tag {
    font-size: 22px;
    font-weight: 700;
    color: #172554 !important;
    margin: 6px 0;
}
.colour-dot {
    display: inline-block;
    width: 11px;
    height: 11px;
    border-radius: 50%;
    border: 1px solid #000000;
    vertical-align: middle;
    margin-right: 6px;
}
.assistant-banner {
    background: #FFFDF9;
    border: 1.5px solid #D6A63C;
    border-left: 5px solid #087E78;
    border-radius: 12px;
    padding: 12px 16px;
    margin-bottom: 12px;
}
.demo-browser-bar {
    background: #FFFFFF;
    border: 1.5px solid #D6A63C;
    border-radius: 10px;
    padding: 8px 14px;
    margin-bottom: 12px;
    display: flex;
    justify-content: space-between;
    align-items: center;
    font-size: 13px;
}
.demo-mobile-pill {
    background: #4A1235;
    color: #FFFFFF !important;
    border-radius: 16px 16px 0 0;
    padding: 6px 12px;
    text-align: center;
    font-size: 12px;
    font-weight: 600;
}
</style>
"""


def money(value):
    try:
        return f"₹{float(value):,.2f}"
    except (ValueError, TypeError):
        return "₹0.00"


def get_product_value(product, *keys, default=""):
    for key in keys:
        if key in product and product[key] is not None:
            return product[key]
    return default


def valid_phone(phone):
    return bool(re.fullmatch(r"[6-9]\d{9}", (phone or "").strip()))


def colour_swatch(colour_name):
    hex_code = COLOUR_HEX.get((colour_name or "").strip().lower(), "#D6A63C")
    return f'<span class="colour-dot" style="background:{hex_code};"></span>'


def show_result(result, success_message):
    if isinstance(result, dict):
        if result.get("error"):
            st.error(result["error"])
            return False
        if result.get("success") is False:
            st.error(result.get("message", "Operation failed."))
            return False
        st.success(result.get("message", success_message))
        return True
    st.success(success_message)
    return True


def _demo_find_product(demo_state, identifier):
    target = str(identifier or "").strip().lower()
    for p in demo_state.get("products", []):
        if str(p.get("id", "")).lower() == target or str(p.get("name", "")).lower() == target:
            return p
    return None


def _demo_add_to_cart(demo_state, _cid, product_name, size, quantity):
    prod = _demo_find_product(demo_state, product_name)
    if not prod:
        return {"success": False, "message": "Demo product not found."}
    qty = max(1, int(quantity or 1))
    price = float(prod.get("price", 0))
    for item in demo_state["cart"]:
        if item["product_name"] == prod["name"] and item["size"] == size:
            item["quantity"] += qty
            item["subtotal"] = round(item["quantity"] * price, 2)
            return {"success": True, "message": f"[DEMO] Updated {prod['name']} ({size}) in Demo Cart."}
    demo_state["cart"].append(
        {
            "product_name": prod["name"],
            "size": size,
            "quantity": qty,
            "unit_price": price,
            "subtotal": round(qty * price, 2),
        }
    )
    return {"success": True, "message": f"[DEMO] Added {prod['name']} ({size}) to Demo Cart."}


def _demo_add_to_wishlist(demo_state, _cid, product_name):
    prod = _demo_find_product(demo_state, product_name)
    if not prod:
        return {"success": False, "message": "Demo product not found."}
    if any(i["product_name"] == prod["name"] for i in demo_state["wishlist"]):
        return {"success": True, "message": f"[DEMO] {prod['name']} is already in Demo Wishlist."}
    demo_state["wishlist"].append(
        {
            "product_name": prod["name"],
            "category": prod.get("category", "Fashion"),
            "colour": prod.get("color", "Classic"),
            "price": prod.get("price", 0),
        }
    )
    return {"success": True, "message": f"[DEMO] Saved {prod['name']} to Demo Wishlist."}


def _demo_add_to_favourites(demo_state, _cid, product_name):
    prod = _demo_find_product(demo_state, product_name)
    if not prod:
        return {"success": False, "message": "Demo product not found."}
    if any(i["product_name"] == prod["name"] for i in demo_state["favourites"]):
        return {"success": True, "message": f"[DEMO] {prod['name']} is already in Demo Favourites."}
    demo_state["favourites"].append(
        {
            "product_name": prod["name"],
            "category": prod.get("category", "Fashion"),
            "colour": prod.get("color", "Classic"),
            "price": prod.get("price", 0),
        }
    )
    return {"success": True, "message": f"[DEMO] Added {prod['name']} to Demo Favourites."}


def _demo_place_order(
    demo_state,
    customer_name,
    phone,
    house,
    street,
    city,
    state,
    pincode,
    product_name,
    size,
    quantity,
    payment_method,
    upi_ref="",
    coupon_code="",
    idempotency_key="",
):
    clean_idem = str(idempotency_key or "").strip()
    if clean_idem:
        dup = next(
            (o for o in demo_state.get("orders", []) if o.get("idempotency_key") == clean_idem and "cancelled" not in str(o.get("status", "")).lower()),
            None,
        )
        if dup:
            return {**dup, "idempotent_replay": True}

    prod = _demo_find_product(demo_state, product_name)
    if not prod:
        return {"error": "Demo product not found."}

    pricing = validate_and_price_order(
        prod,
        int(quantity),
        customer_id=phone.strip(),
        coupon_code=coupon_code,
        dealer_id=DEMO_BOUTIQUE_CONFIG["dealer_id"],
        offers_store=demo_state.get("offers_store"),
        business_config=DEMO_BOUTIQUE_CONFIG,
    )
    if not pricing.get("success"):
        return {"error": pricing.get("error", "Coupon validation failed.")}

    oid = f"DEMO-ORD-{100 + len(demo_state['orders']) + 1}"
    if int(prod.get("stock", 0)) >= int(quantity):
        prod["stock"] = int(prod["stock"]) - int(quantity)
    order = {
        "order_id": oid,
        "dealer_id": pricing["dealer_id"],
        "customer_name": f"[DEMO] {customer_name.strip()}",
        "customer": f"[DEMO] {customer_name.strip()}",
        "phone": phone.strip(),
        "product_name": prod["name"],
        "product": prod["name"],
        "size": size,
        "quantity": int(quantity),
        "unit_price": pricing["unit_price"],
        "subtotal": pricing["subtotal"],
        "discount_amount": pricing["discount_amount"],
        "discount_label": pricing["discount_label"],
        "applied_coupon_code": pricing["applied_coupon_code"],
        "applied_offer_id": pricing["applied_offer_id"],
        "delivery_charge": pricing["delivery_charge"],
        "total_price": pricing["final_total"],
        "total": pricing["final_total"],
        "idempotency_key": clean_idem,
        "payment_method": "Direct UPI" if payment_method == "UPI" else "COD",
        "upi_transaction_ref": upi_ref.strip() if payment_method == "UPI" else "",
        "payment_status": "Pending Manual Verification (Demo)" if payment_method == "UPI" else "Cash on Delivery (Demo)",
        "status": "Placed (Demo)",
        "dispatch_status": "Awaiting Demo Verification" if payment_method == "UPI" else "Simulated Ready to Pack",
        "dispatch_note": "Simulated only — no real order created",
        "delivery_address": {
            "house_number": house,
            "street": street,
            "city": city,
            "state": state,
            "pincode": pincode,
        },
    }
    demo_state["orders"].insert(0, order)
    record_redemption(pricing, phone.strip(), oid, idempotency_key=clean_idem, offers_store=demo_state.get("offers_store"))
    return order


def render_customer_storefront(
    *,
    demo_mode=False,
    viewport_mode="Desktop View",
    on_demo_voice_fn=None,
    on_demo_studio_fn=None,
    on_open_owner_demo_fn=None,
):
    """Render either the live customer storefront (streamlit_app.py) or an isolated DEMO instance (sales_app.py)."""
    if demo_mode:
        if "demo_state" not in st.session_state:
            st.session_state["demo_state"] = build_fresh_demo_state()
        ds = st.session_state["demo_state"]
        st.markdown(DEMO_STOREFRONT_SCOPED_CSS, unsafe_allow_html=True)
    else:
        ds = None
        st.markdown(LIVE_STOREFRONT_CSS, unsafe_allow_html=True)

    key_ns = "demo_store" if demo_mode else ""

    def _k(name):
        return f"{key_ns}_{name}" if key_ns else name

    # ============================================================
    # NAVIGATION & STATE INIT
    # ============================================================
    if not demo_mode:
        if st.session_state.get("pending_nav_page") in NAV_PAGES:
            st.session_state["nav_page"] = st.session_state.pop("pending_nav_page")
        else:
            st.session_state.pop("pending_nav_page", None)

        if "pending_category_filter" in st.session_state:
            pending_cat = st.session_state.pop("pending_category_filter")
            if pending_cat is not None:
                st.session_state["product_category_filter"] = pending_cat

        for st_key, st_default in (
            ("nav_page", "🏠 Home"),
            ("product_category_filter", "All"),
            ("selected_product_id", None),
            ("voice_chat_display", []),
            ("voice_agent_history", []),
            ("voice_last_products", []),
            ("voice_pending_action", None),
            ("last_processed_audio_hash", None),
            ("last_processed_speech_ts", None),
            ("last_geo_ts", None),
            ("geo_search_results", []),
            ("addr_loaded_for", None),
            ("detected_coords", None),
        ):
            if st_key not in st.session_state:
                st.session_state[st_key] = st_default

        def go_to_page(target_page, category=None, product_id=None):
            st.session_state["pending_nav_page"] = target_page
            if category is not None:
                st.session_state["pending_category_filter"] = category
            st.session_state["selected_product_id"] = product_id
            st.rerun()
    else:
        if "demo_addr_loaded" not in st.session_state:
            sa = ds["saved_address"]
            st.session_state["demo_store_chk_name"] = sa["customer_name"]
            st.session_state["demo_store_chk_house"] = sa["house_number"]
            st.session_state["demo_store_chk_street"] = sa["street"]
            st.session_state["demo_store_chk_city"] = sa["city"]
            st.session_state["demo_store_chk_state"] = sa["state"]
            st.session_state["demo_store_chk_pincode"] = sa["pincode"]
            st.session_state["demo_store_chk_formatted"] = sa["formatted_address"]
            st.session_state["demo_addr_loaded"] = True

        def go_to_page(target_page, category=None, product_id=None):
            ds["store_page"] = target_page
            if category is not None:
                ds["store_category"] = category
                st.session_state["demo_store_cat_filter"] = category
            ds["store_product_id"] = product_id
            st.rerun()

    # ============================================================
    # DATA BACKEND ADAPTER (LIVE VS ISOLATED DEMO)
    # ============================================================
    if not demo_mode:
        biz_cfg = load_business_config()
        BIZ_NAME = biz_cfg.get("business_name", "TATHVA")
        BIZ_SUB = biz_cfg.get("sub_tagline", "Royal Indian Couture")
        BIZ_LOGO = biz_cfg.get("logo_path", "")

        def safe_load_products():
            try:
                products = load_products()
                return products if isinstance(products, list) else []
            except Exception as exc:
                st.error(f"Could not load product catalogue: {exc}")
                return []

        def get_product(pid):
            return get_product_by_identifier(pid)

        def filter_catalogue(**kwargs):
            return search_products(**kwargs)

        def get_similar(prod, limit=3):
            return get_similar_products(prod, limit=limit)

        def safe_cart(cid):
            if not valid_phone(cid):
                return {"success": False, "items": [], "total": 0}
            try:
                res = view_cart(cid)
                return res if isinstance(res, dict) else {"success": False, "items": [], "total": 0}
            except Exception as exc:
                st.error(f"Cart error: {exc}")
                return {"success": False, "items": [], "total": 0}

        def safe_wishlist(cid):
            if not valid_phone(cid):
                return {"success": False, "items": []}
            try:
                res = view_wishlist(cid)
                return res if isinstance(res, dict) else {"success": False, "items": []}
            except Exception as exc:
                st.error(f"Wishlist error: {exc}")
                return {"success": False, "items": []}

        def safe_favourites(cid):
            if not valid_phone(cid):
                return {"success": False, "items": []}
            try:
                res = view_favourites(cid)
                return res if isinstance(res, dict) else {"success": False, "items": []}
            except Exception as exc:
                st.error(f"Favourites error: {exc}")
                return {"success": False, "items": []}

        if BIZ_LOGO and (BASE_DIR / BIZ_LOGO).resolve().exists():
            st.sidebar.image(str((BASE_DIR / BIZ_LOGO).resolve()), width=140)

        st.sidebar.markdown(
            f"""
            <div class="sidebar-brand">
                <h1>👑 {BIZ_NAME}</h1>
                <div class="tagline">{BIZ_SUB}</div>
                <div style="font-size:11.5px; margin-top:4px;">AI Fashion Business Assistant</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        st.sidebar.divider()
        cust_session = st.session_state.get("customer_auth_session")
        is_cust_authed = verify_customer_session(cust_session)
        if not is_cust_authed and cust_session:
            st.session_state["customer_auth_session"] = None

        if is_cust_authed:
            customer_id = str(cust_session.get("customer_id", "")).strip()
            saved_profile_addr = get_delivery_address(customer_id)
            st.sidebar.success(f"🔓 Signed in: {mask_mobile(customer_id)}")
            if saved_profile_addr:
                st.sidebar.caption("Verified profile • Saved delivery address ready")
            else:
                st.sidebar.caption("Verified profile • Ready to shop")

            with st.sidebar.expander("🔐 Security PIN Settings", expanded=False):
                pin_label = "Change Security PIN" if has_customer_pin(customer_id) else "Set 4–8 Digit Security PIN"
                new_pin_1 = st.text_input(pin_label, type="password", max_chars=8, key="cust_pin_set_1")
                new_pin_2 = st.text_input("Confirm Security PIN", type="password", max_chars=8, key="cust_pin_set_2")
                if st.button("Save Security PIN", key="cust_pin_save_btn", use_container_width=True):
                    if new_pin_1 != new_pin_2:
                        st.sidebar.error("PIN entries do not match.")
                    else:
                        pin_res = set_customer_pin(customer_id, new_pin_1, auth_session=cust_session)
                        if pin_res.get("success"):
                            st.sidebar.success(pin_res["message"])
                        else:
                            st.sidebar.error(pin_res.get("error", "Could not save PIN."))

            if st.sidebar.button("🚪 Sign Out", key="cust_logout_btn", use_container_width=True):
                logout_customer(cust_session)
                revoke_demo_mentor_unlock()
                st.session_state["customer_auth_session"] = None
                clear_demo_auth_session_state()
                st.rerun()
        else:
            customer_id = ""
            st.sidebar.markdown("**🔐 Customer Sign-In Required**")
            st.sidebar.caption("Verify via OTP or PIN to access Cart, Orders, Addresses, Measurements & Wardrobe.")
            auth_tab_otp, auth_tab_pin = st.sidebar.tabs(["OTP Sign-In", "PIN Sign-In"])

            with auth_tab_otp:
                otp_phone = st.text_input(
                    "Mobile Number (+91 or 10 digits)",
                    placeholder="+919876543210 or 9876543210",
                    max_chars=14,
                    key="cust_auth_otp_phone",
                ).strip()
                prov_info = get_otp_provider_status()
                if prov_info.get("msg91_configured"):
                    st.caption("SMS OTP active via MSG91 (+91 India).")
                elif not prov_info["provider_configured"]:
                    if prov_info["dev_mode_enabled"]:
                        st.warning("DEV-ONLY AUTH MODE active (`TATHVA_DEV_AUTH_MODE=1`). Do not enable in production.")
                    else:
                        st.info("No live OTP provider configured. Sign in with your PIN or configure MSG91 / OTP provider.")

                otp_b1, otp_b2 = st.columns(2)
                with otp_b1:
                    send_clicked = st.button("Send OTP", key="cust_send_otp_btn", use_container_width=True)
                with otp_b2:
                    resend_clicked = st.button("Resend OTP", key="cust_resend_otp_btn", use_container_width=True)

                if send_clicked:
                    otp_req = request_customer_otp(otp_phone)
                    if otp_req.get("success"):
                        st.session_state["cust_otp_pending_phone"] = otp_phone
                        if otp_req.get("dev_mode") and otp_req.get("dev_otp_preview"):
                            st.session_state["cust_dev_otp_preview"] = otp_req["dev_otp_preview"]
                        else:
                            st.session_state.pop("cust_dev_otp_preview", None)
                        st.success(otp_req.get("message", "OTP sent."))
                    else:
                        st.session_state.pop("cust_dev_otp_preview", None)
                        st.error(otp_req.get("error", "Could not send OTP."))

                if resend_clicked:
                    target_resend = otp_phone or st.session_state.get("cust_otp_pending_phone", "")
                    res_req = resend_customer_otp(target_resend)
                    if res_req.get("success"):
                        st.session_state["cust_otp_pending_phone"] = target_resend
                        if res_req.get("dev_mode") and res_req.get("dev_otp_preview"):
                            st.session_state["cust_dev_otp_preview"] = res_req["dev_otp_preview"]
                        else:
                            st.session_state.pop("cust_dev_otp_preview", None)
                        st.success(res_req.get("message", "OTP resent."))
                    else:
                        st.error(res_req.get("error", "Could not resend OTP."))

                if st.session_state.get("cust_dev_otp_preview") and prov_info.get("dev_mode_enabled"):
                    st.info(f"[DEV ONLY] OTP: `{st.session_state['cust_dev_otp_preview']}`")

                otp_code = st.text_input("Enter 6-Digit OTP", max_chars=8, key="cust_auth_otp_code").strip()
                if st.button("Verify OTP & Sign In", key="cust_verify_otp_btn", type="primary", use_container_width=True):
                    target_ph = otp_phone or st.session_state.get("cust_otp_pending_phone", "")
                    v_res = verify_customer_otp(target_ph, otp_code)
                    if v_res.get("success"):
                        st.session_state["customer_auth_session"] = v_res["session"]
                        clear_demo_auth_session_state()
                        st.success("Verified! Signing in...")
                        st.rerun()
                    else:
                        st.error(v_res.get("error", "OTP verification failed."))

                if prov_info.get("demo_otp_enabled"):
                    with st.expander("🎓 Mentor Demo OTP Mode", expanded=bool(st.session_state.get("cust_mentor_demo_unlocked"))):
                        if not st.session_state.get("cust_mentor_demo_unlocked"):
                            st.caption(
                                "Controlled demonstration mode for mentors. "
                                "Enter the mentor access code to test OTP login without sending real SMS."
                            )
                            mentor_code_input = st.text_input(
                                "Mentor Access Code",
                                type="password",
                                key="cust_mentor_demo_code_input",
                            ).strip()
                            if st.button("Unlock Mentor Demo", key="cust_unlock_demo_btn", use_container_width=True):
                                m_chk = verify_demo_mentor_code(mentor_code_input)
                                if m_chk.get("success"):
                                    st.session_state["cust_mentor_demo_unlocked"] = True
                                    st.session_state["cust_mentor_demo_token"] = m_chk.get("demo_unlock_token", "")
                                    st.session_state.pop("cust_mentor_demo_code_input", None)
                                    st.session_state.pop("cust_mentor_demo_code", None)
                                    st.rerun()
                                else:
                                    st.error(m_chk.get("error", "Invalid demonstration access code. Please try again."))
                        else:
                            st.warning("Mentor Demo OTP Mode active (local 6-digit OTP; no MSG91 SMS sent).")
                            if st.button("Lock Mentor Demo", key="cust_lock_demo_btn", use_container_width=True):
                                revoke_demo_mentor_unlock()
                                clear_demo_auth_session_state()
                                st.rerun()

                            demo_phone = st.text_input(
                                "Demo Mobile Number (+91 or 10 digits)",
                                placeholder="+919876543210 or 9876543210",
                                max_chars=14,
                                key="cust_demo_auth_phone",
                            ).strip()
                            mentor_token = st.session_state.get("cust_mentor_demo_token", "")
                            d_b1, d_b2 = st.columns(2)
                            with d_b1:
                                demo_send_clicked = st.button("Generate Demo OTP", key="cust_demo_send_btn", use_container_width=True)
                            with d_b2:
                                demo_resend_clicked = st.button("Resend Demo OTP", key="cust_demo_resend_btn", use_container_width=True)

                            if demo_send_clicked:
                                d_req = request_demo_customer_otp(demo_phone, mentor_token)
                                if d_req.get("success"):
                                    st.session_state["cust_demo_otp_phone"] = demo_phone
                                    st.session_state["cust_demo_otp_preview"] = d_req.get("demo_otp_preview", "")
                                    st.success(d_req.get("message", "Demo OTP generated."))
                                else:
                                    if d_req.get("demo_mode") is False:
                                        clear_demo_auth_session_state()
                                    else:
                                        st.session_state.pop("cust_demo_otp_preview", None)
                                    st.error(d_req.get("error", "Could not generate demo OTP."))

                            if demo_resend_clicked:
                                target_demo_resend = demo_phone or st.session_state.get("cust_demo_otp_phone", "")
                                d_res = resend_demo_customer_otp(target_demo_resend, mentor_token)
                                if d_res.get("success"):
                                    st.session_state["cust_demo_otp_phone"] = target_demo_resend
                                    st.session_state["cust_demo_otp_preview"] = d_res.get("demo_otp_preview", "")
                                    st.success(d_res.get("message", "Demo OTP regenerated."))
                                else:
                                    if d_res.get("demo_mode") is False:
                                        clear_demo_auth_session_state()
                                    st.error(d_res.get("error", "Could not resend demo OTP."))

                            if st.session_state.get("cust_demo_otp_preview"):
                                st.info(f"[MENTOR DEMO OTP] Code: `{st.session_state['cust_demo_otp_preview']}`")

                            demo_otp_code = st.text_input("Enter Demo 6-Digit OTP", max_chars=8, key="cust_demo_auth_code").strip()
                            if st.button("Verify Demo OTP & Sign In", key="cust_demo_verify_btn", type="primary", use_container_width=True):
                                target_demo_ph = demo_phone or st.session_state.get("cust_demo_otp_phone", "")
                                dv_res = verify_customer_otp(target_demo_ph, demo_otp_code)
                                if dv_res.get("success"):
                                    st.session_state["customer_auth_session"] = dv_res["session"]
                                    revoke_demo_mentor_unlock()
                                    clear_demo_auth_session_state()
                                    st.success("Demo OTP verified! Signing in...")
                                    st.rerun()
                                else:
                                    st.error(dv_res.get("error", "Demo OTP verification failed."))

            with auth_tab_pin:
                pin_phone = st.text_input(
                    "Mobile Number (+91 or 10 digits)",
                    placeholder="+919876543210 or 9876543210",
                    max_chars=14,
                    key="cust_auth_pin_phone",
                ).strip()
                pin_val = st.text_input("Security PIN", type="password", max_chars=8, key="cust_auth_pin_val").strip()
                if st.button("Sign In with PIN", key="cust_verify_pin_btn", type="primary", use_container_width=True):
                    p_res = authenticate_customer_pin(pin_phone, pin_val)
                    if p_res.get("success"):
                        st.session_state["customer_auth_session"] = p_res["session"]
                        revoke_demo_mentor_unlock()
                        clear_demo_auth_session_state()
                        st.success("Signed in!")
                        st.rerun()
                    else:
                        st.error(p_res.get("error", "PIN sign-in failed."))

        st.sidebar.divider()
        cart_count = len(safe_cart(customer_id).get("items", [])) if is_cust_authed and valid_phone(customer_id) else 0
        wish_count = len(safe_wishlist(customer_id).get("items", [])) if is_cust_authed and valid_phone(customer_id) else 0
        fav_count = len(safe_favourites(customer_id).get("items", [])) if is_cust_authed and valid_phone(customer_id) else 0

        page = st.sidebar.radio(
            "Navigation",
            NAV_PAGES,
            key="nav_page",
            format_func=lambda p: (
                f"{p} ({cart_count})" if p == "🛍️ My Cart" and cart_count
                else f"{p} ({wish_count})" if p == "💖 Wishlist" and wish_count
                else f"{p} ({fav_count})" if p == "⭐ Favourites" and fav_count
                else p
            ),
        )
        st.sidebar.divider()
        st.sidebar.markdown(
            """
            **Quick Guide**
            - Browse **Products** by category or price
            - Speak in **English or తెలుగు** in **TATHVA AI Voice**
            - Use **Smart Delivery Location** at **Checkout**
            """
        )

        def require_customer():
            if not is_cust_authed or not customer_id or not valid_phone(customer_id):
                st.warning("🔐 Please sign in with OTP or PIN in the sidebar to access your private customer account.")
                return False
            return True

        cart_add_fn = add_to_cart
        cart_remove_fn = remove_from_cart
        cart_clear_fn = clear_cart
        wish_add_fn = add_to_wishlist
        wish_remove_fn = remove_from_wishlist
        wish_clear_fn = clear_wishlist
        fav_add_fn = add_to_favourites
        fav_remove_fn = remove_from_favourites
        fav_clear_fn = clear_favourites
        looks_fn = generate_many_looks
        active_offers_store = None
        active_dealer_id = biz_cfg.get("dealer_id")
        active_reviews_override = None
    else:
        biz_cfg = DEMO_BOUTIQUE_CONFIG
        BIZ_NAME = biz_cfg["business_name"]
        BIZ_SUB = biz_cfg["sub_tagline"]
        customer_id = "9000000001"
        active_offers_store = ds.get("offers_store")
        active_dealer_id = biz_cfg.get("dealer_id")
        active_reviews_override = ds.get("reviews")

        def safe_load_products():
            return ds.get("products", [])

        def get_product(pid):
            return _demo_find_product(ds, pid)

        def filter_catalogue(**kwargs):
            return search_products_in_list(ds.get("products", []), **kwargs)

        def get_similar(prod, limit=3):
            return get_similar_products_in_list(prod, ds.get("products", []), limit=limit)

        def safe_cart(_cid):
            items = ds.get("cart", [])
            return {"success": True, "items": items, "total": sum(float(i.get("subtotal", 0)) for i in items)}

        def safe_wishlist(_cid):
            return {"success": True, "items": ds.get("wishlist", [])}

        def safe_favourites(_cid):
            return {"success": True, "items": ds.get("favourites", [])}

        def require_customer():
            return True

        def cart_add_fn(cid, pname, size, qty):
            return _demo_add_to_cart(ds, cid, pname, size, qty)

        def cart_remove_fn(_cid, pname, size):
            ds["cart"] = [i for i in ds["cart"] if not (i["product_name"] == pname and i["size"] == size)]
            return {"success": True, "message": "[DEMO] Item removed from Demo Cart."}

        def cart_clear_fn(_cid):
            ds["cart"] = []
            return {"success": True, "message": "[DEMO] Demo Cart cleared."}

        def wish_add_fn(cid, pname):
            return _demo_add_to_wishlist(ds, cid, pname)

        def wish_remove_fn(_cid, pname):
            ds["wishlist"] = [i for i in ds["wishlist"] if i["product_name"] != pname]
            return {"success": True, "message": "[DEMO] Removed from Demo Wishlist."}

        def wish_clear_fn(_cid):
            ds["wishlist"] = []
            return {"success": True, "message": "[DEMO] Demo Wishlist cleared."}

        def fav_add_fn(cid, pname):
            return _demo_add_to_favourites(ds, cid, pname)

        def fav_remove_fn(_cid, pname):
            ds["favourites"] = [i for i in ds["favourites"] if i["product_name"] != pname]
            return {"success": True, "message": "[DEMO] Removed from Demo Favourites."}

        def fav_clear_fn(_cid):
            ds["favourites"] = []
            return {"success": True, "message": "[DEMO] Demo Favourites cleared."}

        def looks_fn(pname):
            return generate_many_looks(pname, products=ds.get("products", []))

        page = ds.get("store_page", "🏠 Home")

    # ============================================================
    # PRODUCT ACTIONS HELPER
    # ============================================================
    def render_product_actions(product, key_prefix):
        name = product.get("name", "Unknown Product")
        stock = int(product.get("stock", 0) or 0)
        sizes = product.get("sizes", [])

        if not sizes:
            st.warning("No sizes listed for this product.")
            return
        if stock <= 0:
            st.error("Currently out of stock.")
            return

        c_size, c_qty = st.columns([2, 1])
        with c_size:
            selected_size = st.selectbox("Size", sizes, key=_k(f"{key_prefix}_size_{name}"))
        with c_qty:
            quantity = st.number_input(
                "Qty",
                min_value=1,
                max_value=max(1, stock),
                value=1,
                step=1,
                key=_k(f"{key_prefix}_qty_{name}"),
            )

        b1, b2, b3 = st.columns([2, 1, 1])
        with b1:
            if st.button("🛍️ Add to Cart", key=_k(f"{key_prefix}_cart_{name}"), type="primary", use_container_width=True):
                if require_customer():
                    res = cart_add_fn(customer_id, name, selected_size, int(quantity))
                    show_result(res, f"{name} added to cart!")
        with b2:
            if st.button("💖 Wish", key=_k(f"{key_prefix}_wish_{name}"), use_container_width=True):
                if require_customer():
                    res = wish_add_fn(customer_id, name)
                    show_result(res, f"{name} added to wishlist!")
        with b3:
            if st.button("⭐ Fav", key=_k(f"{key_prefix}_fav_{name}"), use_container_width=True):
                if require_customer():
                    res = fav_add_fn(customer_id, name)
                    show_result(res, f"{name} added to favourites!")

    # ============================================================
    # DEMO VIEWPORT FRAME & STOREFRONT NAV BAR (DEMO MODE ONLY)
    # ============================================================
    viewport_ctx = nullcontext()
    if demo_mode:
        cart_n = len(ds.get("cart", []))
        wish_n = len(ds.get("wishlist", []))
        fav_n = len(ds.get("favourites", []))

        st.markdown(
            f"""
            <div class="demo-browser-bar">
                <span>🌐 <strong>Live Customer Storefront Preview</strong> · <code>{BIZ_NAME}</code></span>
                <span class="demo-badge">DEMO MODE · SAMPLE DATA ONLY · NO REAL PAYMENTS</span>
            </div>
            """,
            unsafe_allow_html=True,
        )

        # In-preview Storefront Navigation Bar
        nav_row1 = st.columns(5)
        store_nav_labels = [
            ("🏠 Home", "🏠 Home"),
            ("👗 Products", "👗 Products"),
            ("🎙️ TATHVA AI Voice", "🎙️ AI Voice"),
            ("✨ My Style Studio", "✨ Studio"),
            ("📦 Checkout", f"📦 Checkout ({len(ds['orders'])})"),
        ]
        for idx, (target_p, lbl) in enumerate(store_nav_labels):
            with nav_row1[idx]:
                is_cur = page == target_p
                if st.button(
                    lbl,
                    key=f"demo_snav_{idx}",
                    type="primary" if is_cur else "secondary",
                    use_container_width=True,
                ):
                    go_to_page(target_p)

        nav_row2 = st.columns([1.1, 1.1, 1.1, 1.2, 1.3])
        with nav_row2[0]:
            if st.button(f"🛍️ Cart ({cart_n})", key="demo_snav_cart", type="primary" if page == "🛍️ My Cart" else "secondary", use_container_width=True):
                go_to_page("🛍️ My Cart")
        with nav_row2[1]:
            if st.button(f"💖 Wishlist ({wish_n})", key="demo_snav_wish", type="primary" if page == "💖 Wishlist" else "secondary", use_container_width=True):
                go_to_page("💖 Wishlist")
        with nav_row2[2]:
            if st.button(f"⭐ Favourites ({fav_n})", key="demo_snav_fav", type="primary" if page == "⭐ Favourites" else "secondary", use_container_width=True):
                go_to_page("⭐ Favourites")
        with nav_row2[3]:
            if st.button("🎁 Rewards", key="demo_snav_loy", type="primary" if page == "🎁 Loyalty & Rewards" else "secondary", use_container_width=True):
                go_to_page("🎁 Loyalty & Rewards")
        with nav_row2[4]:
            if st.button("🔄 Reset Demo Store", key="demo_snav_reset", use_container_width=True):
                st.session_state["demo_state"] = build_fresh_demo_state()
                st.session_state.pop("demo_addr_loaded", None)
                st.rerun()

        if viewport_mode == "Mobile View":
            _, m_center, _ = st.columns([0.85, 1.45, 0.85])
            viewport_ctx = m_center

    # ============================================================
    # MAIN STOREFRONT CONTENT
    # ============================================================
    with viewport_ctx:
        if demo_mode and viewport_mode == "Mobile View":
            st.markdown('<div class="demo-mobile-pill">📱 Mobile Storefront Preview (~410px Viewport) · [DEMO]</div>', unsafe_allow_html=True)

        # ---------- HOME ----------
        if page == "🏠 Home":
            st.markdown(
                f"""
                <div class="hero-frame">
                    <div class="hero-inner">
                        <div class="hero-kicker">{BIZ_SUB}</div>
                        <h1>👑 {BIZ_NAME}</h1>
                        <p>
                            {biz_cfg.get('brand_tagline', 'Your Fashion Business. Reimagined with AI.')}
                            Discover signature silk sarees, festive Anarkalis, and everyday designer kurtis.
                        </p>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

            h1, h2, h3, h4 = st.columns(4)
            with h1:
                if st.button("👗 Explore All Couture", key=_k("home_all_btn"), type="primary", use_container_width=True):
                    go_to_page("👗 Products", category="All")
            with h2:
                if st.button("✨ My Style Studio", key=_k("home_studio_btn"), use_container_width=True):
                    go_to_page("✨ My Style Studio")
            with h3:
                if st.button("🎙️ Ask TATHVA AI (English / తెలుగు)", key=_k("home_voice_btn"), use_container_width=True):
                    go_to_page("🎙️ TATHVA AI Voice")
            with h4:
                if st.button("🛍️ Go to My Cart & Checkout", key=_k("home_cart_btn"), use_container_width=True):
                    go_to_page("🛍️ My Cart")

            st.markdown('<div class="section-title">Shop by Category</div>', unsafe_allow_html=True)
            products = safe_load_products()
            categories = ["All"] + sorted({p.get("category", "Fashion") for p in products if p.get("category")})
            for row_start in range(0, len(categories), 4):
                row_cats = categories[row_start:row_start + 4]
                cat_cols = st.columns(len(row_cats))
                for idx, cat in enumerate(row_cats):
                    with cat_cols[idx]:
                        if st.button(f"✨ {cat}", key=_k(f"home_cat_{cat}"), use_container_width=True):
                            go_to_page("👗 Products", category=cat)

            home_offers = get_active_public_offers(dealer_id=active_dealer_id, offers_store=active_offers_store)
            home_coupons = get_available_public_coupons(dealer_id=active_dealer_id, customer_id=customer_id, offers_store=active_offers_store)
            if home_offers or home_coupons:
                st.markdown('<div class="section-title">🎟️ Active Boutique Offers & Available Coupons</div>', unsafe_allow_html=True)
                oc_l, oc_r = st.columns(2)
                with oc_l:
                    st.markdown("**🏷️ Special Boutique Offers**")
                    if not home_offers:
                        st.caption("No automatic offers right now — check coupon codes on the right.")
                    for ho in home_offers[:4]:
                        st.info(f"**{ho.get('title')}** — {format_rule_summary(ho)}")
                with oc_r:
                    st.markdown("**🎫 Available Coupon Codes**")
                    if not home_coupons:
                        st.caption("No coupon codes active for your account right now.")
                    for hc in home_coupons[:4]:
                        with st.container(border=True):
                            st.markdown(f"**Code: `{hc['code']}`** — {hc.get('title')}")
                            st.caption(f"{format_rule_summary(hc)} | Valid till: {hc.get('expiry_date') or 'Open'}")

            st.markdown('<div class="section-title">Featured Designer Pieces</div>', unsafe_allow_html=True)
            with st.expander("✨ AI Fashion Stylist & Occasion Finder (In-Stock Only)", expanded=False):
                fc1, fc2, fc3, fc4 = st.columns(4)
                with fc1:
                    ai_occ = st.selectbox("Occasion", ["All", "Wedding", "Festive", "Party", "Casual"], key=_k("ai_occ_sel"))
                with fc2:
                    ai_seas = st.selectbox("Season", ["All", "Summer", "Winter", "Monsoon", "Festive"], key=_k("ai_seas_sel"))
                with fc3:
                    ai_col = st.text_input("Colour Preference", placeholder="e.g., Pink, Wine", key=_k("ai_col_inp"))
                with fc4:
                    ai_bgt = st.number_input("Max Budget (₹, 0 = Any)", min_value=0, value=0, step=500, key=_k("ai_bgt_inp"))
                if st.button("✨ Curate My Outfits", key=_k("ai_curate_btn"), type="primary"):
                    rec = get_customer_fashion_recommendations(
                        occasion="" if ai_occ == "All" else ai_occ,
                        season="" if ai_seas == "All" else ai_seas,
                        budget=ai_bgt if ai_bgt > 0 else None,
                        colour_preference=ai_col,
                        customer_id=customer_id,
                        dealer_id=active_dealer_id,
                        products_override=products,
                    )
                    st.markdown(rec.get("styling_advice", ""))
            if products:
                cols = st.columns(min(3, len(products)))
                for idx, product in enumerate(products[:3]):
                    colour = get_product_value(product, "color", "colour", default="Classic")
                    stock = int(product.get("stock", 0) or 0)
                    stock_cls = "stock-pill low" if stock <= 2 else "stock-pill"
                    stock_label = f"Only {stock} left" if 0 < stock <= 2 else (f"{stock} in stock" if stock > 0 else "Out of stock")
                    p_imgs = [im for im in (product.get("images") or []) if im.get("path") and (BASE_DIR / im["path"]).resolve().exists()]

                    with cols[idx]:
                        with st.container(border=True):
                            if p_imgs:
                                st.image(str((BASE_DIR / p_imgs[0]["path"]).resolve()), use_container_width=True)
                            st.markdown(
                                f"""
                                <div class="couture-card" style="margin-bottom:8px;">
                                    <span class="category-pill">{product.get('category', 'Fashion')}</span>
                                    <span class="{stock_cls}">{stock_label}</span>
                                    <h3>{product.get('name', 'Designer Piece')}</h3>
                                    <p>{colour_swatch(colour)}<strong>Colour:</strong> {colour}</p>
                                    <div class="price-tag">{money(product.get('price', 0))}</div>
                                    <p style="font-size:13.5px; min-height:44px;">{product.get('description', '')}</p>
                                </div>
                                """,
                                unsafe_allow_html=True,
                            )
                            h_b1, h_b2 = st.columns(2)
                            with h_b1:
                                if st.button(f"Shop {product.get('category', 'Item')}", key=_k(f"home_shop_{idx}"), use_container_width=True):
                                    go_to_page("👗 Products", category=product.get("category", "All"))
                            with h_b2:
                                if st.button("🔍 Full Details", key=_k(f"home_det_{idx}"), type="primary", use_container_width=True):
                                    go_to_page("👗 Products", product_id=product.get("id"))
            else:
                st.info("Your product catalogue is currently empty.")

            st.divider()
            p1, p2, p3 = st.columns(3)
            with p1:
                st.markdown("### 🎙️ Bilingual Voice Stylist")
                st.write("Shop hands-free with English, Telugu, or Hinglish voice commands powered by Groq AI.")
            with p2:
                st.markdown("### 📍 Smart Delivery Pinpoint")
                st.write("Use your current browser location or address search to auto-fill checkout.")
            with p3:
                st.markdown("### 👑 Verified Stock & Orders")
                st.write("Real-time inventory checks and explicit confirmation before every order.")

            trending_picks = get_public_trending_products(
                limit=3,
                dealer_id=active_dealer_id,
                products_override=ds.get("products") if demo_mode else None,
                orders_override=ds.get("orders") if demo_mode else None,
                wishlist_override={} if demo_mode else None,
            )
            if trending_picks:
                st.markdown('<div class="section-title">🔥 Trending in Boutique</div>', unsafe_allow_html=True)
                tcols = st.columns(len(trending_picks))
                for ti, tp_row in enumerate(trending_picks):
                    tp = tp_row["product"]
                    with tcols[ti]:
                        with st.container(border=True):
                            st.markdown(f"**{tp.get('name')}** · {tp.get('category')}")
                            st.caption(
                                f"Orders: {tp_row.get('units_sold', 0)} · Wishlist Saves: {tp_row.get('wishlist_saves', 0)}"
                            )
                            st.write(f"**{money(tp.get('price', 0))}**")
                            if st.button("View Trending Piece", key=_k(f"trend_{ti}_{tp['id']}"), use_container_width=True):
                                go_to_page("👗 Products", product_id=tp["id"])

            if products:
                st.markdown('<div class="section-title">New Arrivals</div>', unsafe_allow_html=True)
                newest = list(reversed(products))[:3]
                ncols = st.columns(len(newest))
                for ni, np in enumerate(newest):
                    with ncols[ni]:
                        with st.container(border=True):
                            n_imgs = [im for im in (np.get("images") or []) if im.get("path") and (BASE_DIR / im["path"]).resolve().exists()]
                            if n_imgs:
                                st.image(str((BASE_DIR / n_imgs[0]["path"]).resolve()), use_container_width=True)
                            st.markdown(f"**{np.get('name')}** · {np.get('category')}")
                            st.write(f"**{money(np.get('price', 0))}** · Colour: {np.get('color', 'Classic')}")
                            if st.button("🔍 View Details", key=_k(f"new_arr_{ni}_{np['id']}"), use_container_width=True):
                                go_to_page("👗 Products", product_id=np["id"])

            st.divider()
            with st.expander(f"ℹ️ About {BIZ_NAME} & Store Contact"):
                st.write(biz_cfg.get("about_boutique", ""))
                if biz_cfg.get("contact_phone") or biz_cfg.get("contact_email") or biz_cfg.get("address"):
                    st.write(
                        f"**Phone:** {biz_cfg.get('contact_phone') or 'N/A'} · "
                        f"**Email:** {biz_cfg.get('contact_email') or 'N/A'} · "
                        f"**Address:** {biz_cfg.get('address') or 'N/A'}"
                    )
                soc = biz_cfg.get("social_links") or {}
                if soc.get("instagram") or soc.get("facebook"):
                    st.write(f"**Instagram:** {soc.get('instagram') or '-'} · **Facebook:** {soc.get('facebook') or '-'}")

        # ---------- PRODUCTS & PDP ----------
        elif page == "👗 Products":
            selected_pid = ds.get("store_product_id") if demo_mode else st.session_state.get("selected_product_id")
            selected_prod_obj = get_product(selected_pid) if selected_pid else None

            if selected_prod_obj:
                render_product_detail_page(
                    selected_prod_obj,
                    customer_id=customer_id,
                    valid_phone_fn=valid_phone,
                    require_customer_fn=require_customer,
                    money_fn=money,
                    colour_swatch_fn=colour_swatch,
                    show_result_fn=show_result,
                    on_open_product_fn=lambda pid: go_to_page("👗 Products", product_id=pid),
                    on_back_fn=lambda: go_to_page("👗 Products", product_id=None),
                    on_open_consultation_fn=lambda: go_to_page("✨ My Style Studio"),
                    on_add_cart_fn=cart_add_fn,
                    on_add_wishlist_fn=wish_add_fn,
                    on_add_favourite_fn=fav_add_fn,
                    similar_products_fn=get_similar,
                    generate_looks_fn=looks_fn,
                    offers_store=active_offers_store,
                    dealer_id=active_dealer_id,
                    reviews_override=active_reviews_override,
                    preview_mode=False,
                    key_prefix=_k("pdp_cust"),
                )
            else:
                st.markdown('<div class="section-title">Explore Our Couture Collection 👗</div>', unsafe_allow_html=True)

                all_products = safe_load_products()
                categories = ["All"] + sorted({p.get("category", "Fashion") for p in all_products if p.get("category")})
                all_colours = ["All"] + sorted({p.get("color", "") for p in all_products if p.get("color")})
                all_fabrics = ["All"] + sorted({(p.get("fabric") or {}).get("fabric_name", "") for p in all_products if (p.get("fabric") or {}).get("fabric_name")})
                all_sizes = ["All", "XS", "S", "M", "L", "XL", "XXL", "Free Size"]

                f1, f2, f3 = st.columns([2, 1.2, 1.2])
                with f1:
                    keyword = st.text_input(
                        "Intelligent Search (English, తెలుగు, or Tenglish)",
                        placeholder="Try: Naaku 3000 lopu pink dresses chupinchu, Silk sarees under 7000",
                        key=_k("prod_kw"),
                    )
                with f2:
                    cat_key = _k("product_category_filter") if not demo_mode else "demo_store_cat_filter"
                    cur_cat = ds.get("store_category", "All") if demo_mode else st.session_state.get("product_category_filter", "All")
                    if cur_cat not in categories:
                        cur_cat = "All"
                    if cat_key not in st.session_state or st.session_state[cat_key] not in categories:
                        st.session_state[cat_key] = cur_cat
                    selected_cat = st.selectbox("Category", categories, key=cat_key)
                with f3:
                    price_cap_label = st.selectbox(
                        "Price Range",
                        ["All Prices", "Below ₹2,000", "Below ₹3,000", "Below ₹5,000", "Below ₹10,000", "Below ₹15,000"],
                        key=_k("prod_price_cap"),
                    )

                with st.expander("🎛️ Advanced Filters (Fabric, Colour, Size, Occasion, Work, Stitching, Availability)"):
                    af1, af2, af3, af4 = st.columns(4)
                    with af1:
                        sel_fabric = st.selectbox("Fabric Type", all_fabrics, key=_k("flt_fabric"))
                        sel_avail = st.selectbox("Availability", ["All", "In Stock", "Out of Stock"], key=_k("flt_avail"))
                    with af2:
                        sel_colour = st.selectbox("Colour", all_colours, key=_k("flt_colour"))
                        sel_stitch = st.selectbox("Stitching Type", ["All", "Stitched", "Unstitched", "Semi-stitched"], key=_k("flt_stitch"))
                    with af3:
                        sel_size = st.selectbox("Size", all_sizes, key=_k("flt_size"))
                        sel_work = st.text_input("Work Type", placeholder="e.g., Embroidered, Zari", key=_k("flt_work"))
                    with af4:
                        sel_occ = st.text_input("Occasion", placeholder="e.g., Wedding, Festive", key=_k("flt_occ"))
                        sel_style = st.text_input("Style / Silhouette", placeholder="e.g., Anarkali", key=_k("flt_style"))

                cap_map = {
                    "All Prices": None,
                    "Below ₹2,000": 2000,
                    "Below ₹3,000": 3000,
                    "Below ₹5,000": 5000,
                    "Below ₹10,000": 10000,
                    "Below ₹15,000": 15000,
                }
                max_price = cap_map[price_cap_label]

                try:
                    products = filter_catalogue(
                        keyword=keyword.strip(),
                        max_price=max_price,
                        category=selected_cat,
                        fabric=sel_fabric,
                        color=sel_colour,
                        size=sel_size,
                        occasion=sel_occ.strip() or None,
                        work_type=sel_work.strip() or None,
                        stitching_type=sel_stitch,
                        availability=sel_avail,
                        style=sel_style.strip() or None,
                    )
                except Exception as exc:
                    st.error(f"Product search failed: {exc}")
                    products = []

                if not products:
                    st.info("No matching products found. Try clearing filters or searching another keyword.")
                else:
                    st.caption(f"Showing **{len(products)}** designer piece(s)")
                    cols = st.columns(2)

                    for index, product in enumerate(products):
                        pid = product.get("id", f"idx_{index}")
                        name = product.get("name", "Unknown Product")
                        price = product.get("price", 0)
                        category = product.get("category", "Fashion")
                        colour = get_product_value(product, "color", "colour", default="Not specified")
                        description = product.get("description", "")
                        stock = int(product.get("stock", 0) or 0)
                        stock_cls = "stock-pill low" if stock <= 2 else "stock-pill"
                        stock_label = f"Only {stock} left" if 0 < stock <= 2 else (f"{stock} available" if stock > 0 else "Out of stock")
                        prod_imgs = [i for i in (product.get("images") or []) if i.get("path") and (BASE_DIR / i["path"]).resolve().exists()]

                        with cols[index % 2]:
                            with st.container(border=True):
                                if prod_imgs:
                                    st.image(str((BASE_DIR / prod_imgs[0]["path"]).resolve()), use_container_width=True)
                                p_offers = get_active_public_offers(dealer_id=active_dealer_id, product=product, offers_store=active_offers_store)
                                offer_pill_html = (
                                    f"<div><span class='category-pill'>🎟️ {p_offers[0].get('title')}</span></div>"
                                    if p_offers else ""
                                )
                                p_rev = get_product_reviews_summary(product_id=pid, product_name=name, dealer_id=active_dealer_id, reviews_override=active_reviews_override)
                                rev_pill_html = (
                                    f"<span class='category-pill'>★ {p_rev['average_rating']} ({p_rev['count']})</span>"
                                    if p_rev["count"] > 0 else ""
                                )
                                sell_p, orig_p, disc_p = get_price_display(product)
                                if disc_p > 0 and orig_p > sell_p:
                                    price_html = (
                                        f"<div class='price-tag'>{money(sell_p)} "
                                        f"<span style='font-size:14px; text-decoration:line-through; opacity:0.65;'>{money(orig_p)}</span> "
                                        f"<span class='stock-pill low'>{disc_p:.0f}% OFF</span></div>"
                                    )
                                else:
                                    price_html = f"<div class='price-tag'>{money(sell_p)}</div>"
                                st.markdown(
                                    f"""
                                    <div>
                                        <span class="category-pill">{category}</span>
                                        <span class="{stock_cls}">{stock_label}</span>
                                        {rev_pill_html}
                                    </div>
                                    {offer_pill_html}
                                    <h3 style="margin-top:8px;">👗 {name}</h3>
                                    <p>{colour_swatch(colour)}<strong>Colour:</strong> {colour}</p>
                                    {price_html}
                                    <p>{description}</p>
                                    """,
                                    unsafe_allow_html=True,
                                )
                                if st.button("🔍 View Full Details (Specs, Fabric & Size Guide)", key=_k(f"pdp_open_{pid}_{index}"), use_container_width=True):
                                    go_to_page("👗 Products", product_id=pid)
                                render_product_actions(product, key_prefix=f"prod_{index}")

        # ---------- TATHVA AI VOICE ----------
        elif page == "🎙️ TATHVA AI Voice":
            if demo_mode and on_demo_voice_fn:
                on_demo_voice_fn(in_storefront=True)
            else:
                st.markdown('<div class="section-title">🎙️ TATHVA AI Fashion & Voice Assistant</div>', unsafe_allow_html=True)
                st.markdown(
                    """
                    <div class="assistant-banner">
                        <strong>Speak or Type in English & తెలుగు (Telugu):</strong>
                        Ask for sarees, kurtis, prices, add items to your cart, or view your wishlist and cart.
                        Sensitive actions like clearing lists or placing orders always require your explicit confirmation.
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

                if not valid_phone(customer_id):
                    st.info("Tip: Enter your 10-digit mobile number in the sidebar so TATHVA can access your personal cart, wishlist, and saved address automatically.")

                def handle_assistant_query(query_text, source_label="Text"):
                    if not query_text or not query_text.strip():
                        return
                    cleaned = query_text.strip()
                    st.session_state["voice_chat_display"].append(
                        {"role": "user", "content": cleaned, "source": source_label}
                    )
                    with st.spinner("TATHVA is thinking..."):
                        res = run_assistant_turn(
                            st.session_state["voice_agent_history"],
                            cleaned,
                            customer_id=customer_id if valid_phone(customer_id) else "",
                            last_products=st.session_state["voice_last_products"],
                        )
                    st.session_state["voice_agent_history"] = res.get("history", [])
                    if res.get("products"):
                        st.session_state["voice_last_products"] = res["products"]
                    if res.get("pending_action"):
                        st.session_state["voice_pending_action"] = res["pending_action"]
                    st.session_state["voice_chat_display"].append(
                        {
                            "role": "assistant",
                            "content": res.get("reply", "How can I help?"),
                            "products": res.get("products", []),
                        }
                    )

                with st.container(border=True):
                    st.subheader("🎤 Voice Input & Playback (English, తెలుగు & Hinglish)")
                    vc1, vc2 = st.columns(2)
                    with vc1:
                        mute_voice = st.checkbox("🔇 Mute Voice Replies", value=False, key="voice_mute_tts")
                    with vc2:
                        auto_speak = st.checkbox("🔊 Auto-Speak AI Replies", value=False, key="voice_auto_tts")

                    v_left, v_right = st.columns([1.15, 1])
                    with v_left:
                        st.markdown("**Option A — Live Browser Microphone**")
                        speech_res = render_live_speech_button(key="tathva_live_mic")
                        if speech_res and getattr(speech_res, "speech", None):
                            payload = speech_res.speech
                            ts = payload.get("ts")
                            spoken = (payload.get("text") or "").strip()
                            if spoken and ts and ts != st.session_state["last_processed_speech_ts"]:
                                st.session_state["last_processed_speech_ts"] = ts
                                handle_assistant_query(spoken, source_label="Live Mic")
                                st.rerun()

                    with v_right:
                        st.markdown("**Option B — Voice Recorder (Groq Whisper)**")
                        lang_choice = st.selectbox(
                            "Recognition Language",
                            ["auto", "en", "te", "hi"],
                            format_func=lambda x: {
                                "auto": "Auto Detect (English + తెలుగు + Hinglish)",
                                "en": "English",
                                "te": "తెలుగు (Telugu)",
                                "hi": "Hinglish / हिन्दी",
                            }[x],
                            key="whisper_lang_mode",
                        )
                        audio_data = st.audio_input("Click microphone to record, click again to stop", key="tathva_audio_recorder")
                        if audio_data is not None:
                            raw_bytes = audio_data.getvalue()
                            audio_sig = (len(raw_bytes), hash(raw_bytes[:2048]))
                            if audio_sig != st.session_state["last_processed_audio_hash"]:
                                st.session_state["last_processed_audio_hash"] = audio_sig
                                with st.spinner("Listening & transcribing via Groq Whisper..."):
                                    tr = transcribe_audio(raw_bytes, filename=getattr(audio_data, "name", "voice.wav"), language_mode=lang_choice)
                                if tr.get("success"):
                                    st.success(f"Heard ({tr.get('language', 'auto')}): {tr['text']}")
                                    handle_assistant_query(tr["text"], source_label="Voice Audio")
                                    st.rerun()
                                else:
                                    st.error(tr.get("error", "Could not transcribe audio."))

                st.markdown("**Try Quick Voice / Chat Commands:**")
                examples = [
                    "Show me pink sarees.",
                    "Naaku green kurtis chupinchu.",
                    "Mujhe 3000 ke neeche dress dikhao.",
                    "Compare Designer Silk Saree and Anarkali Dress.",
                    "Where is my order?",
                    "Show my cart.",
                ]
                ex_cols = st.columns(3)
                for i, ex in enumerate(examples):
                    with ex_cols[i % 3]:
                        if st.button(f"💬 {ex}", key=f"ex_prompt_{i}", use_container_width=True):
                            handle_assistant_query(ex, source_label="Quick Prompt")
                            st.rerun()

                pending = st.session_state.get("voice_pending_action")
                if pending:
                    st.markdown(
                        f"""
                        <div class="confirm-box">
                            <h4 style="margin-top:0;">⚠️ Confirmation Required: {pending.get('label', 'Sensitive Action')}</h4>
                            <p style="margin-bottom:4px;">{pending.get('summary', '')}</p>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )
                    c_yes, c_no = st.columns(2)
                    with c_yes:
                        if st.button("✅ Confirm Action", key="confirm_pending_voice_action", use_container_width=True):
                            exec_res = execute_pending_confirmation(pending)
                            st.session_state["voice_pending_action"] = None
                            if exec_res.get("success"):
                                msg = exec_res.get("message", "Confirmed and completed.")
                                order = exec_res.get("order")
                                if isinstance(order, dict):
                                    sync = order.get("sheets_sync", {})
                                    if sync.get("success") is True:
                                        msg += " Google Sheets synced successfully."
                                    else:
                                        msg += f" Saved locally (Google Sheets sync failed: {sync.get('message', 'Unknown error')})."
                                st.session_state["voice_chat_display"].append({"role": "assistant", "content": f"✅ {msg}"})
                            else:
                                st.session_state["voice_chat_display"].append({"role": "assistant", "content": f"❌ {exec_res.get('message', 'Action failed.')}"})
                            st.rerun()
                    with c_no:
                        if st.button("❌ Cancel", key="cancel_pending_voice_action", use_container_width=True):
                            st.session_state["voice_pending_action"] = None
                            st.session_state["voice_chat_display"].append({"role": "assistant", "content": "Action cancelled. Nothing was changed."})
                            st.rerun()

                c_hist_hdr, c_hist_clr = st.columns([4, 1])
                with c_hist_hdr:
                    st.subheader("Conversation")
                with c_hist_clr:
                    if st.button("Clear Chat", use_container_width=True):
                        st.session_state["voice_chat_display"] = []
                        st.session_state["voice_agent_history"] = []
                        st.session_state["voice_last_products"] = []
                        st.session_state["voice_pending_action"] = None
                        st.rerun()

                for idx, msg in enumerate(st.session_state["voice_chat_display"]):
                    with st.chat_message("user" if msg["role"] == "user" else "assistant"):
                        if msg["role"] == "user" and msg.get("source"):
                            st.caption(f"Via {msg['source']}")
                        st.markdown(msg["content"])
                        shown = msg.get("products") or []
                        if shown:
                            pcols = st.columns(min(2, len(shown)))
                            for p_i, prod in enumerate(shown):
                                with pcols[p_i % 2]:
                                    with st.container(border=True):
                                        p_imgs = [im for im in (prod.get("images") or []) if im.get("path") and (BASE_DIR / im["path"]).resolve().exists()]
                                        if p_imgs:
                                            st.image(str((BASE_DIR / p_imgs[0]["path"]).resolve()), use_container_width=True)
                                        colour = get_product_value(prod, "color", "colour", default="Classic")
                                        st.markdown(
                                            f"**{prod.get('name')}** · {prod.get('category')}  \n"
                                            f"{money(prod.get('price', 0))} · Colour: {colour} · Stock: {prod.get('stock', 0)}"
                                        )
                                        if prod.get("id") and st.button("🔍 View Specs", key=f"chat_pdp_{idx}_{p_i}_{prod['id']}"):
                                            go_to_page("👗 Products", product_id=prod["id"])
                                        render_product_actions(prod, key_prefix=f"chat_{idx}_{p_i}")

                last_assistant = next((m for m in reversed(st.session_state["voice_chat_display"]) if m["role"] == "assistant"), None)
                if last_assistant:
                    render_voice_speaker(
                        last_assistant.get("content", ""),
                        muted=mute_voice,
                        auto_play=auto_speak,
                        speak_id=f"msg_{len(st.session_state['voice_chat_display'])}",
                        key="voice_assistant_tts",
                    )

                typed_msg = st.chat_input("Type in English, తెలుగు, or Hinglish (e.g., Naaku green kurtis chupinchu)...")
                if typed_msg:
                    handle_assistant_query(typed_msg, source_label="Text Chat")
                    st.rerun()

        # ---------- MY STYLE STUDIO ----------
        elif page == "✨ My Style Studio":
            if demo_mode and on_demo_studio_fn:
                on_demo_studio_fn()
            else:
                render_style_studio_page(
                    customer_id=customer_id,
                    valid_phone_fn=valid_phone,
                    require_customer_fn=require_customer,
                    safe_load_products_fn=safe_load_products,
                    money_fn=money,
                    colour_swatch_fn=colour_swatch,
                    show_result_fn=show_result,
                    render_product_actions_fn=render_product_actions,
                )

        # ---------- FASHION COMPANION ----------
        elif page == "💫 Fashion Companion":
            if demo_mode and on_demo_studio_fn:
                on_demo_studio_fn()
            else:
                render_companion_page(
                    customer_id=customer_id,
                    valid_phone_fn=valid_phone,
                    require_customer_fn=require_customer,
                    safe_load_products_fn=safe_load_products,
                    money_fn=money,
                    colour_swatch_fn=colour_swatch,
                    show_result_fn=show_result,
                    render_product_actions_fn=render_product_actions,
                )

        # ---------- CART ----------
        elif page == "🛍️ My Cart":
            st.markdown('<div class="section-title">🛍️ My Shopping Cart</div>', unsafe_allow_html=True)
            if require_customer():
                cart = safe_cart(customer_id)
                items = cart.get("items", [])
                if not items:
                    st.info(cart.get("message", "Your cart is empty."))
                    if st.button("👗 Browse Designer Collection", key=_k("cart_browse")):
                        go_to_page("👗 Products")
                else:
                    total = cart.get("total", 0)
                    for index, item in enumerate(items):
                        product_name = item.get("product_name", "Product")
                        size = item.get("size", "")
                        quantity = item.get("quantity", 1)
                        unit_price = item.get("unit_price", 0)
                        subtotal = item.get("subtotal", float(unit_price) * int(quantity))
                        with st.container(border=True):
                            col1, col2, col3 = st.columns([3, 2, 1])
                            with col1:
                                st.subheader(product_name)
                                st.write(f"**Size:** {size}")
                            with col2:
                                st.write(f"**Quantity:** {quantity}")
                                st.write(f"**Unit price:** {money(unit_price)}")
                                st.write(f"**Subtotal:** {money(subtotal)}")
                            with col3:
                                if st.button("Remove", key=_k(f"remove_cart_{index}"), use_container_width=True):
                                    result = cart_remove_fn(customer_id, product_name, size)
                                    show_result(result, "Item removed.")
                                    st.rerun()

                    st.divider()
                    m1, m2 = st.columns([2, 1])
                    with m1:
                        st.metric("Cart Total", money(total))
                    with m2:
                        if st.button("📦 Proceed to Checkout", key=_k("cart_checkout_btn"), type="primary", use_container_width=True):
                            go_to_page("📦 Checkout")

                    avail_cpns = get_available_public_coupons(dealer_id=active_dealer_id, customer_id=customer_id, offers_store=active_offers_store)
                    if avail_cpns:
                        with st.expander("🎟️ Available Coupons You Can Apply at Checkout"):
                            for ac in avail_cpns:
                                st.markdown(f"• **`{ac['code']}`** — {ac.get('title')} ({format_rule_summary(ac)})")

                    # Customer Consent for Cart & Restock Reminders
                    cur_consent = bool(ds.get("demo_consent", True)) if demo_mode else get_customer_reminder_consent(customer_id)
                    new_consent = st.checkbox(
                        "🔔 Notify me with gentle cart & restock reminders (explicit opt-in consent; changeable anytime)",
                        value=cur_consent,
                        key=_k("cart_consent_chk"),
                    )
                    if new_consent != cur_consent:
                        if demo_mode:
                            ds["demo_consent"] = new_consent
                            st.success("[DEMO] Reminder consent preference updated.")
                        else:
                            set_customer_reminder_consent(customer_id, new_consent)
                            st.success("Notification consent preference saved.")

                    with st.expander("Danger Zone — Clear Entire Cart"):
                        confirm_clr = st.checkbox("I confirm I want to remove all items from my cart.", key=_k("clr_cart_chk"))
                        if st.button("🗑️ Clear Entire Cart", key=_k("clr_cart_btn"), disabled=not confirm_clr):
                            result = cart_clear_fn(customer_id)
                            show_result(result, "Cart cleared.")
                            st.rerun()

        # ---------- WISHLIST ----------
        elif page == "💖 Wishlist":
            st.markdown('<div class="section-title">💖 My Wishlist</div>', unsafe_allow_html=True)
            if require_customer():
                wishlist = safe_wishlist(customer_id)
                items = wishlist.get("items", [])
                if not items:
                    st.info("Your wishlist is empty.")
                else:
                    st.write(f"Total saved products: **{len(items)}**")
                    for index, item in enumerate(items):
                        pname = item.get("product_name", item.get("name", "Product"))
                        with st.container(border=True):
                            col1, col2 = st.columns([4, 1])
                            with col1:
                                st.subheader(pname)
                                st.write(f"{item.get('category', 'Fashion')} · Colour: {item.get('colour', 'Classic')}")
                                st.write(f"**Price:** {money(item.get('price', 0))}")
                            with col2:
                                if st.button("Remove", key=_k(f"remove_wishlist_{index}"), use_container_width=True):
                                    result = wish_remove_fn(customer_id, pname)
                                    show_result(result, "Removed from wishlist.")
                                    st.rerun()

                    with st.expander("Danger Zone — Clear Wishlist"):
                        confirm_w = st.checkbox("I confirm I want to clear my entire wishlist.", key=_k("clr_w_chk"))
                        if st.button("🗑️ Clear Wishlist", key=_k("clr_w_btn"), disabled=not confirm_w):
                            result = wish_clear_fn(customer_id)
                            show_result(result, "Wishlist cleared.")
                            st.rerun()

        # ---------- FAVOURITES ----------
        elif page == "⭐ Favourites":
            st.markdown('<div class="section-title">⭐ My Favourite Products</div>', unsafe_allow_html=True)
            if require_customer():
                favourites = safe_favourites(customer_id)
                items = favourites.get("items", [])
                if not items:
                    st.info("You have not saved any favourite products yet.")
                else:
                    st.write(f"Total favourites: **{len(items)}**")
                    for index, item in enumerate(items):
                        pname = item.get("product_name", item.get("name", "Product"))
                        with st.container(border=True):
                            col1, col2 = st.columns([4, 1])
                            with col1:
                                st.subheader(pname)
                                st.write(f"{item.get('category', 'Fashion')} · Colour: {item.get('colour', 'Classic')}")
                                st.write(f"**Price:** {money(item.get('price', 0))}")
                            with col2:
                                if st.button("Remove", key=_k(f"remove_favourite_{index}"), use_container_width=True):
                                    result = fav_remove_fn(customer_id, pname)
                                    show_result(result, "Removed from favourites.")
                                    st.rerun()

                    with st.expander("Danger Zone — Clear Favourites"):
                        confirm_f = st.checkbox("I confirm I want to clear all favourites.", key=_k("clr_f_chk"))
                        if st.button("🗑️ Clear Favourites", key=_k("clr_f_btn"), disabled=not confirm_f):
                            result = fav_clear_fn(customer_id)
                            show_result(result, "Favourites cleared.")
                            st.rerun()

        # ---------- CHECKOUT & ORDERS ----------
        elif page == "📦 Checkout":
            st.markdown('<div class="section-title">📦 Secure Checkout & Smart Delivery</div>', unsafe_allow_html=True)
            if demo_mode:
                st.warning("DEMO CHECKOUT SIMULATION: No real payment, bank transaction, or live boutique order is submitted.")

            if require_customer():
                if not demo_mode and st.session_state["addr_loaded_for"] != customer_id:
                    saved = get_delivery_address(customer_id)
                    profile = get_customer_memory(customer_id)
                    st.session_state["chk_name"] = (
                        saved.get("customer_name")
                        or (profile.get("customer_name") if isinstance(profile, dict) else "")
                        or ""
                    )
                    st.session_state["chk_house"] = saved.get("house_number", "")
                    st.session_state["chk_street"] = saved.get("street", "")
                    st.session_state["chk_city"] = saved.get("city", "")
                    st.session_state["chk_state"] = saved.get("state", "")
                    st.session_state["chk_pincode"] = saved.get("pincode", "")
                    st.session_state["chk_formatted"] = saved.get("formatted_address", "")
                    st.session_state["addr_loaded_for"] = customer_id

                cart = safe_cart(customer_id)
                items = cart.get("items", [])

                if not items:
                    st.warning("Your cart is empty. Add products before checkout.")
                    if st.button("👗 Browse Products", key=_k("chk_empty_browse")):
                        go_to_page("👗 Products")
                else:
                    st.subheader("1. Cart Summary")
                    for item in items:
                        unit_p = item.get("unit_price", 0)
                        qty = item.get("quantity", 1)
                        sub = item.get("subtotal", float(unit_p) * int(qty))
                        st.write(
                            f"• **{item.get('product_name')}** | Size: `{item.get('size')}` | "
                            f"Qty: `{qty}` | Unit Price: {money(unit_p)} | **Subtotal: {money(sub)}**"
                        )
                    st.metric("Total Cart Value", money(cart.get("total", 0)))

                    st.divider()
                    st.subheader("2. Select Item for Order Confirmation")
                    selected_index = st.selectbox(
                        "Choose cart item to place order for",
                        range(len(items)),
                        format_func=lambda i: (
                            f"{items[i].get('product_name')} — Size {items[i].get('size')} "
                            f"— Qty {items[i].get('quantity')} ({money(items[i].get('subtotal', 0))})"
                        ),
                        key=_k("chk_item_sel"),
                    )
                    selected_item = items[selected_index]
                    product_name = selected_item.get("product_name", "")
                    selected_size = selected_item.get("size", "")
                    selected_quantity = int(selected_item.get("quantity", 1))
                    selected_subtotal = selected_item.get("subtotal", 0)

                    st.divider()
                    st.subheader("3. Smart Delivery Location")
                    if not demo_mode:
                        if get_delivery_address(customer_id):
                            st.success("Your saved delivery address has been auto-filled below. You may edit or update it anytime.")

                        loc_col1, loc_col2 = st.columns([1, 1.4])
                        with loc_col1:
                            st.markdown("**Option A: Detect Current Location**")
                            geo_result = render_geolocation_button(key="checkout_geo_btn")
                            if geo_result and getattr(geo_result, "location", None):
                                loc_payload = geo_result.location
                                ts = loc_payload.get("ts")
                                if ts and ts != st.session_state["last_geo_ts"]:
                                    st.session_state["last_geo_ts"] = ts
                                    if loc_payload.get("status") == "ok":
                                        lat = loc_payload.get("lat")
                                        lon = loc_payload.get("lon")
                                        with st.spinner("Converting coordinates into readable address..."):
                                            rev = reverse_geocode(lat, lon)
                                        if rev.get("success"):
                                            addr = rev["address"]
                                            for fk in ("house_number", "street", "city", "state", "pincode"):
                                                map_k = {"house_number": "chk_house", "street": "chk_street", "city": "chk_city", "state": "chk_state", "pincode": "chk_pincode"}[fk]
                                                if addr.get(fk):
                                                    st.session_state[map_k] = addr[fk]
                                            st.session_state["chk_formatted"] = addr.get("display_name", "")
                                            st.session_state["detected_coords"] = (lat, lon)
                                            st.success("Address detected and filled below! Please verify House/Flat No. before placing order.")
                                            st.rerun()
                                        else:
                                            st.error(rev.get("error", "Could not reverse geocode your location."))
                                    elif loc_payload.get("status") == "error":
                                        st.warning(loc_payload.get("message", "Could not access location."))

                        with loc_col2:
                            st.markdown("**Option B: Search Location / Address Manually**")
                            s_in, s_btn = st.columns([3, 1])
                            with s_in:
                                loc_query = st.text_input(
                                    "Search area, street, city, or PIN code",
                                    placeholder="Example: Banjara Hills Hyderabad 500034",
                                    key="manual_loc_query",
                                    label_visibility="collapsed",
                                )
                            with s_btn:
                                do_loc_search = st.button("🔍 Search", key="btn_manual_loc_search", use_container_width=True)
                            if do_loc_search:
                                with st.spinner("Searching address..."):
                                    s_res = search_location(loc_query)
                                if s_res.get("success"):
                                    st.session_state["geo_search_results"] = s_res.get("results", [])
                                else:
                                    st.session_state["geo_search_results"] = []
                                    st.warning(s_res.get("error", "No matching addresses found."))

                            search_candidates = st.session_state.get("geo_search_results", [])
                            if search_candidates:
                                picked_idx = st.selectbox(
                                    "Select a matching address",
                                    range(len(search_candidates)),
                                    format_func=lambda i: search_candidates[i].get("display_name", "Address"),
                                    key="picked_loc_idx",
                                )
                                if st.button("📍 Fill Selected Address", key="apply_picked_loc"):
                                    chosen = search_candidates[picked_idx]
                                    for fk, sk in [("house_number", "chk_house"), ("street", "chk_street"), ("city", "chk_city"), ("state", "chk_state"), ("pincode", "chk_pincode")]:
                                        if chosen.get(fk):
                                            st.session_state[sk] = chosen[fk]
                                    st.session_state["chk_formatted"] = chosen.get("display_name", "")
                                    if chosen.get("latitude") is not None and chosen.get("longitude") is not None:
                                        st.session_state["detected_coords"] = (chosen["latitude"], chosen["longitude"])
                                    st.success("Address filled below! Review and add House/Flat No. if needed.")
                                    st.rerun()
                    else:
                        st.info("Sample address auto-filled for Dealer Demo. In production, customers also get live browser GPS auto-detect and OpenStreetMap address search.")

                    if st.session_state.get(_k("chk_formatted")):
                        st.caption(f"Detected reference address: {st.session_state[_k('chk_formatted')]}")

                    st.divider()
                    st.subheader("4. Review & Edit Delivery Address")
                    c1, c2 = st.columns(2)
                    with c1:
                        customer_name = st.text_input("Customer Full Name", key=_k("chk_name"))
                        house_number = st.text_input("House / Flat / Door Number", key=_k("chk_house"))
                        city = st.text_input("City / Town", key=_k("chk_city"))
                        pincode = st.text_input("6-digit PIN Code", max_chars=6, key=_k("chk_pincode"))
                    with c2:
                        phone = st.text_input(
                            "Mobile Number (Verified)",
                            value=customer_id,
                            max_chars=10,
                            disabled=not demo_mode,
                            key=_k("chk_phone"),
                        )
                        if not demo_mode:
                            phone = customer_id
                        street = st.text_input("Street / Area / Locality", key=_k("chk_street"))
                        state = st.text_input("State", key=_k("chk_state"))

                    save_addr_col1, save_addr_col2 = st.columns([2, 1])
                    with save_addr_col1:
                        save_address_on_order = st.checkbox(
                            "Save this delivery address to my TATHVA customer profile",
                            value=True,
                            key=_k("chk_save_addr"),
                        )
                    with save_addr_col2:
                        if st.button("💾 Save Address Now", key=_k("chk_save_addr_btn"), use_container_width=True):
                            if demo_mode:
                                ds["saved_address"].update(
                                    {
                                        "customer_name": customer_name,
                                        "house_number": house_number,
                                        "street": street,
                                        "city": city,
                                        "state": state,
                                        "pincode": pincode,
                                    }
                                )
                                st.success("[DEMO] Address updated in temporary demo session.")
                            else:
                                coords = st.session_state.get("detected_coords") or (None, None)
                                save_res = save_delivery_address(
                                    customer_id, house_number, street, city, state, pincode,
                                    customer_name=customer_name,
                                    formatted_address=st.session_state.get("chk_formatted", ""),
                                    latitude=coords[0], longitude=coords[1],
                                )
                                show_result(save_res, "Delivery address saved!")

                    st.divider()
                    st.subheader("5. Apply Coupon & Review Server Pricing Breakdown")

                    prod_for_pricing = get_product(product_name) or {
                        "id": product_name,
                        "name": product_name,
                        "category": "",
                        "price": selected_item.get("unit_price", 0),
                    }

                    idem_sig = f"{customer_id}:{product_name}:{selected_size}:{selected_quantity}"
                    if st.session_state.get(_k("chk_idem_sig")) != idem_sig or not st.session_state.get(_k("chk_idem_key")):
                        st.session_state[_k("chk_idem_sig")] = idem_sig
                        st.session_state[_k("chk_idem_key")] = uuid.uuid4().hex[:16]
                    checkout_idem_key = st.session_state[_k("chk_idem_key")]

                    cpn_state_key = _k("chk_applied_coupon")
                    if cpn_state_key not in st.session_state:
                        st.session_state[cpn_state_key] = ""

                    avail_chk_coupons = get_available_public_coupons(
                        dealer_id=active_dealer_id,
                        customer_id=customer_id,
                        product=prod_for_pricing,
                        offers_store=active_offers_store,
                    )
                    if avail_chk_coupons:
                        with st.expander("🎟️ Available Coupons for This Item (Click to Fill)", expanded=True):
                            ac_cols = st.columns(min(3, len(avail_chk_coupons)))
                            for ac_i, ac in enumerate(avail_chk_coupons):
                                with ac_cols[ac_i % min(3, len(avail_chk_coupons))]:
                                    with st.container(border=True):
                                        st.markdown(f"**`{ac['code']}`**")
                                        st.caption(format_rule_summary(ac))
                                        if st.button(f"Apply {ac['code']}", key=_k(f"chk_pick_cpn_{ac['coupon_id']}"), use_container_width=True):
                                            st.session_state[cpn_state_key] = ac["code"]
                                            st.session_state[_k("chk_coupon_input")] = ac["code"]
                                            st.rerun()

                    c_in_col, c_app_col, c_rem_col = st.columns([2.4, 1, 1])
                    with c_in_col:
                        typed_cpn = st.text_input(
                            "Have a coupon code?",
                            value=st.session_state.get(cpn_state_key, ""),
                            placeholder="Enter coupon code (e.g., ROYAL15 or DEMO10)",
                            key=_k("chk_coupon_input"),
                        )
                    with c_app_col:
                        st.write("")
                        apply_cpn_btn = st.button("🎟️ Validate & Apply", key=_k("chk_apply_cpn_btn"), use_container_width=True)
                    with c_rem_col:
                        st.write("")
                        if st.button("Remove Coupon", key=_k("chk_remove_cpn_btn"), use_container_width=True):
                            st.session_state[cpn_state_key] = ""
                            st.rerun()

                    if apply_cpn_btn:
                        cand_code = (typed_cpn or "").strip().upper()
                        if not cand_code:
                            st.warning("Enter a coupon code first.")
                        else:
                            probe = validate_and_price_order(
                                prod_for_pricing,
                                selected_quantity,
                                customer_id=customer_id,
                                coupon_code=cand_code,
                                dealer_id=active_dealer_id,
                                offers_store=active_offers_store,
                                business_config=biz_cfg,
                            )
                            if probe.get("success"):
                                st.session_state[cpn_state_key] = cand_code
                                st.success(f"Coupon `{cand_code}` validated server-side! Discount: {money(probe['discount_amount'])}")
                            else:
                                st.session_state[cpn_state_key] = ""
                                st.error(probe.get("error", "Coupon could not be applied."))

                    active_coupon_code = st.session_state.get(cpn_state_key, "")
                    live_pricing = validate_and_price_order(
                        prod_for_pricing,
                        selected_quantity,
                        customer_id=customer_id,
                        coupon_code=active_coupon_code,
                        dealer_id=active_dealer_id,
                        offers_store=active_offers_store,
                        business_config=biz_cfg,
                    )
                    if not live_pricing.get("success"):
                        # If conditions changed (e.g., usage/stock/min order), clear invalid coupon server-side
                        st.error(live_pricing.get("error", "Applied coupon is no longer valid."))
                        st.session_state[cpn_state_key] = ""
                        active_coupon_code = ""
                        live_pricing = validate_and_price_order(
                            prod_for_pricing,
                            selected_quantity,
                            customer_id=customer_id,
                            coupon_code="",
                            dealer_id=active_dealer_id,
                            offers_store=active_offers_store,
                            business_config=biz_cfg,
                        )

                    payable_total = live_pricing["final_total"]
                    active_loy_store = ds.get("loyalty_store") if demo_mode else None
                    loy_info = get_customer_loyalty(customer_id, dealer_id=active_dealer_id, loyalty_store=active_loy_store)
                    loy_acc = loy_info.get("account", {}) if loy_info.get("success") else {}
                    loy_bal = int(loy_acc.get("points_balance", 0) or 0)
                    loy_cfg = loy_info.get("config", {})
                    post_cpn_sub = max(0.0, round(live_pricing["subtotal"] - live_pricing["discount_amount"], 2))

                    pts_req = 0
                    loy_val_res = {"success": True, "points_redeemed": 0, "discount_inr": 0.0}
                    if loy_cfg.get("active", True) and loy_bal > 0:
                        loy_input = st.number_input(
                            f"🎁 Redeem Loyalty Points (Available: {loy_bal} pts · Min {loy_cfg.get('min_redeem_points', 50)} · Max {loy_cfg.get('max_redeem_percent', 25):g}% of subtotal)",
                            min_value=0,
                            max_value=loy_bal,
                            value=0,
                            step=10,
                            key=_k("chk_loy_pts"),
                        )
                        if loy_input > 0:
                            probe_loy = validate_loyalty_redemption(
                                customer_id,
                                int(loy_input),
                                post_cpn_sub,
                                dealer_id=active_dealer_id,
                                loyalty_store=active_loy_store,
                            )
                            if probe_loy.get("success"):
                                loy_val_res = probe_loy
                                pts_req = probe_loy["points_redeemed"]
                            else:
                                st.warning(probe_loy.get("error", "Points could not be applied."))

                    net_sub_after_loy = max(0.0, round(post_cpn_sub - loy_val_res["discount_inr"], 2))
                    final_deliv = calculate_delivery_charge(net_sub_after_loy, biz_cfg)
                    payable_total = round(max(0.0, net_sub_after_loy + final_deliv), 2)

                    st.divider()
                    st.subheader("6. Payment Method & Order Confirmation")
                    with st.container(border=True):
                        st.write(f"**Product:** {product_name} · **Size:** {selected_size} · **Quantity:** {selected_quantity}")
                        pm1, pm2, pm3, pm4, pm5 = st.columns(5)
                        pm1.metric("Subtotal", money(live_pricing["subtotal"]))
                        pm2.metric("Offer / Coupon", f"- {money(live_pricing['discount_amount'])}")
                        pm3.metric("Loyalty Points", f"- {money(loy_val_res['discount_inr'])}")
                        pm4.metric(
                            "Delivery",
                            "FREE" if final_deliv == 0 else money(final_deliv),
                        )
                        pm5.metric("Final Payable", money(payable_total))
                        if live_pricing.get("discount_amount", 0) > 0:
                            st.success(f"Applied Promotion: **{live_pricing['discount_label']}**")
                        if loy_val_res["discount_inr"] > 0:
                            st.info(f"Redeeming **{pts_req}** Loyalty Points (`-{money(loy_val_res['discount_inr'])}`)")

                        gift_opts = st.session_state.get("checkout_gift_options")
                        attach_gift = False
                        if gift_opts and not demo_mode:
                            attach_gift = st.checkbox(
                                f"🎁 Attach Smart Gift Surprise preferences ({gift_opts.get('gift_wrap', '')} for {gift_opts.get('recipient', 'Recipient')})",
                                value=True,
                            )

                        pay_method_label = st.radio(
                            "Select Payment Method",
                            ["Cash on Delivery (COD)", "Direct UPI (Manual Payment Verification)"],
                            horizontal=True,
                            key=_k("chk_pay_method"),
                        )
                        payment_method = "UPI" if "UPI" in pay_method_label else "COD"
                        upi_ref = ""
                        if payment_method == "UPI":
                            if demo_mode:
                                st.info("[DEMO] In production, your boutique's UPI ID appears here. Customers pay via any UPI app and submit their 12-digit UTR reference for manual bank check in your Admin Portal.")
                                upi_ref = st.text_input(
                                    "Sample UPI Transaction / UTR Reference ID *",
                                    value="DEMO412998877665",
                                    key=_k("chk_upi_ref"),
                                )
                            else:
                                merchant_upi = os.getenv("TATHVA_UPI_ID", "").strip()
                                if merchant_upi:
                                    st.info(f"Send {money(payable_total)} to UPI ID: **`{merchant_upi}`**, then enter your 12-digit UTR / Transaction ID below. Your order stays **Awaiting Payment Verification** until the seller verifies payment manually.")
                                else:
                                    st.info("Transfer the final payable amount via your UPI app to the seller's verified UPI ID (configured in `.env` as `TATHVA_UPI_ID`) and enter your UTR / Transaction Reference below for manual seller verification.")
                                upi_ref = st.text_input(
                                    "UPI Transaction / UTR Reference ID *",
                                    placeholder="Enter 6–40 character UTR / Transaction Ref",
                                    key="chk_upi_ref",
                                )

                        st.warning(
                            "Please verify your order, applied discount, payment method, and delivery address. "
                            "Your order will only be placed after you tick confirmation and click Confirm & Place Order."
                        )
                        customer_confirmed = st.checkbox(
                            "I explicitly confirm that my order items, quantity, final payable price, payment method, and delivery address are correct.",
                            key=_k("chk_explicit_confirm"),
                        )
                        submit_label = "👑 Simulate Demo Order (No Real Charge)" if demo_mode else "👑 Confirm & Place Order"
                        submit_order = st.button(submit_label, key=_k("chk_submit_btn"), type="primary", use_container_width=True)

                    if submit_order:
                        if not customer_confirmed:
                            st.error("Explicit confirmation is required before placing your order.")
                        elif not customer_name.strip():
                            st.error("Enter your full name.")
                        elif not demo_mode and not valid_phone(phone):
                            st.error("Enter a valid 10-digit Indian mobile number.")
                        elif not all([house_number.strip(), street.strip(), city.strip(), state.strip()]):
                            st.error("Please complete all delivery address fields (House No, Street, City, State).")
                        elif not re.fullmatch(r"[1-9]\d{5}", pincode.strip()):
                            st.error("Enter a valid 6-digit Indian PIN code.")
                        elif payment_method == "UPI" and not re.fullmatch(r"[A-Za-z0-9._-]{6,40}", upi_ref.strip()):
                            st.error("Enter a valid UPI Transaction / UTR Reference ID (6–40 characters).")
                        elif demo_mode:
                            order_result = _demo_place_order(
                                ds, customer_name, phone, house_number, street, city, state, pincode,
                                product_name, selected_size, selected_quantity, payment_method, upi_ref,
                                coupon_code=active_coupon_code,
                                idempotency_key=checkout_idem_key,
                            )
                            if not order_result.get("error") and not order_result.get("idempotent_replay") and pts_req > 0:
                                l_ev = record_order_loyalty_events(
                                    customer_id,
                                    order_result["order_id"],
                                    net_sub_after_loy,
                                    points_redeemed=pts_req,
                                    dealer_id=active_dealer_id,
                                    loyalty_store=active_loy_store,
                                )
                                order_result["loyalty_discount_inr"] = loy_val_res["discount_inr"]
                                order_result["total_price"] = payable_total
                                order_result["total"] = payable_total
                                order_result["loyalty_points_earned"] = l_ev.get("points_earned", 0)
                            if order_result.get("error"):
                                st.error(order_result["error"])
                            else:
                                st.session_state[_k("chk_idem_key")] = uuid.uuid4().hex[:16]
                                st.session_state[cpn_state_key] = ""
                                cart_remove_fn(customer_id, product_name, selected_size)
                                st.success("🎉 [DEMO] Simulated order recorded in temporary demo memory! Inspect it inside the Owner Dashboard Demo.")
                                addr = order_result["delivery_address"]
                                st.markdown(
                                    f"""
                                    <div class="couture-card">
                                        <h2>👑 TATHVA Order Summary <span class="demo-badge">DEMO SIMULATION</span></h2>
                                        <h3>Order ID: {order_result['order_id']}</h3>
                                        <p><strong>Customer:</strong> {order_result['customer_name']} ({order_result['phone']})</p>
                                        <p><strong>Delivery Address:</strong> {addr['house_number']}, {addr['street']}, {addr['city']}, {addr['state']} - {addr['pincode']}</p>
                                        <p><strong>Product:</strong> {order_result['product_name']} | <strong>Size:</strong> {order_result['size']} | <strong>Qty:</strong> {order_result['quantity']}</p>
                                        <p><strong>Subtotal:</strong> {money(order_result.get('subtotal', order_result['total_price']))} · <strong>Discount:</strong> -{money(order_result.get('discount_amount', 0))} ({order_result.get('applied_coupon_code') or order_result.get('discount_label', 'None')}) · <strong>Delivery:</strong> {money(order_result.get('delivery_charge', 0))}</p>
                                        <p><strong>Payment:</strong> {order_result['payment_method']} ({order_result['payment_status']})</p>
                                        <div class="price-tag">Final Payable: {money(order_result['total_price'])}</div>
                                    </div>
                                    """,
                                    unsafe_allow_html=True,
                                )
                                if on_open_owner_demo_fn and st.button("🔐 View This Order in Owner Dashboard Demo", key="demo_jump_owner_after_order"):
                                    on_open_owner_demo_fn()
                        else:
                            if save_address_on_order:
                                coords = st.session_state.get("detected_coords") or (None, None)
                                save_delivery_address(
                                    customer_id, house_number, street, city, state, pincode,
                                    customer_name=customer_name,
                                    formatted_address=st.session_state.get("chk_formatted", ""),
                                    latitude=coords[0], longitude=coords[1],
                                )
                            try:
                                order_result = save_order(
                                    customer_name, phone.strip(), house_number, street, city, state, pincode.strip(),
                                    product_name, selected_size, selected_quantity, True,
                                    payment_method=payment_method, upi_transaction_ref=upi_ref.strip(),
                                    gift_options=gift_opts if attach_gift else None,
                                    coupon_code=active_coupon_code,
                                    idempotency_key=checkout_idem_key,
                                    dealer_id=active_dealer_id,
                                    loyalty_points_to_redeem=pts_req,
                                )
                                if isinstance(order_result, dict) and order_result.get("error"):
                                    st.error(order_result["error"])
                                elif isinstance(order_result, dict) and order_result.get("order_id"):
                                    st.session_state[_k("chk_idem_key")] = uuid.uuid4().hex[:16]
                                    st.session_state[cpn_state_key] = ""
                                    st.success("🎉 Your order has been recorded!")
                                    addr = order_result.get("delivery_address", {})
                                    st.markdown(
                                        f"""
                                        <div class="couture-card">
                                            <h2>👑 TATHVA Order Summary</h2>
                                            <h3>Order ID: {order_result['order_id']}</h3>
                                            <p><strong>Customer:</strong> {order_result['customer_name']} ({order_result['phone']})</p>
                                            <p><strong>Delivery Address:</strong> {addr.get('house_number', '')}, {addr.get('street', '')}, {addr.get('city', '')}, {addr.get('state', '')} - {addr.get('pincode', '')}</p>
                                            <p><strong>Product:</strong> {order_result['product_name']} | <strong>Size:</strong> {order_result['size']} | <strong>Qty:</strong> {order_result['quantity']}</p>
                                            <p><strong>Subtotal:</strong> {money(order_result.get('subtotal', order_result['total_price']))} · <strong>Discount:</strong> -{money(order_result.get('discount_amount', 0))} ({order_result.get('applied_coupon_code') or order_result.get('discount_label', 'None')}) · <strong>Delivery:</strong> {money(order_result.get('delivery_charge', 0))}</p>
                                            <p><strong>Payment:</strong> {order_result.get('payment_method')} ({order_result.get('payment_status')})</p>
                                            <div class="price-tag">Final Payable: {money(order_result['total_price'])}</div>
                                            <p><strong>Order Status:</strong> {order_result['status']} · <strong>Dispatch:</strong> {order_result.get('dispatch_status')}</p>
                                        </div>
                                        """,
                                        unsafe_allow_html=True,
                                    )
                                    try:
                                        remove_from_cart(customer_id, product_name, selected_size)
                                    except Exception as cart_err:
                                        st.warning(f"Order saved, but cart item could not be removed: {cart_err}")
                                    sheets_sync = order_result.get("sheets_sync") or {}
                                    if sheets_sync.get("success") is True:
                                        st.success("✅ Order synced to Google Sheets successfully.")
                                    else:
                                        st.warning(f"Order was saved locally in `data/orders.json`, but Google Sheets sync did not succeed: {sheets_sync.get('message', 'Unknown error')}")
                                    st.balloons()
                                else:
                                    st.error("Unexpected order result. Check data/orders.json before retrying.")
                            except Exception as exc:
                                st.error(f"Order processing failed: {exc}")

                st.divider()
                st.subheader("📋 My Orders & Tracking")
                my_orders = ds.get("orders", []) if demo_mode else get_order_status(customer_id).get("orders", [])
                if not my_orders:
                    st.info("No previous orders found for your mobile number.")
                else:
                    for o in my_orders:
                        oid = o["order_id"]
                        with st.container(border=True):
                            st.markdown(
                                f"**{oid}** · {o.get('product_name', o.get('product'))} (Size {o.get('size', 'Free Size')}, Qty {o.get('quantity', 1)}) · "
                                f"**{money(o.get('total_price', o.get('total', 0)))}**"
                            )
                            st.caption(
                                f"Status: **{o.get('status')}** | Payment: **{o.get('payment_method', 'COD')} — {o.get('payment_status', 'Cash on Delivery')}** | "
                                f"Dispatch: **{o.get('dispatch_status', 'Pending Dispatch')}**"
                                + (f" | Courier: **{o.get('courier_partner')}**" if o.get("courier_partner") else "")
                                + (f" | Tracking AWB: `{o.get('tracking_awb')}`" if o.get("tracking_awb") else "")
                                + (f" | ETA: {o.get('estimated_delivery')}" if o.get("estimated_delivery") else "")
                                + (f" | Note: {o.get('dispatch_note')}" if o.get("dispatch_note") else "")
                            )
                            if o.get("tracking_history"):
                                with st.expander(f"🚚 Tracking Timeline ({oid})"):
                                    for ev in reversed(o["tracking_history"]):
                                        st.caption(f"• **{ev.get('stage')}** ({str(ev.get('timestamp', ''))[:16]}) — {ev.get('note', '')}")

                            inv_pdf = generate_order_invoice_pdf_bytes(o, biz_cfg)
                            if inv_pdf.get("success"):
                                st.download_button(
                                    f"📄 Download Tax Invoice PDF ({oid})",
                                    data=inv_pdf["pdf_bytes"],
                                    file_name=inv_pdf["filename"],
                                    mime="application/pdf",
                                    key=_k(f"cust_inv_pdf_{oid}"),
                                )

                            if not demo_mode and (str(o.get("dispatch_status", "")).lower() == "delivered" or str(o.get("status", "")).lower() == "delivered"):
                                with st.expander(f"🔄 Request Return / Size Exchange ({oid})"):
                                    with st.form(f"cust_rma_form_{oid}"):
                                        rt = st.selectbox("Request Type", RETURN_TYPES, key=f"cust_rt_{oid}")
                                        r_reason_sel = st.selectbox("Reason Category", RETURN_REASONS, key=f"cust_rrsel_{oid}")
                                        r_sz = st.text_input("Requested New Size (for Size Exchange)", placeholder="e.g., L", key=f"cust_rsz_{oid}")
                                        r_why = st.text_area("Additional Details *", key=f"cust_rwhy_{oid}")
                                        r_img = st.file_uploader("Optional Photo Evidence (PNG/JPG/WEBP)", type=["png", "jpg", "jpeg", "webp"], key=f"cust_rimg_{oid}")
                                        if st.form_submit_button("Submit Return / Exchange Request", use_container_width=True):
                                            full_reason = f"{r_reason_sel}: {r_why.strip()}" if r_why.strip() else r_reason_sel
                                            rr = request_return_or_exchange(
                                                customer_id,
                                                oid,
                                                rt,
                                                full_reason,
                                                requested_size=r_sz,
                                                dealer_id=active_dealer_id,
                                                evidence_bytes=r_img.getvalue() if r_img is not None else None,
                                                evidence_filename=r_img.name if r_img is not None else "",
                                            )
                                            if show_result(rr, "Request submitted!"):
                                                st.rerun()
                            if str(o.get("status", "")).lower() != "cancelled":
                                c_chk = st.checkbox("Confirm cancellation", key=_k(f"ord_cancel_chk_{oid}"))
                                if st.button("Cancel Order", key=_k(f"ord_cancel_btn_{oid}"), disabled=not c_chk):
                                    if demo_mode:
                                        o["status"] = "Cancelled (Demo)"
                                        o["dispatch_status"] = "Cancelled in Demo"
                                        revert_order_redemption(oid, offers_store=ds.get("offers_store"))
                                        st.success(f"[DEMO] Cancelled simulated order {oid}.")
                                        st.rerun()
                                    else:
                                        c_res = cancel_customer_order(customer_id, oid, customer_confirmed=c_chk)
                                        if show_result(c_res, "Order cancelled."):
                                            st.rerun()

                if not demo_mode:
                    my_returns = get_customer_returns(customer_id)
                    if my_returns:
                        st.markdown("**🔄 My Return & Exchange Requests**")
                        for mr in my_returns:
                            st.info(
                                f"**{mr['return_id']}** ({mr['request_type']} for `{mr['order_id']}`) — "
                                f"Status: **{mr['status']}** · Refund: **{mr['refund_status']}**"
                            )

        # ---------- LOYALTY & REWARDS ----------
        elif page == "🎁 Loyalty & Rewards":
            st.markdown('<div class="section-title">🎁 Loyalty Points, Rewards & Referrals</div>', unsafe_allow_html=True)
            if require_customer():
                act_lstore = ds.get("loyalty_store") if demo_mode else None
                loy = get_customer_loyalty(customer_id, dealer_id=active_dealer_id, loyalty_store=act_lstore)
                if loy.get("success"):
                    acc = loy["account"]
                    cfg = loy["config"]
                    lc1, lc2, lc3, lc4 = st.columns(4)
                    lc1.metric("Available Points", acc.get("points_balance", 0))
                    lc2.metric("Point Value", money(cfg.get("point_value_inr", 1.0)))
                    lc3.metric("Lifetime Earned", acc.get("lifetime_earned", 0))
                    lc4.metric("My Referral Code", acc.get("referral_code", ""))

                    st.info(
                        f"Earn **{cfg.get('points_per_100_inr', 2)} pts per ₹100 spent**. "
                        f"Share your code **`{acc.get('referral_code')}`** — your friend gets **{cfg.get('referral_bonus_referee', 50)} pts** "
                        f"and you earn **{cfg.get('referral_bonus_referrer', 100)} pts**!"
                    )

                    if not acc.get("referred_by"):
                        with st.form(_k("ref_apply_form")):
                            ref_in = st.text_input("Have a friend's referral code?", placeholder="e.g., TATHVA-AB12CD")
                            if st.form_submit_button("🎁 Apply Referral Code", use_container_width=True):
                                rr = apply_referral_code(customer_id, ref_in, dealer_id=active_dealer_id, loyalty_store=act_lstore)
                                if show_result(rr, "Referral bonus added!"):
                                    st.rerun()
                    else:
                        st.caption(f"Joined with referral code: `{acc.get('referred_by')}`")

                    st.divider()
                    cur_c = bool(ds.get("demo_consent", True)) if demo_mode else get_customer_reminder_consent(customer_id)
                    new_c = st.checkbox(
                        "🔔 Consent to receive gentle cart & restock reminders",
                        value=cur_c,
                        key=_k("loy_consent_chk"),
                    )
                    if new_c != cur_c:
                        if demo_mode:
                            ds["demo_consent"] = new_c
                        else:
                            set_customer_reminder_consent(customer_id, new_c)
                        st.success("Notification consent saved.")

                    if loy.get("transactions"):
                        st.markdown("**Points Transaction History**")
                        st.table(
                            [
                                {
                                    "Type": t.get("tx_type"),
                                    "Points": t.get("points"),
                                    "Order ID": t.get("order_id") or "—",
                                    "Note": t.get("note", ""),
                                    "Date": str(t.get("created_at", ""))[:10],
                                }
                                for t in loy["transactions"]
                            ]
                        )

        # ---------- FOOTER ----------
        st.divider()
        with st.expander("📜 Store Policies (Shipping, Returns, Privacy & Terms)"):
            pt1, pt2, pt3, pt4 = st.tabs(["🚚 Shipping Policy", "↩️ Return Policy", "🔒 Privacy Policy", "📋 Terms & Conditions"])
            with pt1:
                st.write(biz_cfg.get("shipping_policy", ""))
            with pt2:
                st.write(biz_cfg.get("return_policy", ""))
            with pt3:
                st.write(biz_cfg.get("privacy_policy", ""))
            with pt4:
                st.write(biz_cfg.get("terms_conditions", ""))

        st.markdown(
            f"""
            <div style="text-align:center; padding:12px;">
                <h3 style="margin-bottom:4px;">👑 {BIZ_NAME}</h3>
                <p style="margin:0;">{BIZ_SUB} | AI Fashion Business Assistant</p>
                <p style="font-size:12px; margin-top:4px;">Elegance • Tradition • Innovation</p>
            </div>
            """,
            unsafe_allow_html=True,
        )

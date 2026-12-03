import json
from collections import Counter

from tools.offers_tool import get_active_dealer_id
from tools.order_tool import _load_orders
from tools.product_tool import load_products
from tools.style_studio_tool import _call_groq_text, _language_instruction
from tools.wishlist_tool import load_wishlist


def compute_sales_trend_signals(
    dealer_id=None,
    products_override=None,
    orders_override=None,
    wishlist_override=None,
):
    """Aggregate real category, colour, size, and demand trends strictly from local store records."""
    did = get_active_dealer_id(dealer_id)
    products = products_override if isinstance(products_override, list) else load_products()
    orders = orders_override if isinstance(orders_override, list) else _load_orders()
    wishlist = wishlist_override if isinstance(wishlist_override, dict) else load_wishlist()

    prod_by_name = {str(p.get("name", "")).lower(): p for p in products}
    active_orders = [
        o for o in orders
        if get_active_dealer_id(o.get("dealer_id")) == did and str(o.get("status", "")).lower() != "cancelled"
    ]

    cat_units = Counter()
    cat_revenue = Counter()
    colour_units = Counter()
    size_units = Counter()
    fabric_units = Counter()
    prod_units = Counter()
    prod_revenue = Counter()

    for o in active_orders:
        pname = str(o.get("product_name", "")).strip()
        qty = max(1, int(o.get("quantity", 1) or 1))
        rev = float(o.get("total_price", 0) or 0)
        p_obj = prod_by_name.get(pname.lower(), {})
        cat = p_obj.get("category") or "Other"
        col = p_obj.get("color") or p_obj.get("colour") or "Unspecified"
        fab = (p_obj.get("fabric") or {}).get("fabric_name") or "Unspecified"
        sz = o.get("size") or "Free Size"

        cat_units[cat] += qty
        cat_revenue[cat] += rev
        colour_units[col] += qty
        size_units[sz] += qty
        fabric_units[fab] += qty
        prod_units[pname] += qty
        prod_revenue[pname] += rev

    wish_counts = Counter()
    for cid, items in wishlist.items():
        if isinstance(items, dict):
            for wname in items.keys():
                wish_counts[wname] += 1
        elif isinstance(items, list):
            for it in items:
                if isinstance(it, dict) and it.get("product_name"):
                    wish_counts[it["product_name"]] += 1

    # Demand vs Stock gap signals
    restock_opportunities = []
    slow_movers = []
    for p in products:
        pname = p.get("name", "")
        sold = prod_units.get(pname, 0)
        wished = wish_counts.get(pname, 0)
        stk = int(p.get("stock", 0) or 0)
        thr = int(p.get("low_stock_threshold", 3) or 3)
        if (sold + wished) > 0 and stk <= thr:
            restock_opportunities.append(
                {
                    "product_id": p.get("id"),
                    "product_name": pname,
                    "sold_units": sold,
                    "wishlist_saves": wished,
                    "stock_left": stk,
                }
            )
        if sold == 0 and stk > 0:
            slow_movers.append({"product_id": p.get("id"), "product_name": pname, "stock": stk})

    top_products = [
        {"product_name": name, "units_sold": cnt, "revenue": round(prod_revenue[name], 2), "wishlist_saves": wish_counts.get(name, 0)}
        for name, cnt in prod_units.most_common(5)
    ]

    return {
        "dealer_id": did,
        "total_active_orders": len(active_orders),
        "insufficient_sales_history": len(active_orders) == 0,
        "top_categories": [{"category": k, "units_sold": v, "revenue": round(cat_revenue[k], 2)} for k, v in cat_units.most_common(5)],
        "top_colours": [{"colour": k, "units_sold": v} for k, v in colour_units.most_common(5)],
        "top_sizes": [{"size": k, "units_sold": v} for k, v in size_units.most_common(5)],
        "top_fabrics": [{"fabric": k, "units_sold": v} for k, v in fabric_units.most_common(5)],
        "top_products": top_products,
        "restock_opportunities": restock_opportunities,
        "slow_movers": slow_movers,
    }


def admin_get_fashion_trend_report(
    auth_session,
    language="English",
    dealer_id=None,
    products_override=None,
    orders_override=None,
    wishlist_override=None,
):
    from tools.admin_tool import _require_admin

    denied = _require_admin(auth_session, required_perm="analytics")
    if denied:
        return denied

    signals = compute_sales_trend_signals(
        dealer_id=dealer_id,
        products_override=products_override,
        orders_override=orders_override,
        wishlist_override=wishlist_override,
    )

    if signals["insufficient_sales_history"]:
        deterministic = (
            "**Insufficient Completed Sales Data Yet:** Zero active orders recorded for this dealer ID. "
            "Promote starter collections, track customer wishlist saves, and run introductory coupons to establish demand baselines."
        )
        return {
            "success": True,
            "signals": signals,
            "insights_markdown": deterministic,
            "ai_powered": False,
        }

    top_cat = signals["top_categories"][0]["category"] if signals["top_categories"] else "N/A"
    top_col = signals["top_colours"][0]["colour"] if signals["top_colours"] else "N/A"
    top_sz = signals["top_sizes"][0]["size"] if signals["top_sizes"] else "N/A"

    sys_prompt = (
        "You are TATHVA's Retail Fashion Merchandising Analyst. "
        + _language_instruction(language)
        + " Base your recommendations strictly on the supplied JSON sales/wishlist statistics. "
        "Cite actual numbers provided; NEVER invent sales figures or external market percentages."
    )
    user_prompt = f"Actual Boutique Sales & Demand Signals:\n{json.dumps(signals, ensure_ascii=False)}"
    ai_text, ai_err = _call_groq_text(sys_prompt, user_prompt, temperature=0.2)

    if not ai_text:
        ai_text = (
            f"### Data-Backed Boutique Trend Summary ({signals['total_active_orders']} Active Orders)\n"
            f"- **Leading Category:** {top_cat} ({signals['top_categories'][0]['units_sold']} unit(s), ₹{signals['top_categories'][0]['revenue']:,.2f})\n"
            f"- **Top Colour Demand:** {top_col} ({signals['top_colours'][0]['units_sold']} unit(s))\n"
            f"- **Most Ordered Size:** {top_sz} ({signals['top_sizes'][0]['units_sold']} unit(s))\n"
            f"- **Restock Priorities:** {len(signals['restock_opportunities'])} high-demand low-stock SKU(s); "
            f"**Slow-Moving Stock:** {len(signals['slow_movers'])} item(s) with 0 orders yet."
        )

    return {
        "success": True,
        "signals": signals,
        "insights_markdown": ai_text,
        "ai_powered": ai_err is None,
    }


def get_public_trending_products(limit=3, dealer_id=None, products_override=None, orders_override=None, wishlist_override=None):
    products = products_override if isinstance(products_override, list) else load_products()
    signals = compute_sales_trend_signals(
        dealer_id=dealer_id,
        products_override=products,
        orders_override=orders_override,
        wishlist_override=wishlist_override,
    )
    prod_map = {p.get("name"): p for p in products}
    ordered = []
    for row in signals.get("top_products", []):
        p = prod_map.get(row["product_name"])
        if p and int(p.get("stock", 0) or 0) > 0:
            ordered.append({"product": p, "units_sold": row["units_sold"], "wishlist_saves": row["wishlist_saves"]})
    return ordered[:limit]

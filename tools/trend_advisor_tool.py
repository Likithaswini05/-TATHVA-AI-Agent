import json
from collections import Counter

from tools.customer_memory import get_customer_memory
from tools.offers_tool import get_active_dealer_id
from tools.order_tool import _load_orders
from tools.product_schema import effective_price
from tools.product_tool import load_products
from tools.style_studio_tool import _call_groq_text, _language_instruction
from tools.wishlist_tool import load_wishlist

COLOUR_PAIRING_GUIDE = {
    "pink": ["Antique Gold", "Ivory", "Mint Green", "Royal Wine"],
    "royal wine": ["Antique Gold", "Blush Pink", "Champagne Beige"],
    "wine": ["Antique Gold", "Ivory", "Rose Gold"],
    "green": ["Antique Gold", "Vibrant Pink", "Mustard Yellow"],
    "peacock teal": ["Antique Gold", "Coral Pink", "Ivory"],
    "royal blue": ["Silver Zari", "Antique Gold", "Blush Pink"],
    "gold": ["Royal Wine", "Emerald Green", "Maroon"],
    "red": ["Antique Gold", "Ivory", "Emerald Green"],
}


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


def compute_demand_forecast(dealer_id=None, products_override=None, orders_override=None, wishlist_override=None):
    """Forecast product demand & seasonal buying gaps strictly from actual inventory & sales signals."""
    did = get_active_dealer_id(dealer_id)
    products = products_override if isinstance(products_override, list) else load_products(dealer_id=did)
    signals = compute_sales_trend_signals(
        dealer_id=did,
        products_override=products,
        orders_override=orders_override,
        wishlist_override=wishlist_override,
    )
    sold_map = {r["product_name"]: r["units_sold"] for r in signals.get("top_products", [])}
    season_counts = Counter((p.get("basic") or {}).get("season") or "All-Season" for p in products)

    sku_forecasts = []
    for p in products:
        pname = p.get("name", "")
        stk = int(p.get("stock", 0) or 0)
        thr = int(p.get("low_stock_threshold", 3) or 3)
        sold = int(sold_map.get(pname, 0) or 0)
        if signals["insufficient_sales_history"]:
            priority = "Insufficient Sales History"
        elif stk <= 0:
            priority = "Immediate Reorder (Out of Stock)" if sold > 0 else "Out of Stock (No Sales Yet)"
        elif stk <= thr and sold > 0:
            priority = "High Priority Restock"
        elif sold > 0:
            priority = "Healthy Demand"
        else:
            priority = "Low Velocity"
        sku_forecasts.append(
            {
                "product_id": p.get("id", ""),
                "product_name": pname,
                "category": p.get("category", ""),
                "current_stock": stk,
                "units_sold": sold,
                "forecast_status": priority,
            }
        )

    return {
        "dealer_id": did,
        "insufficient_sales_history": signals["insufficient_sales_history"],
        "sku_forecasts": sku_forecasts,
        "seasonal_catalogue_coverage": dict(season_counts),
        "stock_gaps": signals["restock_opportunities"],
        "trending_categories": signals["top_categories"],
    }


def _suggest_colour_pairings(color_name: str) -> list[str]:
    low = str(color_name or "").strip().lower()
    for k, pairings in COLOUR_PAIRING_GUIDE.items():
        if k in low or low in k:
            return pairings
    return ["Antique Gold", "Warm Ivory", "Peacock Teal"]


def get_customer_fashion_recommendations(
    *,
    occasion="",
    season="",
    budget=None,
    colour_preference="",
    customer_id="",
    language="English",
    dealer_id=None,
    products_override=None,
    orders_override=None,
    limit=5,
):
    """Recommend real in-stock boutique outfits for occasion/season/budget/colour/personal style."""
    did = get_active_dealer_id(dealer_id)
    products = products_override if isinstance(products_override, list) else load_products(dealer_id=did)
    in_stock = [p for p in products if int(p.get("stock", 0) or 0) > 0]

    cust_mem = get_customer_memory(customer_id, dealer_id=did) if customer_id else {}
    pref_col = str(colour_preference or cust_mem.get("preferred_colour") or "").strip()
    pref_style = str(cust_mem.get("preferred_style") or "").strip()
    occ_q = str(occasion or "").strip().lower()
    seas_q = str(season or "").strip().lower()
    col_q = pref_col.lower()
    budget_val = float(budget) if budget not in (None, "", 0) else None

    scored = []
    for p in in_stock:
        eff_p, _ = effective_price(p)
        if budget_val is not None and eff_p > budget_val:
            continue
        score = 1
        basic = p.get("basic") or {}
        occ_blob = " ".join(basic.get("occasion", [])).lower() + " " + str(p.get("description", "")).lower()
        seas_blob = (str(basic.get("season", "")) + " " + str((p.get("fabric") or {}).get("seasonal_suitability", ""))).lower()
        col_blob = (str(p.get("color", "")) + " " + " ".join(basic.get("color_variations", []))).lower()
        style_blob = (str(p.get("name", "")) + " " + str(p.get("category", "")) + " " + str(p.get("description", ""))).lower()

        if occ_q and occ_q in occ_blob:
            score += 4
        if seas_q and seas_q in seas_blob:
            score += 3
        if col_q and col_q in col_blob:
            score += 3
        if pref_style and pref_style.lower() in style_blob:
            score += 2
        scored.append((score, eff_p, p))

    scored.sort(key=lambda t: (-t[0], t[1]))
    matched_products = [t[2] for t in scored[: max(1, int(limit or 5))]]

    trending = get_public_trending_products(
        limit=3,
        dealer_id=did,
        products_override=products,
        orders_override=orders_override,
    )
    colour_combos = {
        p.get("name", ""): _suggest_colour_pairings(p.get("color", ""))
        for p in matched_products
    }

    if not matched_products:
        return {
            "success": True,
            "dealer_id": did,
            "recommended_products": [],
            "colour_combinations": {},
            "trending_now": trending,
            "styling_advice": "No in-stock outfits matched that exact budget or filter yet. Try increasing your budget or clearing optional filters.",
            "ai_powered": False,
        }

    # Honest AI styling summary using only returned in-stock products
    catalogue_facts = [
        {
            "name": p.get("name"),
            "category": p.get("category"),
            "color": p.get("color"),
            "price": effective_price(p)[0],
            "stock": p.get("stock"),
            "sizes": p.get("sizes"),
            "pairings": colour_combos.get(p.get("name", ""), []),
        }
        for p in matched_products
    ]
    sys_prompt = (
        "You are TATHVA's Luxury Indian Fashion Stylist. "
        + _language_instruction(language)
        + " Recommend ONLY from the supplied in-stock catalogue JSON. Never invent prices, stock, or products."
    )
    user_prompt = (
        f"Occasion={occasion or 'Any'}, Season={season or 'Any'}, Budget={budget_val or 'Any'}, "
        f"PreferredColour={pref_col or 'Any'}.\nIn-Stock Matches:\n{json.dumps(catalogue_facts, ensure_ascii=False)}"
    )
    ai_advice, ai_err = _call_groq_text(sys_prompt, user_prompt, temperature=0.3)

    if not ai_advice:
        lines = ["### Curated In-Stock Recommendations"]
        for cf in catalogue_facts:
            lines.append(
                f"- **{cf['name']}** ({cf['category']} · {cf['color']}) — ₹{cf['price']:,.0f} "
                f"({cf['stock']} in stock) · Pairs well with: {', '.join(cf['pairings'])}"
            )
        ai_advice = "\n".join(lines)

    return {
        "success": True,
        "dealer_id": did,
        "recommended_products": matched_products,
        "colour_combinations": colour_combos,
        "trending_now": trending,
        "styling_advice": ai_advice,
        "ai_powered": ai_err is None,
    }

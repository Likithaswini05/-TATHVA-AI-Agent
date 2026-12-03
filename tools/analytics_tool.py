"""Smart Business Analytics, Sales Trends, Customer Trends & CSV/Excel Exports."""

import csv
import io
from collections import Counter, defaultdict
from datetime import date

import pandas as pd

from tools.inventory_tool import evaluate_inventory_alerts
from tools.offers_tool import get_active_dealer_id
from tools.order_tool import _load_orders
from tools.product_tool import load_products


def _require_analytics_perm(auth_session):
    from tools.admin_tool import _require_admin, has_staff_permission

    if has_staff_permission(auth_session, "analytics") or has_staff_permission(auth_session, "analytics_read"):
        return None
    return _require_admin(auth_session, required_perm="analytics")


def compute_business_analytics(auth_session, start_date=None, end_date=None, dealer_id=None):
    """Compute real business KPIs, category performance, product velocity, and customer trends."""
    denied = _require_analytics_perm(auth_session)
    if denied:
        return denied

    did = get_active_dealer_id(dealer_id)
    products = load_products(include_drafts=True, dealer_id=did)
    orders = _load_orders()

    s_dt = date.fromisoformat(str(start_date)[:10]) if start_date else None
    e_dt = date.fromisoformat(str(end_date)[:10]) if end_date else None

    scoped_orders = []
    for o in orders:
        if get_active_dealer_id(o.get("dealer_id")) != did:
            continue
        day_str = str(o.get("order_date", ""))[:10]
        try:
            o_day = date.fromisoformat(day_str) if day_str else None
        except ValueError:
            o_day = None
        if s_dt and o_day and o_day < s_dt:
            continue
        if e_dt and o_day and o_day > e_dt:
            continue
        scoped_orders.append(o)

    active_orders = [o for o in scoped_orders if str(o.get("status", "")).lower() != "cancelled"]
    cancelled_orders = [o for o in scoped_orders if str(o.get("status", "")).lower() == "cancelled"]
    refunded_orders = [
        o for o in active_orders
        if str(o.get("status", "")).lower() in ("refunded", "refund initiated", "returned")
    ]

    total_sales = round(sum(float(o.get("subtotal", o.get("total_price", 0)) or 0) for o in active_orders), 2)
    total_discounts = round(
        sum(float(o.get("discount_amount", 0) or 0) + float(o.get("loyalty_discount_inr", 0) or 0) for o in active_orders),
        2,
    )
    total_delivery = round(sum(float(o.get("delivery_charge", 0) or 0) for o in active_orders), 2)
    net_revenue = round(sum(float(o.get("total_price", 0) or 0) for o in active_orders), 2)
    aov = round(net_revenue / len(active_orders), 2) if active_orders else 0.0

    prod_by_name = {str(p.get("name", "")).lower(): p for p in products}
    prod_units = Counter()
    prod_rev = Counter()
    cat_units = Counter()
    cat_rev = Counter()
    daily_agg = defaultdict(lambda: {"date": "", "orders": 0, "net_revenue": 0.0, "discounts": 0.0})
    cust_orders = Counter()
    cust_spend = Counter()
    cust_names = {}

    for o in active_orders:
        pname = str(o.get("product_name", "")).strip()
        qty = max(1, int(o.get("quantity", 1) or 1))
        rev = float(o.get("total_price", 0) or 0)
        disc = float(o.get("discount_amount", 0) or 0) + float(o.get("loyalty_discount_inr", 0) or 0)
        p_obj = prod_by_name.get(pname.lower(), {})
        cat = p_obj.get("category") or "Other"

        prod_units[pname] += qty
        prod_rev[pname] += rev
        cat_units[cat] += qty
        cat_rev[cat] += rev

        day_k = str(o.get("order_date", ""))[:10] or "Unknown"
        d_rec = daily_agg[day_k]
        d_rec["date"] = day_k
        d_rec["orders"] += 1
        d_rec["net_revenue"] = round(d_rec["net_revenue"] + rev, 2)
        d_rec["discounts"] = round(d_rec["discounts"] + disc, 2)

        phone = str(o.get("phone", "")).strip()
        if phone:
            cust_orders[phone] += 1
            cust_spend[phone] += rev
            if o.get("customer_name"):
                cust_names[phone] = o["customer_name"]

    top_selling = [
        {
            "product_name": name,
            "units_sold": cnt,
            "revenue": round(prod_rev[name], 2),
            "current_stock": int(prod_by_name.get(name.lower(), {}).get("stock", 0) or 0),
        }
        for name, cnt in prod_units.most_common(10)
    ]

    slow_moving = [
        {
            "product_id": p.get("id", ""),
            "product_name": p.get("name", ""),
            "category": p.get("category", ""),
            "units_sold": prod_units.get(p.get("name", ""), 0),
            "stock": int(p.get("stock", 0) or 0),
        }
        for p in products
        if prod_units.get(p.get("name", ""), 0) == 0
    ]

    cat_sku_counts = Counter(p.get("category") or "Other" for p in products)
    all_cats = sorted(set(cat_units.keys()) | set(cat_sku_counts.keys()))
    category_performance = [
        {
            "category": c,
            "sku_count": cat_sku_counts.get(c, 0),
            "units_sold": cat_units.get(c, 0),
            "revenue": round(cat_rev.get(c, 0.0), 2),
        }
        for c in all_cats
    ]
    category_performance.sort(key=lambda r: r["revenue"], reverse=True)

    repeat_customers = sum(1 for _, c in cust_orders.items() if c > 1)
    one_time_customers = sum(1 for _, c in cust_orders.items() if c == 1)
    top_customers = [
        {
            "phone": ph,
            "customer_name": cust_names.get(ph, "Customer"),
            "orders": cnt,
            "total_spend": round(cust_spend[ph], 2),
        }
        for ph, cnt in cust_orders.most_common(10)
    ]

    inv_eval = evaluate_inventory_alerts(products, dealer_id=did)
    daily_trend = sorted(daily_agg.values(), key=lambda r: r["date"])

    kpis = {
        "dealer_id": did,
        "total_orders": len(scoped_orders),
        "active_orders": len(active_orders),
        "cancelled_orders": len(cancelled_orders),
        "returned_or_refunded": len(refunded_orders),
        "total_sales": total_sales,
        "total_discounts": total_discounts,
        "delivery_charges": total_delivery,
        "net_revenue": net_revenue,
        "average_order_value": aov,
        "unique_customers": len(cust_orders),
        "repeat_customers": repeat_customers,
        "one_time_customers": one_time_customers,
        "healthy_skus": len(inv_eval["healthy"]),
        "low_stock_skus": len(inv_eval["low_stock"]),
        "out_of_stock_skus": len(inv_eval["out_of_stock"]),
    }

    return {
        "success": True,
        "kpis": kpis,
        "daily_trend": daily_trend,
        "top_selling_products": top_selling,
        "slow_moving_products": slow_moving,
        "category_performance": category_performance,
        "top_customers": top_customers,
        "inventory_alerts": inv_eval,
    }


def export_analytics_csv(report: dict) -> str:
    """Export business analytics KPIs, category performance, and top products as CSV."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    kpis = report.get("kpis") or {}
    writer.writerow(["Section", "Metric / Name", "Value 1", "Value 2", "Value 3"])
    for k, v in kpis.items():
        writer.writerow(["KPI", k, v, "", ""])
    for row in report.get("category_performance") or []:
        writer.writerow(["Category", row["category"], f"Units={row['units_sold']}", f"Revenue={row['revenue']}", f"SKUs={row['sku_count']}"])
    for row in report.get("top_selling_products") or []:
        writer.writerow(["Top Product", row["product_name"], f"Units={row['units_sold']}", f"Revenue={row['revenue']}", f"Stock={row['current_stock']}"])
    for row in report.get("daily_trend") or []:
        writer.writerow(["Daily Trend", row["date"], f"Orders={row['orders']}", f"NetRevenue={row['net_revenue']}", f"Discounts={row['discounts']}"])
    return buf.getvalue()


def export_analytics_excel_bytes(report: dict) -> bytes:
    """Export structured multi-sheet Excel (.xlsx) workbook using Pandas + OpenPyXL."""
    buf = io.BytesIO()
    kpis = report.get("kpis") or {}
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        pd.DataFrame([{"Metric": k, "Value": v} for k, v in kpis.items()]).to_excel(writer, sheet_name="KPI Summary", index=False)
        pd.DataFrame(report.get("daily_trend") or [{"date": "None", "orders": 0, "net_revenue": 0.0, "discounts": 0.0}]).to_excel(
            writer, sheet_name="Daily Sales Trend", index=False
        )
        pd.DataFrame(report.get("top_selling_products") or [{"product_name": "None", "units_sold": 0, "revenue": 0.0, "current_stock": 0}]).to_excel(
            writer, sheet_name="Top Selling Products", index=False
        )
        pd.DataFrame(report.get("slow_moving_products") or [{"product_id": "", "product_name": "None", "category": "", "units_sold": 0, "stock": 0}]).to_excel(
            writer, sheet_name="Slow Moving Stock", index=False
        )
        pd.DataFrame(report.get("category_performance") or [{"category": "None", "sku_count": 0, "units_sold": 0, "revenue": 0.0}]).to_excel(
            writer, sheet_name="Category Performance", index=False
        )
        pd.DataFrame(report.get("top_customers") or [{"phone": "", "customer_name": "None", "orders": 0, "total_spend": 0.0}]).to_excel(
            writer, sheet_name="Customer Trends", index=False
        )
    return buf.getvalue()

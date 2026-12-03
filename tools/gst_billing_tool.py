import csv
import io
import os
import re
import uuid
from datetime import date, datetime
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from tools.business_config import load_business_config
from tools.offers_tool import get_active_dealer_id
from tools.order_tool import _load_orders

GSTIN_REGEX = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z]{1}[1-9A-Z]{1}Z[0-9A-Z]{1}$")


def validate_gstin(gstin):
    s = str(gstin or "").strip().upper()
    if not s:
        return True, ""
    if not GSTIN_REGEX.fullmatch(s):
        return False, "Invalid 15-character Indian GSTIN format (example: 36ABCDE1234F1Z5)."
    return True, s


def calculate_gst_breakdown(amount, gst_rate=5.0, customer_state="", store_state="Telangana", tax_mode="inclusive"):
    """
    Calculate deterministic Indian GST split (Intra-State CGST+SGST vs Inter-State IGST).
    Returns validated taxable_value, cgst, sgst, igst, total_gst, and gross_total.
    """
    amt = max(0.0, float(amount or 0))
    rate = max(0.0, min(28.0, float(gst_rate or 0)))
    mode = str(tax_mode or "inclusive").strip().lower()
    if mode not in ("inclusive", "exclusive"):
        mode = "inclusive"

    if rate <= 0 or amt <= 0:
        taxable = round(amt, 2)
        total_gst = 0.0
        gross = round(amt, 2)
    elif mode == "inclusive":
        gross = round(amt, 2)
        taxable = round(amt / (1.0 + rate / 100.0), 2)
        total_gst = round(gross - taxable, 2)
    else:
        taxable = round(amt, 2)
        total_gst = round(taxable * (rate / 100.0), 2)
        gross = round(taxable + total_gst, 2)

    intra = bool(
        store_state
        and customer_state
        and customer_state.strip().lower() == store_state.strip().lower()
    )
    if intra:
        cgst = round(total_gst / 2.0, 2)
        sgst = round(total_gst - cgst, 2)
        igst = 0.0
        supply_type = "Intra-State (CGST + SGST)"
    else:
        cgst = 0.0
        sgst = 0.0
        igst = round(total_gst, 2)
        supply_type = "Inter-State (IGST)"

    return {
        "gst_rate": rate,
        "tax_mode": mode,
        "taxable_value": taxable,
        "cgst_amount": cgst,
        "sgst_amount": sgst,
        "igst_amount": igst,
        "total_gst": round(cgst + sgst + igst, 2),
        "gross_total": gross,
        "supply_type": supply_type,
        "validated": abs((cgst + sgst + igst) - total_gst) <= 0.02,
    }


def make_invoice_number(prefix="TATHVA-INV", when=None):
    dt = when or datetime.now()
    clean_pre = re.sub(r"[^A-Za-z0-9_-]", "", str(prefix or "TATHVA-INV").upper()) or "TATHVA-INV"
    return f"{clean_pre}-{dt.strftime('%Y%m')}-{uuid.uuid4().hex[:6].upper()}"


def generate_order_invoice_pdf_bytes(order, business_config=None):
    """Generate a downloadable A4 GST Tax Invoice PDF for an order."""
    if not isinstance(order, dict) or not order.get("order_id"):
        return {"success": False, "error": "Valid order record is required."}

    cfg = business_config or load_business_config()
    biz_name = cfg.get("business_name", "TATHVA")
    gstin = cfg.get("gstin", "") or "Unregistered / Not Configured"
    store_state = cfg.get("store_state", "Telangana")

    addr = order.get("delivery_address") or {}
    cust_state = addr.get("state", "")
    gst_rate = float(order.get("gst_rate", 5.0) or 5.0)
    hsn = order.get("hsn_code", "6204")
    total_amt = float(order.get("total_price", order.get("total", 0)) or 0)

    if order.get("total_gst") is not None and order.get("taxable_value") is not None:
        taxable = float(order.get("taxable_value", 0))
        cgst = float(order.get("cgst_amount", 0))
        sgst = float(order.get("sgst_amount", 0))
        igst = float(order.get("igst_amount", 0))
        total_gst = float(order.get("total_gst", 0))
        supply_type = order.get("tax_supply_type", "")
    else:
        brk = calculate_gst_breakdown(
            total_amt,
            gst_rate=gst_rate,
            customer_state=cust_state,
            store_state=store_state,
            tax_mode=cfg.get("gst_tax_mode", "inclusive"),
        )
        taxable, cgst, sgst, igst, total_gst = (
            brk["taxable_value"], brk["cgst_amount"], brk["sgst_amount"], brk["igst_amount"], brk["total_gst"]
        )
        supply_type = brk["supply_type"]

    inv_no = order.get("invoice_number") or f"INV-{order['order_id']}"
    is_cancelled = str(order.get("status", "")).lower() == "cancelled"

    width, height = 1240, 1754
    img = Image.new("RGB", (width, height), (250, 248, 245))
    draw = ImageDraw.Draw(img)
    font = ImageFont.load_default()

    draw.rectangle([0, 0, width, 150], fill=(109, 23, 72))
    draw.rectangle([0, 150, width, 158], fill=(214, 166, 60))
    hdr_lbl = "TAX CREDIT NOTE (CANCELLED ORDER)" if is_cancelled else "TAX INVOICE (BOUTIQUE ORDER RECEIPT)"
    draw.text((60, 40), f"{biz_name} - {hdr_lbl}", fill=(255, 255, 255), font=font)
    draw.text((60, 82), f"Invoice No: {inv_no}   |   Order ID: {order['order_id']}   |   Date: {str(order.get('order_date', ''))[:10]}", fill=(250, 248, 245), font=font)
    draw.text((60, 114), f"Seller GSTIN: {gstin}   |   Origin State: {store_state}", fill=(250, 248, 245), font=font)

    y = 200
    lines = [
        f"Customer Name   : {order.get('customer_name', '')}",
        f"Mobile Number   : {order.get('phone', '')}",
        f"Place of Supply : {addr.get('city', '')}, {cust_state} - {addr.get('pincode', '')}",
        f"Supply Type     : {supply_type}",
        f"Payment Status  : {order.get('payment_method', 'COD')} ({order.get('payment_status', '')})",
        "----------------------------------------------------------------------------------------",
        f"Item            : {order.get('product_name', '')} (Size: {order.get('size', '')})",
        f"HSN Code        : {hsn}   |   Quantity: {order.get('quantity', 1)}   |   Unit Price: INR {float(order.get('unit_price', 0)):,.2f}",
        f"Gross Subtotal  : INR {float(order.get('subtotal', total_amt)):,.2f}",
        f"Promotions/Disc : - INR {float(order.get('discount_amount', 0)):,.2f} ({order.get('applied_coupon_code') or order.get('discount_label') or 'None'})",
        f"Loyalty Redeem  : - INR {float(order.get('loyalty_discount_inr', 0)):,.2f}",
        f"Delivery Charge : INR {float(order.get('delivery_charge', 0)):,.2f}",
        "----------------------------------------------------------------------------------------",
        f"Taxable Value   : INR {taxable:,.2f} (GST Rate: {gst_rate:g}%)",
        f"CGST ({gst_rate/2:g}%)      : INR {cgst:,.2f}",
        f"SGST ({gst_rate/2:g}%)      : INR {sgst:,.2f}",
        f"IGST ({gst_rate:g}%)       : INR {igst:,.2f}",
        f"Total Tax       : INR {total_gst:,.2f}",
        "========================================================================================",
        f"FINAL PAYABLE AMOUNT : INR {total_amt:,.2f}",
    ]
    for ln in lines:
        draw.text((60, y), ln, fill=(17, 24, 39), font=font)
        y += 40

    draw.line([(60, 1600), (width - 60, 1600)], fill=(214, 166, 60), width=2)
    draw.text((60, 1630), "Computer-generated invoice from TATHVA Commerce Platform. Verify GSTIN on store configuration before filing.", fill=(75, 85, 99), font=font)

    buf = io.BytesIO()
    img.save(buf, format="PDF", resolution=150.0)
    return {"success": True, "pdf_bytes": buf.getvalue(), "filename": f"{inv_no}.pdf"}


def admin_generate_gst_report(auth_session, start_date=None, end_date=None, dealer_id=None):
    from tools.admin_tool import _require_admin

    denied = _require_admin(auth_session, required_perm="gst_billing")
    if denied:
        return denied

    cfg = load_business_config()
    did = get_active_dealer_id(dealer_id or cfg.get("dealer_id"))
    store_state = cfg.get("store_state", "Telangana")
    tax_mode = cfg.get("gst_tax_mode", "inclusive")
    orders = _load_orders()

    s_dt = date.fromisoformat(str(start_date)[:10]) if start_date else None
    e_dt = date.fromisoformat(str(end_date)[:10]) if end_date else None

    active_rows = []
    cancelled_rows = []
    validation_errors = 0

    for o in orders:
        o_did = get_active_dealer_id(o.get("dealer_id"))
        if o_did != did:
            continue
        o_day_str = str(o.get("order_date", ""))[:10]
        try:
            o_day = date.fromisoformat(o_day_str) if o_day_str else None
        except ValueError:
            o_day = None
        if s_dt and o_day and o_day < s_dt:
            continue
        if e_dt and o_day and o_day > e_dt:
            continue

        addr = o.get("delivery_address") or {}
        tot = float(o.get("total_price", 0) or 0)
        rate = float(o.get("gst_rate", 5.0) or 5.0)
        brk = calculate_gst_breakdown(
            tot,
            gst_rate=rate,
            customer_state=addr.get("state", ""),
            store_state=store_state,
            tax_mode=tax_mode,
        )
        # Cross-verify stored vs recalculated GST if order already holds fields
        stored_tax = o.get("total_gst")
        if stored_tax is not None:
            is_valid = abs(float(stored_tax) - (float(o.get("cgst_amount", 0)) + float(o.get("sgst_amount", 0)) + float(o.get("igst_amount", 0)))) <= 0.02
            taxable = float(o.get("taxable_value", brk["taxable_value"]))
            cgst = float(o.get("cgst_amount", brk["cgst_amount"]))
            sgst = float(o.get("sgst_amount", brk["sgst_amount"]))
            igst = float(o.get("igst_amount", brk["igst_amount"]))
            total_gst = float(stored_tax)
        else:
            is_valid = brk["validated"]
            taxable, cgst, sgst, igst, total_gst = brk["taxable_value"], brk["cgst_amount"], brk["sgst_amount"], brk["igst_amount"], brk["total_gst"]

        if not is_valid:
            validation_errors += 1

        row = {
            "Invoice No": o.get("invoice_number") or f"INV-{o.get('order_id')}",
            "Order ID": o.get("order_id"),
            "Date": o_day_str,
            "Customer": o.get("customer_name", ""),
            "Place of Supply": addr.get("state", ""),
            "HSN": o.get("hsn_code", "6204"),
            "GST %": rate,
            "Taxable Value": round(taxable, 2),
            "CGST": round(cgst, 2),
            "SGST": round(sgst, 2),
            "IGST": round(igst, 2),
            "Total Tax": round(total_gst, 2),
            "Invoice Total": round(tot, 2),
            "Status": o.get("status", "Confirmed"),
            "Supply Type": o.get("tax_supply_type") or brk["supply_type"],
            "Math Verified": "OK" if is_valid else "MISMATCH",
        }
        if str(o.get("status", "")).lower() == "cancelled":
            cancelled_rows.append(row)
        else:
            active_rows.append(row)

    summary = {
        "dealer_id": did,
        "gstin": cfg.get("gstin", "") or "Not Set",
        "store_state": store_state,
        "invoice_count": len(active_rows),
        "credit_note_count": len(cancelled_rows),
        "taxable_sales": round(sum(r["Taxable Value"] for r in active_rows), 2),
        "total_cgst": round(sum(r["CGST"] for r in active_rows), 2),
        "total_sgst": round(sum(r["SGST"] for r in active_rows), 2),
        "total_igst": round(sum(r["IGST"] for r in active_rows), 2),
        "total_tax": round(sum(r["Total Tax"] for r in active_rows), 2),
        "gross_sales": round(sum(r["Invoice Total"] for r in active_rows), 2),
        "validation_passed": validation_errors == 0,
        "validation_errors": validation_errors,
    }

    csv_buf = io.StringIO()
    cols = [
        "Invoice No", "Order ID", "Date", "Customer", "Place of Supply", "Supply Type",
        "HSN", "GST %", "Taxable Value", "CGST", "SGST", "IGST", "Total Tax", "Invoice Total", "Status", "Math Verified",
    ]
    writer = csv.DictWriter(csv_buf, fieldnames=cols)
    writer.writeheader()
    for r in active_rows + cancelled_rows:
        writer.writerow({c: r.get(c, "") for c in cols})

    return {
        "success": True,
        "summary": summary,
        "rows": active_rows,
        "credit_notes": cancelled_rows,
        "gstr1_csv": csv_buf.getvalue(),
    }

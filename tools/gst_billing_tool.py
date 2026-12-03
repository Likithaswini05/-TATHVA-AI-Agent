"""Indian Boutique GST Billing, Sequential Invoicing, ReportLab Tax PDFs & GSTR-1 Reports."""

import csv
import io
import re
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from tools.business_config import load_business_config
from tools.file_utils import atomic_update_json
from tools.offers_tool import get_active_dealer_id
from tools.order_tool import _load_orders

BASE_DIR = Path(__file__).resolve().parent.parent
SEQUENCE_FILE = BASE_DIR / "data" / "invoice_sequences.json"

GSTIN_REGEX = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z]{1}[1-9A-Z]{1}Z[0-9A-Z]{1}$")

TAX_CLASSIFICATIONS = ["Taxable", "Exempt", "Nil Rated", "Zero Rated"]

INDIAN_GST_STATE_CODES = {
    "jammu and kashmir": "01",
    "himachal pradesh": "02",
    "punjab": "03",
    "chandigarh": "04",
    "uttarakhand": "05",
    "haryana": "06",
    "delhi": "07",
    "rajasthan": "08",
    "uttar pradesh": "09",
    "bihar": "10",
    "sikkim": "11",
    "arunachal pradesh": "12",
    "nagaland": "13",
    "manipur": "14",
    "mizoram": "15",
    "tripura": "16",
    "meghalaya": "17",
    "assam": "18",
    "west bengal": "19",
    "jharkhand": "20",
    "odisha": "21",
    "chhattisgarh": "22",
    "madhya pradesh": "23",
    "gujarat": "24",
    "dadra and nagar haveli and daman and diu": "26",
    "maharashtra": "27",
    "andhra pradesh": "37",
    "karnataka": "29",
    "goa": "30",
    "lakshadweep": "31",
    "kerala": "32",
    "tamil nadu": "33",
    "puducherry": "34",
    "andaman and nicobar islands": "35",
    "telangana": "36",
    "ladakh": "38",
}

STATE_ALIASES = {
    "ap": "andhra pradesh",
    "a.p": "andhra pradesh",
    "a.p.": "andhra pradesh",
    "ts": "telangana",
    "tg": "telangana",
    "tn": "tamil nadu",
    "ka": "karnataka",
    "mh": "maharashtra",
    "kl": "kerala",
    "gj": "gujarat",
    "dl": "delhi",
    "up": "uttar pradesh",
    "wb": "west bengal",
}


def get_state_code(state_name: str, fallback_code: str = "") -> str:
    s = str(state_name or "").strip().lower()
    s = STATE_ALIASES.get(s, s)
    if s in INDIAN_GST_STATE_CODES:
        return INDIAN_GST_STATE_CODES[s]
    fb = re.sub(r"\D", "", str(fallback_code or ""))
    return fb.zfill(2) if len(fb) in (1, 2) else ""


def validate_gstin(gstin):
    s = str(gstin or "").strip().upper()
    if not s:
        return True, ""
    if not GSTIN_REGEX.fullmatch(s):
        return False, "Invalid 15-character Indian GSTIN format (example: 36ABCDE1234F1Z5)."
    return True, s


def _is_intra_state(customer_state: str, store_state: str, customer_state_code: str = "", store_state_code: str = "") -> bool:
    c_code = get_state_code(customer_state, customer_state_code)
    s_code = get_state_code(store_state, store_state_code)
    if c_code and s_code:
        return c_code == s_code
    return bool(
        store_state
        and customer_state
        and customer_state.strip().lower() == store_state.strip().lower()
    )


def calculate_gst_breakdown(
    amount,
    gst_rate=5.0,
    customer_state="",
    store_state="Telangana",
    tax_mode="inclusive",
    *,
    gst_registered=True,
    tax_classification="Taxable",
    customer_state_code="",
    store_state_code="",
):
    """
    Calculate deterministic Indian GST split (Intra-State CGST+SGST vs Inter-State IGST).
    Supports unregistered boutiques and Exempt/Nil-Rated/Zero-Rated classifications cleanly.
    """
    amt = max(0.0, float(amount or 0))
    cls_clean = str(tax_classification or "Taxable").strip()
    if cls_clean not in TAX_CLASSIFICATIONS:
        cls_clean = "Taxable"

    if not gst_registered or cls_clean in ("Exempt", "Nil Rated", "Zero Rated"):
        rate = 0.0
    else:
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

    intra = _is_intra_state(customer_state, store_state, customer_state_code, store_state_code)
    if rate <= 0:
        cgst = 0.0
        sgst = 0.0
        igst = 0.0
        supply_type = "Non-GST / Exempt" if not gst_registered else f"{cls_clean} (0% GST)"
    elif intra:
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
        "tax_classification": cls_clean,
        "gst_registered": bool(gst_registered),
        "tax_mode": mode,
        "taxable_value": taxable,
        "cgst_amount": cgst,
        "sgst_amount": sgst,
        "igst_amount": igst,
        "total_gst": round(cgst + sgst + igst, 2),
        "gross_total": gross,
        "supply_type": supply_type,
        "store_state_code": get_state_code(store_state, store_state_code),
        "customer_state_code": get_state_code(customer_state, customer_state_code),
        "validated": abs((cgst + sgst + igst) - total_gst) <= 0.02,
    }


def make_invoice_number(prefix="TATHVA-INV", when=None, dealer_id="tathva_default", doc_type="invoice"):
    """Generate a monotonic sequential invoice or credit note number atomically."""
    dt = when or datetime.now()
    clean_pre = re.sub(r"[^A-Za-z0-9_-]", "", str(prefix or "TATHVA-INV").upper()) or "TATHVA-INV"
    did = get_active_dealer_id(dealer_id)
    ym = dt.strftime("%Y%m")
    seq_key = f"{did}::{doc_type}::{clean_pre}::{ym}"
    assigned = {"seq": 1}

    def _inc(data):
        if not isinstance(data, dict):
            data = {}
        nxt = int(data.get(seq_key, 0) or 0) + 1
        data[seq_key] = nxt
        assigned["seq"] = nxt
        return data

    atomic_update_json(SEQUENCE_FILE, {}, _inc)
    if doc_type == "credit_note":
        return f"{clean_pre}-CN-{ym}-{assigned['seq']:06d}"
    return f"{clean_pre}-{ym}-{assigned['seq']:06d}"


def _is_boutique_gst_registered(cfg: dict) -> bool:
    gstin = str(cfg.get("gstin") or "").strip()
    if gstin:
        ok, _ = validate_gstin(gstin)
        return ok
    return bool(cfg.get("gst_registered", False)) and bool(gstin)


def generate_order_invoice_pdf_bytes(order, business_config=None):
    """Generate a crisp, structured A4 GST Tax Invoice / Bill of Supply / Credit Note PDF via ReportLab."""
    if not isinstance(order, dict) or not order.get("order_id"):
        return {"success": False, "error": "Valid order record is required."}

    cfg = business_config or load_business_config()
    biz_name = cfg.get("legal_business_name") or cfg.get("business_name", "TATHVA")
    trade_name = cfg.get("business_name", "TATHVA")
    raw_gstin = str(cfg.get("gstin") or "").strip().upper()
    gst_ok, clean_gstin = validate_gstin(raw_gstin)
    is_registered = bool(gst_ok and clean_gstin)
    gstin_display = clean_gstin if is_registered else "Unregistered (Non-GST Bill of Supply)"

    store_state = cfg.get("store_state", "Telangana")
    store_code = get_state_code(store_state, cfg.get("state_code", ""))
    store_addr = cfg.get("address", "") or "Boutique Address Not Configured"
    store_phone = cfg.get("contact_phone", "")
    store_email = cfg.get("contact_email", "")

    addr = order.get("delivery_address") or {}
    cust_state = addr.get("state", "")
    cust_code = get_state_code(cust_state)
    gst_rate = float(order.get("gst_rate", 5.0) or 5.0)
    hsn = order.get("hsn_code", "6204")
    tax_cls = order.get("tax_classification", "Taxable")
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
            gst_registered=is_registered,
            tax_classification=tax_cls,
            store_state_code=store_code,
        )
        taxable, cgst, sgst, igst, total_gst = (
            brk["taxable_value"],
            brk["cgst_amount"],
            brk["sgst_amount"],
            brk["igst_amount"],
            brk["total_gst"],
        )
        supply_type = brk["supply_type"]

    inv_no = order.get("invoice_number") or f"INV-{order['order_id']}"
    is_cancelled = str(order.get("status", "")).lower() == "cancelled"
    cn_no = order.get("credit_note_number") or (f"CN-{inv_no}" if is_cancelled else "")
    doc_title = (
        "TAX CREDIT NOTE (CANCELLED ORDER)"
        if is_cancelled
        else ("TAX INVOICE" if is_registered else "BILL OF SUPPLY / RETAIL RECEIPT")
    )

    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=16 * mm,
        rightMargin=16 * mm,
        topMargin=14 * mm,
        bottomMargin=14 * mm,
        title=f"{inv_no}",
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("TathvaTitle", parent=styles["Heading1"], fontSize=15, textColor=colors.white, leading=19)
    sub_style = ParagraphStyle("TathvaSub", parent=styles["Normal"], fontSize=9, textColor=colors.HexColor("#FAF8F5"), leading=12)
    normal = ParagraphStyle("TathvaBody", parent=styles["Normal"], fontSize=9.5, textColor=colors.HexColor("#1F2937"), leading=13)
    bold = ParagraphStyle("TathvaBold", parent=normal, fontName="Helvetica-Bold")
    small = ParagraphStyle("TathvaSmall", parent=styles["Normal"], fontSize=8, textColor=colors.HexColor("#4B5563"), leading=11)

    elements = []

    # Header Banner
    hdr_table = Table(
        [
            [Paragraph(f"<b>{biz_name}</b> — {doc_title}", title_style)],
            [
                Paragraph(
                    f"Trade Name: {trade_name} &nbsp;|&nbsp; GSTIN: {gstin_display} &nbsp;|&nbsp; "
                    f"State: {store_state} ({store_code or 'N/A'})",
                    sub_style,
                )
            ],
            [Paragraph(f"Address: {store_addr}" + (f" | Ph: {store_phone}" if store_phone else "") + (f" | {store_email}" if store_email else ""), sub_style)],
        ],
        colWidths=[178 * mm],
    )
    hdr_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#6D1748")),
                ("LEFTPADDING", (0, 0), (-1, -1), 10),
                ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                ("TOPPADDING", (0, 0), (-1, 0), 10),
                ("BOTTOMPADDING", (0, -1), (-1, -1), 10),
                ("LINEBELOW", (0, -1), (-1, -1), 2.5, colors.HexColor("#D6A63C")),
            ]
        )
    )
    elements.append(hdr_table)
    elements.append(Spacer(1, 6 * mm))

    # Invoice & Customer Metadata
    inv_meta = (
        f"<b>Document No:</b> {cn_no if is_cancelled else inv_no}<br/>"
        + (f"<b>Original Invoice:</b> {inv_no}<br/>" if is_cancelled else "")
        + f"<b>Order ID:</b> {order['order_id']}<br/>"
        f"<b>Order Date:</b> {str(order.get('order_date', ''))[:10]}<br/>"
        f"<b>Payment:</b> {order.get('payment_method', 'COD')} ({order.get('payment_status', '')})"
    )
    cust_meta = (
        f"<b>Billed / Shipped To:</b><br/>"
        f"{order.get('customer_name', '')}<br/>"
        f"Mobile: {order.get('phone', '')}<br/>"
        f"{addr.get('house_number', '')}, {addr.get('street', '')}<br/>"
        f"{addr.get('city', '')}, {cust_state} ({cust_code or 'N/A'}) - {addr.get('pincode', '')}<br/>"
        f"<b>Supply Type:</b> {supply_type}"
    )
    meta_table = Table(
        [[Paragraph(cust_meta, normal), Paragraph(inv_meta, normal)]],
        colWidths=[96 * mm, 82 * mm],
    )
    meta_table.setStyle(
        TableStyle(
            [
                ("BOX", (0, 0), (-1, -1), 0.8, colors.HexColor("#D6A63C")),
                ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E5DDD0")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#FFFDF9")),
                ("PADDING", (0, 0), (-1, -1), 7),
            ]
        )
    )
    elements.append(meta_table)
    elements.append(Spacer(1, 6 * mm))

    # Line Item & Tax Breakdown Table
    qty = int(order.get("quantity", 1) or 1)
    unit_p = float(order.get("unit_price", 0) or 0)
    gross_sub = float(order.get("subtotal", total_amt) or 0)
    disc_amt = float(order.get("discount_amount", 0) or 0)
    loy_disc = float(order.get("loyalty_discount_inr", 0) or 0)
    deliv = float(order.get("delivery_charge", 0) or 0)

    item_rows = [
        [
            Paragraph("<b>Item Description</b>", bold),
            Paragraph("<b>HSN</b>", bold),
            Paragraph("<b>Qty</b>", bold),
            Paragraph("<b>Rate (INR)</b>", bold),
            Paragraph("<b>Taxable (INR)</b>", bold),
            Paragraph("<b>GST %</b>", bold),
            Paragraph("<b>Tax (INR)</b>", bold),
            Paragraph("<b>Total (INR)</b>", bold),
        ],
        [
            Paragraph(f"{order.get('product_name', '')} (Size: {order.get('size', '')})<br/><font size='7.5'>Class: {tax_cls}</font>", normal),
            Paragraph(str(hsn), normal),
            Paragraph(str(qty), normal),
            Paragraph(f"{unit_p:,.2f}", normal),
            Paragraph(f"{taxable:,.2f}", normal),
            Paragraph(f"{gst_rate:g}%", normal),
            Paragraph(f"{total_gst:,.2f}", normal),
            Paragraph(f"{total_amt:,.2f}", normal),
        ],
    ]
    item_table = Table(
        item_rows,
        colWidths=[54 * mm, 16 * mm, 12 * mm, 21 * mm, 22 * mm, 14 * mm, 19 * mm, 20 * mm],
    )
    item_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F3EDE5")),
                ("BOX", (0, 0), (-1, -1), 0.8, colors.HexColor("#6D1748")),
                ("INNERGRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#D6A63C")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("ALIGN", (1, 1), (-1, -1), "RIGHT"),
                ("ALIGN", (1, 1), (2, 1), "CENTER"),
                ("PADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    elements.append(item_table)
    elements.append(Spacer(1, 5 * mm))

    # Tax Summary & Totals
    summary_rows = [
        ["Gross Item Subtotal", f"INR {gross_sub:,.2f}"],
        [f"Coupon / Offer Discount ({order.get('applied_coupon_code') or order.get('discount_label') or 'None'})", f"- INR {disc_amt:,.2f}"],
        ["Loyalty Points Discount", f"- INR {loy_disc:,.2f}"],
        ["Delivery Charge", f"INR {deliv:,.2f}"],
        ["Taxable Value", f"INR {taxable:,.2f}"],
        [f"CGST ({gst_rate / 2:g}%)" if cgst > 0 else "CGST", f"INR {cgst:,.2f}"],
        [f"SGST ({gst_rate / 2:g}%)" if sgst > 0 else "SGST", f"INR {sgst:,.2f}"],
        [f"IGST ({gst_rate:g}%)" if igst > 0 else "IGST", f"INR {igst:,.2f}"],
        ["Total GST Tax", f"INR {total_gst:,.2f}"],
        [Paragraph("<b>FINAL PAYABLE AMOUNT</b>", bold), Paragraph(f"<b>INR {total_amt:,.2f}</b>", bold)],
    ]
    sum_table = Table(summary_rows, colWidths=[122 * mm, 56 * mm])
    sum_table.setStyle(
        TableStyle(
            [
                ("BOX", (0, 0), (-1, -1), 0.8, colors.HexColor("#D6A63C")),
                ("INNERGRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#E5DDD0")),
                ("ALIGN", (1, 0), (1, -1), "RIGHT"),
                ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#FAF2EE")),
                ("PADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    elements.append(sum_table)
    elements.append(Spacer(1, 8 * mm))

    footer_note = (
        "This is a computer-generated document from the TATHVA Commerce Platform. "
        + (
            "Boutique GSTIN is not configured; issued as a Non-GST Retail Bill of Supply without tax credit claims."
            if not is_registered
            else "Verify GSTIN and HSN classifications in Business Settings before statutory GSTR filing."
        )
    )
    elements.append(Paragraph(footer_note, small))

    doc.build(elements)
    fname = f"{cn_no if is_cancelled and cn_no else inv_no}.pdf"
    return {"success": True, "pdf_bytes": buf.getvalue(), "filename": fname}


def admin_generate_gst_report(auth_session, start_date=None, end_date=None, dealer_id=None):
    from tools.admin_tool import _require_admin

    denied = _require_admin(auth_session, required_perm="gst_billing")
    if denied:
        return denied

    cfg = load_business_config()
    did = get_active_dealer_id(dealer_id or cfg.get("dealer_id"))
    store_state = cfg.get("store_state", "Telangana")
    store_code = get_state_code(store_state, cfg.get("state_code", ""))
    tax_mode = cfg.get("gst_tax_mode", "inclusive")
    is_registered = _is_boutique_gst_registered(cfg)
    orders = _load_orders()

    s_dt = date.fromisoformat(str(start_date)[:10]) if start_date else None
    e_dt = date.fromisoformat(str(end_date)[:10]) if end_date else None

    active_rows = []
    cancelled_rows = []
    validation_errors = 0

    hsn_agg = defaultdict(lambda: {"HSN": "", "Invoices": 0, "Qty": 0, "Taxable Value": 0.0, "CGST": 0.0, "SGST": 0.0, "IGST": 0.0, "Total Tax": 0.0, "Total Value": 0.0})
    rate_agg = defaultdict(lambda: {"GST %": 0.0, "Invoices": 0, "Taxable Value": 0.0, "CGST": 0.0, "SGST": 0.0, "IGST": 0.0, "Total Tax": 0.0})
    month_agg = defaultdict(lambda: {"Month": "", "Active Invoices": 0, "Credit Notes": 0, "Taxable Sales": 0.0, "Total Tax": 0.0, "Gross Sales": 0.0})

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
            gst_registered=is_registered,
            tax_classification=o.get("tax_classification", "Taxable"),
            store_state_code=store_code,
        )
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
            taxable, cgst, sgst, igst, total_gst = (
                brk["taxable_value"],
                brk["cgst_amount"],
                brk["sgst_amount"],
                brk["igst_amount"],
                brk["total_gst"],
            )

        if not is_valid:
            validation_errors += 1

        hsn_code = str(o.get("hsn_code", "6204") or "6204")
        month_key = o_day_str[:7] if len(o_day_str) >= 7 else "Unknown"
        row = {
            "Invoice No": o.get("invoice_number") or f"INV-{o.get('order_id')}",
            "Credit Note No": o.get("credit_note_number", ""),
            "Order ID": o.get("order_id"),
            "Date": o_day_str,
            "Customer": o.get("customer_name", ""),
            "Place of Supply": addr.get("state", ""),
            "State Code": get_state_code(addr.get("state", "")),
            "HSN": hsn_code,
            "GST %": rate if is_registered else 0.0,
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
            m_rec = month_agg[month_key]
            m_rec["Month"] = month_key
            m_rec["Credit Notes"] += 1
        else:
            active_rows.append(row)
            h_rec = hsn_agg[hsn_code]
            h_rec["HSN"] = hsn_code
            h_rec["Invoices"] += 1
            h_rec["Qty"] += int(o.get("quantity", 1) or 1)
            h_rec["Taxable Value"] = round(h_rec["Taxable Value"] + taxable, 2)
            h_rec["CGST"] = round(h_rec["CGST"] + cgst, 2)
            h_rec["SGST"] = round(h_rec["SGST"] + sgst, 2)
            h_rec["IGST"] = round(h_rec["IGST"] + igst, 2)
            h_rec["Total Tax"] = round(h_rec["Total Tax"] + total_gst, 2)
            h_rec["Total Value"] = round(h_rec["Total Value"] + tot, 2)

            r_key = row["GST %"]
            r_rec = rate_agg[r_key]
            r_rec["GST %"] = r_key
            r_rec["Invoices"] += 1
            r_rec["Taxable Value"] = round(r_rec["Taxable Value"] + taxable, 2)
            r_rec["CGST"] = round(r_rec["CGST"] + cgst, 2)
            r_rec["SGST"] = round(r_rec["SGST"] + sgst, 2)
            r_rec["IGST"] = round(r_rec["IGST"] + igst, 2)
            r_rec["Total Tax"] = round(r_rec["Total Tax"] + total_gst, 2)

            m_rec = month_agg[month_key]
            m_rec["Month"] = month_key
            m_rec["Active Invoices"] += 1
            m_rec["Taxable Sales"] = round(m_rec["Taxable Sales"] + taxable, 2)
            m_rec["Total Tax"] = round(m_rec["Total Tax"] + total_gst, 2)
            m_rec["Gross Sales"] = round(m_rec["Gross Sales"] + tot, 2)

    summary = {
        "dealer_id": did,
        "gst_registered": is_registered,
        "gstin": cfg.get("gstin", "") or "Unregistered / Not Set",
        "store_state": store_state,
        "state_code": store_code,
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
        "Invoice No", "Credit Note No", "Order ID", "Date", "Customer", "Place of Supply", "State Code", "Supply Type",
        "HSN", "GST %", "Taxable Value", "CGST", "SGST", "IGST", "Total Tax", "Invoice Total", "Status", "Math Verified",
    ]
    writer = csv.DictWriter(csv_buf, fieldnames=cols)
    writer.writeheader()
    for r in active_rows + cancelled_rows:
        writer.writerow({c: r.get(c, "") for c in cols})

    hsn_rows = sorted(hsn_agg.values(), key=lambda x: x["HSN"])
    rate_rows = sorted(rate_agg.values(), key=lambda x: x["GST %"])
    monthly_rows = sorted(month_agg.values(), key=lambda x: x["Month"], reverse=True)

    return {
        "success": True,
        "summary": summary,
        "rows": active_rows,
        "credit_notes": cancelled_rows,
        "hsn_summary": hsn_rows,
        "rate_summary": rate_rows,
        "monthly_summary": monthly_rows,
        "gstr1_csv": csv_buf.getvalue(),
    }

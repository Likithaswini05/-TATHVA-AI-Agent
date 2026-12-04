import copy
import re

NOT_SPECIFIED = "Not specified by seller"

CANONICAL_CATEGORIES = [
    "Sarees",
    "Anarkali Dresses",
    "Kurtis",
    "Suit Sets",
    "Gowns",
]

CATEGORY_SUBCATEGORIES = {
    "Sarees": ["Designer Silk Sarees", "Bridal Sarees", "Handloom Sarees", "Festive Sarees"],
    "Anarkali Dresses": ["Floral Anarkali", "Partywear Anarkali", "Festive Anarkali", "Bridal Anarkali"],
    "Kurtis": ["Embroidered Kurtis", "Printed Cotton Kurtis", "Straight Kurtis", "Festive Kurtis"],
    "Suit Sets": ["Embroidered Suit Sets", "Traditional Suit Sets", "Chanderi Suit Sets", "Palazzo Suit Sets"],
    "Gowns": ["Partywear Gowns", "Embroidered Gowns", "Evening Gowns", "Reception Gowns"],
}

STANDARD_IMAGE_VIEWS = [
    "Front view",
    "Back view",
    "Side view",
    "Full-length view",
    "Fabric close-up",
    "Embroidery close-up",
    "Border close-up",
    "Model wearing the outfit",
    "Additional detail",
]

DEFAULT_SIZE_CHART = {
    "XS": {"chest_in": 32, "waist_in": 26, "hip_in": 35, "shoulder_in": 13.5},
    "S": {"chest_in": 34, "waist_in": 28, "hip_in": 37, "shoulder_in": 14.0},
    "M": {"chest_in": 36, "waist_in": 30, "hip_in": 39, "shoulder_in": 14.5},
    "L": {"chest_in": 38, "waist_in": 32, "hip_in": 41, "shoulder_in": 15.0},
    "XL": {"chest_in": 40, "waist_in": 34, "hip_in": 43, "shoulder_in": 15.5},
    "XXL": {"chest_in": 42, "waist_in": 36, "hip_in": 45, "shoulder_in": 16.0},
}

DEFAULT_SHIPPING_INFO = (
    "Standard dispatch within 2–4 business days across India. "
    "Order tracking and delivery address confirmation are verified at checkout."
)

DEFAULT_RETURN_POLICY = (
    "7-day return/exchange on unused, unwashed items with original tags intact. "
    "Custom-stitched or altered pieces are non-returnable unless damaged on arrival."
)


def inches_to_cm(val):
    try:
        return round(float(val) * 2.54, 1)
    except (TypeError, ValueError):
        return None


def cm_to_inches(val):
    try:
        return round(float(val) / 2.54, 1)
    except (TypeError, ValueError):
        return None


def format_measurement_value(value, unit="inches"):
    """Format a numeric or string measurement cleanly in inches or centimetres."""
    if value in (None, "", []):
        return NOT_SPECIFIED
    if isinstance(value, (int, float)):
        if unit == "cm":
            return f"{inches_to_cm(value)} cm ({value} in)"
        return f"{value} in ({inches_to_cm(value)} cm)"
    text = str(value).strip()
    if not text:
        return NOT_SPECIFIED
    num_match = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(in|inch|inches|cm)?", text.lower())
    if num_match:
        num = float(num_match.group(1))
        src_unit = num_match.group(2) or "in"
        if "cm" in src_unit:
            in_val = cm_to_inches(num)
            return f"{num} cm ({in_val} in)" if unit == "cm" else f"{in_val} in ({num} cm)"
        cm_val = inches_to_cm(num)
        return f"{cm_val} cm ({num} in)" if unit == "cm" else f"{num} in ({cm_val} cm)"
    return text


def get_price_display(product):
    """Return (selling_price, original_price, discount_percent) backward-compatibly."""
    selling = float((product or {}).get("price", 0) or 0)
    basic = (product or {}).get("basic") or {}
    orig = float((product or {}).get("original_price") or basic.get("original_price") or 0)
    discount = float(basic.get("discount_percent", (product or {}).get("discount_percent", 0)) or 0)

    if orig > selling > 0:
        calc_disc = round(((orig - selling) / orig) * 100.0, 1)
        return selling, orig, (discount if 0 < discount < 100 else calc_disc)
    if 0 < discount < 100 and selling > 0:
        discounted = round(selling * (1.0 - discount / 100.0), 2)
        return discounted, selling, discount
    return selling, 0.0, 0.0


def effective_price(product):
    selling, _, disc = get_price_display(product)
    return selling, disc


def normalize_product(raw_product):
    """
    Return a backward-compatible normalized copy of a product dict supporting all TATHVA 3.0 fields
    without ever inventing missing fabric composition, measurements, or seller verification.
    """
    p = copy.deepcopy(raw_product or {})

    p.setdefault("id", "")
    p.setdefault("dealer_id", "tathva_default")
    p.setdefault("name", "")
    p.setdefault("category", "Fashion")
    p.setdefault("price", 0)
    p.setdefault("original_price", 0)
    p.setdefault("sizes", [])
    colour = p.get("color") or p.get("colour") or ""
    p["color"] = colour
    p.setdefault("stock", 0)
    p.setdefault("low_stock_threshold", 3)
    p.setdefault("hsn_code", "6204")
    p.setdefault("gst_rate", 5.0)
    p.setdefault("tax_classification", "Taxable")
    p.setdefault("description", "")

    basic = p.setdefault("basic", {})
    basic.setdefault("subcategory", "")
    basic.setdefault("brand_designer", "TATHVA Couture")
    basic.setdefault("color_variations", [colour] if colour else [])
    basic.setdefault("pattern", "")
    basic.setdefault("occasion", [])
    basic.setdefault("season", "")
    basic.setdefault("discount_percent", 0)
    basic.setdefault("sku", p.get("id", ""))
    tags_raw = p.get("tags") if isinstance(p.get("tags"), list) else basic.get("tags")
    if not isinstance(tags_raw, list):
        tags_raw = [t.strip() for t in str(tags_raw or "").split(",") if t.strip()]
    p["tags"] = list(tags_raw)
    basic["tags"] = list(tags_raw)
    if p.get("original_price"):
        basic["original_price"] = p.get("original_price")
    elif basic.get("original_price"):
        p["original_price"] = basic.get("original_price")
    basic.setdefault("status", "Active" if int(p.get("stock", 0) or 0) > 0 else "Out of Stock")

    fabric = p.setdefault("fabric", {})
    for key in (
        "fabric_name",
        "composition",
        "material_percentage",
        "quality_grade",
        "texture",
        "thickness",
        "gsm",
        "breathability",
        "transparency",
        "stretchability",
        "drape",
        "softness",
        "comfort",
        "seasonal_suitability",
        "lining_material",
        "inner_fabric",
    ):
        fabric.setdefault(key, "")

    meas = p.setdefault("measurements", {})
    meas.setdefault("unit_preference", "inches")
    meas.setdefault("size_chart", {})
    for key in (
        # Saree
        "saree_length",
        "saree_width",
        "blouse_piece_included",
        "blouse_piece_length",
        "border_dimensions",
        # Dress
        "total_length",
        "chest_bust",
        "waist",
        "hip",
        "shoulder",
        "sleeve_length",
        "neck_depth",
        "flare",
        # Kurti
        "kurti_length",
        "chest",
        "sleeve",
        "bottom_included",
        "bottom_length",
        # Lehenga
        "lehenga_length",
        "waist_range",
        "dupatta_length",
        "dupatta_width",
        "blouse_measurements",
        "cancan_available",
    ):
        meas.setdefault(key, "")

    design = p.setdefault("design", {})
    for key in (
        "stitching_type",
        "neck_design",
        "sleeve_design",
        "back_design",
        "fit",
        "silhouette",
        "embroidery",
        "zari_work",
        "mirror_work",
        "sequins",
        "beads",
        "stone_work",
        "thread_work",
        "craft_method",
        "print_type",
        "border_design",
        "closure_type",
        "lining_available",
    ):
        design.setdefault(key, "")

    p.setdefault("package_contents", "")

    care = p.setdefault("care", {})
    for key in (
        "washing_method",
        "dry_clean",
        "ironing_temp",
        "storage",
        "fabric_specific_care",
        "special_precautions",
    ):
        care.setdefault(key, "")

    if not isinstance(p.get("images"), list):
        p["images"] = []

    ver = p.setdefault("verification", {})
    ver.setdefault("seller_verified", False)
    ver.setdefault(
        "verified_sections",
        {
            "basic": False,
            "fabric": False,
            "measurements": False,
            "design": False,
            "package_contents": False,
            "care": False,
            "images": False,
            "origin_authenticity": False,
        },
    )
    ver.setdefault("verified_by", "")
    ver.setdefault("verified_at", "")
    ver.setdefault("origin", "")
    ver.setdefault("authenticity_note", "")

    p.setdefault("shipping_info", DEFAULT_SHIPPING_INFO)
    p.setdefault("return_policy", DEFAULT_RETURN_POLICY)
    if not isinstance(p.get("faqs"), list):
        p["faqs"] = []

    return p


def get_product_completeness(product):
    """Evaluate how complete and seller-verified a product's information is."""
    p = normalize_product(product)
    basic = p["basic"]
    fabric = p["fabric"]
    meas = p["measurements"]
    care = p["care"]
    ver = p["verification"]

    basic_complete = all(
        [
            bool(p.get("id")),
            bool(p.get("name")),
            bool(p.get("category")),
            float(p.get("price", 0) or 0) > 0,
            bool(p.get("sizes")),
            bool(p.get("color")),
            bool(p.get("description")),
            bool(basic.get("sku")),
        ]
    )

    fabric_complete = bool(fabric.get("fabric_name") and (fabric.get("composition") or fabric.get("texture")))

    cat_l = (p.get("category") or "").lower()
    if "saree" in cat_l:
        meas_complete = bool(meas.get("saree_length") and meas.get("saree_width"))
    elif "kurti" in cat_l:
        meas_complete = bool(meas.get("kurti_length") and (meas.get("chest") or meas.get("chest_bust") or meas.get("size_chart")))
    elif "suit" in cat_l:
        meas_complete = bool((meas.get("kurti_length") or meas.get("total_length")) and (meas.get("bottom_length") or meas.get("dupatta_length") or meas.get("size_chart")))
    elif "lehenga" in cat_l:
        meas_complete = bool(meas.get("lehenga_length") and meas.get("waist_range"))
    else:
        meas_complete = bool(
            (meas.get("total_length") and (meas.get("chest_bust") or meas.get("size_chart")))
            or meas.get("size_chart")
        )

    images_complete = len(p.get("images", [])) >= 1
    care_complete = bool(care.get("washing_method") or care.get("dry_clean")) and bool(care.get("storage"))
    seller_verified = bool(ver.get("seller_verified"))

    checks = {
        "Basic information complete": basic_complete,
        "Fabric information complete": fabric_complete,
        "Measurements complete": meas_complete,
        "Images complete": images_complete,
        "Care information complete": care_complete,
        "Seller verification complete": seller_verified,
    }
    done_count = sum(1 for v in checks.values() if v)
    percent = round((done_count / len(checks)) * 100)
    return {
        "checks": checks,
        "completed_count": done_count,
        "total_checks": len(checks),
        "percent": percent,
    }

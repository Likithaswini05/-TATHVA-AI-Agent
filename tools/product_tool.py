import re
from pathlib import Path

from tools.db_store import sync_products_to_db
from tools.file_utils import atomic_write_json, locked_read_json
from tools.product_schema import effective_price, normalize_product

PRODUCT_FILE = (
    Path(__file__).resolve().parent.parent
    / "data"
    / "products.json"
)

# Common English and Telugu/Tenglish conversational filler words
STOP_WORDS = {
    "show", "me", "do", "you", "have", "any",
    "what", "is", "the", "price", "of", "find",
    "looking", "for", "available", "please",
    "want", "need", "some", "can", "i",
    "clothing", "clothes", "product", "products",
    "dress", "dresses", "wear", "item", "items",
    "below", "under", "less", "than", "within", "above", "over",
    "in", "with", "size", "sizes", "rs", "inr", "rupees",
    # Telugu / Tenglish / Hinglish conversational words
    "naaku", "naku", "chupinchu", "chupandi", "chupiyandi",
    "kavali", "kaavali", "undha", "unda", "unnaya", "unnaaya",
    "cheppandi", "cheppu", "lopu", "lopala", "kanna", "takkuva",
    "thakkuva", "dharalo", "lo", "oka", "konni", "ki", "enti",
    "mujhe", "dikhao", "dikhaao", "chahiye", "ke", "neeche", "niche",
    "kam", "se", "mein", "me", "aur", "hai", "kya", "wala", "wali",
    "suitable", "match", "matching",
}

# Telugu script / Tenglish synonyms mapped to catalogue terms
TELUGU_SYNONYMS = {
    "చీర": "saree",
    "చీరలు": "saree",
    "చీరె": "saree",
    "cheera": "saree",
    "cheeralu": "saree",
    "sarees": "saree",
    "కుర్తీ": "kurti",
    "కుర్తీలు": "kurti",
    "కుర్తి": "kurti",
    "kurtis": "kurti",
    "suit": "suit",
    "suits": "suit",
    "suit set": "suit",
    "suit sets": "suit",
    "gown": "gown",
    "gowns": "gown",
    "anarkalis": "anarkali",
    "డ్రెస్": "dress",
    "డ్రెస్సులు": "dress",
    "లెహంగా": "lehenga",
    "lehengas": "lehenga",
    "అనార్కలి": "anarkali",
    "పట్టు": "silk",
    "pattu": "silk",
    "సిల్క్": "silk",
    "కాటన్": "cotton",
    "గులాబీ": "pink",
    "పింక్": "pink",
    "ఆకుపచ్చ": "green",
    "గ్రీన్": "green",
    "పచ్చ": "green",
    "నీలం": "blue",
    "బ్లూ": "blue",
    "రాయల్": "royal",
    "పెళ్లి": "wedding",
    "pelli": "wedding",
    "వేడుక": "festive",
    "పండుగ": "festive",
    "ఎండాకాలం": "summer",
}


def load_products(include_drafts=False, dealer_id=None):
    raw = locked_read_json(PRODUCT_FILE, [])
    normalized = [normalize_product(item) for item in raw if isinstance(item, dict)]
    if dealer_id:
        target_did = str(dealer_id).strip().lower()
        normalized = [
            p for p in normalized
            if (str(p.get("dealer_id") or "tathva_default").strip().lower() == target_did)
        ]
    if include_drafts:
        return normalized
    return [
        p for p in normalized
        if (p.get("basic", {}).get("status", "Active") or "Active").lower() != "draft"
    ]


def save_products(products):
    """Safely write product catalogue using locked atomic replacement and SQLite sync."""
    normalized = [normalize_product(item) for item in (products or [])]
    atomic_write_json(PRODUCT_FILE, normalized, indent=4, ensure_ascii=False)
    try:
        sync_products_to_db(normalized)
    except Exception:
        pass


def get_product_by_identifier(identifier, dealer_id=None):
    if not identifier:
        return None
    target = str(identifier).strip().lower()
    for p in load_products(include_drafts=True, dealer_id=dealer_id):
        if p.get("id", "").lower() == target or p.get("name", "").lower() == target:
            return p
    return None


def _normalize_token(token):
    token = token.lower().strip()
    if token in TELUGU_SYNONYMS:
        return TELUGU_SYNONYMS[token]
    if len(token) > 3 and token.endswith("es") and token[:-2] in {"dress"}:
        return token[:-2]
    if len(token) > 3 and token.endswith("s") and not token.endswith("ss"):
        return token[:-1]
    return token


def _extract_inline_constraints(text):
    lowered = text.lower()
    max_price = None
    min_price = None
    inline_size = None

    below_match = re.search(
        r"(?:below|under|less than|upto|up to|within|<=?|lopu|lopala|kanna takkuva|thakkuva)\s*(?:rs\.?|₹|inr)?\s*(\d+)",
        lowered,
    )
    if below_match:
        max_price = int(below_match.group(1))
    else:
        telugu_below = re.search(r"(\d+)\s*(?:lopu|lopala|takkuva|thakkuva|below|under|ke neeche|ke niche|se kam|tak)", lowered)
        if telugu_below:
            max_price = int(telugu_below.group(1))

    above_match = re.search(
        r"(?:above|over|more than|greater than|>=?)\s*(?:rs\.?|₹|inr)?\s*(\d+)",
        lowered,
    )
    if above_match:
        min_price = int(above_match.group(1))

    size_match = re.search(r"\bsize\s+(xs|s|m|l|xl|xxl|free size)\b", lowered)
    if size_match:
        inline_size = size_match.group(1).upper()
        if inline_size == "FREE SIZE":
            inline_size = "Free Size"

    return min_price, max_price, inline_size


def _searchable_blob(product):
    basic = product.get("basic") or {}
    fabric = product.get("fabric") or {}
    design = product.get("design") or {}
    parts = [
        product.get("id", ""),
        basic.get("sku", ""),
        product.get("name", ""),
        product.get("category", ""),
        basic.get("subcategory", ""),
        basic.get("brand_designer", ""),
        product.get("color", product.get("colour", "")),
        " ".join(basic.get("color_variations", [])),
        basic.get("pattern", ""),
        " ".join(basic.get("occasion", [])),
        " ".join(product.get("tags") or basic.get("tags") or []),
        basic.get("season", ""),
        fabric.get("fabric_name", ""),
        fabric.get("composition", ""),
        design.get("stitching_type", ""),
        design.get("silhouette", ""),
        design.get("embroidery", ""),
        design.get("zari_work", ""),
        design.get("mirror_work", ""),
        design.get("thread_work", ""),
        product.get("description", ""),
    ]
    return " ".join(str(x) for x in parts if x).lower()


def search_products_in_list(
    products,
    keyword="",
    max_price=None,
    min_price=None,
    category=None,
    fabric=None,
    color=None,
    size=None,
    occasion=None,
    work_type=None,
    stitching_type=None,
    availability=None,
    style=None,
):
    """Run multilingual English/Telugu/Tenglish/Hinglish search & filters on any product list."""
    products = [normalize_product(p) for p in (products or [])]
    keyword = (keyword or "").strip()

    ext_min, ext_max, ext_size = _extract_inline_constraints(keyword)
    if min_price is None:
        min_price = ext_min
    if max_price is None:
        max_price = ext_max
    if not size and ext_size:
        size = ext_size

    cleaned_for_tokens = keyword
    if ext_max is not None:
        cleaned_for_tokens = re.sub(str(ext_max), " ", cleaned_for_tokens)
    if ext_min is not None:
        cleaned_for_tokens = re.sub(str(ext_min), " ", cleaned_for_tokens)
    if ext_size:
        cleaned_for_tokens = re.sub(r"\bsize\s+" + re.escape(ext_size.lower()) + r"\b", " ", cleaned_for_tokens, flags=re.I)

    raw_tokens = re.findall(r"[\w\u0C00-\u0C7F]+", cleaned_for_tokens.lower())
    keywords = []
    for raw in raw_tokens:
        if raw in STOP_WORDS:
            continue
        norm = _normalize_token(raw)
        if norm and norm not in STOP_WORDS and norm not in keywords:
            keywords.append(norm)

    candidates = []
    for product in products:
        eff_price, _ = effective_price(product)
        if max_price is not None and eff_price > max_price:
            continue
        if min_price is not None and eff_price < min_price:
            continue

        if category and category.lower() != "all":
            cat_norm = _normalize_token(category)
            prod_cat = product.get("category", "").lower()
            if cat_norm not in prod_cat and prod_cat not in category.lower():
                continue

        fab_info = product.get("fabric") or {}
        if fabric and fabric.lower() != "all":
            fab_blob = f"{fab_info.get('fabric_name', '')} {fab_info.get('composition', '')} {product.get('name', '')} {product.get('description', '')}".lower()
            if fabric.lower() not in fab_blob:
                continue

        if color and color.lower() != "all":
            col_blob = f"{product.get('color', '')} {' '.join((product.get('basic') or {}).get('color_variations', []))}".lower()
            if color.lower() not in col_blob:
                continue

        if size and size.lower() != "all":
            prod_sizes = [s.lower() for s in product.get("sizes", [])]
            if size.lower() not in prod_sizes:
                continue

        basic_info = product.get("basic") or {}
        if occasion and occasion.lower() != "all":
            occ_blob = f"{' '.join(basic_info.get('occasion', []))} {product.get('description', '')}".lower()
            if occasion.lower() not in occ_blob:
                continue

        design_info = product.get("design") or {}
        if work_type and work_type.lower() != "all":
            work_blob = " ".join(
                str(design_info.get(k, ""))
                for k in ("embroidery", "zari_work", "mirror_work", "sequins", "beads", "stone_work", "thread_work", "print_type")
            ).lower() + " " + product.get("description", "").lower()
            if work_type.lower() not in work_blob:
                continue

        if stitching_type and stitching_type.lower() != "all":
            st_val = (design_info.get("stitching_type") or "").lower()
            if stitching_type.lower() != st_val:
                continue

        if availability == "In Stock":
            if int(product.get("stock", 0) or 0) <= 0:
                continue
        elif availability == "Out of Stock":
            if int(product.get("stock", 0) or 0) > 0:
                continue

        if style and style.lower() != "all":
            style_blob = f"{design_info.get('silhouette', '')} {basic_info.get('subcategory', '')} {product.get('name', '')} {product.get('description', '')}".lower()
            if style.lower() not in style_blob:
                continue

        candidates.append(product)

    if not keywords:
        return candidates

    exact_matches = []
    partial_matches = []

    for product in candidates:
        blob = _searchable_blob(product)
        matched_count = sum(1 for word in keywords if word in blob)
        if matched_count == len(keywords):
            exact_matches.append(product)
        elif matched_count > 0:
            partial_matches.append((matched_count, product))

    if exact_matches:
        return exact_matches

    partial_matches.sort(key=lambda item: item[0], reverse=True)
    return [item[1] for item in partial_matches]


def search_products(
    keyword="",
    max_price=None,
    min_price=None,
    category=None,
    fabric=None,
    color=None,
    size=None,
    occasion=None,
    work_type=None,
    stitching_type=None,
    availability=None,
    style=None,
):
    return search_products_in_list(
        load_products(),
        keyword=keyword,
        max_price=max_price,
        min_price=min_price,
        category=category,
        fabric=fabric,
        color=color,
        size=size,
        occasion=occasion,
        work_type=work_type,
        stitching_type=stitching_type,
        availability=availability,
        style=style,
    )


def get_similar_products_in_list(product, products, limit=3):
    target_id = product.get("id")
    target_cat = (product.get("category") or "").lower()
    target_col = (product.get("color") or "").lower()
    scored = []
    for p in (products or []):
        if p.get("id") == target_id:
            continue
        score = 0
        if (p.get("category") or "").lower() == target_cat:
            score += 2
        if (p.get("color") or "").lower() == target_col:
            score += 1
        if int(p.get("stock", 0) or 0) > 0:
            score += 1
        scored.append((score, p))
    scored.sort(key=lambda item: item[0], reverse=True)
    return [item[1] for item in scored[:limit]]


def get_similar_products(product, limit=3):
    return get_similar_products_in_list(product, load_products(), limit=limit)


if __name__ == "__main__":
    results = search_products("Show me green clothing")
    for product in results:
        print("\nProduct:", product["name"])
        print("Price: ₹", product["price"])
        print("Color:", product["color"])
        print("Stock:", product["stock"])

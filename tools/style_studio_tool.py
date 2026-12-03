import colorsys
import io
import json
import os
import re
import uuid
from datetime import date, datetime
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI
from PIL import Image, ImageOps, UnidentifiedImageError

from tools.customer_memory import (
    get_customer_memory,
    load_memory,
    _write_memory,
)
from tools.product_schema import NOT_SPECIFIED
from tools.product_tool import load_products

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent
WARDROBE_IMG_DIR = BASE_DIR / "memory" / "wardrobe_images"
CONSULTATION_IMG_DIR = BASE_DIR / "memory" / "consultation_images"

GROQ_BASE_URL = "https://api.groq.com/openai/v1"
CHAT_MODEL = "openai/gpt-oss-120b"

ALLOWED_IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}
MAX_IMAGE_BYTES = 5 * 1024 * 1024  # 5 MB

KNOWN_FABRICS = [
    "banarasi silk",
    "kanjeevaram silk",
    "tussar silk",
    "raw silk",
    "silk",
    "organic cotton",
    "cotton",
    "linen",
    "georgette",
    "chiffon",
    "organza",
    "chanderi",
    "velvet",
    "rayon",
    "crepe",
    "satin",
    "wool",
    "polyester",
    "net",
    "brocade",
]

COLOUR_COMPLEMENTS = {
    "pink": ["green", "gold", "royal blue", "ivory", "cream", "white"],
    "green": ["pink", "gold", "royal blue", "ivory", "wine", "maroon"],
    "royal blue": ["gold", "pink", "green", "ivory", "silver"],
    "blue": ["gold", "pink", "ivory", "yellow", "green"],
    "red": ["gold", "green", "ivory", "cream", "black"],
    "wine": ["gold", "pink", "ivory", "peach", "green"],
    "gold": ["royal blue", "wine", "green", "pink", "red"],
    "yellow": ["pink", "green", "royal blue", "wine"],
    "purple": ["gold", "pink", "ivory", "green"],
    "ivory": ["wine", "royal blue", "green", "pink", "gold"],
    "white": ["royal blue", "pink", "green", "wine", "gold"],
    "black": ["gold", "pink", "red", "silver", "green"],
    "peacock teal": ["gold", "pink", "wine", "ivory"],
}


def _safe_customer_key(customer_id):
    if not isinstance(customer_id, str) or not customer_id.strip():
        return None
    cid = customer_id.strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{3,32}", cid):
        return None
    return cid


def _call_groq_text(system_prompt, user_prompt, temperature=0.4):
    api_key = os.getenv("GROQ_API_KEY", "").strip()
    if not api_key:
        return None, "GROQ_API_KEY is not configured in .env."
    try:
        client = OpenAI(api_key=api_key, base_url=GROQ_BASE_URL)
        resp = client.chat.completions.create(
            model=CHAT_MODEL,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=temperature,
        )
        content = (resp.choices[0].message.content or "").strip()
        return content, None
    except Exception as exc:
        return None, str(exc)


def _language_instruction(language):
    if language and ("telugu" in language.lower() or "తెలుగు" in language):
        return (
            "Respond in clear, friendly Telugu (తెలుగు) using English product names "
            "and ₹ prices so every item is easy to recognize."
        )
    return "Respond in clear, warm, beginner-friendly English."


def _format_catalogue_context(products):
    return json.dumps(
        [
            {
                "id": p.get("id"),
                "name": p.get("name"),
                "category": p.get("category"),
                "price": p.get("price"),
                "color": p.get("color", p.get("colour", "")),
                "sizes": p.get("sizes", []),
                "stock": p.get("stock", 0),
                "fabric": (p.get("fabric") or {}).get("fabric_name") or "",
                "description": p.get("description", ""),
            }
            for p in products
        ],
        ensure_ascii=False,
    )


# ============================================================
# IMAGE VALIDATION & COLOUR ANALYSIS
# ============================================================


def validate_image_upload(file_bytes, filename):
    """Validate uploaded image extension, size, and integrity with Pillow."""
    if not filename or not isinstance(filename, str):
        return {"success": False, "error": "Invalid file name."}

    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_IMAGE_EXTENSIONS:
        return {
            "success": False,
            "error": "Unsupported image type. Please upload PNG, JPG, JPEG, or WEBP.",
        }

    if not file_bytes or len(file_bytes) == 0:
        return {"success": False, "error": "Uploaded image file is empty."}

    if len(file_bytes) > MAX_IMAGE_BYTES:
        return {
            "success": False,
            "error": "Image file is too large (maximum 5 MB allowed).",
        }

    try:
        probe = Image.open(io.BytesIO(file_bytes))
        probe.verify()
        img = Image.open(io.BytesIO(file_bytes))
        img = ImageOps.exif_transpose(img).convert("RGB")
        return {
            "success": True,
            "image": img,
            "width": img.width,
            "height": img.height,
        }
    except (UnidentifiedImageError, OSError, ValueError):
        return {
            "success": False,
            "error": "Could not read image. Please upload a valid, uncorrupted photo.",
        }


def _rgb_to_fashion_colour(r, g, b):
    h, s, v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
    hue_deg = h * 360.0

    if v < 0.16:
        return "Black"
    if s < 0.14:
        if v > 0.88:
            return "White"
        if v > 0.72:
            return "Ivory / Cream"
        return "Grey / Silver"
    if s < 0.28 and v > 0.78 and 25 <= hue_deg <= 55:
        return "Ivory / Cream"

    if hue_deg < 15 or hue_deg >= 345:
        return "Wine / Maroon" if v < 0.50 else ("Pink" if s < 0.55 and v > 0.75 else "Red")
    if 15 <= hue_deg < 38:
        return "Brown / Beige" if v < 0.55 else "Orange"
    if 38 <= hue_deg < 65:
        return "Gold" if (s < 0.75 or v < 0.82) else "Yellow"
    if 65 <= hue_deg < 160:
        return "Green"
    if 160 <= hue_deg < 195:
        return "Peacock Teal"
    if 195 <= hue_deg < 255:
        return "Royal Blue" if v < 0.65 else "Blue"
    if 255 <= hue_deg < 305:
        return "Purple"
    return "Wine" if v < 0.48 else "Pink"


def analyze_outfit_image(file_bytes, filename):
    """Extract real dominant visible colours, aspect-based category hint, and mood from an image."""
    validated = validate_image_upload(file_bytes, filename)
    if not validated.get("success"):
        return validated

    img = validated["image"]
    w, h = img.size
    left, top = int(w * 0.15), int(h * 0.15)
    right, bottom = max(left + 1, int(w * 0.85)), max(top + 1, int(h * 0.85))
    cropped = img.crop((left, top, right, bottom)).resize((120, 120))

    quantized = cropped.quantize(colors=5, method=Image.Quantize.MEDIANCUT)
    palette = quantized.getpalette() or []
    counts = quantized.getcolors() or []
    counts.sort(key=lambda item: item[0], reverse=True)

    detected = []
    seen_names = set()
    hex_palette = []
    saturations = []
    values = []

    for _, color_idx in counts:
        base = color_idx * 3
        if base + 2 >= len(palette):
            continue
        r, g, b = palette[base], palette[base + 1], palette[base + 2]
        _, s, v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
        saturations.append(s)
        values.append(v)
        name = _rgb_to_fashion_colour(r, g, b)
        hex_code = f"#{r:02X}{g:02X}{b:02X}"
        if name not in seen_names:
            seen_names.add(name)
            detected.append(name)
            hex_palette.append({"name": name, "hex": hex_code})

    if not detected:
        detected = ["Classic Neutral"]
        hex_palette = [{"name": "Classic Neutral", "hex": "#D6A63C"}]

    avg_s = sum(saturations) / len(saturations) if saturations else 0.3
    avg_v = sum(values) / len(values) if values else 0.5
    if avg_s > 0.55 and avg_v < 0.72:
        mood = "Festive & Rich"
    elif avg_s > 0.45:
        mood = "Vibrant & Celebratory"
    elif avg_v > 0.75:
        mood = "Soft Pastel / Daytime"
    else:
        mood = "Classic & Elegant"

    aspect = h / max(1, w)
    if aspect >= 1.35:
        garment_guess = "Full-Length Outfit (Saree / Anarkali / Lehenga)"
    elif aspect <= 0.85:
        garment_guess = "Folded / Draped Garment (Saree / Dupatta)"
    else:
        garment_guess = "Kurti / Dress / Top"

    return {
        "success": True,
        "primary_colour": detected[0],
        "dominant_colours": detected[:4],
        "hex_palette": hex_palette[:4],
        "mood": mood,
        "garment_hint": garment_guess,
        "dimensions": f"{w}x{h}",
    }


def _match_catalogue_by_colours(target_colours, products, limit=3):
    normalized = [c.lower() for c in target_colours if c]
    scored = []

    for prod in products:
        prod_col = (prod.get("color") or prod.get("colour") or "").lower()
        score = 0
        reasons = []

        for tc in normalized:
            base_tc = tc.split("/")[0].strip()
            if base_tc in prod_col or prod_col in tc:
                score += 4
                reasons.append(f"Harmonizes with {tc} tone")
            for comp in COLOUR_COMPLEMENTS.get(base_tc, []):
                if comp in prod_col or prod_col in comp:
                    score += 3
                    reasons.append(f"Complements {tc}")

        if int(prod.get("stock", 0) or 0) <= 0:
            score -= 5

        scored.append((score, reasons[0] if reasons else "Versatile TATHVA couture pairing", prod))

    scored.sort(key=lambda item: item[0], reverse=True)
    return [
        {"product": item[2], "match_reason": item[1], "score": item[0]}
        for item in scored[:limit]
    ]


# ============================================================
# 1. MY DIGITAL WARDROBE (SEPARATES AI-DETECTED VS CUSTOMER DETAILS)
# ============================================================


def get_wardrobe_items(customer_id):
    cid = _safe_customer_key(customer_id)
    if not cid:
        return []
    profile = get_customer_memory(cid)
    items = profile.get("wardrobe_items", []) if isinstance(profile, dict) else []
    return items if isinstance(items, list) else []


def add_wardrobe_item(
    customer_id,
    file_bytes,
    filename,
    clothing_type,
    colour,
    title="",
    notes="",
    consent_given=False,
):
    cid = _safe_customer_key(customer_id)
    if not cid:
        return {"success": False, "error": "Valid customer ID / mobile number is required."}

    if consent_given is not True:
        return {
            "success": False,
            "error": "Explicit consent is required before saving personal wardrobe photos.",
        }

    if not isinstance(clothing_type, str) or not clothing_type.strip():
        return {"success": False, "error": "Please select a clothing type."}

    if not isinstance(colour, str) or not colour.strip():
        return {"success": False, "error": "Please specify the clothing colour."}

    analysis = analyze_outfit_image(file_bytes, filename)
    if not analysis.get("success"):
        return analysis

    validated = validate_image_upload(file_bytes, filename)
    if not validated.get("success"):
        return validated

    item_id = "WRD-" + uuid.uuid4().hex[:8].upper()
    customer_dir = (WARDROBE_IMG_DIR / cid).resolve()
    if WARDROBE_IMG_DIR.resolve() not in customer_dir.parents:
        return {"success": False, "error": "Invalid customer storage path."}

    customer_dir.mkdir(parents=True, exist_ok=True)
    img_path = customer_dir / f"{item_id}.jpg"

    img = validated["image"].copy()
    img.thumbnail((900, 900))
    img.save(img_path, format="JPEG", quality=85)

    rel_path = str(img_path.relative_to(BASE_DIR)).replace("\\", "/")

    memory = load_memory()
    profile = memory.setdefault(cid, {})
    wardrobe = profile.setdefault("wardrobe_items", [])

    customer_title = (title or "").strip() or f"{colour.strip()} {clothing_type.strip()}"
    record = {
        "item_id": item_id,
        # Top-level backward-compatible customer fields
        "title": customer_title,
        "clothing_type": clothing_type.strip(),
        "colour": colour.strip(),
        "notes": (notes or "").strip(),
        # Explicit separation: customer-entered vs AI-detected
        "customer_entered": {
            "title": customer_title,
            "clothing_type": clothing_type.strip(),
            "colour": colour.strip(),
            "notes": (notes or "").strip(),
        },
        "ai_detected": {
            "primary_colour": analysis.get("primary_colour"),
            "dominant_colours": analysis.get("dominant_colours", []),
            "hex_palette": analysis.get("hex_palette", []),
            "garment_hint": analysis.get("garment_hint"),
            "mood": analysis.get("mood"),
        },
        "image_path": rel_path,
        "consent_given": True,
        "created_at": datetime.now().isoformat(),
    }
    wardrobe.append(record)
    profile["last_updated"] = datetime.now().isoformat()
    _write_memory(memory)

    return {
        "success": True,
        "message": f"Saved '{record['title']}' to your digital wardrobe.",
        "item": record,
    }


def update_wardrobe_item(customer_id, item_id, title, clothing_type, colour, notes=""):
    cid = _safe_customer_key(customer_id)
    if not cid:
        return {"success": False, "error": "Valid customer ID is required."}

    memory = load_memory()
    profile = memory.get(cid, {})
    wardrobe = profile.get("wardrobe_items", [])
    target = next((i for i in wardrobe if i.get("item_id") == item_id), None)
    if not target:
        return {"success": False, "error": "Wardrobe item not found."}

    if not isinstance(clothing_type, str) or not clothing_type.strip() or not isinstance(colour, str) or not colour.strip():
        return {"success": False, "error": "Clothing type and colour cannot be empty."}

    new_title = (title or "").strip() or f"{colour.strip()} {clothing_type.strip()}"
    target["title"] = new_title
    target["clothing_type"] = clothing_type.strip()
    target["colour"] = colour.strip()
    target["notes"] = (notes or "").strip()
    target["customer_entered"] = {
        "title": new_title,
        "clothing_type": clothing_type.strip(),
        "colour": colour.strip(),
        "notes": (notes or "").strip(),
    }
    target["updated_at"] = datetime.now().isoformat()
    profile["last_updated"] = datetime.now().isoformat()
    _write_memory(memory)
    return {"success": True, "message": f"Updated '{new_title}'.", "item": target}


def delete_wardrobe_item(customer_id, item_id, confirmed=False):
    cid = _safe_customer_key(customer_id)
    if not cid:
        return {"success": False, "error": "Valid customer ID is required."}

    if confirmed is not True:
        return {"success": False, "error": "Confirmation is required to delete a wardrobe item."}

    memory = load_memory()
    profile = memory.get(cid, {})
    wardrobe = profile.get("wardrobe_items", [])
    target = next((i for i in wardrobe if i.get("item_id") == item_id), None)

    if not target:
        return {"success": False, "error": "Wardrobe item not found."}

    img_rel = target.get("image_path", "")
    if img_rel:
        candidate = (BASE_DIR / img_rel).resolve()
        customer_dir = (WARDROBE_IMG_DIR / cid).resolve()
        if customer_dir in candidate.parents and candidate.exists():
            try:
                candidate.unlink()
            except OSError:
                pass

    profile["wardrobe_items"] = [i for i in wardrobe if i.get("item_id") != item_id]
    profile["last_updated"] = datetime.now().isoformat()
    _write_memory(memory)

    return {"success": True, "message": f"Deleted '{target.get('title', item_id)}' from your wardrobe."}


def recommend_catalogue_for_wardrobe(customer_id, language="English"):
    cid = _safe_customer_key(customer_id)
    if not cid:
        return {"success": False, "error": "Valid customer ID is required."}

    wardrobe = get_wardrobe_items(cid)
    if not wardrobe:
        return {
            "success": False,
            "error": "Your digital wardrobe is empty. Add at least one outfit first.",
        }

    products = load_products()
    if not products:
        return {"success": False, "error": "Product catalogue is currently empty."}

    wardrobe_colours = []
    for w in wardrobe:
        if w.get("colour"):
            wardrobe_colours.append(w["colour"])
        ai_det = w.get("ai_detected") or {}
        if ai_det.get("primary_colour"):
            wardrobe_colours.append(ai_det["primary_colour"])

    wardrobe_types = {w.get("clothing_type", "").lower() for w in wardrobe}
    matched = _match_catalogue_by_colours(wardrobe_colours, products, limit=len(products))

    matched.sort(
        key=lambda m: (
            0 if m["product"].get("category", "").lower() not in wardrobe_types else 1,
            -m["score"],
        )
    )
    top_matches = matched[:3]

    sys_prompt = (
        "You are TATHVA's AI Wardrobe Stylist. "
        + _language_instruction(language)
        + " Only recommend products that exist in the provided TATHVA catalogue JSON. "
        "Note both customer-entered colours and AI-detected image colours clearly without inventing products or prices."
    )
    user_prompt = (
        f"Customer Wardrobe Items:\n{json.dumps(wardrobe, ensure_ascii=False)}\n\n"
        f"TATHVA Actual Product Catalogue:\n{_format_catalogue_context(products)}\n\n"
        "Recommend the best 2-3 catalogue items that pair well with or fill gaps in their wardrobe, "
        "explaining why each colour and style matches."
    )

    ai_text, ai_err = _call_groq_text(sys_prompt, user_prompt)
    if not ai_text:
        lines = [
            f"Based on your {len(wardrobe)} wardrobe piece(s), here are matching TATHVA catalogue picks:"
        ]
        for entry in top_matches:
            p = entry["product"]
            lines.append(
                f"- **{p['name']}** ({p['category']}, {p.get('color', '')}, ₹{p['price']}) — {entry['match_reason']}"
            )
        if ai_err:
            lines.append(f"\n*(AI styling note unavailable: {ai_err})*")
        ai_text = "\n".join(lines)

    return {
        "success": True,
        "advice": ai_text,
        "recommended_products": [m["product"] for m in top_matches],
        "ai_powered": ai_err is None,
    }


# ============================================================
# 2. MATCH MY OUTFIT (RANKED BEST MATCHES + ALTERNATIVE LOOKS)
# ============================================================


def match_uploaded_outfit(
    file_bytes,
    filename,
    garment_type="Saree",
    occasion="Festive",
    notes="",
    language="English",
):
    analysis = analyze_outfit_image(file_bytes, filename)
    if not analysis.get("success"):
        return analysis

    products = load_products()
    ranked = _match_catalogue_by_colours(analysis["dominant_colours"], products, limit=len(products))
    best_matches = [m for m in ranked if m["score"] >= 3][:2]
    if not best_matches and ranked:
        best_matches = ranked[:1]
    best_ids = {m["product"]["id"] for m in best_matches}
    alternative_looks = [m for m in ranked if m["product"]["id"] not in best_ids][:2]

    sys_prompt = (
        "You are TATHVA's Indian Couture Stylist. "
        + _language_instruction(language)
        + "\nSTRICT RULES:\n"
        "1. Base your colour observation ONLY on the extracted visible colours provided.\n"
        "2. Explain why each Best Match and Alternative Look from the actual catalogue works.\n"
        "3. Never invent catalogue products or prices.\n"
        "4. Under 'AI Styling Ideas (Blouse & Accessories)', suggest blouse colours/necklines, jewellery, and footwear clearly labeled as styling ideas (not sold in TATHVA catalogue)."
    )
    user_prompt = (
        f"Uploaded Garment Type: {garment_type} (Image aspect hint: {analysis.get('garment_hint')})\n"
        f"Occasion: {occasion}\n"
        f"Customer Notes: {notes or 'None'}\n"
        f"AI-Detected Visible Colours: {', '.join(analysis['dominant_colours'])}\n"
        f"Visual Mood: {analysis['mood']}\n\n"
        f"Best Catalogue Matches: {_format_catalogue_context([m['product'] for m in best_matches])}\n"
        f"Alternative Catalogue Looks: {_format_catalogue_context([m['product'] for m in alternative_looks])}\n\n"
        "Provide:\n"
        "1) Visible style & colour summary\n"
        "2) Why Best Matches work & Alternative Looks\n"
        "3) AI Styling Ideas: Blouse combinations, jewellery, and accessories."
    )

    ai_text, ai_err = _call_groq_text(sys_prompt, user_prompt)
    if not ai_text:
        ai_text = (
            f"**AI-Detected Colours:** {', '.join(analysis['dominant_colours'])} ({analysis['mood']})\n\n"
            "**Best Catalogue Matches:**\n"
            + "\n".join(
                f"- **{m['product']['name']}** (₹{m['product']['price']}) — {m['match_reason']}"
                for m in best_matches
            )
            + "\n\n**AI Blouse & Accessory Ideas (Styling Suggestions):**\n"
            "- Contrast antique-gold or ivory blouse with jhumkas and a metallic clutch."
        )

    return {
        "success": True,
        "analysis": analysis,
        "garment_type": garment_type,
        "catalogue_matches": ranked[:3],
        "best_matches": best_matches,
        "alternative_looks": alternative_looks,
        "advice": ai_text,
        "ai_powered": ai_err is None,
    }


# ============================================================
# 3. OCCASION COUNTDOWN STYLIST
# ============================================================


def calculate_countdown(occasion_date_str):
    try:
        target = date.fromisoformat(str(occasion_date_str).strip())
    except ValueError:
        return None
    delta = (target - date.today()).days
    if delta > 0:
        label = f"{delta} day{'s' if delta != 1 else ''} remaining"
    elif delta == 0:
        label = "Today is the occasion!"
    else:
        label = f"{abs(delta)} day{'s' if abs(delta) != 1 else ''} ago"
    return {"days": delta, "label": label, "date": target.isoformat()}


def get_occasion_plans(customer_id):
    cid = _safe_customer_key(customer_id)
    if not cid:
        return []
    profile = get_customer_memory(cid)
    plans = profile.get("occasion_plans", []) if isinstance(profile, dict) else []
    return plans if isinstance(plans, list) else []


def _build_occasion_recommendation(occasion, occasion_date_str, budget, notes, language):
    countdown = calculate_countdown(occasion_date_str)
    if not countdown:
        return {"success": False, "error": "Please enter a valid occasion date (YYYY-MM-DD)."}

    try:
        budget_val = float(budget)
        if budget_val <= 0:
            raise ValueError
    except (TypeError, ValueError):
        return {"success": False, "error": "Please enter a valid positive budget in ₹."}

    products = load_products()
    within_budget = [p for p in products if float(p.get("price", 0)) <= budget_val]
    within_budget.sort(key=lambda p: float(p.get("price", 0)), reverse=True)

    sys_prompt = (
        "You are TATHVA's Occasion Stylist. "
        + _language_instruction(language)
        + " Recommend ONLY actual products from the provided catalogue JSON, plus complete outfit styling advice "
        "(clearly separating real catalogue outfits from AI accessory ideas). "
        "If no product fits the customer's budget, state that honestly and mention the lowest-priced catalogue option."
    )
    user_prompt = (
        f"Occasion: {occasion}\n"
        f"Date: {countdown['date']} ({countdown['label']})\n"
        f"Budget: ₹{budget_val:,.0f}\n"
        f"Notes: {notes or 'None'}\n"
        f"Catalogue Products Within Budget:\n{_format_catalogue_context(within_budget)}\n"
        f"Full Catalogue:\n{_format_catalogue_context(products)}\n"
    )

    ai_text, ai_err = _call_groq_text(sys_prompt, user_prompt)
    if not ai_text:
        if within_budget:
            ai_text = "Recommended TATHVA outfits within your budget:\n" + "\n".join(
                f"- **{p['name']}** ({p['category']}, {p.get('color', '')}, ₹{p['price']})"
                for p in within_budget
            )
        else:
            cheapest = min(products, key=lambda p: p.get("price", 0), default=None)
            ai_text = (
                f"No catalogue items are currently priced at or below ₹{budget_val:,.0f}."
                + (f" Closest option: **{cheapest['name']}** at ₹{cheapest['price']}." if cheapest else "")
            )

    return {
        "success": True,
        "countdown": countdown,
        "budget": budget_val,
        "within_budget_products": within_budget,
        "styling_advice": ai_text,
        "ai_powered": ai_err is None,
    }


def create_occasion_plan(
    customer_id,
    occasion,
    occasion_date_str,
    budget,
    notes="",
    language="English",
):
    cid = _safe_customer_key(customer_id)
    if not cid:
        return {"success": False, "error": "Valid customer ID is required."}
    if not isinstance(occasion, str) or not occasion.strip():
        return {"success": False, "error": "Please enter an occasion type."}

    rec = _build_occasion_recommendation(occasion.strip(), occasion_date_str, budget, notes, language)
    if not rec.get("success"):
        return rec

    plan_id = "OCC-" + uuid.uuid4().hex[:8].upper()
    now = datetime.now().isoformat()
    plan = {
        "plan_id": plan_id,
        "occasion": occasion.strip(),
        "occasion_date": rec["countdown"]["date"],
        "budget": rec["budget"],
        "notes": (notes or "").strip(),
        "recommended_product_ids": [p["id"] for p in rec["within_budget_products"]],
        "styling_advice": rec["styling_advice"],
        "created_at": now,
        "updated_at": now,
    }

    memory = load_memory()
    profile = memory.setdefault(cid, {})
    plans = profile.setdefault("occasion_plans", [])
    plans.append(plan)
    profile["last_updated"] = now
    _write_memory(memory)

    return {"success": True, "message": "Occasion plan saved!", "plan": plan, **rec}


def update_occasion_plan(
    customer_id,
    plan_id,
    occasion,
    occasion_date_str,
    budget,
    notes="",
    language="English",
):
    cid = _safe_customer_key(customer_id)
    if not cid:
        return {"success": False, "error": "Valid customer ID is required."}
    if not isinstance(occasion, str) or not occasion.strip():
        return {"success": False, "error": "Occasion type is required."}

    rec = _build_occasion_recommendation(occasion.strip(), occasion_date_str, budget, notes, language)
    if not rec.get("success"):
        return rec

    memory = load_memory()
    profile = memory.get(cid, {})
    plans = profile.get("occasion_plans", [])
    target = next((p for p in plans if p.get("plan_id") == plan_id), None)
    if not target:
        return {"success": False, "error": "Occasion plan not found."}

    now = datetime.now().isoformat()
    target["occasion"] = occasion.strip()
    target["occasion_date"] = rec["countdown"]["date"]
    target["budget"] = rec["budget"]
    target["notes"] = (notes or "").strip()
    target["recommended_product_ids"] = [p["id"] for p in rec["within_budget_products"]]
    target["styling_advice"] = rec["styling_advice"]
    target["updated_at"] = now
    profile["last_updated"] = now
    _write_memory(memory)

    return {"success": True, "message": "Occasion plan updated!", "plan": target, **rec}


def delete_occasion_plan(customer_id, plan_id, confirmed=False):
    cid = _safe_customer_key(customer_id)
    if not cid:
        return {"success": False, "error": "Valid customer ID is required."}
    if confirmed is not True:
        return {"success": False, "error": "Confirmation is required to delete an occasion plan."}

    memory = load_memory()
    profile = memory.get(cid, {})
    plans = profile.get("occasion_plans", [])
    if not any(p.get("plan_id") == plan_id for p in plans):
        return {"success": False, "error": "Occasion plan not found."}

    profile["occasion_plans"] = [p for p in plans if p.get("plan_id") != plan_id]
    profile["last_updated"] = datetime.now().isoformat()
    _write_memory(memory)
    return {"success": True, "message": "Occasion plan deleted."}


# ============================================================
# 4. ONE DRESS – MANY LOOKS
# ============================================================


def generate_many_looks(product_name, language="English", products=None):
    products = products if products is not None else load_products()
    product = next(
        (p for p in products if p.get("name", "").lower() == (product_name or "").strip().lower()),
        None,
    )
    if not product:
        return {"success": False, "error": "Selected product was not found in the catalogue."}

    sys_prompt = (
        "You are TATHVA's Luxury Stylist. "
        + _language_instruction(language)
        + "\nCreate 5 distinct occasion styling looks for the selected TATHVA product "
        "(1. Wedding Look, 2. Reception Look, 3. Party Look, 4. Traditional Look, 5. Modern Look). "
        "For each look, suggest accessories, jewellery, footwear, and draping/layering.\n"
        "IMPORTANT: Explicitly state that accessories, footwear, and add-on pieces are AI styling suggestions "
        "and ONLY the selected outfit itself is available for purchase in the TATHVA catalogue."
    )
    user_prompt = f"Selected Catalogue Product:\n{json.dumps(product, ensure_ascii=False)}"

    ai_text, ai_err = _call_groq_text(sys_prompt, user_prompt)
    if not ai_text:
        ai_text = (
            f"### Styling Looks for **{product['name']}**\n"
            "1. **Wedding Look**: Pair with antique gold jhumkas, temple necklace, bangles, potli bag, and gold wedges.\n"
            "2. **Reception Look**: Style with statement stone choker, sleek metallic clutch, and block heels.\n"
            "3. **Party Look**: Add contemporary chandelier earrings and strappy heels.\n"
            "4. **Traditional Look**: Classic bangles, bindi, gajra hairstyle, and embroidered mojaris.\n"
            "5. **Modern Look**: Minimal pearl studs, structured blazer/belt, and clean neutral flats."
        )

    return {
        "success": True,
        "product": product,
        "looks_markdown": ai_text,
        "ai_powered": ai_err is None,
        "disclaimer": (
            "Purchase Note: Only the selected TATHVA outfit above is sold in our catalogue. "
            "Accessories, jewellery, and footwear listed below are AI styling suggestions."
        ),
    }


# ============================================================
# 5. SMART FABRIC CARE GUIDE (VERIFIED SCHEMA + NO GUESSING)
# ============================================================


def detect_product_fabric(product):
    """Inspect only factual catalogue fields; never guess missing fabric composition."""
    fab_dict = product.get("fabric") or {}
    explicit_fabric = (fab_dict.get("fabric_name") or "").strip()
    composition = (fab_dict.get("composition") or "").strip()
    if explicit_fabric:
        label = f"{explicit_fabric} ({composition})" if composition else explicit_fabric
        return {"fabric_found": True, "fabric_label": label, "source": "catalogue fabric specification"}

    text = f"{product.get('name', '')} {product.get('description', '')}".lower()
    for fab in KNOWN_FABRICS:
        if re.search(rf"\b{re.escape(fab)}\b", text):
            return {
                "fabric_found": True,
                "fabric_label": fab.title(),
                "source": "product name/description",
            }

    return {"fabric_found": False, "fabric_label": None, "source": None}


def generate_fabric_care_guide(product_name, language="English"):
    products = load_products()
    product = next(
        (p for p in products if p.get("name", "").lower() == (product_name or "").strip().lower()),
        None,
    )
    if not product:
        return {"success": False, "error": "Product not found in the catalogue."}

    care_dict = product.get("care") or {}
    ver_care = bool((product.get("verification") or {}).get("verified_sections", {}).get("care"))
    has_seller_care = any(str(care_dict.get(k, "")).strip() for k in ("washing_method", "dry_clean", "ironing_temp", "storage"))

    fabric_info = detect_product_fabric(product)
    desc = (product.get("description") or "").lower()
    is_embroidered = "embroider" in desc or bool((product.get("design") or {}).get("embroidery"))

    if has_seller_care:
        seller_block = (
            f"#### {'✅ Seller-Verified' if ver_care else '📝 Seller-Provided'} Care Instructions\n"
            f"- **Washing Method:** {care_dict.get('washing_method') or NOT_SPECIFIED}\n"
            f"- **Dry-Clean:** {care_dict.get('dry_clean') or NOT_SPECIFIED}\n"
            f"- **Ironing:** {care_dict.get('ironing_temp') or NOT_SPECIFIED}\n"
            f"- **Storage:** {care_dict.get('storage') or NOT_SPECIFIED}\n"
            f"- **Fabric-Specific Care:** {care_dict.get('fabric_specific_care') or NOT_SPECIFIED}\n"
            f"- **Precautions:** {care_dict.get('special_precautions') or NOT_SPECIFIED}"
        )
        return {
            "success": True,
            "product": product,
            "fabric_found": fabric_info["fabric_found"],
            "fabric_label": fabric_info["fabric_label"],
            "guide_markdown": seller_block,
            "ai_powered": False,
        }

    if fabric_info["fabric_found"]:
        fabric_label = fabric_info["fabric_label"]
        sys_prompt = (
            "You are TATHVA's Textile Care Specialist. "
            + _language_instruction(language)
            + " Provide clear structured care instructions with 4 headings: Washing, Drying, Ironing, Storage. "
            f"Base instructions strictly on the known fabric ({fabric_label}) and actual product description. "
            "Do not claim unverified percentages like '100% pure' unless stated."
        )
        user_prompt = (
            f"Product: {product['name']}\n"
            f"Confirmed Fabric: {fabric_label} (from {fabric_info['source']})\n"
            f"Description: {product.get('description', '')}"
        )
        ai_text, ai_err = _call_groq_text(sys_prompt, user_prompt, temperature=0.2)
        if not ai_text:
            ai_text = (
                f"#### Catalogue Fabric: {fabric_label}\n"
                "- **Washing**: Dry clean recommended (or gentle cold hand-wash only if care label allows; never wring).\n"
                "- **Drying**: Shade dry flat or over a padded hanger away from direct harsh sunlight.\n"
                "- **Ironing**: Low/silk steam setting on the reverse side using a thin pressing cloth.\n"
                "- **Storage**: Store folded in a breathable muslin/cotton bag in a cool, dry wardrobe."
            )
    else:
        ai_err = None
        embroidery_note = (
            " Because this piece features **embroidery**, avoid abrasive scrubbing or direct hot ironing over embroidered areas."
            if is_embroidered
            else ""
        )
        if language and ("telugu" in language.lower() or "తెలుగు" in language):
            ai_text = (
                "⚠️ **ఈ ఉత్పత్తి యొక్క ఫ్యాబ్రిక్ వివరాలు (fabric composition) క్యాటలాగ్‌లో నమోదు చేయబడలేదు.** "
                "TATHVA ఫ్యాబ్రిక్‌ను ఊహించదు.\n\n"
                f"{'ఈ డిజైన్‌పై **ఎంబ్రాయిడరీ** ఉన్నందున సున్నితంగా హ్యాండిల్ చేయండి. ' if is_embroidered else ''}"
                "**సురక్షిత సాధారణ సంరక్షణ సూచనలు:**\n"
                "- **Washing (ఉతకడం)**: ముందుగా దుస్తులపై ఉన్న కేర్ లేబుల్ చూడండి.\n"
                "- **Drying (ఆరబెట్టడం)**: నేరుగా ఎండలో కాకుండా నీడలో ఆరబెట్టండి.\n"
                "- **Ironing (ఇస్త్రీ)**: తక్కువ ఉష్ణోగ్రతతో లోపలి వైపు నుండి పలచని బట్ట పెట్టి ఇస్త్రీ చేయండి.\n"
                "- **Storage (భద్రపరచడం)**: పొడి, గాలి ఆడే ప్రదేశంలో కాటన్ కవర్లో భద్రపరచండి."
            )
        else:
            ai_text = (
                "⚠️ **Fabric composition is not specified in the catalogue for this product.** "
                "To keep your garment safe, TATHVA never guesses missing fabric types.\n\n"
                f"Please check the stitched garment care label upon delivery.{embroidery_note}\n\n"
                "**Safe General Care Guidance:**\n"
                "- **Washing**: Check the sewn-in care tag first; when unsure, spot-test and choose gentle cold hand-wash or professional dry cleaning.\n"
                "- **Drying**: Dry in the shade away from direct sunlight to preserve colour.\n"
                "- **Ironing**: Use the lowest heat setting on the reverse side with a protective cotton cloth.\n"
                "- **Storage**: Store clean and completely dry in a breathable cotton/muslin cover."
            )

    return {
        "success": True,
        "product": product,
        "fabric_found": fabric_info["fabric_found"],
        "fabric_label": fabric_info["fabric_label"],
        "guide_markdown": ai_text,
        "ai_powered": ai_err is None if fabric_info["fabric_found"] else False,
    }


# ============================================================
# 6. PERSONAL DESIGNER CONSULTATION (WITH FABRIC, CONTACT & REF PHOTO)
# ============================================================


def get_consultations(customer_id):
    cid = _safe_customer_key(customer_id)
    if not cid:
        return []
    profile = get_customer_memory(cid)
    reqs = profile.get("consultations", []) if isinstance(profile, dict) else []
    return reqs if isinstance(reqs, list) else []


def submit_consultation_request(
    customer_id,
    requirements,
    preferred_colours,
    size,
    budget,
    occasion="",
    preferred_fabric="",
    contact_details="",
    ref_file_bytes=None,
    ref_filename="",
):
    cid = _safe_customer_key(customer_id)
    if not cid:
        return {"success": False, "error": "Valid customer ID is required."}

    if not isinstance(requirements, str) or len(requirements.strip()) < 5:
        return {
            "success": False,
            "error": "Please describe your design requirements (at least 5 characters).",
        }

    if not isinstance(preferred_colours, str) or not preferred_colours.strip():
        return {"success": False, "error": "Please enter your preferred colour(s)."}

    if not isinstance(size, str) or not size.strip():
        return {"success": False, "error": "Please select a clothing size."}

    try:
        budget_val = float(budget)
        if budget_val <= 0:
            raise ValueError
    except (TypeError, ValueError):
        return {"success": False, "error": "Please enter a valid positive budget in ₹."}

    request_id = "CONS-" + uuid.uuid4().hex[:8].upper()
    ref_rel_path = ""

    if ref_file_bytes is not None and ref_filename:
        validated = validate_image_upload(ref_file_bytes, ref_filename)
        if not validated.get("success"):
            return validated
        c_dir = (CONSULTATION_IMG_DIR / cid).resolve()
        if CONSULTATION_IMG_DIR.resolve() not in c_dir.parents:
            return {"success": False, "error": "Invalid storage path."}
        c_dir.mkdir(parents=True, exist_ok=True)
        out_p = c_dir / f"{request_id}.jpg"
        im = validated["image"].copy()
        im.thumbnail((900, 900))
        im.save(out_p, format="JPEG", quality=85)
        ref_rel_path = str(out_p.relative_to(BASE_DIR)).replace("\\", "/")

    now = datetime.now().isoformat()
    request_record = {
        "request_id": request_id,
        "occasion": (occasion or "").strip(),
        "preferred_fabric": (preferred_fabric or "").strip(),
        "requirements": requirements.strip(),
        "preferred_colours": preferred_colours.strip(),
        "size": size.strip(),
        "budget": budget_val,
        "contact_details": (contact_details or "").strip() or cid,
        "reference_image_path": ref_rel_path,
        "status": "Submitted — Pending Designer Review",
        "created_at": now,
    }

    memory = load_memory()
    profile = memory.setdefault(cid, {})
    consultations = profile.setdefault("consultations", [])
    consultations.append(request_record)
    profile["last_updated"] = now
    _write_memory(memory)

    return {
        "success": True,
        "message": f"Consultation request {request_record['request_id']} submitted!",
        "request": request_record,
    }


def delete_consultation_request(customer_id, request_id, confirmed=False):
    cid = _safe_customer_key(customer_id)
    if not cid:
        return {"success": False, "error": "Valid customer ID is required."}
    if confirmed is not True:
        return {"success": False, "error": "Confirmation is required to cancel a consultation request."}

    memory = load_memory()
    profile = memory.get(cid, {})
    reqs = profile.get("consultations", [])
    target = next((r for r in reqs if r.get("request_id") == request_id), None)
    if not target:
        return {"success": False, "error": "Consultation request not found."}

    ref_rel = target.get("reference_image_path", "")
    if ref_rel:
        cand = (BASE_DIR / ref_rel).resolve()
        c_dir = (CONSULTATION_IMG_DIR / cid).resolve()
        if c_dir in cand.parents and cand.exists():
            try:
                cand.unlink()
            except OSError:
                pass

    profile["consultations"] = [r for r in reqs if r.get("request_id") != request_id]
    profile["last_updated"] = datetime.now().isoformat()
    _write_memory(memory)
    return {"success": True, "message": "Consultation request removed."}


# ============================================================
# 7. SMART GIFT FINDER (RECIPIENT, OCCASION, BUDGET, STYLE, COLOUR)
# ============================================================


def find_smart_gifts(
    occasion,
    budget,
    recipient="Loved One",
    recipient_preference="",
    colour_preference="",
    gift_message="",
    language="English",
    products=None,
):
    try:
        budget_val = float(budget)
        if budget_val <= 0:
            raise ValueError
    except (TypeError, ValueError):
        return {"success": False, "error": "Please enter a valid positive gift budget in ₹."}

    products = products if products is not None else load_products()
    eligible = [p for p in products if float(p.get("price", 0)) <= budget_val]

    pref_tokens = set(
        re.findall(
            r"[a-zA-Z0-9]+",
            f"{recipient_preference or ''} {colour_preference or ''} {occasion or ''}".lower(),
        )
    )

    def _gift_score(p):
        text = (
            f"{p.get('name', '')} {p.get('category', '')} {p.get('color', '')} "
            f"{p.get('description', '')} {' '.join((p.get('basic') or {}).get('occasion', []))}"
        ).lower()
        pref_hits = sum(1 for t in pref_tokens if t in text)
        in_stock = 1 if int(p.get("stock", 0) or 0) > 0 else 0
        return (in_stock, pref_hits, p.get("price", 0))

    eligible.sort(key=_gift_score, reverse=True)

    sys_prompt = (
        "You are TATHVA's Luxury Gift Concierge. "
        + _language_instruction(language)
        + " Recommend ONLY actual products from the provided eligible catalogue items JSON. "
        "Never invent products or prices. If no products fit the budget, say so honestly."
    )
    user_prompt = (
        f"Recipient: {recipient}\n"
        f"Gift Occasion: {occasion}\n"
        f"Budget: ₹{budget_val:,.0f}\n"
        f"Style Preferences: {recipient_preference or 'None specified'}\n"
        f"Colour Preferences: {colour_preference or 'None specified'}\n"
        f"Customer Gift Message: {gift_message or 'None'}\n"
        f"Eligible Catalogue Products:\n{_format_catalogue_context(eligible)}\n"
        f"All Catalogue Products:\n{_format_catalogue_context(products)}"
    )

    ai_text, ai_err = _call_groq_text(sys_prompt, user_prompt)
    if not ai_text:
        if eligible:
            ai_text = f"Best TATHVA gifts for **{recipient}** within ₹{budget_val:,.0f}:\n" + "\n".join(
                f"- **{p['name']}** ({p['category']}, {p.get('color', '')}, ₹{p['price']})"
                for p in eligible
            )
        else:
            cheapest = min(products, key=lambda p: p.get("price", 0), default=None)
            ai_text = (
                f"No catalogue items are currently priced at or below ₹{budget_val:,.0f}."
                + (f" Our lowest-priced item is **{cheapest['name']}** at ₹{cheapest['price']}." if cheapest else "")
            )

    return {
        "success": True,
        "recipient": recipient,
        "eligible_products": eligible,
        "recommendation_text": ai_text,
        "gift_message": (gift_message or "").strip(),
        "ai_powered": ai_err is None,
    }


# ============================================================
# 8. MY FIT PROFILE (STRICT PER-CUSTOMER ISOLATION)
# ============================================================


def get_fit_profile(customer_id):
    cid = _safe_customer_key(customer_id)
    if not cid:
        return {}
    profile = get_customer_memory(cid)
    fit = profile.get("fit_profile", {}) if isinstance(profile, dict) else {}
    return fit if isinstance(fit, dict) else {}


def save_fit_profile(
    customer_id,
    preferred_size="",
    bust_in=None,
    waist_in=None,
    hip_in=None,
    shoulder_in=None,
    height_cm=None,
    kurti_length_in=None,
    fit_preference="Regular Fit",
    notes="",
):
    cid = _safe_customer_key(customer_id)
    if not cid:
        return {"success": False, "error": "Valid customer ID is required."}

    numeric_bounds = {
        "bust_in": (bust_in, 24, 60, "Bust (inches)"),
        "waist_in": (waist_in, 20, 56, "Waist (inches)"),
        "hip_in": (hip_in, 26, 65, "Hip (inches)"),
        "shoulder_in": (shoulder_in, 11, 24, "Shoulder (inches)"),
        "height_cm": (height_cm, 120, 210, "Height (cm)"),
        "kurti_length_in": (kurti_length_in, 20, 62, "Kurti length (inches)"),
    }

    cleaned_nums = {}
    for key, (raw, low, high, label) in numeric_bounds.items():
        if raw in (None, "", 0, 0.0):
            cleaned_nums[key] = None
            continue
        try:
            val = float(raw)
        except (TypeError, ValueError):
            return {"success": False, "error": f"{label} must be a valid number."}
        if not (low <= val <= high):
            return {"success": False, "error": f"{label} must be between {low} and {high}."}
        cleaned_nums[key] = round(val, 1)

    now = datetime.now().isoformat()
    fit_record = {
        "preferred_size": (preferred_size or "").strip(),
        **cleaned_nums,
        "fit_preference": (fit_preference or "Regular Fit").strip(),
        "notes": (notes or "").strip(),
        "updated_at": now,
    }

    memory = load_memory()
    profile = memory.setdefault(cid, {})
    profile["fit_profile"] = fit_record
    profile["last_updated"] = now
    _write_memory(memory)

    return {
        "success": True,
        "message": "Your personal fit profile has been saved securely.",
        "fit_profile": fit_record,
    }


def delete_fit_profile(customer_id, confirmed=False):
    cid = _safe_customer_key(customer_id)
    if not cid:
        return {"success": False, "error": "Valid customer ID is required."}
    if confirmed is not True:
        return {"success": False, "error": "Confirmation is required to delete your fit profile."}

    memory = load_memory()
    profile = memory.get(cid, {})
    if "fit_profile" not in profile:
        return {"success": False, "error": "No saved fit profile found."}

    del profile["fit_profile"]
    profile["last_updated"] = datetime.now().isoformat()
    _write_memory(memory)
    return {"success": True, "message": "Your fit profile and measurements have been deleted."}

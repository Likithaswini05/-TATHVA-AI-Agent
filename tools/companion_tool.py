import json
import re
import uuid
from datetime import datetime
from pathlib import Path

from tools.customer_memory import _write_memory, get_customer_memory, load_memory
from tools.order_tool import get_customer_orders
from tools.product_schema import NOT_SPECIFIED, effective_price, normalize_product
from tools.product_tool import get_product_by_identifier, load_products
from tools.qr_tool import generate_qr_png_bytes
from tools.style_studio_tool import (
    _call_groq_text,
    _format_catalogue_context,
    _language_instruction,
    _match_catalogue_by_colours,
    _safe_customer_key,
    find_smart_gifts,
    generate_fabric_care_guide,
    generate_many_looks,
    get_wardrobe_items,
    submit_consultation_request,
)

NOT_VERIFIED = "Not verified by seller"

# ============================================================
# MODULE 2: OUTFIT REPEAT INTELLIGENCE
# ============================================================


def get_owned_and_purchased_outfits(customer_id, include_purchases=False):
    cid = _safe_customer_key(customer_id)
    if not cid:
        return {"wardrobe": [], "purchased": []}

    wardrobe = get_wardrobe_items(cid)
    purchased = []
    if include_purchases:
        orders = get_customer_orders(cid)
        for o in orders:
            if str(o.get("status", "")).lower() != "cancelled":
                purchased.append(
                    {
                        "order_id": o.get("order_id"),
                        "product_name": o.get("product_name"),
                        "size": o.get("size"),
                        "order_date": o.get("order_date"),
                    }
                )
    return {"wardrobe": wardrobe, "purchased": purchased}


def recommend_fresh_outfit_combinations(customer_id, include_purchases=False, language="English"):
    cid = _safe_customer_key(customer_id)
    if not cid:
        return {"success": False, "error": "Valid customer ID is required."}

    owned = get_owned_and_purchased_outfits(cid, include_purchases=include_purchases)
    wardrobe = owned["wardrobe"]
    purchased = owned["purchased"]

    if not wardrobe and not purchased:
        return {
            "success": False,
            "error": "No saved wardrobe items found (and no past purchases selected). Add an outfit in My Digital Wardrobe or opt in to use past purchases.",
        }

    products = load_products()
    if not products:
        return {"success": False, "error": "Product catalogue is empty."}

    memory = load_memory()
    profile = memory.setdefault(cid, {})
    repeat_history = profile.setdefault("repeat_history", [])
    recent_pairs = set(repeat_history[-20:])

    # Gather customer's owned colours & categories
    owned_colours = []
    owned_names = []
    for w in wardrobe:
        if w.get("colour"):
            owned_colours.append(w["colour"])
        owned_names.append(f"{w.get('title', 'Owned outfit')} ({w.get('colour', '')} {w.get('clothing_type', '')})")
    for p in purchased:
        cat_item = get_product_by_identifier(p.get("product_name", ""))
        if cat_item and cat_item.get("color"):
            owned_colours.append(cat_item["color"])
        owned_names.append(f"Purchased: {p.get('product_name')}")

    ranked = _match_catalogue_by_colours(owned_colours or ["Gold"], products, limit=len(products))

    # Avoid repetitive recommendations by preferring products not recently paired
    fresh = []
    for entry in ranked:
        prod = entry["product"]
        pair_key = f"{len(wardrobe) + len(purchased)}:{prod.get('id')}"
        if pair_key not in recent_pairs:
            fresh.append((pair_key, entry))

    if not fresh:
        # Reset rotation if every catalogue product was already suggested
        fresh = [(f"rot:{e['product'].get('id')}", e) for e in ranked]

    chosen = fresh[:2]
    for pk, _ in chosen:
        repeat_history.append(pk)
    profile["repeat_history"] = repeat_history[-30:]
    profile["last_updated"] = datetime.now().isoformat()
    _write_memory(memory)

    chosen_products = [c[1]["product"] for c in chosen]

    sys_prompt = (
        "You are TATHVA's Outfit Repeat Intelligence Stylist. "
        + _language_instruction(language)
        + " Suggest fresh, non-repetitive ways to restyle the customer's existing clothes alongside "
        "ONLY the real catalogue products provided. Never invent products."
    )
    user_prompt = (
        f"Customer Owned / Consented Outfits:\n{json.dumps(owned_names, ensure_ascii=False)}\n"
        f"Fresh TATHVA Catalogue Pairings:\n{_format_catalogue_context(chosen_products)}\n"
        "Give 2-3 fresh restyling combinations that avoid repeating the same obvious look."
    )
    ai_text, ai_err = _call_groq_text(sys_prompt, user_prompt)
    if not ai_text:
        ai_text = (
            "Fresh styling combinations for your existing outfits:\n"
            + "\n".join(
                f"- Pair with **{p['name']}** ({p['category']}, {p.get('color', '')}, ₹{p['price']}) for a refreshed rotation."
                for p in chosen_products
            )
        )

    return {
        "success": True,
        "owned_summary": owned_names,
        "recommended_products": chosen_products,
        "advice": ai_text,
        "ai_powered": ai_err is None,
    }


# ============================================================
# MODULE 3: DESIGNER CUSTOMIZATION LAB
# ============================================================


def parse_voice_customization_request(request_text, language="English"):
    """Convert natural English/Telugu/Hinglish voice/text request into structured design spec."""
    text = (request_text or "").strip()
    if len(text) < 5:
        return {"success": False, "error": "Please describe your custom design request (at least 5 characters)."}

    sys_prompt = (
        "Convert the customer's fashion customization request (English, Telugu, or Hinglish) into valid JSON ONLY "
        "with keys: garment_type, neck, sleeve, embroidery, colour, fabric, stitching, budget (number or 0), notes. "
        "Do not invent promises; leave unspecified fields as 'Not specified'."
    )
    ai_raw, ai_err = _call_groq_text(sys_prompt, f"Request: {text}", temperature=0.1)

    parsed = None
    if ai_raw:
        m = re.search(r"\{.*\}", ai_raw, flags=re.S)
        if m:
            try:
                parsed = json.loads(m.group(0))
            except ValueError:
                parsed = None

    if not isinstance(parsed, dict):
        low = text.lower()
        budget_m = re.search(r"(?:under|below|budget|₹|rs\.?)\s*(\d+)", low)
        parsed = {
            "garment_type": "Blouse" if "blouse" in low else ("Saree" if "saree" in low else "Custom Outfit"),
            "neck": "Boat Neck" if "boat" in low else ("Sweetheart" if "sweetheart" in low else ("V-Neck" if "v-neck" in low else "Not specified")),
            "sleeve": "Elbow Length" if "elbow" in low else ("Full Sleeve" if "full" in low else ("Sleeveless" if "sleeveless" in low else "Not specified")),
            "embroidery": "Maggam / Zardosi" if ("maggam" in low or "zardosi" in low) else ("Zari" if "zari" in low else "Not specified"),
            "colour": next((c.title() for c in ("royal wine", "wine", "pink", "green", "royal blue", "blue", "gold", "ivory", "red") if c in low), "Not specified"),
            "fabric": next((f.title() for f in ("raw silk", "silk", "cotton", "georgette", "organza", "velvet") if f in low), "Not specified"),
            "stitching": "Custom Stitched" if "stitch" in low else "Not specified",
            "budget": int(budget_m.group(1)) if budget_m else 0,
            "notes": text,
        }

    return {"success": True, "spec": parsed, "ai_powered": ai_err is None and parsed is not None}


def save_customization_lab_request(customer_id, spec, size="Custom Measurements", contact_details=""):
    if not isinstance(spec, dict):
        return {"success": False, "error": "Invalid customization specification."}

    summary = (
        f"[{spec.get('garment_type', 'Custom Design')}] "
        f"Neck: {spec.get('neck', 'Not specified')}, "
        f"Sleeve: {spec.get('sleeve', 'Not specified')}, "
        f"Embroidery: {spec.get('embroidery', 'Not specified')}, "
        f"Stitching: {spec.get('stitching', 'Not specified')}. "
        f"Notes: {spec.get('notes', '')}"
    )
    budget_val = spec.get("budget") or 3000
    try:
        budget_val = max(500, float(budget_val))
    except (TypeError, ValueError):
        budget_val = 3000

    res = submit_consultation_request(
        customer_id,
        requirements=summary,
        preferred_colours=str(spec.get("colour") or "To be discussed"),
        size=size or "Custom Measurements",
        budget=budget_val,
        occasion="Designer Customization Lab",
        preferred_fabric=str(spec.get("fabric") or ""),
        contact_details=contact_details or customer_id,
    )
    if res.get("success"):
        res["acceptance_notice"] = (
            "Saved for seller review. Custom work is NOT accepted or confirmed until the seller reviews and approves your request."
        )
    return res


# ============================================================
# MODULE 4: SAREE DRAPE COACH
# ============================================================

DRAPE_STYLES = {
    "Classic Nivi Drape": {
        "difficulty": "Beginner-Friendly",
        "time": "5–7 mins",
        "best_for": "Everyday Elegance, Office, Weddings & Receptions",
        "steps_en": [
            "1. Wear a fitted petticoat and matching blouse; tuck the plain inner end of the saree at your right waist and wrap one full round anti-clockwise.",
            "2. Hold the upper edge across your waist and measure the pallu length from your left shoulder down to knee/calf level.",
            "3. Make 5–7 neat vertical pallu pleats (about 4 inches wide), pin them securely onto your left shoulder.",
            "4. Gather the remaining front fabric into 5–7 even centre pleats, tuck neatly at the navel facing left, and secure with a safety pin from inside.",
            "5. Smooth the diagonal hip drape and adjust the front border cleanly.",
        ],
        "steps_te": [
            "1. ముందుగా సరిపోయే పెట్టికోట్ మరియు బ్లౌజ్ వేసుకుని, చీర సాదా అంచును కుడి నడుము వద్ద లోపలికి మడిచి ఒక చుట్టు చుట్టండి.",
            "2. ఎడమ భుజం పైనుండి మోకాలు వరకు పల్లూ పొడవును కొలుచుకోండి.",
            "3. పల్లూను 5 నుండి 7 సమాన మడతలుగా (ప్లీట్స్) మడిచి ఎడమ భుజంపై పిన్ చేసుకోండి.",
            "4. ముందు భాగంలో మిగిలిన చీరను 5 నుండి 7 మడతలుగా వేసి, నాభి వద్ద ఎడమవైపుకు సరిచేసి లోపలికి మడవండి.",
            "5. నడుము మరియు బోర్డర్ భాగాన్ని సున్నితంగా సరిచేసి లుక్ పూర్తి చేయండి.",
        ],
    },
    "Telugu / Andhra Traditional Drape": {
        "difficulty": "Beginner to Intermediate",
        "time": "7–9 mins",
        "best_for": "Pujas, Muhurtham Weddings, Kanjeevaram & Silk Sarees",
        "steps_en": [
            "1. Begin with a neat waist tuck on the right and wrap firmly so the silk border sits evenly just above the ankles.",
            "2. Highlight the rich zari border by folding medium 5-inch pallu pleats over the left shoulder.",
            "3. Keep the pallu long enough to pin neatly or bring the lower corner across the front waist (floating or pleated).",
            "4. Form crisp centre pleats, ensuring the lower border aligns evenly across the front.",
            "5. Pair with a waist belt (vaddanam) over the pleats for traditional Andhra bridal security and grace.",
        ],
        "steps_te": [
            "1. కుడి నడుము వద్ద చీరను బిగుతుగా మడిచి, జరీ బోర్డర్ పాదాల పైభాగంలో సమానంగా ఉండేలా చుట్టండి.",
            "2. ఎడమ భుజంపై జరీ బోర్డర్ స్పష్టంగా కనిపించేలా 5 అంగుళాల వెడల్పుతో పల్లూ ప్లీట్స్ వేసి పిన్ చేయండి.",
            "3. ముందు ప్లీట్స్‌ను సమానంగా అమర్చి నాభి వద్ద పిన్ చేసుకోండి.",
            "4. సంప్రదాయ తెలుగు వధువు లేదా పండుగ లుక్ కోసం నడుముపై వడ్డాణం (వెయిస్ట్ బెల్ట్) ధరించండి.",
        ],
    },
    "Seedha Pallu (Front Pallu)": {
        "difficulty": "Beginner-Friendly",
        "time": "6 mins",
        "best_for": "Festivals, Pujas & Showcasing Heavy Pallu Embroidery",
        "steps_en": [
            "1. Tuck the plain end around the waist and make neat front pleats facing right instead of left.",
            "2. Bring the pallu from behind the back up over your right shoulder toward the front.",
            "3. Pin the pallu on the right shoulder and spread the decorated pallu across the front torso.",
            "4. Pin the left edge of the front pallu subtly at the left waist to keep hands free.",
        ],
        "steps_te": [
            "1. చీరను నడుము చుట్టూ చుట్టి, ముందు ప్లీట్స్‌ను కుడి వైపుకు ఉండేలా అమర్చండి.",
            "2. పల్లూను వెనుక నుండి కుడి భుజం పైకి ముందుకు తీసుకురండి.",
            "3. కుడి భుజంపై పిన్ చేసి, పల్లూ డిజైన్ ముందుభాగంలో అందంగా కనిపించేలా పరచండి.",
            "4. సౌకర్యం కోసం పల్లూ ఎడమ అంచును నడుము వద్ద పిన్ చేసుకోండి.",
        ],
    },
    "Lehenga-Style Party Drape": {
        "difficulty": "Intermediate",
        "time": "8 mins",
        "best_for": "Receptions, Sangeet & Cocktail Evenings",
        "steps_en": [
            "1. Instead of one big bundle of centre pleats, create continuous small 2-inch pleats tucked all the way around your front and sides like a flared skirt.",
            "2. Leave about 2 metres for the pallu, pleat it narrowly, and pin on the left shoulder.",
            "3. Add a sleek metallic or embroidered belt around the waist to lock the skirt flare.",
        ],
        "steps_te": [
            "1. మధ్యలో ఒకేసారి పెద్ద ప్లీట్స్ కాకుండా, లెహంగాలాగా ముందు మరియు పక్క భాగాల్లో చిన్న చిన్న ప్లీట్స్ నడుము చుట్టూ అమర్చండి.",
            "2. పల్లూను సన్నని మడతలుగా చేసి ఎడమ భుజంపై పిన్ చేయండి.",
            "3. ఆధునిక పార్టీ లుక్ కోసం నడుముపై స్లిమ్ బెల్ట్ వేసుకోండి.",
        ],
    },
}


def get_drape_guide(style_name, language="English"):
    style = DRAPE_STYLES.get(style_name)
    if not style:
        return {"success": False, "error": "Select a valid draping style."}
    is_te = language and ("telugu" in language.lower() or "తెలుగు" in language)
    steps = style["steps_te"] if is_te else style["steps_en"]
    narration = " ".join(steps)
    svg = f"""
    <svg width="260" height="150" viewBox="0 0 260 150" xmlns="http://www.w3.org/2000/svg">
      <rect x="4" y="4" width="252" height="142" rx="14" fill="#FFFDF9" stroke="#D6A63C" stroke-width="1.5"/>
      <text x="130" y="24" font-size="11.5" text-anchor="middle" fill="#6D1748" font-weight="700">{style_name}</text>
      <path d="M95 40 L165 40 L185 132 L75 132 Z" fill="#E94E91" opacity="0.22" stroke="#6D1748" stroke-width="1.5"/>
      <path d="M100 42 L162 128" stroke="#D6A63C" stroke-width="4"/>
      <line x1="120" y1="68" x2="120" y2="132" stroke="#6D1748" stroke-width="1.2"/>
      <line x1="130" y1="68" x2="130" y2="132" stroke="#6D1748" stroke-width="1.2"/>
      <line x1="140" y1="68" x2="140" y2="132" stroke="#6D1748" stroke-width="1.2"/>
      <text x="130" y="143" font-size="10" text-anchor="middle" fill="#087E78">Visual Drape Flow Guide</text>
    </svg>
    """
    return {
        "success": True,
        "style": style_name,
        "difficulty": style["difficulty"],
        "time": style["time"],
        "best_for": style["best_for"],
        "steps": steps,
        "narration_text": narration,
        "svg": svg,
    }


# ============================================================
# MODULE 5: FAMILY FASHION COORDINATOR
# ============================================================


def get_family_profiles(customer_id):
    cid = _safe_customer_key(customer_id)
    if not cid:
        return []
    prof = get_customer_memory(cid)
    fam = prof.get("family_profiles", []) if isinstance(prof, dict) else []
    return fam if isinstance(fam, list) else []


def save_family_member_profile(
    customer_id,
    member_name,
    relation,
    preferred_colours,
    size="",
    style_note="",
    consent_given=False,
):
    cid = _safe_customer_key(customer_id)
    if not cid:
        return {"success": False, "error": "Valid customer ID is required."}
    if consent_given is not True:
        return {"success": False, "error": "Explicit consent is required before saving family style profiles."}
    if not isinstance(member_name, str) or not member_name.strip() or not isinstance(relation, str) or not relation.strip():
        return {"success": False, "error": "Member name and relation are required."}

    memory = load_memory()
    profile = memory.setdefault(cid, {})
    fam = profile.setdefault("family_profiles", [])
    rec = {
        "member_id": "FAM-" + uuid.uuid4().hex[:6].upper(),
        "member_name": member_name.strip(),
        "relation": relation.strip(),
        "preferred_colours": (preferred_colours or "Classic").strip(),
        "size": (size or "").strip(),
        "style_note": (style_note or "").strip(),
        "consent_given": True,
        "created_at": datetime.now().isoformat(),
    }
    fam.append(rec)
    profile["last_updated"] = datetime.now().isoformat()
    _write_memory(memory)
    return {"success": True, "message": f"Saved style profile for {rec['member_name']} ({rec['relation']}).", "member": rec}


def delete_family_member_profile(customer_id, member_id, confirmed=False):
    cid = _safe_customer_key(customer_id)
    if not cid:
        return {"success": False, "error": "Valid customer ID is required."}
    if confirmed is not True:
        return {"success": False, "error": "Confirmation is required to delete a family profile."}

    memory = load_memory()
    profile = memory.get(cid, {})
    fam = profile.get("family_profiles", [])
    if not any(m.get("member_id") == member_id for m in fam):
        return {"success": False, "error": "Family profile not found."}
    profile["family_profiles"] = [m for m in fam if m.get("member_id") != member_id]
    profile["last_updated"] = datetime.now().isoformat()
    _write_memory(memory)
    return {"success": True, "message": "Family member profile deleted."}


def coordinate_family_event(customer_id, event_name, theme_colour="", language="English"):
    cid = _safe_customer_key(customer_id)
    if not cid:
        return {"success": False, "error": "Valid customer ID is required."}
    fam = get_family_profiles(cid)
    if not fam:
        return {"success": False, "error": "Add at least one family profile first to coordinate outfits."}

    products = load_products()
    colours = [theme_colour] if theme_colour else [m.get("preferred_colours", "") for m in fam]
    matches = _match_catalogue_by_colours(colours, products, limit=3)

    sys_prompt = (
        "You are TATHVA's Family Event Fashion Coordinator. "
        + _language_instruction(language)
        + " Create a cohesive complementary colour palette for the listed family members. "
        "Only recommend TATHVA products that appear in the provided Catalogue JSON."
    )
    user_prompt = (
        f"Event: {event_name}\nTheme Colour: {theme_colour or 'Harmonious Complementary'}\n"
        f"Family Profiles: {json.dumps(fam, ensure_ascii=False)}\n"
        f"TATHVA Catalogue: {_format_catalogue_context(products)}"
    )
    ai_text, ai_err = _call_groq_text(sys_prompt, user_prompt)
    if not ai_text:
        ai_text = (
            f"**Coordinated Palette for {event_name}:**\n"
            + "\n".join(
                f"- **{m['member_name']} ({m['relation']})**: Coordinate {m.get('preferred_colours')} with antique gold accents."
                for m in fam
            )
        )
    return {
        "success": True,
        "advice": ai_text,
        "catalogue_matches": [m["product"] for m in matches],
        "ai_powered": ai_err is None,
    }


# ============================================================
# MODULE 6: FASHION PRODUCT PASSPORT (SELLER-VERIFIED ONLY + QR)
# ============================================================


def build_product_passport(product_identifier):
    raw = get_product_by_identifier(product_identifier)
    if not raw:
        return {"success": False, "error": "Product not found in catalogue."}

    p = normalize_product(raw)
    ver = p["verification"]
    sec = ver.get("verified_sections") or {}
    basic = p["basic"]
    fab = p["fabric"]
    des = p["design"]
    care = p["care"]

    passport_data = {
        "product_id": p["id"],
        "sku": basic.get("sku") or p["id"],
        "product_name": p["name"],
        "category": p["category"],
        "seller_verified_overall": bool(ver.get("seller_verified")),
        "verified_by": ver.get("verified_by") or NOT_VERIFIED,
        "verified_at": ver.get("verified_at") or NOT_VERIFIED,
        "origin": (ver.get("origin") or NOT_VERIFIED) if sec.get("origin_authenticity") else NOT_VERIFIED,
        "authenticity": (ver.get("authenticity_note") or NOT_VERIFIED) if sec.get("origin_authenticity") else NOT_VERIFIED,
        "verified_fabric": (
            f"{fab.get('fabric_name') or NOT_SPECIFIED} | {fab.get('composition') or NOT_SPECIFIED}"
            if sec.get("fabric")
            else NOT_VERIFIED
        ),
        "verified_stitching": (
            f"{des.get('stitching_type') or NOT_SPECIFIED} | Craft: {des.get('craft_method') or NOT_SPECIFIED}"
            if sec.get("design")
            else NOT_VERIFIED
        ),
        "verified_care": (
            f"Wash: {care.get('washing_method') or NOT_SPECIFIED} | Dry-clean: {care.get('dry_clean') or NOT_SPECIFIED}"
            if sec.get("care")
            else NOT_VERIFIED
        ),
    }

    qr_payload = (
        f"TATHVA PASSPORT|ID:{passport_data['product_id']}|SKU:{passport_data['sku']}|"
        f"NAME:{passport_data['product_name']}|VERIFIED:{passport_data['seller_verified_overall']}|"
        f"ORIGIN:{passport_data['origin']}"
    )
    qr_png = generate_qr_png_bytes(qr_payload)

    return {"success": True, "passport": passport_data, "qr_png_bytes": qr_png}


# ============================================================
# MODULE 7: SMART GIFT SURPRISE
# ============================================================


def create_smart_gift_surprise(
    *,
    recipient="Sister",
    occasion="Birthday",
    budget=3500,
    gift_wrap="Royal Wine Silk Wrap",
    delivery_preference="Surprise Direct Delivery to Recipient",
    preferred_delivery_note="",
    recipient_preference="",
    colour_preference="",
    gift_message="",
    language="English",
):
    base_res = find_smart_gifts(
        occasion,
        budget,
        recipient=recipient,
        recipient_preference=recipient_preference,
        colour_preference=colour_preference,
        gift_message=gift_message,
        language=language,
    )
    if not base_res.get("success"):
        return base_res

    base_res["gift_wrap"] = gift_wrap
    base_res["delivery_preference"] = delivery_preference
    base_res["preferred_delivery_note"] = (preferred_delivery_note or "").strip()
    return base_res


# ============================================================
# MODULE 8: SMART DECISION ASSISTANT
# ============================================================


def compare_catalogue_products(product_names, language="English", products=None):
    if not isinstance(product_names, list) or len(product_names) < 2:
        return {"success": False, "error": "Select at least 2 catalogue products to compare."}

    source_list = products if products is not None else None
    matched = []
    for name in product_names:
        if source_list is not None:
            target = str(name or "").strip().lower()
            prod = next(
                (p for p in source_list if str(p.get("id", "")).lower() == target or str(p.get("name", "")).lower() == target),
                None,
            )
        else:
            prod = get_product_by_identifier(name)
        if prod:
            matched.append(normalize_product(prod))
    products = matched

    if len(products) < 2:
        return {"success": False, "error": "Could not find at least 2 matching products in the catalogue."}

    rows = []
    for p in products:
        eff_p, disc = effective_price(p)
        fab = p["fabric"]
        ver_fab = bool((p["verification"].get("verified_sections") or {}).get("fabric"))
        fabric_display = (
            f"{fab.get('fabric_name') or NOT_SPECIFIED}"
            + (f" ({fab.get('composition')})" if fab.get("composition") else "")
            + (" ✅ Verified" if ver_fab else " (Unverified)")
        ) if fab.get("fabric_name") else NOT_SPECIFIED

        rows.append(
            {
                "Product": p["name"],
                "Category": p["category"],
                "Price (₹)": f"₹{eff_p:,.0f}" + (f" ({disc:.0f}% off)" if disc > 0 else ""),
                "Stock": p["stock"],
                "Sizes": ", ".join(p.get("sizes") or []) or NOT_SPECIFIED,
                "Colour": p.get("color") or NOT_SPECIFIED,
                "Fabric Info": fabric_display,
                "Occasions": ", ".join(p["basic"].get("occasion") or []) or NOT_SPECIFIED,
                "Stitching": p["design"].get("stitching_type") or NOT_SPECIFIED,
                "Package Contents": p.get("package_contents") or NOT_SPECIFIED,
            }
        )

    sys_prompt = (
        "You are TATHVA's Smart Decision Assistant. "
        + _language_instruction(language)
        + " Compare the selected products objectively based ONLY on the provided specifications. "
        "Explicitly mention missing specifications (e.g. if fabric composition, stitching, or measurements are not specified by seller)."
    )
    ai_text, ai_err = _call_groq_text(sys_prompt, f"Comparison Data:\n{json.dumps(rows, ensure_ascii=False)}")
    if not ai_text:
        ai_text = "Side-by-side comparison generated from seller-provided catalogue fields above."

    return {"success": True, "rows": rows, "products": products, "summary": ai_text, "ai_powered": ai_err is None}


# ============================================================
# MODULE 9: UNBOXING & CARE COMPANION
# ============================================================


def get_unboxing_companion(customer_id, order_id="", language="English"):
    orders = get_customer_orders(customer_id)
    if not orders:
        return {"success": False, "error": "No orders found for your mobile number yet."}

    if order_id:
        order = next((o for o in orders if o.get("order_id") == order_id), None)
    else:
        order = orders[-1]
    if not order:
        return {"success": False, "error": "Selected order was not found."}

    care_res = generate_fabric_care_guide(order.get("product_name", ""), language=language)
    looks_res = generate_many_looks(order.get("product_name", ""), language=language)
    return {
        "success": True,
        "order": order,
        "care_guide": care_res,
        "styling_ideas": looks_res,
    }


def save_post_delivery_feedback(customer_id, order_id, rating, fit_feedback, comment=""):
    cid = _safe_customer_key(customer_id)
    if not cid:
        return {"success": False, "error": "Valid customer ID is required."}

    # Ensure order belongs to this customer
    orders = get_customer_orders(cid)
    order = next((o for o in orders if o.get("order_id") == order_id), None)
    if not order:
        return {"success": False, "error": "Order not found under your customer account."}

    memory = load_memory()
    profile = memory.setdefault(cid, {})
    fb_list = profile.setdefault("post_delivery_feedback", [])
    rec = {
        "feedback_id": "FB-" + uuid.uuid4().hex[:6].upper(),
        "order_id": order_id,
        "product_name": order.get("product_name"),
        "rating": int(rating),
        "fit_feedback": fit_feedback,
        "comment": (comment or "").strip(),
        "created_at": datetime.now().isoformat(),
    }
    fb_list.append(rec)
    profile["last_updated"] = datetime.now().isoformat()
    _write_memory(memory)
    return {"success": True, "message": "Thank you! Your post-delivery feedback has been saved.", "feedback": rec}


def get_post_delivery_feedback(customer_id):
    cid = _safe_customer_key(customer_id)
    if not cid:
        return []
    prof = get_customer_memory(cid)
    fb = prof.get("post_delivery_feedback", []) if isinstance(prof, dict) else []
    return fb if isinstance(fb, list) else []


# ============================================================
# MODULE 10: PERSONAL STYLE EVOLUTION
# ============================================================


def get_style_evolution_profile(customer_id):
    cid = _safe_customer_key(customer_id)
    if not cid:
        return {}
    prof = get_customer_memory(cid)
    if not isinstance(prof, dict):
        return {}
    return {
        "preferences": prof.get("style_evolution", {}),
        "purchase_count": len(get_customer_orders(cid)),
        "feedback_count": len(prof.get("post_delivery_feedback", [])),
    }


def save_style_evolution_profile(
    customer_id,
    *,
    preferred_colours="",
    preferred_categories="",
    preferred_occasions="",
    budget_min=1000,
    budget_max=10000,
    disliked_styles="",
    language_pref="English",
):
    cid = _safe_customer_key(customer_id)
    if not cid:
        return {"success": False, "error": "Valid customer ID is required."}

    memory = load_memory()
    profile = memory.setdefault(cid, {})
    now = datetime.now().isoformat()
    evo = {
        "preferred_colours": (preferred_colours or "").strip(),
        "preferred_categories": (preferred_categories or "").strip(),
        "preferred_occasions": (preferred_occasions or "").strip(),
        "budget_min": float(budget_min or 0),
        "budget_max": float(budget_max or 0),
        "disliked_styles": (disliked_styles or "").strip(),
        "language_pref": language_pref,
        "updated_at": now,
    }
    profile["style_evolution"] = evo
    profile["last_updated"] = now
    _write_memory(memory)
    return {"success": True, "message": "Your Style Evolution preferences have been updated.", "style_evolution": evo}


def delete_style_evolution_profile(customer_id, confirmed=False):
    cid = _safe_customer_key(customer_id)
    if not cid:
        return {"success": False, "error": "Valid customer ID is required."}
    if confirmed is not True:
        return {"success": False, "error": "Confirmation is required to delete your Style Evolution preferences."}

    memory = load_memory()
    profile = memory.get(cid, {})
    if "style_evolution" not in profile:
        return {"success": False, "error": "No saved Style Evolution preferences found."}
    del profile["style_evolution"]
    profile["last_updated"] = datetime.now().isoformat()
    _write_memory(memory)
    return {"success": True, "message": "Style Evolution preferences deleted."}

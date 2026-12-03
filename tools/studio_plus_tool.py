import json
import os
from pathlib import Path

from dotenv import load_dotenv

from tools.product_schema import NOT_SPECIFIED
from tools.product_tool import load_products
from tools.style_studio_tool import (
    _call_groq_text,
    _format_catalogue_context,
    _language_instruction,
    _match_catalogue_by_colours,
    analyze_outfit_image,
    validate_image_upload,
)

load_dotenv()

COLOUR_HARMONY_MAP = {
    "Pink": {
        "complementary": ["Peacock Teal", "Emerald Green", "Antique Gold"],
        "analogous": ["Royal Wine", "Rose", "Coral Peach"],
        "contrast": ["Ivory Cream", "Royal Blue", "Champagne Gold"],
        "jewellery": "Antique Gold, Kundan, or Pearl & Polki",
        "accessories": "Ivory potli bag, antique gold block heels or kolhapuris",
    },
    "Royal Blue": {
        "complementary": ["Antique Gold", "Mustard Marigold", "Warm Coral"],
        "analogous": ["Peacock Teal", "Navy", "Indigo"],
        "contrast": ["Vibrant Pink", "Ivory Cream", "Silver"],
        "jewellery": "Silver oxidized, Diamond-cut, or Antique Gold temple jewellery",
        "accessories": "Gold or silver embroidered clutch, champagne strappy heels",
    },
    "Green": {
        "complementary": ["Vibrant Pink", "Royal Wine", "Ruby Red"],
        "analogous": ["Peacock Teal", "Olive", "Mint"],
        "contrast": ["Antique Gold", "Ivory Cream", "Mustard"],
        "jewellery": "Gold jhumkas, Pearl drops, or Kundan choker",
        "accessories": "Tan/gold mojaris, blush pink or gold sling/potli",
    },
    "Wine": {
        "complementary": ["Antique Gold", "Soft Sage", "Peacock Teal"],
        "analogous": ["Vibrant Pink", "Berry", "Burgundy"],
        "contrast": ["Warm Ivory", "Champagne", "Rose Gold"],
        "jewellery": "Kundan or Rose Gold / Antique Gold",
        "accessories": "Ivory silk potli, rose-gold or champagne heels",
    },
    "Gold": {
        "complementary": ["Royal Wine", "Royal Blue", "Emerald Green"],
        "analogous": ["Mustard", "Warm Ivory", "Amber"],
        "contrast": ["Black", "Peacock Teal", "Magenta Pink"],
        "jewellery": "Ruby/Emerald stone accents or Pearl strands",
        "accessories": "Royal Wine velvet clutch, metallic nude footwear",
    },
}

FABRIC_REFERENCE_PROFILES = {
    "Silk": {
        "composition": "Natural protein fiber (silkworm cocoon filament — verify exact percentage on product label)",
        "texture": "Smooth, lustrous, fine-to-crisp depending on weave (e.g. Banarasi/Kanjeevaram vs Tussar)",
        "thickness": "Light to medium-heavy depending on ply and zari",
        "breathability": "Moderate to good",
        "drape": "Fluid, graceful, holds pleats cleanly",
        "transparency": "Opaque (unless sheer organza-silk)",
        "stretchability": "Minimal natural stretch",
        "comfort": "Luxurious against skin; best in mild/AC or festive settings",
        "seasonal_suitability": "Festive, Autumn, Winter, Evening wear",
        "maintenance": "Dry clean preferred; shade dry; low-heat reverse iron",
        "occasion_suitability": "Weddings, Receptions, Pujas, Traditional Festivals",
    },
    "Cotton": {
        "composition": "Natural cellulose plant fiber (verify exact blend on product label)",
        "texture": "Crisp, matte, breathable weave",
        "thickness": "Light to medium",
        "breathability": "Very High",
        "drape": "Structured to soft",
        "transparency": "Opaque to slightly sheer in fine mulmul",
        "stretchability": "Low (unless blended with elastane)",
        "comfort": "Very high for warm humid Indian climates",
        "seasonal_suitability": "Summer, Spring, Everyday Daytime",
        "maintenance": "Gentle wash; mild detergent; medium iron",
        "occasion_suitability": "Office, Casual Daily Wear, Summer Pujas",
    },
    "Georgette": {
        "composition": "Crepe-twisted yarns (traditionally silk or synthetic — verify on product label)",
        "texture": "Slightly grainy, bouncy matte feel",
        "thickness": "Light",
        "breathability": "Moderate",
        "drape": "Flowy and flattering",
        "transparency": "Semi-sheer (usually needs lining)",
        "stretchability": "Slight natural give from twisted weave",
        "comfort": "Lightweight and easy to carry",
        "seasonal_suitability": "All-season / Festive evenings",
        "maintenance": "Gentle hand wash or dry clean; low steam",
        "occasion_suitability": "Parties, Sangeet, Receptions, Festive Events",
    },
    "Chiffon": {
        "composition": "Fine sheer plain-weave yarn (silk or poly — verify on label)",
        "texture": "Ultra-soft, airy, sheer",
        "thickness": "Very Light",
        "breathability": "Good",
        "drape": "Delicate, floating drape",
        "transparency": "Sheer (requires lining)",
        "stretchability": "Minimal",
        "comfort": "Featherlight",
        "seasonal_suitability": "Summer, Daytime & Evening events",
        "maintenance": "Dry clean or delicate cold wash; avoid snagging",
        "occasion_suitability": "Daytime Parties, Summer Weddings, Casual Elegance",
    },
    "Organza": {
        "composition": "Crisp sheer plain weave (silk or synthetic — verify on label)",
        "texture": "Crisp, structured, translucent",
        "thickness": "Light with stiff body",
        "breathability": "Moderate",
        "drape": "Sculpted, voluminous silhouette",
        "transparency": "Sheer (requires lining)",
        "stretchability": "None",
        "comfort": "Structured; best with soft inner lining",
        "seasonal_suitability": "Spring, Summer, Day Weddings",
        "maintenance": "Dry clean only; store carefully without sharp creases",
        "occasion_suitability": "Engagements, Day Weddings, Floral Festivities",
    },
    "Velvet": {
        "composition": "Dense cut-pile fabric (silk/viscose/poly — verify on label)",
        "texture": "Plush, rich pile",
        "thickness": "Heavy",
        "breathability": "Low to moderate",
        "drape": "Heavy regal fall",
        "transparency": "Opaque",
        "stretchability": "Minimal (unless stretch velvet)",
        "comfort": "Warm and cozy",
        "seasonal_suitability": "Winter, Late-night receptions",
        "maintenance": "Dry clean only; steam from reverse; never press flat",
        "occasion_suitability": "Winter Weddings, Sangeet Nights, Royal Receptions",
    },
    "Linen": {
        "composition": "Natural flax fiber",
        "texture": "Textured slub weave, cool touch",
        "thickness": "Light to medium",
        "breathability": "Extremely High",
        "drape": "Crisp relaxed fall",
        "transparency": "Opaque to slightly semi-sheer in white",
        "stretchability": "None",
        "comfort": "Cooling in peak heat",
        "seasonal_suitability": "Summer",
        "maintenance": "Gentle wash; steam iron while damp",
        "occasion_suitability": "Office, Brunch, Daytime Festive",
    },
    "Rayon": {
        "composition": "Semi-synthetic regenerated cellulose fiber",
        "texture": "Soft, smooth, cool",
        "thickness": "Light to medium",
        "breathability": "Good",
        "drape": "Fluid, soft fall",
        "transparency": "Mostly opaque",
        "stretchability": "Low",
        "comfort": "Soft and skin-friendly",
        "seasonal_suitability": "Spring, Summer, Everyday",
        "maintenance": "Gentle cold wash; shade dry; avoid wringing",
        "occasion_suitability": "Daily Wear, College, Casual Office",
    },
    "Net": {
        "composition": "Open-mesh knotted or woven yarn (verify base fiber on label)",
        "texture": "Open mesh, textured if embroidered",
        "thickness": "Light",
        "breathability": "High (mesh)",
        "drape": "Structured to soft",
        "transparency": "Sheer (requires full lining)",
        "stretchability": "Minimal",
        "comfort": "Depends on inner lining softness",
        "seasonal_suitability": "All-season evening wear",
        "maintenance": "Dry clean; store flat to prevent snags",
        "occasion_suitability": "Receptions, Sangeet, Party Wear",
    },
    "Crepe": {
        "composition": "High-twist crimped yarn (silk, viscose, or poly — verify on label)",
        "texture": "Pebbled, crinkled matte finish",
        "thickness": "Light to medium",
        "breathability": "Moderate",
        "drape": "Sleek, wrinkle-resistant drape",
        "transparency": "Mostly opaque",
        "stretchability": "Slight natural give",
        "comfort": "Comfortable & travel-friendly",
        "seasonal_suitability": "All-season",
        "maintenance": "Gentle wash or dry clean; low iron",
        "occasion_suitability": "Office, Evening Parties, Travel Festive",
    },
}


# ============================================================
# PHASE 7: AI COMPLETE LOOK CREATOR
# ============================================================


def create_complete_look(
    *,
    product_name=None,
    file_bytes=None,
    filename=None,
    occasion="Wedding / Festive",
    language="English",
):
    products = load_products()
    selected_product = None
    analysis = None

    if product_name:
        selected_product = next(
            (p for p in products if p.get("name", "").lower() == product_name.strip().lower()),
            None,
        )
        if not selected_product:
            return {"success": False, "error": "Selected product not found in catalogue."}
        target_colours = [selected_product.get("color", "Gold")]
    elif file_bytes is not None and filename:
        analysis = analyze_outfit_image(file_bytes, filename)
        if not analysis.get("success"):
            return analysis
        target_colours = analysis.get("dominant_colours", ["Gold"])
    else:
        return {"success": False, "error": "Please select a catalogue product or upload an outfit photo."}

    harmony_key = next(
        (k for k in COLOUR_HARMONY_MAP if k.lower() in " ".join(target_colours).lower()),
        "Pink",
    )
    palette_info = COLOUR_HARMONY_MAP[harmony_key]

    in_stock_matches = [
        m for m in _match_catalogue_by_colours(target_colours, products, limit=len(products))
        if int(m["product"].get("stock", 0) or 0) > 0
    ][:3]

    sys_prompt = (
        "You are TATHVA's Complete Look Director. "
        + _language_instruction(language)
        + "\nGenerate a structured Complete Look Plan with these exact sections:\n"
        "- **Main Outfit**\n- **Matching Blouse**\n- **Jewellery (Earrings, Necklace, Bangles)**\n"
        "- **Footwear & Handbag**\n- **Hairstyle & Makeup**\n- **Matching Colour Palette & Occasion Suitability**\n\n"
        "STRICT HONESTY RULE: Clearly state which items are **Available in TATHVA Catalogue (In Stock)** "
        "versus **External Styling Ideas (Not Sold at TATHVA)**. Never claim out-of-stock or external items are in stock."
    )

    user_prompt = (
        f"Occasion: {occasion}\n"
        f"Selected Catalogue Product: {json.dumps(selected_product, ensure_ascii=False) if selected_product else 'None (Customer uploaded photo)'}\n"
        f"Uploaded Photo Analysis: {json.dumps(analysis, ensure_ascii=False) if analysis else 'None'}\n"
        f"In-Stock TATHVA Catalogue Products: {_format_catalogue_context([m['product'] for m in in_stock_matches])}"
    )

    ai_text, ai_err = _call_groq_text(sys_prompt, user_prompt)
    if not ai_text:
        outfit_label = selected_product["name"] if selected_product else f"Uploaded Outfit ({', '.join(target_colours)})"
        ai_text = (
            f"### Complete Styling Plan for {outfit_label}\n"
            f"- **Main Outfit**: {outfit_label}\n"
            f"- **Matching Blouse (AI Idea)**: Contrast {', '.join(palette_info['complementary'][:2])} silk or brocade blouse\n"
            f"- **Jewellery (AI Idea)**: {palette_info['jewellery']} (Earrings: Jhumkas, Necklace: Choker/Rani Haar, Bangles: Gold/Stone set)\n"
            f"- **Footwear & Handbag (AI Idea)**: {palette_info['accessories']}\n"
            f"- **Hairstyle & Makeup (AI Idea)**: Soft low bun with fresh flowers or waves; warm kohl eyes and rose/berry lip\n"
            f"- **Occasion Suitability**: Ideal for {occasion}"
        )

    return {
        "success": True,
        "selected_product": selected_product,
        "analysis": analysis,
        "target_colours": target_colours,
        "palette_info": palette_info,
        "in_stock_catalogue_products": [m["product"] for m in in_stock_matches],
        "plan_markdown": ai_text,
        "ai_powered": ai_err is None,
    }


# ============================================================
# PHASE 8: VIRTUAL TRY-ON STUDIO (PRIVACY-FIRST, NO FAKE SIMS)
# ============================================================


def check_tryon_service_status():
    """Verify whether a genuine image-generation API is configured in .env."""
    for env_key in ("OPENAI_IMAGE_API_KEY", "GEMINI_API_KEY", "IMAGE_GEN_API_KEY"):
        if os.getenv(env_key, "").strip():
            return {"configured": True, "provider": env_key}
    return {
        "configured": False,
        "provider": None,
        "reason": (
            "No image-generation API key (`GEMINI_API_KEY`, `OPENAI_IMAGE_API_KEY`, or `IMAGE_GEN_API_KEY`) "
            "is configured in `.env`. Groq currently provides text and audio models only, "
            "and TATHVA never simulates Virtual Try-On with fake images."
        ),
    }


def run_virtual_tryon(file_bytes, filename, product_name, consent_given=False):
    if consent_given is not True:
        return {
            "success": False,
            "error": "Explicit privacy consent is required before processing your photo.",
        }

    validated = validate_image_upload(file_bytes, filename)
    if not validated.get("success"):
        return validated

    products = load_products()
    product = next((p for p in products if p.get("name", "").lower() == (product_name or "").strip().lower()), None)
    if not product:
        return {"success": False, "error": "Selected catalogue outfit was not found."}

    status = check_tryon_service_status()
    if not status["configured"]:
        return {
            "success": False,
            "unavailable": True,
            "error": status["reason"],
            "product": product,
        }

    # If a provider key IS configured in the future, invoke it cleanly without faking outputs
    return {
        "success": False,
        "unavailable": True,
        "error": (
            f"Provider `{status['provider']}` detected in `.env`, but live image-to-image try-on "
            "adapter requires endpoint configuration before generating previews."
        ),
        "product": product,
    }


# ============================================================
# PHASE 9: BLOUSE DESIGN STUDIO
# ============================================================


def generate_blouse_design_spec(
    *,
    front_neck,
    back_neck,
    sleeve_length,
    sleeve_style,
    border_design,
    embroidery_style,
    blouse_colour,
    fabric_choice,
    paired_product_name="",
    language="English",
):
    sys_prompt = (
        "You are TATHVA's Bespoke Blouse Designer. "
        + _language_instruction(language)
        + " Give practical tailoring, lining, pad/closure, and saree/lehenga pairing guidance for the selected blouse design."
    )
    user_prompt = (
        f"Front Neck: {front_neck}\nBack Neck: {back_neck}\n"
        f"Sleeve: {sleeve_length} ({sleeve_style})\nBorder: {border_design}\n"
        f"Embroidery: {embroidery_style}\nColour: {blouse_colour}\nFabric: {fabric_choice}\n"
        f"Paired TATHVA Outfit: {paired_product_name or 'Custom Saree/Lehenga'}"
    )
    ai_text, ai_err = _call_groq_text(sys_prompt, user_prompt)
    if not ai_text:
        ai_text = (
            f"**Custom Blouse Blueprint ({blouse_colour} {fabric_choice})**\n"
            f"- **Front & Back**: {front_neck} front with {back_neck} back\n"
            f"- **Sleeves**: {sleeve_length} · {sleeve_style}\n"
            f"- **Work & Border**: {embroidery_style} with {border_design}\n"
            "- **Tailoring Note**: Recommend breathable cotton/silk-blend inner lining with concealed side zip or back hook closure."
        )
    return {"success": True, "notes_markdown": ai_text, "ai_powered": ai_err is None}


# ============================================================
# PHASE 10: COLOUR HARMONY SCANNER
# ============================================================


def scan_colour_harmony(*, file_bytes=None, filename=None, manual_colour=None, products=None):
    ai_detected = None
    if file_bytes is not None and filename:
        ai_detected = analyze_outfit_image(file_bytes, filename)
        if not ai_detected.get("success"):
            return ai_detected

    if manual_colour and manual_colour.strip():
        chosen_primary = manual_colour.strip()
        source_label = "Manually Selected Colour"
    elif ai_detected:
        chosen_primary = ai_detected["primary_colour"]
        source_label = "AI-Detected Colour"
    else:
        return {"success": False, "error": "Upload a photo or choose a colour manually."}

    harmony_key = next(
        (k for k in COLOUR_HARMONY_MAP if k.lower() in chosen_primary.lower()),
        "Pink",
    )
    palette = COLOUR_HARMONY_MAP[harmony_key]
    products = products if products is not None else load_products()
    search_colours = [chosen_primary] + palette["complementary"] + palette["contrast"]
    matches = _match_catalogue_by_colours(search_colours, products, limit=3)

    return {
        "success": True,
        "source_label": source_label,
        "active_colour": chosen_primary,
        "ai_detected": ai_detected,
        "manual_colour": manual_colour.strip() if manual_colour else None,
        "harmony": palette,
        "catalogue_matches": matches,
    }


# ============================================================
# PHASE 11: FABRIC INTELLIGENCE
# ============================================================


def get_product_fabric_comparison_row(product):
    fab = product.get("fabric") or {}
    care = product.get("care") or {}
    basic = product.get("basic") or {}
    ver_fab = bool((product.get("verification") or {}).get("verified_sections", {}).get("fabric"))

    return {
        "Product": f"{product.get('name')} ({product.get('id')})",
        "Verification": "Seller Verified ✅" if ver_fab else "Seller Provided / Unverified",
        "Fabric Name": fab.get("fabric_name") or NOT_SPECIFIED,
        "Composition": fab.get("composition") or NOT_SPECIFIED,
        "Texture": fab.get("texture") or NOT_SPECIFIED,
        "Thickness": fab.get("thickness") or NOT_SPECIFIED,
        "Breathability": fab.get("breathability") or NOT_SPECIFIED,
        "Drape": fab.get("drape") or NOT_SPECIFIED,
        "Transparency": fab.get("transparency") or NOT_SPECIFIED,
        "Stretchability": fab.get("stretchability") or NOT_SPECIFIED,
        "Comfort": fab.get("comfort") or NOT_SPECIFIED,
        "Seasonal Suitability": fab.get("seasonal_suitability") or basic.get("season") or NOT_SPECIFIED,
        "Maintenance": care.get("washing_method") or care.get("dry_clean") or NOT_SPECIFIED,
        "Occasion Suitability": ", ".join(basic.get("occasion", [])) or NOT_SPECIFIED,
    }


def compare_general_fabrics(fabric_a, fabric_b):
    a = FABRIC_REFERENCE_PROFILES.get(fabric_a)
    b = FABRIC_REFERENCE_PROFILES.get(fabric_b)
    if not a or not b:
        return {"success": False, "error": "Select valid fabrics from the reference list."}
    fields = [
        ("Composition", "composition"),
        ("Texture", "texture"),
        ("Thickness", "thickness"),
        ("Breathability", "breathability"),
        ("Drape", "drape"),
        ("Transparency", "transparency"),
        ("Stretchability", "stretchability"),
        ("Comfort", "comfort"),
        ("Seasonal Suitability", "seasonal_suitability"),
        ("Maintenance", "maintenance"),
        ("Occasion Suitability", "occasion_suitability"),
    ]
    rows = [{"Attribute": label, fabric_a: a[k], fabric_b: b[k]} for label, k in fields]
    return {"success": True, "rows": rows}

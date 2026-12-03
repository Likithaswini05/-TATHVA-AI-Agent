import copy
import json
import os
import uuid
from pathlib import Path

from tools.style_studio_tool import validate_image_upload

BASE_DIR = Path(__file__).resolve().parent.parent
CONFIG_FILE = BASE_DIR / "data" / "business_settings.json"
BRAND_ASSET_DIR = BASE_DIR / "data" / "brand_assets"

DEFAULT_BUSINESS_CONFIG = {
    "dealer_id": "tathva_default",
    "business_name": "TATHVA",
    "gstin": "",
    "store_state": "Telangana",
    "invoice_prefix": "TATHVA-INV",
    "gst_tax_mode": "inclusive",
    "delivery_charge": 0.0,
    "free_delivery_threshold": 0.0,
    "sub_tagline": "Royal Indian Couture",
    "brand_tagline": "Your Fashion Business. Reimagined with AI.",
    "logo_path": "",
    "colours": {
        "royal_wine": "#6D1748",
        "vibrant_pink": "#E94E91",
        "antique_gold": "#D6A63C",
        "peacock_teal": "#087E78",
    },
    "contact_phone": "",
    "contact_email": "",
    "address": "",
    "social_links": {
        "instagram": "",
        "facebook": "",
        "youtube": "",
    },
    "categories": ["Saree", "Traditional Dress", "Kurti"],
    "about_boutique": (
        "TATHVA curates handcrafted Indian designer sarees, traditional dresses, and everyday kurtis "
        "with transparent seller specifications and AI-assisted styling."
    ),
    "shipping_policy": (
        "Orders are typically dispatched within 2–4 business days across India. "
        "Track your order status anytime inside Checkout & Orders using your registered mobile number."
    ),
    "return_policy": (
        "7-day return or exchange on unused, unwashed items with original tags intact. "
        "Custom-stitched or altered pieces are non-returnable unless damaged on arrival."
    ),
    "privacy_policy": (
        "Customer mobile numbers, delivery addresses, wardrobe photos, and measurements are isolated "
        "per customer account. Personal photos are stored only with explicit customer consent and may be deleted anytime."
    ),
    "terms_conditions": (
        "All product specifications, prices, and stock counts reflect seller-entered catalogue records. "
        "Direct UPI orders remain pending until manual bank verification by the seller."
    ),
}


def load_business_config():
    cfg = copy.deepcopy(DEFAULT_BUSINESS_CONFIG)
    if CONFIG_FILE.exists():
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                saved = json.load(f)
            if isinstance(saved, dict):
                for k, v in saved.items():
                    if k in ("colours", "social_links") and isinstance(v, dict):
                        cfg[k].update(v)
                    else:
                        cfg[k] = v
        except (OSError, ValueError):
            pass
    return cfg


def save_business_config(new_config):
    merged = load_business_config()
    if isinstance(new_config, dict):
        for k, v in new_config.items():
            if k in ("colours", "social_links") and isinstance(v, dict):
                merged[k].update(v)
            else:
                merged[k] = v

    CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = CONFIG_FILE.with_suffix(".json.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(merged, f, indent=4, ensure_ascii=False)
    os.replace(tmp, CONFIG_FILE)
    return {"success": True, "message": "Boutique business settings saved.", "config": merged}


def save_business_logo(file_bytes, filename):
    validated = validate_image_upload(file_bytes, filename)
    if not validated.get("success"):
        return validated

    BRAND_ASSET_DIR.mkdir(parents=True, exist_ok=True)
    logo_id = "logo_" + uuid.uuid4().hex[:8] + ".png"
    out_path = BRAND_ASSET_DIR / logo_id
    img = validated["image"].copy()
    img.thumbnail((420, 420))
    img.save(out_path, format="PNG")
    rel = str(out_path.relative_to(BASE_DIR)).replace("\\", "/")
    return save_business_config({"logo_path": rel})

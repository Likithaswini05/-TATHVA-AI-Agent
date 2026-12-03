import copy
from datetime import date, timedelta

from tools.product_schema import normalize_product

DEMO_BOUTIQUE_CONFIG = {
    "dealer_id": "demo_dealer",
    "delivery_charge": 99.0,
    "free_delivery_threshold": 5000.0,
    "business_name": "[DEMO] Kanchipuram & TATHVA Heritage Couture",
    "sub_tagline": "SAMPLE BOUTIQUE · INTERACTIVE DEALER DEMO",
    "brand_tagline": "Experience how your customers browse collections, inspect specs, ask AI in Telugu/English/Hinglish, and check out seamlessly.",
    "contact_phone": "+91 90000 00000 (Demo Hotline)",
    "contact_email": "demo-boutique@tathva.example",
    "address": "Plot 42, Jubilee Hills Road No. 36, Hyderabad, Telangana - 500033 (Sample Address)",
    "about_boutique": (
        "DEMO BOUTIQUE PROFILE: Replace this section with your real boutique story, heritage weaves, "
        "custom tailoring turnaround, and WhatsApp/showroom details during onboarding."
    ),
    "shipping_policy": "DEMO POLICY: Typical pan-India dispatch in 2–4 business days with live tracking updates inside Customer Orders.",
    "return_policy": "DEMO POLICY: 7-day unused exchange with original tags intact; custom-tailored pieces excluded.",
    "privacy_policy": "DEMO POLICY: Customer phone numbers, measurements, and uploaded photos remain strictly isolated per customer.",
    "terms_conditions": "DEMO POLICY: No real orders or payments are processed inside Dealer Demo Mode.",
    "social_links": {"instagram": "@demo.heritage.couture", "facebook": "DemoHeritageCouture"},
}

_RAW_DEMO_PRODUCTS = [
    {
        "id": "DEMO-001",
        "name": "[DEMO] Pochampally Ikat Silk Saree",
        "category": "Saree",
        "price": 6800,
        "sizes": ["Free Size"],
        "color": "Royal Wine",
        "stock": 8,
        "fabric": "Handloom Silk",
        "blouse_piece": "Included (0.8m unstitched silk — Demo)",
        "occasion": "Wedding, Muhurtham, Puja",
        "description": "Handloom Royal Wine Pochampally Ikat silk saree with antique gold zari border and matching unstitched blouse piece.",
        "package_contents": "1 Silk Saree (5.5m) + 1 Unstitched Blouse Piece (0.8m)",
        "shipping_info": "Dispatched in 2–3 business days (Demo)",
        "return_policy": "7-day unused exchange (Demo)",
        "basic": {
            "subcategory": "Handloom Silk Saree",
            "brand_designer": "TATHVA Heritage Demo Atelier",
            "color_variations": ["Royal Wine", "Antique Gold"],
            "pattern": "Pochampally Ikat Diamond Weave",
            "occasion": ["Wedding", "Muhurtham", "Festive", "Puja"],
            "season": "All Season",
            "discount_percent": 0,
            "sku": "DEMO-IKAT-001",
            "status": "Active",
        },
        "fabric": {
            "fabric_name": "Handloom Mulberry Silk",
            "composition": "100% Pure Mulberry Silk with Tested Zari",
            "quality_grade": "Handloom Guild Grade A",
            "texture": "Smooth Lustrous Weave",
            "drape": "Crisp & Graceful",
            "comfort": "Soft Breathable Silk",
            "seasonal_suitability": "Wedding & Festive Wear",
        },
        "measurements": {
            "unit_preference": "inches",
            "saree_length": "216 inches (5.5m)",
            "saree_width": "46 inches",
            "blouse_piece_included": "Yes",
            "blouse_piece_length": "31.5 inches (0.8m)",
            "border_dimensions": "4 inches Antique Gold Zari Border",
        },
        "design": {
            "stitching_type": "Unstitched",
            "embroidery": "Ikat Tie-Dye Motif",
            "zari_work": "Antique Gold Zari Pallu & Border",
            "border_design": "Temple & Geometric Zari",
            "craft_method": "Handloom Double Ikat",
        },
        "care": {
            "washing_method": "Dry clean only",
            "dry_clean": "Recommended by textile specialist",
            "ironing_temp": "Low steam on reverse with muslin cloth",
            "storage": "Wrap in breathable pure cotton muslin bag",
        },
        "images": [
            {"label": "Front Drape View", "path": "data/demo_images/demo_saree_front.png"},
            {"label": "Zari Pallu & Ikat Detail", "path": "data/demo_images/demo_saree_detail.png"},
        ],
        "verification": {
            "seller_verified": True,
            "origin": "Pochampally Cluster, Telangana (Demo Sample)",
            "authenticity_note": "Handloom sample verified for dealer presentation",
            "verified_sections": {"basic": True, "fabric": True, "measurements": True, "care": True},
        },
    },
    {
        "id": "DEMO-002",
        "name": "[DEMO] Festive Pink Zari Anarkali",
        "category": "Traditional Dress",
        "price": 2950,
        "sizes": ["S", "M", "L", "XL"],
        "color": "Vibrant Pink",
        "stock": 5,
        "fabric": "Not specified by seller (Demo Transparency Example)",
        "blouse_piece": "N/A (Stitched Anarkali + Dupatta)",
        "occasion": "Festive, Reception, Sangeet",
        "description": "Vibrant pink kalidar Anarkali dress with metallic gold yoke work and flowing organza dupatta.",
        "package_contents": "1 Stitched Anarkali Gown + 1 Sheer Dupatta",
        "shipping_info": "Dispatched within 48 hours (Demo)",
        "return_policy": "7-day size exchange (Demo)",
        "basic": {
            "subcategory": "Festive Kalidar Anarkali",
            "brand_designer": "TATHVA Festive Demo Studio",
            "color_variations": ["Vibrant Pink", "Rose Gold"],
            "pattern": "Flared Kalidar with Yoke Buttis",
            "occasion": ["Festive", "Reception", "Sangeet"],
            "season": "Festive / Evening",
            "discount_percent": 10,
            "sku": "DEMO-ANR-002",
            "status": "Active",
        },
        "fabric": {
            "fabric_name": "Georgette Blend",
            "composition": "",
            "quality_grade": "",
            "drape": "Flowing Flare",
            "lining_material": "Soft Crepe Inner Lining",
        },
        "measurements": {
            "unit_preference": "inches",
            "total_length": "54 inches",
            "flare": "140 inches (3.5m gher)",
        },
        "design": {
            "stitching_type": "Stitched",
            "neck_design": "Sweetheart Boat Neck",
            "zari_work": "Antique Gold Yoke & Hem Border",
            "closure_type": "Concealed Side Zip",
            "lining_available": "Yes (Full Cotton-Crepe Lining)",
        },
        "care": {
            "washing_method": "Gentle cold hand wash or dry clean",
            "ironing_temp": "Steam on reverse",
        },
        "images": [
            {"label": "Full Anarkali Silhouette", "path": "data/demo_images/demo_anarkali_front.png"},
            {"label": "Gold Zari Yoke Close-up", "path": "data/demo_images/demo_anarkali_detail.png"},
        ],
        "verification": {
            "seller_verified": False,
            "verified_sections": {"basic": True},
        },
    },
    {
        "id": "DEMO-003",
        "name": "[DEMO] Everyday Peacock Teal Kurti",
        "category": "Kurti",
        "price": 1450,
        "sizes": ["S", "M", "L", "XL", "XXL"],
        "color": "Peacock Teal",
        "stock": 14,
        "fabric": "Handloom Cotton",
        "blouse_piece": "N/A (Kurti only)",
        "occasion": "Office, Casual, Daytime",
        "description": "Breathable Peacock Teal handloom cotton straight kurti with minimal antique gold placket detailing.",
        "package_contents": "1 Stitched Straight Kurti",
        "shipping_info": "Ready to ship (Demo)",
        "return_policy": "7-day exchange (Demo)",
        "basic": {
            "subcategory": "Handloom Straight Kurti",
            "brand_designer": "TATHVA Daily Craft Demo",
            "color_variations": ["Peacock Teal"],
            "pattern": "Woven Slub Solid with Placket Work",
            "occasion": ["Office", "Casual", "Daytime", "College"],
            "season": "Summer / All Day",
            "discount_percent": 0,
            "sku": "DEMO-KRT-003",
            "status": "Active",
        },
        "fabric": {
            "fabric_name": "Handloom Cotton",
            "composition": "100% Combed Handloom Cotton",
            "breathability": "High — Summer Friendly",
            "comfort": "Soft pre-washed finish",
        },
        "measurements": {
            "unit_preference": "inches",
            "kurti_length": "44 inches",
            "sleeve": "17 inches (Three-Quarter)",
        },
        "design": {
            "stitching_type": "Stitched",
            "neck_design": "Mandarin Keyhole Placket",
            "thread_work": "Minimal Gold Zari Thread Buttons",
        },
        "care": {
            "washing_method": "Mild cold hand wash separately",
            "storage": "Fold neatly away from dampness",
        },
        "images": [
            {"label": "Front Kurti View", "path": "data/demo_images/demo_kurti_front.png"},
        ],
        "verification": {
            "seller_verified": True,
            "origin": "Mangalagiri Handloom Style (Demo)",
            "verified_sections": {"basic": True, "fabric": True, "measurements": True, "care": True},
        },
    },
    {
        "id": "DEMO-004",
        "name": "[DEMO] Antique Gold Kanjivaram Bridal Lehenga",
        "category": "Lehenga",
        "price": 12500,
        "sizes": ["S", "M", "L"],
        "color": "Antique Gold",
        "stock": 2,
        "fabric": "Kanjivaram Silk",
        "blouse_piece": "Matched Bridal Choli + Net Dupatta",
        "occasion": "Bridal, Wedding, Muhurtham",
        "description": "Grand Antique Gold bridal silk lehenga with royal wine temple border and matching custom-tailorable choli.",
        "package_contents": "1 Bridal Lehenga Skirt + 1 Stitched Wine Choli + 1 Embroidered Dupatta",
        "shipping_info": "Insured priority dispatch (Demo)",
        "return_policy": "Showroom alteration supported (Demo)",
        "basic": {
            "subcategory": "Bridal Silk Lehenga",
            "brand_designer": "TATHVA Bridal Demo Couture",
            "color_variations": ["Antique Gold", "Royal Wine"],
            "pattern": "Temple Border Woven Silk",
            "occasion": ["Bridal", "Wedding", "Engagement"],
            "season": "All Season",
            "discount_percent": 0,
            "sku": "DEMO-LEH-004",
            "status": "Active",
        },
        "fabric": {
            "fabric_name": "Kanjivaram Silk",
            "composition": "Pure Silk Warp with Antique Gold Zari Border",
            "quality_grade": "Bridal Couture Heirloom",
            "lining_material": "Shantoon Silk Inner + Soft Can-Can",
        },
        "measurements": {
            "unit_preference": "inches",
            "lehenga_length": "42 inches",
            "waist_range": "28–36 inches (Adjustable Drawstring & Hook)",
            "flare": "180 inches (4.5m Bridal Gher)",
            "cancan_available": "Yes (Detachable)",
        },
        "design": {
            "stitching_type": "Semi-stitched",
            "border_design": "Royal Wine Kanjivaram Temple Arch Border",
            "zari_work": "Heavy Antique Gold Bridal Border",
        },
        "care": {
            "washing_method": "Strict Dry Clean Only",
            "storage": "Store flat in acid-free tissue & muslin cover",
        },
        "images": [
            {"label": "Bridal Lehenga Front", "path": "data/demo_images/demo_lehenga_front.png"},
        ],
        "verification": {
            "seller_verified": True,
            "origin": "Kanchipuram Heritage Style (Demo)",
            "verified_sections": {"basic": True, "fabric": True, "measurements": True, "care": True},
        },
    },
]

DEMO_PRODUCTS = [normalize_product(copy.deepcopy(p)) for p in _RAW_DEMO_PRODUCTS]
# Preserve explicit top-level display fields for backwards compatibility with callers inspecting dict keys directly
for _orig, _norm in zip(_RAW_DEMO_PRODUCTS, DEMO_PRODUCTS):
    _norm["fabric_label"] = _orig.get("fabric", {}).get("fabric_name", "Silk") if isinstance(_orig.get("fabric"), dict) else str(_orig.get("fabric", ""))
    _norm["blouse_piece"] = _orig.get("blouse_piece", "")
    _norm["occasion"] = _orig.get("occasion", "")

DEMO_SAMPLE_ORDERS = [
    {
        "order_id": "DEMO-ORD-101",
        "customer_name": "[DEMO] Ananya Rao",
        "customer": "[DEMO] Ananya Rao",
        "phone": "9000000001",
        "product_name": "[DEMO] Pochampally Ikat Silk Saree",
        "product": "[DEMO] Pochampally Ikat Silk Saree",
        "size": "Free Size",
        "quantity": 1,
        "total_price": 6800,
        "total": 6800,
        "payment_method": "Direct UPI",
        "upi_transaction_ref": "DEMO412987654321",
        "payment_status": "Pending Manual Verification",
        "status": "Placed",
        "dispatch_status": "Awaiting Payment Check",
        "dispatch_note": "Verify UTR in merchant bank app before packing",
        "delivery_address": {
            "house_number": "Flat 402, Sri Sai Enclave",
            "street": "Jubilee Hills Road 36",
            "city": "Hyderabad",
            "state": "Telangana",
            "pincode": "500033",
        },
    },
    {
        "order_id": "DEMO-ORD-102",
        "customer_name": "[DEMO] Kavya Reddy",
        "customer": "[DEMO] Kavya Reddy",
        "phone": "9000000002",
        "product_name": "[DEMO] Everyday Peacock Teal Kurti",
        "product": "[DEMO] Everyday Peacock Teal Kurti",
        "size": "M",
        "quantity": 1,
        "total_price": 1450,
        "total": 1450,
        "payment_method": "COD",
        "upi_transaction_ref": "",
        "payment_status": "Cash on Delivery",
        "status": "Dispatched",
        "dispatch_status": "Dispatched",
        "dispatch_note": "BlueDart Demo AWB #BD998811",
        "delivery_address": {
            "house_number": "H.No 12-4",
            "street": "Benz Circle",
            "city": "Vijayawada",
            "state": "Andhra Pradesh",
            "pincode": "520010",
        },
    },
]

DEMO_SAMPLE_CUSTOMERS = [
    {"customer_id": "90000-XXX01", "name": "[DEMO] Ananya Rao", "city": "Hyderabad", "orders": 3, "wishlist_count": 2, "preferred_lang": "Telugu / English"},
    {"customer_id": "90000-XXX02", "name": "[DEMO] Kavya Reddy", "city": "Vijayawada", "orders": 2, "wishlist_count": 1, "preferred_lang": "English"},
    {"customer_id": "90000-XXX03", "name": "[DEMO] Sneha Sharma", "city": "Visakhapatnam", "orders": 1, "wishlist_count": 3, "preferred_lang": "Hinglish"},
]

DEMO_SAMPLE_CONSULTATIONS = [
    {
        "request_id": "DEMO-CONS-01",
        "customer": "[DEMO] Ananya Rao",
        "occasion": "Sister's Muhurtham",
        "notes": "Needs custom elbow-sleeve Royal Wine maggam blouse with saree drape check",
        "status": "Stylist Reviewing",
    }
]

DEMO_STEP_TITLES = [
    "1. Welcome to TATHVA",
    "2. Open Sample Boutique Storefront",
    "3. Browse Sample Products",
    "4. Try Telugu & English AI Voice Shopping",
    "5. Open Product Details & Transparency",
    "6. Compare Products (Decision Assistant)",
    "7. Add a Product to Demo Cart",
    "8. Simulate Checkout (COD / Direct UPI)",
    "9. Explore Fashion Companion & Style Studio",
    "10. Open Admin Dashboard Demo",
    "11. Manage Sample Products",
    "12. View Sample Orders & Payment Verification",
    "13. Explore Sample Inventory",
    "14. View Sample Business Analytics",
    "15. Request a Personalized Quote",
]


def _build_demo_offers_store():
    today = date.today()
    s_day = (today - timedelta(days=2)).isoformat()
    e_day = (today + timedelta(days=30)).isoformat()
    past_start = (today - timedelta(days=40)).isoformat()
    past_exp = (today - timedelta(days=5)).isoformat()
    return {
        "offers": [
            {
                "offer_id": "DEMO-OFR-01",
                "dealer_id": "demo_dealer",
                "title": "[DEMO] Handloom Kurti Buy 2 Get 1 Free",
                "description": "Order 3 Handloom Kurtis and get 1 Kurti value off automatically.",
                "offer_type": "bxgy",
                "discount_value": 0.0,
                "buy_qty": 2,
                "get_qty": 1,
                "bxgy_discount_percent": 100.0,
                "scope_type": "category",
                "target_categories": ["Kurti"],
                "target_products": [],
                "min_order_value": 0.0,
                "max_discount_cap": 0.0,
                "start_date": s_day,
                "expiry_date": e_day,
                "active": True,
            },
        ],
        "coupons": [
            {
                "coupon_id": "DEMO-CPN-01",
                "dealer_id": "demo_dealer",
                "code": "DEMO10",
                "title": "[DEMO] 10% Festive Couture Off",
                "description": "10% off (up to ₹1,000) on orders of ₹2,000 or more.",
                "discount_type": "percentage",
                "discount_value": 10.0,
                "scope_type": "storewide",
                "target_categories": [],
                "target_products": [],
                "min_order_value": 2000.0,
                "max_discount_cap": 1000.0,
                "start_date": s_day,
                "expiry_date": e_day,
                "total_usage_limit": 100,
                "per_customer_limit": 2,
                "usage_count": 1,
                "active": True,
            },
            {
                "coupon_id": "DEMO-CPN-02",
                "dealer_id": "demo_dealer",
                "code": "SAREE500",
                "title": "[DEMO] ₹500 Off Silk Sarees",
                "description": "Flat ₹500 off on Sarees above ₹4,000.",
                "discount_type": "fixed",
                "discount_value": 500.0,
                "scope_type": "category",
                "target_categories": ["Saree"],
                "target_products": [],
                "min_order_value": 4000.0,
                "max_discount_cap": 500.0,
                "start_date": s_day,
                "expiry_date": e_day,
                "total_usage_limit": 50,
                "per_customer_limit": 1,
                "usage_count": 0,
                "active": True,
            },
            {
                "coupon_id": "DEMO-CPN-EXP",
                "dealer_id": "demo_dealer",
                "code": "DEMOEXPIRED",
                "title": "[DEMO] Expired Sample Code",
                "description": "Used to demonstrate server rejection of expired coupons.",
                "discount_type": "percentage",
                "discount_value": 25.0,
                "scope_type": "storewide",
                "target_categories": [],
                "target_products": [],
                "min_order_value": 500.0,
                "max_discount_cap": 1000.0,
                "start_date": past_start,
                "expiry_date": past_exp,
                "total_usage_limit": 10,
                "per_customer_limit": 1,
                "usage_count": 0,
                "active": True,
            },
        ],
        "redemptions": [
            {
                "redemption_id": "DEMO-RDM-01",
                "dealer_id": "demo_dealer",
                "coupon_id": "DEMO-CPN-01",
                "coupon_code": "DEMO10",
                "offer_id": "",
                "customer_id": "9000000001",
                "order_id": "DEMO-ORD-101",
                "subtotal": 6800.0,
                "discount_amount": 680.0,
                "delivery_charge": 0.0,
                "final_total": 6120.0,
                "status": "applied",
                "redeemed_at": today.isoformat(),
            }
        ],
    }


DEMO_OFFERS_STORE = _build_demo_offers_store()


PRESENTATION_PAGES = [
    "🏠 Overview",
    "👗 Customer Website",
    "🎙️ AI Shopping Assistant",
    "🔍 Product Details",
    "✨ Fashion Studio",
    "🔐 Owner Dashboard",
    "📈 Business Benefits",
    "📞 Request a Demo",
    "📩 Request a Quote",
]


def build_fresh_demo_state():
    return {
        "step": 0,
        "products": [normalize_product(copy.deepcopy(p)) for p in DEMO_PRODUCTS],
        "cart": [
            {
                "product_name": DEMO_PRODUCTS[0]["name"],
                "size": "Free Size",
                "quantity": 1,
                "unit_price": DEMO_PRODUCTS[0]["price"],
                "subtotal": DEMO_PRODUCTS[0]["price"],
            }
        ],
        "wishlist": [
            {
                "product_name": DEMO_PRODUCTS[1]["name"],
                "category": DEMO_PRODUCTS[1]["category"],
                "colour": DEMO_PRODUCTS[1]["color"],
                "price": DEMO_PRODUCTS[1]["price"],
            }
        ],
        "favourites": [
            {
                "product_name": DEMO_PRODUCTS[2]["name"],
                "category": DEMO_PRODUCTS[2]["category"],
                "colour": DEMO_PRODUCTS[2]["color"],
                "price": DEMO_PRODUCTS[2]["price"],
            }
        ],
        "orders": copy.deepcopy(DEMO_SAMPLE_ORDERS),
        "offers_store": _build_demo_offers_store(),
        "loyalty_store": {
            "configs": {
                "demo_dealer": {
                    "active": True,
                    "points_per_100_inr": 2,
                    "point_value_inr": 1.0,
                    "min_redeem_points": 50,
                    "max_redeem_percent": 25.0,
                    "referral_bonus_referrer": 100,
                    "referral_bonus_referee": 50,
                }
            },
            "accounts": {
                "demo_dealer::9000000001": {
                    "dealer_id": "demo_dealer",
                    "customer_id": "9000000001",
                    "points_balance": 250,
                    "lifetime_earned": 250,
                    "lifetime_redeemed": 0,
                    "referral_code": "TATHVA-DEMO99",
                    "referred_by": "",
                }
            },
            "transactions": [
                {
                    "tx_id": "DEMO-LTX-01",
                    "dealer_id": "demo_dealer",
                    "customer_id": "9000000001",
                    "tx_type": "welcome_demo_points",
                    "points": 250,
                    "order_id": "DEMO-ORD-101",
                    "note": "Sample demo loyalty balance for checkout redemption testing",
                    "created_at": date.today().isoformat(),
                }
            ],
        },
        "demo_consent": True,
        "reviews": [
            {
                "review_id": "DEMO-REV-01",
                "dealer_id": "demo_dealer",
                "customer_id": "9000000001",
                "reviewer_name": "[DEMO] Ananya Rao",
                "order_id": "DEMO-ORD-101",
                "product_id": "DEMO-001",
                "product_name": "[DEMO] Pochampally Ikat Silk Saree",
                "rating": 5,
                "fit_feedback": "Free Size / Comfortable",
                "title": "Authentic royal wine weave & zari pallu",
                "comment": "Sample verified buyer review showing star ratings, fit consensus, and admin reply.",
                "verified_purchase": True,
                "status": "approved",
                "admin_reply": "Thank you for celebrating handloom weaves with us! [DEMO]",
                "created_at": date.today().isoformat(),
            }
        ],
        "customers": copy.deepcopy(DEMO_SAMPLE_CUSTOMERS),
        "consultations": copy.deepcopy(DEMO_SAMPLE_CONSULTATIONS),
        "saved_address": {
            "customer_name": "[DEMO] Priya Heritage Shopper",
            "house_number": "Flat 402, Lotus Residency",
            "street": "Banjara Hills Road No. 12",
            "city": "Hyderabad",
            "state": "Telangana",
            "pincode": "500034",
            "formatted_address": "Banjara Hills Road No. 12, Hyderabad, Telangana 500034 (Demo Sample)",
        },
        "wardrobe": [
            {
                "id": "DEMO-WRD-1",
                "title": "Sample Royal Wine Saree",
                "clothing_type": "Saree",
                "colour": "Royal Wine",
                "ai_colours": ["Royal Wine", "Antique Gold"],
                "image_path": "data/demo_images/demo_saree_front.png",
            },
            {
                "id": "DEMO-WRD-2",
                "title": "Sample Peacock Teal Kurti",
                "clothing_type": "Kurti",
                "colour": "Peacock Teal",
                "ai_colours": ["Peacock Teal", "Antique Gold"],
                "image_path": "data/demo_images/demo_kurti_front.png",
            },
        ],
        "voice_chat": [],
        "voice_results": [],
        "store_page": "🏠 Home",
        "store_category": "All",
        "store_product_id": None,
        "viewport": "Desktop View",
    }

import io
import json
import os
import re
from dotenv import load_dotenv
from openai import OpenAI

from tools.product_tool import load_products, search_products, get_product_by_identifier
from tools.product_schema import DEFAULT_SIZE_CHART, NOT_SPECIFIED
from tools.studio_plus_tool import compare_general_fabrics, create_complete_look, FABRIC_REFERENCE_PROFILES
from tools.business_config import load_business_config
from tools.offers_tool import validate_and_price_order
from tools.order_tool import save_order, get_order_status, cancel_customer_order
from tools.companion_tool import (
    recommend_fresh_outfit_combinations,
    parse_voice_customization_request,
    save_customization_lab_request,
    get_drape_guide,
    build_product_passport,
    compare_catalogue_products,
)
from tools.customer_memory import (
    save_customer_preference,
    get_customer_memory,
    get_delivery_address,
)
from tools.cart_tool import (
    add_to_cart,
    view_cart,
    remove_from_cart,
    clear_cart,
)
from tools.wishlist_tool import (
    add_to_wishlist,
    view_wishlist,
    remove_from_wishlist,
    clear_wishlist,
)
from tools.favourites_tool import (
    add_to_favourites,
    view_favourites,
    remove_from_favourites,
    clear_favourites,
)
from tools.style_studio_tool import (
    get_wardrobe_items,
    recommend_catalogue_for_wardrobe,
    get_occasion_plans,
    generate_many_looks,
    generate_fabric_care_guide,
    get_consultations,
    find_smart_gifts,
    get_fit_profile,
)

load_dotenv()

GROQ_BASE_URL = "https://api.groq.com/openai/v1"
CHAT_MODEL = "openai/gpt-oss-120b"
WHISPER_MODEL = "whisper-large-v3"

VOICE_SYSTEM_PROMPT = """
You are TATHVA, a luxury Indian designer fashion AI assistant (Royal Indian Couture).
You understand English, Telugu (Telugu script & Romanized Telugu / Tenglish such as "Naaku green kurtis chupinchu", "3000 lopu dresses chupinchu"), and Hinglish (such as "Mujhe 3000 ke neeche pink anarkali dikhao", "Mera order status kya hai").

RULES:
1. Be warm, concise, accurate, and easy for first-time shoppers to understand.
2. Reply in the same language style the customer uses (English, or friendly Telugu/Tenglish with clear product names and ₹ prices).
3. Never invent products, prices, stock, or order confirmations. Only report items returned by tools.
4. Use `active_customer_id` from the runtime context whenever available instead of asking the customer to repeat their mobile number. Only ask for a valid 10-digit Indian mobile number if `active_customer_id` is empty.
5. For `search_products`:
   - If the customer mentions a price cap (e.g. "below 3000", "3000 lopu"), pass `max_price=3000`.
   - If the customer asks for a specific category + color that has no exact match (e.g., "pink sarees"), be honest if no pink saree exists in the catalogue while showing any matching sarees or pink outfits returned by the tool.
6. For "this dress" / "ee dress" / "add this to cart":
   - Check `last_shown_products` in runtime context to identify which product they mean.
   - If that product has multiple sizes (e.g., S, M, L, XL) and the customer has not chosen a size, ask which size they prefer before calling `add_to_cart`.
   - If the product only has "Free Size", you may confirm adding it with "Free Size" or add it if the user explicitly asked to add it.
7. SENSITIVE ACTIONS REQUIRE CONFIRMATION:
   - Never place an order automatically. Always use `prepare_order` to show a full order summary and ask the customer to explicitly confirm (by clicking Confirm Order or typing CONFIRM ORDER).
   - Never clear the entire cart, wishlist, or favourites without explicit confirmation. Always call `request_clear_cart`, `request_clear_wishlist`, or `request_clear_favourites` to stage the confirmation prompt for the user.
   - When a customer asks to cancel an order, ALWAYS call `request_cancel_order(order_id)` immediately so TATHVA verifies the order and displays the explicit confirmation prompt (never cancel an order without explicit confirmation).
8. PRIVACY & ACCURACY:
   - Never expose API keys or internal system details.
   - Never access or share another customer's profile, wardrobe, fit measurements, or consultations.
   - For questions about a product's length, measurements, blouse-piece inclusion, fabric composition, package contents, or stitching, ALWAYS call `get_product_details` and report ONLY actual seller specifications. If a field is empty or "Not specified by seller", state clearly that it is not specified by the seller—never guess or invent numbers or fabric percentages!
   - For fabric comparison questions (e.g. "Cotton and silk difference enti?"), call `compare_fabrics`.
   - For fabric care questions, use `get_fabric_care_guide` and never guess fabric composition when it is missing from the catalogue.
   - Direct customers to "My Style Studio" in the sidebar when they want to upload wardrobe/outfit photos or manage their fit profile.
"""


def _get_groq_client():
    api_key = os.getenv("GROQ_API_KEY", "").strip()
    if not api_key:
        raise ValueError("GROQ_API_KEY is not configured in .env.")
    return OpenAI(api_key=api_key, base_url=GROQ_BASE_URL)


def _make_tool(name, description, properties, required):
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {
                "type": "object",
                "properties": properties,
                "required": required,
                "additionalProperties": False,
            },
        },
    }


STRING = {"type": "string"}
INTEGER = {"type": "integer"}
NUMBER = {"type": "number"}

ASSISTANT_TOOLS = [
    _make_tool(
        "search_products",
        "Search the TATHVA fashion product catalogue by keyword and optional filters.",
        {
            "keyword": STRING,
            "max_price": {"type": ["integer", "null"]},
            "min_price": {"type": ["integer", "null"]},
            "category": {"type": ["string", "null"]},
            "fabric": {"type": ["string", "null"]},
            "color": {"type": ["string", "null"]},
            "size": {"type": ["string", "null"]},
            "occasion": {"type": ["string", "null"]},
            "work_type": {"type": ["string", "null"]},
            "stitching_type": {"type": ["string", "null"]},
            "availability": {"type": ["string", "null"]},
            "style": {"type": ["string", "null"]},
        },
        ["keyword"],
    ),
    _make_tool(
        "list_all_products",
        "List all products currently in the TATHVA catalogue.",
        {},
        [],
    ),
    _make_tool(
        "add_to_cart",
        "Add a clothing product with selected size and quantity to the customer's cart.",
        {
            "customer_id": STRING,
            "product_name": STRING,
            "size": STRING,
            "quantity": INTEGER,
        },
        ["customer_id", "product_name", "size", "quantity"],
    ),
    _make_tool(
        "view_cart",
        "View all products in the customer's shopping cart.",
        {"customer_id": STRING},
        ["customer_id"],
    ),
    _make_tool(
        "remove_from_cart",
        "Remove a specific product and size from the customer's cart.",
        {
            "customer_id": STRING,
            "product_name": STRING,
            "size": STRING,
        },
        ["customer_id", "product_name", "size"],
    ),
    _make_tool(
        "request_clear_cart",
        "Request explicit customer confirmation before clearing the entire cart.",
        {"customer_id": STRING},
        ["customer_id"],
    ),
    _make_tool(
        "add_to_wishlist",
        "Add a product to the customer's wishlist.",
        {"customer_id": STRING, "product_name": STRING},
        ["customer_id", "product_name"],
    ),
    _make_tool(
        "view_wishlist",
        "View the customer's wishlist.",
        {"customer_id": STRING},
        ["customer_id"],
    ),
    _make_tool(
        "remove_from_wishlist",
        "Remove a product from the customer's wishlist.",
        {"customer_id": STRING, "product_name": STRING},
        ["customer_id", "product_name"],
    ),
    _make_tool(
        "request_clear_wishlist",
        "Request explicit customer confirmation before clearing the entire wishlist.",
        {"customer_id": STRING},
        ["customer_id"],
    ),
    _make_tool(
        "add_to_favourites",
        "Add a product to the customer's favourites.",
        {"customer_id": STRING, "product_name": STRING},
        ["customer_id", "product_name"],
    ),
    _make_tool(
        "view_favourites",
        "View the customer's favourite products.",
        {"customer_id": STRING},
        ["customer_id"],
    ),
    _make_tool(
        "remove_from_favourites",
        "Remove a product from the customer's favourites.",
        {"customer_id": STRING, "product_name": STRING},
        ["customer_id", "product_name"],
    ),
    _make_tool(
        "request_clear_favourites",
        "Request explicit customer confirmation before clearing all favourites.",
        {"customer_id": STRING},
        ["customer_id"],
    ),
    _make_tool(
        "save_customer_preference",
        "Save a customer's fashion preference (e.g. preferred_colour, preferred_size).",
        {"customer_id": STRING, "preference": STRING, "value": STRING},
        ["customer_id", "preference", "value"],
    ),
    _make_tool(
        "get_customer_memory",
        "Retrieve saved preferences and saved delivery address for a customer.",
        {"customer_id": STRING},
        ["customer_id"],
    ),
    _make_tool(
        "prepare_order",
        "Prepare an order summary (with optional coupon code) for explicit customer confirmation. Does NOT place the order.",
        {
            "customer_name": STRING,
            "phone": STRING,
            "house_number": STRING,
            "street": STRING,
            "city": STRING,
            "state": STRING,
            "pincode": STRING,
            "product_name": STRING,
            "size": STRING,
            "quantity": INTEGER,
            "coupon_code": {"type": ["string", "null"]},
            "payment_method": {"type": ["string", "null"]},
        },
        [
            "customer_name",
            "phone",
            "house_number",
            "street",
            "city",
            "state",
            "pincode",
            "product_name",
            "size",
            "quantity",
        ],
    ),
    _make_tool(
        "recommend_for_wardrobe",
        "Recommend actual catalogue products that match the active customer's saved Digital Wardrobe.",
        {"language": STRING},
        [],
    ),
    _make_tool(
        "get_my_occasion_plans",
        "View the active customer's saved Occasion Countdown plans.",
        {},
        [],
    ),
    _make_tool(
        "get_one_dress_many_looks",
        "Generate multiple occasion styling looks for a specific catalogue product.",
        {"product_name": STRING, "language": STRING},
        ["product_name"],
    ),
    _make_tool(
        "get_fabric_care_guide",
        "Get washing, drying, ironing and storage care instructions using actual catalogue fabric metadata.",
        {"product_name": STRING, "language": STRING},
        ["product_name"],
    ),
    _make_tool(
        "find_smart_gifts",
        "Find real catalogue gift recommendations for an occasion and ₹ budget.",
        {
            "occasion": STRING,
            "budget": NUMBER,
            "recipient_preference": STRING,
            "language": STRING,
        },
        ["occasion", "budget"],
    ),
    _make_tool(
        "get_my_fit_profile",
        "Retrieve only the active signed-in customer's saved clothing sizes and measurements.",
        {},
        [],
    ),
    _make_tool(
        "get_my_consultations",
        "Retrieve only the active signed-in customer's designer consultation requests and statuses.",
        {},
        [],
    ),
    _make_tool(
        "get_product_details",
        "Get complete seller specifications (fabric, measurements, blouse-piece inclusion, design, package contents, care, verification) for a catalogue product.",
        {"product_name": STRING},
        ["product_name"],
    ),
    _make_tool(
        "show_size_chart",
        "Get the TATHVA standard size chart in inches and centimetres (plus product-specific size chart if available).",
        {"product_name": {"type": ["string", "null"]}},
        [],
    ),
    _make_tool(
        "compare_fabrics",
        "Compare two Indian textile types (e.g. Cotton vs Silk, Georgette vs Chiffon).",
        {"fabric_a": STRING, "fabric_b": STRING},
        ["fabric_a", "fabric_b"],
    ),
    _make_tool(
        "suggest_matching_blouse",
        "Suggest matching blouse colours, necklines, fabrics, and accessories for a saree or outfit in the catalogue.",
        {"product_name": STRING, "language": STRING},
        ["product_name"],
    ),
    _make_tool(
        "get_my_orders",
        "Track orders and check payment/dispatch status for the active signed-in customer.",
        {"order_id": {"type": ["string", "null"]}},
        [],
    ),
    _make_tool(
        "request_cancel_order",
        "Request explicit customer confirmation before cancelling an un-dispatched order.",
        {"order_id": STRING},
        ["order_id"],
    ),
    _make_tool(
        "compare_catalogue_products",
        "Compare two or more actual catalogue products side-by-side (Smart Decision Assistant).",
        {"product_names": {"type": "array", "items": STRING}, "language": STRING},
        ["product_names"],
    ),
    _make_tool(
        "recommend_outfit_repeat",
        "Recommend fresh non-repetitive catalogue combinations for the customer's owned wardrobe/purchases.",
        {"include_purchases": {"type": "boolean"}, "language": STRING},
        [],
    ),
    _make_tool(
        "create_custom_design_from_voice",
        "Convert a customer's custom blouse/outfit request into structured specs and save for seller review (NOT accepted until seller confirms).",
        {"request_text": STRING, "size": STRING, "language": STRING},
        ["request_text"],
    ),
    _make_tool(
        "get_saree_drape_guide",
        "Provide step-by-step saree draping tutorial in English or Telugu.",
        {"style_name": STRING, "language": STRING},
        ["style_name"],
    ),
    _make_tool(
        "get_product_passport",
        "Get seller-verified Fashion Product Passport info (fabric, stitching, care, origin, authenticity) for a product.",
        {"product_name": STRING},
        ["product_name"],
    ),
]


def transcribe_audio(audio_bytes, filename="voice.wav", language_mode="auto"):
    """
    Transcribe voice audio using Groq Whisper (supports English and Telugu).
    language_mode: 'auto', 'en', or 'te'
    """
    if not audio_bytes or len(audio_bytes) < 512:
        return {
            "success": False,
            "error": "No speech detected in the recording. Please speak clearly and try again.",
        }

    try:
        client = _get_groq_client()
    except ValueError as exc:
        return {"success": False, "error": str(exc)}

    audio_file = io.BytesIO(audio_bytes)
    audio_file.name = filename or "voice.wav"

    kwargs = {
        "model": WHISPER_MODEL,
        "file": audio_file,
        "response_format": "verbose_json",
        "prompt": (
            "TATHVA Royal Indian Couture. Shopping voice commands in English and Telugu: "
            "Show me pink sarees. Naaku green kurtis chupinchu. Add this dress to my cart. "
            "Show my wishlist. Find dresses below 3000. Show my cart. "
            "నాకు గ్రీన్ కుర్తీలు చూపించు. నా కార్ట్ చూపించు."
        ),
    }

    if language_mode in ("en", "te", "hi"):
        kwargs["language"] = language_mode

    try:
        transcription = client.audio.transcriptions.create(**kwargs)
        text = getattr(transcription, "text", "") or ""
        detected_lang = getattr(transcription, "language", language_mode)
        text = text.strip()
        if not text:
            return {
                "success": False,
                "error": "Could not hear clear speech. Please try speaking again or type your message.",
            }
        return {
            "success": True,
            "text": text,
            "language": detected_lang,
        }
    except Exception as exc:
        return {
            "success": False,
            "error": f"Voice transcription failed: {exc}",
        }


def _invalid_mobile_result():
    return {
        "success": False,
        "message": "Please enter and verify a valid 10-digit Indian mobile number first.",
    }


def _is_valid_mobile(cid):
    return bool(isinstance(cid, str) and re.fullmatch(r"[6-9]\d{9}", cid.strip()))


def execute_pending_confirmation(pending_action):
    """Execute a previously staged sensitive action after explicit user confirmation."""
    if not isinstance(pending_action, dict):
        return {"success": False, "message": "No pending action to confirm."}

    action_type = pending_action.get("type")
    payload = pending_action.get("payload", {})

    if action_type == "place_order":
        result = save_order(**payload, customer_confirmed=True)
        if isinstance(result, dict) and result.get("order_id"):
            return {
                "success": True,
                "message": f"Order {result['order_id']} confirmed and placed!",
                "order": result,
            }
        err = result.get("error", "Could not place order.") if isinstance(result, dict) else "Order error."
        return {"success": False, "message": err}

    if action_type == "clear_cart":
        return clear_cart(payload.get("customer_id", ""))

    if action_type == "clear_wishlist":
        return clear_wishlist(payload.get("customer_id", ""))

    if action_type == "clear_favourites":
        return clear_favourites(payload.get("customer_id", ""))

    if action_type == "cancel_order":
        return cancel_customer_order(
            payload.get("customer_id", ""),
            payload.get("order_id", ""),
            customer_confirmed=True,
        )

    return {"success": False, "message": f"Unknown pending action: {action_type}"}


def run_assistant_turn(
    conversation_history,
    user_input,
    customer_id="",
    last_products=None,
):
    """
    Run one conversational turn with Groq + existing TATHVA tools.
    Returns:
      {
        "success": bool,
        "reply": str,
        "history": list,
        "products": list,          # products surfaced in this turn
        "pending_action": dict|None
      }
    """
    if not isinstance(user_input, str) or not user_input.strip():
        return {
            "success": False,
            "reply": "Please type or speak a request.",
            "history": list(conversation_history or []),
            "products": [],
            "pending_action": None,
        }

    try:
        client = _get_groq_client()
    except ValueError as exc:
        return {
            "success": False,
            "reply": str(exc),
            "history": list(conversation_history or []),
            "products": [],
            "pending_action": None,
        }

    history = list(conversation_history or [])
    if not history:
        history.append({"role": "system", "content": VOICE_SYSTEM_PROMPT})

    saved_addr = get_delivery_address(customer_id) if customer_id else {}
    context_note = {
        "active_customer_id": customer_id or None,
        "saved_delivery_address": saved_addr or None,
        "last_shown_products": [
            {
                "name": p.get("name"),
                "category": p.get("category"),
                "color": p.get("color", p.get("colour")),
                "price": p.get("price"),
                "sizes": p.get("sizes"),
                "stock": p.get("stock"),
            }
            for p in (last_products or [])
        ],
    }

    user_message = (
        f"[Context: {json.dumps(context_note, ensure_ascii=False)}]\n"
        f"Customer message: {user_input.strip()}"
    )
    history.append({"role": "user", "content": user_message})

    surfaced_products = []
    pending_action = None

    for _ in range(8):
        try:
            response = client.chat.completions.create(
                model=CHAT_MODEL,
                messages=history,
                tools=ASSISTANT_TOOLS,
                tool_choice="auto",
                temperature=0.3,
            )
        except Exception as exc:
            return {
                "success": False,
                "reply": f"AI service error: {exc}",
                "history": history,
                "products": surfaced_products,
                "pending_action": pending_action,
            }

        assistant_msg = response.choices[0].message
        history.append(assistant_msg.model_dump(exclude_none=True))

        if not assistant_msg.tool_calls:
            return {
                "success": True,
                "reply": assistant_msg.content or "How can I assist you today?",
                "history": history,
                "products": surfaced_products,
                "pending_action": pending_action,
            }

        for tool_call in assistant_msg.tool_calls:
            tname = tool_call.function.name
            try:
                args = json.loads(tool_call.function.arguments or "{}")
            except ValueError:
                args = {}

            active_cid = (customer_id or "").strip()
            requested_cid = (args.get("customer_id") or "").strip()
            if active_cid and requested_cid and requested_cid != active_cid:
                cid = "__UNAUTHORIZED_CROSS_CUSTOMER__"
            else:
                cid = active_cid or requested_cid

            try:
                if cid == "__UNAUTHORIZED_CROSS_CUSTOMER__":
                    result = {"success": False, "message": "Access denied: cannot view or modify another customer's profile."}
                elif tname == "search_products":
                    found = search_products(
                        args.get("keyword", ""),
                        max_price=args.get("max_price"),
                        min_price=args.get("min_price"),
                        category=args.get("category"),
                        fabric=args.get("fabric"),
                        color=args.get("color"),
                        size=args.get("size"),
                        occasion=args.get("occasion"),
                        work_type=args.get("work_type"),
                        stitching_type=args.get("stitching_type"),
                        availability=args.get("availability"),
                        style=args.get("style"),
                    )
                    surfaced_products = found
                    result = {"count": len(found), "products": found}

                elif tname == "list_all_products":
                    found = load_products()
                    surfaced_products = found
                    result = {"count": len(found), "products": found}

                elif tname == "add_to_cart":
                    if not _is_valid_mobile(cid):
                        result = _invalid_mobile_result()
                    else:
                        result = add_to_cart(
                            cid,
                            args.get("product_name", ""),
                            args.get("size", ""),
                            int(args.get("quantity", 1)),
                        )

                elif tname == "view_cart":
                    if not _is_valid_mobile(cid):
                        result = _invalid_mobile_result()
                    else:
                        result = view_cart(cid)

                elif tname == "remove_from_cart":
                    if not _is_valid_mobile(cid):
                        result = _invalid_mobile_result()
                    else:
                        result = remove_from_cart(
                            cid,
                            args.get("product_name", ""),
                            args.get("size", ""),
                        )

                elif tname == "request_clear_cart":
                    if not _is_valid_mobile(cid):
                        result = _invalid_mobile_result()
                    else:
                        pending_action = {
                            "type": "clear_cart",
                            "label": "Clear Entire Shopping Cart",
                            "summary": f"Remove all items from cart for {cid}.",
                            "payload": {"customer_id": cid},
                        }
                        result = {
                            "requires_confirmation": True,
                            "message": "Confirmation requested to clear the shopping cart.",
                        }

                elif tname == "add_to_wishlist":
                    if not _is_valid_mobile(cid):
                        result = _invalid_mobile_result()
                    else:
                        result = add_to_wishlist(cid, args.get("product_name", ""))

                elif tname == "view_wishlist":
                    if not _is_valid_mobile(cid):
                        result = _invalid_mobile_result()
                    else:
                        result = view_wishlist(cid)

                elif tname == "remove_from_wishlist":
                    if not _is_valid_mobile(cid):
                        result = _invalid_mobile_result()
                    else:
                        result = remove_from_wishlist(cid, args.get("product_name", ""))

                elif tname == "request_clear_wishlist":
                    if not _is_valid_mobile(cid):
                        result = _invalid_mobile_result()
                    else:
                        pending_action = {
                            "type": "clear_wishlist",
                            "label": "Clear Entire Wishlist",
                            "summary": f"Remove all items from wishlist for {cid}.",
                            "payload": {"customer_id": cid},
                        }
                        result = {
                            "requires_confirmation": True,
                            "message": "Confirmation requested to clear the wishlist.",
                        }

                elif tname == "add_to_favourites":
                    if not _is_valid_mobile(cid):
                        result = _invalid_mobile_result()
                    else:
                        result = add_to_favourites(cid, args.get("product_name", ""))

                elif tname == "view_favourites":
                    if not _is_valid_mobile(cid):
                        result = _invalid_mobile_result()
                    else:
                        result = view_favourites(cid)

                elif tname == "remove_from_favourites":
                    if not _is_valid_mobile(cid):
                        result = _invalid_mobile_result()
                    else:
                        result = remove_from_favourites(cid, args.get("product_name", ""))

                elif tname == "request_clear_favourites":
                    if not _is_valid_mobile(cid):
                        result = _invalid_mobile_result()
                    else:
                        pending_action = {
                            "type": "clear_favourites",
                            "label": "Clear All Favourites",
                            "summary": f"Remove all favourite items for {cid}.",
                            "payload": {"customer_id": cid},
                        }
                        result = {
                            "requires_confirmation": True,
                            "message": "Confirmation requested to clear favourites.",
                        }

                elif tname == "save_customer_preference":
                    if not _is_valid_mobile(cid):
                        result = _invalid_mobile_result()
                    else:
                        result = save_customer_preference(
                            cid,
                            args.get("preference", ""),
                            args.get("value", ""),
                        )

                elif tname == "get_customer_memory":
                    if not _is_valid_mobile(cid):
                        result = _invalid_mobile_result()
                    else:
                        result = get_customer_memory(cid)

                elif tname == "recommend_for_wardrobe":
                    if not re.fullmatch(r"[6-9]\d{9}", cid):
                        result = {"success": False, "message": "Please enter your 10-digit mobile number first."}
                    else:
                        rec = recommend_catalogue_for_wardrobe(cid, language=args.get("language", "English"))
                        if rec.get("recommended_products"):
                            surfaced_products = rec["recommended_products"]
                        result = rec

                elif tname == "get_my_occasion_plans":
                    if not re.fullmatch(r"[6-9]\d{9}", cid):
                        result = {"success": False, "message": "Please enter your 10-digit mobile number first."}
                    else:
                        result = {"plans": get_occasion_plans(cid)}

                elif tname == "get_one_dress_many_looks":
                    result = generate_many_looks(
                        args.get("product_name", ""),
                        language=args.get("language", "English"),
                    )

                elif tname == "get_fabric_care_guide":
                    result = generate_fabric_care_guide(
                        args.get("product_name", ""),
                        language=args.get("language", "English"),
                    )

                elif tname == "find_smart_gifts":
                    gift_res = find_smart_gifts(
                        args.get("occasion", "Special Occasion"),
                        args.get("budget", 0),
                        recipient_preference=args.get("recipient_preference", ""),
                        language=args.get("language", "English"),
                    )
                    if gift_res.get("eligible_products"):
                        surfaced_products = gift_res["eligible_products"]
                    result = gift_res

                elif tname == "get_my_fit_profile":
                    if not re.fullmatch(r"[6-9]\d{9}", cid):
                        result = {"success": False, "message": "Please enter your 10-digit mobile number first."}
                    else:
                        result = {"fit_profile": get_fit_profile(cid)}

                elif tname == "get_my_consultations":
                    if not re.fullmatch(r"[6-9]\d{9}", cid):
                        result = {"success": False, "message": "Please enter your 10-digit mobile number first."}
                    else:
                        result = {"consultations": get_consultations(cid)}

                elif tname == "get_product_details":
                    prod = get_product_by_identifier(args.get("product_name", ""))
                    if not prod:
                        result = {"success": False, "message": "Product not found in catalogue."}
                    else:
                        surfaced_products = [prod]
                        result = {
                            "success": True,
                            "note": f"Report empty fields honestly as '{NOT_SPECIFIED}'.",
                            "product": prod,
                        }

                elif tname == "show_size_chart":
                    pname = args.get("product_name")
                    prod = get_product_by_identifier(pname) if pname else None
                    custom_chart = (prod.get("measurements") or {}).get("size_chart") if prod else None
                    result = {
                        "success": True,
                        "product": prod.get("name") if prod else "TATHVA Standard Size Chart",
                        "size_chart": custom_chart or DEFAULT_SIZE_CHART,
                    }

                elif tname == "compare_fabrics":
                    fa = args.get("fabric_a", "").strip().title()
                    fb = args.get("fabric_b", "").strip().title()
                    if fa in FABRIC_REFERENCE_PROFILES and fb in FABRIC_REFERENCE_PROFILES:
                        result = compare_general_fabrics(fa, fb)
                    else:
                        result = {
                            "success": True,
                            "available_reference_fabrics": list(FABRIC_REFERENCE_PROFILES.keys()),
                            "profiles": {
                                k: v for k, v in FABRIC_REFERENCE_PROFILES.items()
                                if k.lower() in (fa.lower(), fb.lower())
                            },
                        }

                elif tname == "suggest_matching_blouse":
                    result = create_complete_look(
                        product_name=args.get("product_name", ""),
                        occasion="Wedding / Festive",
                        language=args.get("language", "English"),
                    )

                elif tname == "get_my_orders":
                    if not re.fullmatch(r"[6-9]\d{9}", cid):
                        result = {"success": False, "message": "Please enter your 10-digit mobile number first."}
                    else:
                        result = get_order_status(cid, order_id=args.get("order_id") or "")

                elif tname == "request_cancel_order":
                    if not re.fullmatch(r"[6-9]\d{9}", cid):
                        result = {"success": False, "message": "Please enter your 10-digit mobile number first."}
                    else:
                        oid = (args.get("order_id") or "").strip().upper()
                        chk = get_order_status(cid, order_id=oid)
                        if not chk.get("success") or not chk.get("orders"):
                            result = {"success": False, "message": chk.get("message", f"Order {oid} not found.")}
                        else:
                            pending_action = {
                                "type": "cancel_order",
                                "label": f"Cancel Order {oid}",
                                "summary": f"Cancel order {oid} ({chk['orders'][0].get('product_name', '')}) for customer {cid} and restore item stock.",
                                "payload": {"customer_id": cid, "order_id": oid},
                            }
                            result = {
                                "requires_confirmation": True,
                                "message": f"Order {oid} found. Explicit confirmation prompt staged for the customer.",
                            }

                elif tname == "compare_catalogue_products":
                    comp = compare_catalogue_products(
                        args.get("product_names", []),
                        language=args.get("language", "English"),
                    )
                    if comp.get("products"):
                        surfaced_products = comp["products"]
                    result = comp

                elif tname == "recommend_outfit_repeat":
                    if not re.fullmatch(r"[6-9]\d{9}", cid):
                        result = {"success": False, "message": "Please enter your 10-digit mobile number first."}
                    else:
                        rep = recommend_fresh_outfit_combinations(
                            cid,
                            include_purchases=bool(args.get("include_purchases", False)),
                            language=args.get("language", "English"),
                        )
                        if rep.get("recommended_products"):
                            surfaced_products = rep["recommended_products"]
                        result = rep

                elif tname == "create_custom_design_from_voice":
                    if not re.fullmatch(r"[6-9]\d{9}", cid):
                        result = {"success": False, "message": "Please enter your 10-digit mobile number first."}
                    else:
                        parsed = parse_voice_customization_request(
                            args.get("request_text", ""),
                            language=args.get("language", "English"),
                        )
                        if not parsed.get("success"):
                            result = parsed
                        else:
                            result = save_customization_lab_request(
                                cid,
                                parsed["spec"],
                                size=args.get("size", "Custom Measurements"),
                            )

                elif tname == "get_saree_drape_guide":
                    result = get_drape_guide(
                        args.get("style_name", "Classic Nivi Drape"),
                        language=args.get("language", "English"),
                    )

                elif tname == "get_product_passport":
                    pp = build_product_passport(args.get("product_name", ""))
                    result = pp.get("passport") if pp.get("success") else pp

                elif tname == "prepare_order":
                    required = [
                        "customer_name",
                        "phone",
                        "house_number",
                        "street",
                        "city",
                        "state",
                        "pincode",
                        "product_name",
                        "size",
                        "quantity",
                    ]
                    if active_cid and not str(args.get("phone") or "").strip():
                        args["phone"] = active_cid
                    missing = [f for f in required if args.get(f) in ("", None)]
                    order_phone = str(args.get("phone") or "").strip()
                    if missing:
                        result = {
                            "success": False,
                            "message": "Missing order details: " + ", ".join(missing),
                        }
                    elif active_cid and order_phone != active_cid:
                        result = {
                            "success": False,
                            "message": "Access denied: cannot place an order under a different customer mobile number.",
                        }
                    elif not _is_valid_mobile(order_phone):
                        result = _invalid_mobile_result()
                    else:
                        prod = get_product_by_identifier(args.get("product_name", ""))
                        if not prod:
                            result = {"success": False, "message": "Product not found in the catalogue."}
                        else:
                            qty = int(args.get("quantity", 1) or 1)
                            if qty < 1 or qty > int(prod.get("stock", 0) or 0):
                                result = {"success": False, "message": f"Only {prod.get('stock', 0)} item(s) available in stock."}
                            else:
                                biz_cfg = load_business_config()
                                cpn_code = str(args.get("coupon_code") or "").strip().upper()
                                pm = str(args.get("payment_method") or "COD").strip().upper()
                                if pm not in ("COD", "UPI"):
                                    pm = "COD"
                                pricing = validate_and_price_order(
                                    prod,
                                    qty,
                                    customer_id=order_phone,
                                    coupon_code=cpn_code,
                                    dealer_id=biz_cfg.get("dealer_id"),
                                    business_config=biz_cfg,
                                )
                                if not pricing.get("success"):
                                    result = {"success": False, "message": pricing.get("error", "Coupon or pricing validation failed.")}
                                else:
                                    order_payload = {f: args[f] for f in required}
                                    order_payload["coupon_code"] = pricing.get("applied_coupon_code", "")
                                    order_payload["payment_method"] = pm
                                    disc_note = (
                                        f" | Coupon {pricing['applied_coupon_code']}: -₹{pricing['discount_amount']:,.2f}"
                                        if pricing.get("discount_amount", 0) > 0
                                        else ""
                                    )
                                    pending_action = {
                                        "type": "place_order",
                                        "label": "Confirm & Place Order",
                                        "summary": (
                                            f"{order_payload['product_name']} (Size {order_payload['size']}, "
                                            f"Qty {order_payload['quantity']}){disc_note} | Total ₹{pricing['final_total']:,.2f} ({pm}) → "
                                            f"{order_payload['customer_name']}, {order_payload['house_number']}, "
                                            f"{order_payload['street']}, {order_payload['city']}, "
                                            f"{order_payload['state']} - {order_payload['pincode']}"
                                        ),
                                        "payload": order_payload,
                                    }
                                    result = {
                                        "requires_confirmation": True,
                                        "message": "Order summary prepared with verified pricing. Ask the customer for explicit confirmation before placing.",
                                        "order_summary": order_payload,
                                        "pricing": {
                                            "subtotal": pricing["subtotal"],
                                            "discount_amount": pricing["discount_amount"],
                                            "applied_coupon_code": pricing["applied_coupon_code"],
                                            "delivery_charge": pricing["delivery_charge"],
                                            "final_total": pricing["final_total"],
                                        },
                                    }

                else:
                    result = {"success": False, "message": f"Unknown tool: {tname}"}

            except Exception as exc:
                result = {"success": False, "message": f"Tool execution error: {exc}"}

            history.append(
                {
                    "role": "tool",
                    "tool_call_id": tool_call.id,
                    "content": json.dumps(result, ensure_ascii=False, default=str),
                }
            )

    return {
        "success": False,
        "reply": "I could not complete that request right now. Please try again.",
        "history": history,
        "products": surfaced_products,
        "pending_action": pending_action,
    }

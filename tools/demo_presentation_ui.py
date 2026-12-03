from pathlib import Path
import os

import streamlit as st

from tools.companion_tool import (
    DRAPE_STYLES,
    compare_catalogue_products,
    get_drape_guide,
)
from tools.demo_data import build_fresh_demo_state
from tools.offers_tool import format_rule_summary
from tools.product_detail_ui import render_product_detail_page
from tools.product_tool import get_similar_products_in_list, search_products_in_list
from tools.qr_tool import generate_qr_png_bytes
from tools.studio_plus_tool import (
    FABRIC_REFERENCE_PROFILES,
    compare_general_fabrics,
    generate_blouse_design_spec,
    scan_colour_harmony,
)
from tools.studio_plus_ui import _blouse_svg_preview
from tools.style_studio_tool import (
    BASE_DIR,
    _match_catalogue_by_colours,
    analyze_outfit_image,
    find_smart_gifts,
    generate_many_looks,
    validate_image_upload,
)
from tools.ui_components import render_live_speech_button, render_voice_speaker
from tools.voice_agent import transcribe_audio


def _money(val):
    try:
        return f"₹{float(val):,.2f}"
    except (TypeError, ValueError):
        return "₹0.00"


def _demo_swatch(colour):
    hex_map = {
        "royal wine": "#6D1748",
        "vibrant pink": "#E94E91",
        "peacock teal": "#087E78",
        "antique gold": "#D6A63C",
        "royal blue": "#1E3A8A",
    }
    hx = hex_map.get((colour or "").strip().lower(), "#D6A63C")
    return (
        f'<span style="display:inline-block;width:11px;height:11px;border-radius:50%;'
        f'background:{hx};border:1px solid #111;margin-right:6px;vertical-align:middle;"></span>'
    )


def _demo_add_cart(ds, pname, size="Free Size", qty=1):
    prod = next((p for p in ds["products"] if p["name"] == pname), None)
    if not prod:
        return {"success": False, "message": "Demo product not found."}
    price = float(prod.get("price", 0))
    for item in ds["cart"]:
        if item["product_name"] == pname and item["size"] == size:
            item["quantity"] += int(qty)
            item["subtotal"] = round(item["quantity"] * price, 2)
            return {"success": True, "message": f"[DEMO] Updated {pname} ({size}) in Demo Cart."}
    ds["cart"].append(
        {
            "product_name": pname,
            "size": size,
            "quantity": int(qty),
            "unit_price": price,
            "subtotal": round(int(qty) * price, 2),
        }
    )
    return {"success": True, "message": f"[DEMO] Added {pname} ({size}) to Demo Cart."}


def _demo_add_wish(ds, pname):
    prod = next((p for p in ds["products"] if p["name"] == pname), None)
    if not prod:
        return {"success": False, "message": "Demo product not found."}
    if any(i["product_name"] == pname for i in ds["wishlist"]):
        return {"success": True, "message": f"[DEMO] {pname} is already in Demo Wishlist."}
    ds["wishlist"].append(
        {
            "product_name": pname,
            "category": prod.get("category", "Fashion"),
            "colour": prod.get("color", "Classic"),
            "price": prod.get("price", 0),
        }
    )
    return {"success": True, "message": f"[DEMO] Saved {pname} to Demo Wishlist."}


def _demo_add_fav(ds, pname):
    prod = next((p for p in ds["products"] if p["name"] == pname), None)
    if not prod:
        return {"success": False, "message": "Demo product not found."}
    if any(i["product_name"] == pname for i in ds["favourites"]):
        return {"success": True, "message": f"[DEMO] {pname} is already in Demo Favourites."}
    ds["favourites"].append(
        {
            "product_name": pname,
            "category": prod.get("category", "Fashion"),
            "colour": prod.get("color", "Classic"),
            "price": prod.get("price", 0),
        }
    )
    return {"success": True, "message": f"[DEMO] Added {pname} to Demo Favourites."}


def _show_demo_msg(res, fallback):
    if isinstance(res, dict) and not res.get("success", True):
        st.error(res.get("message", res.get("error", "Action failed.")))
        return False
    msg = res.get("message", fallback) if isinstance(res, dict) else fallback
    st.success(msg)
    return True


# ============================================================
# SECTION 2: LIVE AI SHOPPING DEMO (ENGLISH, TELUGU, HINGLISH)
# ============================================================
def render_demo_ai_assistant(ds, in_storefront=False, on_open_product_fn=None):
    st.markdown(
        '<div class="section-title">🎙️ AI Shopping Assistant <span class="demo-badge">DEMO MODE · SAMPLE CATALOGUE</span></div>',
        unsafe_allow_html=True,
    )
    has_groq = bool(os.getenv("GROQ_API_KEY", "").strip())
    st.info(
        "**Voice & Multilingual Text Fallback Status:** "
        + (
            "`GROQ_API_KEY` detected in server `.env`. Voice transcription (Whisper) and AI recommendations are supported when online; text fallback is always active."
            if has_groq
            else "Live browser microphone permissions depend on HTTPS/browser security, and external voice/LLM API keys are optional. "
            "TATHVA's built-in **English, తెలుగు (Telugu), Tenglish, and Hinglish search engine** works right here with zero API failure!"
        )
    )

    def _run_demo_query(q_text, source="Text"):
        cleaned = (q_text or "").strip()
        if not cleaned:
            return
        ds["voice_chat"].append({"role": "user", "content": cleaned, "source": source})
        low = cleaned.lower()

        if "compare" in low:
            sample_names = [p["name"] for p in ds["products"][:2]]
            cmp_res = compare_catalogue_products(sample_names, language="English", products=ds["products"])
            reply = cmp_res.get("summary", "Side-by-side comparison ready.")
            matched = ds["products"][:2]
        elif "order" in low:
            latest = ds["orders"][0] if ds["orders"] else None
            reply = (
                f"[DEMO] Latest sample order **{latest['order_id']}** ({latest['product_name']}) is currently "
                f"**{latest['status']}** — Payment: **{latest['payment_status']}**."
                if latest
                else "[DEMO] No demo orders yet."
            )
            matched = []
        else:
            matched = search_products_in_list(ds["products"], keyword=cleaned)
            if not matched and any(w in low for w in ("dress", "saree", "kurti", "lehenga", "bridal", "wedding", "pink", "teal", "gold", "wine")):
                matched = ds["products"]
            if matched:
                if any(w in low for w in ("naaku", "chupinchu", "lopu", "pattu", "cheera", "తెలుగు")):
                    reply = f"మీ అభ్యర్థనకు తగ్గట్టు **{len(matched)}** [DEMO] కలెక్షన్ పీస్‌లు దొరికాయి (Telugu / Tenglish Intent Matched):"
                elif any(w in low for w in ("mujhe", "dikhao", "ke neeche", "kam", "chahiye")):
                    reply = f"आपकी पसंद के अनुसार **{len(matched)}** [DEMO] डिज़ाइनर पीस मिले हैं (Hinglish Intent Matched):"
                else:
                    reply = f"Found **{len(matched)}** matching [DEMO] designer piece(s) from the sample boutique catalogue:"
            else:
                reply = (
                    "No exact match found for that filter in our 4-item DEMO boutique. "
                    "Try keywords like **pink**, **teal**, **saree under 7000**, **Naaku 3000 lopu pink dresses chupinchu**, or **Mujhe kurti dikhao**."
                )

        ds["voice_results"] = matched
        ds["voice_chat"].append({"role": "assistant", "content": reply, "products": matched})

    # Voice Hardware / Fallback Controls
    with st.container(border=True):
        st.subheader("🎤 Live Voice & Multilingual Controls")
        vc1, vc2 = st.columns(2)
        with vc1:
            mute_tts = st.checkbox("🔇 Mute Spoken Replies", value=False, key="demo_ai_mute")
        with vc2:
            auto_tts = st.checkbox("🔊 Auto-Speak Replies", value=False, key="demo_ai_autospeak")

        v_left, v_right = st.columns(2)
        with v_left:
            st.markdown("**Browser Microphone (Web Speech API)**")
            speech_res = render_live_speech_button(key="demo_sales_live_mic")
            if speech_res and getattr(speech_res, "speech", None):
                payload = speech_res.speech
                spoken = (payload.get("text") or "").strip()
                ts = payload.get("ts")
                if spoken and ts and ts != st.session_state.get("demo_last_speech_ts"):
                    st.session_state["demo_last_speech_ts"] = ts
                    _run_demo_query(spoken, source="Live Mic")
                    st.rerun()
            st.caption("If browser blocks mic access on localhost/embedded panes, use the quick prompts or text input below.")

        with v_right:
            st.markdown("**Audio Recorder (Groq Whisper Fallback-Safe)**")
            rec = st.audio_input("Record voice sample (optional)", key="demo_sales_audio_rec")
            if rec is not None:
                raw_b = rec.getvalue()
                sig = (len(raw_b), hash(raw_b[:1024]))
                if sig != st.session_state.get("demo_last_audio_sig"):
                    st.session_state["demo_last_audio_sig"] = sig
                    tr = transcribe_audio(raw_b, filename=getattr(rec, "name", "voice.wav"), language_mode="auto")
                    if tr.get("success"):
                        st.success(f"Transcribed: {tr['text']}")
                        _run_demo_query(tr["text"], source="Audio")
                        st.rerun()
                    else:
                        st.warning(f"Audio transcription unavailable ({tr.get('error', 'API/Network fallback')}). Please use text/quick commands below.")

    st.markdown("**Try Interactive Telugu, Tenglish, Hinglish & English Queries:**")
    sample_prompts = [
        "Naaku 3000 lopu pink dresses chupinchu",
        "పట్టు చీరలు 7000 లోపు చూపించు",
        "Mujhe peacock teal kurti dikhao",
        "Show me wedding bridal lehenga",
        "Compare Pochampally Saree and Pink Anarkali",
        "Where is my demo order?",
    ]
    pcols = st.columns(3)
    for i, sp in enumerate(sample_prompts):
        with pcols[i % 3]:
            if st.button(f"💬 {sp}", key=f"demo_ai_ex_{i}", use_container_width=True):
                _run_demo_query(sp, source="Quick Demo Prompt")
                st.rerun()

    # Interactive Query Bar
    with st.form("demo_ai_text_form"):
        q_in, q_btn = st.columns([4, 1])
        with q_in:
            typed_q = st.text_input(
                "Ask in English, Telugu (తెలుగు), Tenglish, or Hinglish",
                placeholder="e.g., Naaku 3000 lopu dresses chupinchu",
                label_visibility="collapsed",
                key="demo_ai_text_in",
            )
        with q_btn:
            asked = st.form_submit_button("🔎 Ask AI", use_container_width=True)
        if asked and typed_q.strip():
            _run_demo_query(typed_q, source="Text Search")
            st.rerun()

    # Conversation History & Product Cards
    if ds["voice_chat"]:
        h_l, h_r = st.columns([4, 1])
        with h_l:
            st.subheader("Interactive Conversation & Matching Product Cards")
        with h_r:
            if st.button("Clear Demo Chat", key="demo_ai_clr", use_container_width=True):
                ds["voice_chat"] = []
                ds["voice_results"] = []
                st.rerun()

        for m_idx, msg in enumerate(ds["voice_chat"]):
            with st.chat_message("user" if msg["role"] == "user" else "assistant"):
                if msg.get("source"):
                    st.caption(f"Via {msg['source']}")
                st.markdown(msg["content"])
                cards = msg.get("products") or []
                if cards:
                    ccols = st.columns(min(2, len(cards)))
                    for c_i, prod in enumerate(cards):
                        with ccols[c_i % 2]:
                            with st.container(border=True):
                                p_imgs = [im for im in (prod.get("images") or []) if im.get("path") and (BASE_DIR / im["path"]).resolve().exists()]
                                if p_imgs:
                                    st.image(str((BASE_DIR / p_imgs[0]["path"]).resolve()), use_container_width=True)
                                st.markdown(f"**{prod['name']}** · {prod['category']}")
                                st.markdown(f"{_demo_swatch(prod.get('color'))} **{prod.get('color')}** · **{_money(prod.get('price'))}** · Stock: {prod.get('stock')}", unsafe_allow_html=True)
                                b_l, b_r = st.columns(2)
                                with b_l:
                                    if st.button("🛍️ Add Demo Cart", key=f"demo_ai_cart_{m_idx}_{c_i}_{prod['id']}", use_container_width=True):
                                        sz = (prod.get("sizes") or ["Free Size"])[0]
                                        _show_demo_msg(_demo_add_cart(ds, prod["name"], sz, 1), "Added to Demo Cart")
                                with b_r:
                                    if on_open_product_fn and st.button("🔍 View Specs", key=f"demo_ai_spec_{m_idx}_{c_i}_{prod['id']}", use_container_width=True):
                                        on_open_product_fn(prod["id"])

        last_a = next((m for m in reversed(ds["voice_chat"]) if m["role"] == "assistant"), None)
        if last_a:
            render_voice_speaker(
                last_a.get("content", ""),
                muted=mute_tts,
                auto_play=auto_tts,
                speak_id=f"demo_msg_{len(ds['voice_chat'])}",
                key="demo_sales_tts",
            )

    st.divider()
    st.subheader("⚖️ Live Product Comparison (Smart Decision Assistant) [DEMO]")
    prod_names = [p["name"] for p in ds["products"]]
    picked_cmp = st.multiselect(
        "Select 2 or more sample products to compare side-by-side",
        prod_names,
        default=prod_names[:2],
        key="demo_ai_cmp_picks",
    )
    if len(picked_cmp) >= 2:
        cmp_out = compare_catalogue_products(picked_cmp, language="English", products=ds["products"])
        if cmp_out.get("success"):
            st.table(cmp_out["rows"])
            st.caption(cmp_out.get("summary", ""))
    else:
        st.caption("Pick at least 2 products above to compare price, fabric verification, sizing, and package contents.")


# ============================================================
# SECTION 3: PRODUCT DETAILS PREVIEW
# ============================================================
def render_demo_product_details(ds, on_open_studio_fn=None):
    st.markdown(
        '<div class="section-title">🔍 Product Details & Transparency Experience <span class="demo-badge">DEMO PRODUCT SPECS</span></div>',
        unsafe_allow_html=True,
    )
    st.caption(
        "Demonstrates 9-view seller photo zoom gallery, verified vs unverified badges, size charts (inches & cm), "
        "care instructions, AI styling tips, and honest missing-field labels ('Not specified by seller')."
    )
    products = ds["products"]
    pids = [p["id"] for p in products]
    default_idx = 0
    if ds.get("store_product_id") in pids:
        default_idx = pids.index(ds["store_product_id"])

    sel_pid = st.selectbox(
        "Choose a Sample Boutique Outfit to Inspect",
        pids,
        index=default_idx,
        format_func=lambda pid: next((f"{p['id']} — {p['name']} ({_money(p['price'])})" for p in products if p["id"] == pid), pid),
        key="demo_pdp_selector",
    )
    ds["store_product_id"] = sel_pid
    prod_obj = next(p for p in products if p["id"] == sel_pid)

    render_product_detail_page(
        prod_obj,
        customer_id="9000000001",
        valid_phone_fn=lambda _: True,
        require_customer_fn=lambda: True,
        money_fn=_money,
        colour_swatch_fn=_demo_swatch,
        show_result_fn=_show_demo_msg,
        on_open_product_fn=lambda new_pid: (ds.__setitem__("store_product_id", new_pid), st.rerun()),
        on_back_fn=None,
        on_open_consultation_fn=on_open_studio_fn,
        on_add_cart_fn=lambda _cid, name, sz, qty: _demo_add_cart(ds, name, sz, qty),
        on_add_wishlist_fn=lambda _cid, name: _demo_add_wish(ds, name),
        on_add_favourite_fn=lambda _cid, name: _demo_add_fav(ds, name),
        similar_products_fn=lambda p, limit=3: get_similar_products_in_list(p, ds["products"], limit=limit),
        generate_looks_fn=lambda pname: generate_many_looks(pname, products=ds["products"]),
        offers_store=ds.get("offers_store"),
        dealer_id="demo_dealer",
        reviews_override=ds.get("reviews"),
        preview_mode=False,
        key_prefix="sales_pdp",
    )


# ============================================================
# SECTION 4: FASHION STUDIO PREVIEW (REAL INTERACTIVE BACKEND)
# ============================================================
def render_demo_fashion_studio(ds):
    st.markdown(
        '<div class="section-title">✨ Fashion Studio & AI Companion <span class="demo-badge">DEMO STUDIO · IN-MEMORY ONLY</span></div>',
        unsafe_allow_html=True,
    )
    st.caption(
        "Interactive demonstration of TATHVA's Style Studio modules using real image colour extraction, "
        "SVG blouse design previews, saree drape coaching, gift matching, and scannable QR Product Passports. "
        "All wardrobe uploads remain temporary in demo memory only."
    )

    t_wrd, t_match, t_blouse, t_drape, t_gift, t_qr = st.tabs([
        "👗 Digital Wardrobe",
        "🎨 Match My Outfit",
        "✂️ Blouse Design Studio",
        "🥻 Saree Drape Coach",
        "🎁 Gift Finder",
        "🪪 QR Passport & Fabrics",
    ])

    # 1. Digital Wardrobe (Isolated In-Memory)
    with t_wrd:
        st.subheader("👗 Customer Digital Wardrobe (Demo Session)")
        c_left, c_right = st.columns([1.2, 1.3])
        with c_left:
            consent = st.checkbox("Customer Consent: Temporarily analyze this outfit image in demo session memory", value=True, key="demo_wrd_consent")
            up_wrd = st.file_uploader("Upload an outfit photo (PNG/JPG/WEBP)", type=["png", "jpg", "jpeg", "webp"], key="demo_wrd_up")
            w_title = st.text_input("Outfit Label", value="Sample Festive Outfit", key="demo_wrd_title")
            w_type = st.selectbox("Category", ["Saree", "Anarkali / Gown", "Kurti", "Lehenga", "Blouse"], key="demo_wrd_type")
            if up_wrd is not None and consent:
                analysis = analyze_outfit_image(up_wrd.getvalue(), up_wrd.name)
                if analysis.get("success") and st.button("➕ Add Uploaded Outfit to Demo Wardrobe", key="demo_wrd_add", type="primary"):
                    ds["wardrobe"].append(
                        {
                            "id": f"DEMO-WRD-{len(ds['wardrobe']) + 1}",
                            "title": w_title.strip() or up_wrd.name,
                            "clothing_type": w_type,
                            "colour": analysis["primary_colour"],
                            "ai_colours": analysis["dominant_colours"],
                            "image_bytes": up_wrd.getvalue(),
                        }
                    )
                    st.success(f"Added with detected colours: {', '.join(analysis['dominant_colours'])}")
                    st.rerun()

        with c_right:
            st.markdown(f"**Saved Demo Wardrobe Items ({len(ds['wardrobe'])})**")
            for w_idx, w in enumerate(ds["wardrobe"]):
                with st.container(border=True):
                    wc1, wc2 = st.columns([1, 2])
                    with wc1:
                        if w.get("image_bytes"):
                            st.image(w["image_bytes"], use_container_width=True)
                        elif w.get("image_path") and (BASE_DIR / w["image_path"]).resolve().exists():
                            st.image(str((BASE_DIR / w["image_path"]).resolve()), use_container_width=True)
                    with wc2:
                        st.markdown(f"**{w['title']}** (`{w['clothing_type']}`)")
                        st.caption(f"Colour: {w['colour']} · Detected: {', '.join(w.get('ai_colours', []))}")
                        if st.button("🗑️ Remove", key=f"demo_wrd_del_{w_idx}"):
                            ds["wardrobe"].pop(w_idx)
                            st.rerun()

        if ds["wardrobe"]:
            st.markdown("**AI Catalogue Recommendations Matching Customer Wardrobe:**")
            wrd_cols = [w["colour"] for w in ds["wardrobe"]]
            recs = _match_catalogue_by_colours(wrd_cols, ds["products"], limit=3)
            rcols = st.columns(len(recs))
            for ri, rec in enumerate(recs):
                rp = rec["product"]
                with rcols[ri]:
                    with st.container(border=True):
                        st.markdown(f"**{rp['name']}**")
                        st.caption(f"{_money(rp['price'])} · {rec['match_reason']}")

    # 2. Match My Outfit & Colour Harmony
    with t_match:
        st.subheader("🎨 Match My Outfit (Real Pillow RGB/HSV Colour Scanner)")
        sample_files = {
            "Sample 1: Royal Wine Pochampally Saree": "data/demo_images/demo_saree_front.png",
            "Sample 2: Vibrant Pink Zari Anarkali": "data/demo_images/demo_anarkali_front.png",
            "Sample 3: Peacock Teal Handloom Kurti": "data/demo_images/demo_kurti_front.png",
        }
        m_left, m_right = st.columns([1, 1.3])
        with m_left:
            sample_pick = st.selectbox("Pick a Sample Outfit Photo (or upload your own below)", list(sample_files.keys()), key="demo_match_sample")
            custom_match = st.file_uploader("Or upload your saree / dress image", type=["png", "jpg", "jpeg", "webp"], key="demo_match_up")
            if custom_match is not None:
                m_bytes, m_name = custom_match.getvalue(), custom_match.name
            else:
                p_img = (BASE_DIR / sample_files[sample_pick]).resolve()
                m_bytes, m_name = (p_img.read_bytes(), p_img.name) if p_img.exists() else (None, None)
            if m_bytes:
                st.image(m_bytes, width=230, caption="Analyzed Garment Preview")

        with m_right:
            if m_bytes and m_name:
                res = scan_colour_harmony(file_bytes=m_bytes, filename=m_name, products=ds["products"])
                if res.get("success"):
                    ai_det = res.get("ai_detected") or {}
                    st.success(f"Detected Primary Colour: **{res['active_colour']}** · Mood: **{ai_det.get('mood', 'Classic')}**")
                    st.write(f"**Detected Palette:** {', '.join(ai_det.get('dominant_colours', []))}")
                    harm = res.get("harmony", {})
                    st.write(f"**Recommended Blouse & Jewellery Tones:** {', '.join(harm.get('complementary', []))}")
                    st.write(f"**High-Contrast Options:** {', '.join(harm.get('contrast', []))}")
                    st.markdown("**Matching Catalogue Pieces:**")
                    for m in res.get("catalogue_matches", []):
                        mp = m["product"]
                        st.write(f"• **{mp['name']}** ({_money(mp['price'])}) — _{m['match_reason']}_")

    # 3. Blouse Design Studio
    with t_blouse:
        st.subheader("✂️ Bespoke Blouse Design Studio")
        b_c1, b_c2 = st.columns([1, 1.3])
        with b_c1:
            f_neck = st.selectbox("Front Neckline", ["Sweetheart", "Boat Neck", "Deep V-Neck", "Princess Round", "Collar Neck"], key="demo_bl_fn")
            b_neck = st.selectbox("Back Neckline", ["Deep U with Dori", "Potli Keyhole", "Sheer embroidered Back", "Square Temple Back"], key="demo_bl_bn")
            s_len = st.selectbox("Sleeve Length", ["Elbow Length (10 in)", "Three-Quarter (16 in)", "Short Cap Sleeve", "Puff Sleeves"], key="demo_bl_sl")
            b_col = st.selectbox("Blouse Colour", ["Royal Wine", "Antique Gold", "Peacock Teal", "Vibrant Pink", "Emerald Green"], key="demo_bl_col")
            b_fab = st.selectbox("Blouse Fabric", ["Raw Silk", "Kanjivaram Silk", "Cotton Silk", "Velvet"], key="demo_bl_fab")
            if st.button("✨ Generate Tailoring Blueprint", key="demo_bl_btn", type="primary"):
                spec = generate_blouse_design_spec(
                    front_neck=f_neck, back_neck=b_neck, sleeve_length=s_len,
                    sleeve_style="Piping Finish", border_design="Matching Zari Border",
                    embroidery_style="Maggam & Cutdana", blouse_colour=b_col, fabric_choice=b_fab,
                )
                st.session_state["demo_blouse_spec"] = spec.get("notes_markdown", "")
        with b_c2:
            st.markdown(_blouse_svg_preview(f_neck, b_neck, b_col), unsafe_allow_html=True)
            if st.session_state.get("demo_blouse_spec"):
                st.markdown(st.session_state["demo_blouse_spec"])

    # 4. Saree Drape Coach
    with t_drape:
        st.subheader("🥻 Saree Drape Coach")
        d1, d2 = st.columns([1, 1])
        with d1:
            drape_style = st.selectbox("Select Regional / Event Drape Style", list(DRAPE_STYLES.keys()), key="demo_drape_sel")
        with d2:
            drape_lang = st.selectbox("Coaching Language", ["English", "తెలుగు (Telugu)"], key="demo_drape_lang")
        guide = get_drape_guide(drape_style, language=drape_lang)
        if guide.get("success"):
            meta = guide.get("style_meta", {})
            st.info(f"**Best For:** {meta.get('occasion', '')} · **Recommended Pleats:** {meta.get('pleats_tip', '')}")
            for step_i, stp in enumerate(meta.get("steps", []), 1):
                st.write(f"**Step {step_i}:** {stp}")
            if guide.get("ai_tips"):
                st.markdown(guide["ai_tips"])

    # 5. Smart Gift Finder
    with t_gift:
        st.subheader("🎁 Smart Gift Finder (Demo Catalogue)")
        gf1, gf2, gf3 = st.columns(3)
        with gf1:
            g_occ = st.selectbox("Occasion", ["Wedding Gift", "Birthday", "Anniversary", "Housewarming / Puja", "Festive"], key="demo_gf_occ")
        with gf2:
            g_rec = st.text_input("Recipient", value="Sister", key="demo_gf_rec")
        with gf3:
            g_bud = st.number_input("Max Budget (₹)", min_value=500, max_value=25000, value=7000, step=500, key="demo_gf_bud")
        if st.button("🎁 Find Matching Demo Gifts", key="demo_gf_btn", type="primary"):
            gf_res = find_smart_gifts(g_occ, g_bud, recipient=g_rec, products=ds["products"])
            st.session_state["demo_gf_res"] = gf_res
        if st.session_state.get("demo_gf_res"):
            gres = st.session_state["demo_gf_res"]
            st.markdown(gres.get("recommendation_text", ""))
            for gp in gres.get("eligible_products", []):
                with st.container(border=True):
                    c_info, c_act = st.columns([3, 1])
                    with c_info:
                        st.markdown(f"**{gp['name']}** — {_money(gp['price'])} · {gp['color']}")
                    with c_act:
                        if st.button("🛍️ Add Gift", key=f"demo_gf_add_{gp['id']}"):
                            _show_demo_msg(_demo_add_cart(ds, gp["name"], (gp.get("sizes") or ["Free Size"])[0], 1), "Added gift to Demo Cart")

    # 6. QR Product Passport & Fabric Comparison
    with t_qr:
        q1, q2 = st.columns([1, 1.3])
        with q1:
            st.subheader("🪪 Scannable QR Product Passport")
            qr_prod = st.selectbox("Generate Passport For", [p["name"] for p in ds["products"]], key="demo_qr_prod")
            p_obj = next(p for p in ds["products"] if p["name"] == qr_prod)
            payload = f"TATHVA DEMO PASSPORT|{p_obj['id']}|{p_obj['name']}|INR {p_obj['price']}"
            st.image(generate_qr_png_bytes(payload), width=170, caption=f"Passport QR: {p_obj['id']}")
        with q2:
            st.subheader("🧵 Fabric Intelligence Comparison")
            fab_opts = list(FABRIC_REFERENCE_PROFILES.keys())
            fa = st.selectbox("Fabric A", fab_opts, index=0, key="demo_fab_a")
            fb = st.selectbox("Fabric B", fab_opts, index=min(1, len(fab_opts) - 1), key="demo_fab_b")
            fc = compare_general_fabrics(fa, fb)
            if fc.get("success"):
                st.table(fc["rows"])


# ============================================================
# SECTION 5: OWNER DASHBOARD PREVIEW (STRICTLY ISOLATED DEMO)
# ============================================================
def render_demo_owner_dashboard(ds):
    st.markdown(
        '<div class="section-title">🔐 Boutique Owner & Admin Dashboard Preview <span class="demo-badge">ISOLATED DEMO SANDBOX</span></div>',
        unsafe_allow_html=True,
    )
    st.warning(
        "**Strict Privacy & Demo Isolation:** No real owner passwords, real admin routes, customer records, "
        "or production databases are exposed here. All edits stay strictly inside temporary demo session memory."
    )

    prods = ds["products"]
    orders = ds["orders"]
    total_units = sum(int(p.get("stock", 0) or 0) for p in prods)
    pending_upi = sum(1 for o in orders if "UPI" in str(o.get("payment_method", "")) and "Pending" in str(o.get("payment_status", "")))
    demo_rev = sum(float(o.get("total_price", o.get("total", 0)) or 0) for o in orders if "cancelled" not in str(o.get("status", "")).lower())

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Demo Products", len(prods))
    k2.metric("Inventory Units", total_units)
    k3.metric("Demo Orders", len(orders))
    k4.metric("Pending UPI Checks", pending_upi)

    k5, k6, k7 = st.columns(3)
    k5.metric("Demo Revenue", _money(demo_rev))
    k6.metric("Sample Customers", len(ds["customers"]))
    k7.metric("Custom Consultations", len(ds["consultations"]))

    own_tabs = st.tabs([
        "📊 Analytics & Stock",
        "➕ Add / Edit Sample Products",
        "📦 Orders & UPI Verification",
        "🎟️ Demo Offers & Coupons",
        "👥 Customers & Consultations",
        "🛡️ Production Security Model",
    ])

    with own_tabs[0]:
        st.subheader("Sample Category Stock & Catalogue Overview")
        cat_stock = {}
        for p in prods:
            cat = p.get("category", "Other")
            cat_stock[cat] = cat_stock.get(cat, 0) + int(p.get("stock", 0) or 0)
        if cat_stock:
            st.bar_chart(cat_stock)
        st.table(
            [
                {
                    "ID": p["id"],
                    "Product": p["name"],
                    "Category": p["category"],
                    "Colour": p.get("color", ""),
                    "Price": _money(p["price"]),
                    "Stock": int(p.get("stock", 0)),
                    "Verified": "✅ Yes" if (p.get("verification") or {}).get("seller_verified") else "📝 Pending",
                }
                for p in prods
            ]
        )

    with own_tabs[1]:
        c_add, c_edit = st.columns([1.05, 1.2])
        with c_add:
            st.subheader("➕ Add Sample Product (Live Sync to Demo Storefront)")
            with st.form("demo_owner_add_prod_form"):
                np_name = st.text_input("Product Name *", value="[DEMO] Kanjivaram Tissue Saree")
                np_cat = st.selectbox("Category", ["Saree", "Traditional Dress", "Kurti", "Lehenga"], key="demo_own_cat")
                np_col = st.text_input("Colour", value="Royal Wine")
                np_price = st.number_input("Price (₹)", min_value=200, max_value=100000, value=5400, step=100)
                np_stk = st.number_input("Stock", min_value=1, max_value=200, value=6, step=1)
                np_fab = st.text_input("Fabric", value="Pure Silk Tissue")
                add_sub = st.form_submit_button("✨ Add Sample Product to Demo Store", use_container_width=True)
            if add_sub and np_name.strip():
                new_id = f"DEMO-{len(prods) + 1:03d}"
                tagged = np_name.strip() if "[DEMO]" in np_name else f"[DEMO] {np_name.strip()}"
                from tools.product_schema import normalize_product
                ds["products"].append(
                    normalize_product(
                        {
                            "id": new_id,
                            "name": tagged,
                            "category": np_cat,
                            "price": float(np_price),
                            "sizes": ["Free Size"] if np_cat == "Saree" else ["S", "M", "L", "XL"],
                            "color": np_col.strip() or "Royal Wine",
                            "stock": int(np_stk),
                            "description": "Added live inside Owner Dashboard Demo — open Customer Website Preview to see it immediately!",
                            "fabric": {"fabric_name": np_fab.strip() or "Silk"},
                            "images": [{"label": "Sample View", "path": "data/demo_images/demo_saree_front.png"}],
                            "verification": {"seller_verified": True},
                        }
                    )
                )
                st.success(f"Added **{tagged}** ({new_id}) to Demo Boutique! Switch to **Customer Website** to see it live.")
                st.rerun()

        with c_edit:
            st.subheader("✏️ Quick Edit Demo Prices & Stock")
            for idx, p in enumerate(prods):
                with st.container(border=True):
                    st.markdown(f"**{p['id']} · {p['name']}**")
                    ec1, ec2, ec3 = st.columns([1, 1, 1])
                    with ec1:
                        new_p = st.number_input("Price ₹", min_value=100.0, value=float(p["price"]), step=100.0, key=f"demo_own_ep_{p['id']}_{idx}")
                    with ec2:
                        new_s = st.number_input("Stock", min_value=0, value=int(p["stock"]), step=1, key=f"demo_own_es_{p['id']}_{idx}")
                    with ec3:
                        st.write("")
                        if st.button("💾 Save", key=f"demo_own_save_{p['id']}_{idx}", type="primary", use_container_width=True):
                            p["price"] = float(new_p)
                            p["stock"] = int(new_s)
                            st.success(f"Updated {p['name']} in Demo Session.")
                            st.rerun()

    with own_tabs[2]:
        st.subheader("Sample Orders, Direct UPI UTR Verification & Dispatch")
        st.table(
            [
                {
                    "Order ID": o["order_id"],
                    "Customer": o.get("customer_name", o.get("customer", "")),
                    "Product": o.get("product_name", o.get("product", "")),
                    "Total": _money(o.get("total_price", o.get("total", 0))),
                    "Method": o.get("payment_method", "COD"),
                    "UPI Ref": o.get("upi_transaction_ref") or "—",
                    "Payment Status": o.get("payment_status", ""),
                    "Dispatch": o.get("dispatch_status", ""),
                }
                for o in orders
            ]
        )
        for o in orders:
            oid = o["order_id"]
            with st.container(border=True):
                oc1, oc2, oc3 = st.columns([2, 1.5, 1])
                with oc1:
                    st.markdown(f"**{oid}** — {o.get('customer_name', o.get('customer'))} | {o.get('product_name', o.get('product'))}")
                    if o.get("upi_transaction_ref"):
                        st.caption(f"UTR Submitted: `{o['upi_transaction_ref']}`")
                with oc2:
                    new_ps = st.selectbox(
                        "Payment Status",
                        ["Pending Manual Verification", "Verified (Bank Credit Confirmed)", "Cash on Delivery", "Verified (COD Collected)"],
                        index=0,
                        key=f"demo_own_ps_{oid}",
                    )
                    new_ds = st.selectbox(
                        "Dispatch Status",
                        ["Awaiting Payment Check", "Packing", "Dispatched", "Delivered"],
                        index=0,
                        key=f"demo_own_ds_{oid}",
                    )
                with oc3:
                    st.write("")
                    if st.button("✅ Update Order", key=f"demo_own_oupd_{oid}", type="primary", use_container_width=True):
                        o["payment_status"] = new_ps
                        o["dispatch_status"] = new_ds
                        st.success(f"Updated {oid} in Demo Session.")
                        st.rerun()

    with own_tabs[3]:
        st.subheader("🎟️ Demo Offers, Coupons & Redemptions (Isolated Sandbox)")
        ostore = ds.get("offers_store", {"offers": [], "coupons": [], "redemptions": []})
        oc1, oc2 = st.columns([1.2, 1.3])
        with oc1:
            st.markdown("**➕ Create Temporary Demo Coupon**")
            with st.form("demo_own_add_cpn_form"):
                dc_code = st.text_input("Coupon Code", value="BRIDAL15")
                dc_title = st.text_input("Title", value="[DEMO] 15% Bridal Collection Off")
                dc_type = st.selectbox("Type", ["percentage", "fixed"], key="demo_own_cpn_type")
                dc_val = st.number_input("Value (% or ₹)", min_value=1.0, value=15.0, step=5.0)
                dc_min = st.number_input("Min Order (₹)", min_value=0.0, value=3000.0, step=500.0)
                dc_cap = st.number_input("Max Discount Cap (₹)", min_value=0.0, value=1500.0, step=100.0)
                add_dc = st.form_submit_button("🎟️ Add Demo Coupon", use_container_width=True)
            if add_dc and dc_code.strip():
                from datetime import date, timedelta
                clean_dc = dc_code.strip().upper()
                ostore["coupons"].append(
                    {
                        "coupon_id": f"DEMO-CPN-{len(ostore['coupons']) + 1:02d}",
                        "dealer_id": "demo_dealer",
                        "code": clean_dc,
                        "title": dc_title.strip() or clean_dc,
                        "description": "Created inside Owner Dashboard Demo",
                        "discount_type": dc_type,
                        "discount_value": float(dc_val),
                        "scope_type": "storewide",
                        "target_categories": [],
                        "target_products": [],
                        "min_order_value": float(dc_min),
                        "max_discount_cap": float(dc_cap),
                        "start_date": date.today().isoformat(),
                        "expiry_date": (date.today() + timedelta(days=30)).isoformat(),
                        "total_usage_limit": 50,
                        "per_customer_limit": 2,
                        "usage_count": 0,
                        "active": True,
                    }
                )
                st.success(f"Added `{clean_dc}` to Demo Storefront! Test it in Customer Website Checkout.")
                st.rerun()
        with oc2:
            st.markdown("**Active & Expired Demo Coupons**")
            for dc in ostore.get("coupons", []):
                with st.container(border=True):
                    st.markdown(f"**`{dc['code']}`** — {dc.get('title')} ({'Active' if dc.get('active') else 'Paused'})")
                    st.caption(f"{format_rule_summary(dc)} | Used: {dc.get('usage_count', 0)}/{dc.get('total_usage_limit') or '∞'} | Exp: {dc.get('expiry_date')}")
            st.markdown("**Demo Redemption Ledger**")
            if ostore.get("redemptions"):
                st.table(
                    [
                        {
                            "Order ID": r.get("order_id"),
                            "Code": r.get("coupon_code") or r.get("offer_id"),
                            "Discount": _money(r.get("discount_amount", 0)),
                            "Final": _money(r.get("final_total", 0)),
                            "Status": r.get("status"),
                        }
                        for r in ostore["redemptions"]
                    ]
                )

    with own_tabs[4]:
        c_cu, c_co = st.columns(2)
        with c_cu:
            st.subheader("Sample Customer Profiles (Masked Demo Data)")
            st.table(ds["customers"])
        with c_co:
            st.subheader("Custom Design & Stitching Consultations")
            for cs in ds["consultations"]:
                with st.container(border=True):
                    st.markdown(f"**{cs['request_id']}** · {cs['customer']} ({cs['occasion']})")
                    st.write(cs["notes"])
                    st.caption(f"Current Status: **{cs['status']}**")
            if st.button("🔄 Reset Entire Demo Sandbox", key="demo_own_reset_all"):
                st.session_state["demo_state"] = build_fresh_demo_state()
                st.success("Demo Sandbox restored to initial sample state.")
                st.rerun()

    with own_tabs[5]:
        st.markdown(
            """
            <div class="sales-card">
                <h4>How Your Live Admin & Owner Portals Are Protected</h4>
                <ul>
                    <li><strong>Completely Separate Applications:</strong> Customer Storefront (<code>streamlit_app.py</code>) has zero admin routes; your Admin Portal (<code>admin_app.py</code>) and Owner Portal (<code>owner_app.py</code>) run privately behind salted PBKDF2-HMAC-SHA256 authentication.</li>
                    <li><strong>Manual Direct UPI Control:</strong> TATHVA never auto-marks UPI payments as paid — every UTR reference stays Pending until your team confirms bank credit.</li>
                    <li><strong>Relational Database & ZIP Backups:</strong> Production stores support one-click full ZIP backups and SQLite/PostgreSQL persistence with audit logging.</li>
                </ul>
            </div>
            """,
            unsafe_allow_html=True,
        )

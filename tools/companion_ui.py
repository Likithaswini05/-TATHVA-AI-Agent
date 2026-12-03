import streamlit as st

from tools.companion_tool import (
    DRAPE_STYLES,
    build_product_passport,
    compare_catalogue_products,
    coordinate_family_event,
    create_smart_gift_surprise,
    delete_family_member_profile,
    delete_style_evolution_profile,
    get_drape_guide,
    get_family_profiles,
    get_owned_and_purchased_outfits,
    get_post_delivery_feedback,
    get_style_evolution_profile,
    get_unboxing_companion,
    parse_voice_customization_request,
    recommend_fresh_outfit_combinations,
    save_customization_lab_request,
    save_family_member_profile,
    save_post_delivery_feedback,
    save_style_evolution_profile,
)
from tools.order_tool import get_customer_orders
from tools.style_studio_ui import _render_product_card_compact
from tools.ui_components import render_live_speech_button, render_voice_speaker


COMPANION_SECTIONS = [
    "🔁 1. Outfit Repeat Intelligence",
    "🧵 2. Designer Customization Lab",
    "🥻 3. Saree Drape Coach",
    "👨‍👩‍👧 4. Family Fashion Coordinator",
    "🪪 5. Fashion Product Passport & QR",
    "🎁 6. Smart Gift Surprise",
    "⚖️ 7. Smart Decision Assistant",
    "📦 8. Unboxing & Care Companion",
    "🌱 9. Personal Style Evolution",
]


def render_companion_page(
    *,
    customer_id,
    valid_phone_fn,
    require_customer_fn,
    safe_load_products_fn,
    money_fn,
    colour_swatch_fn,
    show_result_fn,
    render_product_actions_fn,
):
    st.markdown('<div class="section-title">💫 TATHVA 4.0 Personal Fashion Companion</div>', unsafe_allow_html=True)

    c1, c2 = st.columns([2.2, 1])
    with c1:
        section = st.selectbox(
            "Choose a Companion Feature",
            COMPANION_SECTIONS,
            key="companion_section",
        )
    with c2:
        ai_lang = st.selectbox(
            "Language (English / తెలుగు)",
            ["English", "తెలుగు (Telugu)"],
            key="companion_lang",
        )

    st.divider()
    products = safe_load_products_fn()

    def _card(p, prefix):
        _render_product_card_compact(
            p, prefix, customer_id, valid_phone_fn,
            money_fn, colour_swatch_fn, render_product_actions_fn
        )

    # ========================================================
    # 1. OUTFIT REPEAT INTELLIGENCE
    # ========================================================
    if section == "🔁 1. Outfit Repeat Intelligence":
        st.subheader("🔁 Outfit Repeat Intelligence")
        st.write("Discover fresh, non-repetitive ways to restyle clothes you already own or previously bought.")

        if require_customer_fn():
            include_purchases = st.checkbox(
                "Include my consented past TATHVA purchases alongside my Digital Wardrobe",
                value=False,
                key="ori_inc_purch",
            )
            owned = get_owned_and_purchased_outfits(customer_id, include_purchases=include_purchases)
            st.caption(
                f"Using **{len(owned['wardrobe'])}** wardrobe item(s) and **{len(owned['purchased'])}** past order(s)."
            )

            if st.button("✨ Suggest Fresh Non-Repetitive Combinations", use_container_width=True):
                with st.spinner("Checking your style rotation and matching TATHVA catalogue..."):
                    res = recommend_fresh_outfit_combinations(
                        customer_id, include_purchases=include_purchases, language=ai_lang
                    )
                if res.get("success"):
                    st.session_state["ori_res"] = res
                else:
                    st.warning(res.get("error", "Could not generate fresh combinations."))

            ori = st.session_state.get("ori_res")
            if ori:
                st.markdown(ori.get("advice", ""))
                prods = ori.get("recommended_products") or []
                if prods:
                    cols = st.columns(min(3, len(prods)))
                    for i, p in enumerate(prods):
                        with cols[i]:
                            _card(p, f"ori_{i}")

    # ========================================================
    # 2. DESIGNER CUSTOMIZATION LAB
    # ========================================================
    elif section == "🧵 2. Designer Customization Lab":
        st.subheader("🧵 Designer Customization Lab")
        st.write(
            "Speak or describe your custom blouse or outfit idea in English, Telugu, or Hinglish. "
            "TATHVA structures it into design specifications for seller review."
        )

        if require_customer_fn():
            speech_res = render_live_speech_button(key="custom_lab_mic")
            if speech_res and getattr(speech_res, "speech", None):
                sp = speech_res.speech
                if sp.get("text") and sp.get("ts") != st.session_state.get("custom_lab_last_ts"):
                    st.session_state["custom_lab_last_ts"] = sp["ts"]
                    st.session_state["custom_lab_raw"] = sp["text"]
                    st.rerun()

            raw_req = st.text_area(
                "Describe your custom design (Voice or Text)",
                placeholder="e.g., Royal wine raw silk blouse with boat neck, elbow sleeves and maggam embroidery under 4000",
                key="custom_lab_raw",
            )

            if st.button("🧩 Convert to Structured Design Spec", use_container_width=True):
                with st.spinner("Extracting neck, sleeve, embroidery, colour, fabric & stitching details..."):
                    parsed = parse_voice_customization_request(raw_req, language=ai_lang)
                if parsed.get("success"):
                    st.session_state["custom_lab_spec"] = parsed["spec"]
                else:
                    st.error(parsed.get("error", "Could not parse request."))

            spec = st.session_state.get("custom_lab_spec")
            if spec:
                st.info("⚠️ Custom work is NOT accepted until the seller reviews and confirms your request.")
                with st.form("custom_lab_confirm_form"):
                    c1, c2 = st.columns(2)
                    with c1:
                        s_gtype = st.text_input("Garment Type", value=str(spec.get("garment_type", "")))
                        s_neck = st.text_input("Neck Preference", value=str(spec.get("neck", "")))
                        s_sleeve = st.text_input("Sleeve Preference", value=str(spec.get("sleeve", "")))
                        s_emb = st.text_input("Embroidery", value=str(spec.get("embroidery", "")))
                    with c2:
                        s_col = st.text_input("Colour", value=str(spec.get("colour", "")))
                        s_fab = st.text_input("Fabric", value=str(spec.get("fabric", "")))
                        s_stitch = st.text_input("Stitching", value=str(spec.get("stitching", "")))
                        s_budget = st.number_input("Budget (₹)", min_value=500, max_value=500000, value=max(500, int(spec.get("budget") or 3000)), step=250)
                    s_size = st.selectbox("Size", ["Custom Measurements", "XS", "S", "M", "L", "XL", "XXL"])
                    s_notes = st.text_area("Additional Notes", value=str(spec.get("notes", "")))
                    submit_spec = st.form_submit_button("📩 Submit Customization Request for Seller Review", use_container_width=True)

                if submit_spec:
                    final_spec = {
                        "garment_type": s_gtype,
                        "neck": s_neck,
                        "sleeve": s_sleeve,
                        "embroidery": s_emb,
                        "colour": s_col,
                        "fabric": s_fab,
                        "stitching": s_stitch,
                        "budget": s_budget,
                        "notes": s_notes,
                    }
                    save_res = save_customization_lab_request(customer_id, final_spec, size=s_size)
                    if show_result_fn(save_res, "Customization request saved!"):
                        st.warning(save_res.get("acceptance_notice", ""))

    # ========================================================
    # 3. SAREE DRAPE COACH
    # ========================================================
    elif section == "🥻 3. Saree Drape Coach":
        st.subheader("🥻 Saree Drape Coach")
        st.write("Step-by-step beginner saree draping tutorials with visual guides and English/Telugu voice playback.")

        style_choice = st.selectbox("Select Draping Style", list(DRAPE_STYLES.keys()), key="drape_style_sel")
        mute_coach = st.checkbox("🔇 Mute Voice Coach", value=False, key="drape_mute")
        guide = get_drape_guide(style_choice, language=ai_lang)

        if guide.get("success"):
            g_l, g_r = st.columns([1, 1.5])
            with g_l:
                st.markdown(guide["svg"], unsafe_allow_html=True)
                st.caption(f"Level: **{guide['difficulty']}** · Time: **{guide['time']}**")
                st.caption(f"Best for: {guide['best_for']}")
            with g_r:
                for step in guide["steps"]:
                    st.write(step)
                tts_lang = "te-IN" if "telugu" in ai_lang.lower() or "తెలుగు" in ai_lang else "en-IN"
                render_voice_speaker(
                    guide["narration_text"],
                    muted=mute_coach,
                    auto_play=False,
                    lang=tts_lang,
                    speak_id=f"drape_{style_choice}_{tts_lang}",
                    key="drape_coach_tts",
                )

    # ========================================================
    # 4. FAMILY FASHION COORDINATOR
    # ========================================================
    elif section == "👨‍👩‍👧 4. Family Fashion Coordinator":
        st.subheader("👨‍👩‍👧 Family Fashion Coordinator")
        st.write("Optionally save family style profiles (with consent) and coordinate outfits for weddings & festivals.")

        if require_customer_fn():
            with st.expander("➕ Add a Family Member Style Profile"):
                f1, f2, f3 = st.columns(3)
                with f1:
                    fm_name = st.text_input("Name / Nickname", placeholder="e.g., Amma", key="fam_name")
                    fm_rel = st.selectbox("Relation", ["Mother", "Sister", "Daughter", "Bride", "Father/Brother", "Other"], key="fam_rel")
                with f2:
                    fm_cols = st.text_input("Preferred Colours", placeholder="e.g., Royal Blue, Gold", key="fam_cols")
                    fm_size = st.text_input("Size (Optional)", placeholder="e.g., M / Free Size", key="fam_size")
                with f3:
                    fm_note = st.text_input("Style Note (Optional)", placeholder="e.g., Prefers lightweight silk", key="fam_note")
                fm_consent = st.checkbox("I have consent to save this family style profile under my account.", key="fam_consent")
                if st.button("💾 Save Family Profile", key="btn_save_fam"):
                    r = save_family_member_profile(customer_id, fm_name, fm_rel, fm_cols, size=fm_size, style_note=fm_note, consent_given=fm_consent)
                    if show_result_fn(r, "Family profile saved!"):
                        st.rerun()

            fam_list = get_family_profiles(customer_id)
            if not fam_list:
                st.info("No family profiles saved yet. Add a member above to coordinate outfits.")
            else:
                fcols = st.columns(min(3, len(fam_list)))
                for i, m in enumerate(fam_list):
                    with fcols[i % 3]:
                        with st.container(border=True):
                            st.markdown(f"**{m['member_name']}** ({m['relation']})")
                            st.caption(f"Colours: {m.get('preferred_colours')} · Size: {m.get('size') or 'Not set'}")
                            if m.get("style_note"):
                                st.write(m["style_note"])
                            del_ok = st.checkbox("Confirm delete", key=f"fam_del_chk_{m['member_id']}")
                            if st.button("🗑️ Delete", key=f"fam_del_btn_{m['member_id']}", disabled=not del_ok):
                                dr = delete_family_member_profile(customer_id, m["member_id"], confirmed=del_ok)
                                if show_result_fn(dr, "Deleted."):
                                    st.rerun()

                st.divider()
                ev1, ev2 = st.columns(2)
                with ev1:
                    ev_name = st.text_input("Family Event Name", value="Family Wedding", key="fam_ev_name")
                with ev2:
                    ev_theme = st.text_input("Optional Theme Colour", placeholder="e.g., Royal Wine & Antique Gold", key="fam_ev_theme")
                if st.button("✨ Coordinate Family Outfits", use_container_width=True):
                    with st.spinner("Coordinating complementary colours & TATHVA picks..."):
                        cres = coordinate_family_event(customer_id, ev_name, theme_colour=ev_theme, language=ai_lang)
                    if cres.get("success"):
                        st.session_state["fam_coord_res"] = cres
                    else:
                        st.error(cres.get("error", "Could not coordinate."))

                cres = st.session_state.get("fam_coord_res")
                if cres:
                    st.markdown(cres.get("advice", ""))
                    for idx, p in enumerate(cres.get("catalogue_matches") or []):
                        _card(p, f"fam_cat_{idx}")

    # ========================================================
    # 5. FASHION PRODUCT PASSPORT & QR
    # ========================================================
    elif section == "🪪 5. Fashion Product Passport & QR":
        st.subheader("🪪 Fashion Product Passport")
        st.write("Inspect seller-verified fabric, stitching, care, origin & authenticity details with a scannable QR code.")

        if not products:
            st.info("No products in catalogue.")
        else:
            sel_p = st.selectbox("Select Catalogue Product", [p["name"] for p in products], key="pass_prod")
            pp = build_product_passport(sel_p)
            if pp.get("success"):
                d = pp["passport"]
                pl, pr = st.columns([1.5, 1])
                with pl:
                    st.markdown(
                        f"""
                        <div class="couture-card">
                            <span class="stock-pill">{'✅ Seller Verified' if d['seller_verified_overall'] else '⚠️ Pending Full Seller Verification'}</span>
                            <h3>{d['product_name']} (<code>{d['product_id']}</code>)</h3>
                            <p><strong>SKU:</strong> {d['sku']} · <strong>Category:</strong> {d['category']}</p>
                            <p><strong>Verified Origin:</strong> {d['origin']}</p>
                            <p><strong>Verified Authenticity:</strong> {d['authenticity']}</p>
                            <p><strong>Verified Fabric:</strong> {d['verified_fabric']}</p>
                            <p><strong>Verified Stitching / Craft:</strong> {d['verified_stitching']}</p>
                            <p><strong>Verified Care:</strong> {d['verified_care']}</p>
                            <p><small>Verified By: {d['verified_by']} · At: {d['verified_at']}</small></p>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )
                    st.caption("Only seller-verified sections appear above; unverified fields display 'Not verified by seller'.")
                with pr:
                    st.image(pp["qr_png_bytes"], caption=f"Scan Passport QR — {d['product_id']}", width=220)
                    st.download_button(
                        "⬇️ Download Passport QR",
                        data=pp["qr_png_bytes"],
                        file_name=f"TATHVA_Passport_{d['product_id']}.png",
                        mime="image/png",
                    )

    # ========================================================
    # 6. SMART GIFT SURPRISE
    # ========================================================
    elif section == "🎁 6. Smart Gift Surprise":
        st.subheader("🎁 Smart Gift Surprise")
        st.write("Curate a gift from real TATHVA products with gift wrapping, personal note, and delivery preference.")

        g1, g2, g3 = st.columns(3)
        with g1:
            g_rec = st.selectbox("Recipient", ["Mother", "Sister", "Bride", "Friend", "Colleague", "Other"], key="sgs_rec")
            g_occ = st.selectbox("Occasion", ["Birthday", "Wedding", "Anniversary", "Festival", "Thank You"], key="sgs_occ")
        with g2:
            g_bud = st.number_input("Budget (₹)", min_value=500, max_value=500000, value=3500, step=500, key="sgs_bud")
            g_wrap = st.selectbox("Gift Wrapping Style", ["Royal Wine Silk Wrap", "Antique Gold Keepsake Box", "Minimal Ivory Ribbon"], key="sgs_wrap")
        with g3:
            g_del = st.selectbox("Delivery Preference", ["Surprise Direct Delivery to Recipient", "Deliver to Me First", "Standard Gift Dispatch"], key="sgs_del")
            g_col = st.text_input("Colour Preference (Optional)", placeholder="e.g., Pink, Royal Blue", key="sgs_col")

        g_del_note = st.text_input("Delivery Date / Surprise Note (Optional)", placeholder="e.g., Deliver before Dec 20; call recipient before arrival", key="sgs_dnote")
        g_msg = st.text_area("Gift Message", placeholder="Write your personal surprise message...", key="sgs_msg")

        if st.button("🎁 Create Gift Surprise Recommendations", use_container_width=True):
            with st.spinner("Finding real catalogue gifts..."):
                gres = create_smart_gift_surprise(
                    recipient=g_rec,
                    occasion=g_occ,
                    budget=g_bud,
                    gift_wrap=g_wrap,
                    delivery_preference=g_del,
                    preferred_delivery_note=g_del_note,
                    colour_preference=g_col,
                    gift_message=g_msg,
                    language=ai_lang,
                )
            if gres.get("success"):
                st.session_state["sgs_res"] = gres
                # Save gift preferences to session so Checkout can include them!
                st.session_state["checkout_gift_options"] = {
                    "recipient": g_rec,
                    "gift_wrap": g_wrap,
                    "delivery_preference": g_del,
                    "delivery_note": g_del_note,
                    "gift_message": g_msg,
                }
            else:
                st.error(gres.get("error", "Could not generate gift options."))

        gres = st.session_state.get("sgs_res")
        if gres:
            st.markdown(
                f"""
                <div class="couture-card">
                    <span class="category-pill">🎁 Gift Wrap: {gres.get('gift_wrap')}</span>
                    <span class="category-pill">🚚 {gres.get('delivery_preference')}</span>
                    <p style="margin-top:8px;"><strong>Message:</strong> {gres.get('gift_message') or 'No message added'}</p>
                    <p><small>Saved to your session — if you place an order at Checkout, these gift options will be attached.</small></p>
                </div>
                """,
                unsafe_allow_html=True,
            )
            st.markdown(gres.get("recommendation_text", ""))
            for idx, p in enumerate(gres.get("eligible_products") or []):
                _card(p, f"sgs_{idx}")

    # ========================================================
    # 7. SMART DECISION ASSISTANT
    # ========================================================
    elif section == "⚖️ 7. Smart Decision Assistant":
        st.subheader("⚖️ Smart Decision Assistant")
        st.write("Compare 2 or more actual TATHVA catalogue products side-by-side with full transparency on missing specs.")

        if len(products) < 2:
            st.info("Add at least 2 products in the catalogue to compare.")
        else:
            sel = st.multiselect(
                "Select 2 or more products to compare",
                [p["name"] for p in products],
                default=[p["name"] for p in products[:2]],
                key="sda_sel",
            )
            if st.button("⚖️ Compare Selected Products", use_container_width=True):
                with st.spinner("Comparing catalogue specifications..."):
                    comp = compare_catalogue_products(sel, language=ai_lang)
                if comp.get("success"):
                    st.session_state["sda_res"] = comp
                else:
                    st.error(comp.get("error", "Comparison failed."))

            comp = st.session_state.get("sda_res")
            if comp:
                st.dataframe(comp["rows"], use_container_width=True, hide_index=True)
                st.markdown(comp.get("summary", ""))

    # ========================================================
    # 8. UNBOXING & CARE COMPANION
    # ========================================================
    elif section == "📦 8. Unboxing & Care Companion":
        st.subheader("📦 Unboxing & Care Companion")
        st.write("Post-delivery verified fabric care, styling ideas, and fit/quality feedback for your TATHVA orders.")

        if require_customer_fn():
            orders = get_customer_orders(customer_id)
            if not orders:
                st.info("No orders placed yet under your mobile number.")
            else:
                sel_oid = st.selectbox(
                    "Select Your Order",
                    [o["order_id"] for o in reversed(orders)],
                    format_func=lambda oid: next((f"{o['order_id']} — {o['product_name']} ({o['status']})" for o in orders if o["order_id"] == oid), oid),
                    key="unbox_oid",
                )
                comp = get_unboxing_companion(customer_id, order_id=sel_oid, language=ai_lang)
                if comp.get("success"):
                    o = comp["order"]
                    st.markdown(
                        f"<div class='couture-card'><strong>Order:</strong> {o['order_id']} · "
                        f"<strong>Product:</strong> {o['product_name']} (Size {o['size']}) · "
                        f"<strong>Status:</strong> {o['status']} · <strong>Dispatch:</strong> {o.get('dispatch_status', 'Pending Dispatch')}</div>",
                        unsafe_allow_html=True,
                    )
                    with st.expander("🧺 Verified Fabric Care Instructions", expanded=True):
                        st.markdown(comp["care_guide"].get("guide_markdown", ""))
                    with st.expander("✨ Styling Suggestions (AI Advisory)", expanded=False):
                        st.info(comp["styling_ideas"].get("disclaimer", ""))
                        st.markdown(comp["styling_ideas"].get("looks_markdown", ""))

                    st.divider()
                    st.markdown("**Share Post-Delivery Feedback**")
                    rating = st.slider("Overall Rating", 1, 5, 5, key="unbox_rating")
                    fit_fb = st.selectbox("Fit Experience", ["True to Size", "Slightly Tight", "Slightly Loose", "Free Size / Comfortable"], key="unbox_fit")
                    comment = st.text_area("Comments (Optional)", placeholder="Share fabric comfort, stitching, or delivery feedback...", key="unbox_comment")
                    if st.button("📝 Submit Post-Delivery Feedback", use_container_width=True):
                        fb_res = save_post_delivery_feedback(customer_id, sel_oid, rating, fit_fb, comment)
                        if show_result_fn(fb_res, "Feedback saved!"):
                            st.rerun()

                fbs = get_post_delivery_feedback(customer_id)
                if fbs:
                    st.markdown("**Your Submitted Feedback**")
                    for f in fbs:
                        st.caption(f"⭐ {f['rating']}/5 · {f['product_name']} ({f['order_id']}) · Fit: {f['fit_feedback']} — {f['comment']}")

    # ========================================================
    # 9. PERSONAL STYLE EVOLUTION
    # ========================================================
    elif section == "🌱 9. Personal Style Evolution":
        st.subheader("🌱 Personal Style Evolution")
        st.write("Manage your personal fashion preference profile. Insights adapt from your own orders and feedback.")

        if require_customer_fn():
            evo_data = get_style_evolution_profile(customer_id)
            prefs = evo_data.get("preferences") or {}
            st.caption(
                f"History signals linked to your profile: **{evo_data.get('purchase_count', 0)}** order(s), "
                f"**{evo_data.get('feedback_count', 0)}** feedback entry/entries."
            )

            with st.container(border=True):
                e1, e2 = st.columns(2)
                with e1:
                    p_cols = st.text_input("Favourite Colours", value=prefs.get("preferred_colours", ""), placeholder="e.g., Royal Wine, Pink, Peacock Teal", key="evo_cols")
                    p_cats = st.text_input("Preferred Categories", value=prefs.get("preferred_categories", ""), placeholder="e.g., Saree, Kurti", key="evo_cats")
                    b_min = st.number_input("Comfort Min Budget (₹)", min_value=0, max_value=500000, value=int(prefs.get("budget_min") or 1000), step=500, key="evo_bmin")
                with e2:
                    p_occ = st.text_input("Frequent Occasions", value=prefs.get("preferred_occasions", ""), placeholder="e.g., Weddings, Office Ethnic", key="evo_occ")
                    p_dis = st.text_input("Styles/Colours to Avoid", value=prefs.get("disliked_styles", ""), placeholder="e.g., Neon colours, sleeveless", key="evo_dis")
                    b_max = st.number_input("Comfort Max Budget (₹)", min_value=500, max_value=500000, value=int(prefs.get("budget_max") or 8000), step=500, key="evo_bmax")

                if st.button("💾 Save / Update Style Evolution", use_container_width=True):
                    s_res = save_style_evolution_profile(
                        customer_id,
                        preferred_colours=p_cols,
                        preferred_categories=p_cats,
                        preferred_occasions=p_occ,
                        budget_min=b_min,
                        budget_max=b_max,
                        disliked_styles=p_dis,
                        language_pref=ai_lang,
                    )
                    if show_result_fn(s_res, "Style Evolution saved!"):
                        st.rerun()

            if prefs:
                with st.expander("Danger Zone — Delete Style Evolution Preferences"):
                    del_evo_ok = st.checkbox("I confirm deleting my Style Evolution preferences.", key="evo_del_chk")
                    if st.button("🗑️ Delete Style Evolution", disabled=not del_evo_ok):
                        d_res = delete_style_evolution_profile(customer_id, confirmed=del_evo_ok)
                        if show_result_fn(d_res, "Deleted."):
                            st.rerun()

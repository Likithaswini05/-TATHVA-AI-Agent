from datetime import date, timedelta

import streamlit as st

from tools.studio_plus_ui import render_studio_plus_section
from tools.style_studio_tool import (
    BASE_DIR,
    add_wardrobe_item,
    analyze_outfit_image,
    calculate_countdown,
    create_occasion_plan,
    delete_consultation_request,
    delete_fit_profile,
    delete_occasion_plan,
    delete_wardrobe_item,
    find_smart_gifts,
    generate_fabric_care_guide,
    generate_many_looks,
    get_consultations,
    get_fit_profile,
    get_occasion_plans,
    get_wardrobe_items,
    match_uploaded_outfit,
    recommend_catalogue_for_wardrobe,
    save_fit_profile,
    submit_consultation_request,
    update_occasion_plan,
    update_wardrobe_item,
    validate_image_upload,
)


def _render_product_card_compact(product, key_prefix, customer_id, valid_phone_fn, money_fn, swatch_fn, render_actions_fn):
    colour = product.get("color") or product.get("colour") or "Classic"
    stock = int(product.get("stock", 0) or 0)
    stock_cls = "stock-pill low" if stock <= 2 else "stock-pill"
    stock_label = f"Only {stock} left" if 0 < stock <= 2 else (f"{stock} available" if stock > 0 else "Out of stock")
    imgs = [i for i in (product.get("images") or []) if i.get("path") and (BASE_DIR / i["path"]).resolve().exists()]

    with st.container(border=True):
        if imgs:
            st.image(str((BASE_DIR / imgs[0]["path"]).resolve()), use_container_width=True)
        st.markdown(
            f"""
            <div>
                <span class="category-pill">{product.get('category', 'Fashion')}</span>
                <span class="{stock_cls}">{stock_label}</span>
            </div>
            <h4 style="margin-top:8px;">👗 {product.get('name', 'Designer Piece')}</h4>
            <p>{swatch_fn(colour)}<strong>Colour:</strong> {colour}</p>
            <div class="price-tag">{money_fn(product.get('price', 0))}</div>
            <p style="font-size:13px;">{product.get('description', '')}</p>
            """,
            unsafe_allow_html=True,
        )
        if valid_phone_fn(customer_id):
            render_actions_fn(product, key_prefix=key_prefix)
        else:
            st.caption("Enter your 10-digit mobile number in the sidebar to add to Cart or Wishlist.")


def render_style_studio_page(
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
    st.markdown('<div class="section-title">✨ My Style Studio</div>', unsafe_allow_html=True)

    st.markdown(
        """
        <div class="assistant-banner">
            <strong>Your Personal Couture Studio:</strong> Manage your wardrobe photos, match outfits,
            plan occasion countdowns, build complete looks, try blouse & colour tools, compare fabrics,
            and store your private fit measurements.
        </div>
        """,
        unsafe_allow_html=True,
    )

    lang_col1, lang_col2 = st.columns([2.2, 1])
    with lang_col1:
        studio_section = st.selectbox(
            "Choose a Style Studio Experience",
            [
                "👗 1. My Digital Wardrobe",
                "🎨 2. Match My Outfit",
                "📅 3. Occasion Countdown Stylist",
                "✨ 4. One Dress – Many Looks",
                "🧺 5. Smart Fabric Care Guide",
                "🪡 6. Personal Designer Consultation",
                "🎁 7. Smart Gift Finder",
                "📏 8. My Fit Profile",
                "👑 9. AI Complete Look Creator",
                "🪞 10. Virtual Try-On Studio",
                "✂️ 11. Blouse Design Studio",
                "🌈 12. Colour Harmony Scanner",
                "🧵 13. Fabric Intelligence",
            ],
            key="style_studio_section",
        )
    with lang_col2:
        ai_language = st.selectbox(
            "AI Stylist Language",
            ["English", "తెలుగు (Telugu)"],
            key="style_studio_lang",
        )

    st.divider()

    def _card(p, prefix):
        _render_product_card_compact(
            p, prefix, customer_id, valid_phone_fn,
            money_fn, colour_swatch_fn, render_product_actions_fn
        )

    # ========================================================
    # 1. MY DIGITAL WARDROBE
    # ========================================================
    if studio_section == "👗 1. My Digital Wardrobe":
        st.subheader("👗 My Digital Wardrobe")
        st.write("Upload photos of clothes you already own. AI-detected details are stored separately from your own labels.")

        if require_customer_fn():
            with st.container(border=True):
                st.markdown("**Add an Outfit to Your Wardrobe**")
                uploaded = st.file_uploader(
                    "Upload outfit photo (PNG, JPG, JPEG, WEBP · max 5 MB)",
                    type=["png", "jpg", "jpeg", "webp"],
                    key="wrd_uploader",
                )

                if uploaded is not None:
                    raw_bytes = uploaded.getvalue()
                    check = validate_image_upload(raw_bytes, uploaded.name)
                    if not check.get("success"):
                        st.error(check.get("error"))
                    else:
                        st.image(raw_bytes, caption="Preview of your uploaded outfit", width=240)
                        col_info = analyze_outfit_image(raw_bytes, uploaded.name)
                        if col_info.get("success"):
                            # Refresh default colour input whenever a NEW photo is uploaded (fixes colour mismatch)
                            upload_sig = (uploaded.name, len(raw_bytes), hash(raw_bytes[:1024]))
                            if st.session_state.get("last_wrd_upload_sig") != upload_sig:
                                st.session_state["last_wrd_upload_sig"] = upload_sig
                                st.session_state["wrd_colour"] = col_info.get("primary_colour", "Pink")

                            st.info(
                                f"🤖 **AI-Detected Colours:** {', '.join(col_info['dominant_colours'])} · "
                                f"**Category Hint:** {col_info.get('garment_hint', '')} · **Mood:** {col_info['mood']}"
                            )

                if "wrd_colour" not in st.session_state:
                    st.session_state["wrd_colour"] = ""

                w1, w2, w3 = st.columns(3)
                with w1:
                    clothing_type = st.selectbox(
                        "Customer Clothing Type",
                        ["Saree", "Kurti", "Traditional Dress", "Lehenga", "Blouse", "Dupatta", "Bottom Wear", "Other"],
                        key="wrd_type",
                    )
                with w2:
                    colour = st.text_input(
                        "Customer Confirmed Colour",
                        placeholder="Auto-filled from photo or type your colour",
                        key="wrd_colour",
                    )
                with w3:
                    title = st.text_input(
                        "Outfit Name (Optional)",
                        placeholder="e.g., Mom's Kanjeevaram",
                        key="wrd_title",
                    )

                notes = st.text_input(
                    "Description / Notes (Optional)",
                    placeholder="e.g., Gold border, festive wear",
                    key="wrd_notes",
                )

                consent = st.checkbox(
                    "I give consent to TATHVA to store this personal outfit photo privately under my mobile number profile.",
                    key="wrd_consent",
                )

                if st.button("💾 Save to My Digital Wardrobe", key="btn_save_wardrobe"):
                    if uploaded is None:
                        st.warning("Please upload a photo first.")
                    elif not consent:
                        st.error("Please tick the consent box before storing your personal photo.")
                    else:
                        res = add_wardrobe_item(
                            customer_id,
                            uploaded.getvalue(),
                            uploaded.name,
                            clothing_type,
                            colour,
                            title=title,
                            notes=notes,
                            consent_given=consent,
                        )
                        if show_result_fn(res, "Wardrobe item saved!"):
                            st.rerun()

            st.divider()
            items = get_wardrobe_items(customer_id)
            if not items:
                st.info("Your digital wardrobe is empty. Upload an outfit photo above to get started!")
            else:
                st.markdown(f"**Your Saved Wardrobe ({len(items)} item(s))**")
                cols = st.columns(3)
                for idx, item in enumerate(items):
                    iid = item["item_id"]
                    with cols[idx % 3]:
                        with st.container(border=True):
                            img_full = (BASE_DIR / item.get("image_path", "")).resolve()
                            if img_full.exists():
                                st.image(str(img_full), use_container_width=True)
                            st.markdown(f"**{item.get('title', 'Outfit')}**")
                            st.caption(f"✍️ Customer label: {item.get('clothing_type')} · Colour: {item.get('colour')}")
                            ai_det = item.get("ai_detected") or {}
                            if ai_det:
                                st.caption(f"🤖 AI-detected: {', '.join(ai_det.get('dominant_colours', []))} ({ai_det.get('garment_hint', '')})")
                            if item.get("notes"):
                                st.write(item["notes"])

                            with st.expander("✏️ Edit Description"):
                                ed_title = st.text_input("Name", value=item.get("title", ""), key=f"wrd_ed_t_{iid}")
                                ed_type = st.text_input("Type", value=item.get("clothing_type", ""), key=f"wrd_ed_ty_{iid}")
                                ed_col = st.text_input("Colour", value=item.get("colour", ""), key=f"wrd_ed_c_{iid}")
                                ed_notes = st.text_input("Notes", value=item.get("notes", ""), key=f"wrd_ed_n_{iid}")
                                if st.button("Save Changes", key=f"wrd_ed_btn_{iid}"):
                                    ures = update_wardrobe_item(customer_id, iid, ed_title, ed_type, ed_col, ed_notes)
                                    if show_result_fn(ures, "Updated!"):
                                        st.rerun()

                            del_confirm = st.checkbox("Confirm delete", key=f"wrd_del_chk_{iid}")
                            if st.button(
                                "🗑️ Delete",
                                key=f"wrd_del_btn_{iid}",
                                disabled=not del_confirm,
                                use_container_width=True,
                            ):
                                del_res = delete_wardrobe_item(customer_id, iid, confirmed=del_confirm)
                                show_result_fn(del_res, "Wardrobe item deleted.")
                                st.rerun()

                st.divider()
                if st.button("✨ Recommend Matching TATHVA Products for My Wardrobe", use_container_width=True):
                    with st.spinner("Matching your wardrobe against TATHVA's catalogue..."):
                        rec = recommend_catalogue_for_wardrobe(customer_id, language=ai_language)
                    if rec.get("success"):
                        st.session_state["wrd_rec_result"] = rec
                    else:
                        st.error(rec.get("error", "Could not generate wardrobe recommendations."))

                wrd_rec = st.session_state.get("wrd_rec_result")
                if wrd_rec:
                    st.markdown(wrd_rec.get("advice", ""))
                    rec_prods = wrd_rec.get("recommended_products") or []
                    if rec_prods:
                        st.markdown("**Catalogue Matches Available to Shop:**")
                        rcols = st.columns(min(3, len(rec_prods)))
                        for i, p in enumerate(rec_prods):
                            with rcols[i]:
                                _card(p, f"wrd_rec_{i}")

    # ========================================================
    # 2. MATCH MY OUTFIT (RANKED BEST MATCHES & ALTERNATIVES)
    # ========================================================
    elif studio_section == "🎨 2. Match My Outfit":
        st.subheader("🎨 Match My Outfit")
        st.write(
            "Upload a saree or dress photo. TATHVA analyses visible colours, ranks Best Matches separately "
            "from Alternative Looks, displays actual catalogue photos, and suggests accessories."
        )

        m_photo = st.file_uploader(
            "Upload saree or dress photo (PNG, JPG, JPEG, WEBP · max 5 MB)",
            type=["png", "jpg", "jpeg", "webp"],
            key="match_uploader",
        )
        mc1, mc2, mc3 = st.columns(3)
        with mc1:
            m_type = st.selectbox(
                "Outfit Type",
                ["Saree", "Anarkali / Traditional Dress", "Kurti", "Lehenga", "Other"],
                key="match_type",
            )
        with mc2:
            m_occ = st.selectbox(
                "Occasion",
                ["Wedding / Festive", "Reception / Evening", "Casual / Daytime", "Office Ethnic"],
                key="match_occ",
            )
        with mc3:
            m_notes = st.text_input("Optional styling note", placeholder="e.g., Zari border", key="match_notes")

        if m_photo is not None:
            raw_m = m_photo.getvalue()
            valid_m = validate_image_upload(raw_m, m_photo.name)
            if not valid_m.get("success"):
                st.error(valid_m.get("error"))
            else:
                st.image(raw_m, caption="Uploaded outfit preview", width=260)
                if st.button("🎨 Analyse Colours & Find Ranked Matches", key="btn_match_outfit", use_container_width=True):
                    with st.spinner("Analysing outfit colours and ranking TATHVA matches..."):
                        m_res = match_uploaded_outfit(
                            raw_m,
                            m_photo.name,
                            garment_type=m_type,
                            occasion=m_occ,
                            notes=m_notes,
                            language=ai_language,
                        )
                    if m_res.get("success"):
                        st.session_state["match_outfit_res"] = m_res
                    else:
                        st.error(m_res.get("error", "Could not analyze outfit."))

        m_res = st.session_state.get("match_outfit_res")
        if m_res:
            analysis = m_res.get("analysis", {})
            swatches = " ".join(
                f"<span class='category-pill'><span class='colour-dot' style='background:{c['hex']};'></span>{c['name']}</span>"
                for c in analysis.get("hex_palette", [])
            )
            st.markdown(
                f"<div class='couture-card'><strong>🤖 AI-Detected Colours:</strong> {swatches}<br>"
                f"<small>Garment Silhouette Hint: {analysis.get('garment_hint', '')} · Style Mood: {analysis.get('mood', '')}</small></div>",
                unsafe_allow_html=True,
            )
            st.markdown(m_res.get("advice", ""))

            best = m_res.get("best_matches") or []
            if best:
                st.markdown("### 🏆 Best Catalogue Matches (Available at TATHVA)")
                bcols = st.columns(min(3, len(best)))
                for i, entry in enumerate(best):
                    with bcols[i]:
                        st.success(f"Why it works: {entry['match_reason']}")
                        _card(entry["product"], f"match_best_{i}")

            alts = m_res.get("alternative_looks") or []
            if alts:
                st.markdown("### ✨ Alternative Catalogue Looks")
                acols = st.columns(min(3, len(alts)))
                for i, entry in enumerate(alts):
                    with acols[i]:
                        st.caption(f"Styling angle: {entry['match_reason']}")
                        _card(entry["product"], f"match_alt_{i}")

    # ========================================================
    # 3. OCCASION COUNTDOWN STYLIST
    # ========================================================
    elif studio_section == "📅 3. Occasion Countdown Stylist":
        st.subheader("📅 Occasion Countdown Stylist")
        st.write("Plan weddings, receptions, engagements, festivals, parties, office events, or casual outings.")

        if require_customer_fn():
            editing_id = st.session_state.get("editing_occ_plan_id")
            existing_plans = get_occasion_plans(customer_id)
            editing_plan = next((p for p in existing_plans if p.get("plan_id") == editing_id), None)

            with st.container(border=True):
                st.markdown("**Edit Occasion Plan**" if editing_plan else "**Create New Occasion Plan**")
                oc1, oc2, oc3 = st.columns(3)
                with oc1:
                    occ_presets = ["Wedding", "Reception", "Engagement", "Festival", "Party", "Office Event", "Casual Outing", "Custom..."]
                    occ_choice = st.selectbox("Occasion Category", occ_presets, key="occ_preset")
                    occ_custom = st.text_input(
                        "Occasion Name",
                        value=editing_plan.get("occasion", "") if editing_plan else "",
                        placeholder="e.g., Sister's Haldi or Diwali",
                        key="occ_type_in",
                    )
                    occ_type = occ_custom.strip() or ("" if occ_choice == "Custom..." else occ_choice)
                with oc2:
                    default_dt = (
                        date.fromisoformat(editing_plan["occasion_date"])
                        if editing_plan and editing_plan.get("occasion_date")
                        else date.today() + timedelta(days=14)
                    )
                    occ_date = st.date_input("Occasion Date", value=default_dt, key="occ_date_in")
                with oc3:
                    occ_budget = st.number_input(
                        "Budget (₹)",
                        min_value=500,
                        max_value=500000,
                        value=int(editing_plan.get("budget", 4500)) if editing_plan else 4500,
                        step=500,
                        key="occ_budget_in",
                    )
                occ_notes = st.text_input(
                    "Style Preferences / Notes (Optional)",
                    value=editing_plan.get("notes", "") if editing_plan else "",
                    placeholder="e.g., Prefer royal blue or festive pink",
                    key="occ_notes_in",
                )

                b_save, b_cancel = st.columns([2, 1])
                with b_save:
                    btn_label = "💾 Update Occasion Plan" if editing_plan else "✨ Generate & Save Occasion Plan"
                    if st.button(btn_label, key="btn_save_occ_plan", use_container_width=True):
                        with st.spinner("Preparing countdown and outfit plan..."):
                            if editing_plan:
                                res = update_occasion_plan(
                                    customer_id,
                                    editing_plan["plan_id"],
                                    occ_type,
                                    occ_date.isoformat(),
                                    occ_budget,
                                    notes=occ_notes,
                                    language=ai_language,
                                )
                            else:
                                res = create_occasion_plan(
                                    customer_id,
                                    occ_type,
                                    occ_date.isoformat(),
                                    occ_budget,
                                    notes=occ_notes,
                                    language=ai_language,
                                )
                        if show_result_fn(res, "Occasion plan saved!"):
                            st.session_state["editing_occ_plan_id"] = None
                            st.rerun()
                with b_cancel:
                    if editing_plan and st.button("Cancel Edit", use_container_width=True):
                        st.session_state["editing_occ_plan_id"] = None
                        st.rerun()

            st.divider()
            plans = get_occasion_plans(customer_id)
            if not plans:
                st.info("No occasion plans saved yet. Create one above to start your countdown!")
            else:
                st.markdown(f"**Your Saved Occasion Plans ({len(plans)})**")
                all_prods = {p["id"]: p for p in safe_load_products_fn()}
                for plan in plans:
                    cd = calculate_countdown(plan.get("occasion_date", ""))
                    cd_label = cd["label"] if cd else plan.get("occasion_date", "")
                    with st.container(border=True):
                        top_l, top_r = st.columns([3, 1])
                        with top_l:
                            st.markdown(f"### 🎉 {plan.get('occasion', 'Occasion')}")
                            st.markdown(
                                f"<span class='category-pill'>📅 {plan.get('occasion_date')}</span> "
                                f"<span class='stock-pill'>⏳ {cd_label}</span> "
                                f"<span class='category-pill'>💰 Budget: {money_fn(plan.get('budget', 0))}</span>",
                                unsafe_allow_html=True,
                            )
                        with top_r:
                            if st.button("✏️ Edit", key=f"occ_edit_{plan['plan_id']}", use_container_width=True):
                                st.session_state["editing_occ_plan_id"] = plan["plan_id"]
                                st.rerun()
                            del_occ_ok = st.checkbox("Confirm delete", key=f"occ_del_chk_{plan['plan_id']}")
                            if st.button(
                                "🗑️ Delete",
                                key=f"occ_del_btn_{plan['plan_id']}",
                                disabled=not del_occ_ok,
                                use_container_width=True,
                            ):
                                d_res = delete_occasion_plan(customer_id, plan["plan_id"], confirmed=del_occ_ok)
                                show_result_fn(d_res, "Plan deleted.")
                                st.rerun()

                        st.markdown(plan.get("styling_advice", ""))
                        rec_ids = plan.get("recommended_product_ids", [])
                        matched_prods = [all_prods[pid] for pid in rec_ids if pid in all_prods]
                        if matched_prods:
                            pcols = st.columns(min(3, len(matched_prods)))
                            for idx, p in enumerate(matched_prods):
                                with pcols[idx]:
                                    _card(p, f"occ_{plan['plan_id']}_{idx}")

    # ========================================================
    # 4. ONE DRESS – MANY LOOKS
    # ========================================================
    elif studio_section == "✨ 4. One Dress – Many Looks":
        st.subheader("✨ One Dress – Many Looks")
        st.write("Select any TATHVA catalogue piece to generate Wedding, Reception, Party, Traditional, and Modern looks.")

        products = safe_load_products_fn()
        if not products:
            st.info("Your product catalogue is empty.")
        else:
            prod_names = [p["name"] for p in products]
            selected_name = st.selectbox("Select a TATHVA Catalogue Product", prod_names, key="many_looks_prod")
            selected_prod = next(p for p in products if p["name"] == selected_name)

            _card(selected_prod, "many_looks_selected")

            if st.button("✨ Generate Multiple Occasion Looks", use_container_width=True):
                with st.spinner("Designing multiple styling looks..."):
                    looks_res = generate_many_looks(selected_name, language=ai_language)
                if looks_res.get("success"):
                    st.session_state["many_looks_res"] = looks_res
                else:
                    st.error(looks_res.get("error", "Could not generate looks."))

            looks_res = st.session_state.get("many_looks_res")
            if looks_res and looks_res.get("product", {}).get("name") == selected_name:
                st.info(looks_res.get("disclaimer", ""))
                st.markdown(looks_res.get("looks_markdown", ""))

    # ========================================================
    # 5. SMART FABRIC CARE GUIDE
    # ========================================================
    elif studio_section == "🧺 5. Smart Fabric Care Guide":
        st.subheader("🧺 Smart Fabric Care Guide")
        st.write(
            "View washing, drying, ironing, and storage guidance based strictly on verified catalogue fabric details."
        )

        products = safe_load_products_fn()
        if not products:
            st.info("Your product catalogue is empty.")
        else:
            prod_names = [p["name"] for p in products]
            care_prod_name = st.selectbox("Select a Product for Care Instructions", prod_names, key="care_prod")

            if st.button("🧺 Show Fabric Care Guide", use_container_width=True):
                with st.spinner("Checking catalogue fabric details..."):
                    care_res = generate_fabric_care_guide(care_prod_name, language=ai_language)
                if care_res.get("success"):
                    st.session_state["fabric_care_res"] = care_res
                else:
                    st.error(care_res.get("error", "Could not generate fabric care guide."))

            care_res = st.session_state.get("fabric_care_res")
            if care_res and care_res.get("product", {}).get("name") == care_prod_name:
                if care_res.get("fabric_found"):
                    st.success(f"Catalogue Fabric: **{care_res.get('fabric_label')}**")
                else:
                    st.warning("Fabric composition is not specified by the seller for this item (no guessing applied).")
                st.markdown(care_res.get("guide_markdown", ""))

    # ========================================================
    # 6. PERSONAL DESIGNER CONSULTATION
    # ========================================================
    elif studio_section == "🪡 6. Personal Designer Consultation":
        st.subheader("🪡 Personal Designer Consultation")
        st.write("Submit custom design requirements, preferred fabric, colour, size, budget, contact details, and an optional reference photo.")

        if require_customer_fn():
            with st.container(border=True):
                c1, c2 = st.columns(2)
                with c1:
                    cons_occ = st.text_input("Occasion", placeholder="e.g., Engagement, Bridal", key="cons_occ")
                    cons_fab = st.text_input("Preferred Fabric", placeholder="e.g., Banarasi Silk, Organza", key="cons_fab")
                    cons_colours = st.text_input("Preferred Colours", placeholder="e.g., Royal Wine and Antique Gold", key="cons_colours")
                with c2:
                    cons_size = st.selectbox("Size", ["XS", "S", "M", "L", "XL", "XXL", "Free Size", "Custom Measurements"], key="cons_size")
                    cons_budget = st.number_input("Budget (₹)", min_value=1000, max_value=500000, value=6000, step=500, key="cons_budget")
                    cons_contact = st.text_input("Contact Details (Phone / Preferred Time)", value=customer_id, key="cons_contact")

                cons_reqs = st.text_area(
                    "Design Description & Requirements",
                    placeholder="Describe silhouette, sleeve style, embroidery level, or draping preferences...",
                    key="cons_reqs",
                )
                cons_ref = st.file_uploader(
                    "Reference Photo (Optional · PNG, JPG, JPEG, WEBP · max 5 MB)",
                    type=["png", "jpg", "jpeg", "webp"],
                    key="cons_ref_img",
                )
                if cons_ref is not None:
                    st.image(cons_ref.getvalue(), width=180)

                if st.button("📩 Submit Consultation Request", use_container_width=True):
                    res = submit_consultation_request(
                        customer_id,
                        cons_reqs,
                        cons_colours,
                        cons_size,
                        cons_budget,
                        occasion=cons_occ,
                        preferred_fabric=cons_fab,
                        contact_details=cons_contact,
                        ref_file_bytes=cons_ref.getvalue() if cons_ref else None,
                        ref_filename=cons_ref.name if cons_ref else "",
                    )
                    if show_result_fn(res, "Consultation request submitted!"):
                        st.rerun()

            st.divider()
            reqs = get_consultations(customer_id)
            if not reqs:
                st.info("You have not submitted any designer consultation requests yet.")
            else:
                st.markdown(f"**Your Consultation Requests ({len(reqs)})**")
                for r in reqs:
                    with st.container(border=True):
                        col_l, col_r = st.columns([3, 1])
                        with col_l:
                            st.markdown(f"### Request `{r['request_id']}`")
                            st.markdown(f"<span class='stock-pill'>📌 Status: {r.get('status')}</span>", unsafe_allow_html=True)
                            st.write(
                                f"**Fabric:** {r.get('preferred_fabric') or 'Any'} · "
                                f"**Colours:** {r.get('preferred_colours')} · **Size:** {r.get('size')} · "
                                f"**Budget:** {money_fn(r.get('budget', 0))}"
                            )
                            if r.get("occasion"):
                                st.write(f"**Occasion:** {r['occasion']}")
                            st.write(f"**Contact:** {r.get('contact_details', customer_id)}")
                            st.write(f"**Requirements:** {r.get('requirements')}")
                            ref_p = r.get("reference_image_path", "")
                            if ref_p and (BASE_DIR / ref_p).resolve().exists():
                                st.image(str((BASE_DIR / ref_p).resolve()), width=160)
                        with col_r:
                            del_c_ok = st.checkbox("Confirm cancel", key=f"cons_del_chk_{r['request_id']}")
                            if st.button(
                                "🗑️ Cancel Request",
                                key=f"cons_del_btn_{r['request_id']}",
                                disabled=not del_c_ok,
                                use_container_width=True,
                            ):
                                d_res = delete_consultation_request(
                                    customer_id, r["request_id"], confirmed=del_c_ok
                                )
                                show_result_fn(d_res, "Consultation request cancelled.")
                                st.rerun()

    # ========================================================
    # 7. SMART GIFT FINDER
    # ========================================================
    elif studio_section == "🎁 7. Smart Gift Finder":
        st.subheader("🎁 Smart Gift Finder")
        st.write("Discover real TATHVA catalogue gifts tailored to recipient, occasion, budget, style, and colour preferences.")

        g1, g2, g3 = st.columns(3)
        with g1:
            g_rec = st.selectbox("Recipient", ["Mother", "Sister", "Bride", "Friend", "Colleague", "Other"], key="gift_rec")
            g_occ = st.selectbox(
                "Gift Occasion",
                ["Birthday", "Wedding", "Anniversary", "Festival / Diwali / Sankranti", "Thank You", "Other"],
                key="gift_occ",
            )
        with g2:
            g_budget = st.number_input("Gift Budget (₹)", min_value=500, max_value=500000, value=3500, step=500, key="gift_budget")
            g_col = st.text_input("Colour Preference (Optional)", placeholder="e.g., Pink, Royal Blue, Green", key="gift_col")
        with g3:
            g_pref = st.text_input("Style Preference (Optional)", placeholder="e.g., Saree, Everyday Kurti, Anarkali", key="gift_pref")

        g_msg = st.text_area(
            "Gift Message Card Note (Optional)",
            placeholder="Write a warm personal note to preview on the gift card...",
            key="gift_msg",
        )

        if st.button("🎁 Find Perfect Catalogue Gifts", use_container_width=True):
            with st.spinner("Finding real catalogue gifts within your budget..."):
                g_res = find_smart_gifts(
                    g_occ,
                    g_budget,
                    recipient=g_rec,
                    recipient_preference=g_pref,
                    colour_preference=g_col,
                    gift_message=g_msg,
                    language=ai_language,
                )
            if g_res.get("success"):
                st.session_state["smart_gift_res"] = g_res
            else:
                st.error(g_res.get("error", "Could not find gifts."))

        g_res = st.session_state.get("smart_gift_res")
        if g_res:
            if g_res.get("gift_message"):
                st.markdown(
                    f"""
                    <div class="couture-card">
                        <span class="category-pill">🎁 Gift Card Preview (For {g_res.get('recipient', 'Recipient')})</span>
                        <p style="font-style:italic; font-size:15px; margin-top:10px;">“{g_res['gift_message']}”</p>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
            st.markdown(g_res.get("recommendation_text", ""))
            eligible = g_res.get("eligible_products") or []
            if eligible:
                st.markdown("**Available Catalogue Gifts Within Budget:**")
                gcols = st.columns(min(3, len(eligible)))
                for idx, p in enumerate(eligible):
                    with gcols[idx]:
                        _card(p, f"gift_{idx}")

    # ========================================================
    # 8. MY FIT PROFILE
    # ========================================================
    elif studio_section == "📏 8. My Fit Profile":
        st.subheader("📏 My Fit Profile")
        st.write("Optionally save your personal clothing sizes and measurements. Stored privately under your mobile number only.")

        if require_customer_fn():
            saved_fit = get_fit_profile(customer_id)
            if saved_fit:
                st.success("Your private fit profile is loaded below. Only your active mobile number can view or edit it.")
            else:
                st.info("No fit profile saved yet. All measurement fields are optional.")

            size_options = ["", "XS", "S", "M", "L", "XL", "XXL", "Free Size"]
            fit_options = ["Regular Fit", "Tailored / Fitted", "Relaxed / Comfort Fit"]

            with st.container(border=True):
                fc1, fc2 = st.columns(2)
                with fc1:
                    cur_size = saved_fit.get("preferred_size", "")
                    pref_size = st.selectbox(
                        "Preferred Size",
                        size_options,
                        index=size_options.index(cur_size) if cur_size in size_options else 0,
                        key="fit_size",
                    )
                    bust = st.number_input("Bust (inches, optional)", min_value=0.0, max_value=60.0, value=float(saved_fit.get("bust_in") or 0.0), step=0.5, key="fit_bust")
                    hip = st.number_input("Hip (inches, optional)", min_value=0.0, max_value=65.0, value=float(saved_fit.get("hip_in") or 0.0), step=0.5, key="fit_hip")
                    height = st.number_input("Height (cm, optional)", min_value=0.0, max_value=210.0, value=float(saved_fit.get("height_cm") or 0.0), step=1.0, key="fit_height")
                with fc2:
                    cur_fit = saved_fit.get("fit_preference", "Regular Fit")
                    fit_pref = st.selectbox(
                        "Fit Preference",
                        fit_options,
                        index=fit_options.index(cur_fit) if cur_fit in fit_options else 0,
                        key="fit_pref",
                    )
                    waist = st.number_input("Waist (inches, optional)", min_value=0.0, max_value=56.0, value=float(saved_fit.get("waist_in") or 0.0), step=0.5, key="fit_waist")
                    shoulder = st.number_input("Shoulder (inches, optional)", min_value=0.0, max_value=24.0, value=float(saved_fit.get("shoulder_in") or 0.0), step=0.5, key="fit_shoulder")
                    kurti_len = st.number_input("Preferred Kurti Length (inches, optional)", min_value=0.0, max_value=62.0, value=float(saved_fit.get("kurti_length_in") or 0.0), step=0.5, key="fit_klen")

                fit_notes = st.text_input(
                    "Personal Fit Notes (Optional)",
                    value=saved_fit.get("notes", ""),
                    placeholder="e.g., Prefer 3/4th sleeves and comfortable armhole",
                    key="fit_notes",
                )

                if st.button("💾 Save / Update My Fit Profile", use_container_width=True):
                    f_res = save_fit_profile(
                        customer_id,
                        preferred_size=pref_size,
                        bust_in=bust,
                        waist_in=waist,
                        hip_in=hip,
                        shoulder_in=shoulder,
                        height_cm=height,
                        kurti_length_in=kurti_len,
                        fit_preference=fit_pref,
                        notes=fit_notes,
                    )
                    if show_result_fn(f_res, "Fit profile saved!"):
                        st.rerun()

            if saved_fit:
                with st.expander("Danger Zone — Delete My Fit Profile"):
                    del_fit_ok = st.checkbox(
                        "I confirm I want to permanently delete my saved measurements and fit profile.",
                        key="fit_del_chk",
                    )
                    if st.button("🗑️ Delete My Fit Profile", disabled=not del_fit_ok):
                        del_res = delete_fit_profile(customer_id, confirmed=del_fit_ok)
                        if show_result_fn(del_res, "Fit profile deleted."):
                            st.rerun()

    # ========================================================
    # 9–13. COMPLETE LOOK, VIRTUAL TRY-ON, BLOUSE, COLOUR, FABRIC
    # ========================================================
    else:
        render_studio_plus_section(
            studio_section,
            ai_language=ai_language,
            customer_id=customer_id,
            valid_phone_fn=valid_phone_fn,
            require_customer_fn=require_customer_fn,
            safe_load_products_fn=safe_load_products_fn,
            money_fn=money_fn,
            colour_swatch_fn=colour_swatch_fn,
            show_result_fn=show_result_fn,
            render_card_fn=_card,
        )

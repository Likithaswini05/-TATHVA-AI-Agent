import streamlit as st

from tools.product_schema import DEFAULT_SIZE_CHART
from tools.studio_plus_tool import (
    COLOUR_HARMONY_MAP,
    FABRIC_REFERENCE_PROFILES,
    check_tryon_service_status,
    compare_general_fabrics,
    create_complete_look,
    generate_blouse_design_spec,
    get_product_fabric_comparison_row,
    run_virtual_tryon,
    scan_colour_harmony,
)
from tools.style_studio_tool import (
    BASE_DIR,
    submit_consultation_request,
    validate_image_upload,
)


def _blouse_svg_preview(front_neck, back_neck, blouse_colour):
    fill_map = {
        "Royal Wine": "#6D1748",
        "Vibrant Pink": "#E94E91",
        "Antique Gold": "#D6A63C",
        "Peacock Teal": "#087E78",
        "Warm Ivory": "#F5EFE6",
        "Royal Blue": "#1E3A8A",
        "Emerald Green": "#047857",
        "Black": "#222222",
    }
    fill = fill_map.get(blouse_colour, "#6D1748")
    return f"""
    <svg width="260" height="150" viewBox="0 0 260 150" xmlns="http://www.w3.org/2000/svg">
      <rect x="4" y="4" width="120" height="142" rx="12" fill="#FFFDF9" stroke="#D6A63C" stroke-width="1.5"/>
      <text x="64" y="22" font-size="11" text-anchor="middle" fill="#000000" font-weight="600">Front ({front_neck[:12]})</text>
      <path d="M28 40 L48 34 L64 62 L80 34 L100 40 L108 74 L94 78 L92 122 L36 122 L34 78 L20 74 Z" fill="{fill}" stroke="#000" stroke-width="1.2"/>
      <rect x="136" y="4" width="120" height="142" rx="12" fill="#FFFDF9" stroke="#D6A63C" stroke-width="1.5"/>
      <text x="196" y="22" font-size="11" text-anchor="middle" fill="#000000" font-weight="600">Back ({back_neck[:12]})</text>
      <path d="M160 40 L176 34 L196 76 L216 34 L232 40 L240 74 L226 78 L224 122 L168 122 L166 78 L152 74 Z" fill="{fill}" stroke="#000" stroke-width="1.2"/>
    </svg>
    """


def render_studio_plus_section(
    section_name,
    *,
    ai_language,
    customer_id,
    valid_phone_fn,
    require_customer_fn,
    safe_load_products_fn,
    money_fn,
    colour_swatch_fn,
    show_result_fn,
    render_card_fn,
):
    products = safe_load_products_fn()

    # ========================================================
    # PHASE 7: AI COMPLETE LOOK CREATOR
    # ========================================================
    if section_name == "👑 9. AI Complete Look Creator":
        st.subheader("👑 AI Complete Look Creator")
        st.write(
            "Build a head-to-toe Indian couture look — main outfit, blouse, jewellery, footwear, handbag, hairstyle, and makeup."
        )

        src_mode = st.radio(
            "Choose Starting Point",
            ["Select a TATHVA Catalogue Product", "Upload Your Outfit Photo"],
            horizontal=True,
            key="cl_mode",
        )
        occ = st.selectbox(
            "Occasion",
            ["Wedding / Muhurtham", "Reception / Sangeet", "Festival / Puja", "Party / Evening", "Office Ethnic"],
            key="cl_occ",
        )

        sel_prod = None
        up_photo = None
        if src_mode == "Select a TATHVA Catalogue Product":
            if products:
                sel_prod = st.selectbox("Select TATHVA Product", [p["name"] for p in products], key="cl_prod")
            else:
                st.info("No products in catalogue.")
        else:
            up_photo = st.file_uploader("Upload Outfit Photo", type=["png", "jpg", "jpeg", "webp"], key="cl_upload")
            if up_photo is not None:
                chk = validate_image_upload(up_photo.getvalue(), up_photo.name)
                if chk.get("success"):
                    st.image(up_photo.getvalue(), width=220)
                else:
                    st.error(chk.get("error"))
                    up_photo = None

        if st.button("👑 Create Complete Look Plan", use_container_width=True):
            with st.spinner("Curating your complete look moodboard..."):
                res = create_complete_look(
                    product_name=sel_prod,
                    file_bytes=up_photo.getvalue() if up_photo else None,
                    filename=up_photo.name if up_photo else None,
                    occasion=occ,
                    language=ai_language,
                )
            if res.get("success"):
                st.session_state["cl_result"] = res
            else:
                st.error(res.get("error", "Could not create look."))

        res = st.session_state.get("cl_result")
        if res:
            pal = res.get("palette_info", {})
            st.markdown(
                f"""
                <div class="couture-card">
                    <span class="category-pill">🎨 Visual Moodboard Palette</span>
                    <p style="margin-top:8px;"><strong>Primary Tone:</strong> {', '.join(res.get('target_colours', []))}</p>
                    <p><strong>Complementary Colours:</strong> {', '.join(pal.get('complementary', []))}</p>
                    <p><strong>Jewellery Direction (External AI Idea):</strong> {pal.get('jewellery', '')}</p>
                    <p><strong>Footwear & Handbag (External AI Idea):</strong> {pal.get('accessories', '')}</p>
                </div>
                """,
                unsafe_allow_html=True,
            )
            st.markdown(res.get("plan_markdown", ""))
            in_stock = res.get("in_stock_catalogue_products") or []
            if in_stock:
                st.markdown("**Available In-Stock at TATHVA:**")
                cols = st.columns(min(3, len(in_stock)))
                for i, p in enumerate(in_stock):
                    with cols[i]:
                        render_card_fn(p, f"cl_cat_{i}")

    # ========================================================
    # PHASE 8: VIRTUAL TRY-ON STUDIO
    # ========================================================
    elif section_name == "🪞 10. Virtual Try-On Studio":
        st.subheader("🪞 Virtual Try-On Studio")
        st.write("Preview how an outfit look might appear (illustrative AI preview when an image-generation API is configured).")

        status = check_tryon_service_status()
        if not status["configured"]:
            st.warning(status["reason"])

        if not products:
            st.info("No catalogue outfits available.")
            return

        sel_outfit = st.selectbox("Select Real TATHVA Outfit", [p["name"] for p in products], key="tryon_prod")
        try_photo = st.file_uploader(
            "Upload Your Photo (PNG, JPG, JPEG, WEBP · max 5 MB)",
            type=["png", "jpg", "jpeg", "webp"],
            key="tryon_uploader",
        )
        consent = st.checkbox(
            "I give explicit consent to process my photo for Virtual Try-On only. "
            "I understand TATHVA will not permanently store or share this photo and AI previews do not guarantee exact fit, size, or fabric appearance.",
            key="tryon_consent",
        )

        if try_photo is not None:
            chk = validate_image_upload(try_photo.getvalue(), try_photo.name)
            if not chk.get("success"):
                st.error(chk.get("error"))
            else:
                st.session_state["tryon_temp_photo"] = (try_photo.getvalue(), try_photo.name)

        temp_photo = st.session_state.get("tryon_temp_photo")
        if temp_photo:
            c_img, c_act = st.columns([1.2, 1])
            with c_img:
                st.image(temp_photo[0], caption="Your temporary photo (not saved permanently)", width=240)
            with c_act:
                if st.button("🗑️ Delete Uploaded Photo", use_container_width=True):
                    st.session_state.pop("tryon_temp_photo", None)
                    st.session_state.pop("tryon_result", None)
                    st.rerun()
                if st.button("🪞 Generate Try-On Preview", use_container_width=True):
                    res = run_virtual_tryon(temp_photo[0], temp_photo[1], sel_outfit, consent_given=consent)
                    st.session_state["tryon_result"] = res

        t_res = st.session_state.get("tryon_result")
        if t_res and not t_res.get("success"):
            st.error(t_res.get("error", "Virtual Try-On is currently unavailable."))

    # ========================================================
    # PHASE 9: BLOUSE DESIGN STUDIO
    # ========================================================
    elif section_name == "✂️ 11. Blouse Design Studio":
        st.subheader("✂️ Blouse Design Studio")
        st.write("Customize your blouse necklines, sleeves, embroidery, and submit a custom tailoring request.")

        b1, b2, b3 = st.columns(3)
        with b1:
            front_neck = st.selectbox("Front Neck Pattern", ["Sweetheart", "Boat Neck", "V-Neck", "Round Classic", "Square Cut", "Princess Collar"], key="bl_front")
            back_neck = st.selectbox("Back Neck Pattern", ["Deep U-Back with Dori", "Keyhole Back", "Potli Button Back", "Sheer Net Back", "Square Back"], key="bl_back")
            blouse_col = st.selectbox("Blouse Colour Match", ["Royal Wine", "Vibrant Pink", "Antique Gold", "Peacock Teal", "Warm Ivory", "Royal Blue", "Emerald Green", "Black"], key="bl_col")
        with b2:
            sleeve_len = st.selectbox("Sleeve Length", ["Sleeveless", "Short Sleeve", "Elbow Length", "3/4th Sleeve", "Full Sleeve"], key="bl_slen")
            sleeve_style = st.selectbox("Sleeve Style", ["Plain Fitted", "Puff Sleeve", "Ruffle / Bell", "Zari Border Cuff", "Sheer Embroidered"], key="bl_sstyle")
            fabric_choice = st.selectbox("Suggested Blouse Fabric", ["Raw Silk", "Brocade Silk", "Velvet", "Cotton Silk", "Organza / Net Sleeves"], key="bl_fab")
        with b3:
            border_design = st.selectbox("Border Design", ["Kanjeevaram Zari Border", "Scalloped Cutwork", "Mirror Lace Trim", "Minimal Piping"], key="bl_border")
            embroidery_style = st.selectbox("Embroidery Style", ["Maggam / Zardosi", "Aari Thread Work", "Mirror & Sequins", "Plain Solid"], key="bl_emb")
            paired_prod = st.selectbox("Pair With TATHVA Outfit (Optional)", ["None"] + [p["name"] for p in products], key="bl_pair")

        st.markdown(_blouse_svg_preview(front_neck, back_neck, blouse_col), unsafe_allow_html=True)

        if st.button("✨ Generate Blouse Tailoring Notes", use_container_width=True):
            with st.spinner("Preparing custom blouse blueprint..."):
                spec = generate_blouse_design_spec(
                    front_neck=front_neck,
                    back_neck=back_neck,
                    sleeve_length=sleeve_len,
                    sleeve_style=sleeve_style,
                    border_design=border_design,
                    embroidery_style=embroidery_style,
                    blouse_colour=blouse_col,
                    fabric_choice=fabric_choice,
                    paired_product_name="" if paired_prod == "None" else paired_prod,
                    language=ai_language,
                )
            st.session_state["blouse_spec_res"] = spec

        if st.session_state.get("blouse_spec_res"):
            st.markdown(st.session_state["blouse_spec_res"].get("notes_markdown", ""))

        st.divider()
        st.markdown("**Submit as Custom Blouse Request**")
        if require_customer_fn():
            bl_size = st.selectbox("Size", ["XS", "S", "M", "L", "XL", "Custom Fit Profile"], key="bl_req_size")
            bl_budget = st.number_input("Estimated Budget (₹)", min_value=500, max_value=100000, value=2500, step=250, key="bl_req_budget")
            if st.button("📩 Submit Custom Blouse Request", use_container_width=True):
                req_desc = (
                    f"Custom Blouse: Front {front_neck}, Back {back_neck}, {sleeve_len} ({sleeve_style}), "
                    f"Border: {border_design}, Embroidery: {embroidery_style}, Paired: {paired_prod}"
                )
                r = submit_consultation_request(
                    customer_id,
                    req_desc,
                    blouse_col,
                    bl_size,
                    bl_budget,
                    occasion="Custom Blouse Design",
                    preferred_fabric=fabric_choice,
                )
                show_result_fn(r, "Custom blouse request submitted!")

    # ========================================================
    # PHASE 10: COLOUR HARMONY SCANNER
    # ========================================================
    elif section_name == "🌈 12. Colour Harmony Scanner":
        st.subheader("🌈 Colour Harmony Scanner")
        st.write("Detect colours from a photo or pick a colour manually to discover harmonious palettes and matching TATHVA products.")

        c_up, c_man = st.columns(2)
        with c_up:
            ch_photo = st.file_uploader("Upload Photo for AI Colour Detection", type=["png", "jpg", "jpeg", "webp"], key="ch_photo")
            if ch_photo is not None:
                st.image(ch_photo.getvalue(), width=200)
        with c_man:
            manual_choice = st.selectbox(
                "Or Select a Colour Manually",
                ["Use AI-Detected Photo Colour", "Pink", "Royal Blue", "Green", "Wine", "Gold"],
                key="ch_manual",
            )

        if st.button("🌈 Scan Colour Harmony", use_container_width=True):
            manual_val = None if manual_choice == "Use AI-Detected Photo Colour" else manual_choice
            res = scan_colour_harmony(
                file_bytes=ch_photo.getvalue() if ch_photo else None,
                filename=ch_photo.name if ch_photo else None,
                manual_colour=manual_val,
            )
            if res.get("success"):
                st.session_state["ch_result"] = res
            else:
                st.error(res.get("error", "Could not analyze colour harmony."))

        ch_res = st.session_state.get("ch_result")
        if ch_res:
            if ch_res.get("ai_detected"):
                ai_cols = ", ".join(ch_res["ai_detected"].get("dominant_colours", []))
                st.info(f"🤖 **AI-Detected Colours from Photo:** {ai_cols}")
            if ch_res.get("manual_colour"):
                st.success(f"✍️ **Manually Selected Colour:** {ch_res['manual_colour']}")

            h = ch_res["harmony"]
            st.markdown(
                f"""
                <div class="couture-card">
                    <strong>Active Palette ({ch_res['source_label']}: {ch_res['active_colour']})</strong>
                    <p style="margin-top:8px;"><strong>Complementary Colours:</strong> {', '.join(h['complementary'])}</p>
                    <p><strong>Analogous Colours:</strong> {', '.join(h['analogous'])}</p>
                    <p><strong>Contrasting Accents:</strong> {', '.join(h['contrast'])}</p>
                    <p><strong>Recommended Jewellery:</strong> {h['jewellery']}</p>
                    <p><strong>Recommended Footwear & Handbag:</strong> {h['accessories']}</p>
                </div>
                """,
                unsafe_allow_html=True,
            )
            cat_matches = ch_res.get("catalogue_matches") or []
            if cat_matches:
                st.markdown("**Matching Products in TATHVA Catalogue:**")
                cols = st.columns(min(3, len(cat_matches)))
                for i, m in enumerate(cat_matches):
                    with cols[i]:
                        st.caption(m["match_reason"])
                        render_card_fn(m["product"], f"ch_cat_{i}")

    # ========================================================
    # PHASE 11: FABRIC INTELLIGENCE
    # ========================================================
    elif section_name == "🧵 13. Fabric Intelligence":
        st.subheader("🧵 Fabric Intelligence & Comparison")
        st.write("Compare verified TATHVA product fabric specs (showing 'Not specified by seller' when missing) or compare general textile types.")

        mode = st.radio(
            "Comparison Mode",
            ["Compare TATHVA Catalogue Products (Seller Facts Only)", "Compare General Indian Textiles (Reference Guide)"],
            horizontal=True,
            key="fab_intel_mode",
        )

        if mode.startswith("Compare TATHVA"):
            if not products:
                st.info("No products in catalogue.")
            else:
                selected = st.multiselect(
                    "Select Catalogue Products to Compare",
                    [p["name"] for p in products],
                    default=[p["name"] for p in products[:2]],
                    key="fab_prod_sel",
                )
                if selected:
                    rows = [
                        get_product_fabric_comparison_row(next(p for p in products if p["name"] == name))
                        for name in selected
                    ]
                    st.dataframe(rows, use_container_width=True, hide_index=True)
                    st.caption("Missing seller specifications are explicitly labeled 'Not specified by seller'.")
        else:
            fab_names = list(FABRIC_REFERENCE_PROFILES.keys())
            f1, f2 = st.columns(2)
            with f1:
                fa = st.selectbox("Fabric A", fab_names, index=0, key="fab_ref_a")
            with f2:
                fb = st.selectbox("Fabric B", fab_names, index=1, key="fab_ref_b")
            comp = compare_general_fabrics(fa, fb)
            if comp.get("success"):
                st.dataframe(comp["rows"], use_container_width=True, hide_index=True)
                st.caption("General textile reference guide — always verify exact product composition on the product detail page.")

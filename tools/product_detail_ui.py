import streamlit as st

from tools.cart_tool import add_to_cart
from tools.favourites_tool import add_to_favourites
from tools.offers_tool import format_rule_summary, get_active_public_offers
from tools.reviews_tool import (
    get_product_reviews_summary,
    get_verified_eligible_orders_for_product,
    submit_verified_review,
)
from tools.product_schema import (
    DEFAULT_SIZE_CHART,
    NOT_SPECIFIED,
    effective_price,
    format_measurement_value,
    get_price_display,
    get_product_completeness,
    inches_to_cm,
    normalize_product,
)
from tools.product_tool import get_similar_products
from tools.style_studio_tool import BASE_DIR as STUDIO_BASE_DIR, generate_many_looks
from tools.wishlist_tool import add_to_wishlist


def _display_val(val):
    if isinstance(val, bool):
        return "Yes" if val else "No"
    if isinstance(val, list):
        return ", ".join(str(x) for x in val if x) or NOT_SPECIFIED
    text = str(val or "").strip()
    return text if text else NOT_SPECIFIED


def render_product_gallery(product, key_prefix="pdp", preview_only=False):
    images = [
        img for img in (product.get("images") or [])
        if img.get("path") and (STUDIO_BASE_DIR / img["path"]).resolve().exists()
    ]

    if not images:
        st.markdown(
            """
            <div class="couture-card" style="text-align:center; padding:36px 20px;">
                <div style="font-size:44px;">👗</div>
                <h4 style="margin-bottom:6px;">No Seller Product Photos Uploaded Yet</h4>
                <p style="font-size:13px; margin:0;">
                    TATHVA does not display fake AI-generated images as actual product photographs.
                    The seller can upload real photos from the Admin Dashboard.
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        return

    idx_key = f"{key_prefix}_img_idx_{product.get('id')}"
    if idx_key not in st.session_state or st.session_state[idx_key] >= len(images):
        st.session_state[idx_key] = 0

    current_idx = st.session_state[idx_key]
    current_img = images[current_idx]
    img_path = str((STUDIO_BASE_DIR / current_img["path"]).resolve())

    st.markdown(
        f"<span class='category-pill'>📷 {current_img.get('label', 'Product Photo')} · Seller-Uploaded Photograph</span>",
        unsafe_allow_html=True,
    )

    zoom = st.checkbox("🔍 Zoom Image (Full Width)", key=f"{key_prefix}_zoom_{product.get('id')}")
    if zoom:
        st.image(img_path, caption=f"{product.get('name')} — {current_img.get('label', '')}", use_container_width=True)
    else:
        st.image(img_path, caption=f"{product.get('name')} — {current_img.get('label', '')}", width=440)

    if len(images) > 1:
        nav1, nav2, nav3 = st.columns([1, 2, 1])
        with nav1:
            if st.button("⬅️ Prev Photo", key=f"{key_prefix}_prev_{product.get('id')}", use_container_width=True):
                st.session_state[idx_key] = (current_idx - 1) % len(images)
                st.rerun()
        with nav2:
            st.caption(f"Photo {current_idx + 1} of {len(images)}: **{current_img.get('label', '')}**")
        with nav3:
            if st.button("Next Photo ➡️", key=f"{key_prefix}_next_{product.get('id')}", use_container_width=True):
                st.session_state[idx_key] = (current_idx + 1) % len(images)
                st.rerun()

        tcols = st.columns(min(5, len(images)))
        for i, img in enumerate(images[:5]):
            with tcols[i]:
                st.image(str((STUDIO_BASE_DIR / img["path"]).resolve()), use_container_width=True)
                if st.button(f"{i + 1}. {img.get('label', 'View')[:10]}", key=f"{key_prefix}_thumb_{product.get('id')}_{i}", use_container_width=True):
                    st.session_state[idx_key] = i
                    st.rerun()


def render_product_detail_page(
    raw_product,
    *,
    customer_id="",
    valid_phone_fn=None,
    require_customer_fn=None,
    money_fn=lambda v: f"₹{float(v):,.2f}",
    colour_swatch_fn=lambda c: "",
    show_result_fn=None,
    on_open_product_fn=None,
    on_back_fn=None,
    on_open_consultation_fn=None,
    on_add_cart_fn=None,
    on_add_wishlist_fn=None,
    on_add_favourite_fn=None,
    similar_products_fn=None,
    generate_looks_fn=None,
    offers_store=None,
    dealer_id=None,
    reviews_override=None,
    preview_mode=False,
    key_prefix="pdp",
):
    product = normalize_product(raw_product)
    pid = product.get("id", "PROD")
    basic = product["basic"]
    fabric = product["fabric"]
    meas = product["measurements"]
    design = product["design"]
    care = product["care"]
    ver = product["verification"]
    comp = get_product_completeness(product)

    if on_back_fn and not preview_mode:
        if st.button("⬅️ Back to Products", key=f"{key_prefix}_back_{pid}"):
            on_back_fn()

    # Transparency & Trust Header
    ver_badge = (
        "✅ Seller-Verified Specifications"
        if ver.get("seller_verified")
        else "📝 Seller-Provided (Pending Full Verification)"
    )
    st.markdown(
        f"""
        <div class="assistant-banner">
            <span class="stock-pill">{ver_badge}</span>
            <span class="category-pill">📊 Listing Completeness: {comp['percent']}% ({comp['completed_count']}/{comp['total_checks']})</span>
            <div style="font-size:12.5px; margin-top:8px;">
                <strong>Transparency Guide:</strong>
                ✅ Seller-Verified · 📝 Seller-Provided · 🤖 AI-Generated Styling Advice · ⚠️ {NOT_SPECIFIED}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    left, right = st.columns([1.05, 1.15])

    with left:
        render_product_gallery(product, key_prefix=key_prefix, preview_only=preview_mode)

    with right:
        st.markdown(
            f"<span class='category-pill'>{product.get('category')}</span> "
            + (f"<span class='category-pill'>{basic.get('subcategory')}</span> " if basic.get("subcategory") else "")
            + f"<span class='category-pill'>SKU: {_display_val(basic.get('sku'))}</span>",
            unsafe_allow_html=True,
        )
        st.markdown(f"## 👗 {product.get('name')}")
        st.caption(f"Brand / Designer: **{_display_val(basic.get('brand_designer'))}**")

        eff_p, orig_p, disc = get_price_display(product)
        if disc > 0 and orig_p > eff_p:
            st.markdown(
                f"<div class='price-tag'>{money_fn(eff_p)} "
                f"<span style='font-size:16px; text-decoration:line-through; opacity:0.65;'>{money_fn(orig_p)}</span> "
                f"<span class='stock-pill low'>{disc:.0f}% OFF</span></div>",
                unsafe_allow_html=True,
            )
        else:
            st.markdown(f"<div class='price-tag'>{money_fn(eff_p)}</div>", unsafe_allow_html=True)

        stock = int(product.get("stock", 0) or 0)
        if stock > 2:
            st.success(f"In Stock ({stock} available)")
        elif 0 < stock <= 2:
            st.warning(f"Low Stock — Only {stock} left!")
        else:
            st.error("Currently Out of Stock")

        active_offers = get_active_public_offers(dealer_id=dealer_id, product=product, offers_store=offers_store)
        if active_offers:
            for ofr in active_offers:
                st.info(f"🎟️ **Active Offer:** {ofr.get('title')} — {format_rule_summary(ofr)}")

        st.write(product.get("description") or NOT_SPECIFIED)

        color_vars = basic.get("color_variations") or ([product.get("color")] if product.get("color") else [])
        selected_colour = st.selectbox(
            "Colour Selection",
            color_vars or [NOT_SPECIFIED],
            key=f"{key_prefix}_col_{pid}",
        )
        st.markdown(f"{colour_swatch_fn(selected_colour)} Selected Colour: **{selected_colour}**", unsafe_allow_html=True)

        sizes = product.get("sizes") or []
        if sizes and stock > 0:
            s_col, q_col = st.columns([2, 1])
            with s_col:
                selected_size = st.selectbox("Select Size", sizes, key=f"{key_prefix}_size_{pid}")
            with q_col:
                qty = st.number_input("Quantity", min_value=1, max_value=max(1, stock), value=1, step=1, key=f"{key_prefix}_qty_{pid}")

            if not preview_mode:
                _cart_fn = on_add_cart_fn or add_to_cart
                _wish_fn = on_add_wishlist_fn or add_to_wishlist
                _fav_fn = on_add_favourite_fn or add_to_favourites
                a1, a2, a3 = st.columns([2, 1, 1])
                with a1:
                    if st.button("🛍️ Add to Cart", key=f"{key_prefix}_cart_{pid}", use_container_width=True):
                        if require_customer_fn and require_customer_fn():
                            res = _cart_fn(customer_id, product["name"], selected_size, int(qty))
                            if show_result_fn:
                                show_result_fn(res, f"{product['name']} added to cart!")
                with a2:
                    if st.button("💖 Wishlist", key=f"{key_prefix}_wish_{pid}", use_container_width=True):
                        if require_customer_fn and require_customer_fn():
                            res = _wish_fn(customer_id, product["name"])
                            if show_result_fn:
                                show_result_fn(res, f"{product['name']} added to wishlist!")
                with a3:
                    if st.button("⭐ Favourite", key=f"{key_prefix}_fav_{pid}", use_container_width=True):
                        if require_customer_fn and require_customer_fn():
                            res = _fav_fn(customer_id, product["name"])
                            if show_result_fn:
                                show_result_fn(res, f"{product['name']} added to favourites!")
        elif not sizes:
            st.warning("No sizes listed by seller.")

        if on_open_consultation_fn and not preview_mode:
            if st.button("🪡 Request Custom Sizing / Designer Consultation", key=f"{key_prefix}_cons_{pid}"):
                on_open_consultation_fn()

    st.divider()

    # Expandable Detailed Product Sections (Phase 4)
    sec_ver = ver.get("verified_sections") or {}

    with st.expander("1. About This Product", expanded=True):
        st.write(f"**Product ID:** `{pid}` · **SKU:** `{_display_val(basic.get('sku'))}` · **Status:** `{_display_val(basic.get('status'))}`")
        st.write(f"**Category:** {_display_val(product.get('category'))} · **Subcategory:** {_display_val(basic.get('subcategory'))}")
        st.write(f"**Pattern:** {_display_val(basic.get('pattern'))} · **Occasion:** {_display_val(basic.get('occasion'))} · **Season:** {_display_val(basic.get('season'))}")
        st.write(f"**Tags:** {_display_val(product.get('tags') or basic.get('tags'))}")
        st.write(f"**Description:** {_display_val(product.get('description'))}")

    with st.expander("2. Fabric & Material", expanded=True):
        st.caption("✅ Seller-Verified" if sec_ver.get("fabric") else "📝 Seller-Provided (unverified fields show 'Not specified by seller')")
        f_cols = st.columns(2)
        fabric_rows = [
            ("Fabric Name", fabric.get("fabric_name")),
            ("Exact Composition", fabric.get("composition")),
            ("Material Percentage", fabric.get("material_percentage")),
            ("Quality / Grade", fabric.get("quality_grade")),
            ("Texture", fabric.get("texture")),
            ("Thickness", fabric.get("thickness")),
            ("Weight / GSM", fabric.get("gsm")),
            ("Breathability", fabric.get("breathability")),
            ("Transparency", fabric.get("transparency")),
            ("Stretchability", fabric.get("stretchability")),
            ("Drape", fabric.get("drape")),
            ("Softness", fabric.get("softness")),
            ("Comfort", fabric.get("comfort")),
            ("Seasonal Suitability", fabric.get("seasonal_suitability")),
            ("Lining Material", fabric.get("lining_material")),
            ("Inner Fabric", fabric.get("inner_fabric")),
        ]
        for idx, (lbl, val) in enumerate(fabric_rows):
            with f_cols[idx % 2]:
                st.write(f"**{lbl}:** {_display_val(val)}")

    with st.expander("3. Measurements & Size Guide", expanded=False):
        unit_choice = st.radio(
            "Display Measurements In",
            ["inches", "cm"],
            horizontal=True,
            key=f"{key_prefix}_unit_{pid}",
        )
        cat_l = (product.get("category") or "").lower()
        if "saree" in cat_l:
            m_fields = [
                ("Saree Length", meas.get("saree_length")),
                ("Saree Width", meas.get("saree_width")),
                ("Blouse-Piece Included", meas.get("blouse_piece_included")),
                ("Blouse-Piece Length", meas.get("blouse_piece_length")),
                ("Border Dimensions", meas.get("border_dimensions")),
            ]
        elif "kurti" in cat_l:
            m_fields = [
                ("Kurti Length", meas.get("kurti_length")),
                ("Chest", meas.get("chest") or meas.get("chest_bust")),
                ("Waist", meas.get("waist")),
                ("Shoulder", meas.get("shoulder")),
                ("Sleeve Length", meas.get("sleeve") or meas.get("sleeve_length")),
                ("Bottom Included / Length", meas.get("bottom_length") or meas.get("bottom_included")),
            ]
        elif "suit" in cat_l:
            m_fields = [
                ("Kurta / Top Length", meas.get("kurti_length") or meas.get("total_length")),
                ("Chest / Bust", meas.get("chest_bust") or meas.get("chest")),
                ("Waist", meas.get("waist")),
                ("Hip", meas.get("hip")),
                ("Sleeve Length", meas.get("sleeve_length") or meas.get("sleeve")),
                ("Bottom Length", meas.get("bottom_length")),
                ("Dupatta Length", meas.get("dupatta_length")),
                ("Dupatta Width", meas.get("dupatta_width")),
            ]
        elif "anarkali" in cat_l or "gown" in cat_l or "dress" in cat_l:
            m_fields = [
                ("Total Garment Length", meas.get("total_length")),
                ("Chest / Bust", meas.get("chest_bust") or meas.get("chest")),
                ("Waist", meas.get("waist")),
                ("Hip", meas.get("hip")),
                ("Shoulder", meas.get("shoulder")),
                ("Sleeve Length", meas.get("sleeve_length") or meas.get("sleeve")),
                ("Flare Measurement", meas.get("flare")),
                ("Dupatta Length", meas.get("dupatta_length")),
            ]
        elif "lehenga" in cat_l:
            m_fields = [
                ("Lehenga Length", meas.get("lehenga_length")),
                ("Waist Range", meas.get("waist_range")),
                ("Flare", meas.get("flare")),
                ("Dupatta Length", meas.get("dupatta_length")),
                ("Dupatta Width", meas.get("dupatta_width")),
                ("Blouse Measurements", meas.get("blouse_measurements")),
                ("Can-Can Availability", meas.get("cancan_available")),
            ]
        else:
            m_fields = [
                ("Total Garment Length", meas.get("total_length")),
                ("Chest / Bust", meas.get("chest_bust")),
                ("Waist", meas.get("waist")),
                ("Hip", meas.get("hip")),
                ("Shoulder", meas.get("shoulder")),
                ("Sleeve Length", meas.get("sleeve_length")),
                ("Neck Depth", meas.get("neck_depth")),
                ("Flare Measurement", meas.get("flare")),
            ]

        m_cols = st.columns(2)
        for idx, (lbl, val) in enumerate(m_fields):
            with m_cols[idx % 2]:
                formatted = val if isinstance(val, bool) else format_measurement_value(val, unit=unit_choice)
                if isinstance(val, bool):
                    formatted = "Yes" if val else "No"
                st.write(f"**{lbl}:** {formatted}")

        st.markdown("**TATHVA Standard Size Guide Reference:**")
        chart = meas.get("size_chart") or DEFAULT_SIZE_CHART
        rows = []
        for sz, dims in chart.items():
            if not isinstance(dims, dict):
                continue
            rows.append(
                {
                    "Size": sz,
                    f"Chest ({unit_choice})": inches_to_cm(dims.get("chest_in")) if unit_choice == "cm" else dims.get("chest_in"),
                    f"Waist ({unit_choice})": inches_to_cm(dims.get("waist_in")) if unit_choice == "cm" else dims.get("waist_in"),
                    f"Hip ({unit_choice})": inches_to_cm(dims.get("hip_in")) if unit_choice == "cm" else dims.get("hip_in"),
                    f"Shoulder ({unit_choice})": inches_to_cm(dims.get("shoulder_in")) if unit_choice == "cm" else dims.get("shoulder_in"),
                }
            )
        if rows:
            st.dataframe(rows, use_container_width=True, hide_index=True)

    with st.expander("4. Design & Craftsmanship", expanded=False):
        d_cols = st.columns(2)
        design_rows = [
            ("Stitching Type", design.get("stitching_type")),
            ("Neck Design", design.get("neck_design")),
            ("Sleeve Design", design.get("sleeve_design")),
            ("Back Design", design.get("back_design")),
            ("Fit", design.get("fit")),
            ("Silhouette", design.get("silhouette")),
            ("Embroidery", design.get("embroidery")),
            ("Zari Work", design.get("zari_work")),
            ("Mirror Work", design.get("mirror_work")),
            ("Sequins", design.get("sequins")),
            ("Beads", design.get("beads")),
            ("Stone Work", design.get("stone_work")),
            ("Thread Work", design.get("thread_work")),
            ("Craft Method", design.get("craft_method")),
            ("Print Type", design.get("print_type")),
            ("Border Design", design.get("border_design")),
            ("Closure Type", design.get("closure_type")),
            ("Lining Availability", design.get("lining_available")),
        ]
        for idx, (lbl, val) in enumerate(design_rows):
            with d_cols[idx % 2]:
                st.write(f"**{lbl}:** {_display_val(val)}")

    with st.expander("5. What's Included (Package Contents)", expanded=False):
        st.write(f"**Package Contents:** {_display_val(product.get('package_contents'))}")
        st.caption("Only items explicitly listed by the seller above are included in the package.")

    with st.expander("6. Care Instructions", expanded=False):
        st.caption("✅ Seller-Verified Care" if sec_ver.get("care") else "📝 Seller-Provided Care (missing fields show 'Not specified by seller')")
        care_rows = [
            ("Washing Method", care.get("washing_method")),
            ("Dry-Clean Instructions", care.get("dry_clean")),
            ("Ironing Temperature", care.get("ironing_temp")),
            ("Storage Instructions", care.get("storage")),
            ("Fabric-Specific Care", care.get("fabric_specific_care")),
            ("Special Precautions", care.get("special_precautions")),
        ]
        for lbl, val in care_rows:
            st.write(f"**{lbl}:** {_display_val(val)}")

    with st.expander("7. Delivery, Returns & Customer FAQs", expanded=False):
        st.write(f"**Shipping Information:** {_display_val(product.get('shipping_info'))}")
        st.write(f"**Return Policy:** {_display_val(product.get('return_policy'))}")
        faqs = product.get("faqs") or []
        if faqs:
            st.markdown("**Customer FAQs:**")
            for fq in faqs:
                st.write(f"**Q:** {fq.get('q', '')}")
                st.write(f"**A:** {fq.get('a', '')}")
        else:
            st.caption("No product-specific FAQs added yet. Ask our TATHVA AI Assistant or request a consultation!")

    if not preview_mode:
        st.divider()
        st.subheader("🤖 AI Styling Suggestions (Advisory Only)")
        st.caption("Clearly separated from seller specifications — suggestions below are generated by AI.")
        if st.button("✨ Generate AI Styling Ideas for This Outfit", key=f"{key_prefix}_ai_style_{pid}"):
            with st.spinner("Generating styling combinations..."):
                _looks_fn = generate_looks_fn or generate_many_looks
                looks = _looks_fn(product["name"])
            if looks.get("success"):
                st.session_state[f"{key_prefix}_ai_looks_{pid}"] = looks
        looks_data = st.session_state.get(f"{key_prefix}_ai_looks_{pid}")
        if looks_data:
            st.info(looks_data.get("disclaimer", ""))
            st.markdown(looks_data.get("looks_markdown", ""))

        if not preview_mode:
            st.divider()
            st.subheader("⭐ Verified Buyer Reviews & Fit Ratings")
            rev_sum = get_product_reviews_summary(product_id=pid, product_name=product.get("name", ""), dealer_id=dealer_id, reviews_override=reviews_override)
            if rev_sum["count"] > 0:
                rc1, rc2, rc3 = st.columns(3)
                rc1.metric("Average Rating", f"★ {rev_sum['average_rating']} / 5")
                rc2.metric("Verified Reviews", rev_sum["count"])
                rc3.metric("True-to-Size Fit", f"{rev_sum['fit_true_percent']}%")
                for rv in rev_sum["reviews"]:
                    with st.container(border=True):
                        stars = "★" * int(rv.get("rating", 5)) + "☆" * (5 - int(rv.get("rating", 5)))
                        st.markdown(f"**{stars} {rv.get('title') or 'Verified Purchase'}** · {rv.get('reviewer_name')} ✅")
                        st.caption(f"Fit: {rv.get('fit_feedback', 'True to Size')} · Order `{rv.get('order_id')}` · {str(rv.get('created_at', ''))[:10]}")
                        if rv.get("comment"):
                            st.write(rv["comment"])
                        if rv.get("admin_reply"):
                            st.info(f"Boutique Reply: {rv['admin_reply']}")
            else:
                st.caption("No verified buyer reviews published for this outfit yet.")

            if valid_phone_fn and valid_phone_fn(customer_id):
                eligible_orders = (
                    [{"order_id": "DEMO-ORD-101"}]
                    if reviews_override is not None
                    else get_verified_eligible_orders_for_product(customer_id, product_id=pid, product_name=product.get("name", ""))
                )
                if eligible_orders:
                    with st.expander("✍️ Write a Verified Purchase Review"):
                        with st.form(f"{key_prefix}_rev_form_{pid}"):
                            rv_oid = st.selectbox("Purchased Order", [o["order_id"] for o in eligible_orders], key=f"{key_prefix}_rv_o_{pid}")
                            rv_rat = st.slider("Rating", 1, 5, 5, key=f"{key_prefix}_rv_r_{pid}")
                            rv_fit = st.selectbox("Fit Experience", ["True to Size", "Slightly Tight", "Slightly Loose", "Free Size / Comfortable"], key=f"{key_prefix}_rv_f_{pid}")
                            rv_title = st.text_input("Review Headline", placeholder="e.g., Rich zari border and graceful drape", key=f"{key_prefix}_rv_t_{pid}")
                            rv_comm = st.text_area("Your Review", placeholder="Share fabric, stitching, or delivery feedback...", key=f"{key_prefix}_rv_c_{pid}")
                            rv_sub = st.form_submit_button("⭐ Publish Verified Review", use_container_width=True)
                        if rv_sub:
                            rr = submit_verified_review(
                                customer_id,
                                rv_oid,
                                pid,
                                product.get("name", ""),
                                rv_rat,
                                title=rv_title,
                                comment=rv_comm,
                                fit_feedback=rv_fit,
                                dealer_id=dealer_id,
                                reviews_override=reviews_override,
                            )
                            if show_result_fn and show_result_fn(rr, "Review published!"):
                                st.rerun()
                else:
                    st.caption("Verified Purchase Review is unlocked after ordering this item.")

        _sim_fn = similar_products_fn or get_similar_products
        similar = _sim_fn(product, limit=3)
        if similar:
            st.divider()
            st.subheader("👗 Similar Products in TATHVA Catalogue")
            scols = st.columns(min(3, len(similar)))
            for idx, sp in enumerate(similar):
                with scols[idx]:
                    with st.container(border=True):
                        st.markdown(f"**{sp.get('name')}**")
                        st.caption(f"{sp.get('category')} · {sp.get('color')} · {money_fn(sp.get('price', 0))}")
                        if on_open_product_fn and st.button("View Details", key=f"{key_prefix}_sim_{pid}_{sp['id']}", use_container_width=True):
                            on_open_product_fn(sp["id"])

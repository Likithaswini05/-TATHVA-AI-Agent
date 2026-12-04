import streamlit as st

from tools.admin_tool import (
    STAFF_ROLES,
    admin_add_product,
    admin_create_staff,
    admin_delete_product,
    admin_delete_product_image,
    admin_export_products_json,
    admin_get_analytics,
    admin_import_products_json,
    admin_list_consultations,
    admin_list_customers,
    admin_list_orders,
    admin_list_staff,
    admin_reset_staff_password,
    admin_set_verification,
    admin_update_consultation_status,
    admin_update_order,
    admin_update_product,
    admin_update_staff,
    admin_upload_product_image,
    authenticate_admin,
    change_own_password,
    get_role_permissions_matrix,
    has_admin_account,
    has_staff_permission,
    logout_admin,
    setup_initial_admin,
    verify_admin_session,
)
from tools.analytics_tool import (
    compute_business_analytics,
    export_analytics_csv,
    export_analytics_excel_bytes,
)
from tools.audit_tool import get_audit_logs
from tools.backup_tool import create_system_backup, list_backups, restore_backup
from tools.business_config import load_business_config, save_business_config, save_business_logo
from tools.db_store import get_database_backend_info, get_db_table_counts, migrate_json_to_db
from tools.gst_billing_tool import (
    TAX_CLASSIFICATIONS,
    admin_generate_gst_report,
    generate_order_invoice_pdf_bytes,
    get_state_code,
    validate_gstin,
)
from tools.inventory_tool import (
    admin_acknowledge_alert,
    admin_get_stock_movements,
    admin_restock_product,
    admin_scan_and_record_alerts,
    admin_set_product_threshold,
    evaluate_inventory_alerts,
)
from tools.offers_admin_ui import render_offers_coupons_tab
from tools.product_detail_ui import render_product_detail_page
from tools.order_tool import ORDER_LIFECYCLE_STATUSES
from tools.returns_tool import (
    INSPECTION_STATUSES,
    REFUND_STATUSES,
    RETURN_STATUSES,
    admin_list_returns,
    admin_update_return_status,
)
from tools.reviews_tool import admin_list_reviews, admin_moderate_review
from tools.trend_advisor_tool import admin_get_fashion_trend_report, compute_demand_forecast
from tools.whatsapp_tool import admin_get_whatsapp_overview, admin_send_whatsapp_message
from tools.product_schema import (
    CANONICAL_CATEGORIES,
    CATEGORY_SUBCATEGORIES,
    STANDARD_IMAGE_VIEWS,
    get_product_completeness,
)
from tools.product_tool import load_products
from tools.style_studio_tool import BASE_DIR


def render_admin_dashboard_page(*, money_fn, colour_swatch_fn, show_result_fn):
    st.markdown(
        '<div class="admin-header-bar">'
        '<h1>👑 TATHVA — Executive Admin Portal</h1>'
        '<p>Luxury Fashion Catalogue, Order Operations, Client Insights &amp; System Governance</p>'
        '</div>',
        unsafe_allow_html=True,
    )

    auth_session = st.session_state.get("admin_auth_session")
    is_authed = verify_admin_session(auth_session)

    if not is_authed:
        st.info("Authorized business administrators only. Sign in with your administrator credentials below.")

        if not has_admin_account():
            st.warning(
                "No administrator account is configured yet. Create your first Admin account below "
                "(or set `TATHVA_ADMIN_USERNAME` and `TATHVA_ADMIN_PASSWORD` in `.env`)."
            )
            with st.form("admin_initial_setup"):
                new_u = st.text_input("Create Admin Username (min 3 chars)")
                new_p1 = st.text_input("Create Admin Password (min 8 chars)", type="password")
                new_p2 = st.text_input("Confirm Admin Password", type="password")
                setup_btn = st.form_submit_button("🛡️ Create Administrator Account")

            if setup_btn:
                if new_p1 != new_p2:
                    st.error("Passwords do not match.")
                else:
                    res = setup_initial_admin(new_u, new_p1)
                    if show_result_fn(res, "Admin account created! Please sign in below."):
                        st.rerun()

        with st.form("admin_login_form"):
            username = st.text_input("Admin Username", key="adm_login_u")
            password = st.text_input("Admin Password", type="password", key="adm_login_p")
            login_btn = st.form_submit_button("🔓 Sign In as Administrator", use_container_width=True)

        if login_btn:
            auth_res = authenticate_admin(username, password)
            if auth_res.get("success"):
                st.session_state["admin_auth_session"] = auth_res["session"]
                st.success("Signed in as Administrator.")
                st.rerun()
            else:
                st.error(auth_res.get("error", "Authentication failed."))
        return

    # Authenticated Admin Header
    hdr_l, hdr_r = st.columns([3, 1])
    with hdr_l:
        st.success(f"Signed in as **{auth_session.get('username')}** (`role: {auth_session.get('role')}`)")
    with hdr_r:
        if st.button("🚪 Sign Out", use_container_width=True):
            logout_admin(auth_session)
            st.session_state["admin_auth_session"] = None
            st.rerun()

    products = load_products(include_drafts=True)
    categories_existing = sorted({p.get("category", "Fashion") for p in products if p.get("category")})

    tab_overview, tab_add, tab_edit, tab_imgs, tab_orders, tab_offers, tab_cons, tab_preview, tab_io, tab_cust, tab_biz, tab_sys = st.tabs(
        [
            "📊 Overview & Quick Edit",
            "➕ Add Product",
            "✏️ Edit Full Specs & Verify",
            "🖼️ Product Images",
            "📦 Orders, UPI & Dispatch",
            "🎟️ Offers & Coupons",
            "🧵 Custom Consultations",
            "👁️ Customer Page Preview",
            "📦 Export / Import",
            "👥 Customers & Analytics",
            "🏪 Business Settings",
            "🛡️ DB, Backups & Audit",
        ]
    )

    # ========================================================
    # TAB 1: OVERVIEW & COMPLETENESS
    # ========================================================
    with tab_overview:
        st.subheader("Business KPIs & Catalogue Completeness")
        orders_snap = admin_list_orders(auth_session).get("orders", [])
        cons_snap = admin_list_consultations(auth_session).get("consultations", [])
        total_stock = sum(int(p.get("stock", 0) or 0) for p in products)
        verified_count = sum(1 for p in products if (p.get("verification") or {}).get("seller_verified"))
        pending_upi = sum(1 for o in orders_snap if "pending" in str(o.get("payment_status", "")).lower())

        m1, m2, m3, m4 = st.columns(4)
        with m1:
            st.metric("Catalogue Products", len(products))
        with m2:
            st.metric("Total Stock Units", total_stock)
        with m3:
            st.metric("Seller-Verified Items", verified_count)
        with m4:
            st.metric("Orders / Pending UPI", f"{len(orders_snap)} / {pending_upi}")

        analytics = admin_get_analytics(auth_session).get("metrics", {})
        a1, a2, a3, a4 = st.columns(4)
        with a1:
            st.metric("Actual Sales (Active)", money_fn(analytics.get("actual_sales", 0)))
        with a2:
            st.metric("Pending Orders", analytics.get("pending_orders", 0))
        with a3:
            st.metric("Cancelled Orders", analytics.get("cancelled_orders", 0))
        with a4:
            st.metric("Registered Profiles", analytics.get("total_customers", 0))

        # Smart Inventory Alerts Section
        cur_dealer = load_business_config().get("dealer_id")
        inv_eval = evaluate_inventory_alerts(products, dealer_id=cur_dealer)
        with st.container(border=True):
            ia_l, ia_r = st.columns([3, 1.2])
            with ia_l:
                st.markdown("#### 🚨 Smart Inventory Alerts")
                if inv_eval["out_of_stock"] or inv_eval["low_stock"]:
                    st.warning(
                        f"**{len(inv_eval['out_of_stock'])}** Out-of-Stock · **{len(inv_eval['low_stock'])}** Low-Stock item(s) require restock attention."
                    )
                else:
                    st.success("All catalogue products are above configured low-stock thresholds.")
            with ia_r:
                if st.button("🔔 Scan & Log Alerts", key="adm_scan_alerts", use_container_width=True):
                    scan_r = admin_scan_and_record_alerts(auth_session, dealer_id=cur_dealer)
                    if scan_r.get("success"):
                        st.session_state["adm_last_alert_scan"] = scan_r
                        st.success(f"Logged {scan_r['new_alerts_logged']} new alert(s); auto-resolved {scan_r['auto_resolved']}.")

            for al_item in inv_eval["out_of_stock"] + inv_eval["low_stock"]:
                st.caption(
                    f"• `{al_item['product_id']}` **{al_item['product_name']}** — "
                    f"**{al_item['severity']}** (Stock: `{al_item['stock']}` / Threshold: `{al_item['threshold']}`)"
                )
            scan_snap = st.session_state.get("adm_last_alert_scan")
            if scan_snap:
                for al in scan_snap.get("alerts_list", []):
                    if al.get("status") == "open":
                        ak1, ak2 = st.columns([3, 1])
                        ak1.caption(f"Open Alert `{al['alert_id']}`: {al['product_name']} ({al['severity']})")
                        if ak2.button("✅ Acknowledge", key=f"adm_ack_{al['alert_id']}", use_container_width=True):
                            admin_acknowledge_alert(auth_session, al["alert_id"], dealer_id=cur_dealer)
                            st.session_state.pop("adm_last_alert_scan", None)
                            st.rerun()

            if products and has_staff_permission(auth_session, "inventory"):
                with st.expander("📦 Quick Restock & Stock Movement History"):
                    rs1, rs2, rs3, rs4 = st.columns([2, 1, 2, 1])
                    with rs1:
                        rs_pid = st.selectbox(
                            "Product to Restock",
                            [p["id"] for p in products],
                            format_func=lambda pid: next((f"{p['name']} (Stock: {p['stock']})" for p in products if p["id"] == pid), pid),
                            key="adm_rs_pid",
                        )
                    with rs2:
                        rs_qty = st.number_input("Add Units", min_value=1, value=5, step=1, key="adm_rs_qty")
                    with rs3:
                        rs_note = st.text_input("Restock Note", placeholder="e.g., Weaver batch #12", key="adm_rs_note")
                    with rs4:
                        st.write("")
                        if st.button("➕ Restock", key="adm_rs_btn", type="primary", use_container_width=True):
                            rs_res = admin_restock_product(auth_session, rs_pid, int(rs_qty), note=rs_note, dealer_id=cur_dealer)
                            if show_result_fn(rs_res, "Product restocked!"):
                                st.rerun()

                    mv_res = admin_get_stock_movements(auth_session, limit=30, dealer_id=cur_dealer)
                    if mv_res.get("success") and mv_res.get("movements"):
                        st.table(mv_res["movements"][:15])
                        st.download_button(
                            "⬇️ Download Stock Movements (CSV)",
                            data=mv_res["csv"],
                            file_name="tathva_stock_movements.csv",
                            mime="text/csv",
                            key="adm_dl_stk_mv",
                        )

        if products:
            summary_rows = [
                {
                    "ID": p.get("id", ""),
                    "SKU": (p.get("basic") or {}).get("sku", ""),
                    "Product Name": p.get("name", ""),
                    "Category": p.get("category", ""),
                    "Price": money_fn(p.get("price", 0)),
                    "Stock": int(p.get("stock", 0) or 0),
                    "Status": (p.get("basic") or {}).get("status", "Active"),
                    "Verified": "Yes" if (p.get("verification") or {}).get("seller_verified") else "No",
                    "Completeness": f"{get_product_completeness(p)['percent']}%",
                }
                for p in products
            ]
            st.table(summary_rows)
        else:
            st.info("No products in catalogue yet.")

        st.caption(f"Active consultation requests: {len(cons_snap)}")
        ov_c1, ov_c2 = st.columns([2, 1])
        with ov_c1:
            ov_search = st.text_input("🔎 Search Catalogue by Product Name or SKU", placeholder="e.g., Silk Saree or TATH-SAR-PUR-001", key="adm_ov_search").strip().lower()
        with ov_c2:
            ov_cats = ["All"] + sorted(set(CANONICAL_CATEGORIES) | {p.get("category", "") for p in products if p.get("category")})
            ov_cat_sel = st.selectbox("Filter by Category", ov_cats, key="adm_ov_cat")

        filtered_admin_products = [
            p for p in products
            if (ov_cat_sel == "All" or p.get("category", "") == ov_cat_sel)
            and (
                not ov_search
                or ov_search in str(p.get("name", "")).lower()
                or ov_search in str((p.get("basic") or {}).get("sku", "")).lower()
                or ov_search in str(p.get("id", "")).lower()
            )
        ]
        st.caption(f"Showing {len(filtered_admin_products)} of {len(products)} product(s)")
        for p in filtered_admin_products:
            comp = get_product_completeness(p)
            pid = p["id"]
            p_sku = (p.get("basic") or {}).get("sku", pid)
            p_status = (p.get("basic") or {}).get("status", "Active")
            with st.container(border=True):
                c0, c1, c2, c3 = st.columns([0.8, 2.0, 1.4, 1.2])
                with c0:
                    p_imgs = [im for im in (p.get("images") or []) if im.get("path") and (BASE_DIR / im["path"]).resolve().exists()]
                    if p_imgs:
                        st.image(str((BASE_DIR / p_imgs[0]["path"]).resolve()), use_container_width=True)
                    else:
                        st.caption("No photo")
                with c1:
                    st.markdown(f"### {p['name']} (`{pid}` · SKU: `{p_sku}`)")
                    st.caption(
                        f"Category: {p.get('category')} / {(p.get('basic') or {}).get('subcategory') or '—'} · "
                        f"Status: {p_status} · "
                        f"Verified: {'Yes ✅' if p.get('verification', {}).get('seller_verified') else 'No'}"
                    )
                    st.progress(comp["percent"] / 100.0, text=f"Completeness: {comp['percent']}% ({comp['completed_count']}/{comp['total_checks']})")
                    chk_text = " · ".join(
                        f"{'✅' if ok else '⚠️'} {lbl}" for lbl, ok in comp["checks"].items()
                    )
                    st.caption(chk_text)
                with c2:
                    new_price = st.number_input("Price (₹)", min_value=1.0, value=float(p.get("price", 100)), step=100.0, key=f"adm_qp_{pid}")
                    new_stock = st.number_input("Stock", min_value=0, value=int(p.get("stock", 0)), step=1, key=f"adm_qs_{pid}")
                    new_thr = st.number_input("Low-Stock Alert Threshold", min_value=0, value=int(p.get("low_stock_threshold", 3)), step=1, key=f"adm_qt_{pid}")
                    status_opts = ["Active", "Out of Stock", "Draft"]
                    new_stat = st.selectbox("Status", status_opts, index=status_opts.index(p_status) if p_status in status_opts else 0, key=f"adm_qst_{pid}")
                    if st.button("💾 Save Price/Stock/Status", key=f"adm_qsave_{pid}", type="primary", use_container_width=True):
                        r = admin_update_product(
                            auth_session,
                            pid,
                            {"price": new_price, "stock": int(new_stock), "low_stock_threshold": int(new_thr), "basic": {"status": new_stat}},
                        )
                        if show_result_fn(r, "Updated!"):
                            st.rerun()
                with c3:
                    del_ok = st.checkbox("Confirm delete", key=f"adm_del_chk_{pid}")
                    if st.button("🗑️ Delete Product", key=f"adm_del_btn_{pid}", disabled=not del_ok, use_container_width=True):
                        d_res = admin_delete_product(auth_session, pid, confirmed=del_ok)
                        if show_result_fn(d_res, "Deleted."):
                            st.rerun()

    # ========================================================
    # TAB 2: ADD NEW PRODUCT
    # ========================================================
    with tab_add:
        st.subheader("Add New TATHVA Product")
        add_cat_opts = list(dict.fromkeys(CANONICAL_CATEGORIES + categories_existing)) + ["Custom..."]
        cat_choice = st.selectbox("Category *", add_cat_opts, key="adm_add_cat_sel")
        custom_cat = st.text_input("Custom Category Name (if Custom selected)", key="adm_add_custom_cat") if cat_choice == "Custom..." else ""
        sub_presets = CATEGORY_SUBCATEGORIES.get(cat_choice, [])
        subcat_input = st.selectbox("Subcategory Preset", sub_presets + ["Custom..."], key="adm_add_sub_sel") if sub_presets else "Custom..."
        custom_subcat = st.text_input("Subcategory *", value="" if subcat_input == "Custom..." else subcat_input, key="adm_add_sub_txt")

        with st.form("admin_add_product_form"):
            a1, a2, a3 = st.columns(3)
            with a1:
                add_name = st.text_input("Product Name *")
                add_sku = st.text_input("Unique SKU *", placeholder="e.g., TATH-SAR-PUR-001")
                add_brand = st.text_input("Brand", value="TATHVA Couture")
                add_color = st.text_input("Primary Colour *")
                add_sec_color = st.text_input("Secondary Colour (optional)")
                add_sizes = st.text_input("Sizes (comma-separated) *", value="Free Size" if "saree" in cat_choice.lower() else "S, M, L, XL")
            with a2:
                add_price = st.number_input("Selling Price (₹) *", min_value=1.0, value=2500.0, step=100.0)
                add_orig_price = st.number_input("Original Price / MRP (₹, optional)", min_value=0.0, value=0.0, step=100.0)
                add_stock = st.number_input("Initial Stock *", min_value=0, value=10, step=1)
                add_thr = st.number_input("Low Stock Threshold", min_value=0, value=3, step=1)
                add_status = st.selectbox("Product Status", ["Active", "Out of Stock", "Draft"])
                add_fabric = st.text_input("Fabric Type", placeholder="e.g., Art Silk Blend (Sample)")
            with a3:
                add_length = st.text_input("Length / Primary Measurement", placeholder="e.g., Saree 5.5m / Dress 52 in")
                add_work = st.text_input("Work / Embroidery Type", placeholder="e.g., Zari Weaving / Thread Embroidery")
                add_pattern = st.text_input("Pattern", placeholder="e.g., Floral Print / Woven Border")
                add_fit = st.text_input("Fit / Silhouette", placeholder="e.g., Flared Anarkali / Regular Fit")
                add_occasion = st.text_input("Occasions (comma-separated)", placeholder="e.g., Wedding, Festive")
                add_care = st.text_input("Wash Care", placeholder="e.g., Dry clean only / Gentle hand wash")
            add_desc = st.text_area("Product Description *")
            add_pkg = st.text_input("Package Contents *", placeholder="e.g., Saree with unstitched blouse piece")
            add_tags = st.text_input("Product Tags (comma-separated)", placeholder="e.g., saree, festive, purple")

            im1, im2 = st.columns(2)
            with im1:
                add_main_img = st.file_uploader("Main Product Image (PNG, JPG, JPEG, WEBP)", type=["png", "jpg", "jpeg", "webp"], key="adm_add_main_img")
            with im2:
                add_extra_imgs = st.file_uploader("Additional Product Images", type=["png", "jpg", "jpeg", "webp"], accept_multiple_files=True, key="adm_add_extra_imgs")

            if add_main_img is not None or add_extra_imgs:
                with st.expander("👁️ Preview Uploaded Images & Details Before Saving", expanded=True):
                    if add_main_img is not None:
                        st.image(add_main_img.getvalue(), caption=f"Main: {add_main_img.name}", width=200)
                    for ex_im in (add_extra_imgs or []):
                        st.image(ex_im.getvalue(), caption=f"Additional: {ex_im.name}", width=160)
                    st.caption(f"Draft Preview: **{add_name or 'Untitled'}** | SKU: `{add_sku or 'Auto'}` | Category: `{custom_cat.strip() or cat_choice}` | ₹{add_price:,.0f}")

            submitted = st.form_submit_button("➕ Create Product", use_container_width=True)

        if submitted:
            final_cat = custom_cat.strip() if cat_choice == "Custom..." else cat_choice
            final_sub = custom_subcat.strip() or (subcat_input if subcat_input != "Custom..." else "")
            sizes_list = [s.strip() for s in add_sizes.split(",") if s.strip()]
            col_vars = [c for c in (add_color.strip(), add_sec_color.strip()) if c]
            disc_calc = (
                round(((add_orig_price - add_price) / add_orig_price) * 100.0, 1)
                if add_orig_price > add_price > 0
                else 0.0
            )
            meas_payload = {}
            if add_length.strip():
                if "saree" in final_cat.lower():
                    meas_payload["saree_length"] = add_length.strip()
                elif "kurti" in final_cat.lower():
                    meas_payload["kurti_length"] = add_length.strip()
                else:
                    meas_payload["total_length"] = add_length.strip()
            payload = {
                "name": add_name,
                "category": final_cat,
                "color": add_color,
                "sizes": sizes_list,
                "price": add_price,
                "original_price": add_orig_price if add_orig_price > add_price else 0,
                "stock": int(add_stock),
                "low_stock_threshold": int(add_thr),
                "description": add_desc,
                "package_contents": add_pkg,
                "tags": [t.strip() for t in add_tags.split(",") if t.strip()],
                "basic": {
                    "sku": add_sku.strip(),
                    "subcategory": final_sub,
                    "brand_designer": add_brand.strip() or "TATHVA Couture",
                    "status": add_status,
                    "discount_percent": disc_calc,
                    "color_variations": col_vars,
                    "pattern": add_pattern.strip(),
                    "occasion": [o.strip() for o in add_occasion.split(",") if o.strip()],
                },
                "fabric": {"fabric_name": add_fabric.strip()},
                "measurements": meas_payload,
                "design": {"fit": add_fit.strip(), "embroidery": add_work.strip()},
                "care": {"washing_method": add_care.strip()},
            }
            if not add_sku.strip() or not add_desc.strip():
                st.error("Unique SKU and Product Description are required.")
            else:
                res = admin_add_product(auth_session, payload)
                if show_result_fn(res, "Product created!"):
                    created_pid = res["product"]["id"]
                    if add_main_img is not None:
                        admin_upload_product_image(auth_session, created_pid, add_main_img.getvalue(), add_main_img.name, view_label="Front view")
                    for ex_im in (add_extra_imgs or []):
                        admin_upload_product_image(auth_session, created_pid, ex_im.getvalue(), ex_im.name, view_label="Additional detail")
                    st.rerun()

    # ========================================================
    # TAB 3: EDIT FULL SPECIFICATIONS & VERIFY
    # ========================================================
    with tab_edit:
        if not products:
            st.info("Add a product first.")
        else:
            edit_pid = st.selectbox(
                "Select Product to Edit",
                [p["id"] for p in products],
                format_func=lambda pid: next((f"{p['id']} — {p['name']}" for p in products if p["id"] == pid), pid),
                key="adm_edit_pid",
            )
            prod = next(p for p in products if p["id"] == edit_pid)
            basic = prod["basic"]
            fab = prod["fabric"]
            meas = prod["measurements"]
            des = prod["design"]
            care = prod["care"]
            ver = prod["verification"]

            with st.form(f"adm_full_edit_{edit_pid}"):
                st.markdown("#### A. Basic Information & Variations")
                b1, b2, b3 = st.columns(3)
                with b1:
                    e_name = st.text_input("Product Name", value=prod.get("name", ""))
                    e_cat = st.text_input("Category", value=prod.get("category", ""))
                    e_subcat = st.text_input("Subcategory", value=basic.get("subcategory", ""))
                    e_brand = st.text_input("Brand / Designer", value=basic.get("brand_designer", ""))
                with b2:
                    e_col = st.text_input("Primary Colour", value=prod.get("color", ""))
                    e_col_vars = st.text_input("Colour Variations (comma-separated)", value=", ".join(basic.get("color_variations", [])))
                    e_sizes = st.text_input("Sizes (comma-separated)", value=", ".join(prod.get("sizes", [])))
                    e_pattern = st.text_input("Pattern", value=basic.get("pattern", ""))
                with b3:
                    e_price = st.number_input("Selling Price (₹)", min_value=1.0, value=float(prod.get("price", 1)), step=50.0)
                    e_orig_price = st.number_input("Original Price / MRP (₹)", min_value=0.0, value=float(prod.get("original_price", 0) or 0), step=50.0)
                    e_disc = st.number_input("Discount %", min_value=0.0, max_value=95.0, value=float(basic.get("discount_percent", 0)), step=1.0)
                    e_stock = st.number_input("Stock", min_value=0, value=int(prod.get("stock", 0)), step=1)
                    e_sku = st.text_input("SKU", value=basic.get("sku", ""))
                e_occ = st.text_input("Occasions (comma-separated)", value=", ".join(basic.get("occasion", [])))
                e_season = st.text_input("Season", value=basic.get("season", ""))
                e_tags = st.text_input("Product Tags (comma-separated)", value=", ".join(prod.get("tags") or basic.get("tags") or []))
                tx1, tx2, tx3 = st.columns(3)
                with tx1:
                    e_hsn = st.text_input("HSN Code", value=str(prod.get("hsn_code", "6204")))
                with tx2:
                    e_gst_rate = st.number_input("GST Rate (%)", min_value=0.0, max_value=28.0, value=float(prod.get("gst_rate", 5.0) or 5.0), step=1.0)
                with tx3:
                    cur_tcls = prod.get("tax_classification", "Taxable")
                    e_tax_cls = st.selectbox("Tax Classification", TAX_CLASSIFICATIONS, index=TAX_CLASSIFICATIONS.index(cur_tcls) if cur_tcls in TAX_CLASSIFICATIONS else 0)
                e_status = st.selectbox("Status", ["Active", "Out of Stock", "Draft"], index=["Active", "Out of Stock", "Draft"].index(basic.get("status", "Active")) if basic.get("status") in ["Active", "Out of Stock", "Draft"] else 0)
                e_desc = st.text_area("Detailed Description", value=prod.get("description", ""))

                st.markdown("#### B. Fabric Information (Verified Facts Only)")
                f1, f2, f3 = st.columns(3)
                with f1:
                    f_name = st.text_input("Fabric Name", value=fab.get("fabric_name", ""))
                    f_comp = st.text_input("Exact Composition", value=fab.get("composition", ""))
                    f_pct = st.text_input("Material Percentage", value=fab.get("material_percentage", ""))
                    f_grade = st.text_input("Verified Quality / Grade", value=fab.get("quality_grade", ""))
                    f_tex = st.text_input("Texture", value=fab.get("texture", ""))
                    f_thick = st.text_input("Thickness", value=fab.get("thickness", ""))
                with f2:
                    f_gsm = st.text_input("Weight / GSM", value=fab.get("gsm", ""))
                    f_breath = st.text_input("Breathability", value=fab.get("breathability", ""))
                    f_trans = st.text_input("Transparency", value=fab.get("transparency", ""))
                    f_stretch = st.text_input("Stretchability", value=fab.get("stretchability", ""))
                    f_drape = st.text_input("Drape", value=fab.get("drape", ""))
                with f3:
                    f_soft = st.text_input("Softness", value=fab.get("softness", ""))
                    f_comf = st.text_input("Comfort", value=fab.get("comfort", ""))
                    f_seas = st.text_input("Seasonal Suitability", value=fab.get("seasonal_suitability", ""))
                    f_lining = st.text_input("Lining Material", value=fab.get("lining_material", ""))
                    f_inner = st.text_input("Inner Fabric", value=fab.get("inner_fabric", ""))

                st.markdown("#### C. Measurements (Enter with units or inches)")
                m_saree_l = str(meas.get("saree_length", ""))
                m_saree_w = str(meas.get("saree_width", ""))
                m_blouse_inc = str(meas.get("blouse_piece_included", ""))
                m_blouse_len = str(meas.get("blouse_piece_length", ""))
                m_border = str(meas.get("border_dimensions", ""))
                m_tot_len = str(meas.get("total_length", ""))
                m_chest = str(meas.get("chest_bust") or meas.get("chest") or "")
                m_waist = str(meas.get("waist", ""))
                m_hip = str(meas.get("hip", ""))
                m_shoul = str(meas.get("shoulder", ""))
                m_sleeve = str(meas.get("sleeve_length") or meas.get("sleeve") or "")
                m_neck_d = str(meas.get("neck_depth", ""))
                m_flare = str(meas.get("flare", ""))
                m_kurti_len = str(meas.get("kurti_length", ""))
                m_bot_len = str(meas.get("bottom_length", ""))
                m_leh_len = str(meas.get("lehenga_length", ""))
                m_waist_rng = str(meas.get("waist_range", ""))
                m_dup_len = str(meas.get("dupatta_length", ""))
                m_dup_wid = str(meas.get("dupatta_width", ""))
                m_blouse_m = str(meas.get("blouse_measurements", ""))
                m_cancan = str(meas.get("cancan_available", ""))

                cat_edit_l = str(prod.get("category") or "").lower()
                m1, m2 = st.columns(2)
                if "saree" in cat_edit_l:
                    with m1:
                        m_saree_l = st.text_input("Saree Length", value=m_saree_l)
                        m_saree_w = st.text_input("Saree Width", value=m_saree_w)
                        m_border = st.text_input("Border Dimensions", value=m_border)
                    with m2:
                        m_blouse_inc = st.text_input("Blouse-Piece Availability", value=m_blouse_inc)
                        m_blouse_len = st.text_input("Blouse-Piece Length", value=m_blouse_len)
                elif "kurti" in cat_edit_l:
                    with m1:
                        m_kurti_len = st.text_input("Kurti Length", value=m_kurti_len)
                        m_chest = st.text_input("Chest / Bust", value=m_chest)
                        m_waist = st.text_input("Waist", value=m_waist)
                    with m2:
                        m_hip = st.text_input("Hip", value=m_hip)
                        m_shoul = st.text_input("Shoulder", value=m_shoul)
                        m_sleeve = st.text_input("Sleeve Length", value=m_sleeve)
                        m_bot_len = st.text_input("Bottom Length (if included)", value=m_bot_len)
                elif "suit" in cat_edit_l:
                    with m1:
                        m_kurti_len = st.text_input("Kurta Length", value=m_kurti_len)
                        m_chest = st.text_input("Chest / Bust", value=m_chest)
                        m_waist = st.text_input("Waist", value=m_waist)
                        m_hip = st.text_input("Hip", value=m_hip)
                        m_shoul = st.text_input("Shoulder", value=m_shoul)
                    with m2:
                        m_sleeve = st.text_input("Sleeve Length", value=m_sleeve)
                        m_bot_len = st.text_input("Bottom Length", value=m_bot_len)
                        m_dup_len = st.text_input("Dupatta Length", value=m_dup_len)
                        m_dup_wid = st.text_input("Dupatta Width", value=m_dup_wid)
                elif "lehenga" in cat_edit_l:
                    with m1:
                        m_leh_len = st.text_input("Lehenga Length", value=m_leh_len)
                        m_waist_rng = st.text_input("Lehenga Waist Range", value=m_waist_rng)
                        m_flare = st.text_input("Flare Measurement", value=m_flare)
                        m_cancan = st.text_input("Can-Can Availability", value=m_cancan)
                    with m2:
                        m_dup_len = st.text_input("Dupatta Length", value=m_dup_len)
                        m_dup_wid = st.text_input("Dupatta Width", value=m_dup_wid)
                        m_blouse_m = st.text_input("Lehenga Blouse Measurements", value=m_blouse_m)
                else:
                    with m1:
                        m_tot_len = st.text_input("Dress / Gown Total Length", value=m_tot_len)
                        m_chest = st.text_input("Chest / Bust", value=m_chest)
                        m_waist = st.text_input("Waist", value=m_waist)
                        m_hip = st.text_input("Hip", value=m_hip)
                    with m2:
                        m_shoul = st.text_input("Shoulder", value=m_shoul)
                        m_sleeve = st.text_input("Sleeve Length", value=m_sleeve)
                        m_neck_d = st.text_input("Neck Depth", value=m_neck_d)
                        m_flare = st.text_input("Flare Measurement", value=m_flare)
                        m_dup_len = st.text_input("Dupatta Length (if included)", value=m_dup_len)

                st.markdown("#### D. Stitching, Design & Package Contents")
                d1, d2, d3 = st.columns(3)
                with d1:
                    d_stitch = st.text_input("Stitching Type (Stitched/Unstitched/Semi-stitched)", value=des.get("stitching_type", ""))
                    d_neck = st.text_input("Neck Design", value=des.get("neck_design", ""))
                    d_sleeve = st.text_input("Sleeve Design", value=des.get("sleeve_design", ""))
                    d_back = st.text_input("Back Design", value=des.get("back_design", ""))
                    d_fit = st.text_input("Fit", value=des.get("fit", ""))
                    d_sil = st.text_input("Silhouette", value=des.get("silhouette", ""))
                with d2:
                    d_emb = st.text_input("Embroidery", value=des.get("embroidery", ""))
                    d_zari = st.text_input("Zari Work", value=des.get("zari_work", ""))
                    d_mir = st.text_input("Mirror Work", value=des.get("mirror_work", ""))
                    d_seq = st.text_input("Sequins", value=des.get("sequins", ""))
                    d_bead = st.text_input("Beads", value=des.get("beads", ""))
                    d_stone = st.text_input("Stone Work", value=des.get("stone_work", ""))
                with d3:
                    d_thread = st.text_input("Thread Work", value=des.get("thread_work", ""))
                    d_craft = st.text_input("Handwork / Machine Work", value=des.get("craft_method", ""))
                    d_print = st.text_input("Print Type", value=des.get("print_type", ""))
                    d_border = st.text_input("Border Design", value=des.get("border_design", ""))
                    d_close = st.text_input("Closure Type", value=des.get("closure_type", ""))
                    d_lin = st.text_input("Lining Availability", value=des.get("lining_available", ""))
                e_pkg = st.text_input("Package Contents (What's Included)", value=prod.get("package_contents", ""))

                st.markdown("#### E. Care, Shipping & Return Policy")
                c1, c2 = st.columns(2)
                with c1:
                    cr_wash = st.text_input("Washing Method", value=care.get("washing_method", ""))
                    cr_dry = st.text_input("Dry-Clean Instructions", value=care.get("dry_clean", ""))
                    cr_iron = st.text_input("Ironing Temperature", value=care.get("ironing_temp", ""))
                with c2:
                    cr_stor = st.text_input("Storage Instructions", value=care.get("storage", ""))
                    cr_spec = st.text_input("Fabric-Specific Care", value=care.get("fabric_specific_care", ""))
                    cr_prec = st.text_input("Special Precautions", value=care.get("special_precautions", ""))
                e_ship = st.text_input("Shipping Info", value=prod.get("shipping_info", ""))
                e_ret = st.text_input("Return Policy", value=prod.get("return_policy", ""))

                st.markdown("#### F. Seller Verification & Product Passport")
                v_all = st.checkbox("Mark Product Specifications as Seller Verified", value=bool(ver.get("seller_verified")))
                v_origin = st.text_input("Verified Origin (e.g., Pochampally, Telangana — leave blank if unknown)", value=ver.get("origin", ""))
                v_auth = st.text_input("Verified Authenticity Note (e.g., Seller-certified handloom batch)", value=ver.get("authenticity_note", ""))

                save_all_btn = st.form_submit_button("💾 Save All Specifications", use_container_width=True)

            if save_all_btn:
                upd = {
                    "name": e_name.strip(),
                    "category": e_cat.strip(),
                    "color": e_col.strip(),
                    "sizes": [s.strip() for s in e_sizes.split(",") if s.strip()],
                    "price": e_price,
                    "original_price": e_orig_price,
                    "tags": [t.strip() for t in e_tags.split(",") if t.strip()],
                    "stock": int(e_stock),
                    "hsn_code": e_hsn.strip() or "6204",
                    "gst_rate": float(e_gst_rate),
                    "tax_classification": e_tax_cls,
                    "description": e_desc.strip(),
                    "package_contents": e_pkg.strip(),
                    "shipping_info": e_ship.strip(),
                    "return_policy": e_ret.strip(),
                    "basic": {
                        "subcategory": e_subcat.strip(),
                        "brand_designer": e_brand.strip(),
                        "color_variations": [c.strip() for c in e_col_vars.split(",") if c.strip()],
                        "pattern": e_pattern.strip(),
                        "occasion": [o.strip() for o in e_occ.split(",") if o.strip()],
                        "season": e_season.strip(),
                        "discount_percent": e_disc,
                        "original_price": e_orig_price,
                        "tags": [t.strip() for t in e_tags.split(",") if t.strip()],
                        "sku": e_sku.strip(),
                        "status": e_status,
                    },
                    "fabric": {
                        "fabric_name": f_name.strip(),
                        "composition": f_comp.strip(),
                        "material_percentage": f_pct.strip(),
                        "quality_grade": f_grade.strip(),
                        "texture": f_tex.strip(),
                        "thickness": f_thick.strip(),
                        "gsm": f_gsm.strip(),
                        "breathability": f_breath.strip(),
                        "transparency": f_trans.strip(),
                        "stretchability": f_stretch.strip(),
                        "drape": f_drape.strip(),
                        "softness": f_soft.strip(),
                        "comfort": f_comf.strip(),
                        "seasonal_suitability": f_seas.strip(),
                        "lining_material": f_lining.strip(),
                        "inner_fabric": f_inner.strip(),
                    },
                    "measurements": {
                        "saree_length": m_saree_l.strip(),
                        "saree_width": m_saree_w.strip(),
                        "blouse_piece_included": m_blouse_inc.strip(),
                        "blouse_piece_length": m_blouse_len.strip(),
                        "border_dimensions": m_border.strip(),
                        "total_length": m_tot_len.strip(),
                        "chest_bust": m_chest.strip(),
                        "chest": m_chest.strip(),
                        "waist": m_waist.strip(),
                        "hip": m_hip.strip(),
                        "shoulder": m_shoul.strip(),
                        "sleeve_length": m_sleeve.strip(),
                        "sleeve": m_sleeve.strip(),
                        "neck_depth": m_neck_d.strip(),
                        "flare": m_flare.strip(),
                        "kurti_length": m_kurti_len.strip(),
                        "bottom_length": m_bot_len.strip(),
                        "lehenga_length": m_leh_len.strip(),
                        "waist_range": m_waist_rng.strip(),
                        "dupatta_length": m_dup_len.strip(),
                        "dupatta_width": m_dup_wid.strip(),
                        "blouse_measurements": m_blouse_m.strip(),
                        "cancan_available": m_cancan.strip(),
                    },
                    "design": {
                        "stitching_type": d_stitch.strip(),
                        "neck_design": d_neck.strip(),
                        "sleeve_design": d_sleeve.strip(),
                        "back_design": d_back.strip(),
                        "fit": d_fit.strip(),
                        "silhouette": d_sil.strip(),
                        "embroidery": d_emb.strip(),
                        "zari_work": d_zari.strip(),
                        "mirror_work": d_mir.strip(),
                        "sequins": d_seq.strip(),
                        "beads": d_bead.strip(),
                        "stone_work": d_stone.strip(),
                        "thread_work": d_thread.strip(),
                        "craft_method": d_craft.strip(),
                        "print_type": d_print.strip(),
                        "border_design": d_border.strip(),
                        "closure_type": d_close.strip(),
                        "lining_available": d_lin.strip(),
                    },
                    "care": {
                        "washing_method": cr_wash.strip(),
                        "dry_clean": cr_dry.strip(),
                        "ironing_temp": cr_iron.strip(),
                        "storage": cr_stor.strip(),
                        "fabric_specific_care": cr_spec.strip(),
                        "special_precautions": cr_prec.strip(),
                    },
                }
                res1 = admin_update_product(auth_session, edit_pid, upd)
                res2 = admin_set_verification(
                    auth_session,
                    edit_pid,
                    v_all,
                    {k: v_all for k in ("basic", "fabric", "measurements", "design", "package_contents", "care", "images", "origin_authenticity")},
                    origin=v_origin,
                    authenticity_note=v_auth,
                )
                if show_result_fn(res1, "Specifications saved!") and res2.get("success"):
                    st.rerun()

    # ========================================================
    # TAB 4: PRODUCT IMAGES (9-VIEW GALLERY)
    # ========================================================
    with tab_imgs:
        if not products:
            st.info("Add a product first.")
        else:
            pending_img_prods = [p for p in products if not (p.get("images") or [])]
            if pending_img_prods:
                pending_labels = ", ".join(
                    f"`{p['id']}` ({(p.get('basic') or {}).get('sku', p['id'])} — {p['name']})"
                    for p in pending_img_prods
                )
                st.warning(f"📷 **Pending Product Photos ({len(pending_img_prods)}):** {pending_labels}")

            img_pid = st.selectbox(
                "Select Product",
                [p["id"] for p in products],
                format_func=lambda pid: next(
                    (
                        f"{p['id']} ({(p.get('basic') or {}).get('sku', p['id'])}) — {p['name']} [{len(p.get('images') or [])} photo(s)]"
                        for p in products
                        if p["id"] == pid
                    ),
                    pid,
                ),
                key="adm_img_pid",
            )
            img_prod = next(p for p in products if p["id"] == img_pid)

            view_label = st.selectbox("Photo View Type", STANDARD_IMAGE_VIEWS, key="adm_img_view")
            up_file = st.file_uploader(
                "Upload Product Photo (PNG, JPG, JPEG, WEBP · max 5 MB)",
                type=["png", "jpg", "jpeg", "webp"],
                key="adm_img_upload",
            )
            if up_file is not None:
                st.image(up_file.getvalue(), width=220)
                if st.button("📤 Upload Seller Product Photo", key="adm_btn_up", type="primary"):
                    res = admin_upload_product_image(
                        auth_session, img_pid, up_file.getvalue(), up_file.name, view_label=view_label
                    )
                    if show_result_fn(res, "Image uploaded!"):
                        st.rerun()

            st.divider()
            existing_imgs = img_prod.get("images") or []
            if not existing_imgs:
                st.info("No seller photos uploaded for this product yet.")
            else:
                icols = st.columns(3)
                for i, im in enumerate(existing_imgs):
                    with icols[i % 3]:
                        with st.container(border=True):
                            fpath = (BASE_DIR / im.get("path", "")).resolve()
                            if fpath.exists():
                                st.image(str(fpath), use_container_width=True)
                            st.caption(f"{im.get('label')} (`{im.get('image_id')}`)")
                            del_im_ok = st.checkbox("Confirm delete", key=f"adm_im_chk_{im['image_id']}")
                            if st.button("🗑️ Delete Photo", key=f"adm_im_del_{im['image_id']}", disabled=not del_im_ok):
                                dr = admin_delete_product_image(auth_session, img_pid, im["image_id"], confirmed=del_im_ok)
                                if show_result_fn(dr, "Photo deleted."):
                                    st.rerun()

    # ========================================================
    # TAB 5: ORDERS, DIRECT UPI, DELIVERY TRACKING & RETURNS
    # ========================================================
    with tab_orders:
        ord_sub1, ord_sub2 = st.tabs(["🚚 Orders, UPI & Delivery Tracking", "🔄 Returns & Exchanges (RMA)"])
        with ord_sub1:
            st.subheader("Order Management, Direct UPI Verification & Courier Tracking")
            ord_res = admin_list_orders(auth_session)
            all_orders = ord_res.get("orders", []) if ord_res.get("success") else []
            if not all_orders:
                st.info("No orders recorded yet.")
            else:
                st.table([
                    {
                        "Order ID": o.get("order_id", ""),
                        "Customer": o.get("customer_name") or o.get("customer_phone") or "—",
                        "Total": money_fn(o.get("total_price", o.get("total", 0))),
                        "Coupon / Offer": o.get("applied_coupon_code") or o.get("applied_offer_id") or "—",
                        "Discount": money_fn(o.get("discount_amount", 0)),
                        "Payment": o.get("payment_status", "Pending"),
                        "Dispatch": o.get("dispatch_status", "Pending Dispatch"),
                        "Status": o.get("status", "Placed"),
                    }
                    for o in all_orders
                ])
                for o in all_orders:
                    oid = o["order_id"]
                    with st.container(border=True):
                        st.markdown(
                            f"**{oid}** · {o.get('customer_name')} (`{o.get('phone')}`) · "
                            f"**{o.get('product_name')}** (Size {o.get('size')}, Qty {o.get('quantity')}) · {money_fn(o.get('total_price', 0))}"
                        )
                        st.caption(
                            f"Payment: **{o.get('payment_method', 'COD')}** | Status: **{o.get('payment_status', 'Cash on Delivery')}**"
                            + (f" | UPI UTR Ref: `{o.get('upi_transaction_ref')}`" if o.get("upi_transaction_ref") else "")
                            + (f" | AWB: `{o.get('tracking_awb')}`" if o.get("tracking_awb") else "")
                        )
                        oc1, oc2, oc3 = st.columns(3)
                        with oc1:
                            st_opts = list(dict.fromkeys(ORDER_LIFECYCLE_STATUSES + ["Pending", "Awaiting Payment Verification", "Packed", "Dispatched"]))
                            cur_st = o.get("status", "Confirmed")
                            new_st = st.selectbox("Order Status", st_opts, index=st_opts.index(cur_st) if cur_st in st_opts else 0, key=f"adm_ost_{oid}")
                        with oc2:
                            pm_opts = ["Cash on Delivery", "Paid (Cash Collected)", "Pending Manual Verification", "Verified Paid (UPI)", "Payment Failed / Rejected"]
                            cur_pm = o.get("payment_status", "Cash on Delivery")
                            new_pm = st.selectbox("Payment Verification", pm_opts, index=pm_opts.index(cur_pm) if cur_pm in pm_opts else 0, key=f"adm_opm_{oid}")
                        with oc3:
                            dp_opts = ["Pending Dispatch", "Packed", "Dispatched", "Out for Delivery", "Delivered"]
                            cur_dp = o.get("dispatch_status", "Pending Dispatch")
                            new_dp = st.selectbox("Dispatch Status", dp_opts, index=dp_opts.index(cur_dp) if cur_dp in dp_opts else 0, key=f"adm_odp_{oid}")
                        tr1, tr2, tr3 = st.columns(3)
                        with tr1:
                            c_partner = st.text_input("Courier Partner", value=o.get("courier_partner", ""), placeholder="e.g., BlueDart / DTDC", key=f"adm_ocour_{oid}")
                        with tr2:
                            c_awb = st.text_input("Tracking AWB #", value=o.get("tracking_awb", ""), placeholder="Tracking ID", key=f"adm_oawb_{oid}")
                        with tr3:
                            c_eta = st.text_input("Estimated Delivery", value=o.get("estimated_delivery", ""), placeholder="e.g., Within 3 days", key=f"adm_oeta_{oid}")
                        d_note = st.text_input("Dispatch / Tracking Note", value=o.get("dispatch_note", ""), key=f"adm_odn_{oid}")
                        if st.button("💾 Update Order & Tracking", key=f"adm_osave_{oid}", type="primary"):
                            u_res = admin_update_order(
                                auth_session,
                                oid,
                                status=new_st,
                                payment_status=new_pm,
                                dispatch_status=new_dp,
                                dispatch_note=d_note,
                                courier_partner=c_partner,
                                tracking_awb=c_awb,
                                estimated_delivery=c_eta,
                            )
                            if show_result_fn(u_res, "Order updated!"):
                                st.rerun()

        with ord_sub2:
            st.subheader("🔄 Returns, Size Exchanges & Refunds (RMA)")
            ret_did = load_business_config().get("dealer_id")
            ret_res = admin_list_returns(auth_session, dealer_id=ret_did)
            if not ret_res.get("success"):
                st.warning(ret_res.get("error", "Insufficient permissions."))
            else:
                rems = ret_res.get("returns", [])
                if not rems:
                    st.info("No customer return or exchange requests yet.")
                else:
                    for rm in rems:
                        rmid = rm["return_id"]
                        with st.container(border=True):
                            st.markdown(
                                f"**{rmid}** · `{rm['request_type']}` · Order `{rm['order_id']}` · Customer `{rm['customer_id']}` · "
                                f"**{rm.get('product_name')}** (Ordered Size: `{rm.get('ordered_size')}`)"
                            )
                            st.caption(
                                f"Reason: {rm.get('reason')} | Requested Size/Notes: {rm.get('requested_size') or rm.get('exchange_notes') or '—'} | "
                                f"Inspection: **{rm.get('inspection_status', 'Pending Inspection')}** | "
                                f"Status: **{rm.get('status')}** | Refund: **{rm.get('refund_status')}** ({money_fn(rm.get('refund_amount', 0))})"
                            )
                            ev_rel = rm.get("evidence_image_path", "")
                            if ev_rel and (BASE_DIR / ev_rel).resolve().exists():
                                st.image(str((BASE_DIR / ev_rel).resolve()), width=180, caption="Customer Return Evidence")
                            rc1, rc2, rc3 = st.columns(3)
                            with rc1:
                                cur_rs = rm.get("status", "Requested")
                                n_rs = st.selectbox("RMA Status", RETURN_STATUSES, index=RETURN_STATUSES.index(cur_rs) if cur_rs in RETURN_STATUSES else 0, key=f"adm_rmst_{rmid}")
                            with rc2:
                                cur_rf = rm.get("refund_status", "Pending Review")
                                n_rf = st.selectbox("Refund Status", REFUND_STATUSES, index=REFUND_STATUSES.index(cur_rf) if cur_rf in REFUND_STATUSES else 0, key=f"adm_rmrf_{rmid}")
                            with rc3:
                                n_ramt = st.number_input("Refund Amount (₹)", min_value=0.0, max_value=float(rm.get("order_total", 0) or 0), value=float(rm.get("refund_amount", 0) or 0), step=50.0, key=f"adm_rmamt_{rmid}")
                            ic1, ic2 = st.columns(2)
                            with ic1:
                                cur_ins = rm.get("inspection_status", "Pending Inspection")
                                n_ins = st.selectbox("Inspection Status", INSPECTION_STATUSES, index=INSPECTION_STATUSES.index(cur_ins) if cur_ins in INSPECTION_STATUSES else 0, key=f"adm_rmins_{rmid}")
                            with ic2:
                                n_ins_note = st.text_input("Inspection Notes", value=rm.get("inspection_notes", ""), key=f"adm_rminsn_{rmid}")
                            r_restock = st.checkbox("Restore returned item back to stock inventory (if unused/passed inspection)", value=bool(rm.get("restocked", False)), disabled=bool(rm.get("restocked", False)), key=f"adm_rmstk_{rmid}")
                            r_rf_ok = st.checkbox("Explicitly approve manual refund record (no automated gateway payout)", value=rm.get("refund_status") in ("Refund Initiated", "Refund Completed"), key=f"adm_rmrfok_{rmid}")
                            r_note = st.text_input("Admin RMA Note", value=rm.get("admin_note", ""), key=f"adm_rmnote_{rmid}")
                            if st.button("💾 Update Return / Exchange", key=f"adm_rmbtn_{rmid}", type="primary"):
                                rr = admin_update_return_status(
                                    auth_session,
                                    rmid,
                                    n_rs,
                                    refund_status=n_rf,
                                    refund_amount=n_ramt,
                                    admin_note=r_note,
                                    restore_stock=r_restock,
                                    dealer_id=ret_did,
                                    inspection_status=n_ins,
                                    inspection_notes=n_ins_note,
                                    refund_approved=r_rf_ok if n_rf in ("Refund Initiated", "Refund Completed") else None,
                                )
                                if show_result_fn(rr, "RMA updated!"):
                                    st.rerun()

    # ========================================================
    # TAB 5B: OFFERS & COUPONS MANAGEMENT
    # ========================================================
    with tab_offers:
        render_offers_coupons_tab(
            auth_session,
            products,
            categories_existing,
            money_fn=money_fn,
            show_result_fn=show_result_fn,
            dealer_id=load_business_config().get("dealer_id"),
        )

    # ========================================================
    # TAB 6: CUSTOM CONSULTATIONS & VERIFIED REVIEWS MODERATION
    # ========================================================
    with tab_cons:
        cr_sub1, cr_sub2 = st.tabs(["🧵 Custom Design Consultations", "⭐ Verified Reviews Moderation"])
        with cr_sub1:
            st.subheader("Custom Design & Consultation Requests")
            c_res = admin_list_consultations(auth_session)
            reqs = c_res.get("consultations", []) if c_res.get("success") else []
            if not reqs:
                st.info("No consultation requests submitted yet.")
            else:
                for r in reqs:
                    rid = r["request_id"]
                    with st.container(border=True):
                        st.markdown(f"**{rid}** · Customer `{r['customer_id']}` · Status: **{r.get('status')}**")
                        st.write(f"Fabric: {r.get('preferred_fabric') or 'Any'} · Colours: {r.get('preferred_colours')} · Size: {r.get('size')} · Budget: {money_fn(r.get('budget', 0))}")
                        st.write(f"Requirements: {r.get('requirements')}")
                        cs_opts = ["Submitted — Pending Seller Review", "Submitted — Pending Designer Review", "Accepted by Seller", "Needs Clarification", "Declined"]
                        cur_cs = r.get("status", cs_opts[0])
                        new_cs = st.selectbox("Update Request Status", cs_opts, index=cs_opts.index(cur_cs) if cur_cs in cs_opts else 0, key=f"adm_cs_{rid}")
                        if st.button("💾 Update Status", key=f"adm_cs_btn_{rid}", type="primary"):
                            sr = admin_update_consultation_status(auth_session, r["customer_id"], rid, new_cs)
                            if show_result_fn(sr, "Consultation updated!"):
                                st.rerun()
        with cr_sub2:
            st.subheader("⭐ Verified Buyer Product Reviews Moderation")
            rev_did = load_business_config().get("dealer_id")
            revs = admin_list_reviews(auth_session, dealer_id=rev_did).get("reviews", [])
            if not revs:
                st.info("No verified product reviews submitted yet.")
            else:
                for rv in revs:
                    rvid = rv["review_id"]
                    with st.container(border=True):
                        st.markdown(
                            f"**{rvid}** · {rv.get('product_name')} (`★ {rv.get('rating')}/5`) · "
                            f"Buyer: `{rv.get('customer_id')}` · Order: `{rv.get('order_id')}` · Status: **{rv.get('status')}**"
                        )
                        st.write(f"**{rv.get('title')}** — {rv.get('comment')}")
                        rc1, rc2 = st.columns([1, 2])
                        with rc1:
                            new_rst = st.selectbox("Visibility", ["approved", "hidden"], index=0 if rv.get("status") == "approved" else 1, key=f"adm_rv_st_{rvid}")
                        with rc2:
                            rep_txt = st.text_input("Official Boutique Reply", value=rv.get("admin_reply", ""), key=f"adm_rv_rep_{rvid}")
                        if st.button("💾 Save Moderation", key=f"adm_rv_btn_{rvid}", type="primary"):
                            mr = admin_moderate_review(auth_session, rvid, status=new_rst, admin_reply=rep_txt, dealer_id=rev_did)
                            if show_result_fn(mr, "Review updated!"):
                                st.rerun()

    # ========================================================
    # TAB 7: CUSTOMER PAGE PREVIEW
    # ========================================================
    with tab_preview:
        if not products:
            st.info("No products to preview.")
        else:
            prev_pid = st.selectbox(
                "Preview Product Page",
                [p["id"] for p in products],
                format_func=lambda pid: next((f"{p['id']} — {p['name']}" for p in products if p["id"] == pid), pid),
                key="adm_prev_pid",
            )
            prev_prod = next(p for p in products if p["id"] == prev_pid)
            render_product_detail_page(
                prev_prod,
                money_fn=money_fn,
                colour_swatch_fn=colour_swatch_fn,
                preview_mode=True,
                key_prefix="adm_preview",
            )

    # ========================================================
    # TAB 6: EXPORT / IMPORT
    # ========================================================
    with tab_io:
        st.subheader("Export & Import Product Catalogue")
        exp = admin_export_products_json(auth_session)
        if exp.get("success"):
            st.download_button(
                "⬇️ Download products_export.json",
                data=exp["json_text"],
                file_name="tathva_products_export.json",
                mime="application/json",
                use_container_width=True,
            )

        st.divider()
        imp_file = st.file_uploader("Import Catalogue JSON", type=["json"], key="adm_import_json")
        if imp_file is not None:
            imp_confirm = st.checkbox("I confirm replacing the product catalogue (a timestamped backup will be saved automatically).", key="adm_imp_confirm")
            if st.button("📥 Import Catalogue", disabled=not imp_confirm):
                raw_txt = imp_file.getvalue().decode("utf-8", errors="replace")
                imp_res = admin_import_products_json(auth_session, raw_txt)
                if show_result_fn(imp_res, "Catalogue imported!"):
                    st.rerun()

    # ========================================================
    # TAB 9: CUSTOMERS, TREND ADVISOR & GST BILLING
    # ========================================================
    with tab_cust:
        c_sub1, c_sub2, c_sub3, c_sub4 = st.tabs(
            ["👥 Customers", "📊 Business Analytics & Exports", "📈 AI Fashion Trend Advisor", "🧾 Billing, Invoices & GST Reports"]
        )
        with c_sub1:
            st.subheader("Customer Directory")
            cust_res = admin_list_customers(auth_session)
            if not cust_res.get("success"):
                st.warning(cust_res.get("error", "Insufficient permissions."))
            else:
                cust_rows = cust_res.get("customers", [])
                if cust_rows:
                    st.table(cust_rows)
                else:
                    st.info("No customer profiles recorded yet.")

        with c_sub2:
            st.subheader("📊 Smart Business & Inventory Analytics (Actual Store Records)")
            if not (has_staff_permission(auth_session, "analytics") or has_staff_permission(auth_session, "analytics_read")):
                st.warning("Your staff role does not include Analytics permission.")
            else:
                import pandas as pd

                af1, af2 = st.columns(2)
                with af1:
                    an_start = st.text_input("From Date (YYYY-MM-DD, optional)", key="adm_an_start")
                with af2:
                    an_end = st.text_input("To Date (YYYY-MM-DD, optional)", key="adm_an_end")
                an_res = compute_business_analytics(
                    auth_session,
                    start_date=an_start.strip() or None,
                    end_date=an_end.strip() or None,
                    dealer_id=load_business_config().get("dealer_id"),
                )
                if an_res.get("success"):
                    kp = an_res["kpis"]
                    k1, k2, k3, k4, k5 = st.columns(5)
                    k1.metric("Total Sales (Gross)", money_fn(kp["total_sales"]))
                    k2.metric("Net Revenue", money_fn(kp["net_revenue"]))
                    k3.metric("Total Discounts", money_fn(kp["total_discounts"]))
                    k4.metric("Delivery Charges", money_fn(kp["delivery_charges"]))
                    k5.metric("Avg Order Value", money_fn(kp["average_order_value"]))

                    k6, k7, k8, k9 = st.columns(4)
                    k6.metric("Total / Active Orders", f"{kp['total_orders']} / {kp['active_orders']}")
                    k7.metric("Repeat Customers", kp["repeat_customers"])
                    k8.metric("Low-Stock SKUs", kp["low_stock_skus"])
                    k9.metric("Out-of-Stock SKUs", kp["out_of_stock_skus"])

                    if an_res.get("daily_trend"):
                        st.markdown("**Daily Net Revenue Trend**")
                        df_trend = pd.DataFrame(an_res["daily_trend"]).set_index("date")
                        st.line_chart(df_trend[["net_revenue"]])

                    ch1, ch2 = st.columns(2)
                    with ch1:
                        if an_res.get("category_performance"):
                            st.markdown("**Category Revenue Performance**")
                            df_cat = pd.DataFrame(an_res["category_performance"]).set_index("category")
                            st.bar_chart(df_cat[["revenue"]])
                    with ch2:
                        if an_res.get("top_selling_products"):
                            st.markdown("**Top-Selling Products (Units Sold)**")
                            df_top = pd.DataFrame(an_res["top_selling_products"]).set_index("product_name")
                            st.bar_chart(df_top[["units_sold"]])

                    if an_res.get("slow_moving_products"):
                        st.markdown("**Slow-Moving Stock (0 Orders in Selected Period)**")
                        st.table(an_res["slow_moving_products"])
                    if an_res.get("top_customers"):
                        st.markdown("**Customer Purchase Trends**")
                        st.table(an_res["top_customers"])

                    ex1, ex2 = st.columns(2)
                    with ex1:
                        st.download_button(
                            "⬇️ Export Analytics Report (CSV)",
                            data=export_analytics_csv(an_res),
                            file_name="tathva_business_analytics.csv",
                            mime="text/csv",
                            key="adm_dl_an_csv",
                            use_container_width=True,
                        )
                    with ex2:
                        st.download_button(
                            "📊 Export Multi-Sheet Excel (.xlsx)",
                            data=export_analytics_excel_bytes(an_res),
                            file_name="tathva_business_analytics.xlsx",
                            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                            key="adm_dl_an_xlsx",
                            use_container_width=True,
                        )
                else:
                    st.error(an_res.get("error", "Could not compute analytics."))

        with c_sub3:
            st.subheader("📈 AI Fashion Trend Advisor (Grounded in Actual Sales & Wishlist Data)")
            if not has_staff_permission(auth_session, "analytics"):
                st.warning("Your staff role does not include Analytics & Trend Advisor permission.")
            else:
                tr_lang = st.selectbox("Advisory Language", ["English", "Telugu", "Hinglish"], key="adm_trend_lang")
                tr_res = admin_get_fashion_trend_report(
                    auth_session,
                    language=tr_lang,
                    dealer_id=load_business_config().get("dealer_id"),
                )
                if tr_res.get("success"):
                    sig = tr_res.get("signals") or {}
                    tm1, tm2, tm3, tm4 = st.columns(4)
                    tm1.metric("Active Orders", sig.get("total_active_orders", 0))
                    tm2.metric("Top Products Tracked", len(sig.get("top_products", [])))
                    tm3.metric("Restock Priority Items", len(sig.get("restock_opportunities", [])))
                    tm4.metric("Slow-Moving Items", len(sig.get("slow_movers", [])))

                    st.markdown(tr_res.get("insights_markdown", ""))
                    if sig.get("top_categories"):
                        st.markdown("**Top Categories by Units Sold**")
                        st.table(sig["top_categories"])
                    if sig.get("restock_opportunities"):
                        st.markdown("**High-Demand Low-Stock Gaps**")
                        st.table(sig["restock_opportunities"])
                    fc = compute_demand_forecast(dealer_id=load_business_config().get("dealer_id"))
                    if fc.get("sku_forecasts"):
                        st.markdown("**SKU Demand Forecast & Stock Priority**")
                        st.table(fc["sku_forecasts"])
                else:
                    st.error(tr_res.get("error", "Unable to compute fashion trend report."))

        with c_sub4:
            st.subheader("🧾 Billing, PDF Invoices & Validated GST Reports")
            if not has_staff_permission(auth_session, "gst_billing"):
                st.warning("Your staff role does not include Billing & GST Report permission.")
            else:
                cfg_gst = load_business_config()
                gf1, gf2 = st.columns(2)
                with gf1:
                    gst_start = st.text_input("From Date (YYYY-MM-DD, optional)", key="adm_gst_start")
                with gf2:
                    gst_end = st.text_input("To Date (YYYY-MM-DD, optional)", key="adm_gst_end")

                gst_res = admin_generate_gst_report(
                    auth_session,
                    start_date=gst_start.strip() or None,
                    end_date=gst_end.strip() or None,
                    dealer_id=cfg_gst.get("dealer_id"),
                )
                if gst_res.get("success"):
                    gs = gst_res["summary"]
                    gm1, gm2, gm3, gm4, gm5 = st.columns(5)
                    gm1.metric("Active Invoices", gs["invoice_count"])
                    gm2.metric("Taxable Value", money_fn(gs["taxable_sales"]))
                    gm3.metric("CGST + SGST", money_fn(gs["total_cgst"] + gs["total_sgst"]))
                    gm4.metric("IGST", money_fn(gs["total_igst"]))
                    gm5.metric("Gross Sales", money_fn(gs["gross_sales"]))

                    if gs["validation_passed"]:
                        st.success(
                            f"GST Math Validated (0 errors) · Seller GSTIN: `{gs['gstin']}` · "
                            f"Origin State: **{gs['store_state']}** · Credit Notes: **{gs['credit_note_count']}**"
                        )
                    else:
                        st.error(f"Detected {gs['validation_errors']} GST calculation mismatch(es). Inspect rows below.")

                    if gst_res.get("rows"):
                        st.markdown("**B2C Invoice Ledger (Active Orders)**")
                        st.table(gst_res["rows"])
                    if gst_res.get("credit_notes"):
                        st.markdown("**Cancelled Orders / Tax Credit Notes**")
                        st.table(gst_res["credit_notes"])
                    if gst_res.get("hsn_summary"):
                        st.markdown("**HSN-Wise Tax Summary**")
                        st.table(gst_res["hsn_summary"])
                    if gst_res.get("monthly_summary"):
                        st.markdown("**Monthly Sales & GST Summary**")
                        st.table(gst_res["monthly_summary"])

                    st.download_button(
                        "⬇️ Download GSTR-1 Export (CSV)",
                        data=gst_res.get("gstr1_csv", ""),
                        file_name="tathva_gstr1_report.csv",
                        mime="text/csv",
                        key="adm_dl_gstr1",
                    )

                    if all_orders:
                        st.divider()
                        st.markdown("**Download Individual Order Tax Invoice (PDF)**")
                        sel_inv_oid = st.selectbox(
                            "Select Order",
                            [o["order_id"] for o in all_orders],
                            format_func=lambda oid: next(
                                (f"{oid} — {o.get('customer_name')} ({money_fn(o.get('total_price', 0))})" for o in all_orders if o["order_id"] == oid),
                                oid,
                            ),
                            key="adm_inv_oid",
                        )
                        inv_order = next((o for o in all_orders if o["order_id"] == sel_inv_oid), None)
                        if inv_order:
                            pdf_res = generate_order_invoice_pdf_bytes(inv_order, cfg_gst)
                            if pdf_res.get("success"):
                                st.download_button(
                                    f"📄 Download Invoice PDF ({sel_inv_oid})",
                                    data=pdf_res["pdf_bytes"],
                                    file_name=pdf_res["filename"],
                                    mime="application/pdf",
                                    key=f"adm_dl_pdf_{sel_inv_oid}",
                                    type="primary",
                                )
                else:
                    st.error(gst_res.get("error", "Unable to build GST report."))

    # ========================================================
    # TAB 10: BUSINESS SETTINGS & BRANDING
    # ========================================================
    with tab_biz:
        st.subheader("Dealer Storefront Branding & Policies")
        cfg = load_business_config()
        logo_up = st.file_uploader("Upload Boutique Logo (PNG/JPG/WEBP · max 5 MB)", type=["png", "jpg", "jpeg", "webp"], key="adm_logo_up")
        if logo_up is not None:
            st.image(logo_up.getvalue(), width=140)
            if st.button("🖼️ Save Boutique Logo", key="adm_save_logo", type="primary"):
                lr = save_business_logo(logo_up.getvalue(), logo_up.name)
                if show_result_fn(lr, "Logo updated!"):
                    st.rerun()

        with st.form("adm_biz_settings_form"):
            bz1, bz2 = st.columns(2)
            with bz1:
                b_name = st.text_input("Business Name", value=cfg.get("business_name", "TATHVA"))
                b_legal_name = st.text_input("Legal Business Name (for Tax Invoices)", value=cfg.get("legal_business_name", ""))
                b_sub = st.text_input("Sub-Tagline", value=cfg.get("sub_tagline", ""))
                b_tag = st.text_input("Brand Positioning", value=cfg.get("brand_tagline", ""))
                b_phone = st.text_input("Contact Phone", value=cfg.get("contact_phone", ""))
                b_email = st.text_input("Contact Email", value=cfg.get("contact_email", ""))
                b_addr = st.text_input("Boutique Address", value=cfg.get("address", ""))
            with bz2:
                cols_cfg = cfg.get("colours", {})
                c_wine = st.text_input("Royal Wine Hex", value=cols_cfg.get("royal_wine", "#6D1748"))
                c_pink = st.text_input("Vibrant Pink Hex", value=cols_cfg.get("vibrant_pink", "#E94E91"))
                c_gold = st.text_input("Antique Gold Hex", value=cols_cfg.get("antique_gold", "#D6A63C"))
                c_teal = st.text_input("Peacock Teal Hex", value=cols_cfg.get("peacock_teal", "#087E78"))
                soc = cfg.get("social_links", {})
                s_ig = st.text_input("Instagram URL", value=soc.get("instagram", ""))
                s_fb = st.text_input("Facebook URL", value=soc.get("facebook", ""))

            b_cats = st.text_input("Configured Categories (comma-separated)", value=", ".join(cfg.get("categories", [])))
            dc1, dc2, dc3 = st.columns(3)
            with dc1:
                b_dealer_id = st.text_input("Dealer Isolation ID", value=cfg.get("dealer_id", "tathva_default"))
            with dc2:
                b_del_fee = st.number_input("Standard Delivery Charge (₹)", min_value=0.0, value=float(cfg.get("delivery_charge", 0.0) or 0.0), step=25.0)
            with dc3:
                b_free_thr = st.number_input("Free Delivery Threshold (₹, 0 = always free)", min_value=0.0, value=float(cfg.get("free_delivery_threshold", 0.0) or 0.0), step=500.0)
            g1, g2, g3, g4, g5 = st.columns(5)
            with g1:
                b_gst_reg = st.checkbox("GST Registered Boutique", value=bool(cfg.get("gst_registered") or cfg.get("gstin")))
                b_gstin = st.text_input("Seller GSTIN (15 chars, optional)", value=cfg.get("gstin", ""))
            with g2:
                b_state = st.text_input("Store Origin State (GST)", value=cfg.get("store_state", "Telangana"))
            with g3:
                b_state_code = st.text_input("GST State Code (2 digits)", value=cfg.get("state_code", get_state_code(cfg.get("store_state", "Telangana"))))
            with g4:
                b_inv_pre = st.text_input("Invoice Prefix", value=cfg.get("invoice_prefix", "TATHVA-INV"))
            with g5:
                tx_modes = ["inclusive", "exclusive"]
                cur_tm = cfg.get("gst_tax_mode", "inclusive")
                b_tax_mode = st.selectbox("Catalogue GST Mode", tx_modes, index=tx_modes.index(cur_tm) if cur_tm in tx_modes else 0)
            b_about = st.text_area("About the Boutique", value=cfg.get("about_boutique", ""))
            b_ship = st.text_area("Shipping Policy", value=cfg.get("shipping_policy", ""))
            b_ret = st.text_area("Return Policy", value=cfg.get("return_policy", ""))
            b_priv = st.text_area("Privacy Policy", value=cfg.get("privacy_policy", ""))
            b_terms = st.text_area("Terms & Conditions", value=cfg.get("terms_conditions", ""))
            save_bz = st.form_submit_button("💾 Save Business Settings", use_container_width=True)

        if save_bz:
            gst_ok, gst_clean_or_err = validate_gstin(b_gstin)
            if not gst_ok:
                st.error(gst_clean_or_err)
            elif b_gst_reg and not gst_clean_or_err:
                st.error("Enter a valid 15-character GSTIN when 'GST Registered Boutique' is enabled (or uncheck it if unregistered).")
            else:
                s_res = save_business_config(
                    {
                        "business_name": b_name.strip() or "TATHVA",
                        "legal_business_name": b_legal_name.strip(),
                        "gst_registered": bool(b_gst_reg and gst_clean_or_err),
                        "sub_tagline": b_sub.strip(),
                        "brand_tagline": b_tag.strip(),
                        "contact_phone": b_phone.strip(),
                        "contact_email": b_email.strip(),
                        "address": b_addr.strip(),
                        "gstin": gst_clean_or_err,
                        "store_state": b_state.strip() or "Telangana",
                        "state_code": get_state_code(b_state, b_state_code) or b_state_code.strip(),
                        "invoice_prefix": b_inv_pre.strip() or "TATHVA-INV",
                        "gst_tax_mode": b_tax_mode,
                        "colours": {"royal_wine": c_wine.strip(), "vibrant_pink": c_pink.strip(), "antique_gold": c_gold.strip(), "peacock_teal": c_teal.strip()},
                        "social_links": {"instagram": s_ig.strip(), "facebook": s_fb.strip()},
                        "dealer_id": b_dealer_id.strip() or "tathva_default",
                        "delivery_charge": float(b_del_fee),
                        "free_delivery_threshold": float(b_free_thr),
                        "categories": [x.strip() for x in b_cats.split(",") if x.strip()],
                        "about_boutique": b_about.strip(),
                        "shipping_policy": b_ship.strip(),
                        "return_policy": b_ret.strip(),
                        "privacy_policy": b_priv.strip(),
                        "terms_conditions": b_terms.strip(),
                    }
                )
                if show_result_fn(s_res, "Business settings saved!"):
                    st.rerun()

        st.divider()
        st.subheader("💬 WhatsApp Business Cloud API Integration")
        wa_ov = admin_get_whatsapp_overview(auth_session)
        if wa_ov.get("success"):
            wst = wa_ov["status"]
            if wst["configured"]:
                st.success(f"{wst['status_label']} (Graph API {wst['api_version']})")
            else:
                st.warning(
                    f"{wst['status_label']}. To enable live dispatches, set real `WHATSAPP_PHONE_NUMBER_ID` and "
                    "`WHATSAPP_ACCESS_TOKEN` values in `.env`. Messages are never faked when unconfigured."
                )

            with st.form("adm_wa_send_form"):
                wc1, wc2 = st.columns([1, 2])
                with wc1:
                    wa_phone = st.text_input("Customer Mobile (10 digits / E.164)", key="adm_wa_phone")
                    wa_cat = st.selectbox("Message Category", ["transactional", "order_update", "promotional", "abandoned_cart"], key="adm_wa_cat")
                with wc2:
                    wa_msg = st.text_area("Message Text", placeholder="Hello from TATHVA! Your order has been dispatched...", key="adm_wa_msg")
                wa_send = st.form_submit_button("📤 Send WhatsApp Message", use_container_width=True, disabled=not wst["configured"])
            if wa_send:
                wres = admin_send_whatsapp_message(auth_session, wa_phone, wa_msg, category=wa_cat)
                if show_result_fn(wres, "WhatsApp message sent!"):
                    st.rerun()

            if wa_ov.get("logs"):
                st.markdown("**Recent WhatsApp Dispatch Audit Log**")
                st.table(wa_ov["logs"][:15])

    # ========================================================
    # TAB 11: DATABASE, STAFF ROLES, BACKUP & AUDIT LOGS
    # ========================================================
    with tab_sys:
        sys_s1, sys_s2 = st.tabs(["🛡️ DB, Backups & Audit", "👥 Staff Roles & Permissions"])
        with sys_s1:
            st.subheader("Database Migration, Backups & Audit Trail")
            db_info = get_database_backend_info()
            st.info(f"Database Engine: **{db_info['engine'].upper()}** — {db_info['note']}")
            if st.button("🔄 Sync JSON Data to Relational Database (SQLite)", key="adm_db_mig", type="primary"):
                m_res = migrate_json_to_db()
                show_result_fn(m_res, f"Migrated: {m_res.get('migrated_counts')}")
            st.table([get_db_table_counts()])

            st.divider()
            if not has_staff_permission(auth_session, "backups"):
                st.warning("Your role does not have backup/restore permissions.")
            else:
                if st.button("📦 Create Full System Backup (.zip)", key="adm_mk_bak", type="primary"):
                    b_res = create_system_backup("admin")
                    show_result_fn(b_res, f"Created {b_res.get('filename')} ({b_res.get('file_count')} files)")

                backups = list_backups()
                if backups:
                    st.table(backups)
                    sel_bak = st.selectbox("Select Backup to Restore", [b["filename"] for b in backups], key="adm_rest_sel")
                    rest_ok = st.checkbox("I confirm overwriting current data/memory files with this backup.", key="adm_rest_ok")
                    if st.button("♻️ Restore Selected Backup", disabled=not rest_ok, key="adm_rest_btn"):
                        r_res = restore_backup(sel_bak, confirmed=rest_ok)
                        show_result_fn(r_res, "Backup restored.")

            st.divider()
            st.markdown("**Recent Security & Business Audit Logs**")
            logs = get_audit_logs(limit=30)
            if logs:
                st.table(logs)
            else:
                st.caption("No audit events recorded yet.")

        with sys_s2:
            st.subheader("👥 Boutique Staff Accounts & Role-Based Permissions")
            with st.expander("🔑 Change My Password", expanded=False):
                with st.form("adm_own_pw_form"):
                    ow_cur = st.text_input("Current Password", type="password", key="adm_ow_cur")
                    ow_new1 = st.text_input("New Password (min 8 chars)", type="password", key="adm_ow_n1")
                    ow_new2 = st.text_input("Confirm New Password", type="password", key="adm_ow_n2")
                    if st.form_submit_button("Update My Password", use_container_width=True):
                        if ow_new1 != ow_new2:
                            st.error("New passwords do not match.")
                        else:
                            pw_res = change_own_password(auth_session, ow_cur, ow_new1)
                            if pw_res.get("success"):
                                st.success(pw_res["message"])
                                st.session_state["admin_auth_session"] = None
                                st.rerun()
                            else:
                                st.error(pw_res.get("error", "Could not change password."))

            with st.expander("🛡️ Role & Permission Matrix"):
                st.table(get_role_permissions_matrix())

            if not has_staff_permission(auth_session, "staff_manage"):
                st.warning("Only `super_admin` / `store_owner` / primary Admin accounts can create or edit staff roles.")
            else:
                with st.form("adm_create_staff_form"):
                    sc1, sc2 = st.columns(2)
                    with sc1:
                        st_user = st.text_input("Staff Username (min 3 chars)", key="adm_st_u")
                        st_name = st.text_input("Full Name", key="adm_st_n")
                    with sc2:
                        st_role = st.selectbox("Assigned Role", STAFF_ROLES, key="adm_st_r")
                        st_pass = st.text_input("Temporary Password (min 8 chars)", type="password", key="adm_st_p")
                    if st.form_submit_button("➕ Create Staff Account", use_container_width=True):
                        cr = admin_create_staff(auth_session, st_user, st_pass, st_role, full_name=st_name)
                        if show_result_fn(cr, "Staff user created!"):
                            st.rerun()

                st_res = admin_list_staff(auth_session)
                staff_rows = st_res.get("staff", []) if st_res.get("success") else []
                if staff_rows:
                    st.table(staff_rows)
                    managed = [s for s in staff_rows if s.get("role") != "admin"]
                    for ms in managed:
                        mu = ms["username"]
                        with st.container(border=True):
                            mc1, mc2, mc3 = st.columns([1.5, 1.2, 1])
                            mc1.markdown(f"**{ms.get('full_name')}** (`{mu}`) · Active: **{ms.get('active')}**")
                            n_role = mc2.selectbox("Role", STAFF_ROLES, index=STAFF_ROLES.index(ms["role"]) if ms["role"] in STAFF_ROLES else 0, key=f"adm_sr_{mu}")
                            n_act = mc3.checkbox("Active", value=bool(ms.get("active", True)), key=f"adm_sa_{mu}")
                            if st.button("💾 Save Role / Access", key=f"adm_sbtn_{mu}", type="primary"):
                                if show_result_fn(admin_update_staff(auth_session, mu, role=n_role, active=n_act), "Updated staff"):
                                    st.rerun()
                            rp1, rp2 = st.columns([2, 1])
                            new_staff_pw = rp1.text_input("Reset Staff Password (min 8 chars)", type="password", key=f"adm_rpw_{mu}")
                            if rp2.button("🔑 Reset Password", key=f"adm_rpw_btn_{mu}", use_container_width=True):
                                if show_result_fn(admin_reset_staff_password(auth_session, mu, new_staff_pw), f"Password reset for {mu}"):
                                    st.rerun()

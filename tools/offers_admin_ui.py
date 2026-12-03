from datetime import date, timedelta

import streamlit as st

from tools.abandoned_cart_tool import (
    admin_scan_abandoned_carts,
    admin_send_abandoned_cart_reminder,
)
from tools.loyalty_tool import (
    admin_adjust_customer_points,
    admin_get_loyalty_overview,
    admin_save_loyalty_config,
)
from tools.offers_tool import (
    admin_delete_coupon,
    admin_delete_offer,
    admin_get_coupon_analytics,
    admin_list_offers,
    admin_save_coupon,
    admin_save_offer,
    admin_toggle_coupon,
    admin_toggle_offer,
    format_rule_summary,
)


def render_offers_coupons_tab(
    auth_session,
    products,
    categories_existing,
    *,
    money_fn,
    show_result_fn,
    dealer_id=None,
):
    st.subheader("🎟️ Offers, Coupons & Promotional Discounts")
    st.caption(
        "Create percentage, fixed-amount, and Buy X Get Y offers scoped to the entire boutique, "
        "selected categories, or individual outfits. All validation and pricing runs strictly on the server."
    )

    analytics = admin_get_coupon_analytics(auth_session, dealer_id=dealer_id)
    if not analytics.get("success"):
        st.error(analytics.get("error", "Could not load offers analytics."))
        return

    summary = analytics.get("summary", {})
    offers = admin_list_offers(auth_session, dealer_id=dealer_id).get("offers", [])
    coupons = analytics.get("coupons", [])
    redemptions = analytics.get("redemptions", [])

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Active Offers", summary.get("active_offers", 0), delta=f"{summary.get('total_offers', 0)} total")
    k2.metric("Active Coupons", summary.get("active_coupons", 0), delta=f"{summary.get('total_coupons', 0)} total")
    k3.metric("Total Redemptions", summary.get("total_redemptions", 0))
    k4.metric("Discounts Granted", money_fn(summary.get("total_discount_given", 0)))

    prod_ids = [p.get("id") for p in products if p.get("id")]
    prod_name_map = {p.get("id"): f"{p.get('id')} — {p.get('name')}" for p in products if p.get("id")}
    cat_options = sorted(set(categories_existing or ["Saree", "Traditional Dress", "Kurti", "Lehenga"]))

    sec_cpn, sec_ofr, sec_hist, sec_loy, sec_ab = st.tabs(
        [
            "🎫 Discount Coupons",
            "🏷️ Automatic & Buy-X-Get-Y Offers",
            "📊 Usage Stats & Redemption History",
            "🎁 Loyalty & Referrals",
            "🛒 Abandoned Cart Recovery",
        ]
    )

    # ========================================================
    # SUB-TAB 1: COUPON CODES
    # ========================================================
    with sec_cpn:
        st.markdown("#### ➕ Create New Discount Coupon")
        with st.form("adm_create_coupon_form"):
            c1, c2, c3 = st.columns(3)
            with c1:
                c_code = st.text_input("Coupon Code *", placeholder="e.g., ROYAL15 or FESTIVE500", key="adm_nc_code")
                c_title = st.text_input("Display Title *", placeholder="e.g., Festive Silk Discount", key="adm_nc_title")
                c_type = st.selectbox("Discount Type", ["percentage", "fixed", "bxgy"], format_func=lambda x: {"percentage": "Percentage (% Off)", "fixed": "Fixed Amount (₹ Off)", "bxgy": "Buy X Get Y"}[x], key="adm_nc_type")
                c_val = st.number_input("Discount Value (% or ₹)", min_value=0.0, value=15.0, step=5.0, key="adm_nc_val")
            with c2:
                c_min = st.number_input("Minimum Order Value (₹)", min_value=0.0, value=1500.0, step=100.0, key="adm_nc_min")
                c_cap = st.number_input("Maximum Discount Cap (₹, 0 = no cap)", min_value=0.0, value=1000.0, step=100.0, key="adm_nc_cap")
                c_start = st.date_input("Start Date", value=date.today(), key="adm_nc_start")
                c_exp = st.date_input("Expiry Date", value=date.today() + timedelta(days=30), key="adm_nc_exp")
            with c3:
                c_tot_lim = st.number_input("Total Usage Limit (0 = unlimited)", min_value=0, value=100, step=5, key="adm_nc_tot")
                c_cust_lim = st.number_input("Per-Customer Limit (0 = unlimited)", min_value=0, value=1, step=1, key="adm_nc_clim")
                c_scope = st.selectbox("Applies To", ["storewide", "category", "product"], key="adm_nc_scope")
                c_active = st.checkbox("Active immediately", value=True, key="adm_nc_act")

            bx1, bx2, bx3 = st.columns(3)
            with bx1:
                c_buy_q = st.number_input("Buy X Qty (Buy X Get Y)", min_value=1, value=2, step=1, key="adm_nc_bq")
            with bx2:
                c_get_q = st.number_input("Get Y Qty (Buy X Get Y)", min_value=1, value=1, step=1, key="adm_nc_gq")
            with bx3:
                c_bx_pct = st.number_input("Reward Item % Off (100 = Free)", min_value=1.0, max_value=100.0, value=100.0, step=5.0, key="adm_nc_bpct")

            sc1, sc2 = st.columns(2)
            with sc1:
                c_cats = st.multiselect("Target Categories (if Scope = category)", cat_options, key="adm_nc_cats")
            with sc2:
                c_prods = st.multiselect("Target Products (if Scope = product)", prod_ids, format_func=lambda x: prod_name_map.get(x, x), key="adm_nc_prods")

            c_desc = st.text_input("Short Terms / Description", placeholder="Shown to shoppers inside Available Coupons.", key="adm_nc_desc")
            create_cpn_btn = st.form_submit_button("🎟️ Save New Coupon", use_container_width=True)

        if create_cpn_btn:
            res = admin_save_coupon(
                auth_session,
                {
                    "code": c_code,
                    "title": c_title,
                    "description": c_desc,
                    "discount_type": c_type,
                    "discount_value": c_val,
                    "buy_qty": int(c_buy_q),
                    "get_qty": int(c_get_q),
                    "bxgy_discount_percent": c_bx_pct,
                    "min_order_value": c_min,
                    "max_discount_cap": c_cap,
                    "start_date": c_start.isoformat(),
                    "expiry_date": c_exp.isoformat(),
                    "total_usage_limit": int(c_tot_lim),
                    "per_customer_limit": int(c_cust_lim),
                    "scope_type": c_scope,
                    "target_categories": c_cats,
                    "target_products": c_prods,
                    "active": c_active,
                },
                dealer_id=dealer_id,
            )
            if show_result_fn(res, "Coupon created!"):
                st.rerun()

        st.divider()
        st.markdown(f"#### Existing Coupons ({len(coupons)})")
        if not coupons:
            st.info("No coupons configured yet. Create your first coupon above.")
        else:
            for cpn in coupons:
                cid = cpn["coupon_id"]
                used = int(cpn.get("usage_count", 0) or 0)
                tlim = int(cpn.get("total_usage_limit", 0) or 0)
                lim_lbl = f"{used} / {tlim}" if tlim > 0 else f"{used} / ∞"
                with st.container(border=True):
                    r1, r2, r3 = st.columns([2.4, 1.2, 1.2])
                    with r1:
                        badge = "🟢 Active" if cpn.get("active") else "⏸️ Paused"
                        st.markdown(f"**`{cpn['code']}` — {cpn['title']}** · {badge}")
                        st.caption(
                            f"{format_rule_summary(cpn)} | Valid: {cpn.get('start_date')} → {cpn.get('expiry_date') or 'No expiry'} | "
                            f"Uses: **{lim_lbl}** (Per customer: {cpn.get('per_customer_limit') or '∞'})"
                        )
                    with r2:
                        if cpn.get("active"):
                            if st.button("⏸️ Deactivate", key=f"adm_cpn_off_{cid}", use_container_width=True):
                                show_result_fn(admin_toggle_coupon(auth_session, cid, False, dealer_id=dealer_id), "Deactivated")
                                st.rerun()
                        else:
                            if st.button("▶️ Activate", key=f"adm_cpn_on_{cid}", type="primary", use_container_width=True):
                                show_result_fn(admin_toggle_coupon(auth_session, cid, True, dealer_id=dealer_id), "Activated")
                                st.rerun()
                    with r3:
                        del_chk = st.checkbox("Confirm delete", key=f"adm_cpn_delchk_{cid}")
                        if st.button("🗑️ Delete", key=f"adm_cpn_del_{cid}", disabled=not del_chk, use_container_width=True):
                            if show_result_fn(admin_delete_coupon(auth_session, cid, confirmed=del_chk, dealer_id=dealer_id), "Deleted"):
                                st.rerun()

                    with st.expander(f"✏️ Edit Coupon `{cpn['code']}`"):
                        with st.form(f"adm_edit_cpn_{cid}"):
                            e1, e2, e3 = st.columns(3)
                            with e1:
                                ec_title = st.text_input("Title", value=cpn.get("title", ""), key=f"ec_t_{cid}")
                                ec_type = st.selectbox("Type", ["percentage", "fixed", "bxgy"], index=["percentage", "fixed", "bxgy"].index(cpn.get("discount_type", "percentage")), key=f"ec_ty_{cid}")
                                ec_val = st.number_input("Value", min_value=0.0, value=float(cpn.get("discount_value", 0) or 0), step=5.0, key=f"ec_v_{cid}")
                            with e2:
                                ec_min = st.number_input("Min Order (₹)", min_value=0.0, value=float(cpn.get("min_order_value", 0) or 0), step=100.0, key=f"ec_m_{cid}")
                                ec_cap = st.number_input("Max Cap (₹)", min_value=0.0, value=float(cpn.get("max_discount_cap", 0) or 0), step=100.0, key=f"ec_c_{cid}")
                                ec_exp = st.text_input("Expiry (YYYY-MM-DD)", value=cpn.get("expiry_date", ""), key=f"ec_e_{cid}")
                            with e3:
                                ec_tot = st.number_input("Total Limit", min_value=0, value=int(cpn.get("total_usage_limit", 0) or 0), step=1, key=f"ec_tl_{cid}")
                                ec_cl = st.number_input("Per Customer Limit", min_value=0, value=int(cpn.get("per_customer_limit", 1) or 0), step=1, key=f"ec_cl_{cid}")
                                ec_act = st.checkbox("Active", value=bool(cpn.get("active", True)), key=f"ec_ac_{cid}")
                            save_ec = st.form_submit_button("💾 Save Coupon Changes", use_container_width=True)
                        if save_ec:
                            upd = admin_save_coupon(
                                auth_session,
                                {
                                    "code": cpn["code"],
                                    "title": ec_title,
                                    "description": cpn.get("description", ""),
                                    "discount_type": ec_type,
                                    "discount_value": ec_val,
                                    "buy_qty": cpn.get("buy_qty", 2),
                                    "get_qty": cpn.get("get_qty", 1),
                                    "bxgy_discount_percent": cpn.get("bxgy_discount_percent", 100),
                                    "min_order_value": ec_min,
                                    "max_discount_cap": ec_cap,
                                    "start_date": cpn.get("start_date") or date.today().isoformat(),
                                    "expiry_date": ec_exp.strip(),
                                    "total_usage_limit": int(ec_tot),
                                    "per_customer_limit": int(ec_cl),
                                    "scope_type": cpn.get("scope_type", "storewide"),
                                    "target_categories": cpn.get("target_categories", []),
                                    "target_products": cpn.get("target_products", []),
                                    "active": ec_act,
                                },
                                coupon_id=cid,
                                dealer_id=dealer_id,
                            )
                            if show_result_fn(upd, "Coupon updated!"):
                                st.rerun()

    # ========================================================
    # SUB-TAB 2: AUTOMATIC OFFERS & BUY X GET Y
    # ========================================================
    with sec_ofr:
        st.markdown("#### 🏷️ Create Automatic Boutique / Category / Buy X Get Y Offer")
        with st.form("adm_create_offer_form"):
            o1, o2, o3 = st.columns(3)
            with o1:
                o_title = st.text_input("Offer Title *", placeholder="e.g., Festive Silk Week 10% OFF or Buy 2 Get 1 Kurti", key="adm_no_title")
                o_type = st.selectbox("Offer Type", ["percentage", "fixed", "bxgy"], format_func=lambda x: {"percentage": "Percentage (% Off)", "fixed": "Fixed Amount (₹ Off)", "bxgy": "Buy X Get Y"}[x], key="adm_no_type")
                o_val = st.number_input("Discount Value (% or ₹)", min_value=0.0, value=10.0, step=5.0, key="adm_no_val")
            with o2:
                o_min = st.number_input("Minimum Order Value (₹)", min_value=0.0, value=0.0, step=100.0, key="adm_no_min")
                o_cap = st.number_input("Maximum Discount Cap (₹, 0 = no cap)", min_value=0.0, value=1500.0, step=100.0, key="adm_no_cap")
                o_start = st.date_input("Start Date", value=date.today(), key="adm_no_start")
            with o3:
                o_exp = st.date_input("Expiry Date", value=date.today() + timedelta(days=30), key="adm_no_exp")
                o_scope = st.selectbox("Applies To", ["storewide", "category", "product"], key="adm_no_scope")
                o_active = st.checkbox("Active immediately", value=True, key="adm_no_act")

            ob1, ob2, ob3 = st.columns(3)
            with ob1:
                o_buy_q = st.number_input("Buy X Units", min_value=1, value=2, step=1, key="adm_no_bq")
            with ob2:
                o_get_q = st.number_input("Get Y Units", min_value=1, value=1, step=1, key="adm_no_gq")
            with ob3:
                o_bx_pct = st.number_input("Reward Discount % (100 = Free)", min_value=1.0, max_value=100.0, value=100.0, step=5.0, key="adm_no_bpct")

            os1, os2 = st.columns(2)
            with os1:
                o_cats = st.multiselect("Target Categories (Scope = category)", cat_options, key="adm_no_cats")
            with os2:
                o_prods = st.multiselect("Target Products (Scope = product)", prod_ids, format_func=lambda x: prod_name_map.get(x, x), key="adm_no_prods")

            o_desc = st.text_input("Offer Banner Description", placeholder="Displayed cleanly on Homepage & eligible Product Cards.", key="adm_no_desc")
            create_ofr_btn = st.form_submit_button("🏷️ Save New Offer", use_container_width=True)

        if create_ofr_btn:
            res = admin_save_offer(
                auth_session,
                {
                    "title": o_title,
                    "description": o_desc,
                    "offer_type": o_type,
                    "discount_value": o_val,
                    "buy_qty": int(o_buy_q),
                    "get_qty": int(o_get_q),
                    "bxgy_discount_percent": o_bx_pct,
                    "min_order_value": o_min,
                    "max_discount_cap": o_cap,
                    "start_date": o_start.isoformat(),
                    "expiry_date": o_exp.isoformat(),
                    "scope_type": o_scope,
                    "target_categories": o_cats,
                    "target_products": o_prods,
                    "active": o_active,
                },
                dealer_id=dealer_id,
            )
            if show_result_fn(res, "Offer saved!"):
                st.rerun()

        st.divider()
        st.markdown(f"#### Configured Offers ({len(offers)})")
        if not offers:
            st.info("No automatic offers created yet.")
        else:
            for ofr in offers:
                oid = ofr["offer_id"]
                with st.container(border=True):
                    r1, r2, r3 = st.columns([2.4, 1.2, 1.2])
                    with r1:
                        st.markdown(f"**{ofr['title']}** · {'🟢 Active' if ofr.get('active') else '⏸️ Inactive'} (`{oid}`)")
                        st.caption(f"{format_rule_summary(ofr)} | Valid: {ofr.get('start_date')} → {ofr.get('expiry_date') or 'Open'}")
                    with r2:
                        if ofr.get("active"):
                            if st.button("⏸️ Deactivate", key=f"adm_ofr_off_{oid}", use_container_width=True):
                                show_result_fn(admin_toggle_offer(auth_session, oid, False, dealer_id=dealer_id), "Offer paused")
                                st.rerun()
                        else:
                            if st.button("▶️ Activate", key=f"adm_ofr_on_{oid}", type="primary", use_container_width=True):
                                show_result_fn(admin_toggle_offer(auth_session, oid, True, dealer_id=dealer_id), "Offer activated")
                                st.rerun()
                    with r3:
                        od_chk = st.checkbox("Confirm delete", key=f"adm_ofr_dchk_{oid}")
                        if st.button("🗑️ Delete", key=f"adm_ofr_del_{oid}", disabled=not od_chk, use_container_width=True):
                            if show_result_fn(admin_delete_offer(auth_session, oid, confirmed=od_chk, dealer_id=dealer_id), "Offer deleted"):
                                st.rerun()

                    with st.expander(f"✏️ Edit Offer `{oid}`"):
                        with st.form(f"adm_edit_ofr_{oid}"):
                            eo1, eo2 = st.columns(2)
                            with eo1:
                                eo_title = st.text_input("Title", value=ofr.get("title", ""), key=f"eo_t_{oid}")
                                eo_val = st.number_input("Value", min_value=0.0, value=float(ofr.get("discount_value", 0) or 0), step=5.0, key=f"eo_v_{oid}")
                            with eo2:
                                eo_min = st.number_input("Min Order (₹)", min_value=0.0, value=float(ofr.get("min_order_value", 0) or 0), step=100.0, key=f"eo_m_{oid}")
                                eo_exp = st.text_input("Expiry (YYYY-MM-DD)", value=ofr.get("expiry_date", ""), key=f"eo_e_{oid}")
                            eo_act = st.checkbox("Active", value=bool(ofr.get("active", True)), key=f"eo_ac_{oid}")
                            save_eo = st.form_submit_button("💾 Save Offer Changes", use_container_width=True)
                        if save_eo:
                            upd = admin_save_offer(
                                auth_session,
                                {
                                    "title": eo_title,
                                    "description": ofr.get("description", ""),
                                    "offer_type": ofr.get("offer_type", "percentage"),
                                    "discount_value": eo_val,
                                    "buy_qty": ofr.get("buy_qty", 2),
                                    "get_qty": ofr.get("get_qty", 1),
                                    "bxgy_discount_percent": ofr.get("bxgy_discount_percent", 100),
                                    "min_order_value": eo_min,
                                    "max_discount_cap": ofr.get("max_discount_cap", 0),
                                    "start_date": ofr.get("start_date") or date.today().isoformat(),
                                    "expiry_date": eo_exp.strip(),
                                    "scope_type": ofr.get("scope_type", "storewide"),
                                    "target_categories": ofr.get("target_categories", []),
                                    "target_products": ofr.get("target_products", []),
                                    "active": eo_act,
                                },
                                offer_id=oid,
                                dealer_id=dealer_id,
                            )
                            if show_result_fn(upd, "Offer updated!"):
                                st.rerun()

    # ========================================================
    # SUB-TAB 3: USAGE STATS & REDEMPTION HISTORY
    # ========================================================
    with sec_hist:
        st.markdown("#### 📊 Coupon Performance & Usage Limits")
        if coupons:
            st.table(
                [
                    {
                        "Code": c.get("code"),
                        "Rule": format_rule_summary(c),
                        "Used": int(c.get("usage_count", 0) or 0),
                        "Total Limit": c.get("total_usage_limit") or "Unlimited",
                        "Per Customer": c.get("per_customer_limit") or "Unlimited",
                        "Expiry": c.get("expiry_date") or "No expiry",
                        "Status": "Active" if c.get("active") else "Paused",
                    }
                    for c in coupons
                ]
            )
        else:
            st.info("No coupon statistics available yet.")

        st.markdown("#### 🧾 Customer Redemption History")
        if redemptions:
            st.table(
                [
                    {
                        "Redemption ID": r.get("redemption_id"),
                        "Order ID": r.get("order_id"),
                        "Customer": r.get("customer_id"),
                        "Code / Offer": r.get("coupon_code") or r.get("offer_id") or "—",
                        "Subtotal": money_fn(r.get("subtotal", 0)),
                        "Discount": money_fn(r.get("discount_amount", 0)),
                        "Final Total": money_fn(r.get("final_total", 0)),
                        "Status": r.get("status", "applied"),
                        "Redeemed At": str(r.get("redeemed_at", ""))[:19],
                    }
                    for r in redemptions
                ]
            )
        else:
            st.info("No coupon or offer redemptions recorded yet.")

    # ========================================================
    # SUB-TAB 4: LOYALTY POINTS & REFERRALS
    # ========================================================
    with sec_loy:
        st.markdown("#### 🎁 Loyalty Points, Rewards & Referrals")
        loy_ov = admin_get_loyalty_overview(auth_session, dealer_id=dealer_id)
        l_cfg = loy_ov.get("config", {})
        with st.form("adm_loyalty_cfg_form"):
            lc1, lc2, lc3 = st.columns(3)
            with lc1:
                l_act = st.checkbox("Enable Loyalty & Referral Program", value=bool(l_cfg.get("active", True)))
                l_rate = st.number_input("Points Earned per ₹100 Spent", min_value=0, value=int(l_cfg.get("points_per_100_inr", 2)), step=1)
                l_val = st.number_input("1 Point Value (₹)", min_value=0.1, value=float(l_cfg.get("point_value_inr", 1.0)), step=0.5)
            with lc2:
                l_min = st.number_input("Minimum Points to Redeem", min_value=0, value=int(l_cfg.get("min_redeem_points", 50)), step=10)
                l_cap = st.number_input("Max Redeemable % of Subtotal", min_value=1.0, max_value=100.0, value=float(l_cfg.get("max_redeem_percent", 25.0)), step=5.0)
            with lc3:
                l_r1 = st.number_input("Referrer Bonus Points", min_value=0, value=int(l_cfg.get("referral_bonus_referrer", 100)), step=25)
                l_r2 = st.number_input("New Customer Referral Bonus", min_value=0, value=int(l_cfg.get("referral_bonus_referee", 50)), step=25)
            if st.form_submit_button("💾 Save Loyalty Rules", use_container_width=True):
                s_res = admin_save_loyalty_config(
                    auth_session,
                    {
                        "active": l_act,
                        "points_per_100_inr": int(l_rate),
                        "point_value_inr": float(l_val),
                        "min_redeem_points": int(l_min),
                        "max_redeem_percent": float(l_cap),
                        "referral_bonus_referrer": int(l_r1),
                        "referral_bonus_referee": int(l_r2),
                    },
                    dealer_id=dealer_id,
                )
                if show_result_fn(s_res, "Loyalty configuration saved!"):
                    st.rerun()

        st.divider()
        with st.form("adm_loyalty_adj_form"):
            st.markdown("**Manual Point Adjustment (Audit Logged)**")
            ac1, ac2, ac3 = st.columns(3)
            with ac1:
                adj_cid = st.text_input("Customer Mobile (10-digit)", key="adm_loy_cid")
            with ac2:
                adj_pts = st.number_input("Points (+/-)", value=50, step=10, key="adm_loy_pts")
            with ac3:
                adj_note = st.text_input("Reason / Note", value="VIP appreciation bonus", key="adm_loy_note")
            if st.form_submit_button("✨ Apply Adjustment", use_container_width=True):
                ar = admin_adjust_customer_points(auth_session, adj_cid, int(adj_pts), note=adj_note, dealer_id=dealer_id)
                if show_result_fn(ar, "Points updated!"):
                    st.rerun()

        accs = loy_ov.get("accounts", [])
        if accs:
            st.table(
                [
                    {
                        "Customer": a.get("customer_id"),
                        "Referral Code": a.get("referral_code"),
                        "Balance (Pts)": a.get("points_balance", 0),
                        "Lifetime Earned": a.get("lifetime_earned", 0),
                        "Lifetime Redeemed": a.get("lifetime_redeemed", 0),
                    }
                    for a in accs
                ]
            )
        ltxs = loy_ov.get("transactions", [])
        if ltxs:
            st.caption("Recent Loyalty Transactions")
            st.table(ltxs[:15])

    # ========================================================
    # SUB-TAB 5: ABANDONED CART RECOVERY (CONSENT-GATED)
    # ========================================================
    with sec_ab:
        st.markdown("#### 🛒 Abandoned Cart Recovery (Opt-In Consent Required)")
        st.caption(
            "Only customers who explicitly opted in to reminder notifications inside their Cart / Loyalty profile "
            "are eligible for outreach. Live WhatsApp sending activates only when Cloud API credentials are present in `.env`."
        )
        inact_mins = st.number_input("Inactivity Window (minutes)", min_value=1, max_value=10080, value=30, step=15, key="adm_ab_mins")
        ab_scan = admin_scan_abandoned_carts(auth_session, min_inactive_minutes=int(inact_mins), dealer_id=dealer_id)
        elig = ab_scan.get("eligible_with_consent", [])
        no_con = ab_scan.get("skipped_no_consent", [])
        cool = ab_scan.get("skipped_cooldown", [])

        ab1, ab2, ab3 = st.columns(3)
        ab1.metric("Eligible (Consented)", len(elig))
        ab2.metric("Skipped (No Consent)", len(no_con))
        ab3.metric("In Cooldown (24h)", len(cool))

        rec_cpn = st.text_input("Optional Recovery Coupon Code to Mention", placeholder="e.g., WELCOME10", key="adm_ab_cpn")
        if elig:
            for item in elig:
                cid = item["customer_id"]
                with st.container(border=True):
                    st.markdown(f"**Customer `{cid}`** · {item['items_count']} item(s) · Value: **{money_fn(item['cart_total'])}**")
                    st.caption(f"Items: {item['summary']} | Last activity: {item['last_activity'][:19]}")
                    if st.button("📩 Trigger Consented Reminder", key=f"adm_ab_send_{cid}", type="primary"):
                        res = admin_send_abandoned_cart_reminder(auth_session, cid, coupon_code=rec_cpn, dealer_id=dealer_id)
                        show_result_fn(res, "Recovery log recorded.")
                        st.rerun()
        else:
            st.info("No opted-in abandoned carts ready right now.")

        ab_logs = ab_scan.get("logs", [])
        if ab_logs:
            st.markdown("**Recovery Dispatch Logs**")
            st.table(
                [
                    {
                        "ID": l.get("recovery_id"),
                        "Customer": l.get("customer_id"),
                        "Channel": l.get("channel"),
                        "Status": l.get("delivery_status"),
                        "Detail": l.get("detail"),
                        "At": str(l.get("created_at", ""))[:19],
                    }
                    for l in ab_logs[:15]
                ]
            )

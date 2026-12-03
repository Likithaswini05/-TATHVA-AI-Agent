import streamlit as st

from tools.audit_tool import get_audit_logs
from tools.backup_tool import create_system_backup, list_backups
from tools.commercial_tool import (
    ENQUIRY_STATUSES,
    HANDOVER_CHECKLIST,
    ONBOARDING_STEPS,
    QUOTATION_STATUSES,
    authenticate_owner,
    generate_quotation_pdf_bytes,
    has_owner_account,
    logout_owner,
    owner_create_quotation,
    owner_list_enquiries,
    owner_list_onboarding,
    owner_list_quotations,
    owner_update_enquiry,
    owner_update_onboarding,
    owner_update_quotation_status,
    setup_initial_owner,
    verify_owner_session,
)
from tools.db_store import get_database_backend_info, get_db_table_counts

st.set_page_config(
    page_title="TATHVA Owner Portal | Private Commercial Management",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
<style>
@import url('https://fonts.googleapis.com/css2?family=Playfair+Display:wght@500;600;700&family=Poppins:wght@300;400;500;600&display=swap');
html, body, .stApp { font-family: 'Poppins', sans-serif !important; background: #FAF8F5 !important; color: #1F2937 !important; }
h1, h2, h3, h4 { font-family: 'Playfair Display', serif !important; color: #111827 !important; }
.stApp p, .stApp span, .stApp label, .stApp li { color: #1F2937 !important; }
section[data-testid="stSidebar"] { background: #F3EDE5 !important; border-right: 2px solid #D6A63C !important; }
.section-title { font-family: 'Playfair Display', serif; font-size: 28px; font-weight: 700; color: #111827 !important; border-bottom: 2px solid #D6A63C; padding-bottom: 6px; margin: 10px 0 18px 0; }
div[data-testid="stMetric"] { background: #FFFFFF !important; border: 1.5px solid #D6A63C !important; border-radius: 12px !important; padding: 12px !important; }
[data-testid="stMetricValue"] * { color: #172554 !important; font-weight: 700 !important; }
table { background: #FFFFFF !important; color: #1F2937 !important; }
thead th { background: #EDE5DA !important; color: #111827 !important; }
tbody td { background: #FFFFFF !important; color: #1F2937 !important; }
.stTextInput input, .stNumberInput input, .stTextArea textarea { background: #FFFFFF !important; color: #111827 !important; border: 1.5px solid #C8B69E !important; }
.stTextInput input::placeholder, .stTextArea textarea::placeholder { color: #6B7280 !important; }
div.stButton > button, div.stFormSubmitButton > button, div.stDownloadButton > button { background: #6D1748 !important; color: #FFFFFF !important; border: 1.5px solid #D6A63C !important; border-radius: 8px !important; font-weight: 600 !important; }
div.stButton > button *, div.stFormSubmitButton > button *, div.stDownloadButton > button * { color: #FFFFFF !important; }
div.stButton > button:disabled { background: #EDE5DA !important; color: #1F2937 !important; }
div.stButton > button:disabled * { color: #1F2937 !important; }
button[data-baseweb="tab"] { background: #F3EDE5 !important; border: 1.5px solid #D6A63C !important; border-radius: 8px 8px 0 0 !important; }
button[data-baseweb="tab"] * { color: #1F2937 !important; }
button[data-baseweb="tab"][aria-selected="true"] { background: #6D1748 !important; }
button[data-baseweb="tab"][aria-selected="true"] * { color: #FFFFFF !important; }
</style>
""",
    unsafe_allow_html=True,
)

if "owner_auth_session" not in st.session_state:
    st.session_state["owner_auth_session"] = None

with st.sidebar:
    st.markdown("## 🛡️ TATHVA Owner")
    st.caption("Private Commercial & Licensing Portal")
    if verify_owner_session(st.session_state.get("owner_auth_session")):
        st.success(f"Owner: {st.session_state['owner_auth_session'].get('username')}")
    else:
        st.info("Owner authentication required")

st.markdown('<div class="section-title">🛡️ TATHVA Private Owner Portal</div>', unsafe_allow_html=True)

owner_session = st.session_state.get("owner_auth_session")
if not verify_owner_session(owner_session):
    st.info("Authorized TATHVA Owner access only. Commercial quotations and dealer enquiries are strictly private.")

    if not has_owner_account():
        st.warning("No Owner account exists yet. Create the initial Owner account below (or set `TATHVA_OWNER_USERNAME` & `TATHVA_OWNER_PASSWORD` in `.env`).")
        with st.form("owner_setup_form"):
            ou = st.text_input("Create Owner Username (min 3 chars)")
            op1 = st.text_input("Create Owner Password (min 8 chars)", type="password")
            op2 = st.text_input("Confirm Owner Password", type="password")
            if st.form_submit_button("🛡️ Create Owner Account"):
                if op1 != op2:
                    st.error("Passwords do not match.")
                else:
                    sr = setup_initial_owner(ou, op1)
                    if sr.get("success"):
                        st.success(sr["message"])
                        st.rerun()
                    else:
                        st.error(sr.get("error", "Setup failed."))

    with st.form("owner_login_form"):
        u = st.text_input("Owner Username", key="own_u")
        p = st.text_input("Owner Password", type="password", key="own_p")
        if st.form_submit_button("🔓 Sign In as TATHVA Owner", use_container_width=True):
            auth = authenticate_owner(u, p)
            if auth.get("success"):
                st.session_state["owner_auth_session"] = auth["session"]
                st.rerun()
            else:
                st.error(auth.get("error", "Authentication failed."))
    st.stop()

hl, hr = st.columns([3, 1])
with hl:
    st.success(f"Authenticated as **{owner_session.get('username')}** (`role: owner`)")
with hr:
    if st.button("🚪 Sign Out", use_container_width=True):
        logout_owner(owner_session)
        st.session_state["owner_auth_session"] = None
        st.rerun()

enquiries = owner_list_enquiries(owner_session).get("enquiries", [])
quotations = owner_list_quotations(owner_session).get("quotations", [])
onboarding_recs = owner_list_onboarding(owner_session).get("records", [])

m1, m2, m3, m4 = st.columns(4)
with m1:
    st.metric("Dealer Enquiries", len(enquiries))
with m2:
    st.metric("Private Quotations", len(quotations))
with m3:
    st.metric("Accepted Deals", sum(1 for q in quotations if q.get("status") == "Accepted"))
with m4:
    st.metric("Active Onboardings", len(onboarding_recs))

t_enq, t_qt, t_onb, t_sec = st.tabs(
    [
        "📩 Dealer Enquiries",
        "💼 Private Quotations & PDF",
        "🚀 16-Step Onboarding & Handover",
        "🛡️ Security & Audit Logs",
    ]
)

with t_enq:
    st.subheader("Dealer Enquiries")
    if not enquiries:
        st.info("No dealer enquiries submitted yet.")
    for e in enquiries:
        eid = e["enquiry_id"]
        with st.container(border=True):
            st.markdown(f"### {e['business_name']} (`{eid}`) — **{e['status']}**")
            st.write(f"**Dealer:** {e['dealer_name']} | **Phone:** {e['phone']} | **Email:** {e['email']} | **Location:** {e['location']}")
            st.write(f"**Type:** {e.get('business_type')} | **Preferred Contact:** {e.get('preferred_contact_method')}")
            if e.get("required_features"):
                st.write(f"**Requested Capabilities:** {', '.join(e['required_features'])}")
            if e.get("challenges"):
                st.write(f"**Challenges:** {e['challenges']}")
            c1, c2 = st.columns([1.2, 2])
            with c1:
                cur_idx = ENQUIRY_STATUSES.index(e["status"]) if e["status"] in ENQUIRY_STATUSES else 0
                new_st = st.selectbox("Status", ENQUIRY_STATUSES, index=cur_idx, key=f"own_est_{eid}")
            with c2:
                notes = st.text_input("Private Owner Notes", value=e.get("owner_notes", ""), key=f"own_enote_{eid}")
            if st.button("💾 Save Enquiry Update", key=f"own_ebtn_{eid}"):
                r = owner_update_enquiry(owner_session, eid, new_st, owner_notes=notes)
                if r.get("success"):
                    st.success(r["message"])
                    st.rerun()
                else:
                    st.error(r.get("error"))

with t_qt:
    st.subheader("Create Private Dealer Quotation")
    if not enquiries:
        st.info("Wait for or submit a dealer enquiry first before creating a quotation.")
    else:
        with st.form("owner_create_quote_form"):
            sel_eid = st.selectbox(
                "Select Dealer Enquiry",
                [e["enquiry_id"] for e in enquiries],
                format_func=lambda eid: next((f"{eid} — {e['business_name']} ({e['dealer_name']})" for e in enquiries if e["enquiry_id"] == eid), eid),
            )
            q1, q2 = st.columns(2)
            with q1:
                neg_amt = st.number_input("Negotiated One-Time License Amount (₹)", min_value=1000.0, value=25000.0, step=1000.0)
                setup_amt = st.number_input("Installation & Training Cost (₹)", min_value=0.0, value=5000.0, step=500.0)
                maint_amt = st.number_input("Optional Annual Maintenance (₹/yr)", min_value=0.0, value=6000.0, step=500.0)
            with q2:
                val_days = st.number_input("Quotation Validity (Days)", min_value=1, max_value=90, value=14, step=1)
                feats = st.multiselect(
                    "Agreed Features Included",
                    [
                        "Customer Storefront & Custom Branding",
                        "Telugu / English / Hinglish Voice Shopping Agent",
                        "Style Studio & Fashion Companion (22 Tools)",
                        "Private Admin Dashboard (Products, UPI/COD, Dispatch)",
                        "Product Passport & QR Generation",
                        "SQLite / PostgreSQL Migration & Backup Tools",
                    ],
                    default=["Customer Storefront & Custom Branding", "Private Admin Dashboard (Products, UPI/COD, Dispatch)"],
                )
            tp_note = st.text_area(
                "Third-Party Operating Costs Note",
                value="Cloud hosting, domain renewal, Groq AI API usage, database hosting, SMS/WhatsApp, and payment gateway fees are paid separately at actuals.",
            )
            q_notes = st.text_area("Private Terms / Notes (Optional)")
            if st.form_submit_button("📝 Generate Private Quotation", use_container_width=True):
                qr = owner_create_quotation(
                    owner_session,
                    enquiry_id=sel_eid,
                    negotiated_amount=neg_amt,
                    selected_features=feats,
                    installation_training_cost=setup_amt,
                    optional_maintenance_cost=maint_amt,
                    third_party_costs_note=tp_note,
                    validity_days=int(val_days),
                    notes=q_notes,
                )
                if qr.get("success"):
                    st.success(qr["message"])
                    st.rerun()
                else:
                    st.error(qr.get("error"))

    st.divider()
    st.subheader("Existing Private Quotations (Strictly Confidential)")
    for q in quotations:
        qid = q["quotation_id"]
        with st.container(border=True):
            st.markdown(
                f"### `{qid}` — {q['business_name']} ({q['dealer_name']}) · Status: **{q['status']}**"
            )
            st.write(
                f"One-Time Total: **₹{q['total_agreed_onetime']:,.2f}** "
                f"(License ₹{q['negotiated_software_amount']:,.2f} + Setup/Training ₹{q['installation_training_cost']:,.2f}) · "
                f"Optional Maintenance: ₹{q['optional_maintenance_cost']:,.2f}/yr · Valid Until: {q['valid_until']}"
            )
            qc1, qc2, qc3 = st.columns([1.2, 1.2, 1])
            with qc1:
                q_idx = QUOTATION_STATUSES.index(q["status"]) if q["status"] in QUOTATION_STATUSES else 0
                nq_st = st.selectbox("Update Status", QUOTATION_STATUSES, index=q_idx, key=f"own_qst_{qid}")
            with qc2:
                acc_ok = st.checkbox("Confirm deal accepted (if Accepted)", key=f"own_qacc_{qid}")
                if st.button("💾 Save Status", key=f"own_qbtn_{qid}"):
                    ur = owner_update_quotation_status(owner_session, qid, nq_st, accepted_confirmed=acc_ok)
                    if ur.get("success"):
                        st.success(ur["message"])
                        st.rerun()
                    else:
                        st.error(ur.get("error"))
            with qc3:
                pdf_res = generate_quotation_pdf_bytes(owner_session, qid)
                if pdf_res.get("success"):
                    st.download_button(
                        "📄 Download Quotation PDF",
                        data=pdf_res["pdf_bytes"],
                        file_name=pdf_res["filename"],
                        mime="application/pdf",
                        key=f"own_pdf_{qid}",
                        use_container_width=True,
                    )

with t_onb:
    st.subheader("16-Step Dealer Onboarding & Handover Tracker")
    if not onboarding_recs:
        st.info("Mark a quotation as 'Accepted' (with confirmation) to start a dealer onboarding & handover tracker.")
    for rec in onboarding_recs:
        oid = rec["onboarding_id"]
        with st.container(border=True):
            st.markdown(f"### `{oid}` — {rec['business_name']} ({rec['dealer_name']})")
            comp_steps = st.multiselect(
                "Completed Onboarding Steps",
                ONBOARDING_STEPS,
                default=[s for s in rec.get("completed_steps", []) if s in ONBOARDING_STEPS],
                key=f"own_onb_steps_{oid}",
            )
            st.progress(len(comp_steps) / len(ONBOARDING_STEPS), text=f"{len(comp_steps)} / {len(ONBOARDING_STEPS)} steps completed")
            chk_state = {}
            st.markdown("**Handover Checklist**")
            c1, c2 = st.columns(2)
            for idx, item in enumerate(HANDOVER_CHECKLIST):
                with (c1 if idx % 2 == 0 else c2):
                    chk_state[item] = st.checkbox(item, value=bool(rec.get("handover_checklist", {}).get(item)), key=f"own_chk_{oid}_{idx}")
            ins_notes = st.text_area("Installation & Handover Notes", value=rec.get("install_notes", ""), key=f"own_onb_n_{oid}")
            if st.button("💾 Save Onboarding & Handover", key=f"own_onb_btn_{oid}"):
                or_res = owner_update_onboarding(owner_session, oid, comp_steps, chk_state, ins_notes)
                if or_res.get("success"):
                    st.success(or_res["message"])
                    st.rerun()
                else:
                    st.error(or_res.get("error"))

with t_sec:
    st.subheader("Database Status, Backups & Owner Audit Trail")
    st.info(f"Database: {get_database_backend_info()['note']}")
    st.table([get_db_table_counts()])
    if st.button("📦 Create Owner Backup Archive"):
        br = create_system_backup("owner")
        st.success(f"Created {br.get('filename')} ({br.get('file_count')} files)")
    baks = list_backups()
    if baks:
        st.table(baks)
    logs = get_audit_logs(limit=40)
    if logs:
        st.markdown("**Recent Audit Log**")
        st.table(logs)

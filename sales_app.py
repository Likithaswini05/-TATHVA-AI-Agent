import streamlit as st

from tools.commercial_tool import ONBOARDING_STEPS, submit_dealer_enquiry
from tools.demo_data import (
    PRESENTATION_PAGES,
    build_fresh_demo_state,
)
from tools.demo_presentation_ui import (
    render_demo_ai_assistant,
    render_demo_fashion_studio,
    render_demo_owner_dashboard,
    render_demo_product_details,
)
from tools.storefront_ui import render_customer_storefront

st.set_page_config(
    page_title="TATHVA | AI Fashion Business Platform",
    page_icon="👑",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ============================================================
# TATHVA LUXURY COMMERCIAL & PRESENTATION THEME
# Palette: Royal Wine (#6D1748 / #4A1235), Antique Gold (#D6A63C), Warm Ivory (#FAF8F5)
# Policy: ZERO fixed software prices ("Pricing Available on Request")
# ============================================================

st.markdown(
    """
<style>
@import url('https://fonts.googleapis.com/css2?family=Playfair+Display:wght@500;600;700&family=Inter:wght@400;500;600;700&display=swap');

:root {
    --primary-color: #6D1748;
    --background-color: #FAF8F5;
    --text-color: #1F2937;
}

html, body, .stApp, [data-testid="stAppViewContainer"], [data-testid="stMain"] {
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif !important;
    background-color: #FAF8F5 !important;
    background-image: none !important;
    color: #1F2937 !important;
}

h1, h2, h3, h4, h5, h6 {
    font-family: 'Playfair Display', Georgia, serif !important;
    color: #111827 !important;
}

[data-testid="stMain"] p,
[data-testid="stMain"] li,
[data-testid="stMain"] label,
[data-testid="stMain"] span {
    color: #1F2937 !important;
}

/* Deep Royal Wine Presentation Sidebar with High-Contrast White Text */
section[data-testid="stSidebar"],
section[data-testid="stSidebar"] > div {
    background-color: #4A1235 !important;
    background-image: none !important;
    border-right: 2px solid #D6A63C !important;
}

section[data-testid="stSidebar"] h1,
section[data-testid="stSidebar"] h2,
section[data-testid="stSidebar"] h3,
section[data-testid="stSidebar"] p,
section[data-testid="stSidebar"] span,
section[data-testid="stSidebar"] label,
section[data-testid="stSidebar"] div,
section[data-testid="stSidebar"] li {
    color: #FFFFFF !important;
}

section[data-testid="stSidebar"] hr {
    border-color: rgba(214, 166, 60, 0.5) !important;
}

.sales-sidebar-brand {
    background-color: rgba(255, 255, 255, 0.08);
    border: 1.5px solid #D6A63C;
    border-radius: 14px;
    padding: 14px 10px;
    text-align: center;
    margin-bottom: 12px;
}

.sales-sidebar-pill {
    display: inline-block;
    background-color: rgba(214, 166, 60, 0.22);
    border: 1px solid #D6A63C;
    color: #FFFFFF !important;
    border-radius: 999px;
    padding: 3px 11px;
    font-size: 11.5px;
    font-weight: 600;
    margin-top: 6px;
}

/* Hero & Luxury Cards */
.sales-hero {
    background: linear-gradient(125deg, #6D1748 0%, #D6A63C 65%, #4A1235 100%);
    padding: 4px;
    border-radius: 22px;
    margin-bottom: 20px;
}

.sales-hero-in {
    background: #FFFFFF;
    border-radius: 18px;
    padding: 38px 30px;
    text-align: center;
}

.sales-card {
    background: #FFFFFF;
    border: 1.5px solid #D6A63C;
    border-top: 4px solid #6D1748;
    border-radius: 14px;
    padding: 18px;
    margin-bottom: 14px;
}

.demo-badge {
    display: inline-block;
    background: #FFF2F7;
    color: #6D1748 !important;
    border: 1.5px solid #6D1748;
    border-radius: 999px;
    padding: 3px 11px;
    font-size: 11.5px;
    font-weight: 700;
    vertical-align: middle;
}

.pill {
    display: inline-block;
    background: #F3EDE5;
    color: #111827 !important;
    border: 1px solid #D6A63C;
    border-radius: 999px;
    padding: 3px 12px;
    font-size: 12px;
    font-weight: 600;
}

.section-title {
    font-family: 'Playfair Display', Georgia, serif !important;
    font-size: 27px;
    font-weight: 700;
    color: #111827 !important;
    border-bottom: 2px solid #D6A63C;
    padding-bottom: 6px;
    margin: 10px 0 16px 0;
}

/* Primary vs Secondary Buttons */
button[kind="primary"],
button[data-testid="stBaseButton-primary"],
div.stFormSubmitButton > button {
    background-color: #6D1748 !important;
    color: #FFFFFF !important;
    border: 1.5px solid #D6A63C !important;
    border-radius: 9px !important;
    font-weight: 600 !important;
}

button[kind="primary"] *,
button[data-testid="stBaseButton-primary"] *,
div.stFormSubmitButton > button * {
    color: #FFFFFF !important;
}

button[kind="secondary"],
button[data-testid="stBaseButton-secondary"] {
    background-color: #FFFFFF !important;
    color: #111827 !important;
    border: 1.5px solid #D6A63C !important;
    border-radius: 9px !important;
    font-weight: 600 !important;
}

button[kind="secondary"] *,
button[data-testid="stBaseButton-secondary"] * {
    color: #111827 !important;
}

/* Metrics & Tables */
div[data-testid="stMetric"] {
    background: #FFFFFF !important;
    border: 1.5px solid #D6A63C !important;
    border-radius: 12px !important;
    padding: 12px !important;
}

[data-testid="stMetricValue"] * {
    color: #172554 !important;
    font-weight: 700 !important;
}

[data-testid="stTable"], table {
    background-color: #FFFFFF !important;
    color: #1F2937 !important;
}

thead th {
    background-color: #F3EDE5 !important;
    color: #111827 !important;
    border-bottom: 2px solid #D6A63C !important;
}

/* Form Inputs */
.stTextInput input,
.stNumberInput input,
.stSelectbox div[data-baseweb="select"],
.stMultiSelect div[data-baseweb="select"],
.stTextArea textarea {
    background-color: #FFFFFF !important;
    color: #111827 !important;
    border-radius: 9px !important;
}

/* Tabs */
button[data-baseweb="tab"] {
    background-color: #F3EDE5 !important;
    color: #111827 !important;
    border-radius: 8px 8px 0 0 !important;
    font-weight: 600 !important;
}

button[data-baseweb="tab"][aria-selected="true"] {
    background-color: #6D1748 !important;
    color: #FFFFFF !important;
}

button[data-baseweb="tab"][aria-selected="true"] * {
    color: #FFFFFF !important;
}

[data-testid="stMain"] [data-testid="stAlert"] {
    background-color: #FFFFFF !important;
    border: 1px solid #D6A63C !important;
    border-left: 5px solid #6D1748 !important;
}

[data-testid="stMain"] [data-testid="stAlert"] * {
    color: #111827 !important;
}
</style>
""",
    unsafe_allow_html=True,
)


def _init_sales_state():
    if "demo_state" not in st.session_state:
        st.session_state["demo_state"] = build_fresh_demo_state()
    if "sales_nav" not in st.session_state or st.session_state["sales_nav"] not in PRESENTATION_PAGES:
        st.session_state["sales_nav"] = PRESENTATION_PAGES[0]
    if "pending_sales_nav" in st.session_state:
        nxt = st.session_state.pop("pending_sales_nav")
        if nxt in PRESENTATION_PAGES:
            st.session_state["sales_nav"] = nxt


_init_sales_state()
ds = st.session_state["demo_state"]


def _go_sales(target_page, store_subpage=None, product_id=None):
    st.session_state["pending_sales_nav"] = target_page
    if store_subpage is not None:
        ds["store_page"] = store_subpage
    if product_id is not None:
        ds["store_product_id"] = product_id
    st.rerun()


# ============================================================
# PRESENTATION NAVIGATION SIDEBAR (REQUIREMENT 5)
# ============================================================
with st.sidebar:
    st.markdown(
        """
        <div class="sales-sidebar-brand">
            <h2 style="margin:0; color:#FFFFFF !important;">👑 TATHVA</h2>
            <p style="margin:4px 0 0 0; font-size:12px; color:#F5E6C8 !important; font-weight:600;">
                AI Fashion Business Platform
            </p>
            <span class="sales-sidebar-pill">Pricing Available on Request</span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    sales_page = st.radio(
        "Dealer Presentation Menu",
        PRESENTATION_PAGES,
        key="sales_nav",
    )

    st.divider()
    st.caption(
        "Every Fashion Business Is Unique. Explore the live interactive storefront, AI stylist, "
        "fashion studio, and owner operations safely in DEMO mode."
    )


def _render_enquiry_form(default_type="Request a Quote"):
    is_demo = default_type == "Book a Free Demo"
    title = "📞 Request a Personalized Live Demo" if is_demo else "📩 Request a Personalized Private Quote"
    st.markdown(f'<div class="section-title">{title}</div>', unsafe_allow_html=True)
    st.info(
        "**Pricing Available on Request.** Every Fashion Business Is Unique — "
        "submit your boutique profile below and the TATHVA owner will arrange a walkthrough and private commercial quote."
    )
    form_key = f"dealer_enquiry_form_{'demo' if is_demo else 'quote'}"
    with st.form(form_key):
        c1, c2 = st.columns(2)
        with c1:
            inq_type = st.selectbox(
                "Enquiry Type",
                ["Request a Quote", "Book a Free Demo", "Contact Sales"],
                index=1 if is_demo else 0,
            )
            biz_name = st.text_input("Business / Boutique Name *")
            dealer_name = st.text_input("Your Full Name *")
            phone = st.text_input("Contact Phone *", placeholder="10–15 digits")
            email = st.text_input("Business Email *")
        with c2:
            location = st.text_input("City & State *")
            biz_type = st.selectbox(
                "Business Type",
                [
                    "Women's Designer Boutique",
                    "Silk Saree Showroom",
                    "Ethnic Wear Retailer",
                    "Custom Tailoring Studio",
                    "Multi-Category Fashion Dealer",
                ],
            )
            pref_contact = st.selectbox("Preferred Contact Method", ["Phone / Call", "Video Demo Call", "Email"])
            req_feats = st.multiselect(
                "Interested Capabilities",
                [
                    "Customer Online Storefront & Custom Branding",
                    "Telugu / English / Hinglish AI Voice Shopping",
                    "Complete Product Specs & 9-View Gallery",
                    "My Style Studio & Fashion Companion (Wardrobe, Match & Blouse Tools)",
                    "Private Admin Dashboard (Orders, UPI Verification & Dispatch)",
                    "Product Passport & QR Verification",
                ],
                default=[
                    "Customer Online Storefront & Custom Branding",
                    "Telugu / English / Hinglish AI Voice Shopping",
                ],
            )
        challenges = st.text_area(
            "Current Business Challenges",
            placeholder="e.g., Manual WhatsApp order handling, fabric/size queries, UPI bank verification tracking...",
        )
        notes = st.text_area(
            "Additional Requirements",
            placeholder="Share your approximate catalogue size, custom branding needs, or preferred demo schedule...",
        )
        btn_lbl = "📞 Schedule My Free TATHVA Demo" if is_demo else "📨 Submit Private Quote Request"
        submit_btn = st.form_submit_button(btn_lbl, use_container_width=True)

    if submit_btn:
        res = submit_dealer_enquiry(
            business_name=biz_name,
            dealer_name=dealer_name,
            phone=phone,
            email=email,
            location=location,
            business_type=biz_type,
            challenges=challenges,
            required_features=req_feats,
            preferred_contact_method=pref_contact,
            additional_requirements=notes,
            inquiry_type=inq_type,
        )
        if res.get("success"):
            st.success(res["message"])
        else:
            st.error(res.get("error", "Could not submit enquiry."))


# ============================================================
# 1. OVERVIEW PAGE
# ============================================================
if sales_page == "🏠 Overview":
    st.markdown(
        """
        <div class="sales-hero">
            <div class="sales-hero-in">
                <span class="pill">One-Time Software Purchase · Private Commercial Negotiation</span>
                <h1>👑 TATHVA — Your Fashion Business. Reimagined with AI.</h1>
                <p style="font-size:18px; font-weight:600; color:#6D1748 !important; margin-bottom:10px;">
                    Live Customer Storefront · Telugu/English/Hinglish AI Voice Shopping · Fashion Studio · Private Owner Portal
                </p>
                <p style="max-width:760px; margin:0 auto; font-size:15px;">
                    Don't just read feature lists — launch our interactive <strong>Customer Website Preview</strong>
                    and <strong>Owner Dashboard Demo</strong> right below to experience every click as your shopper and store manager.
                </p>
                <p style="margin-top:12px;"><strong>Pricing Available on Request · Contact Us for a Personalized Quote</strong></p>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Primary Dealer CTAs (Requirement 1 & 3)
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        if st.button("👗 View Customer Website", key="ov_btn_cust", type="primary", use_container_width=True):
            _go_sales("👗 Customer Website", store_subpage="🏠 Home")
    with c2:
        if st.button("🔐 View Owner Dashboard Demo", key="ov_btn_owner", type="primary", use_container_width=True):
            _go_sales("🔐 Owner Dashboard")
    with c3:
        if st.button("🎙️ Try AI Shopping Assistant", key="ov_btn_ai", use_container_width=True):
            _go_sales("🎙️ AI Shopping Assistant")
    with c4:
        if st.button("📩 Request a Quote", key="ov_btn_quote", use_container_width=True):
            _go_sales("📩 Request a Quote")

    st.markdown('<div class="section-title">Explore TATHVA Live Demos</div>', unsafe_allow_html=True)
    pcols = st.columns(3)
    preview_cards = [
        (
            "👗 Customer Website Preview",
            "Open the actual TATHVA customer storefront inside safe DEMO mode with Desktop & Mobile viewports, boutique branding, sample garment images, cart, wishlist, and checkout simulation.",
            "Open Customer Storefront",
            "👗 Customer Website",
        ),
        (
            "🎙️ AI Shopping Assistant",
            "Test natural Telugu, Tenglish, Hinglish, and English queries (`Naaku 3000 lopu pink dresses chupinchu`), voice controls with honest fallback, and side-by-side product comparisons.",
            "Try AI Shopping Demo",
            "🎙️ AI Shopping Assistant",
        ),
        (
            "🔍 Product Details & Specs",
            "Inspect multi-view zoom galleries, Seller-Verified completeness %, inches/cm size charts, and missing-spec honesty badges.",
            "Inspect Product Details",
            "🔍 Product Details",
        ),
        (
            "✨ Fashion Studio Preview",
            "Experience Digital Wardrobe photo matching, Blouse Design Studio SVG previews, Saree Drape Coach, Gift Finder, and scannable QR Passports.",
            "Launch Fashion Studio",
            "✨ Fashion Studio",
        ),
        (
            "🔐 Owner Dashboard Demo",
            "Manage demo products & stock (reflecting live in Customer Website Preview!), verify sample UPI UTR orders, review customers, and explore analytics.",
            "Open Owner Demo",
            "🔐 Owner Dashboard",
        ),
        (
            "📞 Book a Live Guided Call",
            "Ready to discuss custom catalogue migration, boutique branding, and one-time licensing? Request a tailored quote or schedule a 1-on-1 demo.",
            "Request a Demo Call",
            "📞 Request a Demo",
        ),
    ]
    for idx, (title, desc, btn_txt, target) in enumerate(preview_cards):
        with pcols[idx % 3]:
            st.markdown(
                f"""
                <div class="sales-card">
                    <h4>{title}</h4>
                    <p style="font-size:13.5px; min-height:74px;">{desc}</p>
                </div>
                """,
                unsafe_allow_html=True,
            )
            if st.button(btn_txt, key=f"ov_card_btn_{idx}", use_container_width=True):
                _go_sales(target)

    st.markdown('<div class="section-title">Business Challenges TATHVA Solves</div>', unsafe_allow_html=True)
    b1, b2, b3 = st.columns(3)
    with b1:
        st.markdown(
            """
            <div class="sales-card">
                <h4>1. Endless WhatsApp Sizing & Price Chats</h4>
                <p>Shoppers get structured seller-verified fabrics, measurements in inches & cm, and real-time stock visibility without repetitive manual replies.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with b2:
        st.markdown(
            """
            <div class="sales-card">
                <h4>2. Regional Voice & Language Barriers</h4>
                <p>Customers browse comfortably in English, Telugu, Tenglish, or Hinglish with curated product cards right inside the conversation.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with b3:
        st.markdown(
            """
            <div class="sales-card">
                <h4>3. Inventory, UPI & Dispatch Mistakes</h4>
                <p>Explicit confirmation gates prevent accidental orders, stock decrements cleanly, and Direct UPI UTRs remain pending until your team verifies bank credit.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )


# ============================================================
# 2. LIVE CUSTOMER WEBSITE PREVIEW (ACTUAL STOREFRONT IN DEMO MODE)
# ============================================================
elif sales_page == "👗 Customer Website":
    st.markdown(
        '<div class="section-title">👗 Live Customer Website Preview <span class="demo-badge">DEMO STOREFRONT</span></div>',
        unsafe_allow_html=True,
    )
    vp_c1, vp_c2 = st.columns([1.4, 2.6])
    with vp_c1:
        vp_mode = st.radio(
            "Preview Viewport",
            ["Desktop View", "Mobile View"],
            horizontal=True,
            index=0 if ds.get("viewport", "Desktop View") == "Desktop View" else 1,
            key="sales_vp_toggle",
        )
        ds["viewport"] = vp_mode
    with vp_c2:
        st.caption(
            "Running TATHVA's shared customer storefront engine (`tools/storefront_ui.py`) in strict DEMO isolation. "
            "Browse collections, zoom product galleries, add to demo cart/wishlist, and simulate checkout safely."
        )

    render_customer_storefront(
        demo_mode=True,
        viewport_mode=vp_mode,
        on_demo_voice_fn=lambda in_storefront=True: render_demo_ai_assistant(
            ds,
            in_storefront=in_storefront,
            on_open_product_fn=lambda pid: (ds.update({"store_page": "👗 Products", "store_product_id": pid}), st.rerun()),
        ),
        on_demo_studio_fn=lambda: render_demo_fashion_studio(ds),
        on_open_owner_demo_fn=lambda: _go_sales("🔐 Owner Dashboard"),
    )


# ============================================================
# 3. AI SHOPPING ASSISTANT DEMO
# ============================================================
elif sales_page == "🎙️ AI Shopping Assistant":
    render_demo_ai_assistant(
        ds,
        on_open_product_fn=lambda pid: _go_sales("🔍 Product Details", product_id=pid),
    )


# ============================================================
# 4. PRODUCT DETAILS PREVIEW
# ============================================================
elif sales_page == "🔍 Product Details":
    render_demo_product_details(
        ds,
        on_open_studio_fn=lambda: _go_sales("✨ Fashion Studio"),
    )


# ============================================================
# 5. FASHION STUDIO PREVIEW
# ============================================================
elif sales_page == "✨ Fashion Studio":
    render_demo_fashion_studio(ds)


# ============================================================
# 6. OWNER DASHBOARD PREVIEW (ISOLATED DEMO)
# ============================================================
elif sales_page == "🔐 Owner Dashboard":
    render_demo_owner_dashboard(ds)


# ============================================================
# 7. BUSINESS BENEFITS & ONE-TIME PURCHASE MODEL
# ============================================================
elif sales_page == "📈 Business Benefits":
    st.markdown('<div class="section-title">📈 Business Benefits & Commercial Transparency</div>', unsafe_allow_html=True)

    st.markdown(
        """
        <div class="sales-card">
            <h3>Pricing Available on Request</h3>
            <p><strong>Every Fashion Business Is Unique.</strong> Let's build the right TATHVA solution for your boutique.
            Dealers negotiate directly with the TATHVA owner for a custom one-time software purchase/license and installation tailored to your store.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    c1, c2 = st.columns(2)
    with c1:
        st.markdown(
            """
            <div class="sales-card">
                <h4>What Your One-Time Purchase Includes</h4>
                <ul>
                    <li>Dedicated TATHVA Customer Storefront tailored to your boutique branding & logo</li>
                    <li>Private Admin Dashboard protected by salted PBKDF2-HMAC-SHA256 role authentication</li>
                    <li>Telugu, English & Hinglish AI Shopping Assistant + 22 Fashion Studio modules</li>
                    <li>Initial catalogue structure, UPI verification workflow setup & team handover training</li>
                </ul>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with c2:
        st.markdown(
            """
            <div class="sales-card">
                <h4>Third-Party Operating Costs (Transparent Separation)</h4>
                <p>One-time software licensing covers your application package — third-party infrastructure remains separate:</p>
                <ul>
                    <li>Cloud server hosting, SSL & custom domain renewals</li>
                    <li>External AI API usage (Groq / Whisper / optional voice/image APIs)</li>
                    <li>Managed PostgreSQL hosting, SMS/WhatsApp alerts, or optional payment gateways</li>
                    <li>Optional annual support or future bespoke feature upgrades</li>
                </ul>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.markdown('<div class="section-title">16-Step Boutique Onboarding Roadmap</div>', unsafe_allow_html=True)
    st.write(" · ".join(ONBOARDING_STEPS))

    b_c1, b_c2 = st.columns(2)
    with b_c1:
        if st.button("📞 Request a Live Demo", key="ben_demo_btn", type="primary", use_container_width=True):
            _go_sales("📞 Request a Demo")
    with b_c2:
        if st.button("📩 Request a Quote", key="ben_quote_btn", use_container_width=True):
            _go_sales("📩 Request a Quote")

    st.markdown('<div class="section-title">Frequently Asked Questions</div>', unsafe_allow_html=True)
    faqs = [
        ("How much does TATHVA cost?", "Pricing Available on Request. Every boutique has different catalogue size, branding, and deployment needs — submit an enquiry to receive a personalized private quote."),
        ("Does this demo touch my live store or real customer records?", "No. Every demo preview on this sales portal runs strictly in isolated temporary memory with sample `[DEMO]` products, synthetic customers, and simulated checkout."),
        ("How does Direct UPI verification protect dealers?", "Customers submit their transaction UTR ID after paying via UPI; orders remain marked Pending Manual Verification inside your private Admin Portal until your team confirms credit in your bank account."),
        ("Can customers browse in Telugu and Hinglish?", "Yes. Both text search and the Voice Shopping Assistant recognize English, Telugu (తెలుగు), Tenglish, and Hinglish."),
    ]
    for q, a in faqs:
        with st.expander(q):
            st.write(a)


# ============================================================
# 8. REQUEST A DEMO
# ============================================================
elif sales_page == "📞 Request a Demo":
    _render_enquiry_form(default_type="Book a Free Demo")


# ============================================================
# 9. REQUEST A QUOTE
# ============================================================
elif sales_page == "📩 Request a Quote":
    _render_enquiry_form(default_type="Request a Quote")

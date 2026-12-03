import streamlit as st

from tools.admin_ui import render_admin_dashboard_page

st.set_page_config(
    page_title="TATHVA Admin | Business Management Platform",
    page_icon="👑",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ============================================================
# TATHVA LUXURY ADMIN PLATFORM THEME
# - Main background:      #FAF8F5 (warm ivory)
# - Sidebar:              #4A1235 (deep royal wine) + #FFFFFF text
# - Main headings:        #111111 (near-black, sans-serif)
# - Body text:            #252525 (dark charcoal)
# - Metric cards:         #FFFFFF + subtle gold border (#D6A63C)
# - Metric numbers:       #172554 (deep navy, large & bold)
# - Primary buttons:      #6D1748 (royal wine) + #FFFFFF text
# - Secondary buttons:    #FAF8F5 (light ivory) + #111111 text
# - Tables:               #FFFFFF + #252525 text + clear dividers
# - Inputs & Dropdowns:   #FFFFFF + #111111 text + visible borders
# - Tabs:                 Light #F3EDE5 + #252525; active #6D1748 + #FFFFFF
# ============================================================

st.markdown(
    """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');

:root {
    --primary-color: #6D1748;
    --background-color: #FAF8F5;
    --secondary-background-color: #FFFFFF;
    --text-color: #252525;
}

/* 1. Main Canvas & Top Header: Warm Ivory #FAF8F5 (no gradients) */
html, body, .stApp, [data-testid="stAppViewContainer"], [data-testid="stMain"] {
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif !important;
    background-color: #FAF8F5 !important;
    background-image: none !important;
    color: #252525 !important;
    font-size: 15px;
}

header[data-testid="stHeader"] {
    background-color: #FFFFFF !important;
    border-bottom: 1px solid #E5DDD0 !important;
}

header[data-testid="stHeader"] * {
    color: #111111 !important;
}

/* 2. Sidebar: Deep Royal Wine #4A1235 with crisp White #FFFFFF text */
section[data-testid="stSidebar"],
section[data-testid="stSidebar"] > div {
    background-color: #4A1235 !important;
    background-image: none !important;
    border-right: 2px solid #D6A63C !important;
}

section[data-testid="stSidebar"] h1,
section[data-testid="stSidebar"] h2,
section[data-testid="stSidebar"] h3,
section[data-testid="stSidebar"] h4,
section[data-testid="stSidebar"] p,
section[data-testid="stSidebar"] span,
section[data-testid="stSidebar"] label,
section[data-testid="stSidebar"] div,
section[data-testid="stSidebar"] li,
section[data-testid="stSidebar"] [data-testid="stCaptionContainer"],
section[data-testid="stSidebar"] [data-testid="stCaptionContainer"] * {
    color: #FFFFFF !important;
}

section[data-testid="stSidebar"] [data-testid="stCaptionContainer"] *,
section[data-testid="stSidebar"] small {
    font-size: 13.5px !important;
    opacity: 0.94 !important;
}

section[data-testid="stSidebar"] hr {
    border-color: rgba(214, 166, 60, 0.45) !important;
}

section[data-testid="stSidebar"] [data-testid="stAlert"] {
    background-color: rgba(255, 255, 255, 0.12) !important;
    border: 1px solid #D6A63C !important;
    border-radius: 10px !important;
}

section[data-testid="stSidebar"] [data-testid="stAlert"] * {
    color: #FFFFFF !important;
}

section[data-testid="stSidebar"] code {
    background-color: rgba(255, 255, 255, 0.16) !important;
    color: #FFFFFF !important;
    border: 1px solid rgba(214, 166, 60, 0.65) !important;
}

.admin-sidebar-brand {
    border: 1px solid rgba(214, 166, 60, 0.65);
    background-color: rgba(255, 255, 255, 0.07);
    border-radius: 12px;
    padding: 16px 12px;
    text-align: center;
    margin-bottom: 14px;
}

.admin-sidebar-nav-item {
    padding: 7px 10px;
    border-radius: 8px;
    border-left: 3px solid #D6A63C;
    background-color: rgba(255, 255, 255, 0.08);
    margin-bottom: 6px;
    font-size: 13.5px;
    font-weight: 500;
    color: #FFFFFF !important;
}

/* 3. Main Headings: Near-Black #111111, modern sans-serif, bold & prominent */
h1, h2, h3, h4, h5, h6,
[data-testid="stMain"] h1,
[data-testid="stMain"] h2,
[data-testid="stMain"] h3,
[data-testid="stMain"] h4 {
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif !important;
    color: #111111 !important;
    font-weight: 700 !important;
    letter-spacing: -0.015em;
}

.admin-header-bar {
    background-color: #FFFFFF !important;
    border: 1px solid #E5DDD0 !important;
    border-left: 5px solid #6D1748 !important;
    border-bottom: 2px solid #D6A63C !important;
    border-radius: 12px;
    padding: 18px 22px;
    margin-bottom: 18px;
}

.admin-header-bar h1 {
    margin: 0 !important;
    font-size: 28px !important;
    color: #111111 !important;
}

.admin-header-bar p {
    margin: 4px 0 0 0 !important;
    font-size: 14.5px !important;
    color: #252525 !important;
}

.section-title {
    font-family: 'Inter', sans-serif !important;
    font-size: 24px;
    font-weight: 700;
    color: #111111 !important;
    border-bottom: 2px solid #D6A63C;
    padding-bottom: 8px;
    margin: 6px 0 18px 0;
}

/* 4. Body Text, Labels & Captions: Dark Charcoal #252525 (readable sizes) */
[data-testid="stMain"] p,
[data-testid="stMain"] span,
[data-testid="stMain"] label,
[data-testid="stMain"] li,
[data-testid="stMain"] .stMarkdown,
[data-testid="stMain"] .stMarkdown p,
[data-testid="stMain"] [data-testid="stWidgetLabel"],
[data-testid="stMain"] [data-testid="stWidgetLabel"] *,
[data-testid="stMain"] [data-testid="stText"],
[data-testid="stMain"] [data-testid="stCheckbox"] label,
[data-testid="stMain"] [data-testid="stCheckbox"] span,
[data-testid="stMain"] [data-testid="stRadio"] label,
[data-testid="stMain"] [data-testid="stRadio"] span {
    color: #252525 !important;
}

[data-testid="stMain"] [data-testid="stCaptionContainer"],
[data-testid="stMain"] [data-testid="stCaptionContainer"] *,
[data-testid="stMain"] small {
    color: #252525 !important;
    font-size: 13.5px !important;
}

[data-testid="stMain"] [data-testid="stWidgetLabel"] p {
    font-size: 14px !important;
    font-weight: 600 !important;
    color: #111111 !important;
}

/* 5 & 6. Metric Cards: White #FFFFFF, subtle gold border, Deep Navy #172554 large bold numbers */
div[data-testid="stMetric"] {
    background-color: #FFFFFF !important;
    border: 1px solid #D6A63C !important;
    border-radius: 12px !important;
    padding: 16px 18px !important;
    box-shadow: 0 1px 4px rgba(17, 17, 17, 0.05) !important;
}

[data-testid="stMetricLabel"],
[data-testid="stMetricLabel"] * {
    color: #252525 !important;
    font-size: 13.5px !important;
    font-weight: 600 !important;
}

[data-testid="stMetricValue"],
[data-testid="stMetricValue"] * {
    color: #172554 !important;
    font-size: 30px !important;
    font-weight: 700 !important;
    line-height: 1.2 !important;
}

[data-testid="stMetricDelta"],
[data-testid="stMetricDelta"] * {
    color: #252525 !important;
    font-size: 13px !important;
}

/* 9. Tables & DataFrames: White background, #252525 text, clear separators, readable headers */
[data-testid="stTable"],
[data-testid="stDataFrame"],
[data-testid="stDataFrame"] > div {
    background-color: #FFFFFF !important;
    border: 1px solid #D6D0C4 !important;
    border-radius: 10px !important;
}

table {
    background-color: #FFFFFF !important;
    color: #252525 !important;
    width: 100%;
    border-collapse: collapse;
    font-size: 14px !important;
}

thead,
thead tr,
thead th,
[data-testid="stTable"] th,
[data-testid="stDataFrame"] [role="columnheader"] {
    background-color: #F3EDE5 !important;
    color: #111111 !important;
    border-bottom: 2px solid #D6A63C !important;
    font-weight: 700 !important;
    font-size: 13.5px !important;
    padding: 10px 12px !important;
}

tbody,
tbody tr,
tbody td,
[data-testid="stTable"] td,
[data-testid="stDataFrame"] [role="gridcell"] {
    background-color: #FFFFFF !important;
    color: #252525 !important;
    border-bottom: 1px solid #E5DDD0 !important;
    padding: 9px 12px !important;
}

/* Containers, Forms, Cards, Expanders */
[data-testid="stForm"],
div[data-testid="stVerticalBlockBorderWrapper"] {
    background-color: #FFFFFF !important;
    border-color: #DDD4C6 !important;
    border-radius: 12px !important;
}

[data-testid="stExpander"] {
    background-color: #FFFFFF !important;
    border: 1px solid #D6A63C !important;
    border-radius: 10px !important;
}

[data-testid="stExpander"] summary,
[data-testid="stExpander"] summary * {
    background-color: #FAF8F5 !important;
    color: #111111 !important;
    font-weight: 600 !important;
}

/* 13. Notifications / Alerts: High contrast & easy to read */
[data-testid="stMain"] [data-testid="stAlert"] {
    background-color: #FFFFFF !important;
    border: 1px solid #D6D0C4 !important;
    border-left: 5px solid #6D1748 !important;
    border-radius: 10px !important;
}

[data-testid="stMain"] [data-testid="stAlert"] * {
    color: #111111 !important;
    font-size: 14px !important;
}

/* Cards & Pills used by Product Detail Preview */
.couture-card {
    background-color: #FFFFFF !important;
    border: 1px solid #D6A63C !important;
    border-top: 4px solid #6D1748 !important;
    border-radius: 12px;
    padding: 18px;
    margin-bottom: 14px;
}

.assistant-banner {
    background-color: #FFFFFF !important;
    border: 1px solid #D6A63C !important;
    border-left: 4px solid #6D1748 !important;
    border-radius: 10px;
    padding: 14px 18px;
    margin-bottom: 14px;
}

.category-pill {
    display: inline-block;
    background-color: #FAF8F5 !important;
    color: #111111 !important;
    border: 1px solid #D6A63C !important;
    border-radius: 999px;
    padding: 3px 11px;
    font-size: 12.5px;
    font-weight: 600;
}

.stock-pill {
    display: inline-block;
    background-color: #F3EDE5 !important;
    color: #111111 !important;
    border: 1px solid #D6A63C !important;
    border-radius: 999px;
    padding: 3px 11px;
    font-size: 12.5px;
    font-weight: 600;
}

.stock-pill.low {
    background-color: #FDF2F6 !important;
    color: #6D1748 !important;
    border-color: #6D1748 !important;
}

.price-tag {
    font-size: 22px;
    font-weight: 700;
    color: #172554 !important;
}

[data-testid="stMain"] code {
    background-color: #F3EDE5 !important;
    color: #111111 !important;
    border: 1px solid #D6D0C4 !important;
    padding: 2px 6px !important;
    border-radius: 5px !important;
    font-weight: 600 !important;
}

/* 10. Input fields: White background, black #111111 text, dark visible borders */
.stTextInput input,
.stNumberInput input,
.stTextArea textarea,
[data-baseweb="input"] input,
[data-baseweb="base-input"] input,
[data-baseweb="textarea"] textarea {
    background-color: #FFFFFF !important;
    color: #111111 !important;
    -webkit-text-fill-color: #111111 !important;
    caret-color: #6D1748 !important;
    border: 1.5px solid #6B7280 !important;
    border-radius: 8px !important;
    font-size: 14.5px !important;
}

.stTextInput input:focus,
.stNumberInput input:focus,
.stTextArea textarea:focus,
[data-baseweb="input"] input:focus,
[data-baseweb="textarea"] textarea:focus {
    border-color: #6D1748 !important;
    box-shadow: 0 0 0 2px rgba(109, 23, 72, 0.18) !important;
}

.stTextInput input::placeholder,
.stNumberInput input::placeholder,
.stTextArea textarea::placeholder,
[data-baseweb="input"] input::placeholder,
[data-baseweb="textarea"] textarea::placeholder {
    color: #6B7280 !important;
    -webkit-text-fill-color: #6B7280 !important;
    opacity: 1 !important;
}

/* 11. Dropdowns: White background, black selected values & readable options */
div[data-baseweb="select"] > div {
    background-color: #FFFFFF !important;
    color: #111111 !important;
    border: 1.5px solid #6B7280 !important;
    border-radius: 8px !important;
}

div[data-baseweb="select"] span,
div[data-baseweb="select"] div,
div[data-baseweb="select"] input,
div[data-baseweb="select"] svg {
    color: #111111 !important;
    fill: #111111 !important;
}

div[data-baseweb="popover"],
div[data-baseweb="menu"],
ul[role="listbox"],
ul[role="listbox"] li,
li[role="option"] {
    background-color: #FFFFFF !important;
    color: #111111 !important;
}

li[role="option"]:hover,
li[role="option"][aria-selected="true"] {
    background-color: #F3EDE5 !important;
    color: #6D1748 !important;
    font-weight: 600 !important;
}

/* Multi-select selected tags */
span[data-baseweb="tag"] {
    background-color: #F3EDE5 !important;
    color: #111111 !important;
    border: 1px solid #D6A63C !important;
}

span[data-baseweb="tag"] * {
    color: #111111 !important;
}

/* Input utility buttons (+/- step & password eye) */
[data-baseweb="input"] button,
.stNumberInput button {
    background-color: #FAF8F5 !important;
    color: #111111 !important;
    border: 1px solid #9CA3AF !important;
}

[data-baseweb="input"] button svg,
.stNumberInput button svg {
    fill: #111111 !important;
    color: #111111 !important;
}

/* File uploader dropzone */
[data-testid="stFileUploaderDropzone"] {
    background-color: #FFFFFF !important;
    border: 1.5px dashed #6D1748 !important;
    border-radius: 10px !important;
}

[data-testid="stFileUploaderDropzone"] * {
    color: #252525 !important;
}

[data-testid="stFileUploaderDropzone"] button {
    background-color: #6D1748 !important;
    color: #FFFFFF !important;
    border: none !important;
}

[data-testid="stFileUploaderDropzone"] button * {
    color: #FFFFFF !important;
}

/* Progress & Charts readability */
[data-testid="stProgress"] > div > div > div {
    background-color: #EDE5DA !important;
}

[data-testid="stProgress"] > div > div > div > div {
    background-color: #6D1748 !important;
}

[data-testid="stVegaLiteChart"],
[data-testid="stArrowVegaLiteChart"] {
    background-color: #FFFFFF !important;
    border: 1px solid #E5DDD0 !important;
    border-radius: 10px !important;
    padding: 8px !important;
}

[data-testid="stVegaLiteChart"] text,
[data-testid="stArrowVegaLiteChart"] text {
    fill: #252525 !important;
}

/* 12. Tabs: Light background with dark text; active tab Royal Wine (#6D1748) with white text */
div[data-baseweb="tab-list"] {
    background-color: #FAF8F5 !important;
    border-bottom: 2px solid #D6A63C !important;
    gap: 6px;
    padding-bottom: 0 !important;
}

button[data-baseweb="tab"] {
    background-color: #F3EDE5 !important;
    color: #252525 !important;
    border: 1px solid #D6C7B2 !important;
    border-bottom: none !important;
    border-radius: 8px 8px 0 0 !important;
    padding: 9px 14px !important;
    font-size: 13.5px !important;
    font-weight: 600 !important;
}

button[data-baseweb="tab"] * {
    color: #252525 !important;
}

button[data-baseweb="tab"][aria-selected="true"] {
    background-color: #6D1748 !important;
    border-color: #6D1748 !important;
}

button[data-baseweb="tab"][aria-selected="true"] * {
    color: #FFFFFF !important;
}

/* 7 & 8. Primary Buttons (Royal Wine #6D1748 + White) vs Secondary Buttons (Light Ivory #FAF8F5 + Dark #111111) */
button[kind="primary"],
button[data-testid="stBaseButton-primary"],
button[data-testid="stBaseButton-primaryFormSubmit"],
div.stFormSubmitButton > button,
div.stDownloadButton > button {
    background-color: #6D1748 !important;
    background-image: none !important;
    color: #FFFFFF !important;
    border: 1px solid #6D1748 !important;
    border-radius: 8px !important;
    font-weight: 600 !important;
}

button[kind="primary"] *,
button[data-testid="stBaseButton-primary"] *,
button[data-testid="stBaseButton-primaryFormSubmit"] *,
div.stFormSubmitButton > button *,
div.stDownloadButton > button * {
    color: #FFFFFF !important;
}

button[kind="primary"]:hover:not(:disabled),
button[data-testid="stBaseButton-primary"]:hover:not(:disabled),
button[data-testid="stBaseButton-primaryFormSubmit"]:hover:not(:disabled),
div.stFormSubmitButton > button:hover:not(:disabled),
div.stDownloadButton > button:hover:not(:disabled) {
    background-color: #4A1235 !important;
    border-color: #D6A63C !important;
}

button[kind="secondary"],
button[data-testid="stBaseButton-secondary"],
button[data-testid="stBaseButton-secondaryFormSubmit"] {
    background-color: #FAF8F5 !important;
    background-image: none !important;
    color: #111111 !important;
    border: 1.5px solid #C8B69E !important;
    border-radius: 8px !important;
    font-weight: 600 !important;
}

button[kind="secondary"] *,
button[data-testid="stBaseButton-secondary"] *,
button[data-testid="stBaseButton-secondaryFormSubmit"] * {
    color: #111111 !important;
}

button[kind="secondary"]:hover:not(:disabled),
button[data-testid="stBaseButton-secondary"]:hover:not(:disabled) {
    background-color: #F3EDE5 !important;
    border-color: #6D1748 !important;
}

/* Disabled button state: clear readable contrast */
div.stButton > button:disabled,
div.stFormSubmitButton > button:disabled {
    background-color: #EDE5DA !important;
    border: 1px solid #C8B69E !important;
    color: #374151 !important;
    opacity: 0.9 !important;
    cursor: not-allowed !important;
}

div.stButton > button:disabled * {
    color: #374151 !important;
}
</style>
""",
    unsafe_allow_html=True,
)


def _money(v):
    try:
        return f"₹{float(v):,.2f}"
    except (ValueError, TypeError):
        return "₹0.00"


def _swatch(col):
    return "<span style='display:inline-block;width:10px;height:10px;border-radius:50%;background:#6D1748;margin-right:6px;'></span>"


def _show_res(res, ok_msg):
    if isinstance(res, dict):
        if res.get("error"):
            st.error(res["error"])
            return False
        if res.get("success") is False:
            st.error(res.get("message", "Operation failed."))
            return False
        st.success(res.get("message", ok_msg))
        return True
    st.success(ok_msg)
    return True


if "admin_auth_session" not in st.session_state:
    st.session_state["admin_auth_session"] = None

with st.sidebar:
    st.markdown(
        """
        <div class="admin-sidebar-brand">
            <h2 style="margin:0; font-size:22px;">👑 TATHVA</h2>
            <p style="margin:4px 0 0 0; font-size:13px; font-weight:600;">
                Luxury Fashion Admin Suite
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    session = st.session_state.get("admin_auth_session")
    if isinstance(session, dict) and session.get("authenticated"):
        st.success(f"Signed in: {session.get('username')}")
        st.markdown("**Workspace Modules**")
        for nav_lbl in (
            "📊 Overview & KPIs",
            "👗 Products & Specs",
            "🖼️ 9-View Gallery",
            "📦 Orders & UPI Verification",
            "🧵 Custom Consultations",
            "🏪 Branding & Policies",
            "🛡️ DB, Backups & Audit",
        ):
            st.markdown(f"<div class='admin-sidebar-nav-item'>{nav_lbl}</div>", unsafe_allow_html=True)
    else:
        st.info("Authentication required to unlock business operations.")
    st.divider()
    st.caption("Customer storefront runs separately via streamlit_app.py.")

render_admin_dashboard_page(
    money_fn=_money,
    colour_swatch_fn=_swatch,
    show_result_fn=_show_res,
)

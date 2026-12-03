import streamlit as st

# ============================================================
# TATHVA - AI FASHION BUSINESS ASSISTANT (CUSTOMER STOREFRONT)
# ============================================================

st.set_page_config(
    page_title="TATHVA | Royal Indian Couture",
    page_icon="👑",
    layout="wide",
    initial_sidebar_state="expanded",
)

try:
    from tools.storefront_ui import render_customer_storefront

    MODULES_LOADED = True
    IMPORT_ERROR = None
except Exception as exc:
    MODULES_LOADED = False
    IMPORT_ERROR = str(exc)

if not MODULES_LOADED:
    st.error("TATHVA modules could not be loaded.")
    st.code(IMPORT_ERROR)
    st.info("Check your tools folder and run Streamlit from the project root folder.")
    st.stop()

render_customer_storefront(demo_mode=False)

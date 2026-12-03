
import streamlit as st

st.set_page_config(
    page_title="TATHVA | Indian Fashion Couture",
    page_icon="👑",
    layout="wide"
)

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700;800&family=Playfair+Display:wght@500;600;700;800&display=swap');

:root {
    --wine: #64143f;
    --pink: #ec438b;
    --gold: #d5a33c;
    --teal: #087e78;
    --cream: #fff8f0;
}

.stApp {
    background: #fff8f0;
    color: #32182b;
    font-family: 'DM Sans', sans-serif;
}

[data-testid="stHeader"] {
    background: transparent;
}

[data-testid="stSidebar"] {
    background: linear-gradient(180deg, #42102e, #761b50);
}

[data-testid="stSidebar"] * {
    color: white !important;
}

[data-testid="stSidebar"] label {
    font-weight: 600;
}

.main .block-container {
    max-width: 1350px;
    padding-top: 1.5rem;
}

.brand {
    color: #64143f;
    font-family: 'Playfair Display', serif;
    font-size: 36px;
    font-weight: 800;
    letter-spacing: 5px;
}

.topline {
    color: #a14b72;
    font-size: 11px;
    font-weight: 800;
    letter-spacing: 4px;
    text-align: center;
}

.hero {
    background:
    radial-gradient(circle at 10% 90%, #ec438b 0%, transparent 30%),
    radial-gradient(circle at 90% 10%, #d5a33c 0%, transparent 28%),
    linear-gradient(125deg, #42102e, #791b53 55%, #a93e70);
    padding: 65px 35px;
    border-radius: 26px;
    text-align: center;
    margin-top: 20px;
    margin-bottom: 35px;
    box-shadow: 0 15px 40px #64143f30;
}

.hero .eyebrow {
    color: #f9d58a;
    font-size: 12px;
    letter-spacing: 5px;
    font-weight: 700;
}

.hero h1 {
    color: white !important;
    font-family: 'Playfair Display', serif !important;
    font-size: clamp(45px, 7vw, 82px);
    letter-spacing: 8px;
    margin: 12px 0;
}

.hero p {
    color: #ffe8f1 !important;
    font-size: 17px;
}

.hero .tagline {
    color: #f9d58a !important;
    font-family: 'Playfair Display', serif;
    font-size: 23px;
    font-style: italic;
}

.section-title {
    font-family: 'Playfair Display', serif;
    color: #64143f;
    font-size: 32px;
    font-weight: 700;
    margin-top: 28px;
}

.section-subtitle {
    color: #896779;
    font-size: 14px;
    margin-bottom: 20px;
}

.category {
    border-radius: 20px;
    padding: 27px 15px;
    text-align: center;
    min-height: 155px;
    box-shadow: 0 7px 22px #64143f12;
    border: 1px solid #ffffff;
}

.category h3 {
    font-family: 'Playfair Display', serif;
    color: white !important;
    font-size: 21px;
}

.category p {
    color: white !important;
    font-size: 12px;
}

.cat1 { background: linear-gradient(140deg,#64143f,#bc3b76); }
.cat2 { background: linear-gradient(140deg,#087e78,#23aaa0); }
.cat3 { background: linear-gradient(140deg,#b27a17,#e2b54d); }
.cat4 { background: linear-gradient(140deg,#7b3b9a,#bd72d1); }

.benefit {
    background: white;
    padding: 24px;
    border-radius: 18px;
    border: 1px solid #f2dce5;
    text-align: center;
    min-height: 135px;
    box-shadow: 0 5px 20px #64143f0c;
}

.benefit h3 {
    color: #64143f !important;
    font-size: 16px;
}

.benefit p {
    color: #806575 !important;
    font-size: 12px;
}

.offer {
    background: linear-gradient(110deg,#087e78,#0a5755);
    padding: 30px;
    border-radius: 22px;
    margin-top: 30px;
    text-align: center;
}

.offer h2 {
    color: white !important;
    font-family: 'Playfair Display', serif;
}

.offer p {
    color: #e1fffa !important;
}

div.stButton > button {
    background: linear-gradient(110deg,#ec438b,#9c245d);
    color: white !important;
    border: none;
    border-radius: 30px;
    font-weight: 700;
    padding: 12px 25px;
    transition: 0.25s;
}

div.stButton > button:hover {
    background: linear-gradient(110deg,#64143f,#087e78);
    transform: translateY(-2px);
    box-shadow: 0 6px 16px #64143f30;
}

.footer {
    background: #42102e;
    color: #ffe6ef;
    border-radius: 18px;
    text-align: center;
    padding: 25px;
    margin-top: 45px;
}

.footer p {
    color: #ffe6ef !important;
    font-size: 12px;
}

hr {
    border-color: #edd6e0;
}
</style>
""", unsafe_allow_html=True)


# SIDEBAR

st.sidebar.markdown("""
<div style="text-align:center;padding:15px 0;">
    <div style="font-size:42px;">👑</div>
    <h1 style="font-family:Georgia;letter-spacing:4px;">TATHVA</h1>
    <p style="font-size:10px;letter-spacing:3px;">
        INDIAN FASHION COUTURE
    </p>
</div>
""", unsafe_allow_html=True)

st.sidebar.divider()

page = st.sidebar.radio(
    "EXPLORE",
    [
        "Home",
        "Products",
        "Shopping Cart",
        "Wishlist",
        "Favourites",
        "AI Fashion Assistant"
    ]
)

st.sidebar.divider()

st.sidebar.markdown("""
<div style="text-align:center;">
    <p>✨ Fashion Meets Intelligence ✨</p>
    <p style="font-size:12px;">Made with ❤️</p>
</div>
""", unsafe_allow_html=True)


# HOME PAGE

if page == "Home":

    st.markdown("""
    <div style="text-align:center;margin-bottom:12px;">
        <div class="brand">TATHVA</div>
        <div class="topline">THE ART OF INDIAN ELEGANCE</div>
    </div>

    <div class="hero">
        <div class="eyebrow">A CELEBRATION OF BEAUTY & TRADITION</div>
        <h1>Wear Your Story.</h1>
        <p class="tagline">Elegance in Every Thread.</p>
        <p>Discover designer fashion that celebrates your individuality.</p>
    </div>
    """, unsafe_allow_html=True)

    st.markdown("""
    <div class="section-title">Explore Our Collections ✨</div>
    <div class="section-subtitle">
        Timeless traditions. Modern elegance. Your unique style.
    </div>
    """, unsafe_allow_html=True)

    c1, c2, c3, c4 = st.columns(4)

    with c1:
        st.markdown("""
        <div class="category cat1">
            <div style="font-size:35px;">🥻</div>
            <h3>Silk Sarees</h3>
            <p>Graceful & timeless</p>
        </div>
        """, unsafe_allow_html=True)

    with c2:
        st.markdown("""
        <div class="category cat2">
            <div style="font-size:35px;">🌿</div>
            <h3>Designer Kurtis</h3>
            <p>Everyday elegance</p>
        </div>
        """, unsafe_allow_html=True)

    with c3:
        st.markdown("""
        <div class="category cat3">
            <div style="font-size:35px;">✨</div>
            <h3>Ethnic Wear</h3>
            <p>Celebrate traditions</p>
        </div>
        """, unsafe_allow_html=True)

    with c4:
        st.markdown("""
        <div class="category cat4">
            <div style="font-size:35px;">👗</div>
            <h3>Party Wear</h3>
            <p>Make every moment special</p>
        </div>
        """, unsafe_allow_html=True)

    st.markdown("""
    <div class="section-title">Why Choose TATHVA? 💖</div>
    <div class="section-subtitle">
        A beautiful shopping experience powered by intelligent technology.
    </div>
    """, unsafe_allow_html=True)

    b1, b2, b3 = st.columns(3)

    with b1:
        st.markdown("""
        <div class="benefit">
            <div style="font-size:30px;">👑</div>
            <h3>Exclusive Designs</h3>
            <p>Discover unique designer collections.</p>
        </div>
        """, unsafe_allow_html=True)

    with b2:
        st.markdown("""
        <div class="benefit">
            <div style="font-size:30px;">🤖</div>
            <h3>AI Fashion Assistant</h3>
            <p>Get personalised fashion guidance.</p>
        </div>
        """, unsafe_allow_html=True)

    with b3:
        st.markdown("""
        <div class="benefit">
            <div style="font-size:30px;">💝</div>
            <h3>Personal Shopping</h3>
            <p>Save favourites and manage your cart.</p>
        </div>
        """, unsafe_allow_html=True)

    st.markdown("""
    <div class="offer">
        <h2>Your Style. Your Story. Your TATHVA.</h2>
        <p>Find the outfit that makes you feel extraordinary.</p>
    </div>
    """, unsafe_allow_html=True)

    st.write("")

    if st.button("Explore Collections →"):
        st.session_state["next_page"] = "Products"
        st.rerun()


# OTHER PAGES

elif page == "Products":
    st.title("👗 Our Collections")
    st.info("Product catalogue integration is coming next.")

elif page == "Shopping Cart":
    st.title("🛍️ Your Shopping Cart")
    st.info("Shopping cart integration is coming next.")

elif page == "Wishlist":
    st.title("💖 Your Wishlist")
    st.info("Wishlist integration is coming next.")

elif page == "Favourites":
    st.title("❤️ Your Favourites")
    st.info("Favourites integration is coming next.")

elif page == "AI Fashion Assistant":
    st.title("🤖 TATHVA AI Assistant")
    st.info("AI chatbot integration is coming next.")


# FOOTER

st.markdown("""
<div class="footer">
    <h3 style="color:#f9d58a;font-family:Georgia;letter-spacing:4px;">
        TATHVA
    </h3>
    <p>Elegance in Every Thread. Confidence in Every Look.</p>
    <p>© 2026 TATHVA | Fashion Meets Intelligence ❤️</p>
</div>
""", unsafe_allow_html=True)

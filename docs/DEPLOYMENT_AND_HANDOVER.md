# TATHVA – Production Deployment, Dealer Onboarding & Handover Guide

## 1. Architecture Separation (4 Dedicated Applications)
Keep each surface isolated behind appropriate network rules and authentication:
- **Customer Storefront**: `streamlit run streamlit_app.py --server.port 8501`
- **Private Dealer Admin Dashboard**: `streamlit run admin_app.py --server.port 8502` (restrict by VPN / IP / HTTPS reverse proxy)
- **Public TATHVA Commercial Sales & Guided Demo**: `streamlit run sales_app.py --server.port 8503`
- **Private TATHVA Owner Portal**: `streamlit run owner_app.py --server.port 8504` (restrict strictly to TATHVA Owner)

> **Multi-Tenancy Note**: Use dedicated dealer installations (separate server/container + separate `.env`, `data/`, `memory/`, and database) per dealer until full multi-tenant database isolation is explicitly load- and penetration-tested.

---

## 2. Environment Configuration (`.env`)
Never commit `.env`, `memory/*.json`, or `data/tathva.db` to GitHub.
Required/optional `.env` keys:
- `GROQ_API_KEY`: Required for AI Fashion Assistant, Whisper STT, and Style Studio / Companion AI.
- `TATHVA_UPI_ID`: Optional merchant UPI ID displayed during Direct UPI Checkout.
- `TATHVA_ADMIN_USERNAME` & `TATHVA_ADMIN_PASSWORD`: Optional env-configured Admin login (or create salted PBKDF2 admin on first boot of `admin_app.py`).
- `TATHVA_OWNER_USERNAME` & `TATHVA_OWNER_PASSWORD`: Optional env-configured Owner login (or create salted PBKDF2 owner on first boot of `owner_app.py`).
- `TATHVA_ADMIN_SESSION_TTL_MINUTES` / `TATHVA_OWNER_SESSION_TTL_MINUTES` / `TATHVA_CUSTOMER_SESSION_TTL_MINUTES`: Optional session expiration overrides (defaults: 720, 480, 480 minutes).
- `MSG91_AUTH_KEY` & `MSG91_OTP_TEMPLATE_ID` (and optional `MSG91_OTP_EXPIRY_MINUTES`, default `5`): Required for live Indian SMS OTP authentication via MSG91 SendOTP v5 (`POST /api/v5/otp`, `GET /api/v5/otp/verify`, `GET /api/v5/otp/retry`). See `.env.example` for template setup instructions.
- `WHATSAPP_PHONE_NUMBER_ID` & `WHATSAPP_ACCESS_TOKEN` (and optional `WHATSAPP_API_VERSION`): Required for live Meta WhatsApp Cloud API messaging and WhatsApp OTP fallback.
- `TATHVA_OTP_WEBHOOK_URL` & `TATHVA_OTP_WEBHOOK_TOKEN`: Optional custom SMS/OTP delivery webhook.
- `TATHVA_DEV_AUTH_MODE`: Set to `1` **ONLY in local development** to preview customer OTPs locally when no SMS/WhatsApp provider is configured. Leave unset or `0` in production (fails closed).
- `DATABASE_URL`: Optional PostgreSQL connection string for production (`postgresql://user:pass@host:5432/tathva`). Local deployments use SQLite (`data/tathva.db`) + JSON storage.
- `GOOGLE_SCRIPT_URL` & `GOOGLE_SHEETS_TOKEN`: Optional Google Apps Script order sync.
- `GEMINI_API_KEY` / `OPENAI_IMAGE_API_KEY`: Optional if integrating live Virtual Try-On image generation.

### Staff RBAC Roles (`admin_app.py`)
- `super_admin`, `store_owner`, `catalogue_manager`, `order_manager`, `dispatcher`, `payment_verifier`, `customer_support`, `read_only_staff` (plus legacy aliases `store_manager`, `order_dispatcher`, `finance_billing`, `catalogue_editor`).
- Permissions are enforced on every backend tool as well as in the Admin UI.

### GST Billing Setup (`admin_app.py` -> Business Settings)
- Configure `Legal Business Name`, `GST Registered Boutique` toggle, 15-character `GSTIN` (never fabricated when unregistered), `Store Origin State`, `GST State Code`, and `Invoice Prefix`.
- Configure per-product `HSN Code`, `GST Rate (%)`, and `Tax Classification` (`Taxable`, `Exempt`, `Nil Rated`, `Zero Rated`) under *Edit Full Specs & Verify*.

---

## 3. Installation & Database Migration
1. Create Python 3.11 virtual environment and install dependencies:
   ```cmd
   python -m venv .venv
   .venv\Scripts\pip install -r requirements.txt
   ```
2. Run database schema initialization and JSON-to-DB migration:
   ```cmd
   .venv\Scripts\python -c "from tools.db_store import migrate_json_to_db; print(migrate_json_to_db())"
   ```
3. Configure HTTPS reverse proxy (Nginx / Caddy / Cloudflare Tunnel) with TLS certificates before exposing to the public internet.

---

## 4. Admin, Product Upload & Order SOP
- **Product Upload Guide**: Sign in to `admin_app.py` -> *Add Product* -> *Edit Full Specs & Verify* -> *Product Images* (upload genuine seller photos across the 9 views) -> mark Seller Verified for Fashion Product Passport.
- **Order & Direct UPI Manual Verification SOP**:
  1. Customer selects **COD** or **Direct UPI**, submits UTR reference, and ticks explicit confirmation.
  2. Direct UPI orders enter status `Awaiting Payment Verification` (`Pending Manual Verification`).
  3. Dealer checks actual bank credit in their bank/UPI app, opens *Orders, UPI & Dispatch* in `admin_app.py`, updates Payment Verification to `Verified Paid (UPI)` (or `Paid (Cash Collected)` for COD after delivery), and updates Dispatch Status.
- **Backup & Data Export Guide**: Use *Export / Import* and *DB, Backups & Audit* in `admin_app.py` to download `products_export.json` and create `.zip` backups in `memory/backups/`.

---

## 5. Support, License & Troubleshooting
- **One-Time License Scope**: Covers agreed software installation, initial branding, training, and handover. Hosting, domain renewals, managed databases, Groq/AI API tokens, SMS/WhatsApp, payment gateways, and optional annual maintenance are separate recurring third-party or service costs.
- **Troubleshooting**:
  - *401 Google Sheets error*: Check Apps Script deployment permissions ("Anyone" / matching `GOOGLE_SHEETS_TOKEN`). Orders remain safely stored locally.
  - *Voice mic unavailable*: Ensure HTTPS (or `localhost`) browser context and use the built-in Audio Recorder (Groq Whisper) or text chat fallback.

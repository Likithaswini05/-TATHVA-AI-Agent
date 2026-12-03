# TATHVA – Project Baseline Audit

**Audit Date:** 2026-12-03  
**Project Root:** `C:\Users\likit\TATHVA-AI-Agent`  
*(Note: `C:\Users\likit\OneDrive\Desktop - Copy\Desktop\TATHVA-AI-Agent` exists as an empty ReparsePoint directory with 0 files; the active codebase resides at `C:\Users\likit\TATHVA-AI-Agent`.)*  
**Python Version:** 3.11.9 (`.venv`)  
**Git Status at Audit:** Not initialized (initial checkpoint created after baseline docs & backup).

---

## 1. Existing Entry Points
- `streamlit_app.py`: Customer Storefront (calls `tools.storefront_ui.render_customer_storefront(demo_mode=False)`).
- `admin_app.py`: Private Dealer Admin Dashboard (`tools.admin_ui.render_admin_dashboard_page`).
- `sales_app.py`: Public Commercial Sales & Guided Demo (`tools.demo_presentation_ui`, `tools.commercial_tool.submit_dealer_enquiry`).
- `owner_app.py`: Private TATHVA Owner Portal (`tools.commercial_tool`).
- `app.py`: Legacy CLI Groq Assistant (`openai` client against Groq endpoint).

---

## 2. Existing Modules Inventory (`tools/`)
| Module | Purpose | Current State |
|---|---|---|
| `admin_tool.py` | Admin & staff auth, product CRUD, image upload, order updates, consultations, analytics, staff CRUD | Working; partial RBAC enforcement on backend (`_require_admin` missing `required_perm` on several functions); in-memory session dict only; non-transactional cancel restock |
| `admin_ui.py` | Streamlit Admin UI (12 tabs) | Working; missing dedicated Analytics/Export charts tab, GST summary/HSN/monthly reports, staff password reset, stock movement ledger UI |
| `commercial_tool.py` | Owner auth, dealer enquiries, private quotations, Pillow PDF export, 16-step onboarding | Working; owner sessions lack TTL/expiry & persistence |
| `order_tool.py` | Order creation (`save_order`), customer lookup, cancellation | Working; writes `orders.json` + `products.json` only (does not sync `tathva.db` automatically); missing idempotency flags for stock/coupon reversal |
| `db_store.py` | SQLite (`data/tathva.db`) schema (`18` tables + `sqlite_sequence`) & `migrate_json_to_db()` | Working manual migration; mutations do not auto-sync SQLite |
| `cart_tool.py` | Shopping cart (`data/cart.json`) | Uses `os.replace` without file locking or `dealer_id` scoping |
| `wishlist_tool.py` | Wishlist (`data/wishlist.json`) | Direct `open(..., "w")` (non-atomic, no lock, no `dealer_id`) |
| `favourites_tool.py` | Favourites (`data/favourites.json`) | Direct `open(..., "w")` (non-atomic, no lock, no `dealer_id`) |
| `customer_memory.py` | Customer preferences & delivery address (`memory/customer_memory.json`) | Uses `os.replace` without file locking or customer auth gating |
| `voice_agent.py` | Groq LLM tool-calling + Whisper STT (`openai/gpt-oss-120b`, `whisper-large-v3`) | Working; missing mobile validation on `remove_from_cart`, `remove_from_wishlist`, `remove_from_favourites`, `save_customer_preference`, `request_clear_*`; lacks coupon support in `prepare_order` |
| `storefront_ui.py` | Full Streamlit storefront + Voice + Studio + Checkout | **CRITICAL:** Entering any 10-digit mobile number immediately exposes private customer records without OTP/PIN authentication |
| `offers_tool.py` | Offers, coupons, BOGO, pricing engine, redemptions | Complete & audited; atomic writes |
| `gst_billing_tool.py` | GST calculation, validation, Pillow PDF invoice, GSTR-1 CSV | Basic implementation; uses random hex invoice IDs instead of monotonic sequence, Pillow image PDF instead of ReportLab, missing state code mapping, legal business name, HSN/monthly summaries, and unregistered bill-of-supply handling |
| `returns_tool.py` | Customer RMA & Admin return/exchange management | Basic RMA; lacks image evidence, formal order lifecycle state-machine validation, inspection status, and atomic order sync |
| `inventory_tool.py` | Low-stock & out-of-stock alert scanner | Basic alert scan; lacks stock movement ledger, restock tool, and movement reports |
| `whatsapp_tool.py` | Meta WhatsApp Cloud API text sender & audit log | Fails closed when unconfigured; lacks provider abstraction, lifecycle template helpers, and customer opt-in/opt-out unification |
| `abandoned_cart_tool.py` | Cart inactivity scan, consent check, cooldowns, recovery log | Working; needs coupon conversion attribution |
| `loyalty_tool.py` | Loyalty points, ledger, tiers, referrals, redemption | Working; needs admin tier/config refinement & verification |
| `trend_advisor_tool.py` | Sales/wishlist demand signals & Groq merchandising report | Working owner report & public trending; needs customer-facing seasonal/wedding/festival/budget/occasion advisor & demand forecasting |
| `business_config.py` | Store branding, GSTIN, state, delivery config, policies | Working; needs `legal_business_name`, `state_code`, `gst_registered`, `invoice_sequence` |
| `product_schema.py` / `product_tool.py` | 10-section product schema & multilingual search | Working; needs `tax_classification` & optional `dealer_id` isolation |
| `reviews_tool.py`, `audit_tool.py`, `backup_tool.py`, `location_tool.py`, `qr_tool.py`, `sheets_tool.py`, `companion_tool.py`, `style_studio_tool.py`, `studio_plus_tool.py` | Supporting modules | Working |

---

## 3. Existing Database Schema (`data/tathva.db`)
18 tables present at baseline:
- `abandoned_cart_logs` (0 rows)
- `audit_logs` (30 rows)
- `business_settings` (0 rows)
- `coupon_redemptions` (0 rows)
- `coupons` (0 rows)
- `customers` (3 rows)
- `enquiries` (0 rows)
- `inventory_alerts` (0 rows)
- `loyalty_accounts` (0 rows)
- `loyalty_transactions` (0 rows)
- `offers` (0 rows)
- `onboarding` (0 rows)
- `orders` (2 rows — out of sync with `data/orders.json` which has 3 rows)
- `product_reviews` (0 rows)
- `products` (3 rows)
- `quotations` (0 rows)
- `returns_requests` (0 rows)
- `whatsapp_logs` (0 rows)

---

## 4. Baseline Test Results (`2026-12-03`)
Command: `.venv\Scripts\python.exe -m unittest test_offers_coupons test_phase_a test_phase_b test_phase_c test_phase_d test_tathva_commercial test_tathva_v4 -v`
- **Total:** 22 tests run in 95.92s
- **Passed:** 20
- **Failed:** 2 (both in `test_tathva_v4.py`):
  1. `test_admin_auth_orders_upi_cod_and_passport_verification`: `AssertionError: 2 != 1` — `data/orders.json` already contains a pre-existing order (`TATHVA-EBB1E5F3`) for `9876500001` (`self.cust_a`).
  2. `test_voice_agent_hinglish_and_confirmation_gate`: `AssertionError: 'Confirmed' != 'Cancelled'` — `get_customer_orders(self.cust_a)[0]` returned the pre-existing `Confirmed` order instead of the newly created & cancelled order.
- Note: Standalone scripts (`test_cart.py`, `test_wishlist.py`, `test_favourites.py`, `test_memory.py`, `test_sheets.py`) are manual script runners, not `unittest` suites.

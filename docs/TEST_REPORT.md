# TATHVA – Test Report

## 1. Baseline Test Run (Before Modifications)
- **Date:** 2026-12-03 09:48 IST
- **Command:**
  `C:\Users\likit\TATHVA-AI-Agent\.venv\Scripts\python.exe -m unittest test_offers_coupons test_phase_a test_phase_b test_phase_c test_phase_d test_tathva_commercial test_tathva_v4 -v`
- **Outcome:** `Ran 22 tests in 95.920s` — **20 PASSED, 2 FAILED**
- **Pre-Existing Baseline Failures Diagnosed:**
  1. `test_tathva_v4.TestTathvaV4.test_admin_auth_orders_upi_cod_and_passport_verification`: `AssertionError: 2 != 1` — `data/orders.json` already held a pre-existing order (`TATHVA-EBB1E5F3`, dated `2026-12-03T09:39:00`) for `9876500001`.
  2. `test_tathva_v4.TestTathvaV4.test_voice_agent_hinglish_and_confirmation_gate`: `AssertionError: 'Confirmed' != 'Cancelled'` — `get_customer_orders(self.cust_a)[0]` matched that pre-existing `Confirmed` order instead of the test's newly created order.

---

## 2. Post-Transformation Verification Runs (2026-12-03)

### A. Compile Verification
- **Command:** `.venv\Scripts\python.exe -m compileall -q streamlit_app.py admin_app.py owner_app.py sales_app.py app.py tools`
- **Outcome:** Exited with code `0` (all Python entry points and `tools/` modules compiled cleanly).

### B. Full Security, GST, Phases 3–7 & Core Regression Suite
- **Command:**
  `.venv\Scripts\pytest.exe test_phase_1_security.py test_phase_2_gst.py test_phases_3_to_7.py test_offers_coupons.py test_phase_a.py test_phase_b.py test_phase_c.py test_phase_d.py test_tathva_commercial.py -v`
- **Outcome:** **26 passed in 48.24s** (0 failures, 0 skipped).
- **Verified Suites & Coverage:**
  - `test_phase_1_security.py` (**5/5 PASSED**):
    - Fail-closed customer OTP when no provider is configured; explicit `TATHVA_DEV_AUTH_MODE=1` OTP issuance, 5-min expiry, 5-attempt lockout, 30s cooldown rate limit, single-use consumption, salted PBKDF2 PIN auth, session TTL & logout invalidation, cross-customer isolation.
    - Admin & Owner session TTL expiration, cross-scope rejection, forged token rejection.
    - Idempotent admin order cancellation restoring stock once, reverting coupon usage once, syncing SQLite automatically, blocking double-restoration and reopening of cancelled orders.
    - Voice Agent mobile validation (`remove_from_cart`, `remove_from_wishlist`, `remove_from_favourites`) and server-validated `coupon_code` in `prepare_order` with explicit confirmation.
    - Multi-threaded concurrent atomic JSON writes (8 threads across wishlist, favourites, cart) and `dealer_id` isolation.
  - `test_phase_2_gst.py` (**1/1 PASSED**):
    - Unregistered boutique 0% tax Bill of Supply (no fabricated GSTIN), GST-registered intra-state CGST+SGST vs inter-state IGST, `Exempt` classification, monotonic sequential invoice & credit-note numbering, ReportLab `%PDF` output, HSN & monthly summaries.
  - `test_phases_3_to_7.py` (**4/4 PASSED**):
    - Phase 3: Return request with PNG evidence upload, order lifecycle transition guards, inspection status gating, manual refund approval gating, idempotent restock + `stock_movements`.
    - Phase 4: `admin_restock_product`, `admin_get_stock_movements`, `compute_business_analytics`, CSV & multi-sheet OpenPyXL `.xlsx` export.
    - Phase 5: Granular backend RBAC across `dispatcher`, `payment_verifier`, `catalogue_manager`, `read_only_staff`, plus `change_own_password` and `admin_reset_staff_password` session revocation.
    - Phase 6 & 7: Loyalty tiers (`Bronze`, `Silver`, `Gold`, `Royal Couture`), abandoned cart coupon attribution, WhatsApp provider & consent enforcement (mocked Meta API), customer in-stock fashion recommendations & demand forecast.
  - `test_offers_coupons.py` (**3/3 PASSED**)
  - `test_phase_a.py` (**2/2 PASSED**)
  - `test_phase_b.py` (**2/2 PASSED**)
  - `test_phase_c.py` (**2/2 PASSED**)
  - `test_phase_d.py` (**3/3 PASSED**)
  - `test_tathva_commercial.py` (**4/4 PASSED**)

### C. Legacy V4 Suite (`test_tathva_v4.py`)
- **Command:** `.venv\Scripts\pytest.exe test_tathva_v4.py -v`
- **Outcome:** **4 passed, 2 failed in 107.52s** — exact same 2 pre-existing `data/orders.json` fixture collisions observed in the baseline run (`test_admin_auth_orders_upi_cod_and_passport_verification` and `test_voice_agent_hinglish_and_confirmation_gate`); 4/4 unaffected tests (`test_companion_modules_and_isolation`, `test_multilingual_search`, `test_order_confirmation_and_cancellation_gate`, `test_qr_and_product_passport_verified_only`) passed.

### Notes on Mocked / Local External Services
- `sheets_tool.send_order_to_sheet` was mocked in new Phase 1–7 unit tests and returned `401 Client Error: Unauthorized` in legacy integration tests (expected when local `GOOGLE_SHEETS_TOKEN` is unauthorized).
- Meta WhatsApp Cloud API calls were verified using `unittest.mock.patch` (never sending real external WhatsApp messages without credentials and consent).

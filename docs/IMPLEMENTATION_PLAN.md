# TATHVA – Production Transformation Implementation Plan

## Execution Protocol
Sequential, test-driven phases preserving all existing functionality, backward compatibility, and non-secret security posture.

---

## Phase 0: Baseline Audit, Backup & Git Checkpoint
- [x] Read-only codebase & SQLite schema audit
- [x] Baseline unittest run (20/22 passing; 2 failures diagnosed as pre-existing order fixture collision in `data/orders.json`)
- [x] Create `docs/PROJECT_BASELINE.md`, `docs/IMPLEMENTATION_PLAN.md`, `docs/SECURITY_AUDIT.md`, `docs/TEST_REPORT.md`, `docs/CHANGELOG.md`
- [ ] Create full `.zip` backup in `memory/backups/` before edits
- [ ] Initialize Git repository and create initial baseline checkpoint commit (respecting `.gitignore`)
- [ ] Install minimal required libraries (`reportlab`, `openpyxl`, `pytest`) in `.venv` and update `requirements.txt`

---

## Phase 1: Security and Data Integrity (CRITICAL)
1. **Shared File Locking & Atomic JSON Storage (`tools/file_utils.py`)**
   - Thread-safe + cross-process locked atomic writes (`tempfile` in target dir + `os.replace`) and corrupt-file guard.
   - Roll out across `cart_tool.py`, `wishlist_tool.py`, `favourites_tool.py`, `customer_memory.py`, `order_tool.py`, `product_tool.py`, `admin_tool.py`, `commercial_tool.py`, `offers_tool.py`, `loyalty_tool.py`, `returns_tool.py`, `inventory_tool.py`, `reviews_tool.py`, `abandoned_cart_tool.py`, `whatsapp_tool.py`, `audit_tool.py`, `business_config.py`.
2. **Customer Authentication (`tools/customer_auth.py` + `tools/storefront_ui.py`)**
   - OTP provider abstraction (fail-closed when unconfigured; explicit development-only OTP preview mode controlled by `TATHVA_DEV_AUTH_MODE=1` or explicit dev flag).
   - Salted PBKDF2 PIN setup/verify/change alternative.
   - OTP expiry (5 min), max verification attempts (5), rate limiting (per-phone cooldown & hourly limit), session tokens with TTL & invalidation.
   - Gate private customer views in `storefront_ui.py` (addresses, orders, measurements/fit profile, wardrobe photos, consultations, feedback, returns, loyalty) behind verified customer session.
3. **Admin & Customer Order Cancellation Idempotency (`tools/order_tool.py`, `tools/admin_tool.py`)**
   - Shared idempotent cancellation logic restoring stock (matched by `product_id` or `product_name`), reverting coupon redemptions (`offers_tool.revert_order_redemption`), and reverting loyalty (`loyalty_tool.revert_order_loyalty`) exactly once (`stock_restored`, `coupon_reverted`, `loyalty_reverted` flags).
   - Prevent double reversal or invalid re-cancellation; record stock movement & sync SQLite.
4. **Admin & Owner Session Security (`tools/admin_tool.py`, `tools/commercial_tool.py`)**
   - Enforce strict TTL & expiration timestamp validation (fail closed on invalid/missing `expires_at`) on both Admin and Owner sessions.
   - Safe persistent hashed session registry (`memory/sessions.json` or SQLite `auth_sessions` table) so valid sessions survive process restarts while invalidations/logouts/deactivations/password resets revoke immediately.
5. **Voice Agent Security & Coupon Support (`tools/voice_agent.py`)**
   - Validate 10-digit Indian mobile number for `remove_from_cart`, `remove_from_wishlist`, `remove_from_favourites`, `request_clear_*`, `save_customer_preference`, `get_customer_memory`.
   - Add validated `coupon_code` & `payment_method` support to `prepare_order` while preserving explicit customer confirmation.
6. **Automatic SQLite Synchronization (`tools/db_store.py`)**
   - Auto-sync product, order, customer, and module mutations to SQLite (`data/tathva.db`) in transaction-safe helpers.
7. **Multi-Dealer Isolation**
   - Add backward-compatible `dealer_id` support (defaulting to `tathva_default` without altering single-store data) across `products`, `orders`, `cart`, `wishlist`, `favourites`, `customer_memory`.

---

## Phase 2: GST Billing and Tax Invoices
- Extend `business_config.py` with `legal_business_name`, `gst_registered`, `state_code` (2-digit Indian GST state code lookup), `invoice_sequence`.
- Extend `product_schema.py` with `tax_classification` (`Taxable`, `Exempt`, `Nil Rated`, `Zero Rated`).
- Upgrade `gst_billing_tool.py`:
  - Sequential monotonic invoice & credit note numbering (persisted atomically).
  - Discount-aware CGST/SGST (intra-state) vs IGST (inter-state) by state code/name, supporting non-GST-registered boutiques ("Bill of Supply / Retail Receipt" without fabricated GSTIN).
  - Real **ReportLab** A4 PDF generation for Tax Invoices, Bills of Supply, and Credit Notes.
  - GSTR-1 CSV, HSN-wise summary, tax-rate summary, and monthly sales/tax reports.
- Integrate into `admin_ui.py` & `storefront_ui.py`.

---

## Phase 3: Returns, Exchanges and Refunds (RMA)
- Upgrade `returns_tool.py` & `order_tool.py`:
  - Full lifecycle states (`Ordered`, `Confirmed`, `Processing`, `Shipped`, `Delivered`, `Return Requested`, `Return Approved`, `Returned`, `Refund Initiated`, `Refunded`, `Exchange Completed`, `Cancelled`) with backward-compatible mapping and enforced state transition rules.
  - Optional image evidence upload with safe validation (`memory/return_images/`).
  - Return inspection record, explicit refund approval gate (never auto-issuing real payment refunds without authorized provider & explicit approval), exchange dispatch & inventory update, order status sync.

---

## Phase 4: Smart Inventory and Business Analytics
- Upgrade `inventory_tool.py`: stock movement ledger (`data/stock_movements.json` + SQLite), `admin_restock_product`, configurable reorder thresholds, stock movement reports.
- Create `tools/analytics_tool.py`: date-filtered KPIs (total sales, net revenue, discounts, delivery charges, total orders, AOV), top-selling products, slow-moving products, category performance, customer purchase trends, CSV & Excel (`.xlsx` via `openpyxl`) export.
- Upgrade `admin_ui.py` with interactive charts, date filters, restock/movement ledger, and exports.

---

## Phase 5: Staff and Role-Based Access Control (RBAC)
- Expand `STAFF_ROLES` and `ROLE_PERMISSIONS` in `admin_tool.py` to include all 8 requested roles (`super_admin`, `store_owner`, `catalogue_manager`, `order_manager`, `dispatcher`, `payment_verifier`, `customer_support`, `read_only_staff`) plus backward-compatible aliases (`admin`, `store_manager`, `order_dispatcher`, `finance_billing`, `catalogue_editor`).
- Enforce `required_perm` on **every** backend admin function across all modules.
- Add `change_own_password` and `admin_reset_staff_password` with immediate session revocation and audit logging.
- Enforce UI visibility/disablement in `admin_ui.py`.

---

## Phase 6: WhatsApp and Customer Automation
- Refactor `whatsapp_tool.py` with clean `WhatsAppProvider` abstraction (`MetaCloudWhatsAppProvider`, fail-closed unconfigured behavior) and lifecycle notification helpers (order confirmation, dispatch, delivery update, support, offer notifications, abandoned cart recovery).
- Enforce strict opt-in/opt-out consent (`customer_memory` / `abandoned_cart_tool`), never fabricating delivery.
- Add abandoned cart recovery coupon attribution (`abandoned_cart_tool.py` + `order_tool.py`).
- Verify & expose loyalty tiers, ledger, referrals, and admin configuration cleanly.

---

## Phase 7: AI Fashion Intelligence
- Upgrade `trend_advisor_tool.py`:
  - Customer-facing intelligent recommendation engine (`get_customer_fashion_recommendations`) covering seasonal trends, wedding outfits, festival collections, colour combinations, personal styling, budget, and occasion — strictly grounded in actual in-stock catalogue products.
  - Owner-facing demand forecasting (order velocity & stock runway days), trending categories, stock gap detection, product performance, seasonal buying suggestions — using Groq when configured and honest deterministic fallback without fabricating data.

---

## Phase 8: Complete Verification & Production Handover
- Dedicated unit, security, business logic, and integration test suites for Phases 1–7.
- Full regression test run (`unittest` / `pytest`).
- Finalize `docs/TEST_REPORT.md`, `docs/SECURITY_AUDIT.md`, `docs/CHANGELOG.md`, and `docs/DEPLOYMENT_AND_HANDOVER.md`.

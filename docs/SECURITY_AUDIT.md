# TATHVA – Security Audit Report

**Initial Audit Date:** 2026-12-03  
**Post-Transformation Audit Date:** 2026-12-03  
**Scope:** `C:\Users\likit\TATHVA-AI-Agent`

---

## Findings & Remediation Status

### [CRITICAL-01] Unauthenticated Customer Record Exposure (`tools/storefront_ui.py`)
- **Baseline Finding:** Entering any 10-digit Indian mobile number immediately exposed delivery addresses, orders, wardrobe photos, measurements, consultations, cart, wishlist, favourites, returns, and loyalty.
- **Remediation Implemented:**
  - Created [`tools/customer_auth.py`](file:///C:/Users/likit/TATHVA-AI-Agent/tools/customer_auth.py) with 6-digit hashed OTP authentication (5-minute TTL, max 5 attempts with 15-minute lockout, 30s resend cooldown, max 5 requests/hour rate limit), salted PBKDF2-HMAC-SHA256 PIN alternative, and expiring customer session tokens (`TATHVA_CUSTOMER_SESSION_TTL_MINUTES`, default 480m).
  - Fails closed when no external OTP provider (`WHATSAPP_PHONE_NUMBER_ID`/`WHATSAPP_ACCESS_TOKEN` or `TATHVA_OTP_WEBHOOK_URL`) is configured, with an explicit opt-in `TATHVA_DEV_AUTH_MODE=1` flag for local development only.
  - Updated [`tools/storefront_ui.py`](file:///C:/Users/likit/TATHVA-AI-Agent/tools/storefront_ui.py) so `customer_id` is derived exclusively from `verify_customer_session(st.session_state["customer_auth_session"])` and Checkout phone input is locked to the verified customer.
- **Status:** Remediated.

### [HIGH-01] Incomplete Backend RBAC Enforcement (`tools/admin_tool.py`)
- **Baseline Finding:** Several admin functions called `_require_admin(auth_session)` without `required_perm=...`.
- **Remediation Implemented:**
  - Enforced granular permissions (`catalogue`, `catalogue_read`, `orders`, `orders_read`, `dispatch_update`, `payment_verify`, `consultations`, `customers_read`, `analytics_read`, `staff_manage`, `backups`, etc.) on every backend function in `tools/admin_tool.py`.
  - Expanded role matrix to cover `super_admin`, `store_owner`, `catalogue_manager`, `order_manager`, `dispatcher`, `payment_verifier`, `customer_support`, `read_only_staff` (plus legacy aliases `store_manager`, `order_dispatcher`, `finance_billing`, `catalogue_editor`).
  - Added `change_own_password` and `admin_reset_staff_password` with immediate session revocation.
- **Status:** Remediated.

### [HIGH-02] Non-Expiring & Volatile Owner/Admin Sessions (`tools/commercial_tool.py`, `tools/admin_tool.py`)
- **Baseline Finding:** Owner sessions had no `expires_at`; Admin session parsing ignored `ValueError`; sessions were volatile in-memory only.
- **Remediation Implemented:**
  - Created [`tools/session_store.py`](file:///C:/Users/likit/TATHVA-AI-Agent/tools/session_store.py) persisting SHA-256 token hashes in SQLite `auth_sessions` with strict fail-closed `expires_at` checks, TTLs for Admin (`TATHVA_ADMIN_SESSION_TTL_MINUTES`), Owner (`TATHVA_OWNER_SESSION_TTL_MINUTES`), and Customer (`TATHVA_CUSTOMER_SESSION_TTL_MINUTES`), and instant revocation on logout/deactivation/password change.
- **Status:** Remediated.

### [HIGH-03] Missing Mobile Validation in Voice Agent (`tools/voice_agent.py`)
- **Baseline Finding:** `remove_from_cart`, `remove_from_wishlist`, `remove_from_favourites`, `request_clear_*`, `save_customer_preference` lacked mobile validation.
- **Remediation Implemented:**
  - Enforced `_is_valid_mobile(cid)` (`[6-9]\d{9}`) and cross-customer access checks across all customer-scoped Voice Agent tools, and added server-validated `coupon_code` support to `prepare_order` while preserving explicit confirmation.
- **Status:** Remediated.

### [MEDIUM-01] Non-Atomic JSON Writes & Missing File Locks
- **Baseline Finding:** `wishlist_tool.py` and `favourites_tool.py` wrote directly without `os.replace`; other JSON stores lacked locks.
- **Remediation Implemented:**
  - Created [`tools/file_utils.py`](file:///C:/Users/likit/TATHVA-AI-Agent/tools/file_utils.py) with re-entrant thread + advisory OS file locking (`msvcrt`/`fcntl`), `mkstemp` + `fsync` + `os.replace` retry, and corrupt-JSON protection across all JSON storage modules.
- **Status:** Remediated.

### [MEDIUM-02] Non-Transactional Order Cancellation & Missing Idempotency Flags
- **Baseline Finding:** `admin_update_order` could double-restore or desync stock/coupons and swallowed reversal exceptions.
- **Remediation Implemented:**
  - Unified `apply_order_cancellation` in [`tools/order_tool.py`](file:///C:/Users/likit/TATHVA-AI-Agent/tools/order_tool.py) with `stock_restored`, `coupon_reverted`, `loyalty_reverted` idempotency flags, `product_id`/`product_name` matching, stock movement ledger entries, and lifecycle transition validation (`validate_order_status_transition`).
- **Status:** Remediated.

### [MEDIUM-03] SQLite Desynchronization (`tools/db_store.py`)
- **Baseline Finding:** Runtime JSON writes did not update `data/tathva.db`.
- **Remediation Implemented:**
  - Added `sync_products_to_db`, `sync_order_to_db`, `sync_orders_to_db`, `sync_customer_to_db`, `sync_return_to_db`, `sync_stock_movement_to_db` called automatically on runtime mutations.
- **Status:** Remediated.

### [LOW-01] Multi-Dealer Isolation
- **Remediation Implemented:**
  - Added optional `dealer_id` scoping (preserving `"tathva_default"` single-store ownership) across `products`, `orders`, `cart`, `wishlist`, `favourites`, and `customer_memory` via `scoped_customer_key`.
- **Status:** Remediated.

---

## Remaining Operational Risks / Recommendations
1. Deploy behind TLS/HTTPS reverse proxy (`streamlit_app.py`, `admin_app.py`, `owner_app.py`, `sales_app.py` on separate ports/hosts).
2. Never enable `TATHVA_DEV_AUTH_MODE=1` in production; configure Meta WhatsApp Cloud API (`WHATSAPP_PHONE_NUMBER_ID`, `WHATSAPP_ACCESS_TOKEN`) or `TATHVA_OTP_WEBHOOK_URL` for live OTP delivery.
3. Configure `DATABASE_URL` with PostgreSQL and a dedicated multi-tenant database driver if scaling horizontally beyond single-node SQLite.

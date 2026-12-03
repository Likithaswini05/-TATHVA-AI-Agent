# TATHVA – Security Audit Report

**Initial Audit Date:** 2026-12-03  
**Scope:** Full read-only security review of `C:\Users\likit\TATHVA-AI-Agent`.

---

## Critical & High Findings (Baseline)

### [CRITICAL-01] Unauthenticated Customer Record Exposure (`tools/storefront_ui.py`)
- **Finding:** Entering any syntactically valid 10-digit Indian mobile number (`[6-9]\d{9}`) into the sidebar input (`key="customer_mobile"`) immediately links the profile and exposes `get_delivery_address`, order history, cart, wishlist, favourites, wardrobe photos, fit measurements, consultations, returns, and loyalty balance without OTP, PIN, or session verification.
- **Status:** Open (Targeted in Phase 1A).

### [HIGH-01] Incomplete Backend RBAC Enforcement (`tools/admin_tool.py`)
- **Finding:** Several admin backend functions call `_require_admin(auth_session)` without `required_perm=...`:
  - `admin_delete_product`
  - `admin_upload_product_image`
  - `admin_delete_product_image`
  - `admin_set_verification`
  - `admin_list_orders`
  - `admin_list_consultations`
  - `admin_update_consultation_status`
  - `admin_export_products_json`
  - `admin_import_products_json`
  - `admin_list_customers`
  - `admin_get_analytics`
  Consequently, any low-privilege staff role (e.g., `catalogue_editor` or `order_dispatcher`) can list orders, list customer PII, export/import products, or delete products directly via backend calls.
- **Status:** Open (Targeted in Phase 5).

### [HIGH-02] Non-Expiring & Volatile Owner/Admin Sessions (`tools/commercial_tool.py`, `tools/admin_tool.py`)
- **Finding 1:** `commercial_tool.authenticate_owner` issues tokens without `expires_at`, and `verify_owner_session` never checks expiration.
- **Finding 2:** `admin_tool.verify_admin_session` ignores `ValueError` when parsing `expires_at` instead of failing closed.
- **Finding 3:** Both `_ACTIVE_ADMIN_SESSIONS` and `_ACTIVE_OWNER_SESSIONS` are in-memory dictionaries only, without persisted revocable token hashes.
- **Status:** Open (Targeted in Phase 1C).

### [HIGH-03] Missing Mobile Validation in Voice Agent (`tools/voice_agent.py`)
- **Finding:** `remove_from_cart`, `remove_from_wishlist`, `remove_from_favourites`, `save_customer_preference`, `request_clear_cart`, `request_clear_wishlist`, and `request_clear_favourites` do not validate `re.fullmatch(r"[6-9]\d{9}", cid)` before invoking underlying storage tools.
- **Status:** Open (Targeted in Phase 1E).

### [MEDIUM-01] Non-Atomic JSON Writes & Missing File Locks (`wishlist_tool.py`, `favourites_tool.py`, `cart_tool.py`, etc.)
- **Finding:** `wishlist_tool.save_wishlist` and `favourites_tool.save_favourites` write directly to the JSON file (`open(..., "w")`), risking partial/corrupt files on crash or concurrent Streamlit requests. Other tools use `os.replace` without file locking.
- **Status:** Open (Targeted in Phase 1D).

### [MEDIUM-02] Non-Transactional Order Cancellation & Missing Idempotency Flags (`tools/admin_tool.py`, `tools/order_tool.py`)
- **Finding:** `admin_update_order` writes `orders.json` before restoring stock, silently swallows errors from `revert_order_redemption`/`revert_order_loyalty` (`except Exception: pass`), matches products only by `product_name` (ignoring `product_id`), and lacks `stock_restored`/`coupon_reverted`/`loyalty_reverted` flags on order records.
- **Status:** Open (Targeted in Phase 1B).

### [MEDIUM-03] SQLite Desynchronization (`tools/db_store.py`)
- **Finding:** Runtime mutations write JSON files without updating `data/tathva.db` (baseline observed 3 orders in `orders.json` vs 2 rows in SQLite `orders` table).
- **Status:** Open (Targeted in Phase 1F).

### [LOW-01] Missing Multi-Tenant `dealer_id` Scoping on Core Customer Stores
- **Finding:** `products.json`, `cart.json`, `wishlist.json`, `favourites.json`, and `customer_memory.json` do not scope records by `dealer_id`, unlike `offers`, `loyalty`, `returns`, `inventory_alerts`, and `reviews`.
- **Status:** Open (Targeted in Phase 1G, preserving `tathva_default` single-store compatibility).

---

## Remediations Verified
*(Updated as phases are completed and tested.)*

# TATHVA – Changelog

All notable changes across the TATHVA production transformation.

## [Production Transformation Release] - 2026-12-03

### Added
- `tools/file_utils.py`: Re-entrant thread-safe and OS-locked (`msvcrt`/`fcntl`) atomic JSON read/write/update utilities (`os.replace` with Windows retry).
- `tools/session_store.py`: Persistent SQLite-backed SHA-256 session registry (`auth_sessions`) with strict fail-closed expiration checks and subject-level revocation.
- `tools/customer_auth.py`: OTP-based & salted PBKDF2 PIN customer authentication with 5-minute OTP expiry, 5-attempt lockout, 30s cooldown, 5/hr rate limiting, fail-closed production behavior, and explicit `TATHVA_DEV_AUTH_MODE=1` development mode.
- `tools/analytics_tool.py`: Real-data business analytics engine with date filtering, daily sales trends, category performance, top/slow movers, customer repeat trends, CSV export, and multi-sheet OpenPyXL Excel (`.xlsx`) export.
- `test_phase_1_security.py`, `test_phase_2_gst.py`, `test_phases_3_to_7.py`: Automated security, GST, RMA, inventory/analytics, RBAC, WhatsApp/loyalty, and AI fashion intelligence test suites.

### Changed
- **Phase 1 (Security & Integrity):**
  - `tools/storefront_ui.py`: Replaced raw mobile input bypass with verified customer OTP/PIN session sign-in and locked checkout phone to authenticated customer; added Customer AI Fashion Stylist finder and RMA reason/evidence upload.
  - `tools/order_tool.py`: Added `apply_order_cancellation` with idempotency flags (`stock_restored`, `coupon_reverted`, `loyalty_reverted`), `ORDER_LIFECYCLE_STATUSES`, `validate_order_status_transition`, sequential invoice/credit note wiring, and SQLite sync.
  - `tools/admin_tool.py` & `tools/commercial_tool.py`: Migrated sessions to `session_store` with TTL enforcement; fixed cancellation restock/coupon reversal idempotency.
  - `tools/voice_agent.py`: Enforced 10-digit mobile validation on `remove_from_cart`, `remove_from_wishlist`, `remove_from_favourites`, `request_clear_*`, `save_customer_preference`, `get_customer_memory`; added server-validated `coupon_code` and `payment_method` to `prepare_order`.
  - `tools/db_store.py`: Added `auth_sessions` and `stock_movements` tables plus automatic sync helpers (`sync_products_to_db`, `sync_order_to_db`, `sync_orders_to_db`, `sync_customer_to_db`, `sync_return_to_db`, `sync_stock_movement_to_db`).
  - `tools/cart_tool.py`, `tools/wishlist_tool.py`, `tools/favourites_tool.py`, `tools/customer_memory.py`, `tools/product_tool.py`, `tools/product_schema.py`: Upgraded to locked atomic JSON writes and optional `dealer_id` scoping (preserving `tathva_default`).
- **Phase 2 (GST Billing):**
  - `tools/business_config.py` & `tools/gst_billing_tool.py`: Added `legal_business_name`, `gst_registered`, `state_code`, `tax_classification`, monotonic sequential invoice/credit-note numbering (`data/invoice_sequences.json`), ReportLab A4 PDF generation (Tax Invoice, Bill of Supply, Credit Note), and HSN/rate/monthly GST summaries.
- **Phase 3 (RMA & Order Lifecycle):**
  - `tools/returns_tool.py`: Added `RETURN_REASONS`, `INSPECTION_STATUSES`, optional validated evidence photo upload (`memory/return_images/`), state-transition guards, inspection gating, manual refund approval gating, and automatic order status sync.
- **Phase 4 (Smart Inventory & Analytics):**
  - `tools/inventory_tool.py`: Added `record_stock_movement`, `admin_restock_product`, and `admin_get_stock_movements`.
  - `tools/admin_ui.py`: Added GST config/tax classification fields, HSN & monthly GST summaries, RMA inspection & refund approval controls, Quick Restock & Stock Movement History, Business Analytics charts + CSV/Excel exports, and Staff Password / Permission Matrix controls.
- **Phase 5 (Staff RBAC):**
  - `tools/admin_tool.py`: Added `store_owner`, `catalogue_manager`, `order_manager`, `dispatcher`, `payment_verifier`, `customer_support`, `read_only_staff` alongside legacy roles; enforced granular `required_perm` checks across all admin endpoints; added `change_own_password` and `admin_reset_staff_password`.
- **Phase 6 (WhatsApp & Loyalty):**
  - `tools/whatsapp_tool.py`: Added `BaseWhatsAppProvider` / `MetaCloudWhatsAppProvider`, customer marketing opt-in and transactional opt-out controls, and `send_order_lifecycle_whatsapp`.
  - `tools/abandoned_cart_tool.py`: Added `admin_get_abandoned_cart_attribution`.
  - `tools/loyalty_tool.py`: Added `compute_loyalty_tier` (`Bronze`, `Silver`, `Gold`, `Royal Couture`).
- **Phase 7 (AI Fashion Intelligence):**
  - `tools/trend_advisor_tool.py`: Added customer-facing `get_customer_fashion_recommendations` and owner-facing `compute_demand_forecast`.

## [Baseline Checkpoint] - 2026-12-03
- Created baseline docs, pre-transformation backup zip, and initial Git commit (`ec7a659`).

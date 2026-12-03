import os
import unittest
from datetime import date, timedelta
from pathlib import Path

from tools.admin_tool import authenticate_admin, has_admin_account, logout_admin, setup_initial_admin
from tools.db_store import get_db_table_counts, migrate_json_to_db
from tools.offers_tool import (
    admin_delete_coupon,
    admin_delete_offer,
    admin_get_coupon_analytics,
    admin_list_coupons,
    admin_list_offers,
    admin_save_coupon,
    admin_save_offer,
    admin_toggle_coupon,
    admin_toggle_offer,
    get_active_public_offers,
    get_available_public_coupons,
    validate_and_price_order,
)
from tools.order_tool import cancel_customer_order, save_order

BASE_DIR = Path(__file__).resolve().parent


class TestOffersAndCoupons(unittest.TestCase):
    def setUp(self):
        self.tracked = [
            BASE_DIR / "data" / "offers.json",
            BASE_DIR / "data" / "orders.json",
            BASE_DIR / "data" / "products.json",
            BASE_DIR / "data" / "business_settings.json",
            BASE_DIR / "data" / "tathva.db",
            BASE_DIR / "memory" / "admin_auth.json",
            BASE_DIR / "memory" / "audit_log.json",
        ]
        self.snapshots = {p: (p.read_bytes() if p.exists() else None) for p in self.tracked}
        self.orig_env_u = os.environ.pop("TATHVA_ADMIN_USERNAME", None)
        self.orig_env_p = os.environ.pop("TATHVA_ADMIN_PASSWORD", None)

        adm_file = BASE_DIR / "memory" / "admin_auth.json"
        if adm_file.exists():
            adm_file.unlink()
        setup_initial_admin("offers_admin_test", "OffersAdmin123!")
        auth = authenticate_admin("offers_admin_test", "OffersAdmin123!")
        self.assertTrue(auth["success"])
        self.session = auth["session"]

        self.today = date.today()
        self.s_day = (self.today - timedelta(days=1)).isoformat()
        self.e_day = (self.today + timedelta(days=15)).isoformat()
        self.cust_a = "9876511111"
        self.cust_b = "9876522222"

    def tearDown(self):
        try:
            logout_admin(self.session)
        except Exception:
            pass
        for p, data in self.snapshots.items():
            if data is None:
                if p.exists():
                    p.unlink()
            else:
                p.write_bytes(data)
        if self.orig_env_u is not None:
            os.environ["TATHVA_ADMIN_USERNAME"] = self.orig_env_u
        if self.orig_env_p is not None:
            os.environ["TATHVA_ADMIN_PASSWORD"] = self.orig_env_p

    def test_admin_crud_and_dealer_isolation(self):
        # Reject unauthorized mutations
        self.assertFalse(admin_save_coupon(None, {"code": "HACK10", "title": "Hack", "discount_type": "percentage", "discount_value": 10})["success"])
        self.assertFalse(admin_save_offer({"authenticated": True, "role": "customer"}, {"title": "No"})["success"])

        # Create, edit, toggle, delete offer
        o_res = admin_save_offer(
            self.session,
            {
                "title": "Saree Festival 10%",
                "offer_type": "percentage",
                "discount_value": 10,
                "max_discount_cap": 600,
                "scope_type": "category",
                "target_categories": ["Saree"],
                "start_date": self.s_day,
                "expiry_date": self.e_day,
                "active": True,
            },
            dealer_id="dealer_alpha",
        )
        self.assertTrue(o_res["success"])
        oid = o_res["offer"]["offer_id"]

        # Dealer isolation check
        self.assertEqual(len(admin_list_offers(self.session, dealer_id="dealer_alpha")["offers"]), 1)
        self.assertEqual(len(admin_list_offers(self.session, dealer_id="dealer_beta")["offers"]), 0)
        self.assertEqual(len(get_active_public_offers(dealer_id="dealer_beta")), 0)

        # Toggle & delete offer with confirmation gate
        self.assertTrue(admin_toggle_offer(self.session, oid, False, dealer_id="dealer_alpha")["success"])
        self.assertEqual(len(get_active_public_offers(dealer_id="dealer_alpha")), 0)
        self.assertFalse(admin_delete_offer(self.session, oid, confirmed=False, dealer_id="dealer_alpha")["success"])
        self.assertTrue(admin_delete_offer(self.session, oid, confirmed=True, dealer_id="dealer_alpha")["success"])

    def test_coupon_validation_rules_and_limits(self):
        saree = {"id": "T001", "name": "Designer Silk Saree", "category": "Saree", "price": 4500, "stock": 10}
        kurti = {"id": "T003", "name": "Designer Kurti", "category": "Kurti", "price": 1500, "stock": 10}

        # 1. Valid percentage coupon with max cap + min order + total & per-customer limits
        c1 = admin_save_coupon(
            self.session,
            {
                "code": "SILK20",
                "title": "20% Off Max 500",
                "discount_type": "percentage",
                "discount_value": 20,
                "min_order_value": 2000,
                "max_discount_cap": 500,
                "start_date": self.s_day,
                "expiry_date": self.e_day,
                "total_usage_limit": 2,
                "per_customer_limit": 1,
                "scope_type": "storewide",
                "active": True,
            },
        )
        self.assertTrue(c1["success"])

        # Duplicate code prevented
        dup = admin_save_coupon(self.session, {"code": "silk20", "title": "Dup", "discount_type": "fixed", "discount_value": 100})
        self.assertFalse(dup["success"])

        # Valid pricing with max discount cap applied (20% of 4500 = 900 -> capped at 500)
        p_valid = validate_and_price_order(saree, 1, customer_id=self.cust_a, coupon_code="SILK20")
        self.assertTrue(p_valid["success"])
        self.assertEqual(p_valid["discount_amount"], 500.0)
        self.assertEqual(p_valid["final_total"], 4000.0)

        # Reject below min order value (Kurti 1500 < 2000)
        p_min = validate_and_price_order(kurti, 1, customer_id=self.cust_a, coupon_code="SILK20")
        self.assertFalse(p_min["success"])
        self.assertIn("Minimum order value", p_min["error"])

        # Reject invalid code
        p_inv = validate_and_price_order(saree, 1, customer_id=self.cust_a, coupon_code="NOPE99")
        self.assertFalse(p_inv["success"])

        # Reject inactive code
        cid = c1["coupon"]["coupon_id"]
        admin_toggle_coupon(self.session, cid, False)
        self.assertFalse(validate_and_price_order(saree, 1, customer_id=self.cust_a, coupon_code="SILK20")["success"])
        admin_toggle_coupon(self.session, cid, True)

        # Reject expired code
        admin_save_coupon(
            self.session,
            {
                "code": "OLD10",
                "title": "Expired",
                "discount_type": "fixed",
                "discount_value": 200,
                "start_date": (self.today - timedelta(days=10)).isoformat(),
                "expiry_date": (self.today - timedelta(days=2)).isoformat(),
                "active": True,
            },
        )
        p_exp = validate_and_price_order(saree, 1, customer_id=self.cust_a, coupon_code="OLD10")
        self.assertFalse(p_exp["success"])
        self.assertIn("expired", p_exp["error"].lower())

        # Fixed discount clamped cleanly against negative totals (₹5000 off ₹1500 kurti -> ₹0 total, never < 0)
        admin_save_coupon(
            self.session,
            {
                "code": "BIGFLAT",
                "title": "Flat ₹5000",
                "discount_type": "fixed",
                "discount_value": 5000,
                "scope_type": "product",
                "target_products": ["T003"],
                "start_date": self.s_day,
                "expiry_date": self.e_day,
                "active": True,
            },
        )
        p_clamp = validate_and_price_order(kurti, 1, customer_id=self.cust_a, coupon_code="BIGFLAT")
        self.assertTrue(p_clamp["success"])
        self.assertEqual(p_clamp["discount_amount"], 1500.0)
        self.assertEqual(p_clamp["final_total"], 0.0)
        # Scope check: T003-only coupon rejected on Saree T001
        self.assertFalse(validate_and_price_order(saree, 1, customer_id=self.cust_a, coupon_code="BIGFLAT")["success"])

    def test_save_order_coupons_idempotency_cod_upi_bxgy_and_cancel_revert(self):
        # Create coupon (limit 1 per customer) + automatic Buy 2 Get 1 offer on Kurti
        admin_save_coupon(
            self.session,
            {
                "code": "FEST500",
                "title": "₹500 Festive Off",
                "discount_type": "fixed",
                "discount_value": 500,
                "min_order_value": 1000,
                "start_date": self.s_day,
                "expiry_date": self.e_day,
                "total_usage_limit": 2,
                "per_customer_limit": 1,
                "scope_type": "storewide",
                "active": True,
            },
        )
        admin_save_offer(
            self.session,
            {
                "title": "Buy 2 Get 1 Free Kurti",
                "offer_type": "bxgy",
                "buy_qty": 2,
                "get_qty": 1,
                "bxgy_discount_percent": 100,
                "scope_type": "category",
                "target_categories": ["Kurti"],
                "start_date": self.s_day,
                "expiry_date": self.e_day,
                "active": True,
            },
        )

        # 1. Server recalculates & prevents stacking: 3 Kurtis (₹1500*3 = 4500) + FEST500 -> BXGY ₹1500 beats FEST500 (₹500), non-stacked!
        bxgy_order = save_order(
            "Ananya", self.cust_a, "12", "Main Rd", "Hyderabad", "Telangana", "500034",
            "Designer Kurti", "M", 3, True, payment_method="COD", coupon_code="FEST500", idempotency_key="IDEM-BXGY-1",
        )
        self.assertNotIn("error", bxgy_order)
        self.assertEqual(bxgy_order["subtotal"], 4500.0)
        self.assertEqual(bxgy_order["discount_amount"], 1500.0)
        self.assertEqual(bxgy_order["total_price"], 3000.0)
        self.assertEqual(bxgy_order["payment_method"], "COD")

        # Refresh / duplicate retry with same idempotency_key returns existing order & doesn't double charge/deduct stock
        replay = save_order(
            "Ananya", self.cust_a, "12", "Main Rd", "Hyderabad", "Telangana", "500034",
            "Designer Kurti", "M", 3, True, payment_method="COD", coupon_code="FEST500", idempotency_key="IDEM-BXGY-1",
        )
        self.assertTrue(replay.get("idempotent_replay"))
        self.assertEqual(replay["order_id"], bxgy_order["order_id"])

        # 2. Direct UPI order with FEST500 coupon on Saree (₹4500 - ₹500 = ₹4000, Pending Manual Verification)
        upi_ord = save_order(
            "Ananya", self.cust_a, "12", "Main Rd", "Hyderabad", "Telangana", "500034",
            "Designer Silk Saree", "Free Size", 1, True, payment_method="UPI",
            upi_transaction_ref="UTR9988776655", coupon_code="FEST500", idempotency_key="IDEM-UPI-2",
        )
        self.assertNotIn("error", upi_ord)
        self.assertEqual(upi_ord["total_price"], 4000.0)
        self.assertEqual(upi_ord["applied_coupon_code"], "FEST500")
        self.assertEqual(upi_ord["payment_status"], "Pending Manual Verification")

        # Duplicate use beyond per-customer limit=1 rejected for customer A
        over_cust = save_order(
            "Ananya", self.cust_a, "12", "Main Rd", "Hyderabad", "Telangana", "500034",
            "Designer Silk Saree", "Free Size", 1, True, payment_method="COD",
            coupon_code="FEST500", idempotency_key="IDEM-DUP-A",
        )
        self.assertIn("error", over_cust)
        self.assertIn("already used", over_cust["error"])

        # Cancelling UPI order reverts redemption so customer A can reuse FEST500
        self.assertTrue(cancel_customer_order(self.cust_a, upi_ord["order_id"], customer_confirmed=True)["success"])
        reuse_ok = validate_and_price_order(
            {"id": "T001", "name": "Designer Silk Saree", "category": "Saree", "price": 4500},
            1, customer_id=self.cust_a, coupon_code="FEST500",
        )
        self.assertTrue(reuse_ok["success"])

        # Analytics & SQLite DB sync check
        an = admin_get_coupon_analytics(self.session)
        self.assertTrue(an["success"])
        self.assertTrue(len(an["redemptions"]) >= 2)
        mig = migrate_json_to_db()
        self.assertTrue(mig["success"])
        counts = get_db_table_counts()
        self.assertGreaterEqual(counts["offers"], 1)
        self.assertGreaterEqual(counts["coupons"], 1)
        self.assertGreaterEqual(counts["coupon_redemptions"], 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)

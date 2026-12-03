import os
import unittest
from pathlib import Path

from tools.admin_tool import (
    admin_update_order,
    admin_update_product,
    authenticate_admin,
    logout_admin,
    setup_initial_admin,
)
from tools.cart_tool import add_to_cart, load_cart
from tools.db_store import get_db_table_counts, migrate_json_to_db
from tools.inventory_tool import (
    admin_acknowledge_alert,
    admin_scan_and_record_alerts,
    admin_set_product_threshold,
)
from tools.offers_tool import admin_save_coupon, validate_and_price_order
from tools.order_tool import save_order
from tools.product_tool import load_products
from tools.reviews_tool import (
    admin_list_reviews,
    admin_moderate_review,
    get_product_reviews_summary,
    submit_verified_review,
)

BASE_DIR = Path(__file__).resolve().parent


class TestPhaseA(unittest.TestCase):
    def setUp(self):
        self.tracked = [
            BASE_DIR / "data" / "products.json",
            BASE_DIR / "data" / "orders.json",
            BASE_DIR / "data" / "cart.json",
            BASE_DIR / "data" / "offers.json",
            BASE_DIR / "data" / "inventory_alerts.json",
            BASE_DIR / "data" / "reviews.json",
            BASE_DIR / "data" / "tathva.db",
            BASE_DIR / "memory" / "admin_auth.json",
            BASE_DIR / "memory" / "audit_log.json",
        ]
        self.snapshots = {p: (p.read_bytes() if p.exists() else None) for p in self.tracked}
        self.orig_u = os.environ.pop("TATHVA_ADMIN_USERNAME", None)
        self.orig_p = os.environ.pop("TATHVA_ADMIN_PASSWORD", None)
        adm_file = BASE_DIR / "memory" / "admin_auth.json"
        if adm_file.exists():
            adm_file.unlink()
        setup_initial_admin("phasea_admin", "PhaseAAdmin123!")
        self.session = authenticate_admin("phasea_admin", "PhaseAAdmin123!")["session"]
        self.cust_buyer = "9876533331"
        self.cust_other = "9876533332"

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
        if self.orig_u is not None:
            os.environ["TATHVA_ADMIN_USERNAME"] = self.orig_u
        if self.orig_p is not None:
            os.environ["TATHVA_ADMIN_PASSWORD"] = self.orig_p

    def test_inventory_alerts_scan_acknowledge_and_admin_cancel_revert(self):
        # Cart timestamps saved atomically
        self.assertTrue(add_to_cart(self.cust_buyer, "Designer Kurti", "M", 1)["success"])
        cart_data = load_cart()
        self.assertIn("updated_at", cart_data[self.cust_buyer]["Designer Kurti|M"])

        # Set T001 stock=2 with threshold=4 -> LOW_STOCK; T002 stock=0 -> OUT_OF_STOCK
        admin_set_product_threshold(self.session, "T001", 4)
        admin_update_product(self.session, "T001", {"stock": 2})
        admin_update_product(self.session, "T002", {"stock": 0})

        scan = admin_scan_and_record_alerts(self.session, notify_whatsapp=True, admin_phone="9876533331")
        self.assertTrue(scan["success"])
        self.assertGreaterEqual(len(scan["low_stock"]), 1)
        self.assertGreaterEqual(len(scan["out_of_stock"]), 1)
        # Never fake WhatsApp delivery when credentials are missing
        self.assertFalse(scan["notification"]["sent"])

        open_alt = next(a for a in scan["alerts_list"] if a["status"] == "open")
        self.assertTrue(admin_acknowledge_alert(self.session, open_alt["alert_id"])["success"])

        # Verify Admin cancelling order restores stock & reverts coupon redemption
        admin_save_coupon(
            self.session,
            {"code": "ADMCAN10", "title": "10% Off", "discount_type": "percentage", "discount_value": 10, "per_customer_limit": 1, "active": True},
        )
        stock_before = next(p["stock"] for p in load_products() if p["id"] == "T003")
        ord_res = save_order(
            "Buyer", self.cust_buyer, "1", "Rd", "City", "State", "500001",
            "Designer Kurti", "M", 1, True, payment_method="COD", coupon_code="ADMCAN10", idempotency_key="ADM-CAN-1",
        )
        self.assertEqual(next(p["stock"] for p in load_products() if p["id"] == "T003"), stock_before - 1)
        admin_update_order(self.session, ord_res["order_id"], status="Cancelled")
        self.assertEqual(next(p["stock"] for p in load_products() if p["id"] == "T003"), stock_before)
        self.assertTrue(
            validate_and_price_order(
                {"id": "T003", "name": "Designer Kurti", "category": "Kurti", "price": 1500},
                1, customer_id=self.cust_buyer, coupon_code="ADMCAN10",
            )["success"]
        )
        mig = migrate_json_to_db()
        self.assertTrue(mig["success"])
        self.assertGreaterEqual(get_db_table_counts()["inventory_alerts"], 1)

    def test_verified_purchase_reviews_and_moderation(self):
        # Unverified user cannot publish verified review
        unv = submit_verified_review(self.cust_other, "FAKE-ORD", "T001", "Designer Silk Saree", 5, title="Fake", comment="Not bought")
        self.assertFalse(unv["success"])

        # Real purchase unlocks review
        ord_res = save_order(
            "Meera", self.cust_buyer, "10", "Rd", "Hyd", "Telangana", "500034",
            "Designer Silk Saree", "Free Size", 1, True,
        )
        ok_rev = submit_verified_review(
            self.cust_buyer, ord_res["order_id"], "T001", "Designer Silk Saree", 5,
            title="Gorgeous Silk", comment="Authentic shine and weight.", fit_feedback="Free Size / Comfortable",
        )
        self.assertTrue(ok_rev["success"])
        rid = ok_rev["review"]["review_id"]

        # Duplicate review for same order blocked
        dup_rev = submit_verified_review(self.cust_buyer, ord_res["order_id"], "T001", "Designer Silk Saree", 4, title="Again", comment="Dup")
        self.assertFalse(dup_rev["success"])

        # Summary & admin moderation
        summ = get_product_reviews_summary(product_id="T001", product_name="Designer Silk Saree")
        self.assertEqual(summ["count"], 1)
        self.assertEqual(summ["average_rating"], 5.0)
        self.assertTrue(admin_moderate_review(self.session, rid, status="hidden", admin_reply="Checked")["success"])
        self.assertEqual(get_product_reviews_summary(product_id="T001")["count"], 0)
        self.assertTrue(admin_moderate_review(self.session, rid, status="approved", admin_reply="Thank you!")["success"])
        self.assertEqual(len(admin_list_reviews(self.session)["reviews"]), 1)

        mig = migrate_json_to_db()
        self.assertTrue(mig["success"])
        cnts = get_db_table_counts()
        self.assertGreaterEqual(cnts["product_reviews"], 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)

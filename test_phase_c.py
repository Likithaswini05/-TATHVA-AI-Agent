import os
import unittest
from pathlib import Path

from tools.admin_tool import (
    admin_add_product,
    admin_create_staff,
    admin_list_staff,
    admin_update_order,
    admin_update_staff,
    authenticate_admin,
    has_staff_permission,
    logout_admin,
    setup_initial_admin,
    verify_admin_session,
)
from tools.db_store import get_db_table_counts, migrate_json_to_db
from tools.offers_tool import admin_save_coupon
from tools.order_tool import save_order
from tools.product_tool import load_products
from tools.returns_tool import (
    admin_list_returns,
    admin_update_return_status,
    get_customer_returns,
    request_return_or_exchange,
)

BASE_DIR = Path(__file__).resolve().parent


class TestPhaseC(unittest.TestCase):
    def setUp(self):
        self.tracked = [
            BASE_DIR / "data" / "products.json",
            BASE_DIR / "data" / "orders.json",
            BASE_DIR / "data" / "offers.json",
            BASE_DIR / "data" / "returns.json",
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
        setup_initial_admin("phasec_super", "PhaseCSuper123!")
        self.super_sess = authenticate_admin("phasec_super", "PhaseCSuper123!")["session"]
        self.cust_a = "9876555551"
        self.cust_b = "9876555552"

    def tearDown(self):
        try:
            logout_admin(self.super_sess)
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

    def test_delivery_tracking_and_returns_exchange_flow(self):
        ord_res = save_order(
            "Divya", self.cust_a, "22", "Main Rd", "Hyderabad", "Telangana", "500034",
            "Designer Kurti", "M", 1, True, payment_method="COD",
        )
        oid = ord_res["order_id"]

        # Reject return before delivery
        pre = request_return_or_exchange(self.cust_a, oid, "Size Exchange", "Need L", requested_size="L")
        self.assertFalse(pre["success"])

        # Mark Dispatched then Delivered with Courier & AWB tracking
        upd = admin_update_order(
            self.super_sess, oid,
            status="Delivered",
            dispatch_status="Delivered",
            dispatch_note="Delivered at doorstep",
            courier_partner="BlueDart",
            tracking_awb="BD-11223344",
            estimated_delivery="Delivered Today",
        )
        self.assertTrue(upd["success"])
        self.assertEqual(upd["order"]["tracking_awb"], "BD-11223344")
        self.assertGreaterEqual(len(upd["order"]["tracking_history"]), 2)

        # Reject cross-customer return attempt
        self.assertFalse(request_return_or_exchange(self.cust_b, oid, "Return & Refund", "Test")["success"])

        # Valid Return & Refund request + stock restock guard + over-refund guard
        rma = request_return_or_exchange(self.cust_a, oid, "Return & Refund", "Colour slightly different")
        self.assertTrue(rma["success"])
        rmid = rma["request"]["return_id"]

        # Prevent duplicate open RMA
        self.assertFalse(request_return_or_exchange(self.cust_a, oid, "Return & Refund", "Dup")["success"])

        # Reject over-refund (> order total)
        self.assertFalse(admin_update_return_status(self.super_sess, rmid, "Refund Processed", refund_status="Refund Completed", refund_amount=99999)["success"])

        stock_before = next(p["stock"] for p in load_products() if p["id"] == "T003")
        ok_rma = admin_update_return_status(
            self.super_sess, rmid, "Refund Processed",
            refund_status="Refund Completed", refund_amount=1500.0,
            admin_note="Approved & refunded", restore_stock=True,
        )
        self.assertTrue(ok_rma["success"])
        self.assertEqual(next(p["stock"] for p in load_products() if p["id"] == "T003"), stock_before + 1)
        # Updating again does not double-restock
        admin_update_return_status(self.super_sess, rmid, "Completed", restore_stock=True)
        self.assertEqual(next(p["stock"] for p in load_products() if p["id"] == "T003"), stock_before + 1)
        self.assertEqual(len(get_customer_returns(self.cust_a)), 1)
        self.assertEqual(len(admin_list_returns(self.super_sess)["returns"]), 1)

        mig = migrate_json_to_db()
        self.assertTrue(mig["success"])
        self.assertGreaterEqual(get_db_table_counts()["returns_requests"], 1)

    def test_staff_roles_and_granular_permissions(self):
        # Create restricted order_dispatcher staff user
        cr = admin_create_staff(self.super_sess, "dispatch_raj", "Dispatch123!", "order_dispatcher", full_name="Raj Dispatcher")
        self.assertTrue(cr["success"])
        auth_disp = authenticate_admin("dispatch_raj", "Dispatch123!")
        self.assertTrue(auth_disp["success"])
        disp_sess = auth_disp["session"]

        # Dispatcher CAN list returns / update orders, CANNOT add products, create coupons, or create staff
        self.assertTrue(has_staff_permission(disp_sess, "orders"))
        self.assertFalse(has_staff_permission(disp_sess, "catalogue"))
        self.assertTrue(admin_list_returns(disp_sess)["success"])
        self.assertFalse(admin_add_product(disp_sess, {"name": "Blocked", "category": "Saree", "color": "Red", "sizes": ["S"], "price": 1000, "stock": 1})["success"])
        self.assertFalse(admin_save_coupon(disp_sess, {"code": "NOPE", "title": "Blocked", "discount_type": "fixed", "discount_value": 100})["success"])
        self.assertFalse(admin_create_staff(disp_sess, "hacker", "Hack12345!", "super_admin")["success"])

        # Deactivating staff user immediately invalidates active session token
        self.assertTrue(admin_update_staff(self.super_sess, "dispatch_raj", active=False)["success"])
        self.assertFalse(verify_admin_session(disp_sess))
        self.assertFalse(authenticate_admin("dispatch_raj", "Dispatch123!")["success"])
        self.assertGreaterEqual(len(admin_list_staff(self.super_sess)["staff"]), 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)

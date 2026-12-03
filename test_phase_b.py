import os
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from tools.abandoned_cart_tool import (
    admin_scan_abandoned_carts,
    admin_send_abandoned_cart_reminder,
    get_customer_reminder_consent,
    set_customer_reminder_consent,
)
from tools.admin_tool import authenticate_admin, logout_admin, setup_initial_admin
from tools.cart_tool import add_to_cart
from tools.db_store import get_db_table_counts, migrate_json_to_db
from tools.loyalty_tool import (
    admin_adjust_customer_points,
    admin_get_loyalty_overview,
    admin_save_loyalty_config,
    apply_referral_code,
    get_customer_loyalty,
    validate_loyalty_redemption,
)
from tools.order_tool import cancel_customer_order, save_order

BASE_DIR = Path(__file__).resolve().parent


class TestPhaseB(unittest.TestCase):
    def setUp(self):
        self.tracked = [
            BASE_DIR / "data" / "products.json",
            BASE_DIR / "data" / "orders.json",
            BASE_DIR / "data" / "cart.json",
            BASE_DIR / "data" / "offers.json",
            BASE_DIR / "data" / "loyalty.json",
            BASE_DIR / "data" / "abandoned_carts.json",
            BASE_DIR / "data" / "tathva.db",
            BASE_DIR / "memory" / "customer_memory.json",
            BASE_DIR / "memory" / "admin_auth.json",
            BASE_DIR / "memory" / "audit_log.json",
        ]
        self.snapshots = {p: (p.read_bytes() if p.exists() else None) for p in self.tracked}
        self.orig_u = os.environ.pop("TATHVA_ADMIN_USERNAME", None)
        self.orig_p = os.environ.pop("TATHVA_ADMIN_PASSWORD", None)
        adm_file = BASE_DIR / "memory" / "admin_auth.json"
        if adm_file.exists():
            adm_file.unlink()
        setup_initial_admin("phaseb_admin", "PhaseBAdmin123!")
        self.session = authenticate_admin("phaseb_admin", "PhaseBAdmin123!")["session"]
        self.cust_ref = "9876544441"
        self.cust_new = "9876544442"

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

    def test_loyalty_points_referral_checkout_and_cancel_revert(self):
        # Referral setup & self-referral / double-claim protection
        ref_acc = get_customer_loyalty(self.cust_ref)["account"]
        ref_code = ref_acc["referral_code"]
        self.assertFalse(apply_referral_code(self.cust_ref, ref_code)["success"])
        self.assertTrue(apply_referral_code(self.cust_new, ref_code)["success"])
        self.assertFalse(apply_referral_code(self.cust_new, ref_code)["success"])
        self.assertEqual(get_customer_loyalty(self.cust_ref)["account"]["points_balance"], 100)
        self.assertEqual(get_customer_loyalty(self.cust_new)["account"]["points_balance"], 50)

        # Admin manual adjustment & cap check
        self.assertTrue(admin_adjust_customer_points(self.session, self.cust_new, 100, "Bonus")["success"])
        self.assertEqual(get_customer_loyalty(self.cust_new)["account"]["points_balance"], 150)

        # Min redeem & negative guard
        admin_save_loyalty_config(self.session, {"min_redeem_points": 50, "max_redeem_percent": 25.0, "points_per_100_inr": 2, "point_value_inr": 1.0, "referral_bonus_referrer": 100, "referral_bonus_referee": 50, "active": True})
        self.assertFalse(validate_loyalty_redemption(self.cust_new, 20, 1500)["success"])
        self.assertFalse(validate_loyalty_redemption(self.cust_new, 999, 1500)["success"])

        # Order redemption (redeem 150 pts on ₹4500 Saree -> max 25%=1125 -> 150 pts=₹150 off; earn floor(4350/100)*2=86 pts)
        ord_res = save_order(
            "Kavya", self.cust_new, "1", "Rd", "Hyd", "Telangana", "500034",
            "Designer Silk Saree", "Free Size", 1, True, loyalty_points_to_redeem=150,
        )
        self.assertNotIn("error", ord_res)
        self.assertEqual(ord_res["loyalty_points_redeemed"], 150)
        self.assertEqual(ord_res["total_price"], 4350.0)
        self.assertEqual(ord_res["loyalty_points_earned"], 86)
        self.assertEqual(get_customer_loyalty(self.cust_new)["account"]["points_balance"], 86)

        # Cancel reverts earned & restores redeemed points -> back to 150
        self.assertTrue(cancel_customer_order(self.cust_new, ord_res["order_id"], customer_confirmed=True)["success"])
        self.assertEqual(get_customer_loyalty(self.cust_new)["account"]["points_balance"], 150)
        self.assertTrue(admin_get_loyalty_overview(self.session)["success"])

    def test_abandoned_cart_consent_and_cooldown(self):
        # Customer A consents; Customer B does NOT consent
        self.assertTrue(add_to_cart(self.cust_ref, "Designer Kurti", "M", 1)["success"])
        self.assertTrue(add_to_cart(self.cust_new, "Designer Kurti", "S", 1)["success"])
        set_customer_reminder_consent(self.cust_ref, True)
        self.assertTrue(get_customer_reminder_consent(self.cust_ref))
        self.assertFalse(get_customer_reminder_consent(self.cust_new))

        future_now = datetime.now() + timedelta(hours=2)
        scan = admin_scan_abandoned_carts(self.session, min_inactive_minutes=30, now_override=future_now)
        self.assertTrue(scan["success"])
        self.assertIn(self.cust_ref, [c["customer_id"] for c in scan["eligible_with_consent"]])
        self.assertIn(self.cust_new, [c["customer_id"] for c in scan["skipped_no_consent"]])

        # Refuses sending to unconsented customer B
        self.assertFalse(admin_send_abandoned_cart_reminder(self.session, self.cust_new)["success"])

        # Logs recovery cleanly for consented customer A without faking WhatsApp send
        sent_res = admin_send_abandoned_cart_reminder(self.session, self.cust_ref, coupon_code="DEMO10")
        self.assertTrue(sent_res["success"])
        self.assertEqual(sent_res["entry"]["delivery_status"], "logged_pending_channel")

        # Cooldown prevents duplicate reminder spam within 24h
        scan2 = admin_scan_abandoned_carts(self.session, min_inactive_minutes=30, cooldown_hours=24, now_override=future_now)
        self.assertEqual(scan2["eligible_with_consent"], [])
        self.assertEqual([c["customer_id"] for c in scan2["skipped_cooldown"]], [self.cust_ref])

        mig = migrate_json_to_db()
        self.assertTrue(mig["success"])
        cnts = get_db_table_counts()
        self.assertGreaterEqual(cnts["loyalty_accounts"], 2)
        self.assertGreaterEqual(cnts["abandoned_cart_logs"], 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)

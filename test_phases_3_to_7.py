import io
import json
import os
import shutil
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import openpyxl
from PIL import Image

import tools.abandoned_cart_tool as ac_tool
import tools.admin_tool as admin_tool
import tools.analytics_tool as analytics_tool
import tools.cart_tool as cart_tool
import tools.inventory_tool as inv_tool
import tools.loyalty_tool as loy_tool
import tools.offers_tool as offers_tool
import tools.order_tool as order_tool
import tools.product_tool as prod_tool
import tools.returns_tool as ret_tool
import tools.trend_advisor_tool as trend_tool
import tools.whatsapp_tool as wa_tool

BASE_DIR = Path(__file__).resolve().parent


def _make_png():
    buf = io.BytesIO()
    Image.new("RGB", (60, 60), (180, 40, 90)).save(buf, format="PNG")
    return buf.getvalue()


class _MockWAResp:
    def __init__(self, status_code=200):
        self.status_code = status_code
        self._json = {"messages": [{"id": "wamid.ok"}]}
        self.content = json.dumps(self._json).encode("utf-8")

    def raise_for_status(self):
        if self.status_code >= 400:
            raise Exception(f"HTTP {self.status_code}")

    def json(self):
        return self._json


class TestPhases3To7(unittest.TestCase):
    def setUp(self):
        self.tracked = [
            BASE_DIR / "data" / "products.json",
            BASE_DIR / "data" / "orders.json",
            BASE_DIR / "data" / "offers.json",
            BASE_DIR / "data" / "cart.json",
            BASE_DIR / "data" / "returns.json",
            BASE_DIR / "data" / "inventory_alerts.json",
            BASE_DIR / "data" / "stock_movements.json",
            BASE_DIR / "data" / "abandoned_carts.json",
            BASE_DIR / "data" / "loyalty.json",
            BASE_DIR / "data" / "whatsapp_logs.json",
            BASE_DIR / "data" / "invoice_sequences.json",
            BASE_DIR / "data" / "tathva.db",
            BASE_DIR / "memory" / "admin_auth.json",
            BASE_DIR / "memory" / "customer_memory.json",
            BASE_DIR / "memory" / "audit_log.json",
        ]
        self.snapshots = {p: (p.read_bytes() if p.exists() else None) for p in self.tracked}
        self.orig_env = {
            k: os.environ.pop(k, None)
            for k in ("TATHVA_ADMIN_USERNAME", "TATHVA_ADMIN_PASSWORD", "WHATSAPP_PHONE_NUMBER_ID", "WHATSAPP_ACCESS_TOKEN", "GROQ_API_KEY")
        }
        adm_f = BASE_DIR / "memory" / "admin_auth.json"
        if adm_f.exists():
            adm_f.unlink()
        admin_tool.setup_initial_admin("p37_super", "SuperPass!123")
        self.super_sess = admin_tool.authenticate_admin("p37_super", "SuperPass!123")["session"]
        self.cust_a = "9876577771"

    def tearDown(self):
        for p, raw in self.snapshots.items():
            if raw is None:
                if p.exists():
                    p.unlink()
            else:
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(raw)
        img_d = ret_tool.RETURN_IMG_DIR / self.cust_a
        if img_d.exists():
            shutil.rmtree(img_d, ignore_errors=True)
        for k, v in self.orig_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def test_phase3_returns_evidence_inspection_and_lifecycle_transitions(self):
        with patch("tools.order_tool.send_order_to_sheet", return_value={"success": True, "message": "mocked"}):
            ord_res = order_tool.save_order(
                "Neha", self.cust_a, "10", "Road", "Hyderabad", "Telangana", "500034",
                "Designer Kurti", "M", 1, True, payment_method="COD",
            )
        oid = ord_res["order_id"]

        # Reject invalid pre-delivery status jump
        bad_jump = admin_tool.admin_update_order(self.super_sess, oid, status="Refunded")
        self.assertFalse(bad_jump["success"])

        # Deliver order
        self.assertTrue(admin_tool.admin_update_order(self.super_sess, oid, status="Delivered", dispatch_status="Delivered")["success"])

        # Submit return with optional image evidence
        rma = ret_tool.request_return_or_exchange(
            self.cust_a,
            oid,
            "Return & Refund",
            "Colour / Shade Mismatch: Lighter than expected",
            evidence_bytes=_make_png(),
            evidence_filename="proof.png",
        )
        self.assertTrue(rma["success"])
        rmid = rma["request"]["return_id"]
        self.assertTrue(rma["request"]["evidence_image_path"])
        # Order status automatically synced to Return Requested
        self.assertEqual(order_tool.get_order_status(self.cust_a, oid)["orders"][0]["status"], "Return Requested")

        # Failed inspection blocks refund & restock; unapproved refund blocked
        failed_ins = ret_tool.admin_update_return_status(
            self.super_sess, rmid, "Received & Inspected",
            inspection_status="Failed - Damaged / Used", inspection_notes="Stained",
            refund_status="Refund Completed", refund_amount=1500.0, restore_stock=True,
        )
        self.assertFalse(failed_ins["success"])

        unapproved_rf = ret_tool.admin_update_return_status(
            self.super_sess, rmid, "Received & Inspected",
            inspection_status="Passed - Unused & Tags Intact",
            refund_status="Refund Completed", refund_amount=1500.0, refund_approved=False,
        )
        self.assertFalse(unapproved_rf["success"])

        # Pass inspection -> approve manual refund + restock -> order becomes Refunded
        ok_rf = ret_tool.admin_update_return_status(
            self.super_sess, rmid, "Refund Processed",
            inspection_status="Passed - Unused & Tags Intact", inspection_notes="Tags intact",
            refund_status="Refund Completed", refund_amount=1500.0, restore_stock=True, refund_approved=True,
        )
        self.assertTrue(ok_rf["success"])
        self.assertEqual(order_tool.get_order_status(self.cust_a, oid)["orders"][0]["status"], "Refunded")

    def test_phase4_restock_movements_analytics_and_excel_export(self):
        # Restock T003 and verify stock movement ledger
        before = next(p["stock"] for p in prod_tool.load_products() if p["id"] == "T003")
        rs = inv_tool.admin_restock_product(self.super_sess, "T003", 5, note="Fresh festive lot")
        self.assertTrue(rs["success"])
        after = next(p["stock"] for p in prod_tool.load_products() if p["id"] == "T003")
        self.assertEqual(after, before + 5)

        mvs = inv_tool.admin_get_stock_movements(self.super_sess, product_id="T003")
        self.assertTrue(mvs["success"])
        self.assertTrue(any(m["reason"] == "manual_restock" and m["delta"] == 5 for m in mvs["movements"]))

        with patch("tools.order_tool.send_order_to_sheet", return_value={"success": True, "message": "mocked"}):
            order_tool.save_order(
                "Asha", self.cust_a, "10", "Road", "Hyderabad", "Telangana", "500034",
                "Designer Kurti", "M", 2, True, payment_method="COD",
            )

        rep = analytics_tool.compute_business_analytics(self.super_sess)
        self.assertTrue(rep["success"])
        self.assertGreater(rep["kpis"]["net_revenue"], 0)
        self.assertGreater(rep["kpis"]["average_order_value"], 0)
        self.assertGreaterEqual(len(rep["category_performance"]), 1)

        csv_txt = analytics_tool.export_analytics_csv(rep)
        self.assertIn("KPI", csv_txt)
        xlsx_bytes = analytics_tool.export_analytics_excel_bytes(rep)
        wb = openpyxl.load_workbook(io.BytesIO(xlsx_bytes))
        self.assertIn("KPI Summary", wb.sheetnames)
        self.assertIn("Category Performance", wb.sheetnames)

    def test_phase5_staff_roles_backend_rbac_and_password_management(self):
        # Create Dispatcher, Payment Verifier, Catalogue Manager, Read-Only Staff
        for uname, role in [
            ("disp_u", "dispatcher"),
            ("pay_u", "payment_verifier"),
            ("cat_u", "catalogue_manager"),
            ("ro_u", "read_only_staff"),
        ]:
            self.assertTrue(admin_tool.admin_create_staff(self.super_sess, uname, "Pass@1234", role)["success"])

        disp_s = admin_tool.authenticate_admin("disp_u", "Pass@1234")["session"]
        pay_s = admin_tool.authenticate_admin("pay_u", "Pass@1234")["session"]
        cat_s = admin_tool.authenticate_admin("cat_u", "Pass@1234")["session"]
        ro_s = admin_tool.authenticate_admin("ro_u", "Pass@1234")["session"]

        with patch("tools.order_tool.send_order_to_sheet", return_value={"success": True, "message": "mocked"}):
            ord_res = order_tool.save_order(
                "UpiUser", self.cust_a, "10", "Road", "Hyderabad", "Telangana", "500034",
                "Designer Kurti", "M", 1, True, payment_method="UPI", upi_transaction_ref="UTR99887766",
            )
        oid = ord_res["order_id"]

        # Read-only can list orders & analytics, CANNOT update order or delete product
        self.assertTrue(admin_tool.admin_list_orders(ro_s)["success"])
        self.assertTrue(analytics_tool.compute_business_analytics(ro_s)["success"])
        self.assertFalse(admin_tool.admin_update_order(ro_s, oid, dispatch_status="Dispatched")["success"])
        self.assertFalse(admin_tool.admin_delete_product(ro_s, "T003", confirmed=True)["success"])

        # Dispatcher can update dispatch/AWB, CANNOT verify payment or list customer directory
        self.assertTrue(admin_tool.admin_update_order(disp_s, oid, dispatch_status="Packed", tracking_awb="AWB123")["success"])
        self.assertFalse(admin_tool.admin_update_order(disp_s, oid, payment_status="Verified Paid (UPI)")["success"])
        self.assertFalse(admin_tool.admin_list_customers(disp_s)["success"])

        # Payment verifier can verify UPI payment, CANNOT update dispatch AWB or delete products
        self.assertTrue(admin_tool.admin_update_order(pay_s, oid, payment_status="Verified Paid (UPI)")["success"])
        self.assertFalse(admin_tool.admin_update_order(pay_s, oid, tracking_awb="NOPE")["success"])

        # Catalogue manager CANNOT list orders or customer directory
        self.assertFalse(admin_tool.admin_list_orders(cat_s)["success"])
        self.assertFalse(admin_tool.admin_list_customers(cat_s)["success"])

        # Password change & admin reset immediately revoke active sessions
        self.assertTrue(admin_tool.change_own_password(ro_s, "Pass@1234", "NewPass@567")["success"])
        self.assertFalse(admin_tool.verify_admin_session(ro_s))
        self.assertFalse(admin_tool.authenticate_admin("ro_u", "Pass@1234")["success"])
        self.assertTrue(admin_tool.authenticate_admin("ro_u", "NewPass@567")["success"])

        self.assertTrue(admin_tool.admin_reset_staff_password(self.super_sess, "disp_u", "ResetPass@999")["success"])
        self.assertFalse(admin_tool.verify_admin_session(disp_s))
        self.assertTrue(admin_tool.authenticate_admin("disp_u", "ResetPass@999")["success"])

    def test_phase6_and_7_whatsapp_attribution_loyalty_tiers_and_ai_fashion(self):
        # Loyalty tier calculation
        self.assertEqual(loy_tool.compute_loyalty_tier(0)["tier"], "Bronze")
        self.assertEqual(loy_tool.compute_loyalty_tier(600)["tier"], "Silver")
        self.assertEqual(loy_tool.compute_loyalty_tier(2500)["tier"], "Gold")
        self.assertEqual(loy_tool.compute_loyalty_tier(6000)["tier"], "Royal Couture")

        # Abandoned cart reminder + coupon attribution
        ac_tool.set_customer_reminder_consent(self.cust_a, True)
        cart_tool.add_to_cart(self.cust_a, "Designer Kurti", "M", 1)
        self.assertTrue(
            offers_tool.admin_save_coupon(
                self.super_sess,
                {"code": "RECOVER10", "title": "Cart Recovery 10%", "discount_type": "percentage", "discount_value": 10},
            )["success"]
        )
        rem = ac_tool.admin_send_abandoned_cart_reminder(self.super_sess, self.cust_a, coupon_code="RECOVER10")
        self.assertTrue(rem["success"])

        with patch("tools.order_tool.send_order_to_sheet", return_value={"success": True, "message": "mocked"}):
            ord_res = order_tool.save_order(
                "Meera", self.cust_a, "10", "Road", "Hyderabad", "Telangana", "500034",
                "Designer Kurti", "M", 1, True, payment_method="COD", coupon_code="RECOVER10",
            )
        attr = ac_tool.admin_get_abandoned_cart_attribution(self.super_sess)
        self.assertTrue(attr["success"])
        self.assertEqual(attr["recovered_orders"], 1)
        self.assertEqual(attr["coupon_attributed_orders"], 1)

        # WhatsApp transactional opt-out respected; mocked Meta API send works when opted in
        wa_tool.set_customer_whatsapp_preferences(self.cust_a, transactional_opt_out=True)
        with patch.dict(os.environ, {"WHATSAPP_PHONE_NUMBER_ID": "1234567890", "WHATSAPP_ACCESS_TOKEN": "EAA_REAL_MOCK_TOKEN_123456"}):
            blocked = wa_tool.send_order_lifecycle_whatsapp(self.super_sess, ord_res, "order_confirmation")
            self.assertFalse(blocked["success"])
            wa_tool.set_customer_whatsapp_preferences(self.cust_a, transactional_opt_out=False)
            with patch("tools.whatsapp_tool.requests.post", return_value=_MockWAResp(200)):
                sent = wa_tool.send_order_lifecycle_whatsapp(self.super_sess, ord_res, "dispatch_notification")
                self.assertTrue(sent["success"])

        # Phase 7: Customer-facing fashion recommendations & owner demand forecast
        rec = trend_tool.get_customer_fashion_recommendations(budget=2000, colour_preference="Green")
        self.assertTrue(rec["success"])
        self.assertTrue(all(float(p["price"]) <= 2000 for p in rec["recommended_products"]))

        fc = trend_tool.compute_demand_forecast()
        self.assertFalse(fc["insufficient_sales_history"])
        self.assertGreaterEqual(len(fc["sku_forecasts"]), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)

import json
import os
import unittest
from pathlib import Path
from unittest.mock import patch

import tools.abandoned_cart_tool as ac_tool
import tools.admin_tool as admin_tool
import tools.business_config as biz_cfg
import tools.gst_billing_tool as gst_tool
import tools.loyalty_tool as loy_tool
import tools.offers_tool as offers_tool
import tools.order_tool as order_tool
import tools.product_tool as prod_tool
import tools.trend_advisor_tool as trend_tool
import tools.whatsapp_tool as wa_tool
import tools.wishlist_tool as wish_tool


class DummyResponse:
    def __init__(self, status_code=200, json_data=None):
        self.status_code = status_code
        self._json = json_data or {"messages": [{"id": "wamid.mock123"}]}
        self.content = json.dumps(self._json).encode("utf-8")

    def raise_for_status(self):
        if self.status_code >= 400:
            raise Exception(f"HTTP {self.status_code}")

    def json(self):
        return self._json


BASE_DIR = Path(__file__).resolve().parent


class PhaseDTests(unittest.TestCase):
    def setUp(self):
        self._watched = [
            order_tool.ORDER_FILE,
            prod_tool.PRODUCT_FILE,
            offers_tool.OFFERS_FILE,
            loy_tool.LOYALTY_FILE,
            ac_tool.ABANDONED_FILE,
            wa_tool.WHATSAPP_LOG_FILE,
            biz_cfg.CONFIG_FILE,
            BASE_DIR / "memory" / "admin_auth.json",
            BASE_DIR / "memory" / "audit_log.json",
            BASE_DIR / "memory" / "customer_memory.json",
            wish_tool.WISHLIST_FILE,
        ]
        self._backups = {}
        for p in self._watched:
            path = Path(p)
            self._backups[path] = path.read_bytes() if path.exists() else None

        self.orig_u = os.environ.pop("TATHVA_ADMIN_USERNAME", None)
        self.orig_p = os.environ.pop("TATHVA_ADMIN_PASSWORD", None)
        adm_file = BASE_DIR / "memory" / "admin_auth.json"
        if adm_file.exists():
            adm_file.unlink()
        if wa_tool.WHATSAPP_LOG_FILE.exists():
            wa_tool.WHATSAPP_LOG_FILE.unlink()

        admin_tool.setup_initial_admin("owner_phase_d", "StrongPass!987")
        auth = admin_tool.authenticate_admin("owner_phase_d", "StrongPass!987")
        self.owner_session = auth["session"]

        st_res = admin_tool.admin_create_staff(
            self.owner_session, "catalog_staff", "CatalogPass!987", "catalogue_editor", full_name="Catalog User"
        )
        self.assertTrue(st_res["success"])
        st_auth = admin_tool.authenticate_admin("catalog_staff", "CatalogPass!987")
        self.catalog_session = st_auth["session"]

    def tearDown(self):
        if self.orig_u is not None:
            os.environ["TATHVA_ADMIN_USERNAME"] = self.orig_u
        else:
            os.environ.pop("TATHVA_ADMIN_USERNAME", None)
        if self.orig_p is not None:
            os.environ["TATHVA_ADMIN_PASSWORD"] = self.orig_p
        else:
            os.environ.pop("TATHVA_ADMIN_PASSWORD", None)
        for path, raw in self._backups.items():
            if raw is None:
                if path.exists():
                    path.unlink()
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(raw)

    def test_gst_calculations_invoice_pdf_and_gstr1_report(self):
        ok, norm = gst_tool.validate_gstin("36abcde1234f1z5")
        self.assertTrue(ok)
        self.assertEqual(norm, "36ABCDE1234F1Z5")
        bad_ok, _ = gst_tool.validate_gstin("INVALIDGST")
        self.assertFalse(bad_ok)

        intra = gst_tool.calculate_gst_breakdown(
            4500.0, gst_rate=5.0, customer_state="Telangana", store_state="Telangana", tax_mode="inclusive"
        )
        self.assertEqual(intra["gross_total"], 4500.0)
        self.assertLessEqual(round(abs(intra["cgst_amount"] - intra["sgst_amount"]), 2), 0.01)
        self.assertAlmostEqual(intra["cgst_amount"] + intra["sgst_amount"], intra["total_gst"], places=2)
        self.assertEqual(intra["igst_amount"], 0.0)
        self.assertTrue(intra["validated"])

        inter = gst_tool.calculate_gst_breakdown(
            4500.0, gst_rate=5.0, customer_state="Karnataka", store_state="Telangana", tax_mode="exclusive"
        )
        self.assertEqual(inter["cgst_amount"], 0.0)
        self.assertGreater(inter["igst_amount"], 0.0)
        self.assertEqual(inter["gross_total"], round(4500.0 + inter["igst_amount"], 2))
        self.assertTrue(inter["validated"])

        products = prod_tool.load_products()
        self.assertTrue(len(products) > 0)
        p = products[0]
        res = order_tool.save_order(
            customer_name="Ananya Rao",
            phone="9876543210",
            house_number="12-4",
            street="Jubilee Hills",
            city="Hyderabad",
            state="Telangana",
            pincode="500033",
            product_name=p["name"],
            size=p.get("sizes", ["M"])[0] if p.get("sizes") else "Free Size",
            quantity=1,
            payment_method="COD",
            customer_confirmed=True,
        )
        self.assertIsInstance(res, dict)
        self.assertIn("order_id", res, res)

        cust_orders = order_tool.get_customer_orders("9876543210")
        latest = next(o for o in cust_orders if o["order_id"] == res["order_id"])
        self.assertTrue(str(latest.get("invoice_number", "")).startswith("TATHVA-INV"))
        self.assertGreater(float(latest.get("taxable_value", 0)), 0)
        self.assertAlmostEqual(
            float(latest["taxable_value"]) + float(latest["total_gst"]),
            float(latest["total_price"]),
            places=1,
        )

        pdf_out = gst_tool.generate_order_invoice_pdf_bytes(latest)
        self.assertTrue(pdf_out["success"])
        self.assertTrue(pdf_out["pdf_bytes"].startswith(b"%PDF"))

        gst_rep = gst_tool.admin_generate_gst_report(self.owner_session)
        self.assertTrue(gst_rep["success"])
        self.assertTrue(gst_rep["summary"]["validation_passed"])
        self.assertIn("Taxable Value", gst_rep["gstr1_csv"])

        # Cancelling order converts it into a GST credit note row instead of active revenue
        cancel_res = order_tool.cancel_customer_order("9876543210", latest["order_id"], customer_confirmed=True)
        self.assertTrue(cancel_res.get("success"), cancel_res)
        gst_after_cancel = gst_tool.admin_generate_gst_report(self.owner_session)
        self.assertTrue(any(r["Order ID"] == latest["order_id"] for r in gst_after_cancel["credit_notes"]))

        # Permission check: catalogue_editor lacks gst_billing
        denied = gst_tool.admin_generate_gst_report(self.catalog_session)
        self.assertFalse(denied["success"])

    def test_fashion_trend_advisor_honest_empty_and_real_signals(self):
        empty_rep = trend_tool.admin_get_fashion_trend_report(
            self.owner_session,
            dealer_id="tathva_default",
            products_override=prod_tool.load_products(),
            orders_override=[],
            wishlist_override={},
        )
        self.assertTrue(empty_rep["success"])
        self.assertTrue(empty_rep["signals"]["insufficient_sales_history"])
        self.assertIn("Insufficient", empty_rep["insights_markdown"])

        sample_products = [
            {
                "id": "P_TREND_1",
                "name": "Wine Banarasi Silk Saree",
                "category": "Saree",
                "color": "Royal Wine",
                "fabric": {"fabric_name": "Katan Silk"},
                "price": 12500,
                "stock": 2,
                "low_stock_threshold": 3,
            },
            {
                "id": "P_TREND_2",
                "name": "Cotton Everyday Kurti",
                "category": "Kurti",
                "color": "Peacock Teal",
                "fabric": {"fabric_name": "Cotton"},
                "price": 1800,
                "stock": 15,
                "low_stock_threshold": 3,
            },
        ]
        sample_orders = [
            {
                "order_id": "ORD1",
                "dealer_id": "tathva_default",
                "product_name": "Wine Banarasi Silk Saree",
                "size": "Free Size",
                "quantity": 3,
                "total_price": 37500,
                "status": "Confirmed",
            },
            {
                "order_id": "ORD2",
                "dealer_id": "other_dealer",
                "product_name": "Cotton Everyday Kurti",
                "size": "M",
                "quantity": 10,
                "total_price": 18000,
                "status": "Confirmed",
            },
        ]
        sig = trend_tool.compute_sales_trend_signals(
            dealer_id="tathva_default",
            products_override=sample_products,
            orders_override=sample_orders,
            wishlist_override={"9876543210": {"Wine Banarasi Silk Saree": True}},
        )
        self.assertEqual(sig["total_active_orders"], 1)
        self.assertEqual(sig["top_categories"][0]["category"], "Saree")
        self.assertEqual(len(sig["restock_opportunities"]), 1)
        self.assertEqual(sig["restock_opportunities"][0]["product_id"], "P_TREND_1")

        pub = trend_tool.get_public_trending_products(
            limit=3,
            dealer_id="tathva_default",
            products_override=sample_products,
            orders_override=sample_orders,
            wishlist_override={"9876543210": {"Wine Banarasi Silk Saree": True}},
        )
        self.assertEqual(len(pub), 1)
        self.assertEqual(pub[0]["product"]["id"], "P_TREND_1")

    def test_whatsapp_conditional_integrity_consent_and_mocked_send(self):
        # Test unconfigured behavior honestly
        with patch.dict(os.environ, {"WHATSAPP_PHONE_NUMBER_ID": "", "WHATSAPP_ACCESS_TOKEN": ""}):
            st = wa_tool.get_whatsapp_config_status()
            self.assertFalse(st["configured"])
            res = wa_tool.send_whatsapp_text("9876543210", "Order shipped", category="transactional")
            self.assertFalse(res["success"])
            self.assertFalse(res["configured"])

        # Reject placeholder values
        with patch.dict(
            os.environ,
            {"WHATSAPP_PHONE_NUMBER_ID": "your_phone_number_id", "WHATSAPP_ACCESS_TOKEN": "your_placeholder_token_123456"},
        ):
            self.assertFalse(wa_tool.is_whatsapp_configured())

        # Promotional category must block without opt-in consent
        with patch.dict(
            os.environ,
            {"WHATSAPP_PHONE_NUMBER_ID": "123456789012", "WHATSAPP_ACCESS_TOKEN": "EAAValidMockTokenString987654321"},
        ):
            self.assertTrue(wa_tool.is_whatsapp_configured())
            ac_tool.set_customer_reminder_consent("9876543211", False)
            blk = wa_tool.send_whatsapp_text("9876543211", "Festive offer!", category="promotional")
            self.assertFalse(blk["success"])
            self.assertIn("consent", blk["error"].lower())

            # Granted consent + mocked Graph API 200 OK
            ac_tool.set_customer_reminder_consent("9876543211", True)
            with patch("tools.whatsapp_tool.requests.post", return_value=DummyResponse(200)) as mock_post:
                ok = wa_tool.admin_send_whatsapp_message(
                    self.owner_session, "9876543211", "Your cart awaits!", category="abandoned_cart"
                )
                self.assertTrue(ok["success"], ok)
                mock_post.assert_called_once()
                _, kwargs = mock_post.call_args
                self.assertEqual(kwargs["json"]["to"], "919876543211")


if __name__ == "__main__":
    unittest.main()

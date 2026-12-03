import os
import unittest
from pathlib import Path
from unittest.mock import patch

import tools.admin_tool as admin_tool
import tools.business_config as biz_cfg
import tools.gst_billing_tool as gst_tool
import tools.order_tool as order_tool
import tools.product_tool as prod_tool

BASE_DIR = Path(__file__).resolve().parent


class TestPhase2GSTBilling(unittest.TestCase):
    def setUp(self):
        self.tracked = [
            BASE_DIR / "data" / "products.json",
            BASE_DIR / "data" / "orders.json",
            BASE_DIR / "data" / "offers.json",
            BASE_DIR / "data" / "loyalty.json",
            BASE_DIR / "data" / "business_settings.json",
            BASE_DIR / "data" / "invoice_sequences.json",
            BASE_DIR / "data" / "tathva.db",
            BASE_DIR / "memory" / "admin_auth.json",
            BASE_DIR / "memory" / "audit_log.json",
        ]
        self.snapshots = {p: (p.read_bytes() if p.exists() else None) for p in self.tracked}
        self.orig_u = os.environ.pop("TATHVA_ADMIN_USERNAME", None)
        self.orig_p = os.environ.pop("TATHVA_ADMIN_PASSWORD", None)
        adm_f = BASE_DIR / "memory" / "admin_auth.json"
        if adm_f.exists():
            adm_f.unlink()
        admin_tool.setup_initial_admin("gst_admin", "StrongGst!123")
        self.adm_sess = admin_tool.authenticate_admin("gst_admin", "StrongGst!123")["session"]

    def tearDown(self):
        for p, raw in self.snapshots.items():
            if raw is None:
                if p.exists():
                    p.unlink()
            else:
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(raw)
        if self.orig_u is not None:
            os.environ["TATHVA_ADMIN_USERNAME"] = self.orig_u
        if self.orig_p is not None:
            os.environ["TATHVA_ADMIN_PASSWORD"] = self.orig_p

    def test_unregistered_vs_registered_gst_sequential_invoices_and_reports(self):
        # 1. Unregistered boutique must NOT fabricate GSTIN or charge GST
        biz_cfg.save_business_config({"gstin": "", "gst_registered": False, "store_state": "Telangana"})
        unreg_brk = gst_tool.calculate_gst_breakdown(1000, gst_rate=12.0, customer_state="Telangana", store_state="Telangana", gst_registered=False)
        self.assertEqual(unreg_brk["total_gst"], 0.0)
        self.assertEqual(unreg_brk["taxable_value"], 1000.0)

        with patch("tools.order_tool.send_order_to_sheet", return_value={"success": True, "message": "mocked"}):
            unreg_ord = order_tool.save_order(
                "Kavya", "9876533331", "10", "Road", "Hyderabad", "Telangana", "500034",
                "Designer Kurti", "M", 1, True, payment_method="COD",
            )
        self.assertEqual(unreg_ord["total_gst"], 0.0)
        unreg_pdf = gst_tool.generate_order_invoice_pdf_bytes(unreg_ord)
        self.assertTrue(unreg_pdf["success"])
        self.assertTrue(unreg_pdf["pdf_bytes"].startswith(b"%PDF"))

        # 2. Registered boutique with valid GSTIN + state code + sequential numbering
        biz_cfg.save_business_config(
            {
                "legal_business_name": "TATHVA Couture Pvt Ltd",
                "gst_registered": True,
                "gstin": "36ABCDE1234F1Z5",
                "store_state": "Telangana",
                "state_code": "36",
                "invoice_prefix": "TATHVA-INV",
                "gst_tax_mode": "inclusive",
            }
        )
        # Exempt classification -> 0 GST even when registered
        ex_brk = gst_tool.calculate_gst_breakdown(1000, gst_rate=12.0, customer_state="Telangana", store_state="Telangana", gst_registered=True, tax_classification="Exempt")
        self.assertEqual(ex_brk["total_gst"], 0.0)

        with patch("tools.order_tool.send_order_to_sheet", return_value={"success": True, "message": "mocked"}):
            ord_intra = order_tool.save_order(
                "Sita", "9876533332", "10", "Road", "Hyderabad", "Telangana", "500034",
                "Designer Kurti", "M", 1, True, payment_method="COD",
            )
            ord_inter = order_tool.save_order(
                "Rama", "9876533333", "20", "MG Road", "Bengaluru", "Karnataka", "560001",
                "Designer Kurti", "M", 1, True, payment_method="COD",
            )
        self.assertGreater(ord_intra["cgst_amount"], 0)
        self.assertGreater(ord_intra["sgst_amount"], 0)
        self.assertEqual(ord_intra["igst_amount"], 0.0)
        self.assertGreater(ord_inter["igst_amount"], 0)
        self.assertEqual(ord_inter["cgst_amount"], 0.0)

        # Sequential numbering check
        seq1 = int(ord_intra["invoice_number"].split("-")[-1])
        seq2 = int(ord_inter["invoice_number"].split("-")[-1])
        self.assertEqual(seq2, seq1 + 1)

        # Cancel ord_inter -> assigns sequential Credit Note & moves to credit_notes in report
        cancel_res = order_tool.cancel_customer_order("9876533333", ord_inter["order_id"], customer_confirmed=True)
        self.assertTrue(cancel_res["success"])
        self.assertTrue(cancel_res["order"].get("credit_note_number", "").startswith("TATHVA-INV-CN-"))
        cn_pdf = gst_tool.generate_order_invoice_pdf_bytes(cancel_res["order"])
        self.assertTrue(cn_pdf["success"])
        self.assertTrue(cn_pdf["pdf_bytes"].startswith(b"%PDF"))

        rep = gst_tool.admin_generate_gst_report(self.adm_sess)
        self.assertTrue(rep["success"])
        self.assertTrue(rep["summary"]["validation_passed"])
        self.assertGreaterEqual(len(rep["hsn_summary"]), 1)
        self.assertGreaterEqual(len(rep["monthly_summary"]), 1)
        self.assertGreaterEqual(len(rep["rate_summary"]), 1)
        self.assertTrue(any(r["Order ID"] == ord_inter["order_id"] for r in rep["credit_notes"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)

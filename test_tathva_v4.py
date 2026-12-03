import io
import json
import shutil
import unittest
from pathlib import Path
from PIL import Image

from tools.admin_tool import (
    admin_add_product,
    admin_list_orders,
    admin_set_verification,
    admin_update_order,
    authenticate_admin,
    has_admin_account,
    logout_admin,
    setup_initial_admin,
)
from tools.companion_tool import (
    NOT_VERIFIED,
    build_product_passport,
    compare_catalogue_products,
    coordinate_family_event,
    create_smart_gift_surprise,
    delete_family_member_profile,
    delete_style_evolution_profile,
    get_drape_guide,
    get_family_profiles,
    get_style_evolution_profile,
    get_unboxing_companion,
    parse_voice_customization_request,
    recommend_fresh_outfit_combinations,
    save_customization_lab_request,
    save_family_member_profile,
    save_post_delivery_feedback,
    save_style_evolution_profile,
)
from tools.order_tool import cancel_customer_order, get_customer_orders, save_order
from tools.product_tool import load_products, search_products
from tools.qr_tool import generate_qr_png_bytes
from tools.style_studio_tool import (
    WARDROBE_IMG_DIR,
    add_wardrobe_item,
    delete_fit_profile,
    get_fit_profile,
    save_fit_profile,
)
from tools.voice_agent import execute_pending_confirmation, run_assistant_turn

BASE_DIR = Path(__file__).resolve().parent


def _make_png(rgb=(109, 23, 72)):
    buf = io.BytesIO()
    Image.new("RGB", (120, 120), rgb).save(buf, format="PNG")
    return buf.getvalue()


class TestTathvaV4(unittest.TestCase):
    def setUp(self):
        self.files_to_restore = {}
        for rel in (
            "data/products.json",
            "data/orders.json",
            "data/cart.json",
            "memory/customer_memory.json",
            "memory/admin_auth.json",
        ):
            p = BASE_DIR / rel
            self.files_to_restore[p] = p.read_text(encoding="utf-8") if p.exists() else None
        self.cust_a = "9876500001"
        self.cust_b = "9876500002"

    def tearDown(self):
        for p, orig in self.files_to_restore.items():
            if orig is None:
                if p.exists():
                    p.unlink()
            else:
                p.write_text(orig, encoding="utf-8")
        for c in (self.cust_a, self.cust_b):
            d = WARDROBE_IMG_DIR / c
            if d.exists():
                shutil.rmtree(d, ignore_errors=True)

    def test_multilingual_search(self):
        self.assertEqual([p["name"] for p in search_products("Naaku green kurtis chupinchu.")], ["Designer Kurti"])
        self.assertEqual([p["name"] for p in search_products("Mujhe 3500 ke neeche pink anarkali dikhao")], ["Anarkali Dress"])
        self.assertEqual([p["name"] for p in search_products("Silk sarees under 5000")], ["Designer Silk Saree"])

    def test_qr_and_product_passport_verified_only(self):
        qr_bytes = generate_qr_png_bytes("TATHVA PASSPORT|ID:T001")
        im = Image.open(io.BytesIO(qr_bytes))
        self.assertEqual(im.format, "PNG")

        pp_unverified = build_product_passport("Anarkali Dress")
        self.assertTrue(pp_unverified["success"])
        self.assertEqual(pp_unverified["passport"]["origin"], NOT_VERIFIED)
        self.assertEqual(pp_unverified["passport"]["verified_fabric"], NOT_VERIFIED)

    def test_admin_auth_orders_upi_cod_and_passport_verification(self):
        # Unauthorized checks
        self.assertFalse(admin_add_product(None, {"name": "X"})["success"])
        self.assertFalse(admin_list_orders({"role": "customer", "authenticated": True})["success"])

        # Setup admin if none exists in test sandbox
        adm_file = BASE_DIR / "memory" / "admin_auth.json"
        if adm_file.exists():
            adm_file.unlink()
        if not has_admin_account():
            self.assertTrue(setup_initial_admin("tathva_admin_test", "StrongPass123!")["success"])
            auth = authenticate_admin("tathva_admin_test", "StrongPass123!")
            self.assertTrue(auth["success"])
            session = auth["session"]

            # Verify T001 origin & fabric via admin
            v_res = admin_set_verification(
                session,
                "T001",
                True,
                {"fabric": True, "origin_authenticity": True, "care": False, "design": False},
                origin="Kanchipuram, Tamil Nadu",
                authenticity_note="Seller-verified festive silk batch",
            )
            self.assertTrue(v_res["success"])
            pp = build_product_passport("T001")
            self.assertEqual(pp["passport"]["origin"], "Kanchipuram, Tamil Nadu")
            self.assertEqual(pp["passport"]["verified_care"], NOT_VERIFIED)

            # Place UPI order -> Pending Manual Verification
            bad_upi = save_order("Lakshmi", self.cust_a, "10", "Main Rd", "Hyderabad", "Telangana", "500034", "Designer Kurti", "M", 1, True, payment_method="UPI", upi_transaction_ref="12")
            self.assertIn("error", bad_upi)

            upi_order = save_order("Lakshmi", self.cust_a, "10", "Main Rd", "Hyderabad", "Telangana", "500034", "Designer Kurti", "M", 1, True, payment_method="UPI", upi_transaction_ref="UTR1234567890")
            self.assertEqual(upi_order["payment_status"], "Pending Manual Verification")
            self.assertEqual(upi_order["status"], "Awaiting Payment Verification")

            # Admin verifies UPI payment and dispatches
            upd = admin_update_order(session, upi_order["order_id"], status="Confirmed", payment_status="Verified Paid (UPI)", dispatch_status="Dispatched")
            self.assertTrue(upd["success"])

            # Customer B cannot see Customer A's orders
            self.assertEqual(get_customer_orders(self.cust_b), [])
            self.assertEqual(len(get_customer_orders(self.cust_a)), 1)

            logout_admin(session)
            self.assertFalse(admin_list_orders(session)["success"])

    def test_order_confirmation_and_cancellation_gate(self):
        unconf = save_order("Test", self.cust_a, "1", "Rd", "City", "State", "500001", "Designer Kurti", "M", 1, False)
        self.assertIn("error", unconf)

        cod_ord = save_order("Test", self.cust_a, "1", "Rd", "City", "State", "500001", "Designer Kurti", "M", 1, True, payment_method="COD")
        self.assertEqual(cod_ord["payment_method"], "COD")
        self.assertEqual(cod_ord["status"], "Confirmed")

        no_cancel = cancel_customer_order(self.cust_a, cod_ord["order_id"], customer_confirmed=False)
        self.assertFalse(no_cancel["success"])
        wrong_cust = cancel_customer_order(self.cust_b, cod_ord["order_id"], customer_confirmed=True)
        self.assertFalse(wrong_cust["success"])
        ok_cancel = cancel_customer_order(self.cust_a, cod_ord["order_id"], customer_confirmed=True)
        self.assertTrue(ok_cancel["success"])

    def test_companion_modules_and_isolation(self):
        # Outfit Repeat Intelligence
        add_wardrobe_item(self.cust_a, _make_png(), "kurti.png", "Kurti", "Pink", consent_given=True)
        rep1 = recommend_fresh_outfit_combinations(self.cust_a)
        self.assertTrue(rep1["success"] and len(rep1["recommended_products"]) > 0)

        # Designer Customization Lab
        parsed = parse_voice_customization_request("Royal wine silk blouse with boat neck and maggam work under 4000")
        self.assertTrue(parsed["success"])
        saved_c = save_customization_lab_request(self.cust_a, parsed["spec"])
        self.assertTrue(saved_c["success"])
        self.assertIn("NOT accepted", saved_c["acceptance_notice"])

        # Saree Drape Coach (EN + TE)
        drape_te = get_drape_guide("Classic Nivi Drape", language="తెలుగు (Telugu)")
        self.assertTrue(drape_te["success"] and len(drape_te["steps"]) >= 4)

        # Family Coordinator + isolation
        self.assertFalse(save_family_member_profile(self.cust_a, "Amma", "Mother", "Royal Blue", consent_given=False)["success"])
        fam = save_family_member_profile(self.cust_a, "Amma", "Mother", "Royal Blue", consent_given=True)
        self.assertTrue(fam["success"])
        self.assertEqual(get_family_profiles(self.cust_b), [])
        coord = coordinate_family_event(self.cust_a, "Wedding")
        self.assertTrue(coord["success"])
        self.assertTrue(delete_family_member_profile(self.cust_a, fam["member"]["member_id"], confirmed=True)["success"])

        # Smart Gift Surprise & Smart Decision Assistant
        gift = create_smart_gift_surprise(recipient="Sister", occasion="Birthday", budget=2000, gift_wrap="Antique Gold Keepsake Box")
        self.assertTrue(gift["success"])
        self.assertEqual([p["name"] for p in gift["eligible_products"]], ["Designer Kurti"])

        comp = compare_catalogue_products(["Designer Silk Saree", "Anarkali Dress"])
        self.assertTrue(comp["success"] and len(comp["rows"]) == 2)

        # Unboxing & Care + Style Evolution + Isolation
        ord_res = save_order("Test", self.cust_a, "1", "Rd", "City", "State", "500001", "Anarkali Dress", "M", 1, True)
        unbox = get_unboxing_companion(self.cust_a, order_id=ord_res["order_id"])
        self.assertTrue(unbox["success"])
        self.assertFalse(unbox["care_guide"]["fabric_found"])  # must not guess Anarkali Dress fabric
        fb = save_post_delivery_feedback(self.cust_a, ord_res["order_id"], 5, "True to Size", "Loved it")
        self.assertTrue(fb["success"])
        self.assertFalse(save_post_delivery_feedback(self.cust_b, ord_res["order_id"], 5, "True to Size")["success"])

        evo = save_style_evolution_profile(self.cust_a, preferred_colours="Pink, Wine", budget_min=1000, budget_max=5000)
        self.assertTrue(evo["success"])
        self.assertEqual(get_style_evolution_profile(self.cust_b)["preferences"], {})
        self.assertTrue(delete_style_evolution_profile(self.cust_a, confirmed=True)["success"])

        # Fit Profile isolation
        save_fit_profile(self.cust_a, preferred_size="M", bust_in=36)
        self.assertEqual(get_fit_profile(self.cust_b), {})
        self.assertTrue(delete_fit_profile(self.cust_a, confirmed=True)["success"])

    def test_voice_agent_hinglish_and_confirmation_gate(self):
        res_h = run_assistant_turn([], "Mujhe 2000 ke neeche kurti dikhao", customer_id=self.cust_a)
        self.assertTrue(res_h["success"])
        self.assertTrue(any(p["name"] == "Designer Kurti" for p in res_h["products"]))

        ord_res = save_order("Test", self.cust_a, "1", "Rd", "City", "State", "500001", "Designer Kurti", "M", 1, True)
        res_cancel = run_assistant_turn([], f"Please cancel my order {ord_res['order_id']}", customer_id=self.cust_a)
        self.assertIsNotNone(res_cancel["pending_action"])
        self.assertEqual(res_cancel["pending_action"]["type"], "cancel_order")
        # Order is still Confirmed until confirmed!
        self.assertEqual(get_customer_orders(self.cust_a)[0]["status"], "Confirmed")
        exec_c = execute_pending_confirmation(res_cancel["pending_action"])
        self.assertTrue(exec_c["success"])
        self.assertEqual(get_customer_orders(self.cust_a)[0]["status"], "Cancelled")


if __name__ == "__main__":
    unittest.main(verbosity=2)

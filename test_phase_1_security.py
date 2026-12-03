import os
import threading
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import tools.admin_tool as admin_tool
import tools.cart_tool as cart_tool
import tools.commercial_tool as commercial_tool
import tools.customer_auth as cust_auth
import tools.customer_memory as cust_mem
import tools.db_store as db_store
import tools.favourites_tool as fav_tool
import tools.inventory_tool as inv_tool
import tools.offers_tool as offers_tool
import tools.order_tool as order_tool
import tools.product_tool as prod_tool
import tools.voice_agent as voice_agent
import tools.wishlist_tool as wish_tool

BASE_DIR = Path(__file__).resolve().parent


class _FakeMsg:
    def __init__(self, content="", tool_calls=None):
        self.content = content
        self.tool_calls = tool_calls or []

    def model_dump(self, exclude_none=True):
        out = {"role": "assistant", "content": self.content}
        if self.tool_calls:
            out["tool_calls"] = [
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {"name": tc.function.name, "arguments": tc.function.arguments},
                }
                for tc in self.tool_calls
            ]
        return out


class _FakeTC:
    def __init__(self, tid, name, arguments):
        self.id = tid
        self.function = type("Fn", (), {"name": name, "arguments": arguments})()


class _FakeClient:
    def __init__(self, responses):
        self._responses = list(responses)
        self.chat = type("Chat", (), {"completions": self})()

    def create(self, **kwargs):
        msg = self._responses.pop(0)
        return type("Resp", (), {"choices": [type("Choice", (), {"message": msg})()]})()


class TestPhase1SecurityAndIntegrity(unittest.TestCase):
    def setUp(self):
        self.tracked = [
            BASE_DIR / "data" / "products.json",
            BASE_DIR / "data" / "orders.json",
            BASE_DIR / "data" / "offers.json",
            BASE_DIR / "data" / "cart.json",
            BASE_DIR / "data" / "wishlist.json",
            BASE_DIR / "data" / "favourites.json",
            BASE_DIR / "data" / "loyalty.json",
            BASE_DIR / "data" / "stock_movements.json",
            BASE_DIR / "data" / "tathva.db",
            BASE_DIR / "memory" / "admin_auth.json",
            BASE_DIR / "memory" / "owner_auth.json",
            BASE_DIR / "memory" / "customer_auth.json",
            BASE_DIR / "memory" / "customer_memory.json",
            BASE_DIR / "memory" / "audit_log.json",
        ]
        self.snapshots = {p: (p.read_bytes() if p.exists() else None) for p in self.tracked}
        self.orig_env = {
            k: os.environ.pop(k, None)
            for k in (
                "TATHVA_ADMIN_USERNAME",
                "TATHVA_ADMIN_PASSWORD",
                "TATHVA_OWNER_USERNAME",
                "TATHVA_OWNER_PASSWORD",
                "TATHVA_DEV_AUTH_MODE",
                "WHATSAPP_PHONE_NUMBER_ID",
                "WHATSAPP_ACCESS_TOKEN",
                "TATHVA_OTP_WEBHOOK_URL",
                "GROQ_API_KEY",
            )
        }
        for auth_f in (
            BASE_DIR / "memory" / "admin_auth.json",
            BASE_DIR / "memory" / "owner_auth.json",
            BASE_DIR / "memory" / "customer_auth.json",
        ):
            if auth_f.exists():
                auth_f.unlink()

        admin_tool.setup_initial_admin("p1_admin", "StrongAdmin!123")
        self.adm_sess = admin_tool.authenticate_admin("p1_admin", "StrongAdmin!123")["session"]
        commercial_tool.setup_initial_owner("p1_owner", "StrongOwner!123")
        self.own_sess = commercial_tool.authenticate_owner("p1_owner", "StrongOwner!123")["session"]
        self.cust_a = "9876511111"
        self.cust_b = "9876522222"

    def tearDown(self):
        for p, raw in self.snapshots.items():
            if raw is None:
                if p.exists():
                    p.unlink()
            else:
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(raw)
        for k, v in self.orig_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def test_customer_auth_fail_closed_otp_expiry_attempts_ratelimit_pin_and_sessions(self):
        # 1. Fail closed when no OTP provider and TATHVA_DEV_AUTH_MODE is not enabled
        blocked = cust_auth.request_customer_otp(self.cust_a)
        self.assertFalse(blocked["success"])
        self.assertFalse(blocked.get("provider_configured", True))

        # 2. Explicit dev mode issues OTP, enforces expiry, attempt limit, and rate limiting
        os.environ["TATHVA_DEV_AUTH_MODE"] = "1"
        t0 = datetime(2026, 12, 3, 10, 0, 0)
        issued = cust_auth.request_customer_otp(self.cust_a, now_override=t0)
        self.assertTrue(issued["success"])
        self.assertTrue(issued["dev_mode"])
        otp = issued["dev_otp_preview"]

        # Cooldown rate limit blocks immediate resend
        too_soon = cust_auth.request_customer_otp(self.cust_a, now_override=t0 + timedelta(seconds=10))
        self.assertFalse(too_soon["success"])

        # Expired OTP rejected
        expired = cust_auth.verify_customer_otp(self.cust_a, otp, now_override=t0 + timedelta(minutes=6))
        self.assertFalse(expired["success"])
        self.assertIn("expired", expired["error"].lower())

        # Re-issue after cooldown & test max attempts lockout
        issued2 = cust_auth.request_customer_otp(self.cust_a, now_override=t0 + timedelta(minutes=7))
        self.assertTrue(issued2["success"])
        otp2 = issued2["dev_otp_preview"]
        wrong_otp = "000000" if otp2 != "000000" else "999999"
        for idx in range(cust_auth.OTP_MAX_ATTEMPTS):
            res = cust_auth.verify_customer_otp(self.cust_a, wrong_otp, now_override=t0 + timedelta(minutes=7, seconds=idx + 1))
            self.assertFalse(res["success"])
        locked = cust_auth.request_customer_otp(self.cust_a, now_override=t0 + timedelta(minutes=8))
        self.assertFalse(locked["success"])
        self.assertIn("locked", locked["error"].lower())

        # After lockout expires, valid OTP succeeds once and cannot be replayed
        t_unlock = t0 + timedelta(minutes=25)
        issued3 = cust_auth.request_customer_otp(self.cust_a, now_override=t_unlock)
        self.assertTrue(issued3["success"])
        ok_auth = cust_auth.verify_customer_otp(self.cust_a, issued3["dev_otp_preview"], now_override=t_unlock + timedelta(seconds=5))
        self.assertTrue(ok_auth["success"])
        c_sess = ok_auth["session"]
        self.assertTrue(cust_auth.verify_customer_session(c_sess, expected_customer_id=self.cust_a))
        self.assertFalse(cust_auth.verify_customer_session(c_sess, expected_customer_id=self.cust_b))

        # Replay fails
        replay = cust_auth.verify_customer_otp(self.cust_a, issued3["dev_otp_preview"], now_override=t_unlock + timedelta(seconds=10))
        self.assertFalse(replay["success"])

        # PIN cannot be set without authenticated session for that customer
        self.assertFalse(cust_auth.set_customer_pin(self.cust_b, "4826", auth_session=c_sess)["success"])
        self.assertFalse(cust_auth.set_customer_pin(self.cust_a, "1111", auth_session=c_sess)["success"])  # weak repeated
        self.assertTrue(cust_auth.set_customer_pin(self.cust_a, "4826", auth_session=c_sess)["success"])

        # Logout invalidates session
        cust_auth.logout_customer(c_sess)
        self.assertFalse(cust_auth.verify_customer_session(c_sess))

        # Sign in with PIN
        pin_auth = cust_auth.authenticate_customer_pin(self.cust_a, "4826")
        self.assertTrue(pin_auth["success"])
        self.assertTrue(cust_auth.verify_customer_session(pin_auth["session"], expected_customer_id=self.cust_a))

    def test_admin_and_owner_session_expiry_and_forged_tokens(self):
        self.assertTrue(admin_tool.verify_admin_session(self.adm_sess))
        self.assertTrue(commercial_tool.verify_owner_session(self.own_sess))
        self.assertIn("expires_at", self.own_sess)

        # Cross-scope and forged tokens must fail
        self.assertFalse(admin_tool.verify_admin_session(self.own_sess))
        self.assertFalse(commercial_tool.verify_owner_session(self.adm_sess))
        self.assertFalse(admin_tool.verify_admin_session({"authenticated": True, "role": "admin", "token": "forged"}))

        # Expire owner & admin tokens directly in SQLite and verify fail-closed
        with db_store._get_sqlite_conn() as conn:
            past = (datetime.now() - timedelta(minutes=1)).isoformat()
            conn.execute("UPDATE auth_sessions SET expires_at = ?", (past,))
        self.assertFalse(admin_tool.verify_admin_session(self.adm_sess))
        self.assertFalse(commercial_tool.verify_owner_session(self.own_sess))

    def test_admin_cancel_idempotency_stock_coupon_and_sqlite_sync(self):
        cpn = offers_tool.admin_save_coupon(
            self.adm_sess,
            {"code": "P1TEST10", "title": "10% Off", "discount_type": "percentage", "discount_value": 10},
        )
        self.assertTrue(cpn["success"])

        before_stock = next(p["stock"] for p in prod_tool.load_products() if p["id"] == "T003")
        with patch("tools.order_tool.send_order_to_sheet", return_value={"success": True, "message": "mocked"}):
            ord_res = order_tool.save_order(
                "Asha", self.cust_a, "10", "Road", "Hyderabad", "Telangana", "500034",
                "Designer Kurti", "M", 2, True, payment_method="COD", coupon_code="P1TEST10",
            )
        self.assertIn("order_id", ord_res)
        oid = ord_res["order_id"]

        mid_stock = next(p["stock"] for p in prod_tool.load_products() if p["id"] == "T003")
        self.assertEqual(mid_stock, before_stock - 2)
        usage_mid = next(c["usage_count"] for c in offers_tool.admin_list_coupons(self.adm_sess)["coupons"] if c["code"] == "P1TEST10")
        self.assertEqual(usage_mid, 1)

        # Verify SQLite automatically synced product stock and order without manual migrate_json_to_db
        with db_store._get_sqlite_conn() as conn:
            db_ord = conn.execute("SELECT status FROM orders WHERE order_id = ?", (oid,)).fetchone()
            db_prod = conn.execute("SELECT stock FROM products WHERE id = 'T003'").fetchone()
            self.assertIsNotNone(db_ord)
            self.assertEqual(db_prod["stock"], mid_stock)

        # Admin cancels order -> restores stock & coupon usage ONCE
        c1 = admin_tool.admin_update_order(self.adm_sess, oid, status="Cancelled", dispatch_note="Out of batch")
        self.assertTrue(c1["success"])
        self.assertTrue(c1["order"]["stock_restored"])
        self.assertTrue(c1["order"]["coupon_reverted"])

        after_stock = next(p["stock"] for p in prod_tool.load_products() if p["id"] == "T003")
        self.assertEqual(after_stock, before_stock)
        usage_after = next(c["usage_count"] for c in offers_tool.admin_list_coupons(self.adm_sess)["coupons"] if c["code"] == "P1TEST10")
        self.assertEqual(usage_after, 0)

        # Duplicate admin cancel and customer cancel must NOT double restore stock or coupon
        c2 = admin_tool.admin_update_order(self.adm_sess, oid, status="Cancelled", dispatch_note="Retry")
        self.assertTrue(c2["success"])
        c3 = order_tool.cancel_customer_order(self.cust_a, oid, customer_confirmed=True)
        self.assertFalse(c3["success"])
        self.assertEqual(next(p["stock"] for p in prod_tool.load_products() if p["id"] == "T003"), before_stock)

        # Reopening cancelled order must be blocked
        reopen = admin_tool.admin_update_order(self.adm_sess, oid, status="Confirmed")
        self.assertFalse(reopen["success"])

    def test_voice_agent_mobile_validation_and_coupon_checkout(self):
        os.environ["GROQ_API_KEY"] = "gsk_test_dummy"
        cpn = offers_tool.admin_save_coupon(
            self.adm_sess,
            {"code": "VOICE15", "title": "15% Voice", "discount_type": "percentage", "discount_value": 15},
        )
        self.assertTrue(cpn["success"])

        # Invalid mobile on remove_from_cart/wishlist/favourites must fail safely
        fake_bad = _FakeClient(
            [
                _FakeMsg(
                    tool_calls=[
                        _FakeTC("tc1", "remove_from_cart", '{"customer_id": "bad", "product_name": "Designer Kurti", "size": "M"}'),
                        _FakeTC("tc2", "remove_from_wishlist", '{"customer_id": "", "product_name": "Designer Kurti"}'),
                        _FakeTC("tc3", "remove_from_favourites", '{"customer_id": "12345", "product_name": "Designer Kurti"}'),
                    ]
                ),
                _FakeMsg(content="Please sign in first."),
            ]
        )
        with patch("tools.voice_agent._get_groq_client", return_value=fake_bad):
            res = voice_agent.run_assistant_turn([], "Remove items", customer_id="")
            tool_msgs = [m["content"] for m in res["history"] if m.get("role") == "tool"]
            self.assertEqual(len(tool_msgs), 3)
            for tm in tool_msgs:
                self.assertIn("valid 10-digit", tm)

        # Valid customer prepare_order with coupon_code -> requires confirmation & applies coupon
        fake_order = _FakeClient(
            [
                _FakeMsg(
                    tool_calls=[
                        _FakeTC(
                            "tc_ord",
                            "prepare_order",
                            f'{{"customer_name":"Meera","phone":"{self.cust_a}","house_number":"12","street":"MG Road","city":"Hyderabad","state":"Telangana","pincode":"500034","product_name":"Designer Kurti","size":"M","quantity":1,"coupon_code":"VOICE15"}}',
                        )
                    ]
                ),
                _FakeMsg(content="Please confirm your order."),
            ]
        )
        with patch("tools.voice_agent._get_groq_client", return_value=fake_order):
            prep = voice_agent.run_assistant_turn([], "Order Designer Kurti with VOICE15", customer_id=self.cust_a)
            self.assertIsNotNone(prep["pending_action"])
            self.assertEqual(prep["pending_action"]["payload"]["coupon_code"], "VOICE15")
            self.assertIn("VOICE15", prep["pending_action"]["summary"])

        with patch("tools.order_tool.send_order_to_sheet", return_value={"success": True, "message": "mocked"}):
            placed = voice_agent.execute_pending_confirmation(prep["pending_action"])
            self.assertTrue(placed["success"])
            self.assertEqual(placed["order"]["applied_coupon_code"], "VOICE15")
            self.assertGreater(placed["order"]["discount_amount"], 0)

    def test_atomic_concurrent_writes_and_dealer_isolation(self):
        # Concurrent wishlist + favourites + cart writes should never corrupt JSON
        errors = []

        def worker(i):
            try:
                cid = f"98765430{i:02d}"
                wish_tool.add_to_wishlist(cid, "Designer Kurti")
                fav_tool.add_to_favourites(cid, "Designer Kurti")
                cart_tool.add_to_cart(cid, "Designer Kurti", "M", 1)
            except Exception as exc:
                errors.append(exc)

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(errors, [])

        # Multi-dealer isolation for cart, wishlist, favourites, memory, products
        cart_tool.add_to_cart(self.cust_a, "Designer Kurti", "M", 1, dealer_id="tathva_default")
        self.assertEqual(len(cart_tool.view_cart(self.cust_a, dealer_id="dealer_b")["items"]), 0)

        wish_tool.add_to_wishlist(self.cust_a, "Designer Kurti", dealer_id="tathva_default")
        self.assertEqual(len(wish_tool.view_wishlist(self.cust_a, dealer_id="dealer_b")["items"]), 0)

        fav_tool.add_to_favourites(self.cust_a, "Designer Kurti", dealer_id="tathva_default")
        self.assertEqual(len(fav_tool.view_favourites(self.cust_a, dealer_id="dealer_b")["items"]), 0)

        cust_mem.save_customer_preference(self.cust_a, "preferred_colour", "Pink", dealer_id="tathva_default")
        self.assertEqual(cust_mem.get_customer_memory(self.cust_a, dealer_id="dealer_b"), {})


if __name__ == "__main__":
    unittest.main(verbosity=2)

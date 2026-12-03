import json
import os
import re
import types
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import tools.customer_auth as cust_auth

BASE_DIR = Path(__file__).resolve().parent


class TestControlledDemoOTP(unittest.TestCase):
    def setUp(self):
        self.tracked = [
            BASE_DIR / "memory" / "customer_auth.json",
            BASE_DIR / "memory" / "audit_log.json",
            BASE_DIR / "data" / "tathva.db",
        ]
        self.snapshots = {p: (p.read_bytes() if p.exists() else None) for p in self.tracked}
        self.env_keys = (
            "MSG91_AUTH_KEY",
            "MSG91_OTP_TEMPLATE_ID",
            "MSG91_OTP_EXPIRY_MINUTES",
            "TATHVA_DEV_AUTH_MODE",
            "TATHVA_DEMO_OTP_MODE",
            "TATHVA_DEMO_ACCESS_CODE",
            "WHATSAPP_PHONE_NUMBER_ID",
            "WHATSAPP_ACCESS_TOKEN",
            "TATHVA_OTP_WEBHOOK_URL",
        )
        self.orig_env = {k: os.environ.pop(k, None) for k in self.env_keys}
        auth_f = BASE_DIR / "memory" / "customer_auth.json"
        if auth_f.exists():
            auth_f.unlink()

        self.phone = "9876543210"
        self.phone_e164 = "+919876543210"
        self.mentor_code = "MENTOR-REVIEW-2026"

    def tearDown(self):
        for p, raw in self.snapshots.items():
            if raw is None:
                if p.exists():
                    p.unlink()
            else:
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(raw)
        for k, val in self.orig_env.items():
            if val is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = val

    def test_demo_mode_disabled_by_default_and_requires_real_mentor_code(self):
        self.assertFalse(cust_auth.is_demo_otp_mode_enabled())
        self.assertFalse(cust_auth.get_otp_provider_status()["demo_otp_enabled"])

        blocked = cust_auth.request_demo_customer_otp(self.phone, self.mentor_code)
        self.assertFalse(blocked["success"])
        self.assertNotIn("demo_otp_preview", blocked)

        # Even if TATHVA_DEMO_OTP_MODE=1, missing or placeholder mentor code keeps demo mode disabled
        os.environ["TATHVA_DEMO_OTP_MODE"] = "1"
        self.assertFalse(cust_auth.is_demo_otp_mode_enabled())

        os.environ["TATHVA_DEMO_ACCESS_CODE"] = "your_demo_code_here"
        self.assertFalse(cust_auth.is_demo_otp_mode_enabled())

        # Valid mentor code enables controlled demo mode, but public/wrong codes remain blocked
        os.environ["TATHVA_DEMO_ACCESS_CODE"] = self.mentor_code
        self.assertTrue(cust_auth.is_demo_otp_mode_enabled())

        wrong_code = cust_auth.request_demo_customer_otp(self.phone, "WRONG-CODE")
        self.assertFalse(wrong_code["success"])
        self.assertNotIn("demo_otp_preview", wrong_code)

        # Normal public request_customer_otp fails closed when MSG91 is unconfigured
        public_req = cust_auth.request_customer_otp(self.phone)
        self.assertFalse(public_req["success"])
        self.assertNotIn("dev_otp_preview", public_req)
        self.assertNotIn("demo_otp_preview", public_req)

    def test_demo_otp_generates_local_6_digit_otp_without_calling_msg91_and_supports_st_secrets(self):
        fake_st = types.SimpleNamespace(
            secrets={
                "TATHVA_DEMO_OTP_MODE": "1",
                "TATHVA_DEMO_ACCESS_CODE": self.mentor_code,
            }
        )
        # Also populate real MSG91 env vars to ensure demo mode never touches MSG91
        os.environ["MSG91_AUTH_KEY"] = "msg91_live_secret_key_99887766"
        os.environ["MSG91_OTP_TEMPLATE_ID"] = "65ab12cd34ef567890"

        with patch.dict("sys.modules", {"streamlit": fake_st}):
            with patch("tools.customer_auth.requests.post") as mock_post, patch(
                "tools.customer_auth.requests.get"
            ) as mock_get:
                res = cust_auth.request_demo_customer_otp(self.phone_e164, self.mentor_code)

                self.assertTrue(res["success"])
                self.assertTrue(res["demo_mode"])
                self.assertEqual(res["channel"], "demo_otp")
                self.assertEqual(res["phone_e164"], self.phone_e164)
                otp_code = res.get("demo_otp_preview", "")
                self.assertRegex(otp_code, r"^\d{6}$")

                # No external MSG91 HTTP calls made
                mock_post.assert_not_called()
                mock_get.assert_not_called()

                # Standard MSG91 channel remains completely separate
                msg91_status = cust_auth.get_otp_provider_status()
                self.assertEqual(msg91_status["channel"], "msg91_sms")
                self.assertTrue(msg91_status["demo_otp_enabled"])

                # Audit log & auth store never persist plaintext OTP or mentor code
                audit_raw = (BASE_DIR / "memory" / "audit_log.json").read_text(encoding="utf-8")
                store_raw = (BASE_DIR / "memory" / "customer_auth.json").read_text(encoding="utf-8")
                self.assertNotIn(otp_code, audit_raw)
                self.assertNotIn(self.mentor_code, audit_raw)
                self.assertNotIn(otp_code, store_raw)
                self.assertNotIn(self.mentor_code, store_raw)

                # Verify demo OTP -> creates session -> PIN creation & PIN login still work
                verify_res = cust_auth.verify_customer_otp(self.phone, otp_code)
                mock_post.assert_not_called()
                mock_get.assert_not_called()
                self.assertTrue(verify_res["success"])
                self.assertEqual(verify_res["auth_method"], "demo_otp")
                sess = verify_res["session"]
                self.assertEqual(sess["customer_id"], self.phone)
                self.assertEqual(sess["auth_method"], "demo_otp")
                self.assertTrue(cust_auth.verify_customer_session(sess))

                # Single-use OTP cannot be replayed
                replay = cust_auth.verify_customer_otp(self.phone, otp_code)
                self.assertFalse(replay["success"])

                pin_res = cust_auth.set_customer_pin(self.phone, "2589", auth_session=sess)
                self.assertTrue(pin_res["success"])
                login_res = cust_auth.authenticate_customer_pin(self.phone, "2589")
                self.assertTrue(login_res["success"])

    def test_demo_otp_enforces_cooldown_resend_limits_hourly_cap_expiry_and_lockout(self):
        os.environ["TATHVA_DEMO_OTP_MODE"] = "1"
        os.environ["TATHVA_DEMO_ACCESS_CODE"] = self.mentor_code
        t0 = datetime(2026, 6, 1, 10, 0, 0)

        with patch("tools.customer_auth.requests.post") as mock_post, patch(
            "tools.customer_auth.requests.get"
        ) as mock_get:
            r1 = cust_auth.request_demo_customer_otp(self.phone, self.mentor_code, now_override=t0)
            self.assertTrue(r1["success"])
            otp1 = r1["demo_otp_preview"]

            # Cooldown check (< 30s)
            too_soon = cust_auth.resend_demo_customer_otp(
                self.phone, self.mentor_code, now_override=t0 + timedelta(seconds=10)
            )
            self.assertFalse(too_soon["success"])
            self.assertIn("wait", too_soon["error"].lower())

            # Resend #1 & #2 succeed after cooldown, max resend #3 blocked
            r2 = cust_auth.resend_demo_customer_otp(
                self.phone, self.mentor_code, now_override=t0 + timedelta(seconds=35)
            )
            self.assertTrue(r2["success"])
            self.assertRegex(r2["demo_otp_preview"], r"^\d{6}$")

            r3 = cust_auth.resend_demo_customer_otp(
                self.phone, self.mentor_code, now_override=t0 + timedelta(seconds=70)
            )
            self.assertTrue(r3["success"])
            otp3 = r3["demo_otp_preview"]

            r4_blocked = cust_auth.resend_demo_customer_otp(
                self.phone, self.mentor_code, now_override=t0 + timedelta(seconds=105)
            )
            self.assertFalse(r4_blocked["success"])
            self.assertIn("maximum otp resend limit", r4_blocked["error"].lower())

            # Old OTP is invalidated once resent
            old_try = cust_auth.verify_customer_otp(
                self.phone, otp1, now_override=t0 + timedelta(seconds=80)
            )
            if otp1 != otp3:
                self.assertFalse(old_try["success"])

            # Expiry (> 300s from last issued t0+70s)
            expired_try = cust_auth.verify_customer_otp(
                self.phone, otp3, now_override=t0 + timedelta(seconds=400)
            )
            self.assertFalse(expired_try["success"])
            self.assertIn("expired", expired_try["error"].lower())

            # Hourly cap (3 requests already used in first 70s -> 2 more allowed, 6th blocked)
            r5 = cust_auth.request_demo_customer_otp(
                self.phone, self.mentor_code, now_override=t0 + timedelta(minutes=8)
            )
            self.assertTrue(r5["success"])
            r6 = cust_auth.request_demo_customer_otp(
                self.phone, self.mentor_code, now_override=t0 + timedelta(minutes=10)
            )
            self.assertTrue(r6["success"])
            r7_hourly = cust_auth.request_demo_customer_otp(
                self.phone, self.mentor_code, now_override=t0 + timedelta(minutes=12)
            )
            self.assertFalse(r7_hourly["success"])
            self.assertIn("rate limit", r7_hourly["error"].lower())

            # 5 wrong attempts trigger 15-minute lockout
            valid_latest = r6["demo_otp_preview"]
            wrong_otp = "000000" if valid_latest != "000000" else "999999"
            verify_t = t0 + timedelta(minutes=11)
            for _ in range(4):
                fail = cust_auth.verify_customer_otp(self.phone, wrong_otp, now_override=verify_t)
                self.assertFalse(fail["success"])
                self.assertIn("remaining", fail["error"].lower())

            fifth = cust_auth.verify_customer_otp(self.phone, wrong_otp, now_override=verify_t)
            self.assertFalse(fifth["success"])
            self.assertIn("locked", fifth["error"].lower())

            # Subsequent verify & demo request during lockout are denied
            locked_req = cust_auth.request_demo_customer_otp(
                self.phone, self.mentor_code, now_override=verify_t + timedelta(minutes=5)
            )
            self.assertFalse(locked_req["success"])
            self.assertIn("locked", locked_req["error"].lower())

            mock_post.assert_not_called()
            mock_get.assert_not_called()

    def test_verify_demo_otp_fails_if_demo_mode_is_disabled_after_issue(self):
        os.environ["TATHVA_DEMO_OTP_MODE"] = "1"
        os.environ["TATHVA_DEMO_ACCESS_CODE"] = self.mentor_code
        issued = cust_auth.request_demo_customer_otp(self.phone, self.mentor_code)
        self.assertTrue(issued["success"])

        os.environ["TATHVA_DEMO_OTP_MODE"] = "0"
        res = cust_auth.verify_customer_otp(self.phone, issued["demo_otp_preview"])
        self.assertFalse(res["success"])
        self.assertIn("disabled", res["error"].lower())

    def test_mentor_access_code_bruteforce_lockout_and_opaque_token(self):
        os.environ["TATHVA_DEMO_OTP_MODE"] = "1"
        os.environ["TATHVA_DEMO_ACCESS_CODE"] = self.mentor_code
        t0 = datetime(2026, 6, 1, 11, 0, 0)

        # 4 failed attempts return generic error without leaking mentor code or attempts count
        for i in range(4):
            bad_code = f"WRONG-GUESS-{i}"
            fail = cust_auth.verify_demo_mentor_code(bad_code, now_override=t0 + timedelta(seconds=i))
            self.assertFalse(fail["success"])
            self.assertFalse(fail.get("locked", False))
            self.assertNotIn(self.mentor_code, fail["error"])
            self.assertNotIn(bad_code, fail["error"])
            self.assertNotIn("remaining", fail["error"].lower())

        # 5th failed attempt triggers temporary 15-minute server-side lockout
        fifth = cust_auth.verify_demo_mentor_code("MENTOR-REVIEW-WRONG", now_override=t0 + timedelta(seconds=4))
        self.assertFalse(fifth["success"])
        self.assertTrue(fifth.get("locked"))
        self.assertIn("locked", fifth["error"].lower())

        # Even the REAL mentor code and direct demo OTP calls are denied during lockout
        during_lock = cust_auth.verify_demo_mentor_code(self.mentor_code, now_override=t0 + timedelta(minutes=5))
        self.assertFalse(during_lock["success"])
        self.assertTrue(during_lock.get("locked"))

        otp_during_lock = cust_auth.request_demo_customer_otp(
            self.phone, self.mentor_code, now_override=t0 + timedelta(minutes=5)
        )
        self.assertFalse(otp_during_lock["success"])
        self.assertTrue(otp_during_lock.get("locked"))

        # Neither real passcode nor failed guesses are stored in audit log or auth store
        audit_raw = (BASE_DIR / "memory" / "audit_log.json").read_text(encoding="utf-8")
        store_raw = (BASE_DIR / "memory" / "customer_auth.json").read_text(encoding="utf-8")
        self.assertNotIn(self.mentor_code, audit_raw)
        self.assertNotIn("MENTOR-REVIEW-WRONG", audit_raw)
        self.assertNotIn(self.mentor_code, store_raw)
        self.assertNotIn("MENTOR-REVIEW-WRONG", store_raw)

        # After 15 minutes, unlock succeeds with an opaque grant token (never returning the access code)
        t_after = t0 + timedelta(minutes=16)
        ok_unlock = cust_auth.verify_demo_mentor_code(self.mentor_code, now_override=t_after)
        self.assertTrue(ok_unlock["success"])
        unlock_token = ok_unlock.get("demo_unlock_token", "")
        self.assertTrue(len(unlock_token) >= 20)
        self.assertNotEqual(unlock_token, self.mentor_code)

        # Opaque token can generate & resend demo OTPs without storing raw mentor code in session
        demo_req = cust_auth.request_demo_customer_otp(self.phone, unlock_token, now_override=t_after)
        self.assertTrue(demo_req["success"])
        demo_res = cust_auth.resend_demo_customer_otp(
            self.phone, unlock_token, now_override=t_after + timedelta(seconds=35)
        )
        self.assertTrue(demo_res["success"])

        # Revoking mentor unlock invalidates the opaque token immediately
        cust_auth.revoke_demo_mentor_unlock()
        after_revoke = cust_auth.request_demo_customer_otp(
            self.phone, unlock_token, now_override=t_after + timedelta(seconds=70)
        )
        self.assertFalse(after_revoke["success"])

    def test_demo_session_cleanup_preserves_customer_session_and_clears_all_demo_keys(self):
        from tools.storefront_ui import clear_demo_auth_session_state

        os.environ["TATHVA_DEMO_OTP_MODE"] = "1"
        os.environ["TATHVA_DEMO_ACCESS_CODE"] = self.mentor_code

        # Issue OTP, sign in, and set PIN so regular PIN sign-in works cleanly alongside cleanup
        issued = cust_auth.request_demo_customer_otp(self.phone, self.mentor_code)
        self.assertTrue(issued["success"])
        verified = cust_auth.verify_customer_otp(self.phone, issued["demo_otp_preview"])
        self.assertTrue(verified["success"])
        pin_save = cust_auth.set_customer_pin(self.phone, "3691", auth_session=verified["session"])
        self.assertTrue(pin_save["success"])

        pin_login = cust_auth.authenticate_customer_pin(self.phone, "3691")
        self.assertTrue(pin_login["success"])

        fake_session_state = {
            "customer_auth_session": pin_login["session"],
            "nav_page": "🛍️ My Cart",
            "cust_dev_otp_preview": "111222",
            "cust_demo_otp_preview": "654321",
            "cust_demo_otp_phone": "+919876543210",
            "cust_demo_auth_phone": "9876543210",
            "cust_demo_auth_code": "654321",
            "cust_mentor_demo_unlocked": True,
            "cust_mentor_demo_token": "opaque-token",
            "cust_mentor_demo_code": "legacy-key",
            "cust_mentor_demo_code_input": "attempt",
            "cust_mentor_demo_custom_flag": True,
            "cust_demo_otp_extra": "stale",
        }

        clear_demo_auth_session_state(fake_session_state)

        # Active customer session and unrelated storefront state remain intact
        self.assertTrue(cust_auth.verify_customer_session(fake_session_state["customer_auth_session"]))
        self.assertEqual(fake_session_state["nav_page"], "🛍️ My Cart")

        # All cust_mentor_demo_* and demo OTP preview/unlock keys are removed
        for k in list(fake_session_state.keys()):
            self.assertFalse(k.startswith("cust_mentor_demo_"))
            self.assertFalse(k.startswith("cust_demo_otp_"))
            self.assertNotIn(
                k,
                {
                    "cust_dev_otp_preview",
                    "cust_demo_auth_phone",
                    "cust_demo_auth_code",
                },
            )


if __name__ == "__main__":
    unittest.main()

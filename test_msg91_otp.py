import json
import os
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import requests

import tools.customer_auth as cust_auth

BASE_DIR = Path(__file__).resolve().parent


class _FakeHTTPResp:
    def __init__(self, status_code=200, json_data=None):
        self.status_code = status_code
        self._json = json_data or {}
        self.content = json.dumps(self._json).encode("utf-8")

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"HTTP {self.status_code}")

    def json(self):
        return self._json


class TestMSG91OTPIntegration(unittest.TestCase):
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
            "WHATSAPP_PHONE_NUMBER_ID",
            "WHATSAPP_ACCESS_TOKEN",
            "TATHVA_OTP_WEBHOOK_URL",
        )
        self.orig_env = {k: os.environ.pop(k, None) for k in self.env_keys}
        auth_f = BASE_DIR / "memory" / "customer_auth.json"
        if auth_f.exists():
            auth_f.unlink()

        self.secret_key = "msg91_live_secret_key_99887766"
        self.template_id = "65ab12cd34ef567890"
        self.phone_10 = "9876599991"
        self.phone_plus91 = "+919876599991"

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

    def test_phone_normalization_and_placeholder_rejection(self):
        self.assertEqual(cust_auth.normalize_indian_mobile("+91 98765 99991"), self.phone_10)
        self.assertEqual(cust_auth.normalize_indian_mobile("919876599991"), self.phone_10)
        self.assertEqual(cust_auth.format_indian_e164(self.phone_10), self.phone_plus91)
        self.assertIsNone(cust_auth.normalize_indian_mobile("1234567890"))

        os.environ["MSG91_AUTH_KEY"] = "your_msg91_auth_key_here"
        os.environ["MSG91_OTP_TEMPLATE_ID"] = "your_msg91_dlt_template_id_here"
        self.assertFalse(cust_auth.is_msg91_configured())
        blocked = cust_auth.request_customer_otp(self.phone_plus91)
        self.assertFalse(blocked["success"])
        self.assertFalse(blocked.get("provider_configured", True))

    def test_msg91_send_verify_resend_expiry_lockout_and_pin_flow(self):
        os.environ["MSG91_AUTH_KEY"] = self.secret_key
        os.environ["MSG91_OTP_TEMPLATE_ID"] = self.template_id
        os.environ["MSG91_OTP_EXPIRY_MINUTES"] = "5"

        status = cust_auth.get_otp_provider_status()
        self.assertTrue(status["msg91_configured"])
        self.assertEqual(status["channel"], "msg91_sms")

        t0 = datetime(2026, 12, 3, 11, 30, 0)

        # 1. Send OTP calls MSG91 v5 POST /api/v5/otp with 91XXXXXXXXXX & never exposes key/OTP
        with patch("tools.customer_auth.requests.post", return_value=_FakeHTTPResp(200, {"type": "success", "request_id": "req_1"})) as mock_post:
            send_res = cust_auth.request_customer_otp(self.phone_plus91, now_override=t0)
        self.assertTrue(send_res["success"])
        self.assertEqual(send_res["channel"], "msg91_sms")
        self.assertEqual(send_res["phone_e164"], self.phone_plus91)
        self.assertNotIn("dev_otp_preview", send_res)
        self.assertNotIn(self.secret_key, json.dumps(send_res))

        call_kw = mock_post.call_args.kwargs
        self.assertEqual(mock_post.call_args.args[0], cust_auth.MSG91_SEND_OTP_URL)
        self.assertEqual(call_kw["headers"]["authkey"], self.secret_key)
        self.assertEqual(call_kw["params"]["template_id"], self.template_id)
        self.assertEqual(call_kw["params"]["mobile"], "919876599991")
        self.assertEqual(call_kw["params"]["otp_length"], 6)
        self.assertEqual(call_kw["params"]["otp_expiry"], 5)

        # 2. Cooldown rate limit blocks immediate resend
        cool_res = cust_auth.resend_customer_otp(self.phone_plus91, now_override=t0 + timedelta(seconds=10))
        self.assertFalse(cool_res["success"])
        self.assertIn("wait", cool_res["error"].lower())

        # 3. Resend after cooldown calls MSG91 v5 GET /api/v5/otp/retry?retrytype=text
        with patch("tools.customer_auth.requests.get", return_value=_FakeHTTPResp(200, {"type": "success", "message": "retry send successfully"})) as mock_retry:
            resend_res = cust_auth.resend_customer_otp(self.phone_plus91, now_override=t0 + timedelta(seconds=35))
        self.assertTrue(resend_res["success"])
        self.assertEqual(mock_retry.call_args.args[0], cust_auth.MSG91_RETRY_OTP_URL)
        self.assertEqual(mock_retry.call_args.kwargs["params"]["retrytype"], "text")

        # 4. Wrong OTP -> MSG91 returns HTTP 200 with type="error" -> handled cleanly & increments attempt counter
        with patch("tools.customer_auth.requests.get", return_value=_FakeHTTPResp(200, {"type": "error", "message": "OTP not match"})):
            bad_ver = cust_auth.verify_customer_otp(self.phone_plus91, "111111", now_override=t0 + timedelta(seconds=45))
        self.assertFalse(bad_ver["success"])
        self.assertIn("remaining", bad_ver["error"].lower())

        # 5. PIN creation still blocked without verified session
        self.assertFalse(cust_auth.set_customer_pin(self.phone_10, "4826", auth_session=None)["success"])

        # 6. Correct OTP -> MSG91 returns type="success" -> creates verified customer session & allows PIN creation
        with patch("tools.customer_auth.requests.get", return_value=_FakeHTTPResp(200, {"type": "success", "message": "OTP verified success"})) as mock_ver:
            ok_ver = cust_auth.verify_customer_otp(self.phone_plus91, "654321", now_override=t0 + timedelta(seconds=60))
        self.assertTrue(ok_ver["success"])
        self.assertEqual(mock_ver.call_args.args[0], cust_auth.MSG91_VERIFY_OTP_URL)
        self.assertEqual(mock_ver.call_args.kwargs["params"]["mobile"], "919876599991")
        self.assertEqual(mock_ver.call_args.kwargs["params"]["otp"], "654321")

        sess = ok_ver["session"]
        self.assertTrue(cust_auth.verify_customer_session(sess, expected_customer_id=self.phone_10))
        self.assertTrue(cust_auth.set_customer_pin(self.phone_10, "4826", auth_session=sess)["success"])
        cust_auth.logout_customer(sess)
        self.assertTrue(cust_auth.authenticate_customer_pin(self.phone_plus91, "4826")["success"])

    def test_msg91_api_error_sanitization_expiry_and_lockout(self):
        os.environ["MSG91_AUTH_KEY"] = self.secret_key
        os.environ["MSG91_OTP_TEMPLATE_ID"] = self.template_id
        t0 = datetime(2026, 12, 3, 12, 0, 0)

        # Network exception containing secret key must be sanitized
        with patch("tools.customer_auth.requests.post", side_effect=requests.RequestException(f"Bad call key={self.secret_key}")):
            err_res = cust_auth.request_customer_otp(self.phone_10, now_override=t0)
        self.assertFalse(err_res["success"])
        self.assertNotIn(self.secret_key, err_res["error"])

        # Issue OTP then let local TTL expire
        with patch("tools.customer_auth.requests.post", return_value=_FakeHTTPResp(200, {"type": "success"})):
            self.assertTrue(cust_auth.request_customer_otp(self.phone_10, now_override=t0)["success"])
        exp_res = cust_auth.verify_customer_otp(self.phone_10, "123456", now_override=t0 + timedelta(minutes=6))
        self.assertFalse(exp_res["success"])
        self.assertIn("expired", exp_res["error"].lower())

        # Re-issue and hit 5 wrong attempts -> lockout
        t1 = t0 + timedelta(minutes=7)
        with patch("tools.customer_auth.requests.post", return_value=_FakeHTTPResp(200, {"type": "success"})):
            self.assertTrue(cust_auth.request_customer_otp(self.phone_10, now_override=t1)["success"])
        with patch("tools.customer_auth.requests.get", return_value=_FakeHTTPResp(200, {"type": "error", "message": "OTP not match"})):
            for i in range(cust_auth.OTP_MAX_ATTEMPTS):
                r = cust_auth.verify_customer_otp(self.phone_10, "000000", now_override=t1 + timedelta(seconds=i + 1))
                self.assertFalse(r["success"])
        self.assertIn("locked", r["error"].lower())
        blocked = cust_auth.request_customer_otp(self.phone_10, now_override=t1 + timedelta(minutes=1))
        self.assertFalse(blocked["success"])
        self.assertIn("locked", blocked["error"].lower())

    def test_streamlit_secrets_priority_and_env_fallback_without_fake_otp(self):
        # 1. With no st.secrets and no env vars -> fails closed with clear config error (no dev_otp_preview)
        with patch("streamlit.secrets", {}):
            self.assertFalse(cust_auth.is_msg91_configured())
            self.assertFalse(cust_auth.is_dev_auth_mode_enabled())
            unconf = cust_auth.request_customer_otp(self.phone_plus91)
            self.assertFalse(unconf["success"])
            self.assertNotIn("dev_otp_preview", unconf)
            self.assertIn("MSG91_AUTH_KEY", unconf["error"])

        # 2. Partial/invalid st.secrets (missing template id) -> fails closed, no fake OTP
        with patch("streamlit.secrets", {"MSG91_AUTH_KEY": self.secret_key}):
            self.assertFalse(cust_auth.is_msg91_configured())
            part = cust_auth.request_customer_otp(self.phone_plus91)
            self.assertFalse(part["success"])
            self.assertNotIn("dev_otp_preview", part)
            self.assertIn("MSG91_OTP_TEMPLATE_ID", part["error"])

        # 3. Full st.secrets (including int MSG91_OTP_EXPIRY_MINUTES from TOML) -> works & overrides .env
        fake_st_secrets = {
            "MSG91_AUTH_KEY": self.secret_key,
            "MSG91_OTP_TEMPLATE_ID": self.template_id,
            "MSG91_OTP_EXPIRY_MINUTES": 7,
        }
        os.environ["MSG91_AUTH_KEY"] = "env_fallback_key_123456"
        os.environ["MSG91_OTP_TEMPLATE_ID"] = "env_tpl_123"
        os.environ["MSG91_OTP_EXPIRY_MINUTES"] = "4"

        t0 = datetime(2026, 12, 3, 13, 30, 0)
        with patch("streamlit.secrets", fake_st_secrets):
            self.assertTrue(cust_auth.is_msg91_configured())
            self.assertEqual(cust_auth.get_msg91_config_diagnostics()["source"], "st.secrets")
            with patch("tools.customer_auth.requests.post", return_value=_FakeHTTPResp(200, {"type": "success"})) as mock_post:
                res_st = cust_auth.request_customer_otp(self.phone_plus91, now_override=t0)
            self.assertTrue(res_st["success"])
            self.assertNotIn("dev_otp_preview", res_st)
            self.assertEqual(mock_post.call_args.kwargs["headers"]["authkey"], self.secret_key)
            self.assertEqual(mock_post.call_args.kwargs["params"]["template_id"], self.template_id)
            self.assertEqual(mock_post.call_args.kwargs["params"]["otp_expiry"], 7)

        # 4. When st.secrets raises (missing secrets.toml), falls back cleanly to local env/.env
        class _RaisingSecrets:
            def __contains__(self, _):
                raise FileNotFoundError("No secrets.toml")

        with patch("streamlit.secrets", _RaisingSecrets()):
            self.assertTrue(cust_auth.is_msg91_configured())
            self.assertEqual(cust_auth.get_msg91_config_diagnostics()["source"], "env")
            with patch("tools.customer_auth.requests.post", return_value=_FakeHTTPResp(200, {"type": "success"})) as mock_post_env:
                res_env = cust_auth.request_customer_otp(self.phone_plus91, now_override=t0 + timedelta(seconds=45))
            self.assertTrue(res_env["success"])
            self.assertEqual(mock_post_env.call_args.kwargs["headers"]["authkey"], "env_fallback_key_123456")
            self.assertEqual(mock_post_env.call_args.kwargs["params"]["otp_expiry"], 4)


if __name__ == "__main__":
    unittest.main(verbosity=2)

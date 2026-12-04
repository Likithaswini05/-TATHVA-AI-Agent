import hashlib
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import scripts.reset_admin_password as reset_cli
import tools.admin_tool as admin_tool

BASE_DIR = Path(__file__).resolve().parent


class TestAdminPasswordReset(unittest.TestCase):
    def setUp(self):
        self.real_admin_file = BASE_DIR / "memory" / "admin_auth.json"
        self.real_admin_snapshot = self.real_admin_file.read_bytes() if self.real_admin_file.exists() else None
        self.audit_file = BASE_DIR / "memory" / "audit_log.json"
        self.audit_snapshot = self.audit_file.read_bytes() if self.audit_file.exists() else None
        self.db_file = BASE_DIR / "data" / "tathva.db"
        self.db_snapshot = self.db_file.read_bytes() if self.db_file.exists() else None

        self.env_orig = {
            k: os.environ.pop(k, None)
            for k in ("TATHVA_ADMIN_USERNAME", "TATHVA_ADMIN_PASSWORD")
        }

        self.tmp_dir = tempfile.TemporaryDirectory()
        self.test_auth_file = Path(self.tmp_dir.name) / "admin_auth.json"
        self.old_pass = "InitialAdmin#2026"
        self.new_pass = "RotatedStrong#2026!"
        self.target_user = "owner_phase_d"
        self.other_user = "backup_supervisor"

        salt_1, hash_1 = admin_tool._hash_password(self.old_pass)
        salt_2, hash_2 = admin_tool._hash_password("OtherAdmin#9999")
        self.initial_created_at = "2026-12-03T09:27:25.689663"

        self.seed_records = {
            "admins": {
                self.target_user: {
                    "username": self.target_user,
                    "role": "admin",
                    "salt": salt_1,
                    "password_hash": hash_1,
                    "created_at": self.initial_created_at,
                },
                self.other_user: {
                    "username": self.other_user,
                    "role": "admin",
                    "salt": salt_2,
                    "password_hash": hash_2,
                    "created_at": "2026-12-01T08:00:00",
                },
            }
        }
        self.test_auth_file.write_text(json.dumps(self.seed_records, indent=4), encoding="utf-8")

    def tearDown(self):
        self.tmp_dir.cleanup()
        # Verify real admin_auth.json was never touched
        after_real = self.real_admin_file.read_bytes() if self.real_admin_file.exists() else None
        self.assertEqual(after_real, self.real_admin_snapshot)

        if self.audit_snapshot is None:
            if self.audit_file.exists():
                self.audit_file.unlink()
        else:
            self.audit_file.write_bytes(self.audit_snapshot)

        if self.db_snapshot is None:
            if self.db_file.exists():
                self.db_file.unlink()
        else:
            self.db_file.write_bytes(self.db_snapshot)

        for k, v in self.env_orig.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def test_successful_reset_preserves_metadata_revokes_sessions_and_updates_pbkdf2(self):
        with patch.object(admin_tool, "ADMIN_AUTH_FILE", self.test_auth_file):
            pre_auth = admin_tool.authenticate_admin(self.target_user, self.old_pass)
            self.assertTrue(pre_auth["success"])
            old_session = pre_auth["session"]
            self.assertTrue(admin_tool.verify_admin_session(old_session))

            res = admin_tool.reset_admin_password(self.target_user, self.new_pass)
            self.assertTrue(res["success"])
            self.assertEqual(res["username"], self.target_user)

            # Old password rejected, new password accepted
            self.assertFalse(admin_tool.authenticate_admin(self.target_user, self.old_pass)["success"])
            post_auth = admin_tool.authenticate_admin(self.target_user, self.new_pass)
            self.assertTrue(post_auth["success"])
            self.assertTrue(admin_tool.verify_admin_session(post_auth["session"]))

            # Previous admin session revoked immediately
            self.assertFalse(admin_tool.verify_admin_session(old_session))

            # Record preserves username, role, created_at, other admin accounts, and uses fresh 16-byte PBKDF2 hash
            updated = json.loads(self.test_auth_file.read_text(encoding="utf-8"))
            self.assertEqual(set(updated["admins"].keys()), {self.target_user, self.other_user})
            rec = updated["admins"][self.target_user]
            self.assertEqual(rec["username"], self.target_user)
            self.assertEqual(rec["role"], "admin")
            self.assertEqual(rec["created_at"], self.initial_created_at)
            self.assertTrue(rec.get("password_updated_at"))
            self.assertNotEqual(rec["salt"], self.seed_records["admins"][self.target_user]["salt"])
            self.assertEqual(len(bytes.fromhex(rec["salt"])), 16)
            expected_digest = hashlib.pbkdf2_hmac(
                "sha256", self.new_pass.encode("utf-8"), bytes.fromhex(rec["salt"]), 200_000
            ).hex()
            self.assertEqual(rec["password_hash"], expected_digest)
            self.assertEqual(updated["admins"][self.other_user], self.seed_records["admins"][self.other_user])

            # Non-secret audit event written without password or hashes
            audit_raw = self.audit_file.read_text(encoding="utf-8")
            self.assertIn("admin_password_reset", audit_raw)
            self.assertNotIn(self.new_pass, audit_raw)
            self.assertNotIn(self.old_pass, audit_raw)
            self.assertNotIn(rec["password_hash"], audit_raw)

    def test_unknown_username_and_short_password_rejected_without_creating_duplicate_admin(self):
        with patch.object(admin_tool, "ADMIN_AUTH_FILE", self.test_auth_file):
            unknown_res = admin_tool.reset_admin_password("nonexistent_admin", self.new_pass)
            self.assertFalse(unknown_res["success"])
            self.assertIn("not found", unknown_res["error"].lower())

            short_res = admin_tool.reset_admin_password(self.target_user, "short")
            self.assertFalse(short_res["success"])
            self.assertIn("8", short_res["error"])

            none_res = admin_tool.reset_admin_password(self.target_user, None)
            self.assertFalse(none_res["success"])

            stored = json.loads(self.test_auth_file.read_text(encoding="utf-8"))
            self.assertEqual(set(stored["admins"].keys()), {self.target_user, self.other_user})
            # Original password remains valid
            self.assertTrue(admin_tool.authenticate_admin(self.target_user, self.old_pass)["success"])

    def test_interactive_cli_uses_getpass_rejects_cli_passwords_and_never_prints_password(self):
        with patch.object(admin_tool, "ADMIN_AUTH_FILE", self.test_auth_file):
            # Rejects --password flag
            with self.assertRaises(SystemExit) as ctx:
                reset_cli.main(["--username", self.target_user, "--password", self.new_pass])
            self.assertNotEqual(ctx.exception.code, 0)

            # Mismatched confirmation makes zero changes
            with patch("getpass.getpass", side_effect=[self.new_pass, "Mismatch#999"]):
                code = reset_cli.main(["--username", self.target_user])
                self.assertEqual(code, 1)
            self.assertTrue(admin_tool.authenticate_admin(self.target_user, self.old_pass)["success"])

            # Valid hidden entry resets password and never prints it
            buf = io.StringIO()
            with patch("getpass.getpass", side_effect=[self.new_pass, self.new_pass]), redirect_stdout(buf):
                code_ok = reset_cli.main(["--username", self.target_user])
            self.assertEqual(code_ok, 0)
            self.assertNotIn(self.new_pass, buf.getvalue())
            self.assertTrue(admin_tool.authenticate_admin(self.target_user, self.new_pass)["success"])


if __name__ == "__main__":
    unittest.main()

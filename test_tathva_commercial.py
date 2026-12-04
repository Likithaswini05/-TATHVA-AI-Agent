import re
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import tools.backup_tool as backup_tool
from tools.admin_tool import admin_get_analytics, admin_list_customers, authenticate_admin, has_admin_account, logout_admin, setup_initial_admin
from tools.audit_tool import get_audit_logs, log_audit_event
from tools.backup_tool import BACKUP_DIR, create_system_backup, list_backups, restore_backup
from tools.business_config import load_business_config, save_business_config
from tools.commercial_tool import (
    authenticate_owner,
    generate_quotation_pdf_bytes,
    has_owner_account,
    logout_owner,
    owner_create_quotation,
    owner_list_enquiries,
    owner_list_onboarding,
    owner_list_quotations,
    owner_update_enquiry,
    owner_update_onboarding,
    owner_update_quotation_status,
    setup_initial_owner,
    submit_dealer_enquiry,
)
from tools.db_store import get_db_table_counts, migrate_json_to_db

BASE_DIR = Path(__file__).resolve().parent


class TestTathvaCommercial(unittest.TestCase):
    def setUp(self):
        self.tracked_files = [
            BASE_DIR / "data" / "business_settings.json",
            BASE_DIR / "data" / "tathva.db",
            BASE_DIR / "memory" / "owner_auth.json",
            BASE_DIR / "memory" / "admin_auth.json",
            BASE_DIR / "memory" / "enquiries.json",
            BASE_DIR / "memory" / "quotations.json",
            BASE_DIR / "memory" / "onboarding.json",
            BASE_DIR / "memory" / "audit_log.json",
        ]
        self.snapshots = {}
        for p in self.tracked_files:
            self.snapshots[p] = p.read_bytes() if p.exists() else None
        self.pre_backups = set(BACKUP_DIR.glob("*.zip")) if BACKUP_DIR.exists() else set()

    def tearDown(self):
        for p, data in self.snapshots.items():
            if data is None:
                if p.exists():
                    p.unlink()
            else:
                p.write_bytes(data)
        if BACKUP_DIR.exists():
            for z in BACKUP_DIR.glob("*.zip"):
                if z not in self.pre_backups:
                    z.unlink()

    def test_no_public_software_pricing_policy(self):
        sales_src = (BASE_DIR / "sales_app.py").read_text(encoding="utf-8")
        self.assertIn("Pricing Available on Request", sales_src)
        self.assertIn("Every Fashion Business Is Unique", sales_src)
        # Ensure no fixed software subscription/plan price strings appear
        self.assertIsNone(re.search(r"(starter|business|premium)\s*plan.*?(₹|\$|/month|/year)", sales_src, re.I))
        self.assertIsNone(re.search(r"(₹|\$)\s*\d+[\d,]*\s*/\s*(month|year|mo|yr)", sales_src, re.I))

    def test_db_migration_audit_and_backup_restore(self):
        mig = migrate_json_to_db()
        self.assertTrue(mig["success"])
        counts = get_db_table_counts()
        self.assertGreaterEqual(counts["products"], 3)

        log_audit_event("tester", "admin", "unit_test_event", "T001")
        self.assertTrue(any(e["action"] == "unit_test_event" for e in get_audit_logs(10)))

        # Isolate backup/restore target from nested read-only memory/TATHVA-AI-Agent/.git packfiles
        with tempfile.TemporaryDirectory() as td:
            tmp_base = Path(td)
            (tmp_base / "data").mkdir(parents=True, exist_ok=True)
            (tmp_base / "memory").mkdir(parents=True, exist_ok=True)
            (tmp_base / "data" / "sample.json").write_text('{"ok": true}', encoding="utf-8")
            (tmp_base / "memory" / "audit_sample.json").write_text('[{"action": "ok"}]', encoding="utf-8")
            tmp_backup_dir = tmp_base / "memory" / "backups"

            with patch.object(backup_tool, "BASE_DIR", tmp_base), patch.object(
                backup_tool, "BACKUP_DIR", tmp_backup_dir
            ):
                bak = create_system_backup("unit_test")
                self.assertTrue(bak["success"] and bak["file_count"] == 2)
                self.assertTrue(any(b["filename"] == bak["filename"] for b in list_backups()))
                self.assertFalse(restore_backup(bak["filename"], confirmed=False)["success"])
                self.assertFalse(restore_backup("../../evil.zip", confirmed=True)["success"])

                # Overwrite a file cleanly, then verify restore_backup restores original contents
                (tmp_base / "data" / "sample.json").write_text('{"ok": false}', encoding="utf-8")
                self.assertTrue(restore_backup(bak["filename"], confirmed=True)["success"])
                self.assertEqual((tmp_base / "data" / "sample.json").read_text(encoding="utf-8"), '{"ok": true}')

    def test_business_config_and_admin_analytics(self):
        cfg_res = save_business_config({"business_name": "TATHVA Heritage", "contact_phone": "9876543210"})
        self.assertTrue(cfg_res["success"])
        self.assertEqual(load_business_config()["business_name"], "TATHVA Heritage")

        adm_file = BASE_DIR / "memory" / "admin_auth.json"
        if adm_file.exists():
            adm_file.unlink()
        if not has_admin_account():
            self.assertTrue(setup_initial_admin("comm_admin", "CommAdmin123!")["success"])
            auth = authenticate_admin("comm_admin", "CommAdmin123!")
            self.assertTrue(auth["success"])
            sess = auth["session"]
            self.assertTrue(admin_get_analytics(sess)["success"])
            self.assertTrue(admin_list_customers(sess)["success"])
            logout_admin(sess)

    def test_owner_auth_enquiry_private_quotation_pdf_and_onboarding(self):
        enq = submit_dealer_enquiry(
            business_name="Kalamkari Silks",
            dealer_name="Padma Devi",
            phone="9848012345",
            email="padma@kalamkarisilks.example",
            location="Vijayawada, Andhra Pradesh",
            business_type="Silk Saree Showroom",
            required_features=["Telugu / English / Hinglish AI Voice Shopping"],
        )
        self.assertTrue(enq["success"])
        eid = enq["enquiry_id"]

        # Reject non-owners (customer / admin / None)
        self.assertFalse(owner_list_enquiries(None)["success"])
        self.assertFalse(owner_list_enquiries({"authenticated": True, "role": "admin", "token": "fake"})["success"])
        self.assertFalse(owner_list_quotations({"authenticated": True, "role": "customer"})["success"])

        own_file = BASE_DIR / "memory" / "owner_auth.json"
        if own_file.exists():
            own_file.unlink()
        if not has_owner_account():
            self.assertTrue(setup_initial_owner("tathva_owner", "OwnerSecret123!")["success"])
            auth = authenticate_owner("tathva_owner", "OwnerSecret123!")
            self.assertTrue(auth["success"])
            osess = auth["session"]

            self.assertTrue(owner_update_enquiry(osess, eid, "Demo Scheduled", "Scheduled Friday 4 PM")["success"])
            qt = owner_create_quotation(
                osess,
                enquiry_id=eid,
                negotiated_amount=35000,
                selected_features=["Customer Storefront", "Voice Shopping Agent"],
                installation_training_cost=5000,
                optional_maintenance_cost=6000,
                validity_days=14,
            )
            self.assertTrue(qt["success"])
            qid = qt["quotation"]["quotation_id"]

            pdf = generate_quotation_pdf_bytes(osess, qid)
            self.assertTrue(pdf["success"] and pdf["pdf_bytes"].startswith(b"%PDF"))

            # Acceptance requires explicit confirmation
            self.assertFalse(owner_update_quotation_status(osess, qid, "Accepted", accepted_confirmed=False)["success"])
            self.assertTrue(owner_update_quotation_status(osess, qid, "Accepted", accepted_confirmed=True)["success"])

            onb_list = owner_list_onboarding(osess)["records"]
            self.assertEqual(len(onb_list), 1)
            oid = onb_list[0]["onboarding_id"]
            self.assertTrue(
                owner_update_onboarding(
                    osess,
                    oid,
                    ["1. Dealer enquiry", "16. Final handover"],
                    {"Dedicated Customer Storefront deployed & verified": True},
                    "Handed over cleanly",
                )["success"]
            )

            logout_owner(osess)
            self.assertFalse(owner_list_enquiries(osess)["success"])


if __name__ == "__main__":
    unittest.main(verbosity=2)

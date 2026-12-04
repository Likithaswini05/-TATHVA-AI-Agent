import io
import json
import os
import shutil
import sqlite3
import unittest
from pathlib import Path

from PIL import Image

import tools.admin_tool as admin_tool
from tools.cart_tool import add_to_cart, view_cart
from tools.product_schema import (
    CANONICAL_CATEGORIES,
    get_price_display,
    get_product_completeness,
)
from tools.product_tool import load_products, search_products, search_products_in_list
from tools.wishlist_tool import add_to_wishlist, view_wishlist

BASE_DIR = Path(__file__).resolve().parent


class TestTathvaCatalogIntegration(unittest.TestCase):
    EXPECTED_10 = {
        "TATH-SAR-PUR-001": ("Royal Purple Silk Saree", "Sarees"),
        "TATH-SAR-RED-002": ("Red Banarasi Bridal Saree", "Sarees"),
        "TATH-ANA-YEL-001": ("Yellow Floral Anarkali", "Anarkali Dresses"),
        "TATH-ANA-NAV-002": ("Navy Blue Partywear Anarkali", "Anarkali Dresses"),
        "TATH-KUR-TEA-001": ("Teal Embroidered Kurti", "Kurtis"),
        "TATH-KUR-PNK-002": ("Pink Cotton Printed Kurti", "Kurtis"),
        "TATH-SUIT-PNK-001": ("Pink Embroidered Suit Set", "Suit Sets"),
        "TATH-SUIT-GRN-002": ("Green Chanderi Suit Set", "Suit Sets"),
        "TATH-GOWN-NAV-001": ("Navy Blue Party Gown", "Gowns"),
        "TATH-GOWN-LAV-002": ("Lavender Embroidered Gown", "Gowns"),
    }

    def setUp(self):
        self.tracked = [
            BASE_DIR / "data" / "products.json",
            BASE_DIR / "data" / "cart.json",
            BASE_DIR / "data" / "wishlist.json",
            BASE_DIR / "data" / "tathva.db",
            BASE_DIR / "memory" / "admin_auth.json",
            BASE_DIR / "memory" / "audit_log.json",
        ]
        self.snapshots = {p: (p.read_bytes() if p.exists() else None) for p in self.tracked}
        self.test_img_dirs = []
        self.env_orig = {k: os.environ.pop(k, None) for k in ("TATHVA_ADMIN_USERNAME", "TATHVA_ADMIN_PASSWORD")}

    def tearDown(self):
        for d in self.test_img_dirs:
            if d.exists():
                shutil.rmtree(d, ignore_errors=True)
        for p, raw in self.snapshots.items():
            if raw is None:
                if p.exists():
                    p.unlink()
            else:
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(raw)
        for k, v in self.env_orig.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def test_10_catalog_products_unique_skus_preserved_legacy_and_sqlite_sync(self):
        prods = load_products(include_drafts=True)
        by_id = {p["id"]: p for p in prods}

        # Preserve legacy T001, T002, T003 and ensure duplicate T005 was removed cleanly
        self.assertIn("T001", by_id)
        self.assertIn("T002", by_id)
        self.assertIn("T003", by_id)
        self.assertEqual(by_id["T001"]["name"], "Designer Silk Saree")
        self.assertEqual(by_id["T002"]["name"], "Anarkali Dress")
        self.assertEqual(by_id["T003"]["name"], "Designer Kurti")
        self.assertNotIn("T005", by_id)

        # Unique IDs and SKUs
        skus = [(p.get("basic") or {}).get("sku", "") for p in prods]
        self.assertEqual(len(prods), len(by_id))
        self.assertEqual(len(skus), len({s.lower() for s in skus if s}))

        # Verify all 10 curated SKUs, categories (2 per category), pricing, and completeness
        by_sku = {(p.get("basic") or {}).get("sku", ""): p for p in prods}
        for sku, (exp_name, exp_cat) in self.EXPECTED_10.items():
            self.assertIn(sku, by_sku)
            item = by_sku[sku]
            self.assertEqual(item["name"], exp_name)
            self.assertEqual(item["category"], exp_cat)
            sell_p, orig_p, disc_p = get_price_display(item)
            self.assertGreater(sell_p, 0)
            self.assertGreater(orig_p, sell_p)
            self.assertGreater(disc_p, 0)
            comp = get_product_completeness(item)
            self.assertTrue(comp["checks"]["Basic information complete"])
            self.assertTrue(comp["checks"]["Fabric information complete"])
            self.assertTrue(comp["checks"]["Measurements complete"])
            self.assertTrue(comp["checks"]["Care information complete"])

        for cat in CANONICAL_CATEGORIES:
            cat_items = search_products_in_list(prods, category=cat)
            matching_10 = [p for p in cat_items if (p.get("basic") or {}).get("sku") in self.EXPECTED_10]
            self.assertEqual(len(matching_10), 2, f"Expected 2 catalog items in {cat}")

        # Verify SQLite products table has identical product count & SKUs
        conn = sqlite3.connect(BASE_DIR / "data" / "tathva.db")
        try:
            db_rows = conn.execute("SELECT id, payload_json FROM products").fetchall()
            self.assertEqual(len(db_rows), len(prods))
            db_skus = {json.loads(r[1])["basic"]["sku"] for r in db_rows}
            for sku in self.EXPECTED_10:
                self.assertIn(sku, db_skus)
        finally:
            conn.close()

    def test_catalog_images_linked_and_valid_files_on_disk(self):
        prods = load_products(include_drafts=True)
        by_sku = {(p.get("basic") or {}).get("sku", ""): p for p in prods}

        expected_present_images = {
            "TATH-SAR-PUR-001",
            "TATH-ANA-YEL-001",
            "TATH-ANA-NAV-002",
            "TATH-KUR-TEA-001",
            "TATH-KUR-PNK-002",
            "TATH-SUIT-PNK-001",
        }
        for sku in expected_present_images:
            imgs = by_sku[sku].get("images") or []
            self.assertGreaterEqual(len(imgs), 1, f"Expected linked image for {sku}")
            img_path = (BASE_DIR / imgs[0]["path"]).resolve()
            self.assertTrue(img_path.exists(), f"Missing image file for {sku}: {img_path}")
            self.assertIn("catalog_images", img_path.as_posix())
            with Image.open(img_path) as im:
                im.verify()

    def test_search_category_filter_cart_wishlist_and_stock_validation(self):
        # SKU search, colour/fabric search, category search
        sku_hits = search_products(keyword="TATH-GOWN-LAV-002")
        self.assertEqual(len(sku_hits), 1)
        self.assertEqual(sku_hits[0]["name"], "Lavender Embroidered Gown")

        suit_hits = search_products(category="Suit Sets")
        self.assertEqual({p["name"] for p in suit_hits}, {"Pink Embroidered Suit Set", "Green Chanderi Suit Set"})

        # Cart & stock enforcement for catalog item
        cid = "9876501122"
        add_ok = add_to_cart(cid, "Teal Embroidered Kurti", "M", 2)
        self.assertTrue(add_ok["success"])
        cart = view_cart(cid)
        self.assertEqual(len(cart["items"]), 1)
        self.assertEqual(cart["items"][0]["subtotal"], 2998)

        too_many = add_to_cart(cid, "Navy Blue Party Gown", "M", 99)
        self.assertFalse(too_many["success"])
        self.assertIn("available", too_many["message"].lower())

        wish_ok = add_to_wishlist(cid, "Pink Embroidered Suit Set")
        self.assertTrue(wish_ok["success"])
        wl = view_wishlist(cid)
        self.assertEqual(wl["total_items"], 1)

    def test_admin_duplicate_sku_validation_edit_status_and_image_upload(self):
        os.environ["TATHVA_ADMIN_USERNAME"] = "cat_admin"
        os.environ["TATHVA_ADMIN_PASSWORD"] = "StrongCatalog#2026"
        auth = admin_tool.authenticate_admin("cat_admin", "StrongCatalog#2026")
        self.assertTrue(auth["success"])
        sess = auth["session"]

        # Reject duplicate SKU on add
        dup_add = admin_tool.admin_add_product(
            sess,
            {
                "name": "Duplicate SKU Saree",
                "category": "Sarees",
                "color": "Purple",
                "sizes": ["Free Size"],
                "price": 2999,
                "stock": 3,
                "basic": {"sku": "TATH-SAR-PUR-001"},
            },
        )
        self.assertFalse(dup_add["success"])
        self.assertIn("already exists", dup_add["error"].lower())

        # Reject duplicate SKU on update
        dup_upd = admin_tool.admin_update_product(
            sess,
            "T006",
            {"basic": {"sku": "TATH-SAR-PUR-001"}},
        )
        self.assertFalse(dup_upd["success"])
        self.assertIn("already exists", dup_upd["error"].lower())

        # Out-of-stock item cannot be added to cart; Draft item is hidden from storefront
        oos_upd = admin_tool.admin_update_product(sess, "T014", {"stock": 0, "basic": {"status": "Out of Stock"}})
        self.assertTrue(oos_upd["success"])
        oos_cart = add_to_cart("9876501122", "Lavender Embroidered Gown", "M", 1)
        self.assertFalse(oos_cart["success"])

        draft_upd = admin_tool.admin_update_product(sess, "T014", {"basic": {"status": "Draft"}})
        self.assertTrue(draft_upd["success"])
        public_names = {p["name"] for p in load_products(include_drafts=False)}
        self.assertNotIn("Lavender Embroidered Gown", public_names)

        # Admin image upload works cleanly and persists to product record
        buf = io.BytesIO()
        Image.new("RGB", (400, 500), (140, 80, 180)).save(buf, format="JPEG")
        self.test_img_dirs.append(BASE_DIR / "data" / "product_images" / "T014")
        up_res = admin_tool.admin_upload_product_image(sess, "T014", buf.getvalue(), "test_gown.jpg", view_label="Front view")
        self.assertTrue(up_res["success"])
        self.assertTrue((BASE_DIR / up_res["image"]["path"]).exists())


if __name__ == "__main__":
    unittest.main()

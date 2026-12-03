import contextlib
import json
import os
import sqlite3
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
SQLITE_DB_PATH = BASE_DIR / "data" / "tathva.db"


def get_database_backend_info():
    """Return configured database engine info (PostgreSQL if DATABASE_URL + driver, else SQLite)."""
    pg_url = os.getenv("DATABASE_URL", "").strip()
    if pg_url.startswith(("postgres://", "postgresql://")):
        return {
            "engine": "postgresql",
            "configured_url_present": True,
            "note": "PostgreSQL DATABASE_URL detected; ensure psycopg/psycopg2 driver is installed in production.",
        }
    return {
        "engine": "sqlite",
        "path": str(SQLITE_DB_PATH),
        "configured_url_present": False,
        "note": "Using local SQLite relational database (`data/tathva.db`). Set `DATABASE_URL` in `.env` for PostgreSQL.",
    }


@contextlib.contextmanager
def _get_sqlite_conn():
    SQLITE_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(SQLITE_DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db():
    """Run idempotent schema migrations on the relational database."""
    with _get_sqlite_conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS products (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                category TEXT,
                price REAL NOT NULL DEFAULT 0,
                stock INTEGER NOT NULL DEFAULT 0,
                payload_json TEXT NOT NULL,
                updated_at TEXT
            );

            CREATE TABLE IF NOT EXISTS orders (
                order_id TEXT PRIMARY KEY,
                customer_phone TEXT NOT NULL,
                status TEXT NOT NULL,
                payment_method TEXT,
                payment_status TEXT,
                total_price REAL NOT NULL DEFAULT 0,
                order_date TEXT,
                payload_json TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS customers (
                customer_id TEXT PRIMARY KEY,
                payload_json TEXT NOT NULL,
                updated_at TEXT
            );

            CREATE TABLE IF NOT EXISTS business_settings (
                setting_key TEXT PRIMARY KEY,
                payload_json TEXT NOT NULL,
                updated_at TEXT
            );

            CREATE TABLE IF NOT EXISTS enquiries (
                enquiry_id TEXT PRIMARY KEY,
                dealer_name TEXT,
                business_name TEXT,
                status TEXT,
                created_at TEXT,
                payload_json TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS quotations (
                quotation_id TEXT PRIMARY KEY,
                enquiry_id TEXT NOT NULL,
                status TEXT,
                created_at TEXT,
                payload_json TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS onboarding (
                dealer_key TEXT PRIMARY KEY,
                enquiry_id TEXT,
                status TEXT,
                updated_at TEXT,
                payload_json TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS offers (
                offer_id TEXT PRIMARY KEY,
                dealer_id TEXT NOT NULL,
                title TEXT NOT NULL,
                offer_type TEXT,
                active INTEGER NOT NULL DEFAULT 1,
                payload_json TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS coupons (
                coupon_id TEXT PRIMARY KEY,
                dealer_id TEXT NOT NULL,
                code TEXT NOT NULL,
                discount_type TEXT,
                usage_count INTEGER NOT NULL DEFAULT 0,
                active INTEGER NOT NULL DEFAULT 1,
                payload_json TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS coupon_redemptions (
                redemption_id TEXT PRIMARY KEY,
                dealer_id TEXT NOT NULL,
                coupon_id TEXT,
                customer_id TEXT,
                order_id TEXT NOT NULL,
                discount_amount REAL NOT NULL DEFAULT 0,
                status TEXT NOT NULL,
                payload_json TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS inventory_alerts (
                alert_id TEXT PRIMARY KEY,
                dealer_id TEXT NOT NULL,
                product_id TEXT NOT NULL,
                severity TEXT NOT NULL,
                status TEXT NOT NULL,
                payload_json TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS product_reviews (
                review_id TEXT PRIMARY KEY,
                dealer_id TEXT NOT NULL,
                product_id TEXT NOT NULL,
                customer_id TEXT NOT NULL,
                rating INTEGER NOT NULL,
                status TEXT NOT NULL,
                payload_json TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS loyalty_accounts (
                account_key TEXT PRIMARY KEY,
                dealer_id TEXT NOT NULL,
                customer_id TEXT NOT NULL,
                points_balance INTEGER NOT NULL DEFAULT 0,
                payload_json TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS loyalty_transactions (
                tx_id TEXT PRIMARY KEY,
                dealer_id TEXT NOT NULL,
                customer_id TEXT NOT NULL,
                tx_type TEXT NOT NULL,
                points INTEGER NOT NULL,
                payload_json TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS abandoned_cart_logs (
                recovery_id TEXT PRIMARY KEY,
                dealer_id TEXT NOT NULL,
                customer_id TEXT NOT NULL,
                delivery_status TEXT NOT NULL,
                payload_json TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS returns_requests (
                return_id TEXT PRIMARY KEY,
                dealer_id TEXT NOT NULL,
                order_id TEXT NOT NULL,
                customer_id TEXT NOT NULL,
                status TEXT NOT NULL,
                refund_status TEXT,
                payload_json TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS whatsapp_logs (
                message_id TEXT PRIMARY KEY,
                dealer_id TEXT NOT NULL,
                phone TEXT NOT NULL,
                category TEXT NOT NULL,
                status TEXT NOT NULL,
                payload_json TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS audit_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                actor TEXT,
                role TEXT,
                action TEXT NOT NULL,
                target_id TEXT,
                status TEXT,
                details TEXT
            );

            CREATE TABLE IF NOT EXISTS auth_sessions (
                token_hash TEXT PRIMARY KEY,
                scope TEXT NOT NULL,
                subject TEXT NOT NULL,
                role TEXT NOT NULL,
                login_at TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                last_seen_at TEXT,
                revoked INTEGER NOT NULL DEFAULT 0,
                metadata_json TEXT NOT NULL DEFAULT '{}'
            );

            CREATE TABLE IF NOT EXISTS stock_movements (
                movement_id TEXT PRIMARY KEY,
                dealer_id TEXT NOT NULL,
                product_id TEXT NOT NULL,
                delta INTEGER NOT NULL,
                stock_before INTEGER NOT NULL,
                stock_after INTEGER NOT NULL,
                reason TEXT NOT NULL,
                reference_id TEXT,
                actor TEXT,
                created_at TEXT NOT NULL,
                payload_json TEXT NOT NULL
            );
            """
        )
    return {"success": True, "db_path": str(SQLITE_DB_PATH)}


def sync_products_to_db(products):
    """Synchronize the product list into SQLite products table transactionally."""
    init_db()
    now = datetime.now().isoformat()
    prods = products if isinstance(products, list) else []
    ids = [str(p.get("id", "")) for p in prods if p.get("id")]
    with _get_sqlite_conn() as conn:
        for p in prods:
            conn.execute(
                """
                INSERT OR REPLACE INTO products (id, name, category, price, stock, payload_json, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    p.get("id", ""),
                    p.get("name", ""),
                    p.get("category", ""),
                    float(p.get("price", 0) or 0),
                    int(p.get("stock", 0) or 0),
                    json.dumps(p, ensure_ascii=False),
                    now,
                ),
            )
        if ids:
            placeholders = ",".join("?" for _ in ids)
            conn.execute(f"DELETE FROM products WHERE id NOT IN ({placeholders})", ids)
        else:
            conn.execute("DELETE FROM products")


def sync_order_to_db(order):
    """Upsert a single order record into SQLite orders table."""
    if not isinstance(order, dict) or not order.get("order_id"):
        return
    init_db()
    with _get_sqlite_conn() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO orders (order_id, customer_phone, status, payment_method, payment_status, total_price, order_date, payload_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                order.get("order_id", ""),
                order.get("phone", ""),
                order.get("status", "Confirmed"),
                order.get("payment_method", "COD"),
                order.get("payment_status", "Cash on Delivery"),
                float(order.get("total_price", 0) or 0),
                order.get("order_date", ""),
                json.dumps(order, ensure_ascii=False),
            ),
        )


def sync_orders_to_db(orders):
    """Synchronize a full order list into SQLite orders table."""
    init_db()
    ords = orders if isinstance(orders, list) else []
    with _get_sqlite_conn() as conn:
        for o in ords:
            if not isinstance(o, dict) or not o.get("order_id"):
                continue
            conn.execute(
                """
                INSERT OR REPLACE INTO orders (order_id, customer_phone, status, payment_method, payment_status, total_price, order_date, payload_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    o.get("order_id", ""),
                    o.get("phone", ""),
                    o.get("status", "Confirmed"),
                    o.get("payment_method", "COD"),
                    o.get("payment_status", "Cash on Delivery"),
                    float(o.get("total_price", 0) or 0),
                    o.get("order_date", ""),
                    json.dumps(o, ensure_ascii=False),
                ),
            )


def sync_customer_to_db(customer_id, profile):
    """Upsert a single customer profile into SQLite customers table."""
    if not customer_id or not isinstance(profile, dict):
        return
    init_db()
    now = datetime.now().isoformat()
    with _get_sqlite_conn() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO customers (customer_id, payload_json, updated_at)
            VALUES (?, ?, ?)
            """,
            (str(customer_id), json.dumps(profile, ensure_ascii=False), profile.get("last_updated", now)),
        )


def sync_return_to_db(ret):
    """Upsert a return/exchange RMA record into SQLite returns_requests table."""
    if not isinstance(ret, dict) or not ret.get("return_id"):
        return
    init_db()
    with _get_sqlite_conn() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO returns_requests (return_id, dealer_id, order_id, customer_id, status, refund_status, payload_json)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                ret.get("return_id", ""),
                ret.get("dealer_id", "tathva_default"),
                ret.get("order_id", ""),
                ret.get("customer_id", ""),
                ret.get("status", "Requested"),
                ret.get("refund_status", ""),
                json.dumps(ret, ensure_ascii=False),
            ),
        )


def sync_stock_movement_to_db(movement):
    """Insert a stock movement ledger record into SQLite stock_movements table."""
    if not isinstance(movement, dict) or not movement.get("movement_id"):
        return
    init_db()
    with _get_sqlite_conn() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO stock_movements
            (movement_id, dealer_id, product_id, delta, stock_before, stock_after, reason, reference_id, actor, created_at, payload_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                movement.get("movement_id", ""),
                movement.get("dealer_id", "tathva_default"),
                movement.get("product_id", ""),
                int(movement.get("delta", 0) or 0),
                int(movement.get("stock_before", 0) or 0),
                int(movement.get("stock_after", 0) or 0),
                movement.get("reason", ""),
                movement.get("reference_id", ""),
                movement.get("actor", ""),
                movement.get("created_at", datetime.now().isoformat()),
                json.dumps(movement, ensure_ascii=False),
            ),
        )


def migrate_json_to_db():
    """Safely migrate existing JSON data into SQLite tables without altering JSON files."""
    init_db()
    now = datetime.now().isoformat()
    counts = {
        "products": 0, "orders": 0, "customers": 0,
        "offers": 0, "coupons": 0, "coupon_redemptions": 0,
        "inventory_alerts": 0, "product_reviews": 0,
        "loyalty_accounts": 0, "loyalty_transactions": 0, "abandoned_cart_logs": 0, "returns_requests": 0, "whatsapp_logs": 0,
    }

    with _get_sqlite_conn() as conn:
        prod_file = BASE_DIR / "data" / "products.json"
        if prod_file.exists():
            with open(prod_file, "r", encoding="utf-8") as f:
                prods = json.load(f)
            for p in prods if isinstance(prods, list) else []:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO products (id, name, category, price, stock, payload_json, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        p.get("id", ""),
                        p.get("name", ""),
                        p.get("category", ""),
                        float(p.get("price", 0) or 0),
                        int(p.get("stock", 0) or 0),
                        json.dumps(p, ensure_ascii=False),
                        now,
                    ),
                )
                counts["products"] += 1

        ord_file = BASE_DIR / "data" / "orders.json"
        if ord_file.exists():
            with open(ord_file, "r", encoding="utf-8") as f:
                orders = json.load(f)
            for o in orders if isinstance(orders, list) else []:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO orders (order_id, customer_phone, status, payment_method, payment_status, total_price, order_date, payload_json)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        o.get("order_id", ""),
                        o.get("phone", ""),
                        o.get("status", "Confirmed"),
                        o.get("payment_method", "COD"),
                        o.get("payment_status", "Cash on Delivery"),
                        float(o.get("total_price", 0) or 0),
                        o.get("order_date", ""),
                        json.dumps(o, ensure_ascii=False),
                    ),
                )
                counts["orders"] += 1

        mem_file = BASE_DIR / "memory" / "customer_memory.json"
        if mem_file.exists():
            with open(mem_file, "r", encoding="utf-8") as f:
                mem = json.load(f)
            if isinstance(mem, dict):
                for cid, prof in mem.items():
                    conn.execute(
                        """
                        INSERT OR REPLACE INTO customers (customer_id, payload_json, updated_at)
                        VALUES (?, ?, ?)
                        """,
                        (cid, json.dumps(prof, ensure_ascii=False), prof.get("last_updated", now) if isinstance(prof, dict) else now),
                    )
                    counts["customers"] += 1

        off_file = BASE_DIR / "data" / "offers.json"
        if off_file.exists():
            with open(off_file, "r", encoding="utf-8") as f:
                off_data = json.load(f)
            if isinstance(off_data, dict):
                for o in off_data.get("offers", []):
                    conn.execute(
                        "INSERT OR REPLACE INTO offers (offer_id, dealer_id, title, offer_type, active, payload_json) VALUES (?, ?, ?, ?, ?, ?)",
                        (o.get("offer_id", ""), o.get("dealer_id", "tathva_default"), o.get("title", ""), o.get("offer_type", ""), 1 if o.get("active", True) else 0, json.dumps(o, ensure_ascii=False)),
                    )
                    counts["offers"] += 1
                for c in off_data.get("coupons", []):
                    conn.execute(
                        "INSERT OR REPLACE INTO coupons (coupon_id, dealer_id, code, discount_type, usage_count, active, payload_json) VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (c.get("coupon_id", ""), c.get("dealer_id", "tathva_default"), c.get("code", ""), c.get("discount_type", ""), int(c.get("usage_count", 0) or 0), 1 if c.get("active", True) else 0, json.dumps(c, ensure_ascii=False)),
                    )
                    counts["coupons"] += 1
                for r in off_data.get("redemptions", []):
                    conn.execute(
                        "INSERT OR REPLACE INTO coupon_redemptions (redemption_id, dealer_id, coupon_id, customer_id, order_id, discount_amount, status, payload_json) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                        (r.get("redemption_id", ""), r.get("dealer_id", "tathva_default"), r.get("coupon_id", ""), r.get("customer_id", ""), r.get("order_id", ""), float(r.get("discount_amount", 0) or 0), r.get("status", "applied"), json.dumps(r, ensure_ascii=False)),
                    )
                    counts["coupon_redemptions"] += 1

        alt_file = BASE_DIR / "data" / "inventory_alerts.json"
        if alt_file.exists():
            with open(alt_file, "r", encoding="utf-8") as f:
                alt_data = json.load(f)
            if isinstance(alt_data, dict):
                for a in alt_data.get("alerts", []):
                    conn.execute(
                        "INSERT OR REPLACE INTO inventory_alerts (alert_id, dealer_id, product_id, severity, status, payload_json) VALUES (?, ?, ?, ?, ?, ?)",
                        (a.get("alert_id", ""), a.get("dealer_id", "tathva_default"), a.get("product_id", ""), a.get("severity", "LOW_STOCK"), a.get("status", "open"), json.dumps(a, ensure_ascii=False)),
                    )
                    counts["inventory_alerts"] += 1

        rev_file = BASE_DIR / "data" / "reviews.json"
        if rev_file.exists():
            with open(rev_file, "r", encoding="utf-8") as f:
                rev_data = json.load(f)
            if isinstance(rev_data, list):
                for r in rev_data:
                    conn.execute(
                        "INSERT OR REPLACE INTO product_reviews (review_id, dealer_id, product_id, customer_id, rating, status, payload_json) VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (r.get("review_id", ""), r.get("dealer_id", "tathva_default"), r.get("product_id", ""), r.get("customer_id", ""), int(r.get("rating", 5) or 5), r.get("status", "approved"), json.dumps(r, ensure_ascii=False)),
                    )
                    counts["product_reviews"] += 1

        loy_file = BASE_DIR / "data" / "loyalty.json"
        if loy_file.exists():
            with open(loy_file, "r", encoding="utf-8") as f:
                loy_data = json.load(f)
            if isinstance(loy_data, dict):
                for akey, acc in (loy_data.get("accounts") or {}).items():
                    conn.execute(
                        "INSERT OR REPLACE INTO loyalty_accounts (account_key, dealer_id, customer_id, points_balance, payload_json) VALUES (?, ?, ?, ?, ?)",
                        (akey, acc.get("dealer_id", "tathva_default"), acc.get("customer_id", ""), int(acc.get("points_balance", 0) or 0), json.dumps(acc, ensure_ascii=False)),
                    )
                    counts["loyalty_accounts"] += 1
                for tx in loy_data.get("transactions") or []:
                    conn.execute(
                        "INSERT OR REPLACE INTO loyalty_transactions (tx_id, dealer_id, customer_id, tx_type, points, payload_json) VALUES (?, ?, ?, ?, ?, ?)",
                        (tx.get("tx_id", ""), tx.get("dealer_id", "tathva_default"), tx.get("customer_id", ""), tx.get("tx_type", ""), int(tx.get("points", 0) or 0), json.dumps(tx, ensure_ascii=False)),
                    )
                    counts["loyalty_transactions"] += 1

        ab_file = BASE_DIR / "data" / "abandoned_carts.json"
        if ab_file.exists():
            with open(ab_file, "r", encoding="utf-8") as f:
                ab_data = json.load(f)
            if isinstance(ab_data, list):
                for row in ab_data:
                    conn.execute(
                        "INSERT OR REPLACE INTO abandoned_cart_logs (recovery_id, dealer_id, customer_id, delivery_status, payload_json) VALUES (?, ?, ?, ?, ?)",
                        (row.get("recovery_id", ""), row.get("dealer_id", "tathva_default"), row.get("customer_id", ""), row.get("delivery_status", ""), json.dumps(row, ensure_ascii=False)),
                    )
                    counts["abandoned_cart_logs"] += 1

        ret_file = BASE_DIR / "data" / "returns.json"
        if ret_file.exists():
            with open(ret_file, "r", encoding="utf-8") as f:
                ret_data = json.load(f)
            if isinstance(ret_data, list):
                for r in ret_data:
                    conn.execute(
                        "INSERT OR REPLACE INTO returns_requests (return_id, dealer_id, order_id, customer_id, status, refund_status, payload_json) VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (r.get("return_id", ""), r.get("dealer_id", "tathva_default"), r.get("order_id", ""), r.get("customer_id", ""), r.get("status", "Requested"), r.get("refund_status", ""), json.dumps(r, ensure_ascii=False)),
                    )
                    counts["returns_requests"] += 1

        wa_file = BASE_DIR / "data" / "whatsapp_logs.json"
        if wa_file.exists():
            with open(wa_file, "r", encoding="utf-8") as f:
                wa_data = json.load(f)
            if isinstance(wa_data, list):
                for w in wa_data:
                    conn.execute(
                        "INSERT OR REPLACE INTO whatsapp_logs (message_id, dealer_id, phone, category, status, payload_json) VALUES (?, ?, ?, ?, ?, ?)",
                        (w.get("log_id", w.get("message_id", "")), w.get("dealer_id", "tathva_default"), w.get("recipient", w.get("phone", "")), w.get("category", ""), w.get("status", ""), json.dumps(w, ensure_ascii=False)),
                    )
                    counts["whatsapp_logs"] += 1

        sm_file = BASE_DIR / "data" / "stock_movements.json"
        if sm_file.exists():
            with open(sm_file, "r", encoding="utf-8") as f:
                sm_data = json.load(f)
            if isinstance(sm_data, list):
                for m in sm_data:
                    conn.execute(
                        """
                        INSERT OR REPLACE INTO stock_movements
                        (movement_id, dealer_id, product_id, delta, stock_before, stock_after, reason, reference_id, actor, created_at, payload_json)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            m.get("movement_id", ""),
                            m.get("dealer_id", "tathva_default"),
                            m.get("product_id", ""),
                            int(m.get("delta", 0) or 0),
                            int(m.get("stock_before", 0) or 0),
                            int(m.get("stock_after", 0) or 0),
                            m.get("reason", ""),
                            m.get("reference_id", ""),
                            m.get("actor", ""),
                            m.get("created_at", now),
                            json.dumps(m, ensure_ascii=False),
                        ),
                    )
                    counts["stock_movements"] = counts.get("stock_movements", 0) + 1

    return {"success": True, "migrated_counts": counts, "db_path": str(SQLITE_DB_PATH)}


def insert_audit_row(timestamp, actor, role, action, target_id="", status="success", details=""):
    init_db()
    with _get_sqlite_conn() as conn:
        conn.execute(
            """
            INSERT INTO audit_logs (timestamp, actor, role, action, target_id, status, details)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (timestamp, actor, role, action, target_id, status, details),
        )


def get_db_table_counts():
    init_db()
    tables = ("products", "orders", "customers", "offers", "coupons", "coupon_redemptions", "inventory_alerts", "product_reviews", "loyalty_accounts", "loyalty_transactions", "abandoned_cart_logs", "returns_requests", "whatsapp_logs", "stock_movements", "enquiries", "quotations", "onboarding", "audit_logs")
    counts = {}
    with _get_sqlite_conn() as conn:
        for t in tables:
            row = conn.execute(f"SELECT COUNT(*) AS cnt FROM {t}").fetchone()
            counts[t] = int(row["cnt"]) if row else 0
    return counts

"""Persistent, expiring, revocable token session store for Admin, Owner, and Customer scopes."""

import hashlib
import json
import secrets
from datetime import datetime, timedelta
from pathlib import Path

from tools.db_store import _get_sqlite_conn, init_db

BASE_DIR = Path(__file__).resolve().parent.parent


def _token_hash(raw_token: str) -> str:
    return hashlib.sha256(str(raw_token).encode("utf-8")).hexdigest()


def _ensure_sessions_table():
    init_db()
    with _get_sqlite_conn() as conn:
        conn.execute(
            """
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
            )
            """
        )


def create_session(
    scope: str,
    subject: str,
    role: str,
    *,
    ttl_minutes: int = 720,
    metadata: dict | None = None,
) -> dict:
    """Create a cryptographically random session token with strict expiration."""
    _ensure_sessions_table()
    raw_token = secrets.token_urlsafe(32)
    tok_hash = _token_hash(raw_token)
    now = datetime.now()
    ttl = max(1, int(ttl_minutes))
    expires = now + timedelta(minutes=ttl)
    meta = dict(metadata or {})

    with _get_sqlite_conn() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO auth_sessions
            (token_hash, scope, subject, role, login_at, expires_at, last_seen_at, revoked, metadata_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?)
            """,
            (
                tok_hash,
                str(scope),
                str(subject),
                str(role),
                now.isoformat(),
                expires.isoformat(),
                now.isoformat(),
                json.dumps(meta, ensure_ascii=False),
            ),
        )

    session = {
        "authenticated": True,
        "scope": str(scope),
        "role": str(role),
        "token": raw_token,
        "login_at": now.isoformat(),
        "expires_at": expires.isoformat(),
        **meta,
    }
    if scope == "customer":
        session["customer_id"] = str(subject)
    else:
        session["username"] = str(subject)
    return session


def validate_session(
    session_dict,
    expected_scope: str,
    *,
    allowed_roles: set[str] | list[str] | tuple[str, ...] | None = None,
    expected_subject: str | None = None,
) -> bool:
    """Fail-closed verification of a session dict against SQLite token registry and TTL."""
    if not isinstance(session_dict, dict):
        return False
    if session_dict.get("authenticated") is not True:
        return False
    raw_token = str(session_dict.get("token") or "").strip()
    if not raw_token:
        return False

    role = str(session_dict.get("role") or "")
    if allowed_roles is not None and role not in allowed_roles:
        return False

    _ensure_sessions_table()
    tok_hash = _token_hash(raw_token)
    with _get_sqlite_conn() as conn:
        row = conn.execute(
            "SELECT * FROM auth_sessions WHERE token_hash = ?",
            (tok_hash,),
        ).fetchone()
        if not row:
            return False
        if int(row["revoked"] or 0) != 0:
            return False
        if row["scope"] != expected_scope:
            return False
        if allowed_roles is not None and row["role"] not in allowed_roles:
            return False
        if expected_subject is not None and row["subject"] != str(expected_subject):
            return False

        # Strict expiration check: missing or malformed expires_at fails closed
        exp_raw = row["expires_at"]
        if not exp_raw:
            conn.execute("UPDATE auth_sessions SET revoked = 1 WHERE token_hash = ?", (tok_hash,))
            return False
        try:
            exp_dt = datetime.fromisoformat(str(exp_raw))
        except ValueError:
            conn.execute("UPDATE auth_sessions SET revoked = 1 WHERE token_hash = ?", (tok_hash,))
            return False

        now = datetime.now()
        if now > exp_dt:
            conn.execute("UPDATE auth_sessions SET revoked = 1 WHERE token_hash = ?", (tok_hash,))
            return False

        conn.execute(
            "UPDATE auth_sessions SET last_seen_at = ? WHERE token_hash = ?",
            (now.isoformat(), tok_hash),
        )
    return True


def revoke_session(session_dict) -> bool:
    if not isinstance(session_dict, dict):
        return False
    raw_token = str(session_dict.get("token") or "").strip()
    if not raw_token:
        return False
    _ensure_sessions_table()
    tok_hash = _token_hash(raw_token)
    with _get_sqlite_conn() as conn:
        conn.execute("UPDATE auth_sessions SET revoked = 1 WHERE token_hash = ?", (tok_hash,))
    return True


def revoke_subject_sessions(scope: str, subject: str) -> int:
    _ensure_sessions_table()
    with _get_sqlite_conn() as conn:
        cur = conn.execute(
            "UPDATE auth_sessions SET revoked = 1 WHERE scope = ? AND subject = ? AND revoked = 0",
            (str(scope), str(subject)),
        )
        return int(cur.rowcount or 0)

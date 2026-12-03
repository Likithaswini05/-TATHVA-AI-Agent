import json
import os
from datetime import datetime
from pathlib import Path

from tools.db_store import insert_audit_row

BASE_DIR = Path(__file__).resolve().parent.parent
AUDIT_FILE = BASE_DIR / "memory" / "audit_log.json"


def _load_logs():
    if not AUDIT_FILE.exists():
        return []
    try:
        with open(AUDIT_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, list) else []
    except (OSError, ValueError):
        return []


def log_audit_event(actor, role, action, target_id="", details="", status="success"):
    """Record a non-secret security/business audit entry in JSON and SQLite."""
    ts = datetime.now().isoformat()
    entry = {
        "timestamp": ts,
        "actor": str(actor or "anonymous"),
        "role": str(role or "unknown"),
        "action": str(action),
        "target_id": str(target_id or ""),
        "status": str(status),
        "details": str(details or ""),
    }

    logs = _load_logs()
    logs.append(entry)
    logs = logs[-500:]
    AUDIT_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = AUDIT_FILE.with_suffix(".json.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(logs, f, indent=4, ensure_ascii=False)
    os.replace(tmp, AUDIT_FILE)

    try:
        insert_audit_row(ts, entry["actor"], entry["role"], entry["action"], entry["target_id"], entry["status"], entry["details"])
    except Exception:
        pass
    return entry


def get_audit_logs(limit=100):
    logs = _load_logs()
    return list(reversed(logs[-max(1, int(limit)):]))

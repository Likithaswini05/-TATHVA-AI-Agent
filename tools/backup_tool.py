import zipfile
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
BACKUP_DIR = BASE_DIR / "memory" / "backups"


def create_system_backup(label="manual"):
    """Create a zip archive of data/ and memory/ (excluding memory/backups/)."""
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    safe_label = "".join(c for c in str(label) if c.isalnum() or c in ("_", "-")) or "backup"
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    zip_path = BACKUP_DIR / f"tathva_{safe_label}_{stamp}.zip"

    file_count = 0
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for folder_name in ("data", "memory"):
            root = BASE_DIR / folder_name
            if not root.exists():
                continue
            for item in root.rglob("*"):
                if not item.is_file():
                    continue
                if BACKUP_DIR in item.parents or item.parent == BACKUP_DIR:
                    continue
                rel = item.relative_to(BASE_DIR)
                zf.write(item, arcname=str(rel))
                file_count += 1

    return {"success": True, "path": str(zip_path), "filename": zip_path.name, "file_count": file_count}


def list_backups():
    if not BACKUP_DIR.exists():
        return []
    files = sorted(BACKUP_DIR.glob("*.zip"), key=lambda p: p.stat().st_mtime, reverse=True)
    return [
        {"filename": f.name, "path": str(f), "size_kb": round(f.stat().st_size / 1024.0, 1)}
        for f in files
    ]


def restore_backup(zip_filename, confirmed=False):
    """Safely restore a backup zip after confirmation, preventing path traversal."""
    if confirmed is not True:
        return {"success": False, "error": "Explicit confirmation is required before restoring a backup."}

    target_zip = (BACKUP_DIR / Path(zip_filename).name).resolve()
    if BACKUP_DIR.resolve() not in target_zip.parents or not target_zip.exists():
        return {"success": False, "error": "Backup archive not found."}

    restored = 0
    with zipfile.ZipFile(target_zip, "r") as zf:
        for member in zf.infolist():
            dest = (BASE_DIR / member.filename).resolve()
            if BASE_DIR.resolve() not in dest.parents:
                return {"success": False, "error": "Unsafe archive entry detected; restore aborted."}
        for member in zf.infolist():
            if member.is_dir():
                continue
            dest = (BASE_DIR / member.filename).resolve()
            dest.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(member, "r") as src, open(dest, "wb") as dst:
                dst.write(src.read())
            restored += 1

    return {"success": True, "message": f"Restored {restored} file(s) from {target_zip.name}.", "restored_count": restored}

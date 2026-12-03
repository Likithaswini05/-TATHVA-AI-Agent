"""Thread-safe, file-locked, atomic JSON persistence utilities."""

import contextlib
import copy
import json
import os
import tempfile
import threading
import time
from pathlib import Path

try:
    import msvcrt  # Windows file locking
except ImportError:  # pragma: no cover
    msvcrt = None

try:
    import fcntl  # POSIX file locking
except ImportError:  # pragma: no cover
    fcntl = None

_LOCKS_GUARD = threading.Lock()
_PATH_LOCKS: dict[str, threading.RLock] = {}
_THREAD_HOLD_DEPTH: dict[tuple[str, int], int] = {}


def _get_thread_lock(path: Path) -> threading.RLock:
    key = str(path.resolve())
    with _LOCKS_GUARD:
        lock = _PATH_LOCKS.get(key)
        if lock is None:
            lock = threading.RLock()
            _PATH_LOCKS[key] = lock
        return lock


@contextlib.contextmanager
def file_lock(path: Path, timeout_seconds: float = 5.0):
    """Acquire a re-entrant in-process RLock and an advisory OS file lock for `path`."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    key = str(target.resolve())
    lock_path = target.with_name(target.name + ".lock")
    tlock = _get_thread_lock(target)
    tlock.acquire()
    tid = threading.get_ident()
    with _LOCKS_GUARD:
        depth = _THREAD_HOLD_DEPTH.get((key, tid), 0)
        _THREAD_HOLD_DEPTH[(key, tid)] = depth + 1

    if depth > 0:
        try:
            yield
        finally:
            with _LOCKS_GUARD:
                _THREAD_HOLD_DEPTH[(key, tid)] = depth
            tlock.release()
        return

    fh = None
    locked = False
    try:
        fh = open(lock_path, "a+b")
        if fh.tell() == 0:
            fh.write(b"0")
            fh.flush()
        deadline = time.monotonic() + max(0.2, float(timeout_seconds))
        while True:
            try:
                if msvcrt is not None:
                    fh.seek(0)
                    msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
                elif fcntl is not None:  # pragma: no cover
                    fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                locked = True
                break
            except OSError:
                if time.monotonic() >= deadline:
                    raise TimeoutError(f"Timed out waiting for lock on {target.name}")
                time.sleep(0.02)
        yield
    finally:
        if fh is not None:
            try:
                if locked:
                    if msvcrt is not None:
                        fh.seek(0)
                        msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
                    elif fcntl is not None:  # pragma: no cover
                        fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
            except OSError:
                pass
            try:
                fh.close()
            except OSError:
                pass
        with _LOCKS_GUARD:
            if _THREAD_HOLD_DEPTH.get((key, tid), 1) <= 1:
                _THREAD_HOLD_DEPTH.pop((key, tid), None)
            else:
                _THREAD_HOLD_DEPTH[(key, tid)] -= 1
        tlock.release()


def locked_read_json(path: Path, default):
    """Read JSON from `path` under lock; return a copy of `default` if missing or corrupt."""
    target = Path(path)
    if not target.exists():
        return copy.deepcopy(default)
    with file_lock(target):
        if not target.exists():
            return copy.deepcopy(default)
        try:
            with open(target, "r", encoding="utf-8") as f:
                data = json.load(f)
            if type(default) is dict and not isinstance(data, dict):
                return copy.deepcopy(default)
            if type(default) is list and not isinstance(data, list):
                return copy.deepcopy(default)
            return data
        except (OSError, ValueError):
            return copy.deepcopy(default)


def atomic_write_json(path: Path, data, *, indent: int = 4, ensure_ascii: bool = False):
    """Atomically write JSON via a locked temp file in the same directory and `os.replace`."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with file_lock(target):
        fd, tmp_name = tempfile.mkstemp(
            prefix=f".{target.stem}.",
            suffix=".tmp",
            dir=str(target.parent),
        )
        tmp_path = Path(tmp_name)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=indent, ensure_ascii=ensure_ascii)
                f.flush()
                try:
                    os.fsync(f.fileno())
                except OSError:
                    pass
            for attempt in range(8):
                try:
                    os.replace(tmp_path, target)
                    break
                except PermissionError:
                    if attempt == 7:
                        raise
                    time.sleep(0.015 * (attempt + 1))
        except Exception:
            try:
                if tmp_path.exists():
                    tmp_path.unlink()
            except OSError:
                pass
            raise


def atomic_update_json(path: Path, default, mutator_fn, *, indent: int = 4, ensure_ascii: bool = False):
    """Atomically read, mutate, and write JSON under a single exclusive lock."""
    target = Path(path)
    with file_lock(target):
        if target.exists():
            try:
                with open(target, "r", encoding="utf-8") as f:
                    current = json.load(f)
                if type(default) is dict and not isinstance(current, dict):
                    current = copy.deepcopy(default)
                elif type(default) is list and not isinstance(current, list):
                    current = copy.deepcopy(default)
            except (OSError, ValueError):
                current = copy.deepcopy(default)
        else:
            current = copy.deepcopy(default)

        updated = mutator_fn(current)
        if updated is None:
            updated = current
        atomic_write_json(target, updated, indent=indent, ensure_ascii=ensure_ascii)
        return updated


def scoped_customer_key(customer_id: str, dealer_id: str | None = None) -> str:
    """Return backward-compatible key for default dealer and isolated namespace for other dealers."""
    cid = str(customer_id or "").strip()
    did = str(dealer_id or "").strip().lower()
    if not did or did == "tathva_default":
        return cid
    return f"{did}::{cid}"


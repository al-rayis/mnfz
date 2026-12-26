"""A write is acknowledged only after it is on durable storage.

On Modal, SQLite's commit is visible to this container but survives a crash only once the volume is committed.
The deployment installs that commit; everywhere else this module does nothing.
"""
from __future__ import annotations

import sqlite3
import threading

_commit = None
_db = ""
_watch = None                    # an idle connection: its data_version moves only when someone else commits
_done = None                     # the data_version the last successful commit contained
_lock = threading.Lock()


def install(commit, db_path: str) -> None:
    global _commit, _db, _watch, _done
    with _lock:
        if _watch:
            _watch.close()
        _commit, _db, _done = commit, db_path, None
        _watch = sqlite3.connect(db_path, timeout=30, isolation_level=None, check_same_thread=False) if commit else None


def enabled() -> bool:
    return _commit is not None


def _version() -> int:
    return _watch.execute("PRAGMA data_version").fetchone()[0]


def flush() -> bool:
    """Commit if the database changed since the last commit. Returns True if a commit ran; raises if it failed.

    Waiting callers share one commit: whoever gets the lock after it sees nothing new.
    """
    global _done
    with _lock:
        if not _commit or _version() == _done:
            return False
        conn = sqlite3.connect(_db, timeout=30, isolation_level=None)
        try:
            conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            conn.execute("BEGIN IMMEDIATE")           # no writer may touch the files while they are captured
            try:
                seen = _version()
                _commit()
                _done = seen
            finally:
                conn.execute("ROLLBACK")
        finally:
            conn.close()
        return True

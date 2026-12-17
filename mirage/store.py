"""Persistent canary store (SQLite).

A canary is a unique decoy path, e.g. ``/admin/sso/3f9a1c2b/login``.
Paths persist so pages served (and cached) before a restart keep firing, and
every canary ever minted stays detectable even after its type is switched off.
"""

import secrets
import sqlite3
import time
from typing import Iterable

from mirage.payloads import canary_path

_SCHEMA = """
CREATE TABLE IF NOT EXISTS canaries (
    path       TEXT PRIMARY KEY,
    decoy_type TEXT NOT NULL,
    created    REAL NOT NULL
)
"""


class CanaryStore:
    def __init__(self, db_path: str):
        self._db = sqlite3.connect(db_path)
        self._db.execute(_SCHEMA)
        self._db.commit()
        # Hot path (every request) reads this dict, never the database.
        self._by_path: dict[str, str] = dict(
            self._db.execute("SELECT path, decoy_type FROM canaries")
        )

    def ensure(self, decoy_types: Iterable[str]) -> list[tuple[str, str]]:
        """Return ``(decoy_type, path)`` per type: the persisted canary, or a new one."""
        out = []
        for decoy_type in decoy_types:
            row = self._db.execute(
                "SELECT path FROM canaries WHERE decoy_type = ? AND path NOT LIKE '/internal/%' "
                "ORDER BY created LIMIT 1",  # v0.1 paths named their type: mint new ones
                (decoy_type,),
            ).fetchone()
            if row:
                path = row[0]
            else:
                path = canary_path(decoy_type, secrets.token_hex(4))
                self._db.execute(
                    "INSERT INTO canaries (path, decoy_type, created) VALUES (?, ?, ?)",
                    (path, decoy_type, time.time()),
                )
                self._db.commit()
                self._by_path[path] = decoy_type
            out.append((decoy_type, path))
        return out

    def lookup(self, path: str) -> str | None:
        """Decoy type if ``path`` is exactly a minted canary path, else None."""
        return self._by_path.get(path)

"""API keys ka chhota database (SQLite). Yahan keys banti, hatti aur gini jaati hain."""
import os
import secrets
import sqlite3
import threading
import time


class KeyStore:
    def __init__(self, path: str, static_keys: tuple, default_limit: int):
        # Vercel jaise hosts par folder read-only hota hai -> /tmp use karo (crash nahi hoga)
        try:
            os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
            self._db = sqlite3.connect(path, check_same_thread=False)
            self._db.execute("CREATE TABLE IF NOT EXISTS _t(x)")
        except (OSError, sqlite3.Error):
            self._db = sqlite3.connect("/tmp/keys.db", check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        self._default_limit = default_limit
        with self._lock:
            self._db.execute(
                """CREATE TABLE IF NOT EXISTS keys(
                    key TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    limit_per_min INTEGER NOT NULL,
                    requests INTEGER NOT NULL DEFAULT 0,
                    created REAL NOT NULL)"""
            )
            # env wali keys (jaise MAFIA) hamesha maujood rahengi
            for k in static_keys:
                self._db.execute(
                    "INSERT OR IGNORE INTO keys(key,name,limit_per_min,created) VALUES(?,?,?,?)",
                    (k, "static", default_limit, time.time()),
                )
            self._db.commit()

    def get(self, key: str):
        """Key sahi hai to row do, warna None."""
        with self._lock:
            return self._db.execute("SELECT * FROM keys WHERE key=?", (key,)).fetchone()

    def hit(self, key: str) -> None:
        """Is key ki request count +1."""
        with self._lock:
            self._db.execute("UPDATE keys SET requests=requests+1 WHERE key=?", (key,))
            self._db.commit()

    def create(self, name: str, limit: int | None = None) -> str:
        key = secrets.token_urlsafe(12)
        with self._lock:
            self._db.execute(
                "INSERT INTO keys(key,name,limit_per_min,created) VALUES(?,?,?,?)",
                (key, name[:50], limit or self._default_limit, time.time()),
            )
            self._db.commit()
        return key

    def list(self) -> list[dict]:
        with self._lock:
            rows = self._db.execute("SELECT * FROM keys ORDER BY created").fetchall()
        return [dict(r) for r in rows]

    def delete(self, key: str) -> bool:
        with self._lock:
            cur = self._db.execute("DELETE FROM keys WHERE key=?", (key,))
            self._db.commit()
            return cur.rowcount > 0

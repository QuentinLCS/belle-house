"""Persistent SHA-256 cache keyed by file identity.

A cached result is reused only while the path, size, inode, mtime_ns and ctime_ns are
all unchanged, so any rewrite, rename-over or metadata change forces a fresh hash.
Used for building dashboard/worker state; delivery still re-hashes the exact bytes
immediately before every write.
"""
import hashlib
import json
import sqlite3
from contextlib import closing
from pathlib import Path


def sha256(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def identity(st):
    return f'{st.st_size}:{st.st_ino}:{st.st_mtime_ns}:{st.st_ctime_ns}'


class FileCache:
    def __init__(self, db):
        self.db = Path(db)
        self.memory = None  # path -> (identity, sha256), loaded once per process

    def _load(self):
        if self.memory is None:
            try:
                with closing(self._connect()) as c:
                    self.memory = {p: (k, v) for p, k, v in c.execute('SELECT path, identity, sha256 FROM hashes')}
            except sqlite3.Error:
                self.memory = {}  # A damaged cache only costs fresh hashes.
        return self.memory

    def _connect(self):
        c = sqlite3.connect(self.db, timeout=10)
        c.execute('CREATE TABLE IF NOT EXISTS hashes(path TEXT PRIMARY KEY, identity TEXT NOT NULL, sha256 TEXT NOT NULL)')
        return c

    def sha256(self, path):
        """SHA-256 of a resolved regular file, reused while its identity is unchanged."""
        path = Path(path)
        key = identity(path.stat())
        hit = self._load().get(str(path))
        if hit and hit[0] == key:
            return hit[1]
        value = sha256(path)
        if identity(path.stat()) == key:  # never cache a file that changed while being read
            self.memory[str(path)] = (key, value)
            try:
                with closing(self._connect()) as c, c:
                    c.execute('INSERT OR REPLACE INTO hashes VALUES(?,?,?)', (str(path), key, value))
            except sqlite3.Error:
                pass
        return value


_json_cache = {}


def read_json(path):
    """Parse a JSON file once per file identity (large audit files are read per asset)."""
    path = Path(path)
    key = identity(path.stat())
    hit = _json_cache.get(str(path))
    if hit and hit[0] == key:
        return hit[1]
    value = json.loads(path.read_text())
    _json_cache[str(path)] = (key, value)
    return value

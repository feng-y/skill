"""Bounded, private, content-addressed cache of deterministic render fragments.

A cache hit is a rendering optimization, not evidence that source or report
layout is correct. The caller retains every independent validation step.
"""
import hashlib
from importlib.metadata import version
import json
import os
from pathlib import Path
import sqlite3
import stat
import sys

MAX_BYTES = 32 * 1024 * 1024
MAX_ENTRY = 4 * 1024 * 1024
MAX_ENTRIES = 1024


def sha(data):
    return hashlib.sha256(data).hexdigest()


def renderer_identity():
    # Fingerprint actual render code and dependency versions. No shell or
    # network request; changing a renderer invalidates its previous output.
    root = Path(__file__).resolve().parent
    parts = [sys.version, *(version(name) for name in (
        "markdown-it-py", "mdurl", "mdit-py-plugins", "Pygments", "latex2mathml"))]
    parts.extend(sha((root / name).read_bytes()) for name in (
        "render_cache.py", "render_markdown.py", "render_chart.py"))
    return sha(json.dumps(parts, separators=(",", ":")).encode())


def private_root():
    home = Path(os.environ.get("XDG_CACHE_HOME", "")).expanduser()
    if not home.is_absolute():
        home = Path.home() / ".cache"
    root = home / "to-pages" / "render-components"
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    info = root.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise OSError("unsafe render cache directory")
    return root


class ComponentCache:
    def __init__(self, identity, *, stats=None):
        self.identity = identity
        self.stats = stats if stats is not None else {}
        self.stats.update(hits=0, misses=0)
        self.db = None
        self.pending = {}
        self.memory = {}
        self.enabled = os.environ.get("TO_PAGES_NO_CACHE") != "1"

    def __enter__(self):
        if not self.enabled:
            return self
        try:
            path = private_root() / "components.sqlite3"
            # Create private even under a permissive umask.
            fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
            try:
                info = os.fstat(fd)
                if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
                    raise OSError("unsafe render cache file")
            finally:
                os.close(fd)
            self.db = sqlite3.connect(path, timeout=0.05)
            self.db.execute("CREATE TABLE IF NOT EXISTS fragments "
                            "(key TEXT PRIMARY KEY, body BLOB NOT NULL, digest TEXT NOT NULL)")
            self.db.commit()
        except (OSError, sqlite3.Error):
            if self.db is not None:
                self.db.close()
                self.db = None
        return self

    def get(self, kind, value, compute):
        if not self.enabled:
            self.stats["misses"] += 1
            return compute()
        key = sha(json.dumps([self.identity, kind, value], ensure_ascii=False,
                             sort_keys=True, separators=(",", ":")).encode())
        if key in self.memory:
            self.stats["hits"] += 1
            return self.memory[key]
        if self.db is not None:
            try:
                row = self.db.execute("SELECT body,digest FROM fragments WHERE key=?", (key,)).fetchone()
                if row and isinstance(row[0], bytes) and len(row[0]) <= MAX_ENTRY and sha(row[0]) == row[1]:
                    result = row[0].decode("utf-8")
                    self.memory[key] = result
                    self.stats["hits"] += 1
                    return result
            except (sqlite3.Error, UnicodeError):
                pass
        self.stats["misses"] += 1
        result = compute()
        data = result.encode("utf-8")
        if len(data) <= MAX_ENTRY:
            self.memory[key] = result
            if self.db is not None:
                self.pending[key] = (key, data, sha(data))
        return result

    def __exit__(self, kind, value, traceback):
        if self.db is None:
            return
        try:
            if kind is None and self.pending:
                with self.db:
                    self.db.executemany("INSERT OR REPLACE INTO fragments VALUES(?,?,?)", self.pending.values())
                    count, size = self.db.execute("SELECT COUNT(*),COALESCE(SUM(length(body)),0) FROM fragments").fetchone()
                    if count > MAX_ENTRIES or size > MAX_BYTES:
                        # Evict oldest insertions in a single transaction.
                        rows = self.db.execute("SELECT key,length(body) FROM fragments ORDER BY rowid").fetchall()
                        victims = []
                        for key, length in rows:
                            if count <= MAX_ENTRIES and size <= MAX_BYTES:
                                break
                            victims.append((key,))
                            count -= 1
                            size -= length
                        self.db.executemany("DELETE FROM fragments WHERE key=?", victims)
        except sqlite3.Error:
            # Read-only rendering remains available without a cache.
            pass
        finally:
            self.db.close()

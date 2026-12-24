"""User-owned saved experiment answers; no network, no model calls."""
import json
import os
import secrets
import sqlite3
import threading
import time
import zlib
from contextlib import contextmanager, closing
from pathlib import Path
from .diagnostics import protect

LIMIT = 100
TTL = 30 * 86400
MAX_RAW = 24 * 1024 * 1024
MAX_COMPRESSED = 4 * 1024 * 1024

class LocalHistory:
    def __init__(self, folder=None):
        self.path = (folder or Path(os.getenv("LOCALAPPDATA") or Path.home()) / "OrbitLab-History") / "history.sqlite3"
        self.lock = threading.RLock()

    @contextmanager
    def db(self):
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with self.lock, closing(sqlite3.connect(self.path, timeout=5)) as db, db:
            db.execute("PRAGMA secure_delete=ON")
            db.execute("BEGIN IMMEDIATE")
            db.execute("CREATE TABLE IF NOT EXISTS preference (id INTEGER PRIMARY KEY CHECK(id=1), enabled INTEGER NOT NULL)")
            db.execute("INSERT OR IGNORE INTO preference VALUES(1,0)")
            db.execute("CREATE TABLE IF NOT EXISTS answers (id TEXT PRIMARY KEY, created INTEGER, metadata BLOB, data BLOB)")
            db.execute("DELETE FROM answers WHERE created <= ?", (int(time.time())-TTL,))
            yield db

    def enabled(self, db):
        return bool(db.execute("SELECT enabled FROM preference WHERE id=1").fetchone()[0])

    def control(self, action):
        if action not in ("state","enable","disable","clear","review"):
            raise ValueError("Invalid action")
        with self.db() as db:
            if action in ("enable","disable"):
                db.execute("UPDATE preference SET enabled=?", (action=="enable",))
            if action == "clear":
                db.execute("DELETE FROM answers")
            items = []
            if action=="review":
                for key, created, meta in db.execute("SELECT id,created,metadata FROM answers ORDER BY rowid DESC"):
                    items.append(dict(id=key,created=created,**json.loads(protect(meta,True))))
            return dict(enabled=self.enabled(db),items=items,failed=False)

    def save(self, entry):
        if not isinstance(entry, dict) or not isinstance(entry.get("prompt"), str) or not entry["prompt"].strip():
            return "invalid"
        result, error = entry.get("result"), entry.get("error")
        if not isinstance(result, dict) and not isinstance(error, dict):
            return "invalid"
        if len(entry["prompt"])>12000 or (isinstance(result,dict) and result.get("mock")):
            return "invalid"
        # The current result is a local display snapshot, not model credentials,
        # a record of canonical prompts, or an executable cached mission.
        if isinstance(result,dict):
            result = {k:v for k,v in result.items() if k not in ("exports","jobId","scriptPath","outputPath")}
        if isinstance(error,dict):
            error = {k:v for k,v in error.items() if k in ("stage","code","message","details","explanation")}
        record = dict(prompt=entry["prompt"],result=result,error=error,appVersion="2.3.1")
        raw = json.dumps(record, ensure_ascii=False, allow_nan=False).encode()
        if len(raw)>MAX_RAW:
            return "too_large"
        compressed=zlib.compress(raw,6)
        if len(compressed)>MAX_COMPRESSED:
            return "too_large"
        meta=json.dumps({"prompt":entry["prompt"],"status":"result" if result is not None else "error"},ensure_ascii=False).encode()
        with self.db() as db:
            if not self.enabled(db):
                return "disabled"
            db.execute("INSERT INTO answers VALUES(?,?,?,?)",(secrets.token_hex(16),int(time.time()),protect(meta),protect(compressed)))
            db.execute("DELETE FROM answers WHERE rowid NOT IN (SELECT rowid FROM answers ORDER BY rowid DESC LIMIT ?)",(LIMIT,))
        return "saved"

    def get(self, key):
        if not isinstance(key,str) or len(key)!=32:
            return None
        with self.db() as db:
            row=db.execute("SELECT data FROM answers WHERE id=?",(key,)).fetchone()
            return json.loads(zlib.decompress(protect(row[0], True))) if row else None

    def delete(self,key):
        with self.db() as db:
            db.execute("DELETE FROM answers WHERE id=?",(key,))

history=LocalHistory()

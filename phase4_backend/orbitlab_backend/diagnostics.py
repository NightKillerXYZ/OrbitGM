"""Local, consent-gated Chat examples. No network or model calls."""
import contextvars
import json
import math
import os
import re
import secrets
import sqlite3
import threading
import time
from contextlib import closing, contextmanager
from pathlib import Path

from fastapi import Request

LIMIT = 100
TTL = 30 * 86400
MAX_BYTES = 96 * 1024
_current = contextvars.ContextVar("diagnostic", default=None)

# Withhold *all* free text in a sensitive request. A name or key can be
# transformed into a mission identifier and echoed at more than one stage.
SENSITIVE = re.compile(
    r"@|https?://|www\.|(?:[a-z]:[\\/]|/(?:home|users|tmp|mnt)/)|\\\\|"
    r"\b(?:api[_ -]?key|password|passwd|secret|bearer|authorization|token|access[_ -]?key|"
    r"private[_ -]?key|credentials?|email|phone|address|student[_ -]?id|account|"
    r"username|school|my name|call me|i am|i'm|i’m|contact me|my teacher|"
    r"discord|whatsapp|ssn|uploaded|attachment|base64|file contents?|student number|"
    r"access[_ -]?token|auth[_ -]?token|refresh[_ -]?token|client[_ -]?secret|"
    r"user[_ -]?id|full[_ -]?name|birthdate|dob|address|mobile|surname|ip address)\b|"
    r"\b\d{1,6}\s+\w+\s+(?:street|avenue|road|lane|boulevard|drive|st|rd|ave)\b|"
    r"(?<![\w.])\d{10,}\b|\+\d(?:[ ().-]?\d){8,14}\b|"
    r"(?<![\w.])(?:\d[ -]?){13,19}\b|(?:[0-9a-f]{1,4})?::|"
    r"\b(?:apikey|password|secret|auth|pwd|passphrase|key|login|cookie|session|uid|user|"
    r"name|tel|mobile|student|file|payload|data)\s*[:=]|"
    r"(?:hf_|sk-|gh[pousr]_|github_pat_|AKIA|xox[baprs]-)[\w-]+|"
    r"(?<!\d)(?:\d{1,3}\.){3}\d{1,3}(?!\d)|"
    r"(?:[\da-f]{0,4}:){3,}[\da-f:]+|::[\da-f]+|"
    r"\b\d{3}-\d{2}-\d{4}\b|(?<![\d.])(?:\+\d{1,3}[- ]?)?\(?\d{3}\)?[ .-]?\d{3}[ .-]?\d{4}\b|"
    r"(?<!\.)\b[A-Za-z0-9_-]{32,}\b|<[^>]+>|BEGIN .*? KEY|"
    r'["\x27](?:logs?|trajectory|telemetry|files?|script|exports|headers|cookies?|user_id|ip|auth|key|uid|user|accountId|clientId|sessionId|payload|stacktrace)["\x27]\s*:',
    re.I,
)
PERSON = re.compile(r"\b[A-Z][a-z]{2,} [A-Z][a-z]{2,}\b")
SAFE_NAMES = {"Solar Radiation", "Radiation Pressure", "Earth Moon", "Earth Orbit",
              "Earth Sun", "Moon Orbit", "Mars Orbit", "Low Earth", "Earth Gravity",
              "Runge Kutta", "Solar System", "Sun Synchronous", "Prince Dormand"}


def sensitive(text):
    # A model can JSON-escape the same address or secret in its response.
    text = re.sub(r"\\u([0-9a-fA-F]{4})", lambda match: chr(int(match[1], 16)), text)
    return bool(SENSITIVE.search(text) or any(
        m.group() not in SAFE_NAMES for m in PERSON.finditer(text)))


def protect(data, decrypt=False):
    """Per-user Windows DPAPI. Tests on POSIX rely on the private directory."""
    if os.name != "nt":
        return data
    import ctypes as c
    from ctypes.wintypes import DWORD

    class Blob(c.Structure):
        _fields_ = [("length", DWORD), ("data", c.c_void_p)]

    buf = c.create_string_buffer(data)
    source, dest = Blob(len(data), c.addressof(buf)), Blob()
    lib = c.windll.crypt32
    fn = lib.CryptUnprotectData if decrypt else lib.CryptProtectData
    if not fn(c.byref(source), None, None, None, None, 1, c.byref(dest)):
        raise OSError("Local data protection unavailable")
    try:
        return c.string_at(dest.data, dest.length)
    finally:
        c.windll.kernel32.LocalFree(c.c_void_p(dest.data))


class History:
    """Off on each desktop launch. Never expose this object over HTTP."""
    def __init__(self, directory=None):
        self.path = (directory or Path(os.getenv("LOCALAPPDATA") or Path.home())
                     / "OrbitLab-Diagnostics") / "examples.sqlite3"
        self.lock = threading.RLock()
        self.enabled = False
        self.pending = {}
        self.generation = 0
        self.failed = False

    @contextmanager
    def database(self):
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path, timeout=2)) as db, db:
            db.execute("PRAGMA secure_delete=ON")
            db.execute("BEGIN IMMEDIATE")
            db.execute("CREATE TABLE IF NOT EXISTS records (id TEXT PRIMARY KEY, created INTEGER, data BLOB)")
            db.execute("DELETE FROM records WHERE created <= ?", (time.time()-TTL,))
            yield db

    def enable(self, value):
        with self.lock:
            self.enabled = False
            self.pending.clear()
            self.generation += 1
            self.failed = False
            if value is True:
                with self.database():
                    protect(b"test")
                self.enabled = True
            return self.enabled

    def clear(self):
        with self.lock:
            self.pending.clear()
            self.generation += 1
            if self.path.exists():
                with self.database() as db:
                    db.execute("DELETE FROM records")
                    db.execute("PRAGMA user_version = %d" % secrets.randbelow(2147483647))

    def issue(self, original):
        with self.lock:
            if not self.enabled or not isinstance(original, str) or not original.strip():
                return None
            now = time.monotonic()
            self.pending = {k:v for k,v in self.pending.items() if v[0] > now}
            if len(self.pending) >= 16:
                return None
            with self.database() as db:
                revision = db.execute("PRAGMA user_version").fetchone()[0]
            ticket = secrets.token_hex(24)
            self.pending[ticket] = (now + 30, self.generation, revision, Example(original))
            return ticket

    def take(self, ticket):
        with self.lock:
            item = self.pending.pop(ticket, None)
            if item and self.enabled and item[0] > time.monotonic():
                return item

    def finish(self, item):
        if not item:
            return
        with self.lock:
            _, generation, revision, example = item
            if not self.enabled or self.generation != generation:
                return
            try:
                data = protect(example.encode())
                with self.database() as db:
                    if db.execute("PRAGMA user_version").fetchone()[0] != revision:
                        return
                    db.execute("INSERT INTO records VALUES (?,?,?)",
                               (secrets.token_hex(12), int(time.time()), data))
                    db.execute("DELETE FROM records WHERE rowid NOT IN "
                               "(SELECT rowid FROM records ORDER BY rowid DESC LIMIT ?)", (LIMIT,))
            except Exception:
                # Don't log inputs or fail a simulation on storage errors.
                self.failed = True

    def rows(self):
        with self.lock:
            if not self.path.exists():
                return []
            with self.database() as db:
                return [dict(id=k, created=t, example=json.loads(protect(data, True)))
                        for k,t,data in db.execute("SELECT * FROM records ORDER BY rowid DESC")]

    def export(self, selected):
        if not isinstance(selected, list) or not 1 <= len(selected) <= LIMIT:
            raise ValueError("Select examples first")
        records = [r["example"] for r in self.rows() if r["id"] in selected]
        if len(records) != len(selected):
            raise ValueError("Selection changed. Refresh first.")
        return "".join(json.dumps(r, ensure_ascii=False)+"\n" for r in records)


history = History()


class Example:
    def __init__(self, original):
        self.private = False
        self.truncated = False
        self.data = {"app":"2.3.1", "schema":"3.0" if os.getenv("ORBITLAB_V3")=="1" else "Experiment",
                     "original":self.text(original, 4096), "runs":[]}
        self.start()

    def text(self, value, limit=24000):
        if value is None:
            return None
        if not isinstance(value, str):
            value = json.dumps(value, ensure_ascii=False, allow_nan=False)
        if len(value) > limit:
            self.truncated = True
            self.private = True
            return None
        if sensitive(value):
            self.private = True
        return value

    def start(self):
        self.run = {"route":"no_interpreter", "model":None, "canonical":None, "raw":None,
                    "validated":None, "simulation":"not_run", "status":"incomplete"}
        self.data["runs"].append(self.run)

    def encode(self):
        d = self.data
        d["redacted"] = self.private
        d["omittedForSize"] = self.truncated
        statuses = {r["status"] for r in d["runs"]}
        d["status"] = next(iter(statuses)) if len(statuses)==1 else "mixed"
        if self.private:
            d["original"] = "[withheld]"
            for run in d["runs"]:
                for key in ("canonical","raw","validated","normalized"):
                    if key in run:
                        run[key] = None
        raw = json.dumps(d, ensure_ascii=False).encode()
        if len(raw) > MAX_BYTES:
            d["omittedForSize"] = True
            for run in d["runs"]:
                for key in ("raw","validated","canonical","normalized"):
                    run[key] = None
            raw = json.dumps(d, ensure_ascii=False).encode()
        return raw


def capture(**fields):
    ex = _current.get()
    if ex is None:
        return
    try:
        for key,value in fields.items():
            if key in ("canonical","raw"):
                value = ex.text(value)
            elif key in ("validated","normalized"):
                serialized = ex.text(value)
                value = json.loads(serialized) if serialized else None
            ex.run[key] = value
    except Exception:
        ex.private = True


def fallback_raw(value):
    ex = _current.get()
    if ex and ex.run["route"] == "interpreter" and not ex.run["model"] and ex.run["raw"] is None:
        capture(raw=value, model="other_interpreter")


def start_variant():
    ex = _current.get()
    if ex and ex.run["status"] != "incomplete":
        ex.start()


def model_call(prompt, model, revision, base):
    if _current.get() is None:
        return
    def version(v):
        return v if isinstance(v,str) and re.fullmatch("[a-fA-F0-9]{40}",v) else "unknown"
    capture(route="interpreter", model=model, revision=version(revision),
            baseRevision=version(base), canonical=prompt)


def complete(result):
    ex = _current.get()
    if not ex or not isinstance(result, dict):
        return
    trajectory = result.get("trajectory")
    trajectory = trajectory if isinstance(trajectory, dict) else {}
    points = trajectory.get("points")
    summary = {"samples": len(points) if isinstance(points, (list, tuple)) else 0}
    beta = result.get("beta")
    title = beta.get("title") if isinstance(beta, dict) else None
    if title in ("Entry interface", "First surface impact", "Grazing", "Near miss",
                 "Time limit before closest approach", "Escape trajectory", "Bound orbit"):
        summary["outcome"] = title
    if isinstance(result.get("control"), dict):
        summary["comparison"] = True
    flyby = result.get("transfer") or result.get("flyby") or {}
    flyby = flyby if isinstance(flyby, dict) else {}
    for field in ("altitude","altitudeKm","speed","distance"):
        v = flyby.get(field)
        if type(v) in (int,float) and abs(v) < 1e20 and math.isfinite(v):
            summary[{"altitude": "altitudeKm", "speed": "speedKmS", "distance": "distanceKm"}.get(field,field)] = v
    capture(status="success", simulation="cached" if result.get("fromCache") else "completed",
            summary=summary, validated=result.get("experiment"))


def failure(exc):
    if not _current.get():
        return
    from .orchestrator.errors import PipelineError
    if isinstance(exc, PipelineError):
        stage, code = exc.stage, exc.code
    else:
        stage, code = "setup","internal_error"
    if code not in ("needs_clarification", "extraction_error", "extractor_unavailable",
                    "interpreter_unavailable", "interpreter_mismatch", "schema_error",
                    "validation_failed", "compile_error", "gmat_run_error", "gmat_timeout",
                    "epoch_conflict", "parse_error", "explainer_error"):
        code = "internal_error"
    if stage not in ("extract","interpret","verify","validate","compile","simulate","parse","setup"):
        stage = "unknown"
    if code == "interpreter_unavailable" and _current.get().run.get("replyRejected"):
        # The private clients reject bad JSON and request mismatches at their boundary.
        code = "model_output_rejected"
    capture(status="clarification" if code=="needs_clarification" else "failed",
            stage=stage, error=code)
    if code == "needs_clarification":
        known = {"mass", "masskg", "drymasskg", "inclination", "duration", "durationsecs",
                 "altitude", "altitudekm", "centralbody", "epoch", "initialorbit", "spacecraftmasskg",
                 "orbit", "mass_kg", "duration_seconds", "ground-station coordinates",
                 "valid utc start date and time", "burn trigger and vector"}
        missing = getattr(exc, "missing", None)
        if isinstance(missing, (list, tuple)):
            capture(missing=[v for v in missing if isinstance(v, str) and v.lower() in known][:12])
    if stage in ("simulate","parse"):
        capture(simulation="failed")


async def observe(request: Request):
    """A one-use capability from the trusted WebView, never an HTTP opt-in.
    FastAPI request-scoped dependencies outlive the background job.
    """
    item = history.take(request.headers.get("X-OrbitLab-Example"))
    if not item:
        yield
        return
    ex = item[-1]
    token = _current.set(ex)
    ex.data["request"] = request.url.path.rsplit("/",1)[-1]
    try:
        yield
    except Exception as err:
        if (ex.data["request"] == "followups" and request.headers.get("X-OrbitLab-Retry") == "1"
                and getattr(err, "status_code", None) == 422):
            # The desktop re-submits this as an ordinary experiment.
            item = None
        else:
            capture(status="blocked", stage="setup", error="request_rejected")
        raise
    finally:
        if item and ex.run["status"] == "incomplete":
            capture(status="failed", stage="setup", error="incomplete_request")
        _current.reset(token)
        history.finish(item)

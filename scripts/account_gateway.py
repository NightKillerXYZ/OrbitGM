"""Private, separately hosted FastAPI entry point. Never mount in the desktop API."""
import hashlib
import json
import os
import re
import sqlite3
import time
from contextlib import closing
from pathlib import Path

import httpx
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse

from orbitlab_backend.desktop_account import CLIENT_ID, ISSUER


class ClerkVerifier:
    def __init__(self, secret, transport=None):
        self.secret = secret
        self.transport = transport

    async def verify(self, token, audience):
        if not self.secret:
            raise HTTPException(503, "Account verification unavailable")
        async with httpx.AsyncClient(transport=self.transport, trust_env=False, timeout=10) as client:
            try:
                check = await client.post("https://api.clerk.com/v1/oauth_applications/access_tokens/verify",
                                          headers={"Authorization": "Bearer " + self.secret},
                                          json={"access_token": token})
                if check.status_code in (400, 401, 403, 404, 422):
                    raise HTTPException(401, "Invalid account token")
                data = check.raise_for_status().json()
                subject = data.get("subject")
                scopes = data.get("scopes")
                if (data.get("client_id") != CLIENT_ID or not re.fullmatch(r"user_\w+", subject or "")
                        or data.get("revoked") is not False or data.get("expired") is not False
                        or float(data.get("expiration") or 0) <= time.time()
                        or not isinstance(scopes, list) or not {"openid", "email"}.issubset(scopes)
                        or data.get("act") or data.get("aud") != [audience]):
                    raise HTTPException(401, "Invalid account token")
                # Independently bind the verified subject to this specific Clerk instance.
                result = await client.get(ISSUER + "/oauth/userinfo", headers={"Authorization": "Bearer " + token})
                if result.status_code in (401, 403):
                    raise HTTPException(401, "Sign in again")
                profile = result.raise_for_status().json()
                if profile.get("sub") != subject or profile.get("email_verified") is not True:
                    raise HTTPException(403, "Verified account required")
                return subject
            except (httpx.HTTPError, TypeError, ValueError, AttributeError):
                raise HTTPException(503, "Verification unavailable") from None


class Budget:
    """One persistent SQLite file shared by all workers of a single gateway host."""
    def __init__(self, path, per_user=50, total=0, *, overrides=None, daily=None, owner=None, clock=time.time):
        self.path, self.per_user, self.total = path, per_user, total
        self.overrides = {} if overrides is None else overrides
        self.daily, self.clock = daily, clock
        if owner is not None and not re.fullmatch(r"user_[A-Za-z0-9]+", owner):
            raise ValueError("Expected one verified Clerk user ID for the server owner")
        self.owner = owner
        if not isinstance(self.overrides, dict) or any(
                not re.fullmatch(r"user_\w+", uid) for uid in self.overrides):
            raise ValueError("Expected a mapping of Clerk user IDs to weekly limits")
        limits = [per_user, total, *self.overrides.values()]
        if daily is not None:
            limits.append(daily)
        if any(type(n) is not int or n < 0 for n in limits):
            raise ValueError("Request limits must be nonnegative integers")

    @classmethod
    def configured(cls, path):
        daily = os.getenv("ORBITLAB_USER_DAILY")
        # Only this standalone server reads the private development host setting.
        # An explicitly empty server variable disables the file fallback.
        owner = os.getenv("ORBITLAB_OWNER_CLERK_ID")
        if owner is None:
            try:
                owner = (Path.home() / ".orbitlab-gateway" / "development-owner-id").read_text(
                    encoding="ascii").strip()
            except FileNotFoundError:
                pass
        return cls(path, int(os.getenv("ORBITLAB_USER_WEEKLY", "50")),
                   int(os.getenv("ORBITLAB_TOTAL_DAILY", "0")),
                   owner=owner or None,
                   overrides=json.loads(os.getenv("ORBITLAB_WEEKLY_OVERRIDES", "{}")),
                   daily=int(daily) if daily is not None else None)

    def reserve(self, subject):
        return self._usage(subject, True)

    def allowance(self, subject):
        return self._usage(subject, False)

    def _usage(self, subject, reserve):
        key = hashlib.sha256(subject.encode()).hexdigest()
        limit = self.overrides.get(subject, self.per_user)
        # A server-side, exact subject match only. An explicit zero override still blocks.
        unlimited = self.owner is not None and subject == self.owner and self.overrides.get(subject) != 0
        with closing(sqlite3.connect(self.path, timeout=5)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            # Read the time after acquiring the lock, including across a reset.
            day = int(self.clock() // 86400)
            monday = day - (day + 3) % 7  # Unix day zero was a Thursday.
            db.execute("CREATE TABLE IF NOT EXISTS usage(day INTEGER, uid TEXT PRIMARY KEY, calls INTEGER)")
            if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='weekly'").fetchone():
                db.execute("CREATE TABLE weekly(monday INTEGER, uid TEXT PRIMARY KEY, calls INTEGER)")
                # Carry over any still-retained daily account counts on the first upgrade.
                db.execute("INSERT INTO weekly SELECT ?,uid,calls FROM usage WHERE day>=? AND uid!='global'",
                           (monday, monday))
            db.execute("DELETE FROM weekly WHERE monday < ?", (monday,))
            db.execute("DELETE FROM usage WHERE day < ?", (day,))
            daily = dict(db.execute("SELECT uid,calls FROM usage WHERE uid IN ('global',?)", (key,)))
            row = db.execute("SELECT calls FROM weekly WHERE uid=?", (key,)).fetchone()
            used = row[0] if row else 0
            account_blocked = (self.daily is not None and daily.get(key, 0) >= self.daily
                               and (not unlimited or self.daily == 0))
            daily_blocked = daily.get("global", 0) >= self.total or account_blocked
            if reserve:
                if not unlimited and used >= limit:
                    raise HTTPException(429, "Weekly allowance reached")
                if daily_blocked:
                    raise HTTPException(429, "Daily limit reached")
                db.executemany("INSERT INTO usage VALUES(?,?,1) "
                               "ON CONFLICT(uid) DO UPDATE SET calls=calls+1",
                               [(day, "global"), (day, key)])
                db.execute("INSERT INTO weekly VALUES(?,?,1) ON CONFLICT(uid) DO UPDATE SET calls=calls+1",
                           (monday, key))
                return
            if unlimited:
                return {"unlimited": True, "dailyBlocked": daily_blocked}
            return {"unlimited": False, "limit": limit, "remaining": max(0, limit - used),
                    "resetAt": (monday + 7) * 86400, "dailyBlocked": daily_blocked}


def create_gateway(*, verifier=None, budget=None, invoke=None, audience=None):
    # No public route, paid model or database is started by importing this module.
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    verifier = verifier or ClerkVerifier(os.getenv("CLERK_SECRET_KEY"))
    audience = audience or os.getenv("ORBITLAB_ACCOUNT_GATEWAY", "").rstrip("/")
    if budget is None:
        path = os.getenv("ORBITLAB_QUOTA_DB", "")
        if Path(path).is_absolute():
            budget = Budget.configured(path)

    async def verified_subject(authorization):
        if not re.fullmatch(r"Bearer [!-~]{1,8192}", authorization):
            raise HTTPException(401, "Sign in required")
        if not budget or budget.total <= 0 or not audience.startswith("https://"):
            raise HTTPException(503, "Hosting disabled")
        return await verifier.verify(authorization[7:], audience)

    @app.get("/allowance")
    async def allowance(authorization: str = Header(default="")):
        subject = await verified_subject(authorization)
        try:
            info = await run_in_threadpool(budget.allowance, subject)
        except sqlite3.Error:
            raise HTTPException(503, "Allowance unavailable") from None
        return JSONResponse(info, headers={"Cache-Control": "private, no-store"})

    @app.post("/interpret")
    async def interpret(request: Request, authorization: str = Header(default="")):
        subject = await verified_subject(authorization)
        raw = bytearray()
        async for chunk in request.stream():
            if len(raw) + len(chunk) > 40000:
                raise HTTPException(413, "Request too large")
            raw.extend(chunk)
        try:
            body = json.loads(raw)
        except (ValueError, RecursionError):
            raise HTTPException(400, "Invalid JSON") from None
        if (not isinstance(body, dict) or set(body) != {"prompt"} or not isinstance(body["prompt"], str)
                or not body["prompt"].strip() or len(body["prompt"]) > 6000):
            raise HTTPException(400, "Only a short OrbitLab prompt is accepted")
        try:
            from orbitlab_core.mission_v3 import SYSTEM, check_hosted_orbit
            try:
                check_hosted_orbit(body["prompt"])
            except Exception:
                raise HTTPException(422, "Expected a supported prepared orbit") from None
            model = invoke
            if model is None:
                from orbitlab_backend.clients.private_patch import settings
                import modal
                name, _, _ = settings()
                remote = modal.Cls.from_name(name, "Interpreter",
                                             environment_name=os.getenv("ORBITLAB_MODAL_ENVIRONMENT", "main"))
                model = remote().interpret.remote
            await run_in_threadpool(budget.reserve, subject)
            # Charge before inference. Never retry a paid request automatically.
            result = await run_in_threadpool(model, SYSTEM, body["prompt"])
            return {k: result[k] for k in ("output", "commit", "base", "prompt_sha256")}
        except HTTPException:
            raise
        except Exception:
            raise HTTPException(503, "Hosted AI unavailable") from None

    return app

"""Clerk public OAuth client for the Windows app. No credentials in the WebView."""
import hashlib
import os
import re
import secrets
import threading
import time
import webbrowser
from urllib.parse import urlencode, urlsplit

import httpx

# Public development registration. No OAuth secret or backend key in the desktop app.
ISSUER = "https://national-chicken-871.clerk.accounts.dev"
VERIFY = "https://national-chicken-871.accounts.dev/device"
CLIENT_ID = "QDYIgkrCH1iYmzij"
GRANT = "urn:ietf:params:oauth:grant-type:device_code"


def gateway_url():
    url = os.getenv("ORBITLAB_ACCOUNT_GATEWAY", "").rstrip("/")
    try:
        parsed = urlsplit(url)
        _ = parsed.port
    except ValueError:
        return ""
    if (os.getenv("ORBITLAB_PATCH_REVISION") and os.getenv("ORBITLAB_PATCH_BASE_REVISION")
            and parsed.scheme == "https" and parsed.hostname and not parsed.username
            and not parsed.password and not parsed.query and not parsed.fragment):
        return url
    return ""


class DesktopSession:
    """One process, one browser authorization at a time. Never persist refresh tokens."""

    def __init__(self, transport=None, browser=webbrowser.open, clock=time.monotonic):
        self.lock = threading.RLock()
        self.clock, self.browser = clock, browser
        self.http = httpx.Client(transport=transport, timeout=10, trust_env=False)
        self.tickets = {}
        self._clear()

    def _clear(self):
        self.token = self.device = self.code = self.message = ""
        self.hosted = False
        self.until = 0
        self.tickets.clear()

    def _expire(self):
        if (self.device or self.token) and self.clock() >= self.until:
            self._clear()
            self.message = "Sign-in expired. Sign in again to use hosted AI."

    def _state(self):
        self._expire()
        return dict(signedIn=bool(self.token), code=self.code, url=VERIFY if self.code else "",
                    hosted=self.hosted, available=bool(gateway_url()), message=self.message)

    def _start(self):
        params = {"client_id": CLIENT_ID, "scope": "openid email"}
        if gateway_url():
            params["resource"] = gateway_url()
        data = self.http.post(ISSUER + "/oauth/device_authorization", data=params).raise_for_status().json()
        if data["verification_uri"] != VERIFY or not re.fullmatch("[A-Za-z0-9-]{4,32}", data["user_code"]):
            raise ValueError("Unexpected verification page")
        self.interval = max(5, int(data.get("interval", 5)))
        self.next_poll = self.clock() + self.interval
        self.until = self.clock() + min(900, int(data["expires_in"]))
        self.device, self.code = data["device_code"], data["user_code"]
        self.message = ""
        # Only the short code leaves this process. No browser-supplied redirects.
        self.browser(VERIFY + "?" + urlencode({"user_code": self.code}))

    def _poll(self):
        if not self.device or self.clock() < self.next_poll:
            return
        self.next_poll = self.clock() + self.interval
        response = self.http.post(ISSUER + "/oauth/token", data={
            "client_id": CLIENT_ID, "grant_type": GRANT, "device_code": self.device})
        result = response.json()
        if result.get("error") in ("authorization_pending", "slow_down"):
            if result["error"] == "slow_down":
                self.interval += 5
            self.next_poll = self.clock() + self.interval
            return
        if not response.is_success:
            self._clear()
            self.message = "Sign-in declined or expired. You can keep working locally."
            return
        self._clear()
        token = result["access_token"]
        expires = min(3600, int(result["expires_in"]))
        user = self.http.get(ISSUER + "/oauth/userinfo",
                             headers={"Authorization": "Bearer " + token}).raise_for_status().json()
        if not user.get("sub") or user.get("email_verified") is not True:
            self.message = "Verify your primary email in Clerk, then sign in again."
            self._revoke(token)
            return
        self.token = token
        self.until = self.clock() + expires - 10

    def _revoke(self, token):
        response = self.http.post(ISSUER + "/oauth/token/revoke",
                                  data={"client_id": CLIENT_ID, "token": token})
        if not response.is_success:
            self.message = "Signed out here. Clerk could not confirm token revocation."

    def control(self, action):
        with self.lock:
            self._expire()
            try:
                if action == "start" and not (self.device or self.token):
                    self._start()
                elif action == "poll":
                    self._poll()
                elif action in ("cancel", "logout"):
                    token = self.token
                    self._clear()
                    if token:
                        self._revoke(token)
                elif action == "local":
                    self.hosted = False
                    self.tickets.clear()
                elif action == "hosted":
                    self.hosted = bool(self.token and gateway_url())
            except Exception:
                self._clear()
                self.message = ("Signed out here. Remote revocation could not be confirmed."
                                if action == "logout" else "Could not complete Clerk sign-in. Try again.")
            return self._state()

    def allowance(self):
        with self.lock:
            self._expire()
            url, token = gateway_url(), self.token
        if not url or not token:
            return None
        try:
            response = self.http.get(url + "/allowance", timeout=6,
                                     headers={"Authorization": "Bearer " + token})
            data = response.raise_for_status().json()
            if type(data["dailyBlocked"]) is not bool or type(data["unlimited"]) is not bool:
                return None
            info = dict(unlimited=data["unlimited"], dailyBlocked=data["dailyBlocked"])
            if not info["unlimited"]:
                limit, left, reset = data["limit"], data["remaining"], data["resetAt"]
                if (not all(type(v) is int for v in (limit, left, reset))
                        or not 0 <= left <= limit or not 0 < reset < 253402300800):
                    return None
                info.update(limit=limit, remaining=left, resetAt=reset)
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            return None
        with self.lock:
            self._expire()
            if token != self.token:
                return None
            return info

    def issue(self, text):
        # Short-lived, single-use capability for one normal chat submission.
        with self.lock:
            self._expire()
            if not self.hosted or not isinstance(text, str) or len(text) > 32000:
                return None
            now = self.clock()
            self.tickets = {k: v for k, v in self.tickets.items() if v[0] > now}
            if len(self.tickets) >= 16:
                return None
            key = secrets.token_urlsafe()
            self.tickets[key] = (now + 30, hashlib.sha256(text.encode()).digest())
            return key

    def consume(self, key, text):
        with self.lock:
            self._expire()
            item = self.tickets.pop(key, None)
            if (self.hosted and item and item[0] > self.clock()
                    and item[1] == hashlib.sha256(text.encode()).digest()):
                from .clients.account_interpreter import AccountInterpreter
                return AccountInterpreter(self, self.token)
        return None

    def active(self, token):
        with self.lock:
            self._expire()
            return self.hosted and self.token == token


session = DesktopSession()

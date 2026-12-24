"""No real login, external network, model call or user history needed."""
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import Mock, patch
from urllib.parse import parse_qs

import httpx
from fastapi import HTTPException
from fastapi.testclient import TestClient
from scripts.desktop_app import DesktopExports
from scripts.account_gateway import Budget, ClerkVerifier, create_gateway
from orbitlab_backend.desktop_account import DesktopSession, CLIENT_ID, ISSUER, VERIFY

URL = "https://accounts.example.invalid"
ENV = {"ORBITLAB_ACCOUNT_GATEWAY": URL, "ORBITLAB_PATCH_REVISION": "a"*40,
       "ORBITLAB_PATCH_BASE_REVISION": "b"*40, "ORBITLAB_V3": "1",
       "ORBITLAB_PRIVATE_PATCH": "0", "ORBITLAB_DEMO_MODE": "true"}
PROMPT = "Simulate a 500 kg satellite in a circular Earth orbit at 500 km altitude for 90 minutes."


class Account(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, ENV))
        self.clock = 0
        self.responses = []
        self.browser = Mock()
        self.session = DesktopSession(httpx.MockTransport(self.respond), self.browser, lambda: self.clock)
        self.addCleanup(self.session.http.close)
        self.calls = []
        self.verified = True

    def respond(self, request):
        path = request.url.path
        self.calls.append(path)
        self.assertEqual(str(request.url), ISSUER + path)
        if path == "/oauth/device_authorization":
            self.assertEqual(parse_qs(request.content.decode()), {
                "client_id": [CLIENT_ID], "scope": ["openid email"], "resource": [URL]})
            return httpx.Response(200, json=dict(device_code="only-python", user_code="ABCD-1234",
                                                 verification_uri=VERIFY, expires_in=600, interval=5))
        if path == "/oauth/token":
            if self.responses:
                return httpx.Response(400, json={"error": self.responses.pop(0)})
            return httpx.Response(200, json={"access_token":"private-access", "expires_in":600,
                                             "refresh_token":"never-stored"})
        if path == "/oauth/userinfo":
            return httpx.Response(200, json={"email_verified": self.verified, "sub":"user_one"})
        if path == "/oauth/token/revoke":
            return httpx.Response(200)
        self.fail("unexpected request")

    def login(self):
        state = self.session.control("start")
        self.assertEqual(state["code"], "ABCD-1234")
        self.assertNotIn("only-python", str(state))
        self.browser.assert_called_once_with(VERIFY + "?user_code=ABCD-1234")
        self.clock += 5
        return self.session.control("poll")

    def test_sign_in_opt_in_sign_out(self):
        self.assertIsNone(self.session.issue(PROMPT))
        self.assertFalse(self.calls)
        state = self.login()
        self.assertTrue(state["signedIn"])
        self.assertNotIn("private-access", str(state))
        self.assertNotIn("never-stored", str(vars(self.session)))
        self.assertIsNone(self.session.issue(PROMPT))
        self.session.control("hosted")
        ticket = self.session.issue(PROMPT)
        self.assertIsNone(self.session.consume(ticket, "other"))
        interpreter = self.session.consume(self.session.issue(PROMPT), PROMPT)
        self.assertTrue(interpreter.account_hosted)
        key = self.session.issue(PROMPT)
        self.assertFalse(self.session.control("logout")["signedIn"])
        self.assertIsNone(self.session.consume(key, PROMPT))
        self.assertFalse(self.session.active(interpreter.token))
        self.assertEqual(self.calls[-1], "/oauth/token/revoke")

    def test_device_poll_backoff_and_expiry(self):
        self.responses = ["authorization_pending", "slow_down"]
        self.login()
        for t in (6, 10, 19, 20):
            self.clock = t
            self.session.control("poll")
        self.assertEqual(self.calls.count("/oauth/token"), 3)
        self.assertTrue(self.session.control("hosted")["hosted"])
        key = self.session.issue(PROMPT)
        self.clock = 60
        self.assertIsNone(self.session.consume(key, PROMPT))
        self.clock = 650
        self.assertFalse(self.session.control("state")["signedIn"])

    def test_cancel_and_denial(self):
        self.session.control("start")
        self.session.control("cancel")
        self.clock = 10
        self.assertFalse(self.session.control("poll")["signedIn"])
        self.assertNotIn("/oauth/token", self.calls)
        self.responses = ["access_denied"]
        self.session.control("start")
        self.clock = 15
        self.assertFalse(self.session.control("poll")["code"])

    def test_unverified(self):
        self.verified = False
        self.assertFalse(self.login()["signedIn"])
        self.assertFalse(self.session.control("hosted")["hosted"])

    def test_disabled_without_explicit_configuration(self):
        for url in ("", "http://example.invalid", "https://user@host.invalid", "https://["):
            with patch.dict(os.environ, {"ORBITLAB_ACCOUNT_GATEWAY":url}):
                self.assertFalse(self.session.control("state")["available"])

    def test_allowance_bridge(self):
        self.assertIsNone(self.session.allowance())
        self.login()
        body = dict(unlimited=False, dailyBlocked=False, remaining=43, limit=50, resetAt=2000000000)
        with patch.object(self.session.http, "get") as get:
            get.return_value.raise_for_status.return_value.json.side_effect = lambda: body
            self.assertEqual(self.session.allowance(),body)
            self.assertEqual(get.call_args.args[0], URL + "/allowance")
            body = {"unlimited":True, "dailyBlocked":False, "private":"hidden"}
            self.assertEqual(self.session.allowance(), {"unlimited":True, "dailyBlocked":False})
            body = {"unlimited":"true","dailyBlocked":False}
            self.assertIsNone(self.session.allowance())
            self.session.control("logout")
            self.assertIsNone(self.session.allowance())
            self.assertEqual(get.call_count,3)

    def test_trusted_page_only(self):
        bridge = DesktopExports("http://127.0.0.1:8010")
        win = Mock()
        bridge._bind(win)
        win.get_current_url.return_value = "https://external.invalid/"
        self.assertIsNone(bridge.account_control("start"))
        self.assertIsNone(bridge.account_ticket("text"))
        self.assertIsNone(bridge.account_allowance())

    @unittest.skipUnless(os.getenv("ORBITLAB_ACCOUNT_GMAT_TEST") == "1", "requires local GMAT")
    def test_signed_in_local_run_and_reopen_are_free(self):
        from orbitlab_backend.api.app import app
        from orbitlab_backend.local_history import LocalHistory
        self.login()
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch("orbitlab_backend.desktop_account.session", self.session))
        self.enterContext(patch("orbitlab_backend.local_history.history", LocalHistory(root)))
        hosted = self.enterContext(patch("orbitlab_backend.clients.account_interpreter.AccountInterpreter.interpret_prompt"))
        client = self.enterContext(TestClient(app, client=("127.0.0.1", 1000)))
        bridge = DesktopExports("http://127.0.0.1:8010", "/orbit/")
        win = Mock()
        win.get_current_url.return_value = "http://127.0.0.1:8010/orbit/"
        bridge._bind(win)
        self.assertIsNone(bridge.account_ticket(PROMPT))
        jid = client.post("/api/experiments", json={"text":PROMPT}).json()["id"]
        result = client.get("/api/experiments/" + jid).json()["result"]
        self.assertEqual(result["mode"],"demo")
        self.assertTrue(result["trajectory"]["points"])
        bridge.history_control("enable")
        self.assertEqual(bridge.history_save(dict(prompt=PROMPT, result=result)), "saved")
        key = bridge.history_control("review")["items"][0]["id"]
        self.assertTrue(bridge.account_control("hosted")["hosted"])
        self.assertEqual(bridge.history_open(key)["result"]["trajectory"], result["trajectory"])
        hosted.assert_not_called()
        self.assertFalse(self.session.tickets)
        self.assertNotIn("/interpret", self.calls)

    def test_flyby_messages_and_local_route_with_hosted_selected(self):
        from orbitlab_backend.api.app import app
        from orbitlab_backend.api import transfers_v3
        self.login()
        self.session.control("hosted")
        self.enterContext(patch("orbitlab_backend.desktop_account.session", self.session))
        client = self.enterContext(TestClient(app, client=("127.0.0.1", 1000)))
        model = self.enterContext(patch("orbitlab_backend.clients.account_interpreter.AccountInterpreter.interpret_prompt"))
        execute = self.enterContext(patch.object(transfers_v3, "execute", return_value={"transfer":{}}))

        def send(text):
            response = client.post("/api/experiments", json={"text":text},
                                   headers={"X-OrbitLab-Hosted":self.session.issue(text)})
            self.assertEqual(response.status_code, 200)
            return client.get("/api/experiments/" + response.json()["id"]).json()

        base = "Earth to Neptune flyby, depart 2028-05-19, mass 900 kg, 400 km parking orbit"
        for query, reason in (
            (base.replace("400 km","4192 km"), "4,192 km"),
            ("Earth to Neptune flyby with a 4,192 km parking orbit", "4,192 km"),
            ("Fly-by of Neptune from Earth, parking altitude: 4192000 m", "4,192,000 m"),
            (base.replace("2028-05-19","2030-09-30"), "2030-09-30"),
            (base.replace("900 kg","100 g"), "100 g"),
            (base + ", inclination 18 degrees", "inclination"),
            (base.replace("flyby","capture"), "capture"),
        ):
            with self.subTest(query=query):
                job = send(query)
                msg = job["error"]["message"]
                self.assertIn("Reviewed local preset",msg)
                self.assertIn(reason,msg)
                if "parking" in query and "192" in query:
                    self.assertIn("400 km",msg)
                self.assertIn("No AI request",msg)
                execute.assert_not_called()
        accepted = send(base)
        self.assertEqual(accepted["result"]["interpretationRoute"],"local_preset")
        self.assertEqual(execute.await_args.args[0].kg(),900)
        execute.assert_awaited_once()
        model.assert_not_called()

    def test_unsupported_prepared_input_stops_before_http(self):
        import asyncio
        from orbitlab_backend.orchestrator.errors import PipelineError
        self.login()
        self.session.control("hosted")
        interpreter = self.session.consume(self.session.issue(PROMPT), PROMPT)
        with patch("orbitlab_backend.clients.account_interpreter.httpx.AsyncClient") as remote:
            with self.assertRaises(PipelineError) as error:
                asyncio.run(interpreter.interpret_prompt("Earth to Neptune flyby, 4192 km parking orbit"))
            self.assertEqual(error.exception.code, "unsupported_setup")
            remote.assert_not_called()

    def test_desktop_route_and_replay(self):
        from orbitlab_backend.api.app import app
        from orbitlab_core.mission_v3 import orbit_request
        from orbitlab_backend.clients import account_interpreter
        from orbitlab_backend.orchestrator.errors import InterpreterUnavailable
        self.login()
        self.session.control("hosted")
        client = self.enterContext(TestClient(app, client=("127.0.0.1", 1000)))
        self.enterContext(patch("orbitlab_backend.desktop_account.session", self.session))
        calls = []

        def model(req):
            calls.append(req)
            prompt = json.loads(req.content)["prompt"]
            return httpx.Response(200, json=dict(output=json.dumps(orbit_request(prompt)), commit="a"*40,
                                                 base="b"*40, prompt_sha256=hashlib.sha256(prompt.encode()).hexdigest()))
        real = httpx.AsyncClient
        self.enterContext(patch.object(account_interpreter, "httpx", Mock(
            AsyncClient=lambda **kw: real(transport=httpx.MockTransport(model), **kw))))
        live_gmat = os.getenv("ORBITLAB_ACCOUNT_GMAT_TEST") == "1"
        if not live_gmat:
            verify = self.enterContext(patch("orbitlab_backend.orchestrator.pipeline.verify_experiment",
                                              side_effect=InterpreterUnavailable("offline-test-stop")))
        headers = {"X-OrbitLab-Hosted": self.session.issue(PROMPT)}
        res = client.post("/api/experiments", json={"text":PROMPT}, headers=headers)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(len(calls), 1)
        self.assertEqual(str(calls[0].url), URL + "/interpret")
        if live_gmat:
            result = client.get("/api/experiments/" + res.json()["id"]).json()
            self.assertEqual(result["status"], "success", result.get("error", {}).get("code"))
            self.assertEqual(result["result"]["mode"], "hosted")
            self.assertTrue(result["result"]["trajectory"]["points"])
        else:
            self.assertTrue(verify.called)
        self.assertEqual(client.post("/api/experiments", json={"text":PROMPT}, headers=headers).status_code,401)
        self.assertEqual(len(calls), 1)


class Gateway(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.path = Path(folder)/"quota.sqlite"
        self.budget = Budget(self.path, 2, 3)
        from orbitlab_backend.frontstep.extractor import FrontStepExtractor
        self.prepared = FrontStepExtractor().process_sync(PROMPT).prompt
        self.subject = "user_one"
        self.token = dict(client_id=CLIENT_ID, scopes=["email","openid"], aud=[URL],
                          revoked=False, expired=False, expiration=time.time()+600)
        self.user = {"email_verified":True}
        self.model = Mock(return_value=dict(output="{}", base="b", commit="a", prompt_sha256="hash",
                                            debug="do not leak"))
        verifier = ClerkVerifier("fake-server-key", httpx.MockTransport(self.clerk))
        self.client = self.enterContext(TestClient(create_gateway(verifier=verifier, budget=self.budget,
                                                    invoke=self.model, audience=URL)))

    def clerk(self, req):
        if req.url.host == "api.clerk.com":
            self.assertEqual(req.headers["authorization"], "Bearer fake-server-key")
            return httpx.Response(200, json={"subject":self.subject, **self.token})
        self.assertEqual(str(req.url), ISSUER + "/oauth/userinfo")
        self.assertEqual(req.headers["authorization"], "Bearer synthetic")
        return httpx.Response(200, json={"sub":self.subject, **self.user})

    def submit(self, **extra):
        return self.client.post("/interpret", json={"prompt":self.prepared, **extra},
                                headers={"Authorization":"Bearer synthetic"})

    def test_reject_before_inference(self):
        self.assertEqual(self.client.post("/interpret").status_code, 401)
        for attr, value in (("client_id","different"), ("aud",[]), ("aud",["other"]), ("expired", True),
                            ("expiration",0), ("revoked",True), ("scopes",["openid"]), ("act",{"sub":"other"})):
            with patch.dict(self.token, {attr:value}):
                self.assertEqual(self.submit().status_code, 401)
        for change in ({"email_verified":False}, {"email_verified":"false"}, {"sub":"user_other"}):
            with patch.dict(self.user, change):
                self.assertEqual(self.submit().status_code, 403)
        self.assertEqual(self.submit(user_id="user_other").status_code,400)
        self.budget.total = 0
        self.assertEqual(self.submit().status_code,503)
        self.model.assert_not_called()
        self.assertFalse(self.path.exists())

    def test_gateway_rejects_transfer_and_invalid_orbit_before_reserving(self):
        for text in ("Earth to Neptune flyby, preset", self.prepared + " Now capture Neptune.",
                     self.prepared.replace("seconds using", "fortnights using"),
                     self.prepared.replace("RungeKutta89", "UnsupportedIntegrator"),
                     self.prepared.replace("eccentricity 0,", "eccentricity 2,")):
            self.assertNotEqual(text,self.prepared)
            self.assertEqual(self.submit(prompt=text).status_code,422)
        self.model.assert_not_called()
        self.assertEqual(self.balance().json()["remaining"],2)
        self.assertEqual(self.submit().status_code,200)
        self.assertEqual(self.balance().json()["remaining"],1)
        self.model.assert_called_once()

    def test_quota_and_failed_call(self):
        self.model.side_effect = RuntimeError("sensitive details")
        response = self.submit()
        self.assertEqual(response.status_code,503)
        self.assertNotIn("sensitive",response.text)
        self.model.side_effect = None
        result = self.submit()
        self.assertEqual(result.status_code,200)
        self.assertNotIn("debug",result.json())
        self.assertEqual(self.submit().status_code,429)
        self.subject = "user_two"
        self.assertEqual(self.submit().status_code,200)
        self.assertEqual(self.submit().status_code,429)
        self.assertEqual(self.model.call_count,3)

    def balance(self):
        return self.client.get("/allowance", headers={"Authorization":"Bearer synthetic"})

    def test_weekly_default_reset_and_account_isolation(self):
        # Sunday 23:59:59 UTC, one second before 2024-01-01.
        instant = 1704067199
        self.budget.clock = lambda: instant
        self.budget.total = 200
        self.budget.per_user = Budget(self.path).per_user
        first = self.balance()
        self.assertIn("no-store", first.headers["cache-control"])
        self.assertEqual(first.json(), dict(limit=50, remaining=50, resetAt=1704067200,
                                            dailyBlocked=False, unlimited=False))
        self.assertEqual(self.balance().json(), first.json())
        self.model.assert_not_called()
        for i in range(49):
            self.assertEqual(self.submit().status_code, 200)
        self.assertEqual(self.balance().json()["remaining"], 1)
        self.assertEqual(self.submit().status_code, 200)
        self.assertEqual(self.balance().json()["remaining"], 0)
        self.assertEqual(self.submit().status_code, 429)
        self.assertEqual(self.model.call_count, 50)
        self.subject = "user_two"
        self.assertEqual(self.balance().json()["remaining"], 50)
        self.subject = "user_one"
        instant += 1
        self.assertEqual(self.balance().json()["remaining"], 50)
        self.assertEqual(self.balance().json()["resetAt"], instant + 7 * 86400)
        self.assertEqual(self.submit().status_code, 200)
        instant += 86400
        self.assertEqual(self.balance().json()["remaining"], 49)
        self.assertEqual(self.model.call_count, 51)

    def test_only_verified_owner_exempt_and_global_cap_applies(self):
        self.budget.owner = "user_one"
        self.budget.per_user = 1
        self.assertEqual(self.balance().json(), {"unlimited":True, "dailyBlocked":False})
        with patch.dict(self.user, {"email_verified":False}):
            self.assertEqual(self.balance().status_code,403)
            self.assertEqual(self.submit().status_code,403)
        with patch.dict(self.token, {"revoked":True}):
            self.assertEqual(self.balance().status_code,401)
            self.assertEqual(self.submit().status_code,401)
        self.assertEqual(self.client.get("/allowance").status_code,401)
        self.model.assert_not_called()
        self.subject = "user_One"
        self.assertFalse(self.balance().json()["unlimited"])
        self.assertEqual(self.submit(unlimited=True).status_code,400)
        self.assertEqual(self.submit().status_code,200)
        self.assertEqual(self.submit().status_code,429)
        self.subject = "user_one"
        self.assertEqual(self.submit().status_code,200)
        self.assertEqual(self.submit().status_code,200)
        self.assertTrue(self.balance().json()["dailyBlocked"])
        self.assertEqual(self.submit().status_code,429)
        self.assertEqual(self.model.call_count,3)

    def test_config_and_legacy_daily_limit(self):
        with patch.dict(os.environ, {"ORBITLAB_TOTAL_DAILY":"3", "ORBITLAB_USER_DAILY":"1",
                                     "ORBITLAB_USER_WEEKLY":"24", "ORBITLAB_OWNER_CLERK_ID":"user_owner",
                                     "ORBITLAB_WEEKLY_OVERRIDES":'{"user_one":8,"user_two":0}'}):
            budget = Budget.configured(self.path)
        budget.clock = lambda: 1704067200
        self.assertEqual(budget.allowance("user_one")["limit"],8)
        self.assertEqual(budget.allowance("user_three")["limit"],24)
        self.assertTrue(budget.allowance("user_owner")["unlimited"])
        with self.assertRaises(HTTPException):
            budget.reserve("user_two")
        budget.reserve("user_one")
        self.assertTrue(budget.allowance("user_one")["dailyBlocked"])
        with self.assertRaises(HTTPException):
            budget.reserve("user_one")
        budget.clock = lambda: 1704153600
        self.assertFalse(budget.allowance("user_one")["dailyBlocked"])
        self.assertEqual(budget.allowance("user_one")["remaining"],7)
        with self.assertRaises(ValueError):
            Budget(self.path, overrides={"user_one":True})
        with self.assertRaises(ValueError):
            Budget(self.path, owner="owner@example.invalid")

    def test_private_gateway_configuration_and_revocation(self):
        with patch.dict(os.environ, {"ORBITLAB_TOTAL_DAILY":"4"}, clear=True), patch(
                "scripts.account_gateway.Path.home", return_value=self.path.parent):
            private = self.path.parent / ".orbitlab-gateway"
            private.mkdir()
            identity = private / "development-owner-id"
            self.assertFalse(Budget.configured(self.path).allowance(self.subject)["unlimited"])
            identity.write_text(self.subject, encoding="ascii")
            budget = Budget.configured(self.path)
            self.assertTrue(budget.allowance(self.subject)["unlimited"])
            self.assertEqual(budget.allowance("user_other")["remaining"],50)
            self.assertEqual(budget.total,4)
            with patch.dict(os.environ, {"ORBITLAB_OWNER_CLERK_ID":""}):
                self.assertFalse(Budget.configured(self.path).allowance(self.subject)["unlimited"])
            with patch.dict(os.environ, {"ORBITLAB_WEEKLY_OVERRIDES":'{"user_one":0}'}):
                with self.assertRaises(HTTPException):
                    Budget.configured(self.path).reserve(self.subject)
            identity.write_text("invalid", encoding="ascii")
            with self.assertRaises(ValueError):
                Budget.configured(self.path)

    def test_concurrent_requests_for_last_credit(self):
        self.budget.per_user = 50
        self.budget.total = 100
        for _ in range(49):
            self.budget.reserve(self.subject)
        with concurrent.futures.ThreadPoolExecutor(8) as pool:
            codes = list(pool.map(lambda i: self.submit().status_code, range(12)))
        self.assertEqual(codes.count(200), 1)
        self.assertEqual(codes.count(429), 11)
        self.assertEqual(self.model.call_count, 1)
        self.assertEqual(self.balance().json()["remaining"],0)

    def test_daily_upgrade_keeps_existing_usage(self):
        import sqlite3
        from contextlib import closing
        self.budget.clock = lambda: 1704067200
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("CREATE TABLE usage(day INTEGER, uid TEXT PRIMARY KEY, calls INTEGER)")
            db.executemany("INSERT INTO usage VALUES(?,?,?)",
                           [(19723, "global", 2), (19723, hashlib.sha256(b"user_one").hexdigest(), 1)])
        self.assertEqual(self.balance().json()["remaining"],1)
        self.assertEqual(self.submit().status_code,200)
        self.subject = "user_two"
        self.assertEqual(self.submit().status_code,429)
        self.model.assert_called_once()

    def test_concurrent_atomic_reservations(self):
        def reserve(i):
            try:
                Budget(self.path, 2, 3).reserve("user_one")
                return 1
            except HTTPException as exc:
                self.assertEqual(exc.status_code,429)
                return 0
        with concurrent.futures.ThreadPoolExecutor(6) as pool:
            self.assertEqual(sum(pool.map(reserve, range(12))),2)
        self.budget.clock = lambda: time.time()+7*86400
        self.budget.reserve("user_one")

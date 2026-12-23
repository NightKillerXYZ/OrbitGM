"""Run with python -B -m unittest discover -s tests. No live interpreter or GPU."""
import hashlib
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch

from scripts.desktop_app import DesktopExports
from orbitlab_backend import diagnostics as diag

PROMPT = ("Simulate a 500 kg satellite in a circular Earth orbit at 500 km altitude "
          "and 51 degrees inclination for 90 minutes.")
REV, BASE = "a"*40, "b"*40


class LocalExamples(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.history = diag.History(self.root)
        self.replace(patch.object(diag, "history", self.history))
        self.desktop = DesktopExports("http://127.0.0.1:7890", "/orbit/")
        self.window = Mock()
        self.window.get_current_url.return_value = "http://127.0.0.1:7890/orbit/"
        self.desktop._bind(self.window)

    def replace(self, context):
        result = context.start()
        self.addCleanup(context.stop)
        return result

    def save(self, text):
        self.history.finish(self.history.take(self.history.issue(text)))

    def test_default_off_untrusted_and_restart(self):
        self.assertIsNone(self.desktop.diagnostic_ticket(PROMPT))
        self.assertFalse(self.history.path.exists())
        self.window.get_current_url.return_value = "https://example.invalid/orbit/"
        self.assertIsNone(self.desktop.diagnostic_control("enable"))
        self.assertFalse(self.history.enabled)
        self.history.enable(True)
        self.save("first")
        self.assertIsNone(self.desktop.diagnostic_control("review"))
        self.assertIsNone(self.desktop.diagnostic_ticket(PROMPT))
        self.assertEqual("unavailable", self.desktop.diagnostic_export([]))
        other = diag.History(self.root)
        self.assertFalse(other.enabled)
        self.assertEqual("first", other.rows()[0]["example"]["original"])

    def test_stop_pending_inflight_and_delete(self):
        self.history.enable(True)
        self.save("retained")
        item = self.history.take(self.history.issue("in flight"))
        ticket = self.history.issue("pending")
        self.desktop.diagnostic_control("disable")
        self.assertIsNone(self.history.issue("disabled"))
        self.history.enable(True)
        self.assertIsNone(self.history.take(ticket))
        self.history.finish(item)
        self.assertEqual(1, len(self.history.rows()))
        other = diag.History(self.root)
        other.enable(True)
        item = other.take(other.issue("pending"))
        self.desktop.diagnostic_control("clear")
        other.finish(item)
        self.assertEqual([], self.history.rows())

    def test_export_selection_and_no_overwrite(self):
        self.desktop.diagnostic_control("enable")
        self.desktop.diagnostic_ticket("sweep altitude", "duration")
        self.desktop.diagnostic_ticket("too many", "sweep_limit")
        rows = self.desktop.diagnostic_control("review")["items"]
        self.assertEqual(["blocked", "clarification"], [r["example"]["status"] for r in rows])
        dest = self.root / "review.jsonl"
        self.window.create_file_dialog.return_value = (str(dest),)
        self.assertEqual("unavailable", self.desktop.diagnostic_export([]))
        self.assertEqual("saved", self.desktop.diagnostic_export([rows[1]["id"]]))
        self.assertEqual("exists", self.desktop.diagnostic_export([rows[0]["id"]]))
        self.assertEqual(rows[1]["example"], json.loads(dest.read_text(encoding="utf8")))
        self.history.clear()
        self.assertEqual("unavailable", self.desktop.diagnostic_export([rows[0]["id"]]))

    def test_retention_limits_and_encryption(self):
        self.history.enable(True)
        with patch.object(diag, "LIMIT", 2):
            for s in ("first", PROMPT, "x"*4097):
                self.save(s)
        rows = self.history.rows()
        self.assertEqual(2, len(rows))
        self.assertTrue(rows[0]["example"]["omittedForSize"])
        if os.name == "nt":
            self.assertNotIn(PROMPT.encode(), self.history.path.read_bytes())
        with self.history.database() as db:
            db.execute("UPDATE records SET created=0")
        self.assertEqual([], self.history.rows())
        with patch.object(diag, "protect", side_effect=OSError):
            self.save("write failure")
        self.assertTrue(self.history.failed)
        self.assertEqual([], self.history.rows())

    def test_redact_entire_request_if_any_stage_sensitive(self):
        self.history.enable(True)
        for sensitive in ["student@example.invalid", "192.0.2.1", "2001:db8::1", "555-555-0123",
                          "api_key=synthetic", "hf_synthetic", "Bearer synthetic", "my name is Pat",
                          "Jane Doe", r"C:\Users\Example\file.txt", "student ID 12345",
                          '{"password":"hidden"}', '{"telemetry":[12]}', "sk-abc123"]:
            self.save(sensitive)
        self.save(r'{"contact":"test\u0040example.invalid"}')
        self.save("123 Example Street")
        self.save("access_token=synthetic")
        item = self.history.take(self.history.issue("ordinary prompt"))
        ctx = diag._current.set(item[-1])
        try:
            diag.capture(canonical="echo", raw='{"apiKey":"synthetic"}', validated={"name":"echo"})
            diag.start_variant()
        finally:
            diag._current.reset(ctx)
        self.history.finish(item)
        rows = self.history.rows()
        for row in rows:
            self.assertEqual("[withheld]", row["example"]["original"])
            self.assertTrue(row["example"]["redacted"])
        data = self.history.export([r["id"] for r in rows])
        for s in ("echo", "ordinary prompt", "synthetic", "student@", "555-555", "192.0.2.1"):
            self.assertNotIn(s, data)

    def test_allowlisted_summary_and_limits(self):
        ex = diag.Example(PROMPT)
        token = diag._current.set(ex)
        try:
            diag.complete({"trajectory":{"points":[{"X":"private"}]}, "jobId":"private",
                           "script":"private", "telemetry":"private", "transfer":{"altitude":300},
                           "exports":"private", "explanation":"private", "experiment":{"version":"1.0"}})
            for _ in range(9):
                diag.start_variant()
                diag.capture(status="failed", raw="x "*10000)
        finally:
            diag._current.reset(token)
        self.assertNotIn(b"private", ex.encode())
        self.assertLessEqual(len(ex.encode()), diag.MAX_BYTES)
        self.assertEqual({"samples":1, "altitudeKm":300}, ex.data["runs"][0]["summary"])
        self.assertEqual("mixed", ex.data["status"])


class ChatRequests(unittest.TestCase):
    def setUp(self):
        from fastapi.testclient import TestClient
        from orbitlab_backend import config
        from orbitlab_backend.clients.explainer_client import MockExplainer
        from orbitlab_backend.clients.private_patch import PrivatePatchInterpreter
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.history = diag.History(Path(tmp.name))
        self.enterContext(patch.object(diag, "history", self.history))
        self.enterContext(patch.dict(os.environ, ORBITLAB_V3="1", ORBITLAB_LOCAL_BETA="1",
            ORBITLAB_RUN_DIR=tmp.name, ORBITLAB_DEMO_MODE="true", ORBITLAB_PRIVATE_PATCH="0",
            ORBITLAB_PATCH_APP="mock", ORBITLAB_PATCH_REVISION=REV, ORBITLAB_PATCH_BASE_REVISION=BASE,
            GMAT_PATH=sys.executable))
        self.enterContext(patch.object(config, "_settings", None))
        from orbitlab_backend.api.app import app
        self.client = self.enterContext(TestClient(app))
        self.enterContext(patch("orbitlab_backend.clients.explainer_client.get_explainer",
                                return_value=MockExplainer()))
        self.enterContext(patch("orbitlab_backend.clients.interpreter_client.get_interpreter_client",
                                return_value=PrivatePatchInterpreter()))
        self.rpc = self.enterContext(patch("orbitlab_backend.clients.private_patch.rpc",
                                           side_effect=self.answer))
        self.runner = AsyncMock(side_effect=RuntimeError("unrelated trace"))
        self.enterContext(patch("orbitlab_simulation_engine.GmatRunnerConfig"))
        self.enterContext(patch("orbitlab_simulation_engine.GmatRunner",
                                return_value=Mock(execute=self.runner)))
        self.history.enable(True)

    def answer(self, system, prompt):
        from orbitlab_core.mission_v3 import orbit_request
        self.raw = json.dumps(orbit_request(prompt), indent=2)
        return {"output":self.raw,"commit":REV,"base":BASE,
                "prompt_sha256":hashlib.sha256(prompt.encode()).hexdigest()}

    def post(self, text, route="experiments", original=None, **fields):
        count = len(self.history.rows())
        ticket = self.history.issue(original or text)
        self.client.post("/api/"+route, json={"text":text, **fields},
                         headers={"X-OrbitLab-Example":ticket})
        self.assertIsNone(self.history.take(ticket))
        rows = self.history.rows()
        self.assertEqual(count+1, len(rows))
        return rows[0]["example"]

    def test_log_and_export_do_not_echo_malformed_private_reply(self):
        os.environ["ORBITLAB_DEMO_MODE"] = "false"
        def invalid(system, prompt):
            reply = self.answer(system, prompt)
            reply["output"] = "hf_fake_only_example"
            return reply
        self.rpc.side_effect = invalid
        with self.assertLogs(level="INFO") as logs:
            ex = self.post(PROMPT)
        self.assertTrue(ex["redacted"])
        self.assertNotIn("hf_fake_only_example", str(logs.output))
        self.assertNotIn("hf_fake_only_example", self.history.export([self.history.rows()[0]["id"]]))

    def test_off_mid_call_discards_old_generation(self):
        os.environ["ORBITLAB_DEMO_MODE"] = "false"
        def stop(system, prompt):
            self.history.enable(False)
            self.history.enable(True)
            return self.answer(system, prompt)
        self.rpc.side_effect = stop
        ticket = self.history.issue(PROMPT)
        self.client.post("/api/experiments", json={"text":PROMPT},
                         headers={"X-OrbitLab-Example":ticket})
        self.rpc.assert_called_once()
        self.assertEqual([], self.history.rows())

    def test_extractor_stop_and_retry(self):
        ex = self.post("Simulate a satellite.")
        self.assertEqual("clarification", ex["status"])
        self.assertEqual("needs_clarification",ex["runs"][0]["error"])
        ticket = self.history.issue(PROMPT)
        response = self.client.post("/api/followups", json={"text":PROMPT},
            headers={"X-OrbitLab-Example":ticket,"X-OrbitLab-Retry":"1"})
        self.assertEqual(422, response.status_code)
        self.assertEqual(1,len(self.history.rows()))
        self.post(PROMPT)
        self.assertEqual(2,len(self.history.rows()))

    def test_no_ticket_no_capture(self):
        for headers in ({}, {"X-OrbitLab-Example":"invented"}):
            self.client.post("/api/experiments", json={"text":"Earth to Mars"}, headers=headers)
        self.assertFalse(self.history.rows())
        self.assertEqual(404, self.client.get("/api/diagnostics").status_code)

    def test_clarify_blocked_and_invalid(self):
        for text, status in [("Earth to Mars","clarification"), ("Earth to Mars capture","blocked")]:
            ex = self.post(text)
            self.assertEqual(status, ex["status"])
            self.assertEqual("clarify", ex["runs"][0]["normalized"]["kind"])
            self.assertEqual("not_run", ex["runs"][0]["simulation"])
        self.assertEqual("blocked", self.post("invalid","sweeps", parameter="invalid")["status"])
        self.rpc.assert_not_called()

    def test_exact_private_capture_before_simulation_error(self):
        os.environ["ORBITLAB_DEMO_MODE"] = "false"
        ex = self.post(PROMPT, original="Original before units")
        run = ex["runs"][0]
        self.assertEqual("Original before units", ex["original"])
        self.assertEqual(self.rpc.call_args.args[1], run["canonical"])
        self.assertEqual(self.raw, run["raw"])
        self.assertEqual(REV, run["revision"])
        self.assertEqual(BASE, run["baseRevision"])
        self.assertEqual(500, run["validated"]["spacecraft"]["dryMassKg"])
        self.assertEqual("failed", run["simulation"])
        self.runner.assert_awaited_once()
        self.assertNotIn("unrelated trace", json.dumps(ex))

    def test_bad_output_and_verification(self):
        os.environ["ORBITLAB_DEMO_MODE"] = "false"
        def invalid(system, prompt):
            reply = self.answer(system,prompt)
            reply["output"] = "malformed reply"
            return reply
        self.rpc.side_effect = invalid
        run = self.post(PROMPT)["runs"][0]
        self.assertEqual("malformed reply", run["raw"])
        self.assertEqual("model_output_rejected", run["error"])
        self.assertIsNone(run["validated"])
        self.assertEqual("failed",run["status"])
        self.rpc.side_effect = self.answer
        with patch("orbitlab_backend.orchestrator.pipeline.verify_experiment",return_value=["mass"]):
            run = self.post(PROMPT)["runs"][0]
            self.assertEqual("interpreter_mismatch", run["error"])
            self.assertEqual("verify", run["stage"])
        self.runner.assert_not_awaited()

    def test_one_record_per_sweep(self):
        ex = self.post(PROMPT, "sweeps", parameter="mass", values=[500,800])
        self.assertEqual(2, len(ex["runs"]))
        self.assertEqual([500,800],[r["validated"]["spacecraft"]["dryMassKg"] for r in ex["runs"]])
        self.rpc.assert_not_called()

    def test_followup(self):
        base = self.post(PROMPT)["runs"][0]["validated"]
        ex = self.post("change mass to 800 kg", "followups", parentExperiment=base)
        self.assertEqual("change mass to 800 kg", ex["original"])
        self.assertEqual(800,ex["runs"][0]["validated"]["spacecraft"]["dryMassKg"])

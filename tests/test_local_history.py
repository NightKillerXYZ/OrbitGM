import tempfile
import unittest
from pathlib import Path
from orbitlab_backend.local_history import LocalHistory
class LocalHistoryTests(unittest.TestCase):
    def test_optional_persistent_reopen_delete(self):
        with tempfile.TemporaryDirectory() as d:
            h=LocalHistory(Path(d))
            entry=dict(prompt="500 kg Earth satellite",result={"experiment":{"mass":500},"trajectory":{"points":[{"x":1}]},"exports":{"old":1},"jobId":"old"},error=None)
            self.assertEqual("disabled",h.save(entry))
            h.control("enable");self.assertEqual("saved",h.save(entry))
            h=LocalHistory(Path(d));self.assertTrue(h.control("state")["enabled"])
            row=h.control("review")["items"][0];self.assertEqual(entry["prompt"],row["prompt"])
            out=h.get(row["id"]);self.assertEqual(entry["result"]["trajectory"],out["result"]["trajectory"])
            self.assertNotIn("jobId",out["result"]);self.assertNotIn("exports",out["result"])
            h.control("disable");self.assertEqual("disabled",h.save(entry))
            self.assertIsNotNone(h.get(row["id"]))
            h.delete(row["id"]);self.assertIsNone(h.get(row["id"]))
            h.control("enable");self.assertEqual("saved",h.save(dict(prompt="test",result=None,error={"code":"needs_clarification"})))
            h.control("clear");self.assertEqual([],h.control("review")["items"])

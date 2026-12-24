"""Local viewer regressions. Set GMAT_PATH for the reviewed report integration test."""
import json
import os
import shutil
import subprocess
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from scripts.desktop_app import ensure_repo_on_path
from orbitlab_backend.frontstep.extractor import FrontStepExtractor
from orbitlab_core.ast.validation import trajectory_sanity_warnings
from orbitlab_core.mission_v3 import parse, Flyby, Clarify

SATURN = ("Simulate an Earth-to-Saturn flyby departing 2028-07-10 with a "
          "500 kg spacecraft from a 400 km Earth parking orbit.")
SUN = ("Simulate a 731 kg spacecraft orbiting the Sun with periapsis altitude "
       "110 million km, apoapsis altitude 165 million km, inclination 17 degrees, for 90 days.")


class ViewerTests(unittest.TestCase):
    def test_continuous_phrase(self):
        q = parse(SATURN)
        self.assertIsInstance(q, Flyby)
        self.assertEqual((q.destination, q.departureUTC, q.kg(), q.parking.value),
                         ("Saturn", "2028-07-10", 500, 400))
        self.assertEqual(parse(SATURN.replace("500 kg", "121920 kg")).kg(), 121920)

    def test_keep_constraints(self):
        for changed in [SATURN.replace("400 km", "410 km"), SATURN+" Return to Earth.",
                        SATURN.replace("07-10", "07-11"), SATURN.replace("flyby","capture"),
                        SATURN.replace("500 kg","-5 kg"), SATURN + ", mass 300 kg"]:
            with self.subTest(text=changed):
                self.assertIsInstance(parse(changed), Clarify)

    def test_solar_distances(self):
        extract = FrontStepExtractor().process_sync
        x = extract(SUN)
        self.assertEqual("ok", x.status)
        self.assertEqual(extract(SUN.replace(" million","000000")).prompt, x.prompt)
        self.assertIn("138195700 km", x.prompt)
        self.assertIn("731 kg", x.prompt)
        self.assertIn("90 days", x.prompt)

    def test_bound_solar_orbit_keeps_escape_check(self):
        point = SimpleNamespace(x_km=147862771, eccentricity=.199)
        self.assertFalse(trajectory_sanity_warnings([point],695700,"Sun"))
        self.assertTrue(trajectory_sanity_warnings([point],6378,"Earth"))
        point.eccentricity = 1.05
        self.assertIn("escaping", trajectory_sanity_warnings([point],695700,"Sun")[0])

    @unittest.skipUnless(shutil.which("node"), "Node required for JS checks")
    def test_projection(self):
        subprocess.run(["node", "tests/mission-view.cjs"],check=True)

    @unittest.skipUnless(os.environ.get("GMAT_PATH") and shutil.which("node"), "GMAT and Node required")
    def test_report_to_scene(self):
        # Intercept the unaltered, numeric GMAT Track report before temporary
        # directory cleanup. No model calls, no saved student experiments.
        import verify
        import replay_v3
        import numpy as np
        from scipy.interpolate import CubicHermiteSpline
        read = np.loadtxt
        for name in verify.cases:
            with self.subTest(body=name):
                reports = []
                def observe(path):
                    raw = read(path)
                    reports.append(raw.copy())
                    return raw
                with patch.object(np,"loadtxt",side_effect=observe):
                    result = replay_v3.replay(name,500)
                raw, = reports
                if os.environ.get("ORBITLAB_VIEWER_EVIDENCE") == "1":
                    folder = Path(".runs/viewer-check")
                    folder.mkdir(parents=True,exist_ok=True)
                    np.savetxt(folder/(name+".txt"),raw,fmt="%.17g")
                    (folder/(name+".json")).write_text(json.dumps(result),encoding="utf8")
                raw = raw[np.r_[True,np.diff(raw[:,0])>1e-5]]
                self.assertEqual(25, raw.shape[1])
                self.assertLess(result["transfer"]["companionErrorKm"], .25)
                self.assertLess(result["transfer"]["ephemerisErrorKm"], .25)
                samples = subprocess.run(["node","tests/mission-view.cjs","--sample"],
                    input=json.dumps(result),capture_output=True,text=True,encoding="utf8",check=True)
                spline = lambda k:CubicHermiteSpline(raw[:,0],raw[:,k:k+3],raw[:,k+3:k+6])
                craft, target, relative, other = map(spline,(1,7,13,19))
                for s in json.loads(samples.stdout):
                    t = s["time"]
                    np.testing.assert_allclose(s["craft"],craft(t),rtol=0,atol=.00001)
                    np.testing.assert_allclose(s["target"],target(t),rtol=0,atol=.00001)
                    np.testing.assert_allclose(s["sun" if name=="Moon" else "earth"],
                                               other(t),rtol=0,atol=.00001)
                    np.testing.assert_allclose(np.subtract(s["craft"],s["target"]),
                                               relative(t),rtol=0,atol=.01)

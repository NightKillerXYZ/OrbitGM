import unittest
import json
from scripts.desktop_app import ensure_repo_on_path
from orbitlab_core.mission_v3 import parse, Flyby, Clarify, orbit_request, Adapter
from orbitlab_core.ast.models import SpacecraftConfig
from orbitlab_core.compiler.generator import GmatScriptCompiler
from pydantic import ValidationError

class MassLimitTests(unittest.TestCase):
    def test_large_orbit(self):
        e=orbit_request("Configure experiment Heavy for S1, dry mass 1000000000 kg, in a Earth orbit with semi-major axis 6928.1363 km eccentricity 0 inclination 12 degrees, propagate for 2 hours using integrator RungeKutta89.")
        result=Adapter.validate_json(json.dumps(e))
        self.assertEqual(result.experiment.spacecraft.dryMassKg,1e9)
        self.assertIn("DryMass = 1000000000.00;",GmatScriptCompiler().compile_to_string(result.experiment))
    def test_large_flyby(self):
        for text in ("1000000000","1e+9"):
            q=parse(f"Earth to Moon flyby, verified preset, mass {text} kg, 400 km parking orbit.")
            self.assertIsInstance(q,Flyby)
            self.assertEqual(q.kg(),1e9)
    def test_invalid_mass_rejected(self):
        for mass in (float("inf"),float("nan"),0,-1):
            with self.assertRaises(ValidationError):
                SpacecraftConfig(name="Probe",dryMassKg=mass)
        for mass in ("0","1e999"):
            q=parse(f"Earth to Moon flyby, verified preset, mass {mass} kg, 400 km parking orbit.")
            self.assertIsInstance(q,Clarify)

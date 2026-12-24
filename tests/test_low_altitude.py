import unittest
import json
from scripts.desktop_app import ensure_repo_on_path
from orbitlab_core.mission_v3 import orbit_request, Adapter
from orbitlab_core.ast.models import OrbitLabExperiment
from orbitlab_core.ast.validation import AstrodynamicValidator
from orbitlab_core.compiler.generator import GmatScriptCompiler

def request(alt=89, apo=120):
    radius=6378.1363
    peri=radius+alt
    apo=radius+apo
    sma=(peri+apo)/2
    ecc=(apo-peri)/(apo+peri)
    return orbit_request(
        f"Configure experiment Test1 for S1, dry mass 182112 kg in a Earth orbit "
        f"with semi-major axis {sma} km eccentricity {ecc} "
        f"inclination 12 degrees RAAN 0 degrees argument of periapsis 0 degrees "
        f"true anomaly 0 degrees, propagate for 8 days using integrator RungeKutta89."
    )

class LowAltitudeTests(unittest.TestCase):
    def test_above_surface_coast_warns_without_modification(self):
        data=request()
        model=Adapter.validate_json(json.dumps(data))
        experiment=model.experiment
        result=AstrodynamicValidator.validate(experiment)
        self.assertTrue(result.is_valid, result.errors)
        self.assertAlmostEqual(89,result.properties["periapsisAltitudeKm"], places=4)
        self.assertAlmostEqual(120,result.properties["apoapsisAltitudeKm"], places=4)
        self.assertEqual(8,experiment.propagation.stopCondition.value)
        self.assertEqual("Test1",experiment.experimentName)
        self.assertTrue(any("Experimental low-altitude" in w for w in result.warnings))
        self.assertIn("BeginMissionSequence", GmatScriptCompiler().compile_to_string(experiment))
    def test_negative_periapsis_remains_blocked(self):
        exp=OrbitLabExperiment.model_validate(request(-1,120)["experiment"])
        result=AstrodynamicValidator.validate(exp)
        self.assertFalse(result.is_valid)
        self.assertTrue(any("intersects" in err for err in result.errors))
    def test_normal_orbit_has_no_low_altitude_warning(self):
        exp=OrbitLabExperiment.model_validate(request(400,450)["experiment"])
        result=AstrodynamicValidator.validate(exp)
        self.assertTrue(result.is_valid)
        self.assertFalse(any("low-altitude" in w for w in result.warnings))

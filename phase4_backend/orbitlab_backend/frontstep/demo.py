"""Demo mode: deterministic local extractor + interpreter (no network).

DemoExtractor emits the SAME strict schema the real extractor returns, so the
real `normalize_extracted` and `deterministic_convert` run unchanged.
DemoInterpreter parses the canonical prompt our own `prompt_builder` emits and
builds the full experiment JSON from schema defaults, so verify, the
validator, the compiler and real GMAT run unchanged.
"""
from __future__ import annotations
import math
import re
from typing import Any, Dict, List, Optional
from orbitlab_backend.config import get_settings


def demo_enabled() -> bool:
    try:
        return bool(get_settings().ORBITLAB_DEMO_MODE)
    except Exception:
        return False


_BODY_WORDS = [
    ("Moon", [r"moon", r"luna\b", r"lunar"]),
    ("Mars", [r"mars", r"martian"]),
    ("Mercury", [r"mercury"]),
    ("Venus", [r"venus"]),
    ("Jupiter", [r"jupiter"]),
    ("Saturn", [r"saturn"]),
    ("Uranus", [r"uranus"]),
    ("Neptune", [r"neptune"]),
    ("Sun", [r"sun\b", r"solar"]),
    ("Earth", [r"earth"]),
]

_NUM = r"(\d+\.?\d*)"
_DURATION_UNITS = (
    r"seconds|second|secs|sec|hours|hour|hrs|hr|days|day|orbits|orbit|"
    r"orbital periods|orbit periods|orbital period|orbit period"
)
_DURATION_TO_UNIT = {
    "seconds": "seconds", "second": "seconds", "secs": "seconds", "sec": "seconds",
    "hours": "hours", "hour": "hours", "hrs": "hours", "hr": "hours",
    "days": "days", "day": "days",
    "orbits": "orbits", "orbit": "orbits",
    "orbital periods": "orbits", "orbit periods": "orbits",
    "orbital period": "orbits", "orbit period": "orbits",
}


def _find_body(text: str) -> Optional[str]:
    for body, words in _BODY_WORDS:
        for w in words:
            if re.search(r"\b" + w, text):
                return body
    return None


def _find_num(pattern: str, text: str) -> Optional[float]:
    m = re.search(pattern, text)
    if not m:
        return None
    try:
        return float(m.group(1))
    except (TypeError, ValueError, IndexError):
        return None


def demo_parse_strict_schema(user_text: str) -> Dict[str, Any]:
    """Parse free text into the strict extractor schema. Unknowns stay null."""
    t = (user_text or "").lower()
    body = _find_body(t)
    mass = _find_num(r"(?<![\w.+-])([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?)\s*kg\b", t)

    orbit: Optional[Dict[str, Any]] = None
    ecc = _find_num(r"eccentricity\s*(?:of\s*|is\s*|=\s*)?" + _NUM, t)
    cartesian = None
    cm = re.search(r"r\s*=\s*\[([^\]]+)\]\s*km.*?v\s*=\s*\[([^\]]+)\]\s*km/s", t)
    if cm:
        try:
            rv = [float(x) for x in cm.group(1).split(",")]
            vv = [float(x) for x in cm.group(2).split(",")]
            if len(rv) == 3 and len(vv) == 3:
                cartesian = {"x": rv[0], "y": rv[1], "z": rv[2],
                             "vx": vv[0], "vy": vv[1], "vz": vv[2]}
        except (TypeError, ValueError):
            cartesian = None
    m = re.search(r"periapsis altitude\s*(?:of\s*)?" + _NUM + r"\s*km", t)
    if m:
        orbit = {"quantity": "periapsis_altitude", "valueKm": float(m.group(1)), "eccentricity": ecc}
    else:
        m = re.search(r"(?:semi-major axis|semi major axis|\bsma\b)\s*(?:of\s*)?" + _NUM + r"\s*km", t)
        if m:
            orbit = {"quantity": "semi_major_axis", "valueKm": float(m.group(1)), "eccentricity": ecc}
        else:
            m = re.search(_NUM + r"\s*km\s*circular orbit", t)
            if m:
                orbit = {"quantity": "radius", "valueKm": float(m.group(1)), "eccentricity": 0.0}
            else:
                m = (re.search(r"circular orbit at\s*" + _NUM + r"\s*km\s*altitude", t)
                     or re.search(_NUM + r"\s*km\s*altitude", t)
                     or re.search(r"altitude of\s*" + _NUM + r"\s*km", t))
                if m:
                    orbit = {"quantity": "altitude", "valueKm": float(m.group(1)),
                             "eccentricity": 0.0 if "circular" in t else None}

    inc = _find_num(r"inclination\s*(?:of\s*|is\s*|=\s*)?" + _NUM, t)
    raan = _find_num(r"\braan\b\s*(?:of\s*|is\s*|=\s*)?" + _NUM, t)
    aop = _find_num(r"argument of periapsis\s*(?:of\s*|is\s*|=\s*)?" + _NUM, t)
    ta = _find_num(r"true anomaly\s*(?:of\s*|is\s*|=\s*)?" + _NUM, t)

    duration = None
    m = re.search(_NUM + r"\s*(" + _DURATION_UNITS + r")\b", t)
    if m:
        try:
            duration = {"value": float(m.group(1)), "unit": _DURATION_TO_UNIT[m.group(2).strip().lower()]}
        except (TypeError, ValueError, KeyError):
            duration = None

    maneuvers: List[Dict[str, Any]] = []
    is_hohmann = "hohmann" in t
    tgt = _find_num(r"\bto\s*" + _NUM + r"\s*km", t)
    has_burn = "burn" in t
    if (is_hohmann or has_burn) and tgt is not None and "components" not in t:
        if re.search(r"apoapsis|\bapo\b", t):
            trig = "apoapsis"
        elif re.search(r"periapsis|\bperi\b", t):
            trig = "periapsis"
        else:
            trig = "periapsis"
        maneuvers.append({"type": "hohmann_transfer", "trigger": trig,
                          "targetRadiusKm": tgt, "elapsedSecs": None, "deltaVKmS": None})
    # Explicit-vector impulsive burns (P7 demo path): elapsed or apsis form
    # with a LocalVNB vector, mirroring the canonical prompt's wording.
    for m in re.finditer(
            r"impulse once ([\d.eE+-]+) sec(?:onds)? have elapsed:? localvnb components \[([^\]]+)\] km/s", t):
        try:
            vec = [float(x) for x in m.group(2).split(",")]
            if len(vec) == 3:
                maneuvers.append({"type": "impulsive_burn", "trigger": "elapsed_seconds",
                                  "elapsedSecs": float(m.group(1)), "deltaVKmS": vec})
        except (TypeError, ValueError):
            pass
    for m in re.finditer(
            r"at the next (apoapsis|periapsis),? apply (?:the )?localvnb burn with v-n-b delta-v \[([^\]]+)\] km/s", t):
        try:
            vec = [float(x) for x in m.group(2).split(",")]
            if len(vec) == 3:
                maneuvers.append({"type": "impulsive_burn", "trigger": m.group(1),
                                  "elapsedSecs": None, "deltaVKmS": vec})
        except (TypeError, ValueError):
            pass

    return {"centralBody": body, "dryMassKg": mass, "orbit": orbit,
            "inclinationDeg": inc, "raanDeg": raan,
            "argumentOfPeriapsisDeg": aop, "trueAnomalyDeg": ta,
            "duration": duration, "maneuvers": maneuvers,
            "cartesian": cartesian}


class DemoExtractor:
    """IFieldExtractor-compatible local parser (no network)."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        pass

    async def extract(self, user_text: str) -> Dict[str, Any]:
        return demo_parse_strict_schema(user_text)

    def extract_sync(self, user_text: str) -> Dict[str, Any]:
        return demo_parse_strict_schema(user_text)


_STOP_TO_TYPE = {"seconds": "ElapsedSeconds", "hours": "ElapsedHours",
                "days": "ElapsedDays", "orbital periods": "OrbitPeriods"}


def _coord_system(body: str) -> str:
    try:
        from orbitlab_core.ast.models import CENTRAL_BODY_PROPERTIES
        info = CENTRAL_BODY_PROPERTIES.get(body)
        if info is not None:
            return info[3]
    except Exception:
        pass
    if body == "Moon":
        return "LunaMJ2000Eq"
    return "%sMJ2000Eq" % body


def demo_build_experiment(prompt: str) -> Dict[str, Any]:
    """Build the full experiment JSON by parsing our own canonical prompt."""
    t = prompt or ""

    def grab(pattern: str, default: Any = None) -> Any:
        m = re.search(pattern, t)
        return m.group(1) if m else default

    exp_name = grab(r"Configure experiment (\w+)", "DefaultExp") or "DefaultExp"
    sc_full = grab(r"for (\w+), dry mass", "SC_" + exp_name)
    try:
        dry_mass = float(grab(r"dry mass ([\d.eE+-]+) kg", "500"))
    except (TypeError, ValueError):
        dry_mass = 500.0
    body = grab(r"in a (\w+) orbit", "Earth") or "Earth"
    try:
        sma = float(grab(r"semi-major axis ([\d.eE+-]+) km", "6778.136"))
    except (TypeError, ValueError):
        sma = 6778.136

    def num(pattern: str, default: float = 0.0) -> float:
        try:
            return float(grab(pattern, str(default)).rstrip("."))
        except (TypeError, ValueError):
            return default

    ecc = num(r"eccentricity ([\d.eE+-]+)")
    inc = num(r"inclination ([\d.eE+-]+) degrees")
    raan = num(r"RAAN ([\d.eE+-]+) degrees")
    aop = num(r"argument of periapsis ([\d.eE+-]+) degrees")
    ta = num(r"true anomaly ([\d.eE+-]+) degrees")
    try:
        dur_val = float(grab(r"propagate for ([\d.eE+-]+)", "2"))
    except (TypeError, ValueError):
        dur_val = 2.0
    dur_unit = grab(r"propagate for [\d.eE+-]+ (\w+(?: \w+)?) using integrator", "hours") or "hours"
    stop_type = _STOP_TO_TYPE.get(dur_unit.strip(), "ElapsedHours")
    integrator = grab(r"using integrator (\w+)", "RungeKutta89") or "RungeKutta89"
    if integrator not in ("RungeKutta89", "PrinceDormand78"):
        integrator = "RungeKutta89"

    # Frame / state-type / epoch (P4): optional prompt clauses, defaults when
    # absent so every existing prompt builds exactly as before.
    cartesian = None
    cm = re.search(
        r"with Cartesian state: Initial state: r = \[([^\]]+)\] km; v = \[([^\]]+)\] km/s",
        t)
    if cm:
        try:
            rv = [float(x) for x in cm.group(1).split(",")]
            vv = [float(x) for x in cm.group(2).split(",")]
            if len(rv) == 3 and len(vv) == 3:
                cartesian = {"x": rv[0], "y": rv[1], "z": rv[2],
                             "vx": vv[0], "vy": vv[1], "vz": vv[2]}
        except (TypeError, ValueError):
            cartesian = None
    frame = grab(r"Use frame (\w+)", None)
    if frame not in ("EarthMJ2000Eq", "EarthMJ2000Ec", "EarthFixed",
                     "LunaMJ2000Eq", "MarsMJ2000Eq", "MercuryMJ2000Eq",
                     "VenusMJ2000Eq", "JupiterMJ2000Eq", "SunMJ2000Eq",
                     "SaturnMJ2000Eq", "UranusMJ2000Eq", "NeptuneMJ2000Eq"):
        frame = _coord_system(body)
    state_type = grab(r"Express the state as (\w+) elements", None)
    if state_type not in ("ModifiedKeplerian", "Equinoctial"):
        state_type = "Cartesian" if cartesian else "Keplerian"
    epoch_format = grab(r"in (UTCModJulian|TAIGregorian|TAIModJulian|TTGregorian|TTModJulian|TDBGregorian|TDBModJulian)", None)
    epoch_value = "01 Jan 2026 12:00:00.000"
    if epoch_format:
        mv = re.search(r"Use epoch (.+?) in (?:UTCModJulian|TAIGregorian|TAIModJulian|TTGregorian|TTModJulian|TDBGregorian|TDBModJulian)\.", t)
        if mv:
            epoch_value = mv.group(1).strip()
    else:
        epoch_format = "UTCGregorian"

    if state_type == "ModifiedKeplerian" and not cartesian:
        rp = sma * (1.0 - ecc)
        ra = sma * (1.0 + ecc)
        elements = {"radiusPeriapsisKm": rp, "radiusApoapsisKm": ra,
                    "inclinationDeg": inc, "raanDeg": raan,
                    "argumentOfPeriapsisDeg": aop, "trueAnomalyDeg": ta}
    elif state_type == "Equinoctial" and not cartesian:
        varpi = math.radians(raan + aop)
        node = math.radians(raan)
        e_cl = max(0.0, min(0.98, ecc))
        h = e_cl * math.sin(varpi)
        k = e_cl * math.cos(varpi)
        half_i = math.tan(math.radians(inc) / 2.0)
        p = half_i * math.sin(node)
        q = half_i * math.cos(node)
        # Mean longitude approximated with true anomaly (exact for the
        # circular demo cases; eccentric conversions keep sma/ecc exact and
        # only the phasing approximate).
        mlong = (raan + aop + ta) % 360.0
        elements = {"semiMajorAxisKm": sma, "equinoctialH": h,
                    "equinoctialK": k, "equinoctialP": p, "equinoctialQ": q,
                    "meanLongitudeDeg": mlong}
    else:
        if cartesian:
            state_type = "Cartesian"
            elements = {"xKm": cartesian.get("x"), "yKm": cartesian.get("y"),
                        "zKm": cartesian.get("z"), "vxKmS": cartesian.get("vx"),
                        "vyKmS": cartesian.get("vy"), "vzKmS": cartesian.get("vz")}
        else:
            state_type = "Keplerian"
            elements = {"semiMajorAxisKm": sma, "eccentricity": ecc,
                        "inclinationDeg": inc, "raanDeg": raan,
                        "argumentOfPeriapsisDeg": aop, "trueAnomalyDeg": ta}

    maneuvers: List[Dict[str, Any]] = []
    for m in re.finditer(
            r"add maneuver (\w+): a Hohmann transfer at (\w+) to a target orbit radius of ([\d.eE+-]+) km", t):
        mid, apsis, target = m.group(1), m.group(2), float(m.group(3))
        cond = "AtPeriapsis" if apsis == "periapsis" else "AtApoapsis"
        maneuvers.append({"id": mid, "type": "TargetedHohmannTransfer",
                          "trigger": {"condition": cond},
                          "targetObjectives": {"targetOrbitRadiusKm": target}})
    for m in re.finditer(
            r"(?:impulse|impulsive burn) once ([\d.eE+-]+) sec have elapsed: LocalVNB components \[([^\]]+)\] km/s", t):
        sec = float(m.group(1))
        vec = [float(x) for x in m.group(2).split(",")]
        maneuvers.append({"id": "M%d" % (len(maneuvers) + 1), "type": "ImpulsiveBurn",
                          "trigger": {"condition": "ElapsedTimeSecs", "elapsedSecs": sec},
                          "burnVector": {"coordinateSystem": "LocalVNB", "deltaVVectorKmS": vec}})
    for m in re.finditer(
            r"At the next (\w+), apply the LocalVNB burn with V-N-B delta-v \[([^\]]+)\] km/s", t):
        apsis = m.group(1)
        vec = [float(x) for x in m.group(2).split(",")]
        cond = "AtPeriapsis" if apsis == "periapsis" else "AtApoapsis"
        maneuvers.append({"id": "M%d" % (len(maneuvers) + 1), "type": "ImpulsiveBurn",
                          "trigger": {"condition": cond},
                          "burnVector": {"coordinateSystem": "LocalVNB", "deltaVVectorKmS": vec}})

    # Forces sentence (built by prompt_builder): "Use a degree-D and order-O
    # gravity field, point masses ..., [with M drag | without drag], and
    # solar radiation pressure on/off." Older prompts lack the drag clause.
    force_degree, force_order = 4, 4
    force_pms = ["Luna", "Sun"]
    force_drag = None
    force_srp = True
    _fm = re.search(
        r"Use a degree-(\d+) and order-(\d+) gravity field, point masses ([^.]+?)(?:, (with (\w+) drag|without drag))?, and solar radiation pressure (on|off)\.",
        t)
    if _fm:
        try:
            force_degree = max(0, min(20, int(_fm.group(1))))
            force_order = max(0, min(20, int(_fm.group(2))))
        except (TypeError, ValueError):
            pass
        _pm_raw = (_fm.group(3) or "").strip()
        if _pm_raw.lower() == "none":
            force_pms = []
        else:
            _parts = [p.strip() for p in re.split(r",|\band\b", _pm_raw) if p.strip()]
            _known = {"Luna", "Sun", "Jupiter", "Mars", "Mercury", "Venus", "Earth"}
            _parsed = [p for p in _parts if p in _known]
            if _parsed or _pm_raw:
                force_pms = _parsed
        if _fm.group(4):
            if _fm.group(4) == "without drag":
                force_drag = None
            elif _fm.group(5) in ("JacchiaRoberts", "MSISE90"):
                force_drag = _fm.group(5)
        force_srp = (_fm.group(6) == "on")

    else:
        force_degree=int(num(r"gravity degree (\d+)",4))
        force_order=int(num(r"gravity order (\d+)",4))
        pm=grab(r"point masses ((?:(?:Luna|Sun|Jupiter|Mars|Mercury|Venus|Earth|none)(?:, )?)+)")
        if pm: force_pms=[p for p in pm.rstrip(", ").split(", ") if p!="none"]
        force_drag=grab(r"with (MSISE90|JacchiaRoberts) drag")
        if "drag enabled" in t:force_drag="JacchiaRoberts"
        force_srp="solar radiation pressure off" not in t

    # Events (P5, code-owned): parsed from the prompt's locate clauses.
    schema_events: List[Dict[str, Any]] = []
    for m in re.finditer(
            r"Also locate eclipse events \(occulting bodies: ([^.]+)\)\.", t):
        bodies = [b.strip() for b in m.group(1).split(",") if b.strip()]
        schema_events.append({"id": "E%d" % (len(schema_events) + 1),
                              "type": "eclipse",
                              "occultingBodies": bodies or ["Earth"]})
    for m in re.finditer(
            r"Also locate contact events for ground station (\w+) "
            r"\(latitude ([\d.eE+-]+), longitude ([\d.eE+-]+), "
            r"minimum elevation ([\d.eE+-]+) degrees\)\.", t):
        name, lat, lon, minel = m.group(1), float(m.group(2)), float(m.group(3)), float(m.group(4))
        schema_events.append({"id": "C%d" % (len(schema_events) + 1),
                              "type": "contact",
                              "stations": [{"name": name, "latitudeDeg": lat,
                                            "longitudeDeg": lon, "altitudeKm": 0.0,
                                            "minElevationDeg": minel}]})
    # Outputs (P6, code-owned): parsed from the prompt's export clauses.
    schema_outputs = None
    m = re.search(r"Also export an ephemeris in (CCSDS-OEM|STK|SPK) format\.", t)
    if m:
        schema_outputs = {"ephemerisFormat": m.group(1)}
    m = re.search(r"Also write a custom report with fields ([^.]+)\.", t)
    if m:
        fields = [f.strip() for f in m.group(1).split(",") if f.strip()]
        if fields:
            if schema_outputs is None:
                schema_outputs = {}
            schema_outputs["reportFields"] = fields
    # Analysis (P7, code-owned): stated Isp becomes assumeIspSecs.
    schema_analysis = None
    m = re.search(r"Assume specific impulse ([\d.eE+-]+) s\.", t)
    if m:
        try:
            schema_analysis = {"computeFuelBudget": True,
                               "assumeIspSecs": float(m.group(1))}
        except (TypeError, ValueError):
            schema_analysis = None

    return {"version": "1.0", "experimentName": exp_name,
            "spacecraft": {"name": sc_full, "dryMassKg": dry_mass,
                           "coefficientOfDrag": num(r"Cd ([\d.]+)",2.2), "dragAreaM2": num(r"drag area ([\d.]+)",1),
                           "coefficientOfReflectivity": num(r"Cr ([\d.]+)",1.8), "srpAreaM2": num(r"SRP area ([\d.]+)",1)},
            "centralBody": body,
            "epoch": {"format": epoch_format, "value": epoch_value},
            "initialOrbit": {"type": state_type, "coordinateSystem": frame,
                             "elements": elements},
            "events": schema_events or None,
            "outputs": schema_outputs,
            "analysis": schema_analysis,
            "forceModel": {"gravityDegree": force_degree, "gravityOrder": force_order,
                           "pointMasses": force_pms,
                           "atmosphericDrag": {"enabled": force_drag is not None,
                                              "model": force_drag or "JacchiaRoberts"},
                           "dragModel": force_drag,
                           "solarRadiationPressure": force_srp},
            "propagation": {"integrator": integrator,
                             "stopCondition": {"type": stop_type, "value": dur_val},
                             "stepSizeSecs": num(r"initial integrator step size of ([\d.]+)",60)},
            "maneuvers": maneuvers}


class DemoInterpreter:
    """Local deterministic experiment builder (no network)."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        pass

    async def interpret_prompt(self, prompt: str, warming_callback: Any = None) -> Dict[str, Any]:
        return demo_build_experiment(prompt)

    def interpret(self, raw_text: str) -> Dict[str, Any]:
        return demo_build_experiment(raw_text)

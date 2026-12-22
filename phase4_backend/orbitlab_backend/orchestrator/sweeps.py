"""Parameter sweeps: deterministic front-step patching over a base experiment.

A sweep runs the normal pipeline once per value with ONLY the swept
parameter changed. Patching happens on the pre-normalize extracted dict
(same path as follow-ups, P8), so verify/validate/compile/GMAT all still
apply per value. Supported parameters: altitude (km, circular-altitude
semantics: semi-major axis shifts, eccentricity preserved), inclination
(deg), burn size (m/s, first impulsive burn vector scaled), mass (kg).
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Tuple

SWEEP_PARAMETERS = ("altitude", "inclination", "burn_size", "mass")
MAX_SWEEP_VALUES = 10


def sweep_base_error(missing) -> str:
    """Plain-words reason a sweep base was refused (stored, user-visible)."""
    from orbitlab_backend.frontstep.verify import plain_missing_words
    return ("The sweep could not start: the base mission still needs %s. "
            "Add it to the base mission and try again."
            % plain_missing_words(missing))


def sweep_values_from(spec: Dict[str, Any]) -> List[float]:
    """Normalize a values list or start/stop/step spec to <=10 finite values."""
    if not isinstance(spec, dict):
        raise ValueError("Sweep needs a values list or a start/stop/step object.")
    if isinstance(spec.get("values"), list):
        vals = spec["values"]
    elif all(k in spec for k in ("start", "stop", "step")):
        try:
            start, stop, step = float(spec["start"]), float(spec["stop"]), float(spec["step"])
        except (TypeError, ValueError):
            raise ValueError("Sweep start/stop/step must be numbers.")
        if step == 0 or not all(math.isfinite(v) for v in (start, stop, step)):
            raise ValueError("Sweep start/stop/step must be finite with a non-zero step.")
        vals = []
        v = start
        for _ in range(MAX_SWEEP_VALUES + 1):
            if (step > 0 and v > stop + 1e-12) or (step < 0 and v < stop - 1e-12):
                break
            vals.append(v)
            v += step
    else:
        raise ValueError("Sweep needs a values list or a start/stop/step object.")
    out = []
    for v in vals:
        try:
            f = float(v)
        except (TypeError, ValueError):
            raise ValueError(f"Sweep value {v!r} is not a number.")
        if not math.isfinite(f):
            raise ValueError(f"Sweep value {v!r} is not finite.")
        out.append(f)
    if not out:
        raise ValueError("Sweep needs at least one value.")
    if len(out) > MAX_SWEEP_VALUES:
        raise ValueError(f"Sweep allows at most {MAX_SWEEP_VALUES} values, got {len(out)}.")
    return out


def extracted_from_experiment(experiment: Dict[str, Any]) -> Dict[str, Any]:
    """Build a pre-normalize extracted dict from a validated experiment.

    Feeds the pipeline through a stub extractor so patched values flow the
    normal route (normalize, prompt, interpret, verify, validate, compile).
    """
    orbit = experiment.get("initialOrbit") or {}
    els = orbit.get("elements") or {}
    otype = orbit.get("type")
    cartesian = None
    orbit_out: Dict[str, Any] = {}
    if otype == "Cartesian":
        cartesian = {"x": els.get("xKm"), "y": els.get("yKm"), "z": els.get("zKm"),
                     "vx": els.get("vxKmS"), "vy": els.get("vyKmS"), "vz": els.get("vzKmS")}
        orbit_out = {"kind": "cartesian", "value": 0, "unit": "km"}
    elif otype == "ModifiedKeplerian":
        rp = float(els.get("radiusPeriapsisKm", 0))
        ra = float(els.get("radiusApoapsisKm", 0))
        a = (rp + ra) / 2.0
        ecc = (ra - rp) / (ra + rp) if (ra + rp) > 0 else 0.0
        orbit_out = {"quantity": "semi_major_axis", "valueKm": a, "eccentricity": ecc}
    elif otype == "Equinoctial":
        sma = float(els.get("semiMajorAxisKm", 0))
        ecc = math.sqrt(float(els.get("equinoctialH", 0)) ** 2
                        + float(els.get("equinoctialK", 0)) ** 2)
        orbit_out = {"quantity": "semi_major_axis", "valueKm": sma, "eccentricity": ecc}
    else:
        orbit_out = {"quantity": "semi_major_axis",
                     "valueKm": float(els.get("semiMajorAxisKm", 0)),
                     "eccentricity": float(els.get("eccentricity", 0) or 0)}
    sc = experiment.get("spacecraft") or {}
    mans: List[Dict[str, Any]] = []
    for idx, m in enumerate(experiment.get("maneuvers") or []):
        if not isinstance(m, dict):
            continue
        if m.get("type") == "ImpulsiveBurn":
            bv = (m.get("burnVector") or {}).get("deltaVVectorKmS") or [0, 0, 0]
            cond = (m.get("trigger") or {}).get("condition")
            entry: Dict[str, Any] = {"id": m.get("id", "M%d" % (idx + 1)),
                                     "type": "ImpulsiveBurn", "deltaV": list(bv)}
            if cond == "ElapsedTimeSecs":
                entry["trigger"] = "ElapsedTimeSecs"
                entry["elapsedSecs"] = (m.get("trigger") or {}).get("elapsedSecs", 0)
            else:
                entry["apsis"] = "periapsis" if cond == "AtPeriapsis" else "apoapsis"
            mans.append(entry)
        elif m.get("type") == "TargetedHohmannTransfer":
            tgt = (m.get("targetObjectives") or {}).get("targetOrbitRadiusKm")
            cond = (m.get("trigger") or {}).get("condition")
            mans.append({"id": m.get("id", "M%d" % (idx + 1)), "type": "Hohmann",
                         "targetOrbitRadiusKm": tgt,
                         "apsis": "periapsis" if cond == "AtPeriapsis" else "apoapsis",
                         "targetEccentricity": (m.get("targetObjectives") or {}).get("targetEccentricity")})
    fm = experiment.get("forceModel") or {}
    atm = fm.get("atmosphericDrag") or {}
    forces = {"gravityDegree": fm.get("gravityDegree", 4),
              "gravityOrder": fm.get("gravityOrder", 4),
              "pointMasses": fm.get("pointMasses", ["Luna", "Sun"]),
              "atmosphericDrag": {"enabled": bool(atm.get("enabled", False)),
                                  "model": atm.get("model", "JacchiaRoberts")},
              "solarRadiationPressure": fm.get("solarRadiationPressure", True)}
    if fm.get("dragModel"):
        forces["dragModel"] = fm.get("dragModel")
    stop = (experiment.get("propagation") or {}).get("stopCondition") or {}
    stype = stop.get("type", "ElapsedHours")
    sunits = {"ElapsedSeconds": "seconds", "ElapsedHours": "hours",
              "ElapsedDays": "days", "OrbitPeriods": "orbits"}
    out: Dict[str, Any] = {
        "centralBody": experiment.get("centralBody", "Earth"),
        "dryMassKg": sc.get("dryMassKg"),
        "orbit": orbit_out,
        "inclinationDeg": els.get("inclinationDeg", 0),
        "raanDeg": els.get("raanDeg", 0),
        "argumentOfPeriapsisDeg": els.get("argumentOfPeriapsisDeg", 0),
        "trueAnomalyDeg": els.get("trueAnomalyDeg", 0),
        "duration": {"value": stop.get("value", 2), "unit": sunits.get(stype, "hours")},
        "integrator": (experiment.get("propagation") or {}).get("integrator", "RungeKutta89"),
        "forces": forces,
        "maneuvers": mans,
        "cartesian": cartesian,
        "frame": orbit.get("coordinateSystem"),
        "stateType": otype,
        "epochFormat": (experiment.get("epoch") or {}).get("format", "UTCGregorian"),
        "epochValue": (experiment.get("epoch") or {}).get("value", "01 Jan 2026 12:00:00.000"),
        "spacecraftName": sc.get("name"),
        "experimentName": experiment.get("experimentName"),
    }
    if experiment.get("events"):
        out["events"] = experiment.get("events")
    if experiment.get("outputs"):
        out["outputs"] = experiment.get("outputs")
    ana = experiment.get("analysis") or {}
    if isinstance(ana, dict) and ana.get("assumeIspSecs") is not None:
        out["ispSecsHint"] = ana.get("assumeIspSecs")
    return out


def apply_sweep_to_extracted(extracted: Dict[str, Any], parameter: str,
                             value: float, body_radius_km: float) -> Dict[str, Any]:
    """Patch one parameter on a pre-normalize extracted dict (a copy)."""
    import copy
    if parameter not in SWEEP_PARAMETERS:
        raise ValueError(
            f"Unknown sweep parameter {parameter!r}: use one of {', '.join(SWEEP_PARAMETERS)}.")
    patched = copy.deepcopy(extracted)
    if parameter == "altitude":
        ecc = 0.0
        orb = patched.get("orbit") or {}
        try:
            ecc = float(orb.get("eccentricity", 0) or 0)
        except (TypeError, ValueError):
            ecc = 0.0
        patched["orbit"] = {"quantity": "semi_major_axis",
                            "valueKm": body_radius_km + float(value),
                            "eccentricity": ecc,
                            "unit": "km"}
    elif parameter == "inclination":
        patched["inclinationDeg"] = float(value)
    elif parameter == "burn_size":
        target = float(value) / 1000.0
        mans = patched.get("maneuvers") or []
        scaled = False
        for m in mans:
            if not isinstance(m, dict):
                continue
            if str(m.get("type", "")).lower() == "impulsiveburn":
                dv = m.get("deltaV")
                try:
                    mag = math.sqrt(sum(float(x) ** 2 for x in dv[:3])) if isinstance(dv, (list, tuple)) else 0
                except (TypeError, ValueError):
                    mag = 0
                if mag > 0:
                    m["deltaV"] = [float(x) * target / mag for x in dv[:3]]
                    scaled = True
                    break
        if not scaled:
            raise ValueError(
                "Burn-size sweep needs an impulsive burn with a delta-V vector: "
                "the base run has none to scale.")
    elif parameter == "mass":
        patched["dryMassKg"] = float(value)
    return patched


def summarize_result(value: float, result: Dict[str, Any]) -> Dict[str, Any]:
    """One compare-table row from a finished pipeline result."""
    traj = (result.get("trajectory") or {}).get("points") or []
    alts = [p.get("altitude_km") for p in traj
            if isinstance(p, dict) and isinstance(p.get("altitude_km"), (int, float))]
    ana = result.get("analysis") or {}
    return {"value": value, "status": result.get("status"),
            "points": (result.get("trajectory") or {}).get("full_count", len(traj)),
            "minAltKm": min(alts) if alts else None,
            "maxAltKm": max(alts) if alts else None,
            "totalDeltaVKmS": ana.get("totalDeltaVKmS"),
            "propellantKg": ana.get("propellantKg")}

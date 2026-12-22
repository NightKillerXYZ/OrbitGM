"""Delta-V and propellant budget from maneuver lists (Tsiolkovsky rocket equation).

Uses only the experiment JSON: burn vectors, Hohmann targets, dry mass and
an Isp. Sequential burns deplete the mass step by step. The initial mass is
the spacecraft dry mass (no separate propellant load is modeled); callers
label the Isp default (300 s) as an assumption.
"""
from __future__ import annotations

import math
from typing import Any, Dict, List

G0_M_S2 = 9.80665


def _hohmann_dvs(r1_km: float, r2_km: float, mu: float) -> List[float]:
    from orbitlab_core.compiler.templates import compute_hohmann_delta_v
    dv1, dv2 = compute_hohmann_delta_v(r1_km, r2_km, mu)
    return [abs(dv1), abs(dv2)]


def _initial_apsis_radii(experiment: Dict[str, Any]) -> Dict[str, float]:
    orbit = experiment.get("initialOrbit") or {}
    els = orbit.get("elements") or {}
    otype = orbit.get("type")
    if otype == "Keplerian":
        a = float(els.get("semiMajorAxisKm", 0))
        e = float(els.get("eccentricity", 0) or 0)
        return {"periapsis": a * (1.0 - e), "apoapsis": a * (1.0 + e)}
    if otype == "ModifiedKeplerian":
        return {"periapsis": float(els.get("radiusPeriapsisKm", 0)),
                "apoapsis": float(els.get("radiusApoapsisKm", 0))}
    if otype == "Equinoctial":
        a = float(els.get("semiMajorAxisKm", 0))
        e = math.sqrt(float(els.get("equinoctialH", 0)) ** 2
                      + float(els.get("equinoctialK", 0)) ** 2)
        return {"periapsis": a * (1.0 - e), "apoapsis": a * (1.0 + e)}
    return {"periapsis": 0.0, "apoapsis": 0.0}


def compute_fuel_budget(experiment: Dict[str, Any], isp_secs: float,
                        mu_km3_s2: float) -> Dict[str, Any]:
    """Compute per-maneuver and total delta-V plus propellant mass."""
    maneuvers = experiment.get("maneuvers") or []
    spacecraft = experiment.get("spacecraft") or {}
    try:
        mass = float(spacecraft.get("dryMassKg", 0))
    except (TypeError, ValueError):
        mass = 0.0
    apses = _initial_apsis_radii(experiment)
    per: List[Dict[str, Any]] = []
    total_dv = 0.0
    for m in maneuvers:
        if not isinstance(m, dict):
            continue
        mtype = m.get("type")
        dvs: List[float] = []
        if mtype == "ImpulsiveBurn":
            bv = (m.get("burnVector") or {}).get("deltaVVectorKmS") or []
            try:
                mag = math.sqrt(sum(float(x) ** 2 for x in bv[:3]))
            except (TypeError, ValueError):
                mag = 0.0
            dvs = [mag]
        elif mtype == "TargetedHohmannTransfer":
            tgt = (m.get("targetObjectives") or {}).get("targetOrbitRadiusKm")
            cond = (m.get("trigger") or {}).get("condition")
            try:
                r2 = float(tgt)
            except (TypeError, ValueError):
                r2 = 0.0
            r1 = apses["periapsis"] if cond == "AtPeriapsis" else apses["apoapsis"]
            if r1 > 0 and r2 > 0 and not math.isclose(r1, r2):
                dvs = _hohmann_dvs(r1, r2, mu_km3_s2)
        for dv in dvs:
            if dv <= 0 or mass <= 0:
                prop = 0.0
            else:
                prop = mass * (1.0 - math.exp(-(dv * 1000.0) / (isp_secs * G0_M_S2)))
            mass = max(0.0, mass - prop)
            total_dv += dv
            per.append({"maneuverId": m.get("id"), "deltaVKmS": dv,
                        "propellantKg": prop})
    prop_total = sum(p["propellantKg"] for p in per)
    return {"totalDeltaVKmS": total_dv, "propellantKg": prop_total,
            "finalMassKg": mass, "ispSecs": isp_secs,
            "maneuvers": per}

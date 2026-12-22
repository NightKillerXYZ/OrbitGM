"""Canonical prompt builder with exact sentence forms."""
from __future__ import annotations
from typing import Any, Dict, Optional

def _fmt_num(v: float) -> str:
    # Preserve enough precision to round-trip binary floats in the prompt.
    if isinstance(v, float) and v.is_integer(): return str(int(v))
    return repr(v) if isinstance(v, float) else str(v)

def _fmt_sma(a: float) -> str:
    return _fmt_num(a)
def build_canonical_prompt(data: Dict[str, Any]) -> str:
    """
    data must contain normalized fields:
    experimentName, spacecraftName, dryMassKg, centralBody,
    semiMajorAxisKm, eccentricity, inclinationDeg, raanDeg, aopDeg, trueAnomalyDeg,
    durationValue, durationUnit (hours|days|seconds|orbital periods), integrator (RungeKutta89|PrinceDormand78),
    forces: None or dict with gravityDegree, gravityOrder, pointMasses, srp flag
    maneuvers: list of dicts with type and params
    cartesian: optional dict with x,y,z,vx,vy,vz
    """
    exp_name = data.get("experimentName") or "DefaultExp"
    sc_name = data.get("spacecraftName") or exp_name
    # SC_<Name> convention: if sc_name doesn't start with SC_, prefix
    from .verify import frontstep_expected_names
    sc_full = frontstep_expected_names(data)[1]
    dry_mass = _fmt_num(data.get("dryMassKg", 500))
    body = data.get("centralBody", "Earth")
    integrator = data.get("integrator", "RungeKutta89")
    # Duration: passthrough unit (seconds|hours|days|orbital periods)
    dur_val = data.get("durationValue")
    dur_unit = data.get("durationUnit", "hours")
    dur_val_fmt = _fmt_num(dur_val) if isinstance(dur_val, (int, float)) else dur_val
    # Cartesian special case
    cartesian = data.get("cartesian")
    if cartesian:
        x=cartesian.get("x"); y=cartesian.get("y"); z=cartesian.get("z")
        vx=cartesian.get("vx"); vy=cartesian.get("vy"); vz=cartesian.get("vz")
        base = f"Configure experiment {exp_name} for {sc_full}, dry mass {dry_mass} kg, in a {body} orbit with Cartesian state: Initial state: r = [{x}, {y}, {z}] km; v = [{vx}, {vy}, {vz}] km/s in Cartesian coordinates; propagate for {dur_val_fmt} {dur_unit} using integrator {integrator}."
        # Still need to handle forces/maneuvers after
    else:
        sma = _fmt_sma(data.get("semiMajorAxisKm", 6778.136))
        ecc = _fmt_num(data.get("eccentricity", 0))
        inc = _fmt_num(data.get("inclinationDeg", 0))
        raan = _fmt_num(data.get("raanDeg", 0))
        aop = _fmt_num(data.get("argumentOfPeriapsisDeg", 0))
        ta = _fmt_num(data.get("trueAnomalyDeg", 0))
        base = f"Configure experiment {exp_name} for {sc_full}, dry mass {dry_mass} kg, in a {body} orbit with semi-major axis {sma} km and eccentricity {ecc}, inclination {inc} degrees, RAAN {raan} degrees, argument of periapsis {aop} degrees, and true anomaly {ta} degrees; propagate for {dur_val_fmt} {dur_unit} using integrator {integrator}."
    # Frame / state-type / epoch (P4): stated only when non-default so every
    # existing prompt is byte-identical.
    _default_frame = ("LunaMJ2000Eq" if body == "Moon" else "%sMJ2000Eq" % body)
    _frame = data.get("frame", _default_frame)
    if _frame and _frame != _default_frame:
        base += f" Use frame {_frame}."
    _state = data.get("stateType", "Cartesian" if cartesian else "Keplerian")
    if _state and _state not in ("Keplerian", "Cartesian"):
        base += f" Express the state as {_state} elements."
    _epoch_fmt = data.get("epochFormat", "UTCGregorian")
    if _epoch_fmt and (_epoch_fmt != "UTCGregorian" or data.get("epochValueStated") or data.get("epochFormatStated")):
        _epoch_val = data.get("epochValue", "")
        base += f" Use epoch {_epoch_val} in {_epoch_fmt}."
    # Events are code-owned (parsed by the pipeline from GMAT reports), so
    # they are NEVER part of the interpreter prompt: the canonical prompt
    # for the interpreter is identical with or without eclipse/contact/
    # ground-station words, and event words cannot alter orbit fields.
    # (The front step still records event hints in normalized["events"] for
    # the pipeline/compiler/GMAT extras path.)
    # Outputs (P6, code-owned): stated only when the front step hints them.
    _outs = data.get("outputs") or {}
    if isinstance(_outs, dict):
        if _outs.get("ephemerisFormat"):
            base += f" Also export an ephemeris in {_outs.get('ephemerisFormat')} format."
        if _outs.get("reportFields"):
            base += " Also write a custom report with fields %s." % (
                ", ".join(_outs.get("reportFields")))
    # Analysis (P7, code-owned): stated Isp only; the 300 s default is
    # applied (and labeled) by the backend, never here.
    if isinstance(data.get("ispSecsHint"), (int, float)) and data.get("ispSecsHint") > 0:
        base += f" Assume specific impulse {data.get('ispSecsHint'):g} s."
    if data.get("stepSizeSecs") is not None:
        base += f" Use an initial integrator step size of {_fmt_num(data['stepSizeSecs'])} seconds."
    for key,label,unit in (("coefficientOfDrag","drag coefficient Cd",""),("dragAreaM2","drag area"," square metres"),("coefficientOfReflectivity","reflectivity coefficient Cr",""),("srpAreaM2","SRP area"," square metres")):
        value=(data.get("spacecraftGeometry") or {}).get(key)
        if value is not None: base += f" Use {label} {_fmt_num(value)}{unit}."
    if data.get("computeFuelBudget") is False:
        base += " Do not calculate a fuel or propellant budget."
    if isinstance(_outs,dict) and _outs.get("ephemerisStepSecs") is not None:
        base += f" Use an ephemeris output step size of {_fmt_num(_outs['ephemerisStepSecs'])} seconds."
    # Forces
    forces = data.get("forces")
    if not isinstance(forces, dict) or not forces:
        forces_sentence = " Use the model's default force settings."
    else:
        parts=[]
        if "gravityDegree" in forces: parts.append(f"gravity degree {forces['gravityDegree']}")
        if "gravityOrder" in forces: parts.append(f"gravity order {forces['gravityOrder']}")
        if "pointMasses" in forces:
            names=forces["pointMasses"]
            parts.append("point masses " + (", ".join(names) if names else "none"))
        drag=forces.get("atmosphericDrag")
        if isinstance(drag,dict) and "enabled" in drag:
            parts.append(("with "+str(drag.get("model") or forces.get("dragModel"))+" drag") if drag["enabled"] and (drag.get("model") or forces.get("dragModel")) else ("drag enabled" if drag["enabled"] else "without drag"))
        elif forces.get("dragModel"): parts.append("with "+str(forces["dragModel"])+" drag")
        if "solarRadiationPressure" in forces: parts.append("solar radiation pressure "+("on" if forces["solarRadiationPressure"] else "off"))
        forces_sentence = " Use " + ", ".join(parts) + "." if parts else " Use the model's default force settings."
    prompt = base + forces_sentence
    # Maneuvers
    maneuvers = data.get("maneuvers", [])
    for m in maneuvers:
        mtype=m.get("type")
        if mtype=="Hohmann":
            target_r = _fmt_num(m.get("targetOrbitRadiusKm"))
            apsis = m.get("apsis", "periapsis")
            sent = f" add maneuver {m.get('id','M1')}: a Hohmann transfer at {apsis} to a target orbit radius of {target_r} km."
            if m.get("targetEccentricity") is not None and float(m.get("targetEccentricity"))!=0:
                sent = sent.rstrip(" .") + f" and target eccentricity {_fmt_num(m.get('targetEccentricity'))}."
                # close sentence: need period
                if not sent.endswith("."):
                    sent+="."
            prompt += sent
        elif mtype=="ImpulsiveBurn":
            # Determine elapsed vs apsis. A burn specified by apsis/target
            # only carries deltaV=None (the verifier skips the vector check
            # for those), so never unpack it blindly and never invent a
            # vector: describe the burn without one in that case.
            def _dv_vec(mm):
                dv=mm.get("deltaV")
                if isinstance(dv,(list,tuple)) and len(dv)>=3:
                    try:
                        v,n,b=float(dv[0]),float(dv[1]),float(dv[2])
                        return "[%s, %s, %s] km/s" % (_fmt_num(v),_fmt_num(n),_fmt_num(b))
                    except (TypeError,ValueError):
                        pass
                return ""
            if m.get("trigger")=="ElapsedTimeSecs":
                sec=_fmt_num(m.get("elapsedSecs",0))
                vec=_dv_vec(m)
                if vec:
                    prompt+= f" Apply an impulsive burn once {sec} sec have elapsed: LocalVNB components {vec}."
                else:
                    prompt+= f" Apply an impulsive burn once {sec} sec have elapsed."
            else:
                apsis=m.get("apsis","apoapsis")
                vec=_dv_vec(m)
                if vec:
                    prompt+= f" At the next {apsis}, apply the LocalVNB burn with V-N-B delta-v {vec}."
                else:
                    prompt+= f" At the next {apsis}, apply the LocalVNB burn."
        else:
            # generic
            prompt+= f" Maneuver {m.get('id')}: {mtype}."
    if data.get("reportInitialSMA"):
        prompt += " Report the starting semi-major axis in kilometres in the existing orbit elements."
    return prompt

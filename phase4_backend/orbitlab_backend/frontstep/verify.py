"""Verify-after check and maneuver id normalization."""
from __future__ import annotations
import math
from typing import Any, Dict, List
import re as _re

def _rel_match(exp: float, got: float, tol=1e-9):
    if exp==0 and got==0:
        return True
    if exp==0 or got==0:
        return abs(exp-got) <= 1e-12
    return abs(exp-got)/abs(exp) <= tol
NAME_PATTERN = _re.compile(r"^[A-Za-z0-9_]{1,30}$")

def sanitize_identifier(name, default="Exp001"):
    """Sanitise to schema pattern ^[A-Za-z0-9_]{1,30}$: invalid chars -> _, truncate 30."""
    if name is None:
        return default
    s = str(name).strip()
    if not s:
        return default
    s = _re.sub(r"[^A-Za-z0-9_]", "_", s)
    if not s:
        return default
    return s[:30]

def frontstep_expected_names(sent):
    """Return (experimentName, spacecraft full name) owned by the front step."""
    exp = sanitize_identifier(sent.get("experimentName") or "DefaultExp", default="DefaultExp")
    base = sanitize_identifier(sent.get("spacecraftName") or exp, default=exp)
    if "spacecraftName" in sent.get("statedFields", ()):
        return exp, base
    full = base if base.startswith("SC_") else f"SC_{base}"
    full = sanitize_identifier(full, default="SC_DefaultExp")[:30]
    # ensure SC_ prefix survived truncation
    if not full.startswith("SC_"):
        full = ("SC_" + full)[-30:]
        full = sanitize_identifier(full, default="SC_DefaultExp")
    return exp, full

def apply_frontstep_names(sent, returned):
    """Override returned names with front-step values. Returns (updated, overrides list)."""
    exp, sc_full = frontstep_expected_names(sent)
    if not isinstance(returned, dict):
        return returned, []
    overrides = []
    got_exp = returned.get("experimentName")
    if got_exp != exp:
        overrides.append({"field": "experimentName", "expected": exp, "got": got_exp})
    returned["experimentName"] = exp
    sc = returned.get("spacecraft")
    if not isinstance(sc, dict):
        returned["spacecraft"] = {"name": sc_full}
        overrides.append({"field": "spacecraft.name", "expected": sc_full, "got": None})
    else:
        got_sc = sc.get("name")
        if got_sc != sc_full:
            overrides.append({"field": "spacecraft.name", "expected": sc_full, "got": got_sc})
        sc["name"] = sc_full
    return returned, overrides


def apply_authoritative_epoch(sent, returned, user_text=""):
    """Override a wrong interpreter epoch with the code-parsed text values.

    When the user text states a date and/or scale (provenance flags on the
    front-step dict) and the interpreter's epoch differs, the stated parts
    win: scale-only keeps the model's date, date-only keeps the model's
    scale. Returns (updated_experiment, warning|None). Raises
    EpochConflict when the text contradicts itself (two scales/dates).
    """
    from orbitlab_backend.orchestrator.errors import EpochConflict
    try:
        from orbitlab_backend.frontstep.extractor import (
            detect_epoch_conflict as _conflict)
    except Exception:
        _conflict = None
    if not isinstance(returned, dict):
        return returned, None
    fmt_stated = bool((sent or {}).get("epochFormatStated"))
    val_stated = bool((sent or {}).get("epochValueStated"))
    if not (fmt_stated or val_stated):
        return returned, None
    if _conflict is not None:
        try:
            problem = _conflict(user_text or "")
        except Exception:
            problem = None
        if problem:
            plain = ("Your request names conflicting epochs (%s), so no "
                     "start epoch was set. State one date and one time "
                     "scale." % problem)
            raise EpochConflict(plain, details={"explanation": plain})
    want_fmt = (sent or {}).get("epochFormat") if fmt_stated else None
    want_val = (sent or {}).get("epochValue") if val_stated else None
    got_epoch = returned.get("epoch")
    got_fmt = got_epoch.get("format") if isinstance(got_epoch, dict) else None
    got_val = got_epoch.get("value") if isinstance(got_epoch, dict) else None
    if want_fmt is None:
        want_fmt = got_fmt
    if want_val is None:
        want_val = got_val
    if want_fmt == got_fmt and want_val == got_val:
        return returned, None
    if not isinstance(returned.get("epoch"), dict):
        returned["epoch"] = {}
    returned["epoch"]["format"] = want_fmt
    returned["epoch"]["value"] = want_val
    warn = ("Epoch set from your text (%s %s); the model had chosen %s."
            % (want_fmt, want_val,
               ("%s %s" % (got_fmt, got_val)
                if got_fmt is not None or got_val is not None
                else "no epoch")))
    return returned, warn


_MISSING_WORDS = {
    "centralBody": "which body it orbits",
    "dryMassKg": "the spacecraft mass",
    "duration": "how long to run it",
    "orbit": "the orbit shape or size",
    "deltaV": "the burn size",
    "orbit.quantity (is it an altitude or a radius?)":
        "whether the orbit number is an altitude or a radius",
}


def plain_missing_words(missing) -> str:
    """Human words for missing-field lists (never raw field names)."""
    try:
        words = [_MISSING_WORDS.get(str(m), str(m)) for m in (missing or [])]
        seen = list(dict.fromkeys(w for w in words if w))
        return ", ".join(seen) if seen else "a few more mission details"
    except Exception:
        return "a few more mission details"


def verify_experiment(sent: Dict[str,Any], returned: Dict[str,Any]) -> List[Dict[str,Any]]:
    # Names are owned by Python (see apply_frontstep_names); never report them here.
    mismatches=[]
    # centralBody
    if sent.get("centralBody") != returned.get("centralBody"):
        mismatches.append({"field":"centralBody","expected":sent.get("centralBody"),"got":returned.get("centralBody")})
    # Explicit defaults must survive as well as non-default values.
    orbit_ret = returned.get("initialOrbit") or {}
    _s_body = sent.get("centralBody", "Earth")
    _default_frame = ("LunaMJ2000Eq" if _s_body == "Moon" else "%sMJ2000Eq" % _s_body)
    if isinstance(sent.get("frame"), str) and (sent.get("frame") != _default_frame or sent.get("frameStated") or
            isinstance(orbit_ret,dict) and "coordinateSystem" in orbit_ret):
        g_frame = orbit_ret.get("coordinateSystem") if isinstance(orbit_ret, dict) else None
        if g_frame != sent.get("frame"):
            mismatches.append({"field":"initialOrbit.coordinateSystem","expected":sent.get("frame"),"got":g_frame})
    if isinstance(sent.get("stateType"), str) and sent.get("stateType") not in (
            None, "", "Keplerian", "Cartesian"):
        g_type = orbit_ret.get("type") if isinstance(orbit_ret, dict) else None
        if g_type != sent.get("stateType"):
            mismatches.append({"field":"initialOrbit.type","expected":sent.get("stateType"),"got":g_type})
    if sent.get("epochValueStated"):
        epoch=returned.get("epoch")
        actual=epoch.get("value") if isinstance(epoch,dict) else None
        if actual!=sent["epochValue"]:
            mismatches.append(dict(field="epoch.value",expected=sent["epochValue"],got=actual))
    if sent.get("epochFormatStated") or (isinstance(sent.get("epochFormat"), str) and sent.get("epochFormat") not in (
            None, "", "UTCGregorian")):
        g_epoch = returned.get("epoch") or {}
        g_fmt = g_epoch.get("format") if isinstance(g_epoch, dict) else None
        if g_fmt != sent.get("epochFormat"):
            mismatches.append({"field":"epoch.format","expected":sent.get("epochFormat"),"got":g_fmt})
    # outputs (P6, code-owned): compared when the front step hints them.
    s_outs = sent.get("outputs") or {}
    g_outs = returned.get("outputs") or {}
    if isinstance(s_outs, dict) and s_outs:
        if "ephemerisFormat" in s_outs:
            if (g_outs.get("ephemerisFormat") if isinstance(g_outs, dict) else None) != s_outs["ephemerisFormat"]:
                mismatches.append({"field":"outputs.ephemerisFormat","expected":s_outs["ephemerisFormat"],"got":(g_outs.get("ephemerisFormat") if isinstance(g_outs, dict) else None)})
        if "reportFields" in s_outs:
            g_rf = g_outs.get("reportFields") if isinstance(g_outs, dict) else None
            if list(g_rf or []) != list(s_outs["reportFields"]):
                mismatches.append({"field":"outputs.reportFields","expected":s_outs["reportFields"],"got":g_rf})
    # Events are code-owned (the pipeline parses GMAT locator reports; the
    # interpreter is never asked for them), so they are never compared here.
    # An interpreter that echoes or drops events passes either way; the
    # pipeline carries the front-step hints forward after verification.
    # dryMassKg
    s_mass=sent.get("dryMassKg"); g_mass=(returned.get("spacecraft") or {}).get("dryMassKg") if isinstance(returned.get("spacecraft"), dict) else returned.get("dryMassKg")
    if s_mass is not None:
        if type(g_mass) not in (int,float) or not _rel_match(float(s_mass), g_mass):
            mismatches.append({"field":"dryMassKg","expected":s_mass,"got":g_mass})
    # orbit elements
    s_sma=sent.get("semiMajorAxisKm"); s_ecc=sent.get("eccentricity")
    # returned may have Keplerian
    orbit=returned.get("initialOrbit") or {}
    elems=orbit.get("elements") if isinstance(orbit, dict) else {}
    if not isinstance(elems,dict): elems={}
    if not isinstance(orbit,dict): orbit={}
    state=sent.get("stateType")
    if state in ("Cartesian","Keplerian") and orbit.get("type")!=state:
        mismatches.append(dict(field="initialOrbit.type",expected=state,got=orbit.get("type")))
    if sent.get("cartesian"):
        for key,value in sent["cartesian"].items():
            field=key+("KmS" if key.startswith("v") else "Km")
            got=elems.get(field)
            if type(got) not in (int,float) or not math.isclose(value,got,abs_tol=1e-9):
                mismatches.append(dict(field="initialOrbit.elements."+field,expected=value,got=got))
    if state in ("ModifiedKeplerian","Equinoctial") and sent.get("semiMajorAxisKm") is not None:
        from .conversions import requested_state_from_keplerian
        expected=requested_state_from_keplerian(sent)["elements"]
        for key,value in expected.items():
            got=elems.get(key)
            if type(got) not in (int,float) or not math.isclose(value,got,abs_tol=1e-9):
                mismatches.append(dict(field="initialOrbit.elements."+key,expected=value,got=got))
    if state in (None,"Keplerian") and not sent.get("cartesian"):
        for key in ("semiMajorAxisKm","eccentricity","inclinationDeg","raanDeg","argumentOfPeriapsisDeg","trueAnomalyDeg"):
            if (key in ("raanDeg","argumentOfPeriapsisDeg","trueAnomalyDeg") and key not in elems
                    and sent.get(key)==0 and key not in sent.get("statedFields",())):
                continue
            if sent.get(key) is not None and type(elems.get(key)) not in (int,float):
                mismatches.append(dict(field=key,expected=sent[key],got=elems.get(key)))
    g_sma=elems.get("semiMajorAxisKm") if isinstance(elems, dict) else None
    g_ecc=elems.get("eccentricity") if isinstance(elems, dict) else None
    if s_sma is not None and g_sma is not None:
        if abs(float(s_sma)-float(g_sma)) > 0.001:
            mismatches.append({"field":"semiMajorAxisKm","expected":s_sma,"got":g_sma})
    if s_ecc is not None and g_ecc is not None:
        if not _rel_match(float(s_ecc), float(g_ecc)):
            mismatches.append({"field":"eccentricity","expected":s_ecc,"got":g_ecc})
    # inclination etc
    for field in ["inclinationDeg","raanDeg","argumentOfPeriapsisDeg","trueAnomalyDeg"]:
        s_val=sent.get(field)
        # map to returned elements keys
        key_map={"inclinationDeg":"inclinationDeg","raanDeg":"raanDeg","argumentOfPeriapsisDeg":"argumentOfPeriapsisDeg","trueAnomalyDeg":"trueAnomalyDeg"}
        g_val=elems.get(key_map[field]) if isinstance(elems, dict) else None
        if s_val is not None and g_val is not None:
            if not _rel_match(float(s_val), float(g_val)):
                mismatches.append({"field":field,"expected":s_val,"got":g_val})
    # integrator
    s_int=sent.get("integrator"); g_int=(returned.get("propagation") or {}).get("integrator") if isinstance(returned.get("propagation"), dict) else None
    if s_int and s_int != g_int:
        mismatches.append({"field":"integrator","expected":s_int,"got":g_int})
    # stopCondition
    s_dur=sent.get("durationValue"); s_unit=sent.get("durationUnit"); s_stop=sent.get("stopConditionType")
    g_stop=(returned.get("propagation") or {}).get("stopCondition") if isinstance(returned.get("propagation"), dict) else None
    if s_stop and (not isinstance(g_stop,dict) or g_stop.get("value") is None):
        mismatches.append(dict(field="stopCondition.value",expected=s_dur,got=None))
    if isinstance(g_stop, dict) and s_stop:
        if g_stop.get("type") != s_stop:
            mismatches.append({"field":"stopCondition.type","expected":s_stop,"got":g_stop.get("type")})
        # value check
        if s_dur is not None and g_stop.get("value") is not None:
            if not _rel_match(float(s_dur), float(g_stop.get("value"))):
                mismatches.append({"field":"stopCondition.value","expected":s_dur,"got":g_stop.get("value")})
    # forces if explicit
    s_forces=sent.get("forces")
    g_forces=returned.get("forceModel")
    if not isinstance(g_forces,dict):g_forces={}
    if s_forces and isinstance(s_forces, dict) and isinstance(g_forces, dict):
        for k in ["gravityDegree","gravityOrder","solarRadiationPressure"]:
            if k in s_forces:
                if s_forces[k] != g_forces.get(k):
                    mismatches.append({"field":f"forceModel.{k}","expected":s_forces[k],"got":g_forces.get(k)})
        if isinstance(s_forces.get("pointMasses"),list):
            if not isinstance(g_forces.get("pointMasses"),list) or set(s_forces["pointMasses"]) != set(g_forces["pointMasses"]):
                mismatches.append({"field":"forceModel.pointMasses","expected":s_forces["pointMasses"],"got":g_forces.get("pointMasses")})
        drag=(s_forces.get("atmosphericDrag") or {}).get("enabled")
        actual=(g_forces.get("atmosphericDrag") or {}).get("enabled")
        if drag is not None and actual is not drag:
            mismatches.append(dict(field="forceModel.atmosphericDrag.enabled",expected=drag,got=actual))
        # Effective drag model: explicit dragModel wins, else the legacy
        # atmosphericDrag.model. Compared only when the user stated one.
        if "dragModel" in s_forces:
            g_drag = g_forces.get("dragModel")
            if not isinstance(g_drag, str) or not g_drag:
                _g_atm = g_forces.get("atmosphericDrag")
                g_drag = _g_atm.get("model") if isinstance(_g_atm, dict) else None
            if g_drag != s_forces["dragModel"]:
                mismatches.append({"field":"forceModel.dragModel","expected":s_forces["dragModel"],"got":g_drag})
    # Maneuvers must preserve type, trigger, time, frame and every vector
    # component. Missing values are mismatches, not implicit successes.
    s_mans=sent.get("maneuvers",[]) or []
    g_mans=returned.get("maneuvers",[]) or []
    if len(s_mans)!=len(g_mans):
        mismatches.append({"field":"maneuvers.count","expected":len(s_mans),"got":len(g_mans)})
    else:
        for i,(sm,gm) in enumerate(zip(s_mans,g_mans)):
            if not isinstance(gm,dict):
                mismatches.append({"field":f"maneuvers[{i}]","expected":sm,"got":gm}); continue
            wanted_type="TargetedHohmannTransfer" if sm.get("type")=="Hohmann" else sm.get("type")
            if wanted_type and gm.get("type")!=wanted_type:
                mismatches.append({"field":f"maneuvers[{i}].type","expected":wanted_type,"got":gm.get("type")})
            trigger=gm.get("trigger") if isinstance(gm.get("trigger"),dict) else {}
            wanted_trigger=sm.get("trigger")
            if sm.get("type")=="Hohmann": wanted_trigger={"periapsis":"AtPeriapsis","apoapsis":"AtApoapsis"}.get(str(sm.get("apsis","")).lower())
            if wanted_trigger and trigger.get("condition")!=wanted_trigger:
                mismatches.append({"field":f"maneuvers[{i}].trigger.condition","expected":wanted_trigger,"got":trigger.get("condition")})
            if sm.get("elapsedSecs") is not None:
                got=trigger.get("elapsedSecs"); expected=sm["elapsedSecs"]
                if not isinstance(got,(int,float)) or isinstance(got,bool) or not _rel_match(float(expected),float(got)):
                    mismatches.append({"field":f"maneuvers[{i}].trigger.elapsedSecs","expected":expected,"got":got})
            if sm.get("targetOrbitRadiusKm") is not None:
                objectives=gm.get("targetObjectives") or {}; got=objectives.get("targetOrbitRadiusKm") if isinstance(objectives,dict) else None
                expected=sm["targetOrbitRadiusKm"]
                if not isinstance(got,(int,float)) or isinstance(got,bool) or not _rel_match(float(expected),float(got)):
                    mismatches.append({"field":f"maneuvers[{i}].targetOrbitRadiusKm","expected":expected,"got":got})
            if sm.get("deltaV") is not None:
                vector=gm.get("burnVector") if isinstance(gm.get("burnVector"),dict) else {}
                frame=vector.get("coordinateSystem","LocalVNB")
                if frame!="LocalVNB": mismatches.append({"field":f"maneuvers[{i}].burnVector.coordinateSystem","expected":"LocalVNB","got":frame})
                got=vector.get("deltaVVectorKmS"); expected=sm["deltaV"]
                if not isinstance(got,(list,tuple)) or len(got)!=3:
                    mismatches.append({"field":f"maneuvers[{i}].deltaV","expected":expected,"got":got})
                else:
                    for j,(x,y) in enumerate(zip(expected,got)):
                        if not isinstance(y,(int,float)) or isinstance(y,bool) or not _rel_match(float(x),float(y)):
                            mismatches.append({"field":f"maneuvers[{i}].deltaV[{j}]","expected":x,"got":y})
    if sent.get("integratorStated"):
        actual_integrator=(returned.get("propagation") or {}).get("integrator")
        if actual_integrator != sent.get("integrator"):
            mismatches.append({"field":"propagation.integrator","expected":sent.get("integrator"),"got":actual_integrator})
    # Explicit additions are checked even when the model omits their parent object.
    checks=[]
    if "stepSizeSecs" in sent: checks.append(("propagation.stepSizeSecs",sent["stepSizeSecs"],(returned.get("propagation") or {}).get("stepSizeSecs")))
    for key,value in (sent.get("spacecraftGeometry") or {}).items():
        checks.append(("spacecraft."+key,value,(returned.get("spacecraft") or {}).get(key)))
    if "computeFuelBudget" in sent: checks.append(("analysis.computeFuelBudget",sent["computeFuelBudget"],(returned.get("analysis") or {}).get("computeFuelBudget")))
    if "ispSecsHint" in sent and sent["ispSecsHint"] is not None: checks.append(("analysis.assumeIspSecs",sent["ispSecsHint"],(returned.get("analysis") or {}).get("assumeIspSecs")))
    if "ephemerisStepSecs" in (sent.get("outputs") or {}): checks.append(("outputs.ephemerisStepSecs",sent["outputs"]["ephemerisStepSecs"],(returned.get("outputs") or {}).get("ephemerisStepSecs")))
    for field, expected, got in checks:
        equal = type(got) is bool and got == expected if isinstance(expected,bool) else isinstance(got,(int,float)) and not isinstance(got,bool) and _rel_match(float(expected),float(got))
        if not equal: mismatches.append({"field":field,"expected":expected,"got":got})
    return mismatches

def normalize_maneuver_ids(experiment: Dict[str,Any]) -> Dict[str,Any]:
    mans=experiment.get("maneuvers", [])
    for idx, m in enumerate(mans):
        # Assign M1, M2,... by order
        m["id"] = f"M{idx+1}"
    return experiment


def _plain_num(v):
    """Compact scalar for user messages (ints stay ints). Non-scalars -> ''."""
    try:
        if isinstance(v, bool):
            return str(v)
        f = float(v)
    except (TypeError, ValueError):
        return ""
    if f == int(f) and abs(f) < 1e15:
        return str(int(f))
    return "%g" % f


def _plain_pair(exp_v, got_v):
    """Display strings for an (expected, got) pair that never look equal
    when the values differ: start compact (%g) and add digits until the two
    strings differ."""
    exp_s, got_s = _plain_num(exp_v), _plain_num(got_v)
    if exp_s and got_s and exp_s == got_s:
        try:
            fe, fg = float(exp_v), float(got_v)
        except (TypeError, ValueError):
            return exp_s, got_s
        if fe != fg:
            for prec in (10, 14, 17):
                e2, g2 = ("%.*g" % (prec, fe)), ("%.*g" % (prec, fg))
                if e2 != g2:
                    return e2, g2
            return repr(fe), repr(fg)
    return exp_s, got_s


def apply_authoritative_sunsync(sent, returned):
    """Override the interpreter's inclination with the code-computed
    sun-synchronous value when close (<= 1 deg).

    Returns (returned, warning_or_None). Far-off values are left alone so
    verify_experiment still rejects them. Never raises; never mutates the
    input (works on the elements dict in place of the passed mapping and
    returns it).
    """
    try:
        authoritative = (sent or {}).get("sunSyncIncDeg", None)
        if authoritative is None:
            return returned, None
        orbit = (returned or {}).get("initialOrbit") or {}
        elems = orbit.get("elements") if isinstance(orbit, dict) else None
        if not isinstance(elems, dict):
            return returned, None
        got = elems.get("inclinationDeg", None)
        try:
            diff = abs(float(got) - float(authoritative))
        except (TypeError, ValueError):
            return returned, None
        if diff <= 1.0:
            elems["inclinationDeg"] = float(authoritative)
            if diff > 1e-9:
                return returned, (
                    "sun-sync inclination set to code-computed %.3f deg "
                    "(model gave %s deg)." % (float(authoritative),
                                              _plain_num(got)))
            return returned, None
        return returned, None
    except Exception:
        return returned, None


# Features the shipped interpreter does not support: when the user asks for
# one and the mismatch lands on its field, say so instead of the generic
# text (field sets mirror verify_experiment).
_OUTER_PLANETS = ("Saturn", "Uranus", "Neptune")


def _model_generation_claims_old():
    """True only when the operator configured an old serving generation
    (ORBITLAB_MODEL_GENERATION names a pre-v2.2 model). Unset (the default)
    means unknown: never claim the model is old, show the real mismatch."""
    try:
        import os as _os
        g = (_os.environ.get("ORBITLAB_MODEL_GENERATION", "") or "").strip().lower()
    except Exception:
        return False
    return (g in ("old", "v1", "v2.1", "v2.1.1", "2.1", "2.1.1")
            or g.startswith("v2.1") or g.startswith("2.1"))

_FRAME_MISMATCH_FIELDS = {"initialOrbit.coordinateSystem"}
_STATE_MISMATCH_FIELDS = {"initialOrbit.type"}
_EPOCH_MISMATCH_FIELDS = {"epoch.format"}
_FORCE_MISMATCH_FIELDS = {"forceModel.gravityDegree", "forceModel.gravityOrder",
                          "forceModel.dragModel", "forceModel.solarRadiationPressure",
                          "forceModel.pointMasses"}


def _unsupported_option(user_text, sent, field):
    """(plain newer-model message) or None. Lazy extractor imports (the
    extractor imports this module, so top-level imports would cycle)."""
    try:
        from orbitlab_backend.frontstep.extractor import (
            _EPOCH_FORMAT_ALIASES, _FRAME_ALIASES, _STATE_ALIASES,
            parse_force_specs,
        )
    except Exception:
        return None
    low = (user_text or "").lower()
    body = (sent or {}).get("centralBody", "Earth")
    # Frames (non-default only).
    try:
        default_frame = ("LunaMJ2000Eq" if body == "Moon" else "%sMJ2000Eq" % body)
        for alias, canon in _FRAME_ALIASES.items():
            if alias in low and canon != default_frame:
                if field in _FRAME_MISMATCH_FIELDS:
                    label = ("Earth-fixed" if canon == "EarthFixed"
                             else "%s (%s)" % (alias.strip(), canon))
                    return ("This option (%s frame) needs the newer model; "
                            "try again without it." % label)
                break
    except Exception:
        pass
    # State types (Cartesian/Keplerian are supported).
    try:
        for alias, canon in _STATE_ALIASES.items():
            if alias in low and canon in ("ModifiedKeplerian", "Equinoctial"):
                if field in _STATE_MISMATCH_FIELDS:
                    return ("This option (%s elements) needs the newer model; "
                            "try again without it." % canon)
                break
    except Exception:
        pass
    # Epoch scales (anything beyond UTC Gregorian): only claimed when the
    # served model really is older (ORBITLAB_MODEL_GENERATION says so);
    # otherwise the real field mismatch below applies.
    try:
        if _model_generation_claims_old():
            for key in ("tdb", "tt", "tai"):
                if _re.search(r"(?i)\b%s\b" % key, user_text or ""):
                    if field in _EPOCH_MISMATCH_FIELDS:
                        return ("This option (%s epoch) needs the newer model; "
                                "try again without it." % key.upper())
                    break
            if _re.search(r"(?i)\bmod(?:ified)?\s*julian\b", user_text or ""):
                if field in _EPOCH_MISMATCH_FIELDS:
                    return ("This option (ModJulian epoch) needs the newer model; "
                            "try again without it.")
    except Exception:
        pass
    # Force-model options (only when the user stated them).
    try:
        specs, _notes = parse_force_specs(user_text or "")
        if specs:
            if field in ("forceModel.gravityDegree", "forceModel.gravityOrder") \
                    and ("gravityDegree" in specs or "gravityOrder" in specs):
                return ("This option (custom gravity field degree/order) needs "
                        "the newer model; try again without it.")
            if field == "forceModel.dragModel" and "dragModel" in specs:
                return ("This option (drag model %s) needs the newer model; "
                        "try again without it." % specs["dragModel"])
            if field == "forceModel.solarRadiationPressure" \
                    and specs.get("srpEnabled") is False:
                return ("This option (solar radiation pressure off) needs the "
                        "newer model; try again without it.")
            if field == "forceModel.pointMasses" and "pointMasses" in specs:
                return ("This option (third-body perturbers %s) needs the newer "
                        "model; try again without it." % ", ".join(specs["pointMasses"]))
        if field == "forceModel.pointMasses":
            # Perturber requests may be worded without "point mass"
            # ("include Jupiter as a third-body perturber").
            _found = [b for b in ("Luna", "Moon", "Sun", "Jupiter", "Mars",
                                   "Mercury", "Venus", "Earth")
                      if _re.search(r"(?i)\b%s\b" % b, user_text or "")]
            if _found and _re.search(r"(?i)perturber|third[\s-]?body|point[\s-]?mass",
                                     user_text or ""):
                return ("This option (third-body perturbers %s) needs the newer "
                        "model; try again without it." % ", ".join(_found))
    except Exception:
        pass
    # Outer planets as central body.
    try:
        if field == "centralBody" and body in _OUTER_PLANETS:
            return ("This option (%s) needs the newer model; "
                    "try again without it." % body)
    except Exception:
        pass
    return None


def _describe_first(field, expected, got, sent, user_text):
    """Plain-words sentence for one mismatch (values echoed only when they
    are plain scalars, so raw model text/URLs/paths can never leak; numeric
    pairs always print with enough digits to show the actual difference)."""
    exp_s, got_s = _plain_pair(expected, got)
    both = bool(exp_s) and bool(got_s)
    if field == "semiMajorAxisKm":
        try:
            from orbitlab_backend.frontstep.conversions import BODY_RADII_KM
            from orbitlab_backend.frontstep.extractor import orbit_size_states_radius_or_sma
            radius = BODY_RADII_KM.get((sent or {}).get("centralBody", "Earth"))
        except Exception:
            radius = None
        if radius is not None and not orbit_size_states_radius_or_sma(user_text or ""):
            try:
                alt = float(expected) - radius
            except (TypeError, ValueError):
                alt = None
            if alt is not None and both:
                alt_s, got_s = _plain_pair(alt, got)
                return ("You asked for a %s km altitude, but the model set %s km "
                        "as the orbit radius." % (alt_s, got_s))
        if both:
            return ("You asked for a semi-major axis of %s km, but the model "
                    "set %s km." % (exp_s, got_s))
    elif field == "eccentricity" and both:
        return ("You asked for eccentricity %s, but the model set %s."
                % (exp_s, got_s))
    elif field in ("inclinationDeg", "raanDeg", "argumentOfPeriapsisDeg",
                   "trueAnomalyDeg") and both:
        label = {"inclinationDeg": "inclination", "raanDeg": "RAAN",
                 "argumentOfPeriapsisDeg": "argument of periapsis",
                 "trueAnomalyDeg": "true anomaly"}[field]
        return ("You asked for %s of %s degrees, but the model set %s degrees."
                % (label, exp_s, got_s))
    elif field == "epoch.format":
        if isinstance(expected, str) and isinstance(got, str):
            if "://" not in expected and "://" not in got:
                return ("You asked for the %s epoch, but the model set %s."
                        % (expected, got))
        plain_field = "epoch format"
        return ("You asked for %s, but the model set a different value."
                % plain_field)
    elif field == "centralBody" and isinstance(expected, str) and isinstance(got, str):
        if "://" not in expected and "://" not in got:
            return ("You asked for %s, but the model set %s as the central body."
                    % (expected, got))
    elif field == "dryMassKg" and both:
        return ("You asked for a %s kg spacecraft, but the model set %s kg."
                % (exp_s, got_s))
    elif field == "stopCondition.value":
        try:
            unit = (sent or {}).get("durationUnit", "")
        except Exception:
            unit = ""
        if both:
            return ("You asked for a %s %s run, but the model set %s %s."
                    % (exp_s, unit, got_s, unit))
    elif field == "stopCondition.type" and isinstance(expected, str) and isinstance(got, str):
        return ("You asked the run to stop on %s, but the model set %s."
                % (expected, got))
    elif field == "maneuvers.count":
        return ("You asked for %s maneuver(s), but the model set %s."
                % (exp_s or expected, got_s or got))
    elif field.startswith("maneuvers[") and ".deltaV[" in field:
        try:
            from orbitlab_backend.frontstep.extractor import parse_burn_sizes
            mentions = parse_burn_sizes(user_text or "")
        except Exception:
            mentions = []
        if mentions and got_s:
            value, is_ms = mentions[0]
            return ("You asked for a %g %s burn, but the model set %s km/s."
                    % (value, "m/s" if is_ms else "km/s", got_s))
        if both:
            return ("You asked for a burn of %s km/s, but the model set %s km/s."
                    % (exp_s, got_s))
    elif field.startswith("maneuvers[") and field.endswith("targetOrbitRadiusKm") and both:
        return ("You asked for a Hohmann transfer to %s km radius, but the model "
                "set %s km." % (exp_s, got_s))
    elif field == "integrator" and isinstance(expected, str) and isinstance(got, str):
        return ("You asked for %s, but the model set %s as the integrator."
                % (expected, got))
    elif field.startswith("forceModel.") and both:
        label = {"forceModel.gravityDegree": "gravity degree",
                 "forceModel.gravityOrder": "gravity order",
                 "forceModel.dragModel": "drag model",
                 "forceModel.solarRadiationPressure": "solar radiation pressure",
                 "forceModel.pointMasses": "point masses"}.get(field, field)
        return ("You asked for %s %s, but the model set %s."
                % (label, exp_s, got_s))
    # Default: name the field, never echo raw values.
    plain_field = field.replace("initialOrbit.", "orbit ").replace(".", " ")
    return ("You asked for %s, but the model set a different value."
            % plain_field)


def describe_verify_failure(mismatches, sent, user_text):
    """One plain-words sentence for the FIRST verify mismatch.

    Names the field with units; unsupported-feature requests get the
    newer-model message. Never raises; never echoes raw model text.
    """
    try:
        if not mismatches:
            return "The interpreter answer did not match what you asked."
        first = mismatches[0] if isinstance(mismatches[0], dict) else {}
        field = first.get("field", "unknown")
        newer = _unsupported_option(user_text, sent, field)
        if newer:
            return newer
        return _describe_first(field, first.get("expected"), first.get("got"),
                               sent, user_text)
    except Exception:
        return "The interpreter answer did not match what you asked."

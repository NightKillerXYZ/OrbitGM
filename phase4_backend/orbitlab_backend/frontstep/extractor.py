"""Front-step extractor orchestrating deterministic conversions."""
from __future__ import annotations
import logging
import math
import re
from typing import Any, Dict, List, Optional
from .conversions import BODY_RADII_KM, sma_from_circular_altitude, sma_from_periapsis_altitude, sma_and_ecc_from_apses_altitudes, convert_miles_to_km, convert_m_to_km, convert_au_to_km, radians_to_degrees, convert_duration_to_hours_or_days
from .verify import sanitize_identifier



_logger = logging.getLogger("orbitlab.frontstep")



def _safe_summary(exc):

    kind = type(exc).__name__

    msg = str(exc)

    return kind, msg[:200]



def _log_extractor_failure(exc):

    kind, summary = _safe_summary(exc)

    _logger.warning("extractor failed (%s); falling back to regex: %s", kind, summary)



def _log_extractor_ok(extracted):

    try:

        names = sorted(k for k in dict(extracted or {}).keys())

    except Exception:

        names = []

    _logger.info("extractor ok; fields: %s", ",".join(names))



def _usable_delta_v(m):
    """True when a normalized maneuver carries a usable 3-component delta-V."""
    try:
        dv = m.get("deltaV") if isinstance(m, dict) else None
    except AttributeError:
        return False
    if not isinstance(dv, (list, tuple)) or len(dv) < 3:
        return False
    try:
        return all(float(x) == float(x) for x in dv[:3])
    except (TypeError, ValueError):
        return False


def _missing_burn_size(maneuvers):
    """ImpulsiveBurn entries without a usable delta-V cannot run.

    Burns defined by a target radius/altitude alone carry deltaV=None
    (which verify.py treats as "do not check the vector"), so the front
    step stops here with a missing-field result instead of letting the
    prompt builder invent numbers. Hohmann transfers need no delta-V.
    """
    try:
        mans = maneuvers if isinstance(maneuvers, list) else []
    except Exception:
        return []
    for m in mans:
        if not isinstance(m, dict):
            continue
        mtype = m.get("type")
        if isinstance(mtype, str) and mtype.lower() == "impulsiveburn" and not _usable_delta_v(m):
            return ["deltaV"]
    return []


_BURN_UNIT_RE = re.compile(
    r"(?P<value>\d+(?:\.\d+)?)\s*(?P<unit>km/s|m/s|kilometers?\s+per\s+second|kilometres?\s+per\s+second|meters?\s+per\s+second|metres?\s+per\s+second|km/sec|m/sec|kps|mps)\b",
    re.IGNORECASE,
)
_MS_FAMILY = frozenset(["m/s", "meter per second", "meters per second",
                        "metre per second", "metres per second",
                        "m/sec", "mps"])


def _canon_burn_unit(unit: str) -> str:
    u = re.sub(r"\s+", " ", unit.strip().lower())
    if u in ("kilometer per second", "kilometers per second",
             "kilometre per second", "kilometres per second",
             "km/sec", "kps"):
        return "km/s"
    return "m/s" if u in _MS_FAMILY else u


def parse_burn_sizes(user_text: str):
    """Deterministic (number, km/s-per-unit) burn mentions in text order.

    The user's text is the source of truth for burn size: the model schema
    carries deltaVKmS with no unit field, so a "100 m/s" phrasing copied
    verbatim becomes a 1000x error downstream. Returns a list of
    (value, is_ms) with is_ms True for metre-per-second phrasings.
    """
    out = []
    try:
        for m in _BURN_UNIT_RE.finditer(user_text or ""):
            try:
                value = float(m.group("value"))
            except (TypeError, ValueError):
                continue
            out.append((value, _canon_burn_unit(m.group("unit")) == "m/s"))
    except Exception:
        pass
    return out


def reconcile_burn_units(maneuvers, user_text):
    """Correct extractor delta-V magnitudes against the user's stated units.

    Pairs impulsive burns carrying a usable delta-V with burn-size mentions
    from the user text in order (single-single, or equal counts). When the
    magnitudes differ by more than 1% the magnitude is corrected to the
    user's value, keeping the extractor's direction, and a note is returned.
    """
    notes = []
    try:
        burns = [m for m in (maneuvers or [])
                 if isinstance(m, dict) and _usable_delta_v(m)]
        mentions = parse_burn_sizes(user_text)
        if not burns or not mentions:
            return maneuvers, notes
        if not (len(mentions) == 1 or len(mentions) == len(burns)):
            return maneuvers, notes
        for idx, m in enumerate(burns):
            value, is_ms = mentions[0] if len(mentions) == 1 else mentions[idx]
            expected = value / 1000.0 if is_ms else value
            mag = math.sqrt(sum(float(x) ** 2 for x in m["deltaV"][:3]))
            if mag <= 0 or expected <= 0:
                continue
            if abs(mag - expected) / expected > 0.01:
                scale = expected / mag
                m["deltaV"] = [float(x) * scale for x in m["deltaV"]]
                notes.append(
                    "burn_size_unit_corrected: user text says %g %s but the "
                    "extracted burn was %g km/s; corrected to %g km/s keeping "
                    "the extracted direction." % (
                        value, "m/s" if is_ms else "km/s", mag, expected)
                )
    except Exception:
        pass
    return maneuvers, notes


_HOHMANN_ALT_RE = re.compile(
    r"(?i)(?:hohmann|transfer)\b[^.]{0,200}?\bto\b[^.]{0,120}?"
    r"(\d+(?:\.\d+)?)\s*km\s*altitude")
_HOHMANN_PREALT_RE = re.compile(
    r"(?i)(?:hohmann|transfer)\b[^.;]{0,200}?\bto\b[^.;]{0,120}?"
    r"\b(?:altitude|height)\s*(?:of|=)?\s*(\d+(?:\.\d+)?)\s*km\b")
_HOHMANN_RAD_RE = re.compile(
    r"(?i)(?:hohmann|transfer)\b[^.]{0,200}?\bto\b[^.]{0,120}?"
    r"(\d+(?:\.\d+)?)\s*km\s*(?:radius|from\s+the\s+cent(?:er|re)"
    r"|from\s+cent(?:er|re))")
_HOHMANN_PRERAD_RE = re.compile(
    r"(?i)(?:hohmann|transfer)\b[^.]{0,200}?\bto\b[^.]{0,120}?"
    r"(?:target\s+orbit\s+radius|orbit(?:al)?\s+radius(?:\s+of)?|radius"
    r"|from\s+the\s+cent(?:er|re)|from\s+cent(?:er|re))\s+"
    r"(\d+(?:\.\d+)?)\s*km(?!\s*altitude)")


def parse_hohmann_targets(user_text):
    """Transfer-target mentions as (value, kind) with kind 'altitude' or
    'radius'. Only explicit wording counts; bare numbers are ignored. A
    trailing 'altitude' beats a leading 'radius'."""
    out = []
    text = user_text or ""
    try:
        for m in _HOHMANN_ALT_RE.finditer(text):
            out.append((float(m.group(1)), "altitude"))
        for m in _HOHMANN_PREALT_RE.finditer(text):
            out.append((float(m.group(1)), "altitude"))
        for m in _HOHMANN_RAD_RE.finditer(text):
            out.append((float(m.group(1)), "radius"))
        for m in _HOHMANN_PRERAD_RE.finditer(text):
            out.append((float(m.group(1)), "radius"))
    except Exception:
        pass
    return out


def reconcile_hohmann_target(maneuvers, user_text, body_radius_km):
    """Altitude-worded Hohmann targets are altitudes: add the body radius.

    Matches each Hohmann maneuver's target against transfer-target mentions
    in the user text (relative tolerance 1%). Radius/from-center wording
    leaves the target untouched, as do unmatched or already-converted
    targets. Returns (maneuvers, notes).
    """
    notes = []
    try:
        mentions = parse_hohmann_targets(user_text)
        if not mentions:
            return maneuvers, notes
        for m in (maneuvers or []):
            if not isinstance(m, dict):
                continue
            if str(m.get("type", "")).lower() not in (
                    "hohmann", "hohmann_transfer",
                    "targetedhohmanntransfer"):
                continue
            key = ("targetOrbitRadiusKm" if "targetOrbitRadiusKm" in m
                   else ("targetRadiusKm" if "targetRadiusKm" in m else None))
            if key is None:
                continue
            try:
                tgt = float(m[key])
            except (TypeError, ValueError):
                continue
            if tgt <= 0:
                continue
            for value, kind in mentions:
                try:
                    match = value > 0 and abs(tgt - value) / value <= 0.01
                except (TypeError, ValueError, ZeroDivisionError):
                    match = False
                if not match:
                    continue
                if kind == "altitude":
                    m[key] = value + body_radius_km
                    notes.append(
                        "hohmann target: interpreted %g km as altitude above "
                        "the surface; target radius %g km." % (value, m[key]))
                break
    except Exception:
        pass
    return maneuvers, notes


# GMAT body names usable as third-body perturbers (GMAT name for the Moon is
# Luna). Alias map keeps user spellings ("moon", "luna") canonical.
_PERTURBER_ALIASES = {
    "luna": "Luna", "moon": "Luna",
    "sun": "Sun",
    "jupiter": "Jupiter",
    "mars": "Mars",
    "mercury": "Mercury",
    "venus": "Venus",
    "earth": "Earth",
}

# Atmosphere model spellings users may write -> GMAT AtmosphereModel value.
_DRAG_MODEL_ALIASES = {
    "jacchiaroberts": "JacchiaRoberts", "jacchia-roberts": "JacchiaRoberts",
    "jacchia roberts": "JacchiaRoberts",
    "msise90": "MSISE90", "msise-90": "MSISE90", "msise 90": "MSISE90",
}


def parse_force_specs(user_text):
    """Deterministically parse force-model specs from the user text.

    Returns (specs, notes) where specs may hold gravityDegree, gravityOrder,
    dragModel, dragEnabled, srpEnabled and pointMasses. Only explicit user
    statements are captured; anything absent is left unset (never defaulted
    here). Mirrors the burn-size pattern: user text is the source of truth,
    the model output is patched, never replaced.
    """
    specs: Dict[str, Any] = {}
    notes: List[str] = []
    text = user_text or ""
    low = text.lower()
    try:
        m = re.search(r"(?i)\bdegree\s*[- ]?(\d+)\b", text)
        if m:
            specs["gravityDegree"] = int(m.group(1))
        m = re.search(r"(?i)\border\s*[- ]?(\d+)\b", text)
        if m:
            specs["gravityOrder"] = int(m.group(1))
        m = re.search(r"(?i)\b(\d+)\s*[x\u00d7]\s*(\d+)\b", text)
        if m:
            specs["gravityDegree"] = int(m.group(1))
            specs["gravityOrder"] = int(m.group(2))
            notes.append(
                "force_spec_parsed: user text gives gravity field %sx%s." % (
                    specs["gravityDegree"], specs["gravityOrder"]))
        for alias, canon in _DRAG_MODEL_ALIASES.items():
            if alias in low:
                specs["dragModel"] = canon
                specs["dragEnabled"] = True
                notes.append(
                    "force_spec_parsed: user text selects drag model %s." % canon)
                break
        if re.search(r"(?i)\b(no|without|disable|ignore)\b[^.]{0,40}\bdrag\b", text) or \
           re.search(r"(?i)\bdrag\b[^.]{0,20}\b(off|disabled|none)\b", text):
            specs["dragEnabled"] = False
            notes.append("force_spec_parsed: user text disables drag.")
        elif re.search(r"(?i)\b(with|include|enable|model)\b[^.]{0,40}\bdrag\b", text) or \
                re.search(r"(?i)\batmospheric?\s*drag\b", text):
            if "dragEnabled" not in specs:
                specs["dragEnabled"] = True
        if re.search(r"(?i)\bsrp\b[^.]{0,20}\boff\b", text) or \
           re.search(r"(?i)\bsolar radiation pressure\b[^.]{0,20}\boff\b", text) or \
           re.search(r"(?i)\b(no|without|disable)\b[^.]{0,40}\b(?:srp|solar radiation pressure)\b", text):
            specs["srpEnabled"] = False
            notes.append("force_spec_parsed: user text turns SRP off.")
        elif re.search(r"(?i)\b(?:srp|solar radiation pressure)\b[^.]{0,20}\bon\b", text) or re.search(r"(?i)\b(?:enable|include|use)\s+(?:solar radiation pressure|srp)\b",text):
            specs["srpEnabled"] = True
        if re.search(r"(?i)\b(?:no|without|disable)\s+(?:third[- ]body\s+)?(?:point masses|perturbers|third[- ]bodies)\b", text): specs["pointMasses"] = []
        pm = re.search(r"(?i)\bpoint masses?\b\s*([^.;]+)", text)
        if pm:
            found = []
            for alias, canon in _PERTURBER_ALIASES.items():
                if re.search(r"\b" + re.escape(alias) + r"\b", pm.group(1).lower()):
                    if canon not in found:
                        found.append(canon)
            if found and "pointMasses" not in specs:
                specs["pointMasses"] = found
                notes.append(
                    "force_spec_parsed: user text lists point masses %s." % (
                        ", ".join(found)))
    except Exception:
        pass
    return specs, notes


# Frame / state-type / epoch keywords users may state. Interpreter-owned
# fields: the front step only records what the user said; the interpreter
# produces the experiment and verify compares (same pattern as force specs).
_FRAME_ALIASES = {
    "earthfixed": "EarthFixed", "earth-fixed": "EarthFixed",
    "earth fixed": "EarthFixed", "fixed frame": "EarthFixed",
    "ecliptic": "EarthMJ2000Ec", "mj2000ec": "EarthMJ2000Ec",
    "equatorial": "EarthMJ2000Eq", "mj2000eq": "EarthMJ2000Eq",
}

_STATE_ALIASES = {
    "modifiedkeplerian": "ModifiedKeplerian",
    "modified keplerian": "ModifiedKeplerian",
    "modified-keplerian": "ModifiedKeplerian",
    "equinoctial": "Equinoctial",
    "cartesian": "Cartesian",
    "keplerian": "Keplerian",
}

_EPOCH_FORMAT_ALIASES = {
    "tdb": "TDBModJulian", "tt": "TTModJulian", "tai": "TAIModJulian",
}

_GREG_MONTHS = {"jan": "Jan", "feb": "Feb", "mar": "Mar", "apr": "Apr",
                "may": "May", "jun": "Jun", "jul": "Jul", "aug": "Aug",
                "sep": "Sep", "oct": "Oct", "nov": "Nov", "dec": "Dec"}

_GREG_DATE_RE = re.compile(
    r"(?i)\b(\d{1,2})\s+(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*"
    r"\s+(\d{4})(?:\s+(\d{1,2}):(\d{2})(?::(\d{2})(?:\.(\d{1,3}))?)?)?\b")


def parse_gregorian_epoch(user_text):
    """Parse a GMAT Gregorian epoch date from free text.

    Returns "DD Mon YYYY HH:MM:SS.mmm" or None. Missing time defaults to
    12:00:00.000; out-of-range parts are rejected (day 1-31, year
    1900-2100, h/m/s in range).
    """
    try:
        m = _GREG_DATE_RE.search(user_text or "")
        if not m:
            return None
        day, mon, year = int(m.group(1)), m.group(2).lower()[:3], int(m.group(3))
        if not (1 <= day <= 31 and 1900 <= year <= 2100):
            return None
        hh = int(m.group(4)) if m.group(4) is not None else 12
        mm = int(m.group(5)) if m.group(5) is not None else 0
        ss = int(m.group(6)) if m.group(6) is not None else 0
        ms = (m.group(7) + "000")[:3] if m.group(7) else "000"
        if not (0 <= hh <= 23 and 0 <= mm <= 59 and 0 <= ss <= 60):
            return None
        return "%02d %s %04d %02d:%02d:%02d.%s" % (
            day, _GREG_MONTHS[mon], year, hh, mm, ss, ms)
    except (TypeError, ValueError, KeyError):
        return None


def detect_epoch_conflict(user_text):
    """Return a plain-words conflict description, or None.

    The text is contradictory for a single epoch when it names two or more
    distinct time scales (UTC/TAI/TT/TDB, Gregorian or ModJulian forms) or
    two or more distinct Gregorian dates. Unparsable-but-single mentions
    are NOT conflicts (the value parser decides those).
    """
    try:
        text = user_text or ""
        scales = set()
        for key in ("utc", "tai", "tt", "tdb"):
            if re.search(r"(?i)\b%s\b.{0,30}\bepoch\b|\bepoch\b.{0,30}\b%s\b" % (key, key), text):
                scales.add(key.upper())
        if re.search(r"(?i)\bmod(?:ified)?\s*julian\b", text):
            for key, fmt in _EPOCH_FORMAT_ALIASES.items():
                if re.search(r"(?i)\b%s\b" % key, text):
                    scales.add(fmt[:3])
                    break
            else:
                scales.add("UTC")
        dates = set()
        for m in _GREG_DATE_RE.finditer(text):
            try:
                day, mon, year = int(m.group(1)), m.group(2).lower()[:3], int(m.group(3))
            except (TypeError, ValueError):
                continue
            if 1 <= day <= 31 and 1900 <= year <= 2100:
                dates.add((day, mon, year))
        if len(scales) > 1:
            return "the text names more than one epoch time scale (%s)" % ", ".join(sorted(scales))
        if len(dates) > 1:
            return "the text names more than one epoch date"
        return None
    except Exception:
        return None


def parse_frame_state_epoch(user_text, central_body=None):
    """Deterministically parse frame/state-type/epoch mentions.

    Returns (hints, notes). Only explicit user statements are captured.
    Gregorian vs ModJulian shape follows the value if one is stated.
    """
    hints: Dict[str, Any] = {}
    notes: List[str] = []
    low = (user_text or "").lower()
    try:
        for alias, canon in _FRAME_ALIASES.items():
            if alias in low and central_body in (None, "Earth"):
                hints["frame"] = canon
                notes.append("frame_hint_parsed: user text mentions %s." % alias)
                break
        for alias, canon in _STATE_ALIASES.items():
            if alias in low:
                hints["stateType"] = canon
                notes.append("state_hint_parsed: user text mentions %s elements." % alias)
                break
        m = re.search(r"(?i)\bmod(?:ified)?\s*julian\b", user_text or "")
        if m:
            scale = "UTC"
            for key, fmt in _EPOCH_FORMAT_ALIASES.items():
                if re.search(r"(?i)\b%s\b" % key, (user_text or "")):
                    scale = fmt[:3]
                    break
            hints["epochFormat"] = scale + "ModJulian"
            mv = re.search(r"(?i)epoch[^0-9]*([0-9]{4,6}(?:\.[0-9]+)?)", user_text or "")
            if mv:
                hints["epochValue"] = mv.group(1)
            notes.append("epoch_hint_parsed: user text gives a ModJulian epoch%s." % (
                " " + hints["epochValue"] if hints.get("epochValue") else ""))
        else:
            for key in ("tai", "tt", "tdb"):
                if re.search(r"(?i)\b%s\b.{0,30}\bepoch\b|\bepoch\b.{0,30}\b%s\b" % (key, key),
                             user_text or ""):
                    hints["epochFormat"] = key.upper() + "Gregorian"
                    notes.append("epoch_hint_parsed: user text gives a %s epoch." % key.upper())
                    break
            # A stated Gregorian date travels with the format (otherwise the
            # prompt silently keeps the schema-default epoch value).
            _gval = parse_gregorian_epoch(user_text or "")
            if _gval is not None:
                hints["epochValue"] = _gval
                notes.append("epoch_hint_parsed: user text gives epoch date %s." % _gval)
    except Exception:
        pass
    return hints, notes


# Event hints (P5, code-owned): the front step records what the user asked
# for (eclipse searches, contacts/stations); the backend builds the schema
# events sections and the interpreter never produces them.
_STATION_WORDS = ("station", "ground station", "contact", "visibility", "pass")


def parse_event_hints(user_text):
    """Read event requests and scope each station's coordinates to its clause."""
    text=user_text or ""
    events=[]; notes=[]
    if re.search(r"\beclipses?\b|\b(?:enters?|leaves?|in|out of)\b[^.]{0,50}\bshadow\b",text,re.I):
        occult=re.search(r"(?:both|allowing|occulting bodies|occultors)\b([^.;]*)",text,re.I)
        scope=occult.group(1) if occult else text
        bodies=[]
        for pat,name in ((r"\bearth\b","Earth"),(r"\b(?:moon|luna|lunar)\b","Moon"),(r"\bsun\b","Sun")):
            if re.search(pat,scope,re.I): bodies.append(name)
        if not bodies: bodies=["Earth"]
        events.append({"id":"E1","type":"eclipse","occultingBodies":bodies})
    if re.search(r"\b(?:contacts?|ground stations?|stations?\s+\w+\s+at|visibility|passes?)\b",text,re.I):
        coord=r"(?<![\d.])([+-]?\d+(?:\.\d+)?)\s*(?:degrees?|deg)?\s*([NS])(?:orth|outh)?\b\s*,?\s*(?:longitude\s+)?([+-]?\d+(?:\.\d+)?)\s*(?:degrees?|deg)?\s*([EW])(?:ast|est)?\b"
        matches=list(re.finditer(coord,text,re.I))
        if len(re.findall(r"\blatitude\s+[-+\d]",text,re.I))>len(matches):
            return events,["event_hint_unresolved: ground-station coordinates required"]
        stations=[]
        for i,m in enumerate(matches):
            before=text[max(0,m.start()-80):m.start()]
            named=re.search(r"(?:stations?|and|for|using)\s+([A-Za-z][A-Za-z0-9_]*)\s+at\s*$",before,re.I)
            if not named:
                named=re.search(r"([A-Za-z][A-Za-z0-9_]*)\s*\(latitude\s*$",before,re.I)
            name=named.group(1) if named else "GS%d"%(i+1)
            tail=text[m.end():matches[i+1].start() if i+1<len(matches) else len(text)]
            tail=re.split(r"\.\s+(?!Count passes\b)(?=[A-Z])",tail,maxsplit=1)[0]
            alt=re.search(r"\b(?:height|altitude)\s*(?:of\s*)?(\d+(?:\.\d+)?)\s*(km|m|metres?|meters?)\b",tail,re.I)
            if not alt:
                alt=re.search(r"\b(\d+(?:\.\d+)?)\s*(km|m|metres?|meters?) above sea level\b",tail,re.I)
            height=float(alt[1])*(1 if alt[2].lower()=="km" else .001) if alt else 0.0
            elev=re.search(r"\b(?:minimum\s+)?elevation\s*(?:of\s*)?(\d+(?:\.\d+)?)",tail,re.I)
            if not elev:
                elev=re.search(r"\b(\d+(?:\.\d+)?)\s*(?:degrees?|deg|°)\s*elevation\b",tail,re.I)
            stations.append({"name":name,"latitudeDeg":float(m.group(1))*(1 if m.group(2).upper()=="N" else -1),
                             "longitudeDeg":float(m.group(3))*(1 if m.group(4).upper()=="E" else -1),
                             "altitudeKm":height,"minElevationDeg":float(elev.group(1)) if elev else 10.0})
        if stations:
            events.append({"id":"C1","type":"contact","stations":stations})
        else:
            notes.append("event_hint_unresolved: ground-station coordinates required")
    return events,notes

# Outputs hints (P6, code-owned): ephemeris format + custom report fields
# the user asks for. The backend builds the schema outputs section.
_OUTPUT_FORMAT_ALIASES = {
    "ccsds": "CCSDS-OEM", "ccsds-oem": "CCSDS-OEM", "oem": "CCSDS-OEM",
    "stk": "STK", "spk": "SPK",
}


def parse_output_hints(user_text):
    """Deterministically parse export/output mentions from the user text.

    Returns (outputs, notes). outputs is a schema-shaped outputs dict or
    None when the user asks for nothing exportable.
    """
    text = user_text or ""
    low = text.lower()
    outputs = None
    notes: List[str] = []
    try:
        fmt = None
        if re.search(r"(?i)\b(spk|spice kernel)\b", text):
            fmt = "SPK"
        elif re.search(r"(?i)\b(stk|stkeph|stk ephemeris)\b", text):
            fmt = "STK"
        elif re.search(r"(?i)\b(ccsds|oem|ephemeris)\b", text):
            fmt = "CCSDS-OEM"
        if fmt is not None:
            outputs = {"ephemerisFormat": fmt}
            notes.append("output_hint_parsed: user text asks for a %s ephemeris." % fmt)
        _field_token=r"[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)*"
        m = re.search(r"(?i)(?:custom report\s+(?:containing\s+(?:exactly\s+)?(?:these\s+)?(?:requested\s+)?data\s+fields|with\s+fields)|report fields|report with|report in this column order)\s*:?\s*("+_field_token+r"(?:\s*,\s*"+_field_token+r")*)", text)
        if m:
            fields = [f.strip(" .") for f in m.group(1).split(",")]
            fields = [f for f in fields
                      if re.match(r"^[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z][A-Za-z0-9_]*)*$", f)][:12]
            if fields:
                if outputs is None:
                    outputs = {}
                outputs["reportFields"] = fields
                notes.append("output_hint_parsed: user text lists %d custom report field(s)." % len(fields))
    except Exception:
        pass
    return outputs, notes


# Analysis hints (P7, code-owned): specific impulse mentions. The backend
# builds the schema analysis section; the Isp default (300 s) is always
# labeled as an assumption downstream.
def parse_analysis_hints(user_text):
    """Deterministically parse specific-impulse mentions."""
    isp = None
    notes: List[str] = []
    try:
        m = re.search(r"(?i)(?:\bisp\b|specific impulse)\s*(?:of\s*)?(\d+(?:\.\d+)?)\s*s(?:ec(?:ond)?s?)?\b", user_text or "")
        if m:
            isp = float(m.group(1))
            notes.append("analysis_hint_parsed: user text states Isp %g s." % isp)
    except Exception:
        pass
    return isp, notes


# Follow-up patches (P8): a follow-up message ("make the burn 250 m/s",
# "change altitude to 600 km") patches ONLY the stated fields of a previous
# front step. Deterministic regex first (user text is the source of truth);
# anything else goes through the extractor patch-mode prompt (LLM path).
def parse_followup_patches(user_text, base_raw, body_radius_km):
    """Patch a pre-normalize extracted dict per a follow-up message.

    Returns (patched, changed, notes, matched) where changed lists
    {field, old, new} for the side-by-side view. matched is False when no
    deterministic patch applied (caller tries extractor patch mode).
    """
    import copy as _copy
    text = user_text or ""
    patched = _copy.deepcopy(base_raw) if isinstance(base_raw, dict) else {}
    changed: List[Dict[str, Any]] = []
    notes: List[str] = []
    matched = False
    try:
        mans = patched.get("maneuvers") or []
        burns = [m for m in mans if isinstance(m, dict)
                 and str(m.get("type", "")).lower() == "impulsiveburn"]
        mentions = parse_burn_sizes(text)
        if mentions and burns:
            value, is_ms = mentions[0]
            expected = value / 1000.0 if is_ms else value
            dv = burns[0].get("deltaV")
            try:
                mag = math.sqrt(sum(float(x) ** 2 for x in dv[:3])) if isinstance(dv, (list, tuple)) else 0
            except (TypeError, ValueError):
                mag = 0
            if mag > 0 and expected > 0:
                burns[0]["deltaV"] = [float(x) * expected / mag for x in dv[:3]]
                changed.append({"field": "burn size", "old": "%g km/s" % mag,
                                "new": "%g km/s" % expected})
                notes.append("followup: burn size patched to %s." % (
                    "%g m/s" % value if is_ms else "%g km/s" % value))
                matched = True
            if len(burns) > 1:
                notes.append("followup: multiple burns present; patched the first one.")
        m = re.search(r"(?i)(?:altitude|sma|semi-major axis)\s*(?:to|at|of|=)?\s*(\d+(?:\.\d+)?)\s*km", text)
        if m:
            alt = float(m.group(1))
            orb = patched.get("orbit") or {}
            try:
                ecc = float(orb.get("eccentricity", 0) or 0)
            except (TypeError, ValueError):
                ecc = 0.0
            old_sma = orb.get("value")
            patched["orbit"] = {"quantity": "semi_major_axis",
                                "valueKm": body_radius_km + alt,
                                "eccentricity": ecc, "unit": "km"}
            changed.append({"field": "altitude", "old": old_sma, "new": alt})
            notes.append("followup: altitude patched to %g km." % alt)
            matched = True
        m = re.search(r"(?i)inclination\s*(?:to|at|of|=)?\s*(\d+(?:\.\d+)?)", text)
        if m:
            old = patched.get("inclinationDeg")
            patched["inclinationDeg"] = float(m.group(1))
            changed.append({"field": "inclinationDeg", "old": old, "new": float(m.group(1))})
            notes.append("followup: inclination patched to %s deg." % m.group(1))
            matched = True
        m = re.search(r"(?i)(?:dry mass|mass)\s*(?:to|at|of|=)?\s*(\d+(?:\.\d+)?)\s*kg", text)
        if not m:
            # Bare mass ("use 1000 kg"): only valid inside an explicit change
            # request (this endpoint), never a brand-new request.
            m = re.search(r"(?i)(\d+(?:\.\d+)?)\s*kg\b", text)
        if m:
            old = patched.get("dryMassKg")
            patched["dryMassKg"] = float(m.group(1))
            changed.append({"field": "dryMassKg", "old": old, "new": float(m.group(1))})
            notes.append("followup: dry mass patched to %s kg." % m.group(1))
            matched = True
        m = re.search(r"(?i)(?:run|propagate)(?: for)?\s*(\d+(?:\.\d+)?)\s*(hours|hour|days|day|seconds|second|orbits|orbit)\b", text)
        if not m:
            # Bare duration ("make it 6 hours", "for 6 hours"): only valid
            # inside an explicit change request (this endpoint).
            m = re.search(r"(?i)(?:for\s+)?(\d+(?:\.\d+)?)\s*(hours|hour|days|day|seconds|second|orbits|orbit)\b", text)
        if m:
            unit = {"hour": "hours", "hours": "hours", "day": "days", "days": "days",
                    "second": "seconds", "seconds": "seconds",
                    "orbit": "orbits", "orbits": "orbits"}[m.group(2).lower()]
            old = (patched.get("duration") or {}).get("value")
            patched["duration"] = {"value": float(m.group(1)), "unit": unit}
            changed.append({"field": "duration", "old": old,
                            "new": "%g %s" % (float(m.group(1)), unit)})
            notes.append("followup: duration patched.")
            matched = True
    except Exception:
        pass
    return patched, changed, notes, matched


# Orbit-size wording (Bug A): a bare "N km orbit / circular orbit / N km LEO"
# means ALTITUDE N km. Only explicit semi-major-axis / radius-from-center
# wording means a radius. Everything else that yields a sub-radius sma is
# reinterpreted as an altitude with a warning (validator still owns physics).
_SMA_EXPLICIT_RE = re.compile(r"(?i)semi[\s-]?major[\s-]?axis|\bsma\b")
_TARGET_RADIUS_RE = re.compile(r"(?i)target(?:ed)?(?:\s+\w+){0,3}?\s+radius")
_RADIUS_EXPLICIT_RE = re.compile(
    r"(?i)radius\s+from\s+(?:the\s+)?(?:cent(?:er|re)|body)"
    r"|from\s+the\s+cent(?:er|re)"
    r"|\borbit(?:al)?\s+radius\b")


def orbit_size_states_radius_or_sma(text: str) -> bool:
    """True when the user text explicitly states a semi-major axis or a
    radius-from-center orbit size (maneuver target radii excluded)."""
    try:
        t = text or ""
        if _SMA_EXPLICIT_RE.search(t):
            return True
        t = _TARGET_RADIUS_RE.sub(" ", t)
        return bool(_RADIUS_EXPLICIT_RE.search(t))
    except Exception:
        return False


# Sun-synchronous inclination (Bug B): the J2 nodal-precession rate must
# match 360 deg per tropical year. The front step computes it from the
# orbit size; an LLM-produced sign is never trusted.
_SUNSYNC_RE = re.compile(r"(?i)sun[\s-]?synchronous|sun[\s-]?sync\b|\bsso\b")
_EXPLICIT_INC_RE = re.compile(r"(?i)inclination(?:\s*(?:of|at|is|=|:))?\s*(-?\d+(?:\.\d+)?)")
_EARTH_J2 = 1.08262668e-3
_TROPICAL_YEAR_S = 365.24219 * 86400.0


def sunsync_inclination_deg(sma_km: float, ecc: float,
                            mu_km3_s2: float = 398600.4415,
                            radius_km: float = 6378.1363) -> float:
    """Sun-synchronous inclination (deg, 0-180) from orbit size via the
    standard J2 nodal-precession rate matched to 360 deg / tropical year."""
    p = sma_km * (1.0 - float(ecc or 0.0) ** 2)
    n = math.sqrt(mu_km3_s2 / sma_km ** 3)
    cosi = -(2.0 * math.pi / _TROPICAL_YEAR_S) / (
        1.5 * _EARTH_J2 * (radius_km / p) ** 2 * n)
    cosi = max(-1.0, min(1.0, cosi))
    return math.degrees(math.acos(cosi))


def _user_states_inclination(text: str):
    try:
        m = _EXPLICIT_INC_RE.search(text or "")
        if not m: m=re.search(r"\binclin(?:ed|ation)\s*(?:at|of|=)?\s*([+-]?(?:\d+(?:\.\d*)?|\.\d+))\s*(?:degrees?|deg)\b",text or "",re.I)
        if not m: m=re.search(r"\b([+-]?(?:\d+(?:\.\d*)?|\.\d+))\s*(?:degrees?|deg)\s+inclination\b",text or "",re.I)
        if not m: m=re.search(r"\bi\s*(?:=|of)?\s*([+-]?(?:\d+(?:\.\d*)?|\.\d+))\s*(?:degrees?|deg)\b",text or "",re.I)
        return float(m.group(1)) if m else None
    except (TypeError, ValueError):
        return None


class ExtractionResult:
    def __init__(self, status: str, data: Optional[Dict[str,Any]]=None, missing: Optional[List[str]]=None, prompt: Optional[str]=None, extracted: Optional[Dict]=None, warnings: Optional[List[str]]=None, errors: Optional[List[str]]=None):
        self.status=status; self.data=data; self.missing=missing or []; self.prompt=prompt; self.extracted=extracted; self.warnings=warnings or []; self.errors=errors or []
    def to_dict(self):
        if self.status=="needs_clarification":
            return {"status":"needs_clarification","missing":self.missing}
        if self.status=="invalid":
            return {"status":"invalid","errors":self.errors}
        return {"status":"ok","prompt":self.prompt,"data":self.data, "extracted":self.extracted}

def _orbit_numbers_ok(orbit: Any) -> bool:
    """True when an orbit dict carries parseable numbers for its kind.

    Null or non-numeric values count as missing (never silently defaulted).
    Dict shapes without a "kind" key are handled by downstream fallbacks.
    """
    if not isinstance(orbit, dict):
        return True
    need = {
        "semiMajorAxisKm": ["value"],
        "circularAltitudeKm": ["value"], "circularAltitude": ["value"],
        "periapsisAltitudeKm": ["value"],
        "apsisAltitudes": ["apoapsisAltitude", "periapsisAltitude"],
        "apoPeriRadii": ["apoapsisRadius", "periapsisRadius"],
        "circularRadiusKm": ["value"],
    }
    kind = orbit.get("kind")
    if kind not in need:
        return True
    for key in need[kind]:
        val = orbit.get(key)
        if val is None:
            return False
        try:
            float(val)
        except (TypeError, ValueError):
            return False
    return True

def _expand_million_distances(text):
    """Normalize distance phrases only, before both extraction and verification."""
    import re
    from decimal import Decimal
    return re.sub(r"(?<![\w.,])(\d{1,12}(?:\.\d{1,12})?)\s+million\s+(?=km\b|kilomet(?:er|re)s?\b)",
                  lambda m: format(Decimal(m[1])*1000000, "f")+" ", text, flags=re.I)


class FrontStepExtractor:
    def __init__(self, extractor_client=None):
        self.extractor_client=extractor_client
    def _safe_defaults(self, text: str, body: Optional[str]):
        base="Exp001"
        # Do not derive an identifier from the opening verb or mass.
        m=re.search(r'\bexperiment(?:Name)?\s+["\x27]?([A-Za-z][A-Za-z0-9_]*[0-9_][A-Za-z0-9_]*)\b', text, re.I)
        if m: base=m.group(1)
        exp_name=sanitize_identifier(base, default="Exp001"); sc_name=sanitize_identifier(base, default="Exp001")
        return exp_name, sc_name
    def deterministic_convert(self, extracted: Dict[str,Any], user_text: str) -> ExtractionResult:
        from .student_language import parse_student
        try:
            student = parse_student(user_text or "")
        except ValueError as exc:
            return ExtractionResult("needs_clarification", missing=[str(exc)])
        user_text = student.text
        from .intent import NUMBER, stated, unsupported
        problem=unsupported(user_text or "")
        if problem:
            return ExtractionResult("needs_clarification", missing=[problem])
        try:
            facts=stated(user_text or "")
            # Quoted identifiers paired with a role, with explicit conflict checks.
            for key,role in [('experimentName',r'(?:experimentName|case|label|experiment|run identifier|run name|study name|scenario|run ID|experiment ID|experiment identifier)'),
                             ('spacecraftName',r'(?:spacecraft|vehicle|satellite)(?: identifier| name| ID)?')]:
                pattern=r'\b'+role+r'(?: is| to| as| named| called| set to)?\s*[:=]?\s*"([A-Za-z][A-Za-z0-9_]{0,29})"'
                names=set(re.findall(pattern,user_text,re.I))
                pair=re.search(r'\bidentifiers(?: exactly as entered)?\s*:\s*"(\w+)"\s+and\s+"(\w+)"',user_text,re.I)
                if pair:names.add(pair[1 if key=='experimentName' else 2])
                if len(names)>1:raise ValueError('Conflicting identifiers')
                if names:facts[key]=next(iter(names))
            # Compact lab headers and callsigns are often unquoted.
            headers=re.findall(r'\b(?:configure|mechanics practical|call the run|simulation named|run named|case named|experiment called)\s+([A-Za-z][A-Za-z0-9_]{0,29})(?=\s+for SC_|\s*[.,;]|\s*$)',user_text,re.I)
            vehicles=set(re.findall(r'\bSC_[A-Za-z0-9_]{1,27}\b',user_text))
            for key,candidates in (('experimentName',set(headers)),('spacecraftName',vehicles)):
                if len(candidates)>1:raise ValueError('Conflicting identifiers')
                if candidates:
                    value=next(iter(candidates))
                    if key in facts and facts[key]!=value:raise ValueError('Conflicting identifiers')
                    facts[key]=value
            # Preserve explicit paired identifiers in compact study requests.
            for key,pattern in (("experimentName",r"\bV\d+[A-Za-z]+\d+\b"),("spacecraftName",r"\bV\d+Sat\d+\b")):
                names={n for n in re.findall(pattern,user_text) if ("Sat" in n)==(key=="spacecraftName")}
                if len(names)==1 and key not in facts:facts[key]=next(iter(names))
        except ValueError as exc:
            return ExtractionResult("needs_clarification", missing=[str(exc)])
        extracted={**extracted, **facts}
        if "argumentOfPeriapsisDeg" in facts:
            extracted["aopDeg"]=facts["argumentOfPeriapsisDeg"]
        if (not extracted.get("orbit") or self._is_real_extractor()) and re.search(r"\bcircular\s+\d+(?:\.\d+)?\s*km\b(?!\s*(?:altitude|radius|above|up|from|height))",user_text or "",re.I):
            return ExtractionResult("needs_clarification", missing=["orbit distance: altitude above surface or radius from centre"],data=facts)
        central_body=extracted.get("centralBody"); dry_mass=extracted.get("dryMassKg"); orbit=extracted.get("orbit"); cartesian=extracted.get("cartesian"); duration=extracted.get("duration")
        from .explicit_orbits import explicit_apsides, explicit_cartesian, explicit_circular_altitude_above_body
        eo, oe = explicit_apsides(user_text or "")
        ec, ce = explicit_cartesian(user_text or "")
        circular_above, circular_error = explicit_circular_altitude_above_body(user_text or "")
        if oe: return ExtractionResult("needs_clarification", missing=[oe])
        if ce: return ExtractionResult("needs_clarification", missing=[ce])
        if circular_error: return ExtractionResult("needs_clarification", missing=[circular_error])
        if circular_above and not eo and not ec:
            central_body, altitude = circular_above
            eo={"kind":"circularAltitudeKm","value":altitude,"unit":"km"}
        if not eo and not ec:
            height=re.search(r"\bcircular(?: orbit)?(?: at)? altitude\s*(?:of|=)?\s*("+NUMBER+r")\s*km\b",user_text or "",re.I)
            if height and not re.search(r"\b(?:transfer|hohmann)\b",user_text[:height.start()],re.I):
                eo={"kind":"circularAltitudeKm","value":float(height[1]),"unit":"km"}
        if not eo and not ec:
            _radius=re.search(r"\bcircular\b[^.;(]{0,70}?\bradius\s*(?:of|=)?\s*("+NUMBER+r")\s*km\b",user_text or "",re.I)
            if _radius and not re.search(r"\b(?:transfer|hohmann)\b",(user_text or "")[:_radius.start()],re.I):
                eo={"kind":"circularRadiusKm","value":float(_radius.group(1)),"unit":"km"}
        if not eo and not ec:
            _sma=facts.get("semiMajorAxisKm")
            if _sma is not None:
                known_ecc=extracted.get("eccentricity")
                if known_ecc is None and isinstance(orbit,dict): known_ecc=orbit.get("eccentricity")
                if known_ecc is None and not re.search(r"\bcircular\b",user_text or "",re.I):
                    return ExtractionResult("needs_clarification", missing=["eccentricity or explicit circular orbit"])
                eo={"kind":"semiMajorAxisKm","value":_sma,"unit":"km","eccentricity":known_ecc or 0}
        if not eo and not ec and (not isinstance(orbit,dict) or orbit.get("kind")!="circular") and re.search(r"\bcircular\b",user_text or "",re.I):
            alt=re.search(r"(?<![\w.])("+NUMBER+r")\s*km\s+(?:up\b|altitude\b|above the surface\b)",user_text or "",re.I)
            if alt and not re.search(r"\b(?:hohmann|transfer|raise|lower)\b",user_text[:alt.start()],re.I):
                eo={"kind":"circularAltitudeKm","value":float(alt[1]),"unit":"km"}
        if ec and (eo or "semiMajorAxisKm" in facts):
            return ExtractionResult("needs_clarification",missing=["one initial state, Cartesian or orbital elements"])
        if facts.get("eccentricity") and re.search(r"\bcircular\b",user_text or "",re.I) and not re.search(r"\b(?:hohmann|transfer|target)\b",user_text,re.I):
            return ExtractionResult("needs_clarification",missing=["either a circular orbit or a nonzero eccentricity"])
        original_orbit=orbit
        if eo:
            orbit=eo; cartesian=None
            if eo.get("kind")=="periapsisAltitudeKm":
                extracted=dict(extracted, eccentricity=eo["eccentricity"])
        if ec: cartesian=ec; orbit=None
        if isinstance(cartesian, dict):
            try:
                cartesian={k:float(cartesian[k]) for k in ("x","y","z","vx","vy","vz")}
                if not all(math.isfinite(v) for v in cartesian.values()): raise ValueError()
            except (KeyError,TypeError,ValueError):
                return ExtractionResult("needs_clarification", missing=["complete Cartesian position and velocity"])
        from .explicit_constraints import duration as explicit_duration, explicit_maneuvers
        _duration=explicit_duration(user_text or "")
        if _duration: duration=_duration
        missing=[]
        if not central_body: missing.append("centralBody")
        if dry_mass is None: missing.append("dryMassKg")
        if not orbit and not cartesian:
            if re.search(r"\bcircular\s+\d+(?:\.\d+)?\s*km\b",user_text or "",re.I):
                missing.append("orbit distance: altitude above surface or radius from centre")
            else:
                missing.append("orbit")
        if not duration: missing.append("duration")
        if missing: return ExtractionResult("needs_clarification", missing=missing)
        if not cartesian and isinstance(orbit, dict) and orbit.get("kind") in ("apsisAltitudes","apoPeriRadii"):
            keys=("periapsisAltitude","apoapsisAltitude") if orbit["kind"]=="apsisAltitudes" else ("periapsisRadius","apoapsisRadius")
            try:
                lo,hi=(float(orbit[k]) for k in keys)
                if not math.isfinite(lo) or not math.isfinite(hi) or lo<0 or hi<lo or (orbit["kind"]=="apoPeriRadii" and lo<=0): raise ValueError()
            except (KeyError,TypeError,ValueError):
                return ExtractionResult("needs_clarification", missing=["valid and ordered apsides"])
        if not cartesian and not _orbit_numbers_ok(orbit):
            return ExtractionResult("needs_clarification", missing=["orbit"])
        body_radius=BODY_RADII_KM.get(central_body)
        if body_radius is None: return ExtractionResult("needs_clarification", missing=["centralBody"])
        try: dry_mass_val=float(dry_mass)
        except: dry_mass_val=dry_mass
        sma=None; ecc=None
        conv_warnings: List[str] = []
        if eo and eo["kind"]=="circularAltitudeKm" and isinstance(original_orbit,dict) and original_orbit.get("kind")!="circularAltitudeKm":
            conv_warnings.append("interpreted %g km as altitude above the surface." % eo["value"])
        if cartesian: sma=None
        else:
            kind=orbit.get("kind") if isinstance(orbit, dict) else None
            _radii_pair=None
            if isinstance(orbit, dict) and kind=="circular" and "semiMajorAxisKm" not in orbit and "sma" not in orbit:
                return ExtractionResult("needs_clarification", missing=["orbit.quantity (is it an altitude or a radius?)"])
            if kind=="semiMajorAxisKm":
                sma=float(orbit.get("value")); ecc=float(orbit.get("eccentricity", extracted.get("eccentricity",0)) or 0)
                unit=orbit.get("unit","km")
                if unit=="miles": sma=convert_miles_to_km(sma)
                elif unit=="m": sma=convert_m_to_km(sma)
                elif unit=="AU": sma=convert_au_to_km(sma)
            elif kind in ("circularAltitudeKm","circularAltitude"):
                alt=float(orbit.get("value")); unit=orbit.get("unit","km")
                if unit=="miles": alt=convert_miles_to_km(alt)
                elif unit=="m": alt=convert_m_to_km(alt)
                elif unit=="AU": alt=convert_au_to_km(alt)
                ecc=0; sma=sma_from_circular_altitude(body_radius, alt)
            elif kind=="periapsisAltitudeKm":
                alt=float(orbit.get("value")); unit=orbit.get("unit","km")
                if unit=="miles": alt=convert_miles_to_km(alt)
                elif unit=="m": alt=convert_m_to_km(alt)
                elif unit=="AU": alt=convert_au_to_km(alt)
                ecc=float(extracted.get("eccentricity", orbit.get("eccentricity",0)) or 0)
                sma=sma_from_periapsis_altitude(body_radius, alt, ecc)
            elif kind=="apsisAltitudes":
                alt_a=float(orbit.get("apoapsisAltitude")); alt_p=float(orbit.get("periapsisAltitude"))
                sma,ecc=sma_and_ecc_from_apses_altitudes(body_radius, alt_a, alt_p)
            elif kind=="apoPeriRadii":
                r_a=float(orbit.get("apoapsisRadius")); r_p=float(orbit.get("periapsisRadius"))
                sma=(r_a+r_p)/2.0; ecc=(r_a-r_p)/(r_a+r_p) if (r_a+r_p)!=0 else 0
                _radii_pair=(r_a, r_p)
            elif kind=="circularRadiusKm":
                r=float(orbit.get("value")); unit=orbit.get("unit","km")
                if unit=="miles": r=convert_miles_to_km(r)
                sma=r; ecc=0
            else:
                if isinstance(orbit, dict) and "semiMajorAxisKm" in orbit:
                    sma=float(orbit["semiMajorAxisKm"]); ecc=float(orbit.get("eccentricity",0))
                elif isinstance(orbit, dict) and "sma" in orbit:
                    sma=float(orbit["sma"]); ecc=float(orbit.get("eccentricity",0))
                else:
                    val=orbit.get("value") if isinstance(orbit, dict) else None
                    if val is not None: alt=float(val); sma=sma_from_circular_altitude(body_radius, alt); ecc=0
                    else: return ExtractionResult("needs_clarification", missing=["orbit"])
            # Uniform altitude reinterpretation (Bug A): a resulting sma below
            # the body radius cannot be a radius. Unless the user text
            # explicitly states a semi-major axis / radius-from-center, treat
            # the value as an altitude above the surface. Radii pairs are
            # reinterpreted as apsis altitudes; everything else shifts by one
            # body radius. Explicit radii stay radii (validator owns physics).
            if not cartesian and sma is not None and 0 < sma < body_radius:
                if not orbit_size_states_radius_or_sma(user_text):
                    if _radii_pair is not None:
                        sma, ecc = sma_and_ecc_from_apses_altitudes(
                            body_radius, _radii_pair[0], _radii_pair[1])
                        conv_warnings.append(
                            "interpreted %g km / %g km as altitudes above the surface." % (_radii_pair[1], _radii_pair[0]))
                    else:
                        conv_warnings.append(
                            "interpreted %g km as altitude above the surface." % (sma,))
                        sma = sma + body_radius
        if not cartesian and "semiMajorAxisKm" in facts and not math.isclose(facts["semiMajorAxisKm"],sma,abs_tol=.001,rel_tol=0):
            return ExtractionResult("needs_clarification",missing=["consistent semi-major axis and orbit size"])
        if not cartesian and "eccentricity" in facts and not math.isclose(facts["eccentricity"],ecc,abs_tol=1e-7,rel_tol=1e-5):
            return ExtractionResult("needs_clarification",missing=["consistent eccentricity and orbit size"])
        if not cartesian and isinstance(orbit, dict) and "declared_eccentricity" in orbit:
            if not math.isclose(ecc, orbit["declared_eccentricity"], rel_tol=1e-5, abs_tol=1e-7):
                return ExtractionResult("needs_clarification", missing=["consistent apsides and eccentricity"])
        inc=extracted.get("inclinationDeg")
        if "inclinationDeg" not in facts and _user_states_inclination(user_text) is not None: inc=_user_states_inclination(user_text)
        if isinstance(inc, dict) and inc.get("unit")=="rad": inc=radians_to_degrees(float(inc["value"]))
        elif isinstance(inc, dict): inc=float(inc.get("value",0))
        elif inc is not None: inc=float(inc)
        else: inc=0
        # Sun-synchronous inclination (Bug B): computed in code from the
        # orbit size via J2 nodal precession, never taken from the model.
        # An explicit user-stated inclination is kept but its sign is
        # normalised into 0-180; anything else computed is warned, not
        # rejected. Earth-only computation; other bodies get sign
        # normalisation.
        _sunsync_authoritative = None
        if _SUNSYNC_RE.search(user_text or "") and sma is not None and sma > body_radius:
            _user_inc = facts.get("inclinationDeg",_user_states_inclination(user_text))
            if _user_inc is not None:
                if not (0.0 <= _user_inc <= 180.0):
                    _fixed = abs(_user_inc) if abs(_user_inc) <= 180.0 else _user_inc
                    conv_warnings.append(
                        "sun-synchronous orbit: normalized user inclination %g to %g deg." % (_user_inc, _fixed))
                    inc = _fixed
                else:
                    inc = _user_inc
            elif central_body == "Earth":
                try:
                    _ss = sunsync_inclination_deg(sma, ecc or 0.0)
                    if inc is not None and abs(float(inc) - _ss) > 0.05:
                        conv_warnings.append(
                            "sun-synchronous orbit: inclination computed as %.2f deg from %.1f km altitude; model value %s ignored." % (
                                _ss, sma - body_radius, inc))
                    inc = _ss
                    _sunsync_authoritative = _ss
                except (TypeError, ValueError, ZeroDivisionError):
                    pass
            elif inc is not None and float(inc) < 0.0:
                conv_warnings.append(
                    "sun-synchronous orbit: normalized inclination %g to %g deg (Earth-only computation)." % (inc, abs(float(inc))))
                inc = abs(float(inc))
        _angle_fields={}
        for _pat,_key in ((r"\b(?:raan|ascending node)","raanDeg"),(r"\bargument of periapsis","argumentOfPeriapsisDeg"),(r"\btrue anomaly","trueAnomalyDeg")):
            _m=re.search(_pat+r"\s*(?:of|=)?\s*([+-]?(?:\d+(?:\.\d*)?|\.\d+))\s*(?:degrees?|deg)\b",user_text or "",re.I)
            if _m: _angle_fields[_key]=float(_m.group(1))
        extracted=dict(extracted,**_angle_fields)
        raan=extracted.get("raanDeg")
        if isinstance(raan, dict) and raan.get("unit")=="rad": raan=radians_to_degrees(float(raan["value"]))
        elif isinstance(raan, dict): raan=float(raan.get("value",0))
        elif raan is not None: raan=float(raan)
        else: raan=0
        aop=extracted.get("aopDeg") or extracted.get("argumentOfPeriapsisDeg")
        if isinstance(aop, dict) and aop.get("unit")=="rad": aop=radians_to_degrees(float(aop["value"]))
        elif isinstance(aop, dict): aop=float(aop.get("value",0))
        elif aop is not None: aop=float(aop)
        else: aop=0
        ta=extracted.get("trueAnomalyDeg")
        if isinstance(ta, dict) and ta.get("unit")=="rad": ta=radians_to_degrees(float(ta["value"]))
        elif isinstance(ta, dict): ta=float(ta.get("value",0))
        elif ta is not None: ta=float(ta)
        else: ta=0
        dur_val=None; dur_unit=None; stop_type=None
        if duration:
            if not isinstance(duration, dict):
                return ExtractionResult("needs_clarification", missing=["duration"])
            try:
                val=float(duration.get("value"))
            except (TypeError, ValueError):
                return ExtractionResult("needs_clarification", missing=["duration"])
            unit=duration.get("unit")
            if not isinstance(unit, str) or not unit.strip():
                return ExtractionResult("needs_clarification", missing=["duration"])
            try: conv_val, conv_unit, stop_type = convert_duration_to_hours_or_days(val, unit); dur_val=conv_val; dur_unit=conv_unit
            except ValueError:
                ul = str(unit).lower()
                if "sec" in ul or ul.strip() in ("s",): dur_val=round(float(val),6); dur_unit="seconds"; stop_type="ElapsedSeconds"
                elif "min" in ul: dur_val=round(float(val)*60.0,6); dur_unit="seconds"; stop_type="ElapsedSeconds"
                elif "hour" in ul: dur_val=round(float(val),6); dur_unit="hours"; stop_type="ElapsedHours"
                elif "day" in ul: dur_val=round(float(val),6); dur_unit="days"; stop_type="ElapsedDays"
                elif "orbit" in ul or "period" in ul: dur_val=round(float(val),6); dur_unit="orbital periods"; stop_type="OrbitPeriods"
                else: return ExtractionResult("needs_clarification",missing=["duration unit in seconds, minutes, hours, days or orbits"])
        if re.search(r"\bprince[ -]?dormand\s*(?:7\s*/\s*8|78)\b", user_text or "", re.I):
            extracted=dict(extracted, integrator="PrinceDormand78")
        elif re.search(r"\brunge[ -]?kutta\s*89\b", user_text or "", re.I):
            extracted=dict(extracted, integrator="RungeKutta89")
        integrator=extracted.get("integrator","RungeKutta89")
        if integrator not in ("RungeKutta89","PrinceDormand78"): integrator="RungeKutta89"
        forces=extracted.get("forces"); maneuvers=extracted.get("maneuvers",[])
        # The user text is the source of truth for force specs too: patch the
        # extractor's forces with deterministically parsed statements (degree
        # / order, drag model, SRP, point masses), same pattern as burns.
        _force_specs, _force_notes = parse_force_specs(user_text)
        joint=re.search(r"\bdegree and order\s+(\d+)\b",user_text or "",re.I)
        if joint: _force_specs.update(gravityDegree=int(joint[1]),gravityOrder=int(joint[1]))
        third=re.search(r"\b(?:third bodies|point masses|perturbers):?\s+(none|(?:Sun|Earth|Luna|Moon|Jupiter|Mars|Mercury|Venus)\b(?:(?:\s+and\s+|\s*[+,]\s*)(?:Sun|Earth|Luna|Moon|Jupiter|Mars|Mercury|Venus)\b)*)",user_text or "",re.I)
        if third and not re.search(r"(?:no|without)\s*$",user_text[:third.start()],re.I):
            group=third[1]
            if re.match(r"\s+(?:gravity|harmonics|orbit)\b",user_text[third.end():],re.I):
                group=group.rsplit(",",1)[0]
            _force_specs["pointMasses"]=["Luna" if x.lower()=="moon" else x.capitalize() for x in re.findall(r"Sun|Earth|Luna|Moon|Jupiter|Mars|Mercury|Venus",group,re.I)]
        if re.search(r"\b(?:Moon|Luna) and Sun as point masses\b",user_text or "",re.I):
            _force_specs["pointMasses"]=["Luna","Sun"]
        primary="Luna" if central_body=="Moon" else central_body
        if primary in _force_specs.get("pointMasses",[]):
            _force_specs["pointMasses"].remove(primary)
            _force_notes.append(f"{central_body} is already the primary and cannot also be a third body.")
        if re.search(r"\b(?:atmospheric )?drag and (?:solar radiation pressure|SRP) off\b",user_text or "",re.I):
            _force_specs.update(srpEnabled=False,dragEnabled=False)
        if re.search(r"\bno third bodies,\s*(?:atmospheric )?drag,? or solar radiation pressure",user_text or "",re.I):
            _force_specs.update(srpEnabled=False,dragEnabled=False)
        for key,word in (("srpEnabled",r"(?:solar radiation pressure|srp)"),("dragEnabled",r"drag")):
            toggle=re.search(r"\b"+word+r"\s+(?:is\s+)?(on|off|enabled|disabled)\b",user_text or "",re.I)
            if toggle:_force_specs[key]=toggle[1].lower() in ("enabled","on")
        _force_specs.update(student.switches)
        if student.point_masses is not None:
            primary = "Luna" if central_body == "Moon" else central_body
            _force_specs["pointMasses"] = [b for b in student.point_masses if b != primary]
        if _force_specs:
            if not isinstance(forces, dict):
                forces = {}
            if "gravityDegree" in _force_specs:
                forces["gravityDegree"] = _force_specs["gravityDegree"]
            if "gravityOrder" in _force_specs:
                forces["gravityOrder"] = _force_specs["gravityOrder"]
            if "srpEnabled" in _force_specs:
                forces["solarRadiationPressure"] = _force_specs["srpEnabled"]
            if "dragModel" in _force_specs:
                forces["dragModel"] = _force_specs["dragModel"]
            if "dragEnabled" in _force_specs:
                _drag = forces.get("atmosphericDrag")
                if not isinstance(_drag, dict):
                    _drag = {}
                    forces["atmosphericDrag"] = _drag
                _drag["enabled"] = _force_specs["dragEnabled"]
                if _force_specs["dragEnabled"] and "dragModel" in _force_specs:
                    _drag["model"] = _force_specs["dragModel"]
            if "pointMasses" in _force_specs:
                forces["pointMasses"] = _force_specs["pointMasses"]
            conv_warnings.extend(_force_notes)
        if re.search(r"\bhohmann\b",user_text or "",re.I):
            if re.search(r"\b(?:impulsive burn|impulse|target(?:[- ]orbit)? eccentricity)\b",user_text,re.I):
                return ExtractionResult("needs_clarification",missing=["a single circular-target Hohmann transfer without additional burns"])
            _targets=parse_hohmann_targets(user_text)
            _targets=list(dict.fromkeys(_targets))
            _trigger=re.search(r"\bat\s+(?:the\s+)?(?:next\s+)?(periapsis|apoapsis)\b",user_text,re.I)
            if len(_targets)!=1 or not _trigger:
                return ExtractionResult("needs_clarification", missing=["Hohmann target radius or altitude and trigger apsis"])
            _value,_kind=_targets[0]
            maneuvers=[{"type":"Hohmann","id":"M1","apsis":_trigger.group(1).lower(),"targetOrbitRadiusKm":_value+(body_radius if _kind=="altitude" else 0)}]
        explicit_burns, burn_error = explicit_maneuvers(user_text or "", body_radius)
        if burn_error: return ExtractionResult("needs_clarification", missing=[burn_error])
        if explicit_burns is not None and re.search(r"\bhohmann\b",user_text or "",re.I):
            return ExtractionResult("needs_clarification", missing=["combined Hohmann and timed burn sequence"])
        if explicit_burns is not None: maneuvers=explicit_burns
        elif re.search(r"\b(?:burn|impuls(?:e|ive)|delta[ -]?v)\b", re.sub(r"\bfor a burn, preserve burnVector\b","",user_text or "",flags=re.I), re.I) and not maneuvers:
            return ExtractionResult("needs_clarification", missing=["burn trigger and vector"])
        man_missing=_missing_burn_size(maneuvers)
        if man_missing:
            return ExtractionResult("needs_clarification", missing=man_missing)
        # The user text is the source of truth for burn size: reconcile the
        # extractor's unit-less deltaVKmS magnitudes against stated units.
        maneuvers, _burn_notes = (maneuvers, []) if explicit_burns is not None else reconcile_burn_units(maneuvers, user_text)
        conv_warnings.extend(_burn_notes)
        # The user text is the source of truth for Hohmann targets too: an
        # altitude-worded target ("to ... N km altitude") is an altitude, so
        # add the body radius; radius/from-center wording stays a radius.
        maneuvers, _hohmann_notes = reconcile_hohmann_target(
            maneuvers, user_text, body_radius)
        conv_warnings.extend(_hohmann_notes)
        # Names are owned by Python, never by the model: any model-provided
        # spacecraftName/experimentName keys are ignored and generated instead.
        exp_name, sc_name = self._safe_defaults(user_text, central_body)
        exp_name=facts.get("experimentName",exp_name)
        sc_name=facts.get("spacecraftName",exp_name)
        # P9 extractor pre-checks: schema bounds BEFORE the interpreter is
        # called, with plain-language stops. Physics-rule rejections (minimum
        # periapsis, SOI) stay in the validator after the interpreter.
        _pre_errs: List[str] = []
        try:
            if inc < 0.0 or inc > 180.0:
                _pre_errs.append(
                    "Inclination must be between 0 and 180 degrees (got %g)." % inc)
        except (TypeError, ValueError):
            pass
        try:
            if (sma is not None and ecc is not None and 0 <= float(ecc) < 0.99
                    and float(sma) > 0 and float(sma) * (1 - float(ecc)) <= body_radius):
                _pre_errs.append("Periapsis intersects the central body's surface.")
            if ecc is not None and not (0.0 <= float(ecc) < 0.99):
                _pre_errs.append(
                    "Eccentricity must satisfy 0 <= e < 0.99 for a bound orbit (got %s)." % (ecc,))
        except (TypeError, ValueError):
            pass
        try:
            if sma is not None and not (float(sma) > 0.0):
                _pre_errs.append(
                    "Semi-major axis must be positive (got %s km)." % (sma,))
        except (TypeError, ValueError):
            pass
        try:
            # Raw semi-major-axis values are checked before the
            # below-radius altitude reinterpretation: a stated non-positive
            # sma is a schema violation, not an altitude.
            _raw_orbit = extracted.get("orbit") if isinstance(extracted, dict) else None
            if isinstance(_raw_orbit, dict) and _raw_orbit.get("kind") == "semiMajorAxisKm":
                _raw_sma = _raw_orbit.get("value", _raw_orbit.get("semiMajorAxisKm"))
                if _raw_sma is not None and not (float(_raw_sma) > 0.0):
                    _pre_errs.append(
                        "Semi-major axis must be positive (got %s km)." % (_raw_sma,))
        except (TypeError, ValueError):
            pass
        try:
            _dur_caps = {"seconds": 31536000.0, "hours": 8760.0, "days": 365.0,
                         "orbital periods": 365.0}
            if dur_unit in _dur_caps and not (0.0 < float(dur_val) <= _dur_caps[dur_unit]):
                _pre_errs.append(
                    "Duration must be between 0 and %g %s (got %s)." % (
                        _dur_caps[dur_unit], dur_unit, dur_val))
        except (TypeError, ValueError):
            pass
        try:
            _fchk = forces if isinstance(forces, dict) else {}
            if "gravityDegree" in _fchk:
                _gd = int(_fchk["gravityDegree"])
                if _gd < 0 or _gd > 20:
                    _pre_errs.append(
                        "Gravity degree must be between 0 and 20 (got %d)." % _gd)
            if "gravityOrder" in _fchk:
                _go = int(_fchk["gravityOrder"])
                if _go < 0 or _go > 20:
                    _pre_errs.append(
                        "Gravity order must be between 0 and 20 (got %d)." % _go)
            if "gravityDegree" in _fchk and "gravityOrder" in _fchk:
                if int(_fchk["gravityOrder"]) > int(_fchk["gravityDegree"]):
                    _pre_errs.append(
                        "Gravity order must not exceed gravity degree "
                        "(got order %s, degree %s)." % (_fchk["gravityOrder"], _fchk["gravityDegree"]))
        except (TypeError, ValueError):
            pass
        if _pre_errs:
            return ExtractionResult("invalid", errors=_pre_errs)
        # Frame / state-type / epoch hints (P4, interpreter-owned): record what
        # the user said; defaults fill the rest. The interpreter produces the
        # experiment and verify compares, mirroring the force-spec pattern.
        # Explicit extracted keys (sweep/patch path, built from an experiment)
        # win over text hints.
        _fshints, _fsnotes = parse_frame_state_epoch(user_text, central_body)
        stamp=re.search(r"\b(?:start|epoch)(?:\s+epoch)?\s*(?:to|at|is|=|:)?\s*(\d{4}-\d\d-\d\d)[T ](\d\d:\d\d(?::\d\d)?)\s*(?:UTC|Z)\b",user_text or "",re.I)
        if stamp:
            import datetime
            try:
                dt=datetime.datetime.fromisoformat(stamp[1]+"T"+stamp[2])
            except ValueError:
                return ExtractionResult("needs_clarification",missing=["valid UTC start date and time"])
            _fshints.update(epochFormat="UTCGregorian",epochValue=dt.strftime("%d %b %Y %H:%M:%S.000"))
        fmt=re.search(r"\b(UTC|TAI|TT|TDB)(Gregorian|ModJulian)\b",user_text or "",re.I)
        if fmt:
            _fshints["epochFormat"]=fmt[1].upper()+("Gregorian" if fmt[2].lower()=="gregorian" else "ModJulian")
            if fmt[2].lower()=="modjulian":
                mj=re.search(r"\b(?:start at|epoch)\s+(\d{4,6}(?:\.\d+)?)\b",user_text or "",re.I)
                if mj:_fshints["epochValue"]=mj[1]
        conv_warnings.extend(_fsnotes)
        _default_frame = ("LunaMJ2000Eq" if central_body == "Moon"
                          else "%sMJ2000Eq" % central_body)
        _frame = _fshints.get("frame") or extracted.get("frame") or _default_frame
        _state = (_fshints.get("stateType") or ("Cartesian" if ec else None)
                  or extracted.get("stateType") or ("Cartesian" if cartesian else "Keplerian"))
        _epoch_fmt = _fshints.get("epochFormat") or extracted.get("epochFormat") or "UTCGregorian"
        _epoch_val = _fshints.get("epochValue") or extracted.get("epochValue") or "01 Jan 2026 12:00:00.000"
        # Provenance for the authoritative-epoch repair: True when the value
        # came from the user's text (or an explicit sweep/patch experiment),
        # False when it is just the schema default.
        _epoch_fmt_stated = "epochFormat" in _fshints or bool(extracted.get("epochFormatStated"))
        _epoch_val_stated = "epochValue" in _fshints or bool(extracted.get("epochValueStated"))
        # P5 event hints (code-owned): record eclipse/contact asks.
        _ev_hints, _ev_notes = parse_event_hints(user_text)
        if any(n.startswith("event_hint_unresolved:") for n in _ev_notes):
            return ExtractionResult("needs_clarification", missing=["ground-station coordinates"])
        conv_warnings.extend(_ev_notes)
        # Only rely on sweep/patch values when text has no event details.
        if not _ev_hints and isinstance(extracted.get("events"), list) and extracted.get("events"):
            _ev_hints = extracted.get("events")
        # P6 outputs hints (code-owned): record ephemeris/report asks.
        _out_hints, _out_notes = parse_output_hints(user_text)
        conv_warnings.extend(_out_notes)
        if not _out_hints and isinstance(extracted.get("outputs"), dict) and extracted.get("outputs"):
            _out_hints = extracted.get("outputs")
        # P7 analysis hints (code-owned): record stated Isp.
        _isp_hint, _isp_notes = parse_analysis_hints(user_text)
        conv_warnings.extend(_isp_notes)
        if _isp_hint is None and isinstance(extracted.get("ispSecsHint"), (int, float)):
            _isp_hint = extracted.get("ispSecsHint")
        _step_text=re.sub(r"\bephemeris\s+(?:output\s+)?step(?:\s+size)?\s*(?:of|is|=)?\s*\d+(?:\.\d+)?\s*(?:seconds?|secs?|s)\b", "", user_text or "", flags=re.I)
        _step=re.search(r"\b(?:initial\s+step(?:\s+size)?|integration\s+step(?:\s+size)?|step\s+size)\s*(?:of|is|=)?\s*(\d+(?:\.\d+)?)\s*(?:seconds?|secs?|s)\b",_step_text,re.I)
        if not _step: _step=re.search(r"\b(\d+(?:\.\d+)?)\s*[- ]seconds?\s+(?:initial\s+)?(?:integrator\s+)?step\b",user_text or "",re.I)
        _geom={}
        for _pattern,_key in ((r"\b(?:drag coefficient\s*)?Cd\s*(?:=|of)?\s*(\d+(?:\.\d+)?)","coefficientOfDrag"),(r"\bdrag area\s*(?:=|of)?\s*(\d+(?:\.\d+)?)\s*(?:square\s+met(?:er|re)s?|m(?:2|²))","dragAreaM2"),(r"\b(?:reflectivity coefficient\s*)?Cr\s*(?:=|of)?\s*(\d+(?:\.\d+)?)","coefficientOfReflectivity"),(r"\bSRP area\s*(?:=|of)?\s*(\d+(?:\.\d+)?)\s*(?:square\s+met(?:er|re)s?|m(?:2|²))","srpAreaM2")):
            _m=re.search(_pattern,user_text or "",re.I)
            if _m: _geom[_key]=float(_m.group(1))
        _out_step=re.search(r"\bephemeris\s+(?:output\s+)?step(?:\s+size)?\s*(?:of|is|=)?\s*(\d+(?:\.\d+)?)\s*(?:seconds?|secs?|s)\b",user_text or "",re.I)
        if not _out_step:
            _out_step=re.search(r"\b(?:ephemeris(?:\s+sampled)?|sample (?:it|the trajectory))\s+every\s+(\d+(?:\.\d+)?)\s*(?:seconds?|secs?|s)\b",user_text or "",re.I)
        if not _out_step and (_out_hints or {}).get("ephemerisFormat"):
            _out_step=re.search(r"\bwith\s+(\d+(?:\.\d+)?)\s*(?:seconds?|secs?|s)\s+spacing\b",user_text or "",re.I)
        if _out_step:
            _out_hints=dict(_out_hints or {},ephemerisStepSecs=float(_out_step.group(1)))
        _fuel_off=bool(re.search(r"\b(?:(?:do not|don't|never)\s+(?:calculate|compute|estimate)\s+(?:(?:a|an|any|the)\s+)?(?:fuel|propellant)|(?:no|skip)\s+(?:fuel|propellant)(?:\s+or\s+(?:fuel|propellant))?\s+(?:budget|estimate))\b",user_text or "",re.I))
        if re.search(r"\b(?:skip|no)\s+(?:the\s+)?(?:fuel|propellant)(?:\s+(?:and|or)\s+(?:fuel|propellant)(?:-use)?)?\s+(?:budget|estimate|calculation)\b|\bleave\s+(?:the\s+)?(?:fuel|propellant)[ -]budget\s+(?:computation\s+)?disabled\b",user_text or "",re.I):
            _fuel_off=True
        if re.search(r"(?<!not\s)(?<!never\s)\b(?:leave\s+out|omit)\s+(?:(?:a|an|any|the)\s+)?(?:(?:estimate|calculation|budget)\s+of\s+(?:fuel|propellant)(?:\s+use)?|(?:fuel|propellant)(?:\s+use)?\s+(?:estimate|calculation|budget))\b",user_text or "",re.I):
            _fuel_off=True
        normalized={"experimentName":exp_name,"spacecraftName":sc_name,"dryMassKg":dry_mass_val,"centralBody":central_body,"semiMajorAxisKm":sma,"eccentricity":ecc,"inclinationDeg":inc if inc is not None else 0,"sunSyncIncDeg":_sunsync_authoritative,"raanDeg":raan,"argumentOfPeriapsisDeg":aop,"trueAnomalyDeg":ta,"durationValue":dur_val,"durationUnit":dur_unit,"stopConditionType":stop_type,"integrator":integrator,"forces":forces,"maneuvers":maneuvers,"cartesian":cartesian,"bodyRadiusKm":body_radius,"frame":_frame,"stateType":_state,"epochFormat":_epoch_fmt,"epochValue":_epoch_val,"epochFormatStated":_epoch_fmt_stated,"epochValueStated":_epoch_val_stated,"events":_ev_hints,"outputs":_out_hints,"ispSecsHint":_isp_hint}
        if re.search(r"\b(?:prince[ -]?dormand\s*(?:7\s*/\s*8|78)|runge[ -]?kutta\s*89)\b",user_text or "",re.I): normalized["integratorStated"]=True
        normalized["statedFields"]=sorted(facts)
        normalized["explicitForces"]=_force_specs
        normalized["frameStated"]=bool(_fshints.get("frame") or _default_frame.lower() in (user_text or "").lower())
        normalized["stateTypeStated"]=bool(_fshints.get("stateType") or ec)
        normalized["orbitSource"]=orbit.get("kind") if isinstance(orbit,dict) else None
        if not _step:_step=re.search(r"\binitial (?:integrator )?step(?: size)? to (\d+(?:\.\d+)?) seconds?",user_text or "",re.I)
        if _step: normalized["stepSizeSecs"]=float(_step.group(1))
        for pattern,key in ((r"drag coefficient(?: Cd)?","coefficientOfDrag"),(r"reflectivity coefficient(?: Cr)?","coefficientOfReflectivity"),
                            (r"drag (?:with )?area","dragAreaM2"),(r"SRP (?:on with )?area","srpAreaM2")):
            match=re.search(r"\b"+pattern+r"\s*(?:of|is|=)?\s*(\d+(?:\.\d+)?)",user_text or "",re.I)
            if match:_geom[key]=float(match[1])
        if _geom: normalized["spacecraftGeometry"]=_geom
        if _fuel_off: normalized["computeFuelBudget"]=False
        elif _isp_notes and maneuvers:
            normalized["computeFuelBudget"]=True
        from .prompt_builder import build_canonical_prompt
        if student.report_sma:
            normalized["reportInitialSMA"] = True
        prompt=build_canonical_prompt(normalized)
        return ExtractionResult("ok", data=normalized, prompt=prompt, extracted=extracted, warnings=conv_warnings)
    async def process(self, user_text: str) -> ExtractionResult:
        user_text=_expand_million_distances(user_text)
        extractor_failed=False
        if self.extractor_client:
            try:
                extracted=await self.extractor_client.extract(user_text)
                _log_extractor_ok(extracted)
            except Exception as e:
                _log_extractor_failure(e)
                extractor_failed=self._is_real_extractor()
                extracted=self._fallback_extract(user_text)
        else: extracted=self._fallback_extract(user_text)
        from orbitlab_backend.clients.extractor_client import normalize_extracted
        res=self.deterministic_convert(normalize_extracted(extracted), user_text)
        if extractor_failed and res.status!="ok":
            from orbitlab_backend.orchestrator.errors import ExtractorUnavailable
            raise ExtractorUnavailable()
        return res
    def process_sync(self, user_text: str) -> ExtractionResult:
        user_text=_expand_million_distances(user_text)
        extractor_failed=False
        if self.extractor_client and hasattr(self.extractor_client, 'extract_sync'):
            try:
                extracted=self.extractor_client.extract_sync(user_text)
                _log_extractor_ok(extracted)
            except Exception as e:
                _log_extractor_failure(e)
                extractor_failed=self._is_real_extractor()
                extracted=self._fallback_extract(user_text)
        else: extracted=self._fallback_extract(user_text)
        from orbitlab_backend.clients.extractor_client import normalize_extracted
        res=self.deterministic_convert(normalize_extracted(extracted), user_text)
        if extractor_failed and res.status!="ok":
            from orbitlab_backend.orchestrator.errors import ExtractorUnavailable
            raise ExtractorUnavailable()
        return res
    @staticmethod
    def _is_real_extractor_static(client) -> bool:
        try:
            from orbitlab_backend.clients.extractor_client import OpenAIExtractor
            return isinstance(client, OpenAIExtractor)
        except Exception:
            return False
    def _is_real_extractor(self) -> bool:
        return self._is_real_extractor_static(self.extractor_client)

    def extract_patch(self, previous_raw: Dict[str, Any], user_text: str) -> Optional[Dict[str, Any]]:
        """Extractor patch mode (P8): ask the model for an updated extraction.

        Returns the previous extraction with ONLY the requested changes
        overlaid (model output merged over a copy of the base, so untouched
        fields can never be lost), or None when no model extractor is
        configured (deterministic patches are then the only path).
        """
        try:
            client = self.extractor_client
            if client is None or not hasattr(client, "extract_sync"):
                return None
            import copy as _copy
            import json as _json
            prompt = (
                "You are patching a previous OrbitLab extraction. "
                "Previous extraction JSON: %s\n"
                "Follow-up message: %s\n"
                "Return the FULL updated extraction JSON with ONLY the fields "
                "the follow-up asks to change modified. Copy every number exactly. "
                "Output ONE JSON object, nothing else."
                % (_json.dumps(previous_raw), user_text))
            out = client.extract_sync(prompt)
            if isinstance(out, str):
                out = _json.loads(out)
            if not isinstance(out, dict):
                return None
            from orbitlab_backend.clients.extractor_client import normalize_extracted
            patch = normalize_extracted(out)
            merged = _copy.deepcopy(previous_raw) if isinstance(previous_raw, dict) else {}
            for key, value in patch.items():
                if value is None:
                    continue
                if isinstance(value, dict):
                    base_sub = merged.get(key)
                    if isinstance(base_sub, dict):
                        sub = dict(base_sub)
                        for sk, sv in value.items():
                            if sv is not None:
                                sub[sk] = sv
                        merged[key] = sub
                    else:
                        merged[key] = value
                elif isinstance(value, list) and not value:
                    continue
                else:
                    merged[key] = value
            return merged
        except Exception as e:
            _log_extractor_failure(e)
        return None
    def _fallback_extract(self, text: str) -> Dict[str,Any]:
        low=text.lower(); body=None
        for b in ["Earth","Moon","Mars","Mercury","Venus","Jupiter","Sun","Saturn","Uranus","Neptune"]:
            if b.lower() in low: body=b; break
        if body is None and re.search(r"\b(?:lunar|luna)\b",low) and not re.search(r"\b(?:include|perturbers?|point masses?)\s+luna\b",low): body="Moon"
        dry=None
        import re as _re; m=_re.search(r"(\d+\.?\d*)\s*kg", low)
        if m: dry=float(m.group(1))
        orbit=None
        # Restrict this wording to the circular-orbit clause so an unrelated
        # transfer target or station height cannot become the initial orbit.
        surface=_re.search(r"\bcircular\b[^.;]{0,60}?\borbit\b[^.;]{0,30}?(\d+(?:\.\d+)?)\s*km\s+above\s+(?:the\s+)?surface\b", low)
        m=_re.search(r"(\d+\.?\d*)\s*km\s*circular", low)
        if surface:
            orbit={"kind":"circularAltitudeKm","value":float(surface.group(1)),"unit":"km"}
        elif m: orbit={"kind":"circularAltitudeKm","value":float(m.group(1)),"unit":"km"}
        else:
            m=_re.search(r"altitude\s*(\d+\.?\d*)\s*km", low)
            if m:
                e=None; me=_re.search(r"e(ccentricity)?\s*=?\s*(\d+\.?\d*)", low)
                if me: e=float(me.group(2))
                orbit={"kind":"periapsisAltitudeKm","value":float(m.group(1)),"unit":"km","eccentricity":e}
            else:
                # Reversed order ("500 km altitude", what the sweep UI and
                # plain phrasing emit): the number precedes the unit word.
                m=_re.search(r"(\d+\.?\d*)\s*km\s*altitude", low)
                if m: orbit={"kind":"circularAltitudeKm","value":float(m.group(1)),"unit":"km"}
                else:
                    # "400 km ... circular ... orbit" within one clause.
                    m=_re.search(r"(\d+\.?\d*)\s*km\b.{0,60}?\bcircular\b", low)
                    if m: orbit={"kind":"circularAltitudeKm","value":float(m.group(1)),"unit":"km"}
                    else:
                        m=_re.search(r"sma\s*(\d+\.?\d*)", low)
                        if m: orbit={"kind":"semiMajorAxisKm","value":float(m.group(1)),"unit":"km"}
        ecc=None; me=_re.search(r"eccentricity\s*(\d+\.?\d*)", low)
        if me: ecc=float(me.group(1))
        duration=None; m=_re.search(r"propagate.*?(\d+\.?\d*)\s*(orbital periods|orbital period|orbits|orbit|hours|days|seconds|minutes|secs|seconds)", low)
        if m: duration={"value":float(m.group(1)),"unit":m.group(2)}
        else:
            m=_re.search(r"for\s+(\d+\.?\d*)\s*(days?|hours?|minutes?|seconds?|orbital periods|orbital period|orbits|orbit)", low)
            if m:
                unit=m.group(2)
                if unit in ("day","hour","minute","second"): unit+="s"
                duration={"value":float(m.group(1)),"unit":unit}
        integrator=None
        if "prince" in low: integrator="PrinceDormand78"
        elif "runge" in low: integrator="RungeKutta89"
        return {"centralBody":body,"dryMassKg":dry,"orbit":orbit,"eccentricity":ecc,"duration":duration,"integrator":integrator,"forces":None,"maneuvers":[],"cartesian":None,"raw_text":text}

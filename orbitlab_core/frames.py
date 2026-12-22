"""Inertial / Earth-fixed frame math (pure functions, no I/O).

Keplerian elements are only meaningful in an inertial frame. When the user
asks for a fixed-frame state, the front step converts Keplerian elements to
an EarthFixed Cartesian state (ECI elements rotated into ECEF at the epoch);
the validator rotates EarthFixed Cartesian states back to ECI before the
physical sanity checks. Genuinely invalid combinations are still rejected.
"""
from __future__ import annotations

import math
import re as _re
from typing import Any, Dict, Optional, Tuple

# Earth rotation rate (rad/s).
EARTH_ROT_RATE_RAD_S = 7.2921159e-5

_GREG_MONTHS = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
                "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12}

_GREG_RE = _re.compile(
    r"^\s*(\d{1,2})\s+(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*"
    r"\s+(\d{4})\s+(\d{1,2}):(\d{2})(?::(\d{2})(?:\.(\d{1,3}))?)?\s*$",
    _re.IGNORECASE)


def gregorian_to_jd(value: Any) -> Optional[float]:
    """'DD Mon YYYY HH:MM:SS.mmm' -> Julian date (day starts at noon).
    Missing seconds default to 0; missing '.mmm' to .000. None when invalid.
    """
    try:
        m = _GREG_RE.match(str(value or ""))
        if not m:
            return None
        day = int(m.group(1))
        mon = _GREG_MONTHS[m.group(2).lower()[:3]]
        year = int(m.group(3))
        hh = int(m.group(4)) if m.group(4) is not None else 12
        mi = int(m.group(5)) if m.group(5) is not None else 0
        ss = int(m.group(6)) if m.group(6) is not None else 0
        ms = int((m.group(7) + "000")[:3]) if m.group(7) else 0
        if not (1 <= day <= 31 and 1900 <= year <= 2100):
            return None
        if not (0 <= hh <= 23 and 0 <= mi <= 59 and 0 <= ss <= 60):
            return None
        if mon <= 2:
            year -= 1
            mon += 12
        a = year // 100
        b = 2 - a + a // 4
        day_frac = (day + (hh * 3600.0 + mi * 60.0 + ss + ms / 1000.0) / 86400.0)
        return (math.floor(365.25 * (year + 4716))
                + math.floor(30.6001 * (mon + 1))
                + day_frac + b - 1524.5)
    except (TypeError, ValueError, KeyError, AttributeError):
        return None


def gmst_rad(jd_ut1: float) -> float:
    """IAU-1982 Greenwich Mean Sidereal Time in radians (280.46061837 deg
    at J2000). Same linear form as the viewer's gmstDeg helper."""
    g = 280.46061837 + 360.98564736629 * (jd_ut1 - 2451545.0)
    return math.radians(g % 360.0)


def keplerian_to_cartesian_eci(a_km: float, ecc: float, inc_deg: float,
                               raan_deg: float, aop_deg: float,
                               ta_deg: float, mu_km3_s2: float):
    """Keplerian elements -> ECI position/velocity. Returns ((x,y,z),(vx,vy,vz))."""
    inc = math.radians(inc_deg)
    raan = math.radians(raan_deg)
    aop = math.radians(aop_deg)
    nu = math.radians(ta_deg)
    cos_nu, sin_nu = math.cos(nu), math.sin(nu)
    denom = 1.0 + ecc * cos_nu
    cos_e = (ecc + cos_nu) / denom
    sin_e = math.sqrt(max(0.0, 1.0 - ecc * ecc)) * sin_nu / denom
    r_pf = (a_km * (cos_e - ecc),
            a_km * math.sqrt(max(0.0, 1.0 - ecc * ecc)) * sin_e, 0.0)
    r_norm = a_km * (1.0 - ecc * cos_e)
    v_fac = math.sqrt(mu_km3_s2 * a_km) / r_norm
    v_pf = (-v_fac * sin_e,
            v_fac * math.sqrt(max(0.0, 1.0 - ecc * ecc)) * cos_e, 0.0)
    cO, sO = math.cos(raan), math.sin(raan)
    ci, si = math.cos(inc), math.sin(inc)
    cw, sw = math.cos(aop), math.sin(aop)
    r11 = cO * cw - sO * sw * ci
    r12 = -cO * sw - sO * cw * ci
    r21 = sO * cw + cO * sw * ci
    r22 = -sO * sw + cO * cw * ci
    r31 = sw * si
    r32 = cw * si
    r33 = ci
    r = (r11 * r_pf[0] + r12 * r_pf[1],
         r21 * r_pf[0] + r22 * r_pf[1],
         r31 * r_pf[0] + r32 * r_pf[1] + r33 * r_pf[2])
    v = (r11 * v_pf[0] + r12 * v_pf[1],
         r21 * v_pf[0] + r22 * v_pf[1],
         r31 * v_pf[0] + r32 * v_pf[1] + r33 * v_pf[2])
    return r, v


def eci_to_ecef(r_eci, v_eci, jd_ut1: float):
    """Rotate an ECI state into ECEF at the epoch (Earth rotation included
    in the velocity). Returns ((x,y,z),(vx,vy,vz)) in km / km/s."""
    g = gmst_rad(jd_ut1)
    c, s = math.cos(g), math.sin(g)
    x, y, z = (float(r_eci[0]), float(r_eci[1]), float(r_eci[2]))
    vx, vy, vz = (float(v_eci[0]), float(v_eci[1]), float(v_eci[2]))
    we = EARTH_ROT_RATE_RAD_S
    xe, ye, ze = c * x + s * y, -s * x + c * y, z
    vxe = c * vx + s * vy + we * ye
    vye = -s * vx + c * vy - we * xe
    return (xe, ye, ze), (vxe, vye, vz)


def ecef_to_eci(r_ecef, v_ecef, jd_ut1: float):
    """Inverse of eci_to_ecef: ECEF state back to ECI at the epoch."""
    g = gmst_rad(jd_ut1)
    c, s = math.cos(g), math.sin(g)
    xe, ye, ze = (float(r_ecef[0]), float(r_ecef[1]), float(r_ecef[2]))
    vxe, vye, vze = (float(v_ecef[0]), float(v_ecef[1]), float(v_ecef[2]))
    we = EARTH_ROT_RATE_RAD_S
    # v_eci = R^T (v_ecef + we x r_ecef)
    tx, ty = vxe - we * ye, vye + we * xe
    x = c * xe - s * ye
    y = s * xe + c * ye
    vx = c * tx - s * ty
    vy = s * tx + c * ty
    return (x, y, ze), (vx, vy, vze)


def epoch_to_jd(epoch_format: str, epoch_value: Any) -> Optional[float]:
    """Epoch (format, value) -> Julian date. ModJulian values are day
    numbers; Gregorian values are calendar strings. None when unparseable."""
    try:
        fmt = str(epoch_format or "")
        if "ModJulian" in fmt:
            return float(epoch_value) + 2400000.5
        return gregorian_to_jd(epoch_value)
    except (TypeError, ValueError):
        return None


def keplerian_earthfixed_to_cartesian(experiment: Dict[str, Any],
                                      mu_km3_s2: float):
    """Convert a Keplerian+EarthFixed initial orbit to Cartesian+EarthFixed.

    Takes the experiment mapping (mutates its initialOrbit in place) and
    returns (orbit_dict_or_None, warning_or_None). None means "not
    applicable or not convertible": the caller must leave the experiment
    untouched so the validator rule still rejects genuinely invalid
    combinations. Epoch scales are treated as UTC for the fixed-frame
    rotation (documented approximation).
    """
    try:
        if not isinstance(experiment, dict):
            return None, None
        if experiment.get("centralBody") != "Earth":
            return None, None
        orbit = experiment.get("initialOrbit") or {}
        if not isinstance(orbit, dict):
            return None, None
        if orbit.get("coordinateSystem") != "EarthFixed":
            return None, None
        if orbit.get("type") != "Keplerian":
            return None, None
        els = orbit.get("elements") or {}
        if not isinstance(els, dict):
            return None, None
        sma = float(els.get("semiMajorAxisKm"))
        ecc = float(els.get("eccentricity", 0.0) or 0.0)
        if not (sma > 0.0 and 0.0 <= ecc < 1.0):
            return None, None
        inc = float(els.get("inclinationDeg", 0.0) or 0.0)
        raan = float(els.get("raanDeg", 0.0) or 0.0)
        aop = float(els.get("argumentOfPeriapsisDeg", 0.0) or 0.0)
        ta = float(els.get("trueAnomalyDeg", 0.0) or 0.0)
        epoch = experiment.get("epoch") or {}
        fmt = (epoch.get("format", "UTCGregorian")
               if isinstance(epoch, dict) else "UTCGregorian")
        val = epoch.get("value", "") if isinstance(epoch, dict) else ""
        jd = epoch_to_jd(fmt, val)
        if jd is None:
            return None, None
        r_eci, v_eci = keplerian_to_cartesian_eci(
            sma, ecc, inc, raan, aop, ta, float(mu_km3_s2))
        r_ecef, v_ecef = eci_to_ecef(r_eci, v_eci, jd)
        orbit["type"] = "Cartesian"
        orbit["elements"] = {
            "xKm": r_ecef[0], "yKm": r_ecef[1], "zKm": r_ecef[2],
            "vxKmS": v_ecef[0], "vyKmS": v_ecef[1], "vzKmS": v_ecef[2],
        }
        warn = ("fixed frame: Keplerian state converted to Cartesian in "
                "EarthFixed at the epoch (Earth rotation treated as UTC).")
        return orbit, warn
    except (TypeError, ValueError, KeyError, AttributeError, ZeroDivisionError):
        return None, None

"""Deterministic conversions for OrbitLab front step."""
from __future__ import annotations
import math
from typing import Tuple

# Fixed-frame math lives in orbitlab_core so the validator can share it.
from orbitlab_core.frames import (
    ecef_to_eci,
    eci_to_ecef,
    epoch_to_jd,
    gmst_rad,
    gregorian_to_jd,
    keplerian_earthfixed_to_cartesian,
    keplerian_to_cartesian_eci,
)

BODY_RADII_KM: dict[str, float] = {
    "Earth": 6378.1363,
    "Moon": 1737.4,
    "Mars": 3389.5,
    "Mercury": 2440.53,
    "Venus": 6051.8,
    "Jupiter": 71492,
    "Sun": 695700,
    "Saturn": 60268,
    "Uranus": 25559,
    "Neptune": 24764,
}

AU_KM = 149597870.691
MILES_TO_KM = 1.609344
M_TO_KM = 0.001

def sma_from_circular_altitude(body_radius_km: float, altitude_km: float) -> float:
    return body_radius_km + altitude_km

def sma_from_periapsis_altitude(body_radius_km: float, alt_periapsis_km: float, eccentricity: float) -> float:
    # Faithfully compute even if e>=1 or negative; do not block
    try:
        return (body_radius_km + alt_periapsis_km) / (1.0 - eccentricity)
    except ZeroDivisionError:
        return float('inf')

def sma_and_ecc_from_apses_altitudes(body_radius_km: float, apoapsis_alt_km: float, periapsis_alt_km: float) -> Tuple[float,float]:
    rp = body_radius_km + periapsis_alt_km
    ra = body_radius_km + apoapsis_alt_km
    a = (ra + rp) / 2.0
    # e = (ra - rp)/(ra+rp)
    if (ra+rp)==0:
        e=0
    else:
        e=(ra - rp)/(ra+rp)
    return a,e

def sma_from_apo_peri_radii(r_apo_km: float, r_peri_km: float) -> Tuple[float,float]:
    a=(r_apo_km+r_peri_km)/2.0
    e=(r_apo_km - r_peri_km)/(r_apo_km + r_peri_km) if (r_apo_km+r_peri_km)!=0 else 0
    return a,e

def convert_miles_to_km(miles: float) -> float:
    return miles * MILES_TO_KM
def convert_m_to_km(meters: float) -> float:
    return meters * M_TO_KM
def convert_au_to_km(au: float) -> float:
    return au * AU_KM
def radians_to_degrees(rad: float) -> float:
    return rad * 180.0 / math.pi

def convert_duration_to_hours_or_days(value: float, unit: str):
    """Pass the user stop-condition unit through unchanged. Seconds stay ElapsedSeconds, minutes become seconds (*60), hours stay ElapsedHours, days stay ElapsedDays, orbit counts stay OrbitPeriods. Canonical units: seconds|hours|days|orbital periods. Historic name kept for compatibility."""
    u = unit.strip().lower()
    u_norm = u.replace("_", " ").replace("-", " ").strip()
    u_compact = u_norm.replace(" ", "")
    if u_norm in ("s", "sec", "secs", "second", "seconds", "elapsedseconds", "elapsed seconds"):
        return (round(float(value), 6), "seconds", "ElapsedSeconds")
    elif u_norm in ("min", "mins", "minute", "minutes"):
        return (round(float(value) * 60.0, 6), "seconds", "ElapsedSeconds")
    elif u_norm in ("h", "hr", "hrs", "hour", "hours", "elapsedhours", "elapsed hours"):
        return (round(float(value), 6), "hours", "ElapsedHours")
    elif u_norm in ("d", "day", "days", "elapseddays", "elapsed days"):
        return (round(float(value), 6), "days", "ElapsedDays")
    elif u_compact in ("orbit", "orbits", "orbitperiod", "orbitperiods", "orbitalperiod", "orbitalperiods", "period", "periods", "orbitcount", "orbitcounts") or u_norm in ("orbital period", "orbital periods", "orbit period", "orbit periods"):
        return (round(float(value), 6), "orbital periods", "OrbitPeriods")
    else:
        raise ValueError(f"Unsupported duration unit: {unit}")

def fmt_sma(a_km: float) -> str:
    # Round SMA to 3 decimals when formatting
    return f"{round(a_km,3):.3f}".rstrip('0').rstrip('.') if False else f"{round(a_km,3):.3f}"

def format_sma(a_km: float) -> str:
    return f"{round(a_km,3):.3f}"


__all__ = [
    "BODY_RADII_KM",
    "AU_KM",
    "MILES_TO_KM",
    "M_TO_KM",
    "sma_from_circular_altitude",
    "sma_from_periapsis_altitude",
    "sma_and_ecc_from_apses_altitudes",
    "sma_from_apo_peri_radii",
    "convert_miles_to_km",
    "convert_m_to_km",
    "convert_au_to_km",
    "radians_to_degrees",
    "convert_duration_to_hours_or_days",
    "fmt_sma",
    "format_sma",
    # Re-exported from orbitlab_core.frames (single implementation).
    "ecef_to_eci",
    "eci_to_ecef",
    "epoch_to_jd",
    "gmst_rad",
    "gregorian_to_jd",
    "keplerian_earthfixed_to_cartesian",
    "keplerian_to_cartesian_eci",
]


def requested_state_from_keplerian(sent):
    """Convert front-step Keplerian values to the explicitly requested state.

    Equinoctial longitude uses mean anomaly, not true anomaly. Reject the
    retrograde equinoctial singularity and non-elliptical states explicitly.
    """
    import math
    kind=sent.get("stateType")
    if kind not in ("ModifiedKeplerian", "Equinoctial"):
        return None
    try:
        a,e,inc,node,aop,ta=(float(sent[k]) for k in ("semiMajorAxisKm","eccentricity","inclinationDeg","raanDeg","argumentOfPeriapsisDeg","trueAnomalyDeg"))
    except (KeyError,TypeError,ValueError) as exc:
        raise ValueError("The requested orbital element representation needs a complete initial orbit.") from exc
    if not all(math.isfinite(v) for v in (a,e,inc,node,aop,ta)) or a<=0 or not 0<=e<1 or not 0<=inc<=180:
        raise ValueError("The requested state conversion requires a finite elliptic orbit.")
    if kind=="ModifiedKeplerian":
        elements={"radiusPeriapsisKm":a*(1-e),"radiusApoapsisKm":a*(1+e),"inclinationDeg":inc,"raanDeg":node,"argumentOfPeriapsisDeg":aop,"trueAnomalyDeg":ta}
    else:
        if abs(inc-180)<1e-8: raise ValueError("Equinoctial elements are singular for an inclination of 180 degrees.")
        rad=math.pi/180
        eccentric_anomaly=2*math.atan2(math.sqrt(1-e)*math.sin(ta*rad/2),math.sqrt(1+e)*math.cos(ta*rad/2))
        mean_anomaly=eccentric_anomaly-e*math.sin(eccentric_anomaly)
        longitude=(node+aop+mean_anomaly/rad)%360
        varpi=(node+aop)*rad
        half=math.tan(inc*rad/2)
        elements={"semiMajorAxisKm":a,"equinoctialH":e*math.sin(varpi),"equinoctialK":e*math.cos(varpi),"equinoctialP":half*math.sin(node*rad),"equinoctialQ":half*math.cos(node*rad),"meanLongitudeDeg":longitude}
    return {"type":kind,"coordinateSystem":sent.get("frame"),"elements":elements}

"""Post-run sanity checks comparing trajectory outcomes against analytic
expectations (warnings only; never fail a run).

single_burn_sanity_check: for one near-tangential impulsive burn from a
near-circular orbit, the post-burn semi-major axis and eccentricity follow
from vis-viva. A mismatch (e.g. a burn applied at half strength, or an
eccentricity read off decimated min/max altitudes) produces a plain-words
warning naming the expected vs observed values.
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple


def _num(value, default=None):
    try:
        f = float(value)
    except (TypeError, ValueError):
        return default
    return f if math.isfinite(f) else default


def _point_get(p, name, default=None):
    if isinstance(p, dict):
        return _num(p.get(name), default)
    return _num(getattr(p, name, default), default)


def _elements_from_state(r, v, mu_km3_s2):
    """Semi-major axis and eccentricity from position/velocity (vis-viva +
    eccentricity vector). Returns (sma_km|None, ecc|None)."""
    try:
        rn = math.sqrt(sum(x * x for x in r))
        vn = math.sqrt(sum(x * x for x in v))
        if not (rn > 0 and vn > 0 and mu_km3_s2 > 0):
            return None, None
        energy = vn * vn / 2.0 - mu_km3_s2 / rn
        if energy >= 0.0:
            return None, None
        sma = -mu_km3_s2 / (2.0 * energy)
        rdv = sum(a * b for a, b in zip(r, v))
        ex = ((vn * vn - mu_km3_s2 / rn) * r[0] - rdv * v[0]) / mu_km3_s2
        ey = ((vn * vn - mu_km3_s2 / rn) * r[1] - rdv * v[1]) / mu_km3_s2
        ez = ((vn * vn - mu_km3_s2 / rn) * r[2] - rdv * v[2]) / mu_km3_s2
        return sma, math.sqrt(ex * ex + ey * ey + ez * ez)
    except (TypeError, ValueError, ZeroDivisionError):
        return None, None


def single_burn_sanity_check(experiment: Dict[str, Any],
                             points: Sequence[Any],
                             mu_km3_s2: float,
                             sma_rel_tol: float = 0.03,
                             ecc_abs_tol: float = 0.005):
    """Check one near-tangential impulsive burn against vis-viva.

    Scope (documented): exactly one ImpulsiveBurn with a usable 3-component
    delta-V that is mostly tangential (|normal|,|radial| <= 25% of |along|),
    from a near-circular initial orbit (e < 0.05). The burn is assumed
    prograde/retrograde along the velocity at the initial orbit radius.
    Returns a warning string on mismatch, else None (also None when out of
    scope or when inputs are unusable). Never raises.
    """
    try:
        if not isinstance(experiment, dict) or not points:
            return None
        mans = experiment.get("maneuvers") or []
        burns = [m for m in mans
                 if isinstance(m, dict) and str(m.get("type", "")) == "ImpulsiveBurn"
                 and isinstance((m.get("burnVector") or {}).get("deltaVVectorKmS"), (list, tuple))
                 and len((m.get("burnVector") or {})["deltaVVectorKmS"]) == 3]
        if len(burns) != 1:
            return None
        dv = [float(x) for x in burns[0]["burnVector"]["deltaVVectorKmS"]]
        vv, vn, vb = dv
        if abs(vv) <= 0.0 or abs(vn) > 0.25 * abs(vv) or abs(vb) > 0.25 * abs(vv):
            return None
        orbit = experiment.get("initialOrbit") or {}
        if not isinstance(orbit, dict) or orbit.get("type") != "Keplerian":
            return None
        els = orbit.get("elements") or {}
        if not isinstance(els, dict):
            return None
        a0 = _num(els.get("semiMajorAxisKm"))
        e0 = _num(els.get("eccentricity"), 0.0)
        if a0 is None or a0 <= 0.0 or e0 is None or abs(e0) >= 0.05:
            return None
        r0 = a0
        v0 = math.sqrt(mu_km3_s2 / r0)
        v1 = v0 + vv
        if v1 <= 0.0 or v1 * v1 >= 2.0 * mu_km3_s2 / r0:
            return None
        a_exp = 1.0 / (2.0 / r0 - v1 * v1 / mu_km3_s2)
        ra = 2.0 * a_exp - r0
        e_exp = abs(ra - r0) / (ra + r0)
        last = points[-1]
        r = [_point_get(last, "x_km"), _point_get(last, "y_km"),
             _point_get(last, "z_km")]
        v = [_point_get(last, "vx_km_s"), _point_get(last, "vy_km_s"),
             _point_get(last, "vz_km_s")]
        if any(x is None for x in r + v):
            return None
        a_obs, e_obs = _elements_from_state(r, v, mu_km3_s2)
        if a_obs is None or e_obs is None:
            return None
        sma_err = abs(a_obs - a_exp) / a_exp
        ecc_err = abs(e_obs - e_exp)
        if sma_err <= sma_rel_tol and not (e_exp > ecc_abs_tol and ecc_err > ecc_abs_tol):
            return None
        return ("post-run sanity check: a %g km/s prograde burn from a %.1f km "
                "circular orbit should give semi-major axis ~%.1f km (e ~%.4f); "
                "the trajectory ends at sma ~%.1f km (e ~%.4f). "
                "The applied burn, its timing, or the sampled window may differ "
                "from the request." % (vv, r0, a_exp, e_exp, a_obs, e_obs))
    except Exception:
        return None

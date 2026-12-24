"""Astrodynamic Sanity and Physical Boundary Validator for OrbitLab[cite: 7].

Enforces orbital mechanics constraints:
- Atmospheric boundary and impact prevention (periapsis altitude >= 100 km)[cite: 7].
- Orbit eccentricity bounds (0 <= e < 1 for bound missions)[cite: 7].
- Cartesian state physical sanity (energy, angular momentum, derived periapsis)[cite: 7].
- Maneuver delta-V feasibility[cite: 7].
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Tuple  # noqa: UP035

from orbitlab_core.ast.models import (
    CartesianElements,
    EquinoctialElements,
    KeplerianElements,
    ModifiedKeplerianElements,
    OrbitLabExperiment,
)
from orbitlab_core.constants import (
    BODY_ALLOWS_DRAG,
    BODY_SOI_RADIUS_KM,
    CENTRAL_BODY_PROPERTIES,
    DEFAULT_POINT_MASSES_BY_BODY,
    POINT_MASS_ONLY_BODIES,
    MIN_OTHER_BODY_PERIAPSIS_ALTITUDE_KM,
    MIN_PERIAPSIS_ALTITUDE_KM,
    MIN_PERIAPSIS_ALTITUDE_KM_BY_BODY,
)


def trajectory_sanity_warnings(full_points, body_radius_km, central_body=""):
    """Post-run sanity notes for the results: escape/high-eccentricity runs.

    Returns warnings when the final eccentricity is >= 0.99 or the trajectory
    leaves the central body's reasonable region (max radius beyond ~20x the
    body radius). Normal runs produce no notes.
    """
    notes = []
    try:
        pts = list(full_points or [])
    except TypeError:
        return notes
    if not pts:
        return notes
    max_r = 0.0
    for p in pts:
        try:
            r = (float(getattr(p, "x_km", 0.0)) ** 2
                 + float(getattr(p, "y_km", 0.0)) ** 2
                 + float(getattr(p, "z_km", 0.0)) ** 2) ** 0.5
        except (TypeError, ValueError):
            continue
        if r == r and r > max_r:
            max_r = r
    try:
        final_e = float(getattr(pts[-1], "eccentricity", float("nan")))
    except (TypeError, ValueError):
        final_e = float("nan")
    if final_e == final_e and final_e >= 0.99:
        notes.append(
            "post-run sanity: final eccentricity is %.4f (>= 0.99); the orbit "
            "is highly elliptical or escaping, not a stable bound orbit." % final_e
        )
    try:
        body_r = float(body_radius_km)
    except (TypeError, ValueError):
        body_r = 0.0
    # A planet-relative heuristic in solar radii would flag even Mercury.
    # Keep the independent eccentricity/escape check for every central body.
    if central_body != "Sun" and body_r > 0 and max_r > 20.0 * body_r:
        notes.append(
            "post-run sanity: the trajectory reaches %.0f km from %s (body "
            "radius %.0f km), leaving the central body's reasonable region." % (
                max_r, central_body or "the central body", body_r)
        )
    return notes


def normalize_point_masses(
    central_body: str,
    point_masses: List[str] | None,
    user_specified: bool,
) -> Tuple[List[str], List[str]]:
    """Apply per-body point-mass defaults and drop the central body.

    - When the user did NOT specify perturbers (`user_specified` False),
      Earth/Moon/Mars runs get DEFAULT_POINT_MASSES_BY_BODY; other bodies
      keep the list they carry.
    - Explicit user-specified lists are kept as-is.
    - Either way the central body (by GMAT name: Luna for the Moon) is never
      listed as its own perturber; it is removed (deduped) and a note is
      returned for the run warnings / server log.
    """
    notes: List[str] = []
    masses = list(point_masses) if point_masses else []
    if not user_specified and central_body in DEFAULT_POINT_MASSES_BY_BODY:
        default = list(DEFAULT_POINT_MASSES_BY_BODY[central_body])
        if masses != default:
            notes.append(
                f"pointMasses default applied for central body '{central_body}': "
                f"{default} (user did not specify perturbers)."
            )
        masses = default
    try:
        gmat_body = CENTRAL_BODY_PROPERTIES[central_body][2]
    except KeyError:
        return masses, notes
    cleaned = list(dict.fromkeys(m for m in masses if m != gmat_body))
    if len(cleaned) != len(masses):
        notes.append(
            f"central body '{gmat_body}' removed from pointMasses "
            f"(a body cannot perturb itself)."
        )
    return cleaned, notes


@dataclass
class AstrodynamicProperties:
    """Calculated orbital characteristics for verification and reporting[cite: 7]."""
    semi_major_axis_km: float
    eccentricity: float
    periapsis_radius_km: float
    apoapsis_radius_km: float
    periapsis_altitude_km: float
    apoapsis_altitude_km: float
    orbital_period_secs: float
    specific_energy_km2_s2: float
    is_bound: bool


@dataclass
class ValidationResult:
    """Result of astrodynamic and physical validation[cite: 7]."""
    is_valid: bool
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    properties: Dict[str, Any] = field(default_factory=dict)


def get_body_constants(central_body: str) -> Tuple[float, float]:
    """Return (radius_km, mu_km3_s2) for the given central body[cite: 7]."""
    try:
        radius, mu, _, _ = CENTRAL_BODY_PROPERTIES[central_body]
    except KeyError as exc:
        raise ValueError(f"Unsupported central body: {central_body!r}") from exc
    return radius, mu


def compute_orbital_properties_from_keplerian(
    elements: KeplerianElements,
    radius_body_km: float,
    mu_km3_s2: float
) -> AstrodynamicProperties:
    """Compute physical orbital properties from Keplerian elements[cite: 7]."""
    a = elements.semiMajorAxisKm
    e = elements.eccentricity
    rp = a * (1.0 - e)
    ra = a * (1.0 + e)
    alt_p = rp - radius_body_km
    alt_a = ra - radius_body_km
    energy = -mu_km3_s2 / (2.0 * a) if a > 0 else 0.0
    period = 2.0 * math.pi * math.sqrt((a ** 3) / mu_km3_s2) if a > 0 else 0.0

    return AstrodynamicProperties(
        semi_major_axis_km=a,
        eccentricity=e,
        periapsis_radius_km=rp,
        apoapsis_radius_km=ra,
        periapsis_altitude_km=alt_p,
        apoapsis_altitude_km=alt_a,
        orbital_period_secs=period,
        specific_energy_km2_s2=energy,
        is_bound=(0.0 <= e < 1.0),
    )


def compute_orbital_properties_from_cartesian(
    elements: CartesianElements,
    radius_body_km: float,
    mu_km3_s2: float
) -> AstrodynamicProperties:
    """Compute physical orbital properties from Cartesian state vector[cite: 7]."""
    r_vec = (elements.xKm, elements.yKm, elements.zKm)
    v_vec = (elements.vxKmS, elements.vyKmS, elements.vzKmS)

    r = math.sqrt(r_vec[0]**2 + r_vec[1]**2 + r_vec[2]**2)
    if r == 0.0:
        raise ValueError("Cartesian position vector must have non-zero magnitude")
    v2 = v_vec[0]**2 + v_vec[1]**2 + v_vec[2]**2
    v = math.sqrt(v2)

    # Specific orbital energy epsilon = v^2/2 - mu/r
    energy = (v2 / 2.0) - (mu_km3_s2 / r)

    # Angular momentum vector h = r x v
    hx = r_vec[1] * v_vec[2] - r_vec[2] * v_vec[1]
    hy = r_vec[2] * v_vec[0] - r_vec[0] * v_vec[2]
    hz = r_vec[0] * v_vec[1] - r_vec[1] * v_vec[0]
    h2 = hx**2 + hy**2 + hz**2
    h = math.sqrt(h2)

    # Eccentricity vector e_vec = (v x h)/mu - r_vec/r
    # v x h:
    vh_x = v_vec[1] * hz - v_vec[2] * hy
    vh_y = v_vec[2] * hx - v_vec[0] * hz
    vh_z = v_vec[0] * hy - v_vec[1] * hx

    ex = (vh_x / mu_km3_s2) - (r_vec[0] / r)
    ey = (vh_y / mu_km3_s2) - (r_vec[1] / r)
    ez = (vh_z / mu_km3_s2) - (r_vec[2] / r)
    e = math.sqrt(ex**2 + ey**2 + ez**2)

    if abs(energy) > 1e-12:
        a = -mu_km3_s2 / (2.0 * energy)
    else:
        a = float("inf")

    p = h2 / mu_km3_s2

    if e < 1.0:
        rp = a * (1.0 - e)
        ra = a * (1.0 + e)
        period = 2.0 * math.pi * math.sqrt((a ** 3) / mu_km3_s2) if a > 0 else 0.0
        is_bound = True
    else:
        rp = p / (1.0 + e)
        ra = float("inf")
        period = float("inf")
        is_bound = False

    alt_p = rp - radius_body_km
    alt_a = ra - radius_body_km if is_bound else float("inf")

    return AstrodynamicProperties(
        semi_major_axis_km=a,
        eccentricity=e,
        periapsis_radius_km=rp,
        apoapsis_radius_km=ra,
        periapsis_altitude_km=alt_p,
        apoapsis_altitude_km=alt_a,
        orbital_period_secs=period,
        specific_energy_km2_s2=energy,
        is_bound=is_bound,
    )


# Max spherical-harmonic degree shippable per body, read from the POTFIELD
# headers of the .cof files in the GMAT install (data/gravity/...):
# EGM96 360, LP165P 165, Mars50c 50, MGNP180U 70. Bodies with no potential
# file are point-mass-only (cap 0). The schema caps degree at 20, so these
# caps document the real GMAT limits and only bite if the schema ever widens.
MAX_GRAVITY_DEGREE_BY_BODY = {
    "Earth": 360,
    "Moon": 165,
    "Mars": 50,
    "Venus": 70,
    "Mercury": 0,
    "Jupiter": 0,
    "Sun": 0,
    "Saturn": 0,
    "Uranus": 0,
    "Neptune": 0,
}


def validate_force_model_config(experiment) -> "tuple[list, list]":
    """Validator hooks for force-model options (P3).

    Returns (errors, warnings). Point-mass bodies keep the existing
    warn-and-ignore path; drag on airless bodies stays an error inline in
    validate(). New here: per-body degree caps from the shipped .cof files,
    and dragModel-with-drag-disabled consistency (warning, never silent).
    """
    errs, warns = [], []
    fm = getattr(experiment, "forceModel", None)
    if fm is None:
        return errs, warns
    cap = MAX_GRAVITY_DEGREE_BY_BODY.get(getattr(experiment, "centralBody", ""))
    # Point-mass-only bodies (cap 0) keep the existing warn-and-ignore path:
    # a stated degree is ignored by the compiler, never an error.
    if cap is not None and cap > 0 and fm.gravityDegree > cap:
        errs.append(
            f"Gravity degree {fm.gravityDegree} exceeds the {cap}x{cap} field "
            f"shipped for {experiment.centralBody} "
            f"(degree must be between 0 and {cap} for this body)."
        )
    if fm.dragModel is not None and not fm.atmosphericDrag.enabled:
        warns.append(
            f"Drag model {fm.dragModel} is specified but atmospheric drag is "
            "disabled, so no drag will be modeled. Enable drag to use it."
        )
    return errs, warns


def validate_events_config(experiment) -> list:
    """Validator hooks for the v1.1 code-owned events section."""
    errs = []
    events = getattr(experiment, "events", None) or []
    seen = set()
    for ev in events:
        if ev.id in seen:
            errs.append(f"Event id '{ev.id}' is used more than once.")
        seen.add(ev.id)
        if ev.type == "contact":
            stations = ev.stations or []
            if len(stations) > 5:
                errs.append(
                    f"Contact event '{ev.id}' lists {len(stations)} ground stations; "
                    "at most 5 are supported."
                )
    return errs


def validate_outputs_config(experiment) -> list:
    """Validator hooks for the v1.1 code-owned outputs section."""
    errs = []
    outputs = getattr(experiment, "outputs", None)
    if outputs is None:
        return errs
    if outputs.reportFields is not None:
        for field in outputs.reportFields:
            if not isinstance(field, str) or not re.match(r"^[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z][A-Za-z0-9_]*)*$", field):
                errs.append(
                    f"Report field {field!r} is not a valid GMAT parameter name "
                    "(letters, digits and underscores, dot-separated groups each "
                    "starting with a letter, e.g. ElapsedSecs or EarthMJ2000Eq.X)."
                )
    return errs


def validate_analysis_config(experiment) -> "tuple[list, list]":
    """Validator hooks for the v1.1 code-owned analysis section.

    Returns (errors, warnings). An unusual assumed Isp only warns: the value
    is always labeled as an assumption in the UI.
    """
    errs, warns = [], []
    analysis = getattr(experiment, "analysis", None)
    if analysis is None:
        return errs, warns
    isp = analysis.assumeIspSecs
    if isp is not None and (isp < 50.0 or isp > 5000.0):
        warns.append(
            f"Assumed Isp {isp:g} s is outside the usual chemical/electric range "
            "(50-5000 s); it will be labeled as an assumption."
        )
    return errs, warns


def validate_frame_state_epoch(experiment) -> "tuple[list, list]":
    """Validator hooks for frames, state types and time scales (P4).

    Returns (errors, warnings) with plain-language messages. Rules:
    - EarthFixed is a rotating frame: only Cartesian states may be set in it
      (GMAT documents Cartesian for EarthFixed; Keplerian-family elements are
      osculating in inertial frames).
    - Keplerian-family states need a body-centered inertial frame (all
      MJ2000Eq/Ec frames); Cartesian works in any frame.
    - ModJulian epoch values must be day numbers; Gregorian values must look
      like 'DD Mon YYYY HH:MM:SS.mmm'.
    """
    errs, warns = [], []
    orbit = getattr(experiment, "initialOrbit", None)
    frame = getattr(orbit, "coordinateSystem", None) if orbit is not None else None
    otype = getattr(orbit, "type", None) if orbit is not None else None
    if frame == "EarthFixed" and otype in ("Keplerian", "ModifiedKeplerian", "Equinoctial"):
        errs.append(
            f"Orbit type '{otype}' cannot be used with the EarthFixed frame: "
            "use a Cartesian state in EarthFixed, or an inertial frame "
            "(EarthMJ2000Eq, EarthMJ2000Ec) for element sets."
        )
    epoch = getattr(experiment, "epoch", None)
    if epoch is not None:
        fmt = getattr(epoch, "format", "UTCGregorian")
        val = str(getattr(epoch, "value", ""))
        if "ModJulian" in fmt:
            try:
                mjd = float(val)
            except (TypeError, ValueError):
                errs.append(
                    f"Epoch value {val!r} is not a valid Modified Julian day number "
                    f"for format {fmt} (example: '21545')."
                )
            else:
                # Real GMAT limit, read back from a live run: ModJulian Time
                # must satisfy 6116.00 <= MJD <= 58127.5.
                if not 6116.0 <= mjd <= 58127.5:
                    errs.append(
                        f"Epoch Modified Julian day {mjd:g} is outside the range "
                        f"GMAT accepts (6116 to 58127.5). Use a date this range "
                        f"covers, for example '21545'."
                    )
        else:
            if not re.match(
                    r"^\d{1,2} (Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) \d{4} "
                    r"\d{2}:\d{2}:\d{2}(\.\d+)?$", val):
                errs.append(
                    f"Epoch value {val!r} does not look like a Gregorian epoch "
                    f"for format {fmt} (example: '01 Jan 2026 12:00:00.000')."
                )
    return errs, warns


class AstrodynamicValidator:
    """Validates OrbitLabExperiment AST against physical boundaries[cite: 7]."""

    @classmethod
    def validate(cls, experiment: OrbitLabExperiment) -> ValidationResult:
        errors: List[str] = []
        warnings: List[str] = []
        props_dict: Dict[str, Any] = {}

        radius_body, mu_body = get_body_constants(experiment.centralBody)

        min_allowed_alt = MIN_PERIAPSIS_ALTITUDE_KM_BY_BODY[experiment.centralBody]
        min_allowed_radius = radius_body + min_allowed_alt

        if (
            not BODY_ALLOWS_DRAG[experiment.centralBody]
            and experiment.forceModel.atmosphericDrag.enabled
        ):
            errors.append(
                f"Atmospheric drag is not supported for central body '{experiment.centralBody}'."
            )
        if (
            experiment.centralBody in POINT_MASS_ONLY_BODIES
            and (experiment.forceModel.gravityDegree > 0
                 or experiment.forceModel.gravityOrder > 0)
        ):
            warnings.append(
                f"Central body '{experiment.centralBody}' is modelled as a point "
                f"mass, so the specified gravity field degree/order "
                f"({experiment.forceModel.gravityDegree}/{experiment.forceModel.gravityOrder}) "
                "is ignored."
            )
        # 1. Orbit state check
        orbit = experiment.initialOrbit
        props: AstrodynamicProperties

        if orbit.type == "Keplerian":
            if not isinstance(orbit.elements, KeplerianElements):
                errors.append(
                    f"Expected KeplerianElements for orbit type 'Keplerian', "
                    f"got {type(orbit.elements)}"
                )
                return ValidationResult(
                    is_valid=False,
                    errors=errors,
                    warnings=warnings,
                    properties=props_dict,
                )

            # For a Keplerian state, the supplied semi-major axis and
            # eccentricity are already the authoritative orbital elements.
            a = orbit.elements.semiMajorAxisKm
            e = orbit.elements.eccentricity

            # Basic physical sanity checks.
            if a <= 0:
                errors.append(f"Semi-major axis must be positive, got {a:.6f} km.")
                return ValidationResult(
                    is_valid=False,
                    errors=errors,
                    warnings=warnings,
                    properties=props_dict,
                )

            if e < 0.0 or e >= 1.0:
                errors.append(
                    f"Keplerian eccentricity must satisfy 0 <= e < 1 "
                    f"for a bound elliptical orbit, got {e:.6f}."
                )
                return ValidationResult(
                    is_valid=False,
                    errors=errors,
                    warnings=warnings,
                    properties=props_dict,
                )

            # Classical Keplerian relationships.
            rp = a * (1.0 - e)
            ra = a * (1.0 + e)
            orbital_period = 2.0 * math.pi * math.sqrt((a ** 3) / mu_body)
            specific_energy = -mu_body / (2.0 * a)
            periapsis_altitude = rp - radius_body
            apoapsis_altitude = ra - radius_body

            props = AstrodynamicProperties(
                semi_major_axis_km=a,
                eccentricity=e,
                periapsis_radius_km=rp,
                apoapsis_radius_km=ra,
                periapsis_altitude_km=periapsis_altitude,
                apoapsis_altitude_km=apoapsis_altitude,
                orbital_period_secs=orbital_period,
                specific_energy_km2_s2=specific_energy,
                is_bound=True,
            )

        elif orbit.type == "Cartesian":
            if not isinstance(orbit.elements, CartesianElements):
                errors.append(
                    f"Expected CartesianElements for orbit type 'Cartesian', "
                    f"got {type(orbit.elements)}"
                )
                return ValidationResult(
                    is_valid=False,
                    errors=errors,
                    warnings=warnings,
                    properties=props_dict,
                )

            if not any((orbit.elements.xKm, orbit.elements.yKm, orbit.elements.zKm)):
                errors.append("Cartesian position vector must have non-zero magnitude.")
                return ValidationResult(
                    is_valid=False,
                    errors=errors,
                    warnings=warnings,
                    properties=props_dict,
                )

            props = compute_orbital_properties_from_cartesian(
                orbit.elements,
                radius_body,
                mu_body,
            )
            frame = getattr(orbit, "coordinateSystem", None)
            if frame == "EarthFixed" and experiment.centralBody == "Earth":
                # Rotating-frame states: re-express in ECI at the epoch for
                # the physical sanity checks (energy, periapsis). The GMAT
                # script still gets the EarthFixed state. Unparseable epochs
                # keep the direct computation (existing behaviour).
                try:
                    from orbitlab_core.frames import ecef_to_eci, epoch_to_jd
                    _jd = epoch_to_jd(
                        getattr(experiment.epoch, "format", "UTCGregorian")
                        if getattr(experiment, "epoch", None) is not None
                        else "UTCGregorian",
                        getattr(experiment.epoch, "value", "")
                        if getattr(experiment, "epoch", None) is not None
                        else "",
                    )
                    if _jd is not None:
                        _r, _v = ecef_to_eci(
                            (orbit.elements.xKm, orbit.elements.yKm,
                             orbit.elements.zKm),
                            (orbit.elements.vxKmS, orbit.elements.vyKmS,
                             orbit.elements.vzKmS),
                            _jd,
                        )
                        props = compute_orbital_properties_from_cartesian(
                            CartesianElements(
                                xKm=_r[0], yKm=_r[1], zKm=_r[2],
                                vxKmS=_v[0], vyKmS=_v[1], vzKmS=_v[2],
                            ),
                            radius_body,
                            mu_body,
                        )
                        warnings.append(
                            "EarthFixed Cartesian state checked in the "
                            "inertial frame at the epoch."
                        )
                except Exception:
                    pass

        elif orbit.type == "ModifiedKeplerian":
            if not isinstance(orbit.elements, ModifiedKeplerianElements):
                errors.append(
                    f"Expected ModifiedKeplerianElements for orbit type 'ModifiedKeplerian', "
                    f"got {type(orbit.elements)}"
                )
                return ValidationResult(
                    is_valid=False,
                    errors=errors,
                    warnings=warnings,
                    properties=props_dict,
                )
            el = orbit.elements
            if el.radiusPeriapsisKm > el.radiusApoapsisKm:
                errors.append(
                    f"ModifiedKeplerian radii must satisfy periapsis <= apoapsis, got "
                    f"periapsis {el.radiusPeriapsisKm:.6f} km and apoapsis {el.radiusApoapsisKm:.6f} km."
                )
                return ValidationResult(
                    is_valid=False,
                    errors=errors,
                    warnings=warnings,
                    properties=props_dict,
                )
            a = (el.radiusPeriapsisKm + el.radiusApoapsisKm) / 2.0
            e = ((el.radiusApoapsisKm - el.radiusPeriapsisKm)
                 / (el.radiusApoapsisKm + el.radiusPeriapsisKm))
            props = compute_orbital_properties_from_keplerian(
                KeplerianElements(
                    semiMajorAxisKm=a,
                    eccentricity=e,
                    inclinationDeg=el.inclinationDeg,
                    raanDeg=el.raanDeg,
                    argumentOfPeriapsisDeg=el.argumentOfPeriapsisDeg,
                    trueAnomalyDeg=el.trueAnomalyDeg,
                ),
                radius_body,
                mu_body,
            )

        elif orbit.type == "Equinoctial":
            if not isinstance(orbit.elements, EquinoctialElements):
                errors.append(
                    f"Expected EquinoctialElements for orbit type 'Equinoctial', "
                    f"got {type(orbit.elements)}"
                )
                return ValidationResult(
                    is_valid=False,
                    errors=errors,
                    warnings=warnings,
                    properties=props_dict,
                )
            el = orbit.elements
            e = math.sqrt(el.equinoctialH ** 2 + el.equinoctialK ** 2)
            if e >= 0.99:
                errors.append(
                    f"Equinoctial eccentricity magnitude sqrt(h^2+k^2) = {e:.6f} "
                    "must satisfy 0 <= e < 0.99 for a bound elliptical orbit."
                )
                return ValidationResult(
                    is_valid=False,
                    errors=errors,
                    warnings=warnings,
                    properties=props_dict,
                )
            props = compute_orbital_properties_from_keplerian(
                KeplerianElements(
                    semiMajorAxisKm=el.semiMajorAxisKm,
                    eccentricity=e,
                    inclinationDeg=0.0,
                    raanDeg=0.0,
                    argumentOfPeriapsisDeg=0.0,
                    trueAnomalyDeg=0.0,
                ),
                radius_body,
                mu_body,
            )

        else:
            errors.append(f"Unknown initial orbit type: '{orbit.type}'")
            return ValidationResult(
                is_valid=False,
                errors=errors,
                warnings=warnings,
                properties=props_dict,
            )

        # Store calculated properties
        props_dict = {
            "semiMajorAxisKm": props.semi_major_axis_km,
            "eccentricity": props.eccentricity,
            "periapsisRadiusKm": props.periapsis_radius_km,
            "apoapsisRadiusKm": props.apoapsis_radius_km,
            "periapsisAltitudeKm": props.periapsis_altitude_km,
            "apoapsisAltitudeKm": props.apoapsis_altitude_km,
            "orbitalPeriodSecs": props.orbital_period_secs,
            "specificEnergyKm2S2": props.specific_energy_km2_s2,
            "isBound": props.is_bound,
        }

        # 2. Check periapsis altitude
        if props.periapsis_altitude_km <= 0:
            errors.append(
                f"Orbit intersects the reference body: periapsis is "
                f"{props.periapsis_altitude_km:.2f} km above the reference surface. "
                "Use the separate educational boundary-coast workflow."
            )
        elif props.periapsis_altitude_km < min_allowed_alt:
            if props.is_bound and not experiment.maneuvers:
                # This is a non-flight educational coast. Do not silently move
                # the student's orbit or claim that atmosphere/survival is valid.
                warnings.append(
                    f"Experimental low-altitude coast: periapsis "
                    f"{props.periapsis_altitude_km:.2f} km is below the normal "
                    f"{min_allowed_alt:.1f} km modelling threshold for "
                    f"{experiment.centralBody}. GMAT results describe only the "
                    "selected force model, not realistic orbital survival, "
                    "heating, entry or impact."
                )
                if not experiment.forceModel.atmosphericDrag.enabled:
                    warnings.append(
                        "Atmospheric drag is disabled in this low-altitude experiment; "
                        "the plotted orbit and eclipse intervals are idealised."
                    )
            else:
                errors.append(
                    f"Trajectory violates safe periapsis threshold: "
                    f"periapsis altitude is {props.periapsis_altitude_km:.2f} km "
                    f"below {min_allowed_alt:.1f} km for {experiment.centralBody}."
                )

        # 3. Check sphere-of-influence containment (excluding the Sun, the
        # heliocentric reference body, which has no enclosing parent).
        soi_km = BODY_SOI_RADIUS_KM.get(experiment.centralBody)
        if soi_km:
            if props.apoapsis_radius_km > soi_km:
                errors.append(
                    f"Orbit escapes the sphere of influence of central body "
                    f"'{experiment.centralBody}': apoapsis radius is "
                    f"{props.apoapsis_radius_km:.2f} km, exceeding the SOI radius "
                    f"of {soi_km:.2f} km. An orbit beyond the body's sphere of "
                    f"influence is dominated by the parent body and is not modelled."
                )

        # 4. Check bound orbit condition
        if not props.is_bound:
            warnings.append(
                f"Orbit has eccentricity e = {props.eccentricity:.4f} >= 1.0 "
                f"(unbound hyperbolic/parabolic trajectory)."
            )

        # 5. Check maneuvers
        for m in experiment.maneuvers:
            if m.type == "ImpulsiveBurn" and m.burnVector:
                dv_vec = m.burnVector.deltaVVectorKmS
                dv_mag = math.sqrt(sum(v ** 2 for v in dv_vec))
                props_dict[f"maneuver_{m.id}_deltaV_km_s"] = dv_mag

                if dv_mag > 10.0:
                    errors.append(
                        f"That burn is {dv_mag:g} km/s, which is unusually large. "
                        f"Did you mean m/s?"
                    )

                if dv_mag == 0.0:
                    warnings.append(f"Maneuver '{m.id}' has zero Delta-V.")

            elif m.type == "TargetedHohmannTransfer" and m.targetObjectives:
                tgt_r = m.targetObjectives.targetOrbitRadiusKm
                if tgt_r is not None and props.is_bound:
                    current_radius = (
                        props.periapsis_radius_km
                        if m.trigger.condition == "AtPeriapsis"
                        else props.apoapsis_radius_km
                    )
                    target_eccentricity = (
                        m.targetObjectives.targetEccentricity
                        if m.targetObjectives.targetEccentricity is not None
                        else 0.0
                    )
                    transfer_apsis = (
                        "Apoapsis"
                        if tgt_r > current_radius
                        else "Periapsis"
                    )
                    target_periapsis = (
                        tgt_r
                        if transfer_apsis == "Periapsis"
                        else tgt_r * (1.0 - target_eccentricity) / (1.0 + target_eccentricity)
                    )
                    if target_periapsis < min_allowed_radius:
                        errors.append(
                            f"TargetedHohmannTransfer '{m.id}' specifies a target periapsis "
                            f"radius {target_periapsis:.2f} km below safe radius {min_allowed_radius:.2f} km."
                        )
                elif tgt_r is not None:
                    errors.append(
                        f"TargetedHohmannTransfer '{m.id}' requires a bound initial orbit."
                    )


        # 6. Check v1.1 code-owned sections (events, outputs, analysis)
        errors.extend(validate_events_config(experiment))
        errors.extend(validate_outputs_config(experiment))
        _ana_errs, _ana_warns = validate_analysis_config(experiment)
        errors.extend(_ana_errs)
        warnings.extend(_ana_warns)
        # 6b. Check force-model options (P3): per-body degree caps and
        # drag-model/disabled consistency.
        _fm_errs, _fm_warns = validate_force_model_config(experiment)
        errors.extend(_fm_errs)
        warnings.extend(_fm_warns)
        # 6c. Check frames, state types and time scales (P4).
        _fr_errs, _fr_warns = validate_frame_state_epoch(experiment)
        errors.extend(_fr_errs)
        warnings.extend(_fr_warns)

        # 7. Check propagation duration
        stop = experiment.propagation.stopCondition
        step = experiment.propagation.stepSizeSecs
        duration_secs = 0.0

        if stop.type == "ElapsedDays":
            duration_secs = stop.value * 86400.0
        elif stop.type == "ElapsedHours":
            duration_secs = stop.value * 3600.0
        elif stop.type == "ElapsedSeconds":
            duration_secs = stop.value
        elif stop.type == "OrbitPeriods" and props.orbital_period_secs > 0:
            duration_secs = stop.value * props.orbital_period_secs

        if duration_secs > 0 and step > duration_secs:
            warnings.append(
                f"Propagation step size ({step:.1f}s) is greater than total mission duration ({duration_secs:.1f}s)."
            )

        is_valid = len(errors) == 0

        return ValidationResult(
            is_valid=is_valid,
            errors=errors,
            warnings=warnings,
            properties=props_dict,
        )
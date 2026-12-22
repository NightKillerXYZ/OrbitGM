"""Deterministic GMAT Script Compiler for OrbitLab.

Translates high-level OrbitLabExperiment AST into fully validated,
parameterized, deterministic NASA GMAT scripts.

Architectural Rule:
The AI never generates raw GMAT script code directly. The generator utilizes
deterministic templates and parameterized procedural builders.
Strict forward-slash path normalization is enforced on all output paths.
"""

from __future__ import annotations

import logging
import math
from pathlib import Path
from typing import List, Optional

from orbitlab_core.ast.models import (
    CartesianElements,
    KeplerianElements,
    OrbitLabExperiment,
)
from orbitlab_core.compiler.templates import (
    compute_hohmann_delta_v,
    compute_keplerian_period_seconds,
    normalize_gmat_path,
)
from orbitlab_core.ast.validation import (
    compute_orbital_properties_from_cartesian,
    get_body_constants,
    normalize_point_masses,
)
from orbitlab_core.constants import (
    BODY_POTENTIAL_FILES,
    CENTRAL_BODY_PROPERTIES,
    POINT_MASS_ONLY_BODIES,
)


_GREGORIAN_MONTHS = {"Jan": 1, "Feb": 2, "Mar": 3, "Apr": 4, "May": 5,
                      "Jun": 6, "Jul": 7, "Aug": 8, "Sep": 9, "Oct": 10,
                      "Nov": 11, "Dec": 12}
_GREGORIAN_MONTHS_INV = {v: k for k, v in _GREGORIAN_MONTHS.items()}


def event_report_filename(kind: str, event_id: str) -> str:
    """Sandbox-relative locator report filename for an event (backend + runner)."""
    safe = "".join(c if (c.isalnum() or c == "_") else "_" for c in event_id)[:30] or "E"
    if kind == "eclipse":
        return f"OrbitLab_Eclipse_{safe}.txt"
    return f"OrbitLab_Contact_{safe}.txt"


_EPHEMERIS_FORMATS = {
    "CCSDS-OEM": ("CCSDS-OEM", "OrbitLab_Ephemeris.oem"),
    "STK": ("STK-TimePosVel", "OrbitLab_Ephemeris.e"),
    "SPK": ("SPK", "OrbitLab_Ephemeris.bsp"),
}
CUSTOM_REPORT_FILENAME = "OrbitLab_CustomReport.txt"


def ephemeris_filename(ephemeris_format: str) -> str:
    """Sandbox-relative ephemeris filename for an outputs format."""
    return _EPHEMERIS_FORMATS.get(ephemeris_format, _EPHEMERIS_FORMATS["CCSDS-OEM"])[1]


def ephemeris_file_format(ephemeris_format: str) -> str:
    """GMAT EphemerisFile FileFormat value for an outputs format."""
    return _EPHEMERIS_FORMATS.get(ephemeris_format, _EPHEMERIS_FORMATS["CCSDS-OEM"])[0]


def epoch_add_days(epoch_format: str, epoch_value: str, days: float) -> str:
    """Add elapsed days to an epoch value in its own format.

    Gregorian flavors use exact calendar arithmetic; ModJulian flavors add
    day numbers. Mirrors GMAT's epoch handling to day precision.
    """
    import datetime as _dt
    if "ModJulian" in epoch_format:
        return "%.6f" % (float(epoch_value) + days)
    m = __import__("re").match(
        r"(\d{1,2}) (Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) "
        r"(\d{4}) (\d{2}):(\d{2}):(\d{2}(?:\.\d+)?)$", epoch_value.strip())
    if not m:
        raise ValueError(f"Cannot add days to epoch value {epoch_value!r}")
    day, mon, year, hh, mm, ss = m.groups()
    sec = float(ss)
    base = _dt.datetime(int(year), _GREGORIAN_MONTHS[mon], int(day),
                        int(hh), int(mm), int(sec),
                        int(round((sec - int(sec)) * 1_000_000)))
    out = base + _dt.timedelta(days=days)
    ms = int(round(out.microsecond / 1000.0))
    if ms >= 1000:
        out = out + _dt.timedelta(seconds=1)
        ms = 0
    return "%02d %s %04d %02d:%02d:%02d.%03d" % (
        out.day, _GREGORIAN_MONTHS_INV[out.month], out.year,
        out.hour, out.minute, out.second, ms)


def stop_duration_days(experiment) -> float:
    """Propagation stop span in days (for locator FinalEpoch)."""
    stop = experiment.propagation.stopCondition
    if stop.type == "ElapsedSeconds":
        return stop.value / 86400.0
    if stop.type == "ElapsedHours":
        return stop.value / 24.0
    if stop.type == "ElapsedDays":
        return stop.value
    # OrbitPeriods: derive the osculating period from the initial state.
    _radius, mu = get_body_constants(experiment.centralBody)
    orbit = experiment.initialOrbit
    a = None
    if orbit.type == "Keplerian":
        a = orbit.elements.semiMajorAxisKm
    elif orbit.type == "ModifiedKeplerian":
        a = (orbit.elements.radiusPeriapsisKm + orbit.elements.radiusApoapsisKm) / 2.0
    elif orbit.type == "Equinoctial":
        a = orbit.elements.semiMajorAxisKm
    elif orbit.type == "Cartesian":
        el = orbit.elements
        r = math.sqrt(el.xKm ** 2 + el.yKm ** 2 + el.zKm ** 2)
        v2 = el.vxKmS ** 2 + el.vyKmS ** 2 + el.vzKmS ** 2
        energy = v2 / 2.0 - mu / r
        if energy < 0:
            a = -mu / (2.0 * energy)
    if a is None or a <= 0:
        return 0.0
    period_days = 2.0 * math.pi * math.sqrt(a ** 3 / mu) / 86400.0
    if stop.type == "OrbitPeriods":
        return stop.value * period_days
    return 0.0


class GmatScriptCompiler:
    """Compiles OrbitLabExperiment AST instances into sanitized, deterministic GMAT scripts."""

    def __init__(self, default_report_filename: str = "telemetry.txt"):
        self.default_report_filename = default_report_filename
        self._logger = logging.getLogger("orbitlab.compiler")

    def compile_to_string(
        self,
        experiment: OrbitLabExperiment,
        telemetry_filepath: Optional[str] = None
    ) -> str:
        """Compile an OrbitLabExperiment AST into a GMAT script string.

        Args:
            experiment: The validated OrbitLabExperiment instance.
            telemetry_filepath: Optional custom path for the generated ReportFile telemetry.
                                If None, defaults to self.default_report_filename.

        Returns:
            A string containing the valid, formatted GMAT script.
        """
        report_path = telemetry_filepath if telemetry_filepath else self.default_report_filename
        norm_report_path = normalize_gmat_path(report_path)

        lines: List[str] = []

        # 1. Header
        lines.append("%" + "=" * 78)
        lines.append(f"% OrbitLab Automated GMAT Script")
        lines.append(f"% Experiment: {experiment.experimentName}")
        if experiment.description:
            lines.append(f"% Description: {experiment.description}")
        lines.append("%" + "=" * 78)
        lines.append("")

        sc_name = experiment.spacecraft.name
        central_body = experiment.centralBody
        body_radius_km, body_mu_km3_s2 = get_body_constants(central_body)
        gmat_body, _ = CENTRAL_BODY_PROPERTIES[central_body][2:]
        coordinate_system = experiment.initialOrbit.coordinateSystem

        # 2. Spacecraft Definition
        lines.append("%" + "-" * 40)
        lines.append("%---------- Spacecraft Configuration")
        lines.append("%" + "-" * 40)
        if central_body != "Earth":
            lines.append(f"Create CoordinateSystem {coordinate_system};")
            lines.append(f"{coordinate_system}.Origin = {gmat_body};")
            lines.append(f"{coordinate_system}.Axes = MJ2000Eq;")
            lines.append("")

        lines.append(f"Create Spacecraft {sc_name};")
        lines.append("")

        lines.append(f"{sc_name}.DateFormat = {experiment.epoch.format};")
        lines.append(f"{sc_name}.Epoch = '{experiment.epoch.value}';")
        lines.append(f"{sc_name}.CoordinateSystem = {coordinate_system};")

        orbit = experiment.initialOrbit
        if orbit.type == "Keplerian":
            elems: KeplerianElements = orbit.elements  # type: ignore
            lines.append(f"{sc_name}.DisplayStateType = Keplerian;")
            lines.append(f"{sc_name}.SMA = {elems.semiMajorAxisKm:.6f};")
            lines.append(f"{sc_name}.ECC = {elems.eccentricity:.6f};")
            lines.append(f"{sc_name}.INC = {elems.inclinationDeg:.6f};")
            lines.append(f"{sc_name}.RAAN = {elems.raanDeg:.6f};")
            lines.append(f"{sc_name}.AOP = {elems.argumentOfPeriapsisDeg:.6f};")
            lines.append(f"{sc_name}.TA = {elems.trueAnomalyDeg:.6f};")
        elif orbit.type == "ModifiedKeplerian":
            elems = orbit.elements  # type: ignore
            lines.append(f"{sc_name}.DisplayStateType = ModifiedKeplerian;")
            lines.append(f"{sc_name}.RadPer = {elems.radiusPeriapsisKm:.6f};")
            lines.append(f"{sc_name}.RadApo = {elems.radiusApoapsisKm:.6f};")
            lines.append(f"{sc_name}.INC = {elems.inclinationDeg:.6f};")
            lines.append(f"{sc_name}.RAAN = {elems.raanDeg:.6f};")
            lines.append(f"{sc_name}.AOP = {elems.argumentOfPeriapsisDeg:.6f};")
            lines.append(f"{sc_name}.TA = {elems.trueAnomalyDeg:.6f};")
        elif orbit.type == "Equinoctial":
            elems = orbit.elements  # type: ignore
            lines.append(f"{sc_name}.DisplayStateType = Equinoctial;")
            lines.append(f"{sc_name}.SMA = {elems.semiMajorAxisKm:.6f};")
            lines.append(f"{sc_name}.EquinoctialH = {elems.equinoctialH:.9f};")
            lines.append(f"{sc_name}.EquinoctialK = {elems.equinoctialK:.9f};")
            lines.append(f"{sc_name}.EquinoctialP = {elems.equinoctialP:.9f};")
            lines.append(f"{sc_name}.EquinoctialQ = {elems.equinoctialQ:.9f};")
            lines.append(f"{sc_name}.MLONG = {elems.meanLongitudeDeg:.6f};")
        elif orbit.type == "Cartesian":
            c_elems: CartesianElements = orbit.elements  # type: ignore
            lines.append(f"{sc_name}.DisplayStateType = Cartesian;")
            lines.append(f"{sc_name}.X = {c_elems.xKm:.6f};")
            lines.append(f"{sc_name}.Y = {c_elems.yKm:.6f};")
            lines.append(f"{sc_name}.Z = {c_elems.zKm:.6f};")
            lines.append(f"{sc_name}.VX = {c_elems.vxKmS:.8f};")
            lines.append(f"{sc_name}.VY = {c_elems.vyKmS:.8f};")
            lines.append(f"{sc_name}.VZ = {c_elems.vzKmS:.8f};")

        # Mass and aerodynamic properties
        sc = experiment.spacecraft
        lines.append(f"{sc_name}.DryMass = {sc.dryMassKg:.2f};")
        lines.append(f"{sc_name}.Cd = {sc.coefficientOfDrag:.4f};")
        lines.append(f"{sc_name}.DragArea = {sc.dragAreaM2:.4f};")
        lines.append(f"{sc_name}.Cr = {sc.coefficientOfReflectivity:.4f};")
        lines.append(f"{sc_name}.SRPArea = {sc.srpAreaM2:.4f};")
        lines.append("")

        # 3. Force Model Configuration
        fm_name = "OrbitLabForceModel"
        fm = experiment.forceModel
        lines.append("%" + "-" * 40)
        lines.append("%---------- Force Model Configuration")
        lines.append("%" + "-" * 40)
        lines.append(f"Create ForceModel {fm_name};")
        lines.append("")
        lines.append(f"{fm_name}.CentralBody = {gmat_body};")
        # Normalize at compile time too: the central body is never its own
        # perturber. The pipeline already applies per-body defaults at
        # normalize time; here explicit lists are kept and only the central
        # body is stripped (logged, not silent).
        point_masses, _pm_notes = normalize_point_masses(
            central_body, list(fm.pointMasses), user_specified=True
        )
        for _note in _pm_notes:
            self._logger.info("compile %s: %s", experiment.experimentName, _note)

        if central_body in POINT_MASS_ONLY_BODIES:
            # Point-mass-only central body (Sun/Mercury/Jupiter): GMAT ships no
            # harmonic potential file for these, so they can only be modelled as
            # a point mass. Emit PrimaryBodies={} (no harmonic primary), add the
            # central body to PointMasses, and emit no GravityField.Degree/Order.
            primary_masses = [gmat_body] + point_masses
            lines.append(f"{fm_name}.PrimaryBodies = {{}};")
            pm_str = ", ".join(dict.fromkeys(primary_masses))
            lines.append(f"{fm_name}.PointMasses = {{{pm_str}}};")
        else:
            lines.append(f"{fm_name}.PrimaryBodies = {{{gmat_body}}};")
            # Optional GMAT gravity-field potential-file name comes from
            # bodies.json (BODY_POTENTIAL_FILES), so per-body gravity files
            # (Mars50c.cof, LP165P.cof, MGNP180U.cof, ...) are never hardcoded
            # by body name in the generator.
            potential_file = BODY_POTENTIAL_FILES[central_body]
            if potential_file:
                lines.append(f"{fm_name}.GravityField.{gmat_body}.PotentialFile = {potential_file};")
            lines.append(f"{fm_name}.GravityField.{gmat_body}.Degree = {fm.gravityDegree};")
            lines.append(f"{fm_name}.GravityField.{gmat_body}.Order = {fm.gravityOrder};")

            if point_masses:
                pm_str = ", ".join(point_masses)
                lines.append(f"{fm_name}.PointMasses = {{{pm_str}}};")

        if fm.atmosphericDrag.enabled:
            # Explicit v1.1 dragModel wins over the legacy model field.
            drag_value = fm.dragModel or fm.atmosphericDrag.model
            lines.append(f"{fm_name}.Drag.AtmosphereModel = {drag_value};")

        srp_val = "On" if fm.solarRadiationPressure else "Off"
        lines.append(f"{fm_name}.SRP = {srp_val};")
        lines.append("")

        # 4. Propagator Configuration
        prop_name = "OrbitLabPropagator"
        prop = experiment.propagation
        lines.append("%" + "-" * 40)
        lines.append("%---------- Propagator Configuration")
        lines.append("%" + "-" * 40)
        lines.append(f"Create Propagator {prop_name};")
        lines.append(f"{prop_name}.FM = {fm_name};")
        # GMAT requires Type before InitialStepSize
        lines.append(f"{prop_name}.Type = {prop.integrator};")
        lines.append(f"{prop_name}.InitialStepSize = {prop.stepSizeSecs:.2f};")
        lines.append("")

        # 5. Event locators (v1.1 code-owned sections): ground stations,
        # EclipseLocator and ContactLocator resources. All names are
        # identifier-safe by schema; report filenames match
        # event_report_filename() so the runner can collect them.
        events = experiment.events or []
        if events:
            lines.append("%" + "-" * 40)
            lines.append("%---------- Event Locators")
            lines.append("%" + "-" * 40)
            duration_days = stop_duration_days(experiment)
            for ev in events:
                if ev.type == "contact":
                    for st in ev.stations or []:
                        gs_name = st.name
                        east_lon = st.longitudeDeg % 360.0
                        lines.append(f"Create GroundStation {gs_name};")
                        lines.append(f"{gs_name}.CentralBody = {gmat_body};")
                        lines.append(f"{gs_name}.HorizonReference = Ellipsoid;")
                        lines.append(f"{gs_name}.StateType = Spherical;")
                        lines.append(f"{gs_name}.Location1 = {st.latitudeDeg:.6f};")
                        lines.append(f"{gs_name}.Location2 = {east_lon:.6f};")
                        lines.append(f"{gs_name}.Location3 = {st.altitudeKm:.6f};")
                        lines.append(f"{gs_name}.Id = '{st.name}';")
                        lines.append(f"{gs_name}.MinimumElevationAngle = {st.minElevationDeg:.2f};")
                        lines.append("")
            for ev in events:
                if ev.type == "eclipse":
                    loc_name = f"EL_{ev.id}"
                    occulters = ", ".join(
                        "Luna" if b == "Moon" else b for b in (ev.occultingBodies or ["Earth"]))
                    lines.append(f"Create EclipseLocator {loc_name};")
                    lines.append(f"{loc_name}.Spacecraft = {sc_name};")
                    lines.append(f"{loc_name}.Filename = '{event_report_filename('eclipse', ev.id)}';")
                    lines.append(f"{loc_name}.OccultingBodies = {{{occulters}}};")
                    lines.append(f"{loc_name}.InputEpochFormat = '{experiment.epoch.format}';")
                    lines.append(f"{loc_name}.InitialEpoch = '{experiment.epoch.value}';")
                    lines.append(f"{loc_name}.StepSize = {prop.stepSizeSecs:.2f};")
                    lines.append(f"{loc_name}.FinalEpoch = '{epoch_add_days(experiment.epoch.format, experiment.epoch.value, duration_days)}';")
                    lines.append(f"{loc_name}.UseLightTimeDelay = true;")
                    lines.append(f"{loc_name}.UseStellarAberration = true;")
                    lines.append(f"{loc_name}.WriteReport = true;")
                    lines.append(f"{loc_name}.RunMode = Automatic;")
                    lines.append(f"{loc_name}.UseEntireInterval = true;")
                    lines.append(f"{loc_name}.EclipseTypes = {{'Umbra', 'Penumbra', 'Antumbra'}};")
                    lines.append("")
                elif ev.type == "contact":
                    loc_name = f"CL_{ev.id}"
                    observers = ", ".join(st.name for st in (ev.stations or []))
                    lines.append(f"Create ContactLocator {loc_name};")
                    lines.append(f"{loc_name}.Target = {sc_name};")
                    lines.append(f"{loc_name}.Observers = {{{observers}}};")
                    lines.append(f"{loc_name}.Filename = '{event_report_filename('contact', ev.id)}';")
                    lines.append("")
        # 5b. Outputs (v1.1 code-owned sections): ephemeris export and a
        # custom report file. Filenames match the shared helpers so the
        # runner and the export endpoint can collect them.
        outputs = experiment.outputs
        if outputs is not None and outputs.ephemerisFormat:
            eph_name = "OrbitLabEphemeris"
            lines.append("%" + "-" * 40)
            lines.append("%---------- Ephemeris Export")
            lines.append("%" + "-" * 40)
            lines.append(f"Create EphemerisFile {eph_name};")
            lines.append(f"{eph_name}.Spacecraft = {sc_name};")
            lines.append(f"{eph_name}.Filename = '{ephemeris_filename(outputs.ephemerisFormat)}';")
            lines.append(f"{eph_name}.FileFormat = {ephemeris_file_format(outputs.ephemerisFormat)};")
            lines.append(f"{eph_name}.EpochFormat = {experiment.epoch.format};")
            lines.append(f"{eph_name}.InitialEpoch = InitialSpacecraftEpoch;")
            lines.append(f"{eph_name}.FinalEpoch = FinalSpacecraftEpoch;")
            if outputs.ephemerisStepSecs:
                lines.append(f"{eph_name}.StepSize = {outputs.ephemerisStepSecs:.3f};")
            else:
                lines.append(f"{eph_name}.StepSize = IntegratorSteps;")
            # SPK ephemerides require the Hermite interpolator (GMAT rejects
            # Lagrange for SPK); other formats keep Lagrange.
            _interp = ("Hermite" if outputs.ephemerisFormat == "SPK"
                       else "Lagrange")
            lines.append(f"{eph_name}.Interpolator = {_interp};")
            lines.append(f"{eph_name}.InterpolationOrder = 7;")
            lines.append(f"{eph_name}.CoordinateSystem = {coordinate_system};")
            lines.append(f"{eph_name}.OutputFormat = LittleEndian;")
            lines.append(f"{eph_name}.WriteEphemeris = true;")
            lines.append("")
        if outputs is not None and outputs.reportFields:
            rep_name = "OrbitLabCustomReport"
            fields = ", ".join(f"{sc_name}.{f}" for f in outputs.reportFields)
            lines.append(f"Create ReportFile {rep_name};")
            lines.append(f"{rep_name}.Filename = '{CUSTOM_REPORT_FILENAME}';")
            lines.append(f"{rep_name}.Precision = 8;")
            lines.append(f"{rep_name}.WriteHeaders = true;")
            lines.append(f"{rep_name}.Add = {{{fields}}};")
            lines.append("")
        # 5c. Maneuvers / Burns Configuration
        lines.append("%" + "-" * 40)
        lines.append("%---------- Maneuvers & Impulsive Burns")
        lines.append("%" + "-" * 40)
        hohmann_transfers = {}
        for m in experiment.maneuvers:
            if m.type == "ImpulsiveBurn" and m.burnVector:
                burn_name = f"Burn_{m.id}"
                bv = m.burnVector.deltaVVectorKmS
                lines.append(f"Create ImpulsiveBurn {burn_name};")
                lines.append(f"{burn_name}.CoordinateSystem = Local;")
                lines.append(f"{burn_name}.Origin = {gmat_body};")
                lines.append(f"{burn_name}.Axes = VNB;")
                lines.append(f"{burn_name}.Element1 = {bv[0]:.6f};")
                lines.append(f"{burn_name}.Element2 = {bv[1]:.6f};")
                lines.append(f"{burn_name}.Element3 = {bv[2]:.6f};")
                lines.append(f"{burn_name}.DecrementMass = false;")
                lines.append("")
            elif m.type == "TargetedHohmannTransfer" and m.targetObjectives:
                # Compute analytical Delta-Vs
                if m.targetObjectives.targetOrbitRadiusKm is None:
                    raise ValueError(f"TargetedHohmannTransfer '{m.id}' requires targetOrbitRadiusKm")
                if orbit.type == "Keplerian":
                    elements: KeplerianElements = orbit.elements  # type: ignore
                    r1 = (
                        elements.semiMajorAxisKm * (1.0 - elements.eccentricity)
                        if m.trigger.condition == "AtPeriapsis"
                        else elements.semiMajorAxisKm * (1.0 + elements.eccentricity)
                    )
                    source_semi_major_axis = elements.semiMajorAxisKm
                else:
                    cartesian: CartesianElements = orbit.elements  # type: ignore
                    properties = compute_orbital_properties_from_cartesian(
                        cartesian,
                        body_radius_km,
                        body_mu_km3_s2,
                    )
                    if not properties.is_bound:
                        raise ValueError("TargetedHohmannTransfer requires a bound initial orbit")
                    source_semi_major_axis = properties.semi_major_axis_km
                    r1 = (
                        properties.periapsis_radius_km
                        if m.trigger.condition == "AtPeriapsis"
                        else properties.apoapsis_radius_km
                    )
                r2 = m.targetObjectives.targetOrbitRadiusKm
                if r2 is None:
                    raise ValueError(f"TargetedHohmannTransfer '{m.id}' requires targetOrbitRadiusKm")
                if math.isclose(r1, r2, rel_tol=1e-12):
                    raise ValueError(
                        f"TargetedHohmannTransfer '{m.id}' target radius must differ from the burn radius"
                    )
                initial_velocity = math.sqrt(body_mu_km3_s2 * (2.0 / r1 - 1.0 / source_semi_major_axis))
                target_eccentricity = m.targetObjectives.targetEccentricity or 0.0
                dv1, dv2 = compute_hohmann_delta_v(
                    r1,
                    r2,
                    body_mu_km3_s2,
                    initial_velocity_km_s=initial_velocity,
                    target_eccentricity=target_eccentricity,
                )
                hohmann_transfers[m.id] = "Apoapsis" if r2 > r1 else "Periapsis"

                burn1_name = f"Burn_{m.id}_Insertion"
                burn2_name = f"Burn_{m.id}_TargetInsertion"

                lines.append(f"Create ImpulsiveBurn {burn1_name};")
                lines.append(f"{burn1_name}.CoordinateSystem = Local;")
                lines.append(f"{burn1_name}.Origin = {gmat_body};")
                lines.append(f"{burn1_name}.Axes = VNB;")
                lines.append(f"{burn1_name}.Element1 = {dv1:.6f};")
                lines.append(f"{burn1_name}.Element2 = 0.0;")
                lines.append(f"{burn1_name}.Element3 = 0.0;")
                lines.append(f"{burn1_name}.DecrementMass = false;")
                lines.append("")

                lines.append(f"Create ImpulsiveBurn {burn2_name};")
                lines.append(f"{burn2_name}.CoordinateSystem = Local;")
                lines.append(f"{burn2_name}.Origin = {gmat_body};")
                lines.append(f"{burn2_name}.Axes = VNB;")
                lines.append(f"{burn2_name}.Element1 = {dv2:.6f};")
                lines.append(f"{burn2_name}.Element2 = 0.0;")
                lines.append(f"{burn2_name}.Element3 = 0.0;")
                lines.append(f"{burn2_name}.DecrementMass = false;")
                lines.append("")

        # 6. Subscribers & Telemetry Output
        report_name = "OrbitLabReport"
        lines.append("%" + "-" * 40)
        lines.append("%---------- Telemetry Subscriber")
        lines.append("%" + "-" * 40)
        lines.append(f"Create ReportFile {report_name};")
        lines.append(f"{report_name}.Filename = '{norm_report_path}';")
        # Eight significant digits discard kilometres at heliocentric distances.
        lines.append(f"{report_name}.Precision = 16;")
        lines.append(f"{report_name}.WriteHeaders = true;")
        # Bare INC defaults to the Earth inertial frame even for lunar states.
        inclination_frame = "EarthMJ2000Eq" if coordinate_system == "EarthFixed" else coordinate_system
        lines.append(
            f"{report_name}.Add = {{"
            f"{sc_name}.ElapsedSecs, "
            f"{sc_name}.{coordinate_system}.X, {sc_name}.{coordinate_system}.Y, {sc_name}.{coordinate_system}.Z, "
            f"{sc_name}.{coordinate_system}.VX, {sc_name}.{coordinate_system}.VY, {sc_name}.{coordinate_system}.VZ, "
            f"{sc_name}.{gmat_body}.SMA, {sc_name}.{gmat_body}.ECC, {sc_name}.{inclination_frame}.INC, {sc_name}.{gmat_body}.Altitude"
            f"}};"
        )
        lines.append("")

        # 7. Mission Sequence
        lines.append("%" + "-" * 40)
        lines.append("%---------- Mission Sequence")
        lines.append("%" + "-" * 40)
        lines.append("BeginMissionSequence;")
        lines.append("")

        # GMAT ElapsedSecs is relative to each Propagate segment.
        stop_for_timing = experiment.propagation.stopCondition
        elapsed_factor = {"ElapsedSeconds": 1.0, "ElapsedHours": 3600.0, "ElapsedDays": 86400.0}
        timed_total = None
        previous_epoch = 0.0
        event_clock = False
        if experiment.maneuvers:
            if stop_for_timing.type not in elapsed_factor:
                raise ValueError("Maneuvers with an orbital-period stop require absolute mission-clock support.")
            timed_total = float(stop_for_timing.value) * elapsed_factor[stop_for_timing.type]
            timed = [m for m in experiment.maneuvers if m.type == "ImpulsiveBurn" and m.trigger.condition == "ElapsedTimeSecs"]
            event_clock = len(timed) != len(experiment.maneuvers)
            if event_clock and timed:
                raise ValueError("Mixed timed and event-triggered maneuver sequences require absolute scheduling support.")
            if not event_clock:
                for maneuver in timed:
                    epoch = maneuver.trigger.elapsedSecs
                    if epoch is None or not math.isfinite(float(epoch)) or float(epoch) < 0 or float(epoch) >= timed_total:
                        raise ValueError("Each maneuver epoch must be nonnegative and strictly before total mission duration.")
                    if float(epoch) < previous_epoch:
                        raise ValueError("Maneuver epochs must be in nondecreasing mission-time order.")
                    previous_epoch = float(epoch)
                previous_epoch = 0.0
        # A circular initial Keplerian orbit has no unique apoapsis or
        # periapsis. The initial point is already an apsis; asking GMAT to
        # find a later one is numerically ill-defined and can consume an
        # orbit (or fail to find an event).
        initial_circular = orbit.type == "Keplerian" and orbit.elements.eccentricity == 0.0
        # Propagate maneuvers
        for maneuver_index, m in enumerate(experiment.maneuvers):
            at_initial_circular_apsis = (maneuver_index == 0 and initial_circular and
                                         m.trigger.condition in ("AtPeriapsis", "AtApoapsis"))
            if m.type == "ImpulsiveBurn":
                burn_name = f"Burn_{m.id}"
                # Trigger propagation
                if at_initial_circular_apsis:
                    lines.append("% Initial circular orbit: the starting point is an apsis.")
                elif m.trigger.condition == "AtPeriapsis":
                    lines.append(f"Propagate 'Prop to Periapsis' {prop_name}({sc_name}) {{{sc_name}.{gmat_body}.Periapsis}};")
                elif m.trigger.condition == "AtApoapsis":
                    lines.append(f"Propagate 'Prop to Apoapsis' {prop_name}({sc_name}) {{{sc_name}.{gmat_body}.Apoapsis}};")
                elif m.trigger.condition == "ElapsedTimeSecs":
                    el_s = float(m.trigger.elapsedSecs)
                    segment = el_s - previous_epoch
                    if segment > 0:
                        lines.append(f"Propagate 'Prop to Maneuver Epoch' {prop_name}({sc_name}) {{{sc_name}.ElapsedSecs = {segment:.9f}}};")
                    previous_epoch = el_s

                # Apply burn
                lines.append(f"Maneuver 'Apply {m.id}' {burn_name}({sc_name});")
                lines.append("")

            elif m.type == "TargetedHohmannTransfer":
                burn1_name = f"Burn_{m.id}_Insertion"
                burn2_name = f"Burn_{m.id}_TargetInsertion"

                # Hohmann step 1: Propagate to insertion point (periapsis)
                if at_initial_circular_apsis:
                    lines.append("% Initial circular orbit: the starting point is an apsis.")
                elif m.trigger.condition == "AtApoapsis":
                    lines.append(f"Propagate 'Prop to Apoapsis' {prop_name}({sc_name}) {{{sc_name}.{gmat_body}.Apoapsis}};")
                else:
                    lines.append(f"Propagate 'Prop to Periapsis' {prop_name}({sc_name}) {{{sc_name}.{gmat_body}.Periapsis}};")

                lines.append(f"Maneuver 'Hohmann Insertion Burn' {burn1_name}({sc_name});")
                # Propagate to the transfer ellipse's opposite apsis.
                transfer_apsis = hohmann_transfers[m.id]
                lines.append(
                    f"Propagate 'Prop to Hohmann {transfer_apsis}' "
                    f"{prop_name}({sc_name}) {{{sc_name}.{gmat_body}.{transfer_apsis}}};"
                )
                lines.append(f"Maneuver 'Hohmann Target Insertion Burn' {burn2_name}({sc_name});")
                lines.append("")

        # Final mission propagation stop condition
        stop = experiment.propagation.stopCondition
        if experiment.maneuvers:
            remainder = timed_total - previous_epoch
            lines.append(f"Propagate 'Mission Propagation' {prop_name}({sc_name}) {{{sc_name}.ElapsedSecs = {remainder:.9f}}};")
        elif stop.type == "ElapsedDays":
            lines.append(f"Propagate 'Mission Propagation' {prop_name}({sc_name}) {{{sc_name}.ElapsedDays = {stop.value:.4f}}};")
        elif stop.type == "ElapsedHours":
            total_secs = stop.value * 3600.0
            lines.append(f"Propagate 'Mission Propagation' {prop_name}({sc_name}) {{{sc_name}.ElapsedSecs = {total_secs:.2f}}};")
        elif stop.type == "ElapsedSeconds":
            lines.append(f"Propagate 'Mission Propagation' {prop_name}({sc_name}) {{{sc_name}.ElapsedSecs = {stop.value:.2f}}};")
        elif stop.type == "OrbitPeriods":
            # Derive the osculating semi-major axis for any state type
            # (Keplerian/MK radii, Equinoctial sma+ecc, Cartesian vis-viva).
            if orbit.type == "Keplerian":
                a_km = orbit.elements.semiMajorAxisKm  # type: ignore
            elif orbit.type == "ModifiedKeplerian":
                a_km = (orbit.elements.radiusPeriapsisKm + orbit.elements.radiusApoapsisKm) / 2.0  # type: ignore
            elif orbit.type == "Equinoctial":
                a_km = orbit.elements.semiMajorAxisKm  # type: ignore
            else:
                r_mag = math.sqrt(orbit.elements.xKm**2 + orbit.elements.yKm**2 + orbit.elements.zKm**2)  # type: ignore
                v_mag2 = orbit.elements.vxKmS**2 + orbit.elements.vyKmS**2 + orbit.elements.vzKmS**2  # type: ignore
                energy = (v_mag2 / 2.0) - (body_mu_km3_s2 / r_mag)
                if energy >= 0.0:
                    raise ValueError("OrbitPeriods propagation requires a bound initial orbit")
                a_km = -body_mu_km3_s2 / (2.0 * energy)

            period_s = compute_keplerian_period_seconds(a_km, body_mu_km3_s2)
            total_duration_s = stop.value * period_s
            lines.append(f"Propagate 'Mission Propagation' {prop_name}({sc_name}) {{{sc_name}.ElapsedSecs = {total_duration_s:.2f}}};")

        lines.append("")
        if event_clock:
            # Bound each event wait to the absolute mission deadline.
            stem = "OrbitLabClock"
            while sc_name in (stem+"Start", stem+"End"):
                stem += "X"
            start_var, end_var = stem+"Start", stem+"End"
            begin = lines.index("BeginMissionSequence;")
            lines.insert(begin, "Create ReportFile OrbitLabManeuverEpochs;")
            lines.insert(begin+1, "GMAT OrbitLabManeuverEpochs.Filename = 'OrbitLab_ManeuverEpochs.txt';")
            lines.insert(begin+2, "GMAT OrbitLabManeuverEpochs.WriteHeaders = false;")
            begin += 3
            transfer_report = None
            if any(m.type == "TargetedHohmannTransfer" for m in experiment.maneuvers):
                transfer_report = "OrbitLabTransferStates"
                while transfer_report == sc_name: transfer_report += "X"
                lines.insert(begin, f"Create ReportFile {transfer_report};")
                lines.insert(begin+1, f"GMAT {transfer_report}.Filename = 'OrbitLab_TransferStates.txt';")
                lines.insert(begin+2, f"GMAT {transfer_report}.WriteHeaders = false;")
                lines.insert(begin+3, f"GMAT {transfer_report}.Precision = 16;")
                begin += 4
            lines.insert(begin, f"Create Variable {start_var} {end_var};")
            begin += 1
            lines[begin+1:begin+1] = [
                f"GMAT {start_var} = {sc_name}.A1ModJulian;",
                f"GMAT {end_var} = {start_var} + {timed_total / 86400.0:.17g};",
            ]
            bounded=[]
            depth=0
            for line in lines:
                if line.startswith("Propagate 'Prop to "):
                    bounded.append(line.replace("};", f", {sc_name}.A1ModJulian = {end_var}}};"))
                    bounded.append(f"If {sc_name}.A1ModJulian < {end_var};")
                    depth += 1
                elif line.startswith("Maneuver "):
                    bounded.append(f"Report OrbitLabManeuverEpochs {sc_name}.ElapsedSecs;")
                    bounded.append(line)
                    if transfer_report and line.startswith("Maneuver 'Hohmann Target Insertion Burn'"):
                        bounded.append(f"Report {transfer_report} {sc_name}.ElapsedSecs {sc_name}.{gmat_body}.Altitude {sc_name}.{gmat_body}.SMA {sc_name}.{gmat_body}.ECC;")
                elif line.startswith("Propagate 'Mission Propagation'"):
                    bounded.extend(["EndIf;"] * depth)
                    depth=0
                    bounded.append(f"If {sc_name}.A1ModJulian < {end_var};")
                    bounded.append(f"Propagate 'Mission Propagation' {prop_name}({sc_name}) {{{sc_name}.A1ModJulian = {end_var}}};")
                    bounded.append("EndIf;")
                else:
                    bounded.append(line)
            lines=bounded
        return "\n".join(lines)

    def compile_to_file(
        self,
        experiment: OrbitLabExperiment,
        output_script_path: str,
        telemetry_filepath: Optional[str] = None
    ) -> Path:
        """Compile AST to a script file on disk.

        Args:
            experiment: The validated OrbitLabExperiment instance.
            output_script_path: File system path where the .script will be written.
            telemetry_filepath: Optional path where the telemetry report will be generated.

        Returns:
            Path object of the written script file.
        """
        script_content = self.compile_to_string(experiment, telemetry_filepath=telemetry_filepath)
        out_path = Path(output_script_path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(script_content, encoding="utf-8")
        return out_path

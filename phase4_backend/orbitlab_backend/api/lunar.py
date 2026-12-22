"""Fixed R2026a Ex_GivenEpochGoToTheMoon departure, with no insertion."""
from dataclasses import asdict
from datetime import datetime, timedelta
import math
from orbitlab_simulation_engine import GmatExecutionRequest

PROMPT = "Send a spacecraft from Earth orbit on a flyby of the Moon"
EPOCH = datetime(2022, 7, 15, 1, 7, 6, 978000)
RAAN, AOP, TLI = 202.4954845343995, 356.3885253538714, 3.133324115401394
EARTH, MOON = 6378.1363, 1737.4
MU_E, MU_M = 398600.4415, 4902.800066


def state(obj, frame):
    return [f"{obj}.{frame}.{c}" for c in "X Y Z VX VY VZ".split()]


def compile_flyby(max_step=600):
    earth = state("MoonSat", "EarthMJ2000Eq")
    relative = state("MoonSat", "LunarEq")
    moon = state("Luna", "EarthMJ2000Eq")
    fields = ["MoonSat.ElapsedSecs", *earth, "MoonSat.Earth.SMA", "MoonSat.Earth.ECC",
              "MoonSat.EarthMJ2000Eq.INC", "MoonSat.Earth.Altitude"]
    return f"""% OrbitLab flyby. Fixed solution from GMAT R2026a Ex_GivenEpochGoToTheMoon.
Create Spacecraft MoonSat;
MoonSat.DateFormat = UTCGregorian;
MoonSat.Epoch = '15 Jul 2022 01:07:06.978';
MoonSat.CoordinateSystem = EarthMJ2000Eq;
MoonSat.DisplayStateType = Keplerian;
MoonSat.SMA = 6563;
MoonSat.ECC = 0.001;
MoonSat.INC = 28.7;
MoonSat.RAAN = {RAAN};
MoonSat.AOP = {AOP};
MoonSat.TA = 0.0000008537736462515939;
MoonSat.DryMass = 850;
MoonSat.Cr = 1.8;
MoonSat.SRPArea = 20;
Create CoordinateSystem LunarEq;
LunarEq.Origin = Luna;
LunarEq.Axes = MJ2000Eq;
Create ForceModel TransferFM;
TransferFM.CentralBody = Earth;
TransferFM.PointMasses = {{Earth, Sun, Luna}};
TransferFM.Drag = None;
TransferFM.SRP = On;
TransferFM.RelativisticCorrection = Off;
TransferFM.ErrorControl = RSSStep;
TransferFM.SRP.Flux = 1367;
TransferFM.SRP.Nominal_Sun = 149597870.691;
Create Propagator Cruise;
Cruise.FM = TransferFM;
Cruise.Type = RungeKutta89;
Cruise.InitialStepSize = 60;
Cruise.Accuracy = 1e-11;
Cruise.MinStep = 0.001;
Cruise.MaxStep = {max_step};
Create ImpulsiveBurn Departure;
Departure.CoordinateSystem = Local;
Departure.Origin = Earth;
Departure.Axes = VNB;
Departure.Element1 = {TLI};
Departure.Element2 = 0;
Departure.Element3 = 0;
Departure.DecrementMass = false;
Create ReportFile OrbitLabReport;
OrbitLabReport.Filename = 'telemetry.txt';
OrbitLabReport.Precision = 16;
OrbitLabReport.WriteHeaders = true;
OrbitLabReport.Add = {{{', '.join(fields)}}};
Create ReportFile Relative;
Relative.Filename = 'relative.txt';
Relative.Precision = 16;
Relative.WriteHeaders = false;
Relative.Add = {{{', '.join(['MoonSat.ElapsedSecs',*relative,*moon,'MoonSat.Luna.RMAG'])}}};
Create ReportFile Parking;
Parking.Filename = 'departure.txt';
Parking.Precision = 16;
Parking.WriteHeaders = false;
BeginMissionSequence;
Report Parking MoonSat.A1ModJulian {' '.join(earth)};
Maneuver Departure(MoonSat);
Report Parking MoonSat.A1ModJulian {' '.join(earth)};
Propagate Cruise(MoonSat) {{MoonSat.Luna.Periapsis, MoonSat.ElapsedDays = 6, StopTolerance = 1e-7}};
Propagate Cruise(MoonSat) {{MoonSat.ElapsedSecs = 43200}};
"""


def rows(text, width):
    data=[list(map(float,line.split())) for line in text.splitlines() if line.strip()]
    if not data or any(len(a)!=width or not all(map(math.isfinite,a)) for a in data):
        raise ValueError("Invalid reference telemetry")
    return data


def check(output):
    # Reconstruct relative position and velocity independently of GMAT's
    # lunar stopping condition and lunar coordinate report.
    departure=rows(output.extra_reports["departure.txt"],7)
    before,after=departure
    start_radius=math.hypot(*before[1:4])
    energy=math.hypot(*before[4:])**2/2-MU_E/start_radius
    if (before[:4]!=after[:4] or abs(start_radius-6556.437)>.001 or energy>=0
            or abs(-MU_E/(2*energy)-6563)>.01 or abs(math.dist(before[4:],after[4:])-TLI)>1e-7):
        raise ValueError("Parking orbit or injection discontinuity")
    data=rows(output.extra_reports["relative.txt"],14)
    track=[]
    prior=-1
    for point,row in zip(output.trajectory.full,data,strict=True):
        craft=[point.x_km,point.y_km,point.z_km,point.vx_km_s,point.vy_km_s,point.vz_km_s]
        moon=row[7:13]
        relative=[x-y for x,y in zip(craft,moon)]
        distance=math.hypot(*relative[:3])
        altitude=math.hypot(*craft[:3])-EARTH
        if (abs(row[0]-point.elapsed_secs)>1e-5 or not 0<row[0]-prior<=600.01
                or math.dist(relative,row[1:7])>1e-5 or abs(distance-row[13])>1e-5
                or altitude<100 or distance<=MOON):
            raise ValueError("Invalid clock, surface clearance or lunar frame")
        if not track and (abs(row[0])>1e-6 or math.dist(craft,after[1:])>1e-6):
            raise ValueError("Departure state mismatch")
        prior=row[0]
        radial=sum(x*v for x,v in zip(relative[:3],relative[3:]))/distance
        track.append(dict(asdict(point),altitude_km=altitude,moon=moon,lunarRangeKm=distance,
                          lunarRateKmS=radial,lunarSpeedKmS=math.hypot(*relative[3:])))
    i=min(range(len(track)),key=lambda j:track[j]["lunarRangeKm"])
    near=track[i]
    r=near["lunarRangeKm"]
    v=near["lunarSpeedKmS"]
    t=near["elapsed_secs"]
    if not (0<i<len(track)-1 and 4*86400<t<5*86400 and abs(r-15000)<.1
            and track[i-1]["lunarRateKmS"]<0<track[i+1]["lunarRateKmS"]
            and abs(near["lunarRateKmS"])<1e-6 and v*v/2-MU_M/r>0
            and abs(prior-t-43200)<.001 and track[-1]["lunarRangeKm"]>40000
            and track[-1]["lunarRateKmS"]>0
            and math.dist(track[0]["moon"][:3],near["moon"][:3])>100000):
        raise ValueError("Flyby not confirmed")
    return track,departure,i


async def flyby(runner,max_step=600):
    script=compile_flyby(max_step)
    output=await runner.execute(GmatExecutionRequest(compiled_script=script,
                                 extra_report_filenames=("relative.txt","departure.txt")))
    points,departure,index=check(output)
    near=points[index]
    utc=(EPOCH+timedelta(seconds=near["elapsed_secs"])).isoformat(timespec="milliseconds")+"Z"
    height=near["lunarRangeKm"]-MOON
    exp=dict(experimentName="LunarFlyby2022",centralBody="Earth",
             epoch=dict(format="UTCGregorian",value="15 Jul 2022 01:07:06.978"),
             spacecraft=dict(name="MoonSat",dryMassKg=850),
             initialOrbit=dict(type="Keplerian",coordinateSystem="EarthMJ2000Eq",
                    elements=dict(semiMajorAxisKm=6563,eccentricity=.001,inclinationDeg=28.7,
                                  raanDeg=RAAN,argumentOfPeriapsisDeg=AOP,trueAnomalyDeg=.0000008537736462515939)),
             forceModel=dict(pointMasses=["Earth","Sun","Luna"],solarRadiationPressure=True,
                             atmosphericDrag=dict(enabled=False)),
             propagation=dict(integrator="RungeKutta89",stopCondition=dict(type="ElapsedSeconds",value=points[-1]["elapsed_secs"])),
             preset="Ex_GivenEpochGoToTheMoon / fixed flyby",departureVnbKmS=[TLI,0,0])
    details=(f"Closest approach {height:,.2f} km above the Moon on {utc[:10]} at {utc[11:19]} UTC. "
             f"Centre distance {near['lunarRangeKm']:,.2f} km • Moon-relative speed {near['lunarSpeedKmS']:.4f} km/s. "
             f"12 hours later the range grew to {points[-1]['lunarRangeKm']:,.1f} km. No capture or landing. "
             "Fixed GMAT R2026a preset • Ex_GivenEpochGoToTheMoon, insertion removed. "
             "15 Jul 2022 01:07:06.978 UTC • 850 kg • Earth parking orbit 178.30–191.43 km at 28.7°. "
             "Immediate 3.133324 km/s prograde impulse, no fuel accounting. Earth, Moon and Sun point masses, "
             "solar radiation pressure on, drag off. Spherical lunar radius 1,737.4 km. "
             "In 2D the dashed line tracks the Moon. Markers are enlarged and may overlap in projection. Distances use all three dimensions.")
    return dict(experiment=exp,script=script,trajectory=dict(points=points),
                beta=dict(title="Earth to Moon • verified flyby",details=details),
                flyby=dict(closestIndex=index,closestUTC=utc,altitudeKm=height,
                           parkingAndInjectionA1MjdKmKmS=departure))

"""Offline classroom exercises. Explicit grammar prevents partial execution."""
import re
from pathlib import Path
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, ConfigDict
from orbitlab_core.constants import EARTH_RADIUS_KM
from orbitlab_core.student24_execute import execute, run_existing, compile_exp
from orbitlab_core.student24_text import parse
from orbitlab_backend.config import get_settings, resolve_gmat_console_path
from orbitlab_backend.frontstep.verify import verify_experiment

router = APIRouter()

class Lab(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(max_length=4500)
    resources: dict = Field(default_factory=dict)

def translate(text):
    match = re.fullmatch(
        r"(?:Fly|Simulate|Track) a (\d+) kg satellite (?:at|in) (?:a )?"
        r"(\d+) km (circular|polar|perigee) Earth orbit for (\d+) (minutes|hours)"
        r"(?:, (.*))?", text.strip().rstrip("."), re.I)
    if not match:
        raise ValueError("Choose a lab example and edit its values. Include mass, orbit and duration.")
    mass, height, shape, duration, unit, clauses = match.groups()
    a = EARTH_RADIUS_KM + int(height)
    seconds = int(duration)*(60 if unit.lower()=="minutes" else 3600)
    if not 60 <= seconds <= 86400 or not 220 <= int(height) <= 50000:
        raise ValueError("Use 1 minute to 24 hours and 220 to 50000 km.")
    elements = dict(semiMajorAxisKm=a, eccentricity=0, inclinationDeg=90 if shape.lower()=="polar" else 45,
                    raanDeg=0, argumentOfPeriapsisDeg=0, trueAnomalyDeg=0)
    forces = dict(gravityDegree=0, gravityOrder=0, pointMasses=[],
                  atmosphericDrag=dict(enabled=False, model="JacchiaRoberts"), solarRadiationPressure=False)
    burns = []
    exp = dict(version="1.0", experimentName="ClassLab", centralBody="Earth",
               spacecraft=dict(name="LabSat", dryMassKg=int(mass)),
               initialOrbit=dict(type="Keplerian", coordinateSystem="EarthMJ2000Eq", elements=elements),
               propagation=dict(integrator="RungeKutta89", stopCondition=dict(type="ElapsedSeconds",value=seconds),
                                stepSizeSecs=60), forceModel=forces, maneuvers=burns)
    seen = set()
    for clause in clauses.split(", ") if clauses else []:
        key = clause.split()[0].lower() if clause else ""
        if key in seen and key!="burn":
            raise ValueError("Repeated setting")
        seen.add(key)
        def matches(pattern):
            return re.fullmatch(pattern, clause, re.I)
        if m := matches(r"apogee (\d+) km"):
            if shape.lower()!="perigee" or int(m[1])<=int(height):
                raise ValueError("Specify a higher apogee and a perigee orbit")
            b = EARTH_RADIUS_KM + int(m[1])
            elements.update(semiMajorAxisKm=(a+b)/2,eccentricity=(b-a)/(b+a))
        elif m := matches(r"(inclination|RAAN|phase|argument of perigee) (\d+) degrees"):
            if shape.lower()=="polar" and key=="inclination":
                raise ValueError("Polar inclination is fixed")
            elements[dict(inclination="inclinationDeg",raan="raanDeg",phase="trueAnomalyDeg",
                          argument="argumentOfPeriapsisDeg")[key]]=int(m[2])
        elif m := matches(r"start (\d\d [A-Z][a-z]{2} 20\d\d \d\d:\d\d:\d\d) UTC in EarthMJ2000Eq"):
            from datetime import datetime
            datetime.strptime(m[1],"%d %b %Y %H:%M:%S")
            exp["epoch"]=dict(format="UTCGregorian",value=m[1]+".000")
        elif m := matches(r"gravity degree (\d+) order (\d+)"):
            forces.update(gravityDegree=int(m[1]),gravityOrder=int(m[2]))
        elif m := matches(r"drag area (\d+) m2 with JacchiaRoberts"):
            exp["spacecraft"]["dragAreaM2"]=int(m[1])
            forces["atmosphericDrag"]["enabled"]=True
        elif matches("include Sun and Moon gravity and solar radiation pressure"):
            forces.update(pointMasses=["Sun","Luna"],solarRadiationPressure=True)
        elif m := matches(r"burn ([+-]?\d+) m/s along velocity at minute (\d+)"):
            t=int(m[2])*60
            if not 0<t<seconds or burns and t<=burns[-1]["trigger"]["elapsedSecs"]:
                raise ValueError("Use increasing burn times within the run")
            burns.append(dict(id=f"B{len(burns)+1}",type="ImpulsiveBurn",
                              trigger=dict(condition="ElapsedTimeSecs",elapsedSecs=t),
                              burnVector=dict(coordinateSystem="LocalVNB",deltaVVectorKmS=[int(m[1])/1000,0,0])))
        elif matches("report Earth eclipses"):
            exp["events"]=[dict(id="E1",type="eclipse",occultingBodies=["Earth"])]
        elif m := matches(r"find passes at (-?\d+) N (-?\d+) E above (\d+) degrees"):
            station=dict(name="ClassStation",latitudeDeg=int(m[1]),longitudeDeg=int(m[2]),
                         altitudeKm=0,minElevationDeg=int(m[3]))
            exp["events"]=[dict(id="C1",type="contact",stations=[station])]
        elif m := matches(r"export STK every (\d+) seconds"):
            exp["outputs"]=dict(ephemerisFormat="STK",ephemerisStepSecs=int(m[1]))
        else:
            raise ValueError("Unknown setting: "+clause)
    if shape.lower()=="perigee" and "apogee" not in seen or {"report","find"}<=seen:
        raise ValueError("Supply apogee for an ellipse. Choose one event report.")
    validated,_=compile_exp(exp)
    result=validated.model_dump(mode="json",exclude_none=True)
    errors=verify_experiment(dict(centralBody="Earth",dryMassKg=int(mass),**elements,
                                  durationValue=seconds,stopConditionType="ElapsedSeconds",
                                  outputs=exp.get("outputs"),forces=forces,
                                  maneuvers=[dict(id=b["id"],type=b["type"],trigger="ElapsedTimeSecs",
                                                  elapsedSecs=b["trigger"]["elapsedSecs"],
                                                  deltaV=b["burnVector"]["deltaVVectorKmS"]) for b in burns]),result)
    if errors:
        raise ValueError(str(errors))
    return result

@router.post("/api/student")
async def lab(req: Lab):
    from orbitlab_simulation_engine import GmatRunner,GmatRunnerConfig
    try:
        task=parse(req.text) if req.text.strip().lower().startswith("student lab:") else None
        if task and task["task"]["op"] not in ("import_tle","reopen_mission"):
            import asyncio
            from orbitlab_core.student24_physics import taught
            from orbitlab_core.student24_contract import StudentRequest
            return await asyncio.to_thread(taught,StudentRequest.model_validate(task).task,req.resources)
        path=resolve_gmat_console_path(get_settings().GMAT_PATH)
        runner=GmatRunner(GmatRunnerConfig(executable_path=Path(path) if path else None))
        if task:
            return await execute(task,req.resources,runner)
        return await run_existing(translate(req.text),runner)
    except (ValueError,KeyError,TypeError,ArithmeticError) as exc:
        raise HTTPException(422,str(exc)) from exc
    except Exception as exc:
        raise HTTPException(502,"GMAT run failed: "+type(exc).__name__) from exc

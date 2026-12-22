"""School experiments have their own allowlist. No forwarding to the model."""
import re
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from orbitlab_core.school import B, ENTRY, coast, descent, flyby, transfer

router = APIRouter(prefix="/api/school")


class Mission(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    mode: Literal["descent","orbit","impact","entry","escape","flyby","transfer"]
    body: Literal["Earth","Mars","Moon","Mercury"]
    height: float = Field(500, ge=.001, le=20000)
    peri: float = Field(-50, ge=-1000, le=20000)
    factor: float = Field(1.04, ge=.71, le=1.5)
    fullPower: bool = False
    dry: float = Field(800, ge=100, le=5000)
    fuel: float = Field(200, ge=0, le=3000)
    thrust: float = Field(6000, ge=0, le=30000)
    isp: float = Field(300, ge=100, le=500)
    down: float = Field(35, ge=0, le=500)
    side: float = Field(0, ge=-200, le=200)
    ignition: float = Field(0, ge=0, le=900)
    window: float = Field(300, ge=1, le=900)
    verticalLimit: float = Field(2, ge=.1, le=5)
    sideLimit: float = Field(1, ge=.1, le=5)
    offset: float = Field(4200, ge=2000, le=10000)
    speed: float = Field(2, ge=1, le=4)


class Question(BaseModel):
    text: str = Field(min_length=1,max_length=500)


def choose(text):
    t=text.lower().strip()
    if re.search(r"\b(?:below|underground|inside|beneath|negative altitude)\b|[-−]\s*\d+\s*km",t):
        raise ValueError("Start above the reference surface. Try 2 km above the Moon.")
    if re.search(r"\b(jupiter|titan|saturn|neptune|venus|uranus|pluto|asteroid|comet)\b",t):
        raise ValueError("That world is outside this lab. Explore Earth, the Moon, Mars or Mercury.")
    if re.search(r"braking with wings|heat shield|aerobrake|aerocapture|real trajectory|real mission|actual|interplanetary flyby|orbit around the sun|tomorrow|today|next year|parachute|heating|burn up|breakup|capture|insertion|encounter|race|tonne|tons?\b|payload|dated|launch date|rendezvous|terrain|solar sail|do not|don't|avoid|never|without landing|no impact",t):
        raise ValueError("That condition needs a different model. Try an orbit or a rocket descent without extra constraints.")
    bodies=set(re.findall(r"\b(earth|moon|mars|mercury|lunar|martian)\b",t))
    bodies={{"lunar":"moon","martian":"mars"}.get(b,b) for b in bodies}
    if re.search(r"\b(flyby|fly by|swing by|dual gravity|both gravities)\b",t) and "moon" in bodies and bodies<= {"earth","moon"}:
        mode,b="flyby","moon"
    elif re.search(r"\b(ideal|hohmann)\b",t) and "earth" in bodies and bodies&{"mercury","mars"} and "moon" not in bodies:
        if re.search(r"\b(land|landing|orbit insertion|flyby|from (?:mars|mercury))\b",t):
            raise ValueError("Only ideal outward or inward travel from Earth to an orbital radius is available.")
        if "mars" in bodies and "mercury" in bodies:
            raise ValueError("Select Ideal transfer, then Compare to see both destinations.")
        if re.search(r"\b(?:mars|mercury)\s+(?:to|→)\s+earth",t):
            raise ValueError("This lesson starts at Earth only.")
        mode,b="transfer","mars" if "mars" in bodies else "mercury"
    elif len(bodies)==1:
        b=next(iter(bodies))
        if re.search(r"\b(land|landing|touchdown|descend|descent|lander)\b",t):mode="descent"
        elif re.search(r"\b(entry|reentry|atmosphere)\b",t):mode="entry"
        elif re.search(r"\b(impact|crash|graze|grazing|near miss|miss|hit)\b",t):mode="impact"
        elif "escape" in t:mode="escape"
        elif re.search(r"\b(orbit|circle|orbital|explore)\b",t):mode="orbit"
        else:raise ValueError("Do you want an orbit, entry or a landing? For travel try an ideal Earth to Mars transfer.")
    else:raise ValueError("Choose one world, a lunar flyby or an ideal transfer from Earth.")
    opts=dict(mode=mode,body=b.capitalize(),height=2 if mode=="descent" else 500)
    if mode=="impact":opts["peri"]=10 if "miss" in t else 0 if "graz" in t else -50
    if mode=="entry":opts["peri"]=50
    if mode=="descent":
        if re.search(r"\b(?:orbit|orbital|deorbit|transfer|from space)\b",t):
            raise ValueError("A descent from orbit needs a deorbit phase. This model starts only on final approach.")
        if re.search(r"\b(no engine|without (?:an )?engine|engine off|no thrust|without thrust)\b",t) and "full thrust" in t:
            raise ValueError("Choose powered descent or engine off.")
        if "fuel exhaustion" in t or "run out of fuel" in t:opts["fuel"]=1
        if "late braking" in t or "brake late" in t:opts["ignition"]=55
        if "full thrust" in t:opts["fullPower"]=True
        if "no fuel" in t:opts["fuel"]=0
        if re.search("engine off|without thrust|no thrust|no engine|without (?:an )?engine",t):opts["thrust"]=0
    # Numeric wording outside the limited grammar must go through the editor.
    pattern=r"\b(?:from|at|altitude|height)\s+(\d+(?:\.\d+)?)\s*km\b(?!/)"
    heights=re.findall(pattern,t)
    if len(heights)>1 or re.search(r"\d",re.sub(pattern,"",t)) or heights and mode in ("flyby","transfer"):
        raise ValueError("Please set those numbers in the editor. Chat accepts one starting height like 'from 2 km'.")
    if heights:opts["height"]=float(heights[0])
    if mode=="orbit" and re.search("eccentric|elliptic|periapsis|perigee|apoapsis|inclination|retrograde|polar|transfer",t):
        raise ValueError("This preset only supports circular orbits. Use the university workspace for orbital elements.")
    try:
        mission=Mission(**opts)
    except ValueError:
        raise ValueError("Choose a positive starting height up to 20,000 km.") from None
    validate(mission)
    return mission


def validate(q):
    allowed={"descent":{"Moon","Mercury"},"entry":set(ENTRY),"transfer":{"Mars","Mercury"},"flyby":{"Moon"}}
    if q.mode in allowed and q.body not in allowed[q.mode]:
        raise ValueError({"entry":"Choose Earth or Mars for atmospheric entry.",
                          "transfer":"Choose Mars or Mercury as the destination from Earth.",
                          "flyby":"The local flyby is relative to the Moon."}.get(q.mode,
                          "Rocket descent uses the Moon or Mercury. For Earth or Mars choose entry."))
    if q.mode=="impact" and q.body in ENTRY and q.peri<=ENTRY[q.body]:
        raise ValueError("This path enters the atmosphere. Choose entry to stop at the interface.")
    if q.mode=="descent" and q.height>30:
        raise ValueError("Start the final descent at 30 km or lower.")
    if q.mode in ("orbit","escape") and q.height<max(ENTRY.get(q.body,0),B[q.body]["minPeriapsisAltKm"]):
        raise ValueError("Start above the safety floor. For a low approach choose an explicit contact or entry lesson.")


@router.post("/prepare")
def prepare(question: Question):
    try:
        return choose(question.text)
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from None


@router.post("/run")
def run(q: Mission):
    try:
        validate(q)
        if q.mode=="descent":r=descent(q)
        elif q.mode=="transfer":r=transfer(q.body)
        elif q.mode=="flyby":r=flyby(q)
        else:r=coast(q)
        return dict(r,settings=q)
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from None


@router.post("/gmat")
async def check(q: Mission):
    from orbitlab_backend.config import get_settings,resolve_gmat_console_path
    from orbitlab_simulation_engine import GmatRunner,GmatRunnerConfig
    from orbitlab_core.student24_execute import run_existing
    from .student import translate
    from pathlib import Path
    if q.mode!="orbit":
        raise HTTPException(422,"GMAT cross-checks are limited to circular orbits.")
    try:
        validate(q)
        exp=translate("Simulate a 500 kg satellite at 500 km circular Earth orbit for 1 hours")
        exp["centralBody"]=q.body
        o=exp["initialOrbit"]
        o["coordinateSystem"]=B[q.body]["coordinateSystem"]
        o["elements"].update(semiMajorAxisKm=B[q.body]["radiusKm"]+q.height,inclinationDeg=0)
        path=resolve_gmat_console_path(get_settings().GMAT_PATH)
        runner=GmatRunner(GmatRunnerConfig(executable_path=Path(path) if path else None))
        r=await run_existing(exp,runner)
        return dict(model="GMAT • one hour, point mass",samples=r["samples"],
                    start_sma_km=r["first"]["semi_major_axis_km"],end_sma_km=r["last"]["semi_major_axis_km"],
                    elapsed_s=r["last"]["elapsed_secs"])
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from None
    except Exception as exc:
        raise HTTPException(503,"Local GMAT check failed. Check GMAT_PATH. "+type(exc).__name__) from None

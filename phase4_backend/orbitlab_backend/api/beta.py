"""Local Beta. Only typed, bounded coasts. No generated GMAT expressions from chat."""
from dataclasses import asdict, dataclass, replace
from pathlib import Path
import math
import re

from orbitlab_core.constants import BODIES
from orbitlab_core.student24_execute import compile_exp
from orbitlab_backend.config import get_settings, resolve_gmat_console_path
from orbitlab_simulation_engine import GmatRunner, GmatRunnerConfig, GmatExecutionRequest
from .student import translate
from . import lunar

FLOOR = {"Moon": 0, "Mercury": 0, "Earth": 120, "Mars": 125}
NUM = r"-?\d{1,7}(?:\.\d{1,3})?"


@dataclass(frozen=True)
class Coast:
    body: str
    height: float
    duration: float
    mass: float = 500
    inclination: float = 0
    moon: bool = False
    sun: bool = False
    compare: bool = False
    peri: float | None = None
    percent: float | None = None


class Setup(ValueError):
    pass


def parse(text):
    t = " ".join(text.lower().replace("−","-").replace("’","'").split()).strip(" .?!")
    if t==lunar.PROMPT.lower():
        return lunar.PROMPT
    if re.search(r"\b(?:fly ?by|swing ?by|fly past|transfer)\b",t) and re.search(r"\b(?:moon|lunar)\b",t) and not re.search(r"\b(?:ideal|guided|hohmann)\b",t):
        raise Setup("Only the fixed 15 July 2022 Earth-to-Moon flyby is available. Use the Chat example without extra settings. Custom dates, capture and return are deferred.")
    if re.search(r"\b(?:from earth to|earth\s*(?:to|→)|go to|fly to|travel to) (?:the )?(?:moon|mars)\b",t) and not re.search(r"\b(ideal|guided|hohmann)\b",t):
        raise Setup("For the Moon, choose Earth to Moon · Flyby in Chat to use the fixed 15 July 2022 departure. Other departures and Mars journeys are deferred to v3.")
    t=re.sub(r"^what (?:would happen|happens) if (?:i )?","",t)
    t=re.sub(r"\b(?:the )?gravity (?:from|of) both earth and (?:the )?moon\b","earth and moon gravity",t)
    t=re.sub(r"\bearth (?:and|plus) (?:the )?moon(?: and (?:the )?sun)? (?:pulling|pull on)\b",lambda m:"earth and moon gravity"+(" and sun gravity" if "sun" in m[0] else ""),t)
    t=re.sub(r"\bboth (?=(?:earth and (?:the )?moon|moon and sun|lunar gravity and))","",t)
    t=t.replace("periapsis of -","periapsis -")
    hazard = re.search(r"\b(impact|hit|crash|fall|graze|grazing|near miss|entry|escape speed|escape velocity)\b",t)
    gravity = re.search(r"\b(lunar gravity|earth and lunar gravity|moon(?:'s)? gravity|moon and sun gravity|earth and (?:the )?moon|dual gravity|gravity of (?:the )?moon|with and without (?:the )?moon)\b",t)
    if re.search(r"\b(?:land|landing|descend|touchdown)\b",t):
        raise Setup("A powered landing cannot run here. The School preview models only the last part of descent on the Moon or Mercury.")
    if re.search(r"\b(?:lunar|moon|mars|planetary) (?:capture|encounter|insertion)|\b(?:capture|return) (?:at|from|to|into) (?:the )?(?:moon|mars|earth)\b",t):
        raise Setup("Transfer, capture and return require a verified multi-phase trajectory in v3.")
    if not (hazard or gravity):
        return None
    if re.search(r"\b(?:land|landing|terrain|heat|heating|survive|survival|parachute|capture|breakup|burn up)\b",t):
        raise Setup("Only vacuum coasting to first contact or an entry interface is supported. No landing, heating or survival model.")
    if re.search(r"(?:^|\s)-\s*\d",re.sub(r"periapsis (?:of )?-\d+(?:\.\d+)?\s*km\b","",t)):
        raise Setup("Negative starts and negative run settings are invalid.")
    if re.search(r"\b(?:without|no|remove|disable) (?:the )?(?:lunar|moon)(?: gravity)? and (?:the )?(?:sun|solar)",t) and "with and without" not in t:
        raise Setup("Specify separate settings for the Moon and Sun, such as ‘without lunar gravity, include Sun gravity’.")
    def take(pattern, default=None):
        nonlocal t
        m = re.search(r"\b(?:"+pattern+r")\b",t)
        if not m:
            return default
        t = t[:m.start()]+" "+t[m.end():]
        return m.groups() or True

    dt = take(r"for ("+NUM+r")\s*(seconds?|secs?|s|minutes?|mins?|hours?|hrs?|h)")
    seconds = float(dt[0])*dict(h=3600,m=60,s=1)[dt[1][0]] if dt else (10800 if hazard else 3600)
    mass = float(take(r"("+NUM+r")\s*kg",("500",))[0])
    if not 10 <= seconds <= 86400 or not 1 <= mass <= 10000 or round(mass,2)!=mass or abs(round(seconds,2)-seconds)>1e-8:
        raise Setup("Choose 10 seconds to 24 hours and 1–10000 kg with at most two decimal places.")
    if re.search(r"\b(?:inside|underground|below|beneath)\b|-\s*\d+(\.\d+)?\s*km",t.replace("periapsis -","periapsis ")):
        raise Setup("Start above the surface. Negative starting height is invalid.")
    seconds=round(seconds,2)
    peri = take(r"periapsis (?:of )?("+NUM+r")\s*km")
    height = take(r"("+NUM+r")\s*km")
    h = float(height[0]) if height else (100 if hazard and re.search(r"moon|mercury|lunar",t) else 500)
    if hazard:
        t=re.sub(r"\blunar\b","moon",t)
        t=re.sub(r"\bmartian\b","mars",t)
        bodies = set(re.findall(r"\b(earth|moon|mars|mercury)\b",t))
        if len(bodies)!=1 or gravity:
            raise Setup("Choose a single body for a two-body boundary or escape test.")
        b = bodies.pop().title()
        floor = FLOOR[b]
        if not floor+1 <= h <= 5000:
            raise Setup(f"Start at least 1 km above the {floor} km model boundary and at most 5000 km high.")
        speed = take(r"("+NUM+r")\s*% (?:of )?escape (?:speed|velocity)")
        outcome = take(r"(impact|hit|crash|fall|graze|grazing|near miss|entry)")
        if speed and not outcome and not peri:
            pct=float(speed[0])
            if not 90<=pct<=110 or abs(pct-100)<.1:
                raise Setup("Use 90–110% and stay at least 0.1 percentage point from parabolic escape.")
            spec=Coast(b,h,seconds,mass,percent=pct)
        elif outcome and not speed:
            kind=outcome[0]
            if (floor and kind not in ("fall","entry","near miss")) or (not floor and kind=="entry"):
                raise Setup("Use entry for Earth or Mars. Only Moon and Mercury support surface contact.")
            p=float(peri[0]) if peri else floor+({"graze":0,"grazing":0,"near miss":5}.get(kind,-50))
            if not -500<=p<h or (p!=floor and abs(p-floor)<.1):
                raise Setup("Choose a lower periapsis, at the boundary or at least 100 m away.")
            if kind in ("graze","grazing") and p!=floor or kind=="near miss" and p<=floor:
                raise Setup("The requested closest height conflicts with that outcome.")
            spec=Coast(b,h,seconds,mass,peri=p)
        else:
            raise Setup("Try ‘Fall from 100 km above the Moon’ or ‘Earth at 500 km with 101% of escape speed’.")
        take(b.lower())
    else:
        if peri or not 300<=h<=40000:
            raise Setup("Use a circular Earth orbit at 300–40000 km for this gravity test.")
        inc=float(take(r"("+NUM+r")\s*(?:degrees?|deg|°)\s*inclination",("0",))[0])
        if not 0<=inc<=180:
            raise Setup("Inclination must be 0–180 degrees.")
        pair=take(r"with and without (?:the )?(?:moon(?:'s)?|lunar)(?: gravity)?")
        compare=bool(take(r"compare")) or bool(pair)
        off=take(r"(?:without|remove|disable|no) (?:the )?(?:moon(?:'s)?|lunar)(?: gravity)?|(?:moon(?:'s)?|lunar) gravity off")
        on=take(r"(?:earth and (?:the )?moon|dual gravity|gravity of (?:the )?moon|(?:moon(?:'s)?|lunar) gravity(?: on)?|moon(?= and sun gravity))")
        offsun=take(r"(?:without|no|remove|disable) (?:the )?(?:sun(?:'s)?|solar) gravity|(?:sun|solar) gravity off")
        sun=take(r"(?:the )?(?:sun(?:'s)?(?: gravity)?|solar gravity)")
        if offsun and sun:
            raise Setup("Choose either Sun gravity on or off.")
        if pair and (off or on) or off and (on or compare) or not (on or off or pair):
            raise Setup("Specify lunar gravity on, off, or compare with and without lunar gravity.")
        spec=Coast("Earth",h,seconds,mass,inc,not off,bool(sun),compare)
        take(r"earth")
        take(r"gravity")
        take(r"point masses|point mass")
        take(r"(?:without|no) drag|drag off")
        take(r"(?:without|no) srp|srp off")
    if hazard:
        t=re.sub(r"\b(?:apoapsis|atmospheric|surface|until|first)\b","",t)
    rest=re.sub(r"\b(?:please|simulate|run|test|show|me|a|an|the|satellite|spacecraft|probe|from|at|above|over|altitude|height|around|on|with|and|using|include|add|start|let|it|into|to|in|of)\b","",t)
    if not hazard:
        rest=re.sub(r"\b(?:circular|orbit)\b","",rest)
    if rest.strip(" ,"):
        raise Setup("Cannot preserve all requested settings. Try ‘Compare a 500 km Earth orbit with and without lunar gravity for 2 hours’ or ‘Fall from 500 km above Mars’.")
    return spec

def compile_coast(q):
    b=BODIES[q.body]
    r=b["radiusKm"]+q.height
    exp=translate("Simulate a 500 kg satellite at 500 km circular Earth orbit for 1 hours")
    exp["spacecraft"]["dryMassKg"]=q.mass
    exp["propagation"]["stopCondition"]["value"]=q.duration
    exp["initialOrbit"]["elements"].update(semiMajorAxisKm=r,inclinationDeg=q.inclination)
    exp["forceModel"]["pointMasses"]=(["Luna"] if q.moon else [])+(["Sun"] if q.sun else [])
    if q.peri is None and q.percent is None:
        _,script=compile_exp(exp)
        return exp,script.replace("BeginMissionSequence;", "OrbitLabPropagator.MaxStep = 60;\nBeginMissionSequence;")
    # A separate coast never relaxes ordinary Experiment safety. Only bounded
    # conics with known apsides can approach a surface.
    body=b["gmatName"]
    frame=b["coordinateSystem"]
    limit=b["radiusKm"]+FLOOR[q.body]
    stop=f"LabSat.ElapsedSecs = {q.duration}"
    if q.peri is not None:
        rp=b["radiusKm"]+q.peri
        a=(r+rp)/2
        ecc=(r-rp)/(r+rp)
        ta=180
        if rp<limit:
            stop+=f", LabSat.{body}.RMAG = {limit+.0001}"
        else:
            stop+=f", LabSat.{body}.Periapsis"
    else:
        ecc=2*(q.percent/100)**2-1
        a=r/(1-ecc)
        ta=0
    exp["centralBody"]=q.body
    exp["initialOrbit"]["coordinateSystem"]=frame
    exp["initialOrbit"]["elements"].update(semiMajorAxisKm=a,eccentricity=ecc,trueAnomalyDeg=ta)
    exp["boundaryCoast"]=dict(asdict(q),boundaryKm=FLOOR[q.body],stopExpression=stop)
    exp["propagation"]["stepSizeSecs"]=10
    fields="ElapsedSecs "+" ".join(frame+"."+c for c in "X Y Z VX VY VZ".split())+f" {body}.SMA {body}.ECC {frame}.INC {body}.Altitude"
    script=f"""Create Spacecraft LabSat;
LabSat.DateFormat = UTCGregorian;
LabSat.Epoch = '{exp['epoch']['value']}';
LabSat.CoordinateSystem = {frame};
LabSat.DisplayStateType = Keplerian;
LabSat.SMA = {a:.14f};
LabSat.ECC = {ecc:.16f};
LabSat.INC = 0;
LabSat.RAAN = 0;
LabSat.AOP = 0;
LabSat.TA = {ta};
LabSat.DryMass = {q.mass};
Create ForceModel CoastFM;
CoastFM.CentralBody = {body};
CoastFM.PrimaryBodies = {{}};
CoastFM.PointMasses = {{{body}}};
CoastFM.SRP = Off;
Create Propagator CoastProp;
CoastProp.FM = CoastFM;
CoastProp.Type = RungeKutta89;
CoastProp.InitialStepSize = 10;
CoastProp.MaxStep = 30;
CoastProp.Accuracy = 1e-12;
Create ReportFile OrbitLabReport;
OrbitLabReport.Filename = 'telemetry.txt';
OrbitLabReport.Precision = 16;
OrbitLabReport.WriteHeaders = true;
OrbitLabReport.Add = {{{', '.join('LabSat.'+x for x in fields.split())}}};
BeginMissionSequence;
Propagate CoastProp(LabSat) {{{stop}, StopTolerance = 1e-8}};
"""
    if body!="Earth":
        script=f"Create CoordinateSystem {frame};\n{frame}.Origin = {body};\n{frame}.Axes = MJ2000Eq;\n"+script
    return exp,script


def xyz(p):
    return (p.x_km,p.y_km,p.z_km)


def velocity(p):
    return (p.vx_km_s,p.vy_km_s,p.vz_km_s)


async def simulate(q,runner):
    exp,script=compile_coast(q)
    output=await runner.execute(GmatExecutionRequest(compiled_script=script))
    points=output.trajectory.full
    first,last=points[0],points[-1]
    R=BODIES[q.body]["radiusKm"]
    floor=FLOOR[q.body]
    def alt(p):
        return math.hypot(*xyz(p))-R
    if abs(first.elapsed_secs)>.001 or any(y.elapsed_secs<=x.elapsed_secs for x,y in zip(points,points[1:])):
        raise RuntimeError("Invalid mission clock")
    if len(points)<2 or abs(alt(first)-q.height)>.001 or min(map(alt,points))<floor-.000001:
        raise RuntimeError("Trajectory outside model domain")
    h=alt(last)
    v=math.hypot(*velocity(last))
    vr=sum(x*y for x,y in zip(xyz(last),velocity(last)))/(R+h)
    capped=abs(last.elapsed_secs-q.duration)<.001
    title="Earth orbit"
    reason="Simultaneous gravity from Earth"+(" and the Moon" if q.moon else "")+(" and the Sun" if q.sun else "")+"."
    if not q.moon and not q.sun:
        reason="Gravity from Earth only."
    if q.peri is not None:
        if abs(h-floor)<.001 and q.peri<floor and vr<0:
            title="Entry interface" if floor else "First surface impact"
        elif abs(h-q.peri)<.001 and abs(vr)<.00001 and q.peri>=floor:
            title="Grazing" if q.peri==floor else "Near miss"
        elif capped:
            title="Time limit before closest approach"
        else:
            raise RuntimeError("Unverified terminal event")
        reason=(f"From apoapsis, predicted vacuum periapsis {q.peri:g} km. "
                f"Boundary {floor:g} km above a {R:g} km sphere. Radial speed {vr:.5f} km/s. "
                "No atmospheric flight, terrain, heating or survival prediction.")
    elif not capped:
        raise RuntimeError("Incomplete coast")
    elif q.percent is not None:
        energy=math.hypot(*velocity(first))**2/2-BODIES[q.body]["muKm3S2"]/(R+q.height)
        title="Escape trajectory" if energy>0 else "Bound orbit"
        if (energy>0)!=(q.percent>100):
            raise RuntimeError("Escape energy mismatch")
        reason=f"{q.percent:g}% of escape speed. Initial specific energy {energy:+.5f} km²/s² relative to {q.body} only."
    details=(f"{reason} {q.body} • {q.height:g} km start, {q.mass:g} kg, {q.inclination:g}° inclination, "
             f"{exp['epoch']['value']} UTC. Limit {q.duration:g} s. "
             f"Endpoint at {last.elapsed_secs:.3f} s • {h:.5f} km altitude • {v:.5f} km/s inertial. "
             "GMAT • spherical gravity, drag and radiation pressure off.")
    if q.peri is not None:
        details+=f" Starting tangential speed {math.hypot(*velocity(first)):.6f} km/s. First crossing uses a 0.1 m exterior guard."
    return dict(experiment=exp,script=script,trajectory=dict(points=[dict(asdict(p),altitude_km=alt(p)) for p in points]),
                beta=dict(title=title,details=details,settings=asdict(q),radialKmS=vr)),last


async def execute(q):
    path=resolve_gmat_console_path(get_settings().GMAT_PATH)
    runner=GmatRunner(GmatRunnerConfig(executable_path=Path(path) if path else None))
    if q==lunar.PROMPT:
        return await lunar.flyby(runner)
    result,end=await simulate(q,runner)
    if q.compare:
        control,other=await simulate(replace(q,moon=False,compare=False),runner)
        if abs(end.elapsed_secs-other.elapsed_secs)>1e-6 or result["trajectory"]["points"][0]!=control["trajectory"]["points"][0]:
            raise RuntimeError("Unverified matched runs")
        dr=math.dist(xyz(end),xyz(other))*1000
        dv=math.dist(velocity(end),velocity(other))*1000
        result["control"]=control
        result["beta"].update(title="With and without lunar gravity",positionDifferenceM=dr,velocityDifferenceMS=dv)
        result["beta"]["details"]=(f"Final position difference {dr:.4g} m and velocity difference {dv:.4g} m/s. "
             "Blue includes lunar gravity. Dashed orange omits it. Tracks may overlap at this scale. "
             +result["beta"]["details"])
    return result

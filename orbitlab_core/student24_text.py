"""Round-trip the explicitly standardised classroom request format. No arbitrary free-text fallback."""
import re
from orbitlab_core.student24_contract import StudentRequest
OPS={
 "ground_track":("plot the ground track","show altitude, speed and ground track","trace the orbit on a map","draw the ground path"),
 "compare_gravity":("compare ideal gravity with J2","compare point-mass and J2 gravity","show the difference caused by Earth’s bulge","compare the two trajectories with and without J2"),
 "sweep_altitude":("sweep circular altitudes","compare periods and speeds at several heights","make an altitude sweep","vary the circular altitude"),
 "phase_rendezvous":("compute a coplanar phasing rendezvous","work out a two-impulse phasing manoeuvre","close the phase gap in a circular orbit","plan an ideal same-orbit rendezvous"),
 "finite_thrust":("simulate a finite burn","run a constant-thrust arc","show the mass and trajectory during a finite burn","model a timed low-thrust burn"),
 "lambert":("solve a zero-revolution Lambert problem","find the two-body transfer between these positions","calculate the endpoint velocities for a Lambert arc","solve the single-arc transfer"),
 "guided_mission":("open the guided transfer lesson","walk me through an ideal transfer","show the classroom transfer lesson","work through the simplified transfer example"),
 "multiple_satellites":("track two spacecraft together","compare two satellite tracks","show both spacecraft on the same clock","propagate a small constellation"),
 "fit_positions":("fit the attached positions","estimate the orbit from the position observations","fit an orbit and report the residuals","estimate the initial state from Cartesian tracking"),
 "import_tle":("propagate my TLE","import the two-line elements","open the TLE and compute its trajectory","use the attached element set"),
 "reopen_mission":("reopen my saved mission","rerun the saved scenario unchanged","repeat the saved mission as stored","load and run the named mission"),
}
FIELDS={
    "altitudeKm":("altitude","km"),"inclinationDeg":("inclination","deg"),"phaseDeg":("starting phase","deg"),"raanDeg":("RAAN","deg"),
    "durationS":("duration","s"),"sampleS":("sample interval","s"),"greenwichAtStartDeg":("Greenwich angle at start","deg"),
    "targetAheadDeg":("target ahead by","deg"),"phasingLaps":("phasing laps",""),"startS":("burn starts at","s"),
    "burnS":("burn lasts","s"),"thrustN":("thrust","N"),"dryMassKg":("dry mass","kg"),"fuelKg":("propellant","kg"),
    "ispS":("specific impulse","s"),"direction":("thrust direction",""),"timeOfFlightS":("flight time","s"),
    "branch":("branch",""),"destination":("destination",""),"startingAltitudeKm":("Earth parking altitude","km"),"show":("focus",""),
    "observationSet":("position dataset",""),"elementSet":("element set",""),"savedName":("saved mission","")}
SHOW={"phases":"mission phases","flight_time":"flight time","departure_speed":"departure speed"}
keys={v[0].casefold():k for k,v in FIELDS.items()}
def _num(x):return format(x,'.12g') if isinstance(x,(int,float)) else str(x)
def clause(k,v):
    name,unit=FIELDS[k]
    if k=="show":v=SHOW[v]
    return f"{name}: {_num(v)}"+(" "+unit if unit else "")
def orbit_text(o):
    return ", ".join(clause(k,v) for k,v in o.items())
def format_request(req,style=0,reverse=False):
    t=req["task"];op=t["op"];args=[]
    for k,v in t.items():
        if k in ("op","models","revolutions","frame","measurement"):continue
        if k=="orbit":args.append("circular Earth orbit ("+orbit_text(v)+")")
        elif k=="satellites":
            for n,o in v.items():args.append("spacecraft "+n+" ("+orbit_text(o)+")")
        elif k in ("r1Km","r2Km"):args.append(("initial position" if k=="r1Km" else "final position")+": ["+", ".join(_num(x) for x in v)+"] km")
        elif k=="altitudesKm":args.append("circular altitudes: "+", ".join(_num(x) for x in v)+" km")
        else:args.append(clause(k,v))
    if reverse:args.reverse()
    return "Student lab: "+OPS[op][style%len(OPS[op])]+". "+"; ".join(args)+"."
def number(s):
    if not re.fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[Ee][+-]?[0-9]+)?",s):raise ValueError("invalid decimal")
    return float(s)
def field(c):
    s,v=c.split(":",1); k=keys[s.strip().casefold()]; v=v.strip();unit=FIELDS[k][1]
    if k=="show":return k,{v:k for k,v in SHOW.items()}[v]
    if unit:
        a,u=v.split()
        if u.casefold()!=unit.casefold():raise ValueError("wrong unit for "+s)
        return k,number(a)
    if k=="phasingLaps":return k,int(v)
    return k,v
def unique_pairs(pairs):
    d={}
    for k,v in pairs:
        if k in d:raise ValueError("duplicate field: "+k)
        d[k]=v
    return d
def parse(text):
    if not isinstance(text,str) or len(text)>4500:raise ValueError("invalid text")
    m=re.fullmatch(r"\s*Student lab:\s*(.*?)\.\s+(.+?)\.?\s*",text,re.I)
    if not m:raise ValueError("use the Student lab: action. parameters. format")
    op=next((op for op,forms in OPS.items() if m[1].casefold() in [x.casefold() for x in forms]),None)
    if not op:raise ValueError("unsupported student task")
    pairs=[("op",op)]; satellites=[]
    try:
        for raw in m[2].split(";"):
            c=raw.strip()
            orbit=re.fullmatch(r"(circular Earth orbit|spacecraft ([A-Za-z][A-Za-z0-9 _-]{0,47}))\s*\((.+)\)",c,re.I)
            if orbit:
                v=unique_pairs(field(a) for a in orbit[3].split(","))
                if orbit[2]:satellites.append((orbit[2].strip(),v))
                else:pairs.append(("orbit",v))
                continue
            v=c.split(":",1)
            if len(v)==2 and v[0].lower() in ("initial position","final position","circular altitudes"):
                key={"initial position":"r1Km","final position":"r2Km","circular altitudes":"altitudesKm"}[v[0].lower()]
                if not v[1].strip().lower().endswith(" km"):raise ValueError("state vectors require km")
                rawnums=v[1].strip()[:-3].strip()
                if key!="altitudesKm":
                    if not(rawnums.startswith("[") and rawnums.endswith("]")):raise ValueError("vector needs brackets")
                    rawnums=rawnums[1:-1]
                pairs.append((key,[number(a.strip()) for a in rawnums.split(",")]))
            else:pairs.append(field(c))
        if satellites:pairs.append(("satellites",unique_pairs(satellites)))
        if op=="compare_gravity":pairs.append(("models",["point_mass","J2"]))
        if op=="lambert":pairs.append(("revolutions",0))
        if op=="fit_positions":pairs+= [("frame","EarthMJ2000Eq"),("measurement","position_km")]
        out={"version":"student-1","task":unique_pairs(pairs)}
        return StudentRequest.model_validate(out).model_dump(mode="json")
    except (KeyError,IndexError) as e:raise ValueError("unknown or incomplete classroom field") from e


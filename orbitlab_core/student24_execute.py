"""Apply validated student task labels; all file inputs are supplied as data, never user filesystem paths."""
from __future__ import annotations
from dataclasses import asdict
import json, re, tempfile
from pathlib import Path
from orbitlab_core.ast.models import OrbitLabExperiment
from orbitlab_core.ast.validation import AstrodynamicValidator
from orbitlab_core.compiler.generator import GmatScriptCompiler, event_report_filename, ephemeris_filename
from orbitlab_core.student24_contract import StudentRequest
from orbitlab_core.student24_physics import taught

def _tle(t):
    if not isinstance(t,list) or len(t)!=2 or not all(isinstance(v,str) for v in t): raise ValueError("supply two TLE lines")
    one,two=t
    for j,line in enumerate(t,1):
        if len(line)!=69 or not re.fullmatch(r"[A-Z0-9 +.-]+",line) or not line.startswith(str(j)+" ") or not line[-1].isdigit(): raise ValueError("invalid fixed-width TLE")
        if (sum(int(c) for c in line[:68] if c.isdigit())+line[:68].count("-"))%10!=int(line[68]):raise ValueError("bad TLE checksum")
    if not one[2:7].isdigit() or one[2:7]!=two[2:7]:raise ValueError("TLE catalogue number mismatch")
    return one,two
def _safe_snapshot(x):
    # A saved record is a strict local JSON object, not an arbitrary GMAT script.
    if isinstance(x,dict):
        for k,v in x.items():_safe_snapshot(k);_safe_snapshot(v)
    elif isinstance(x,list):
        for v in x:_safe_snapshot(v)
    elif isinstance(x,str) and (len(x)>500 or any(ord(c)<32 for c in x) or any(c in x for c in "';{}\\\\/")):
        raise ValueError("unsupported characters in saved mission")
def compile_exp(raw):
    _safe_snapshot(raw)
    exp=OrbitLabExperiment.model_validate(raw)
    chk=AstrodynamicValidator.validate(exp)
    if not chk.is_valid:raise ValueError("; ".join(map(str,chk.errors)))
    return exp,GmatScriptCompiler().compile_to_string(exp,telemetry_filepath="telemetry.txt")
def make_tle_script(t,doc,input_path):
    one,two=_tle(doc)
    # Only a server-created temporary path, never the supplied resource ID or a user path, is interpolated.
    fp=str(input_path.resolve()).replace("\\","/")
    if "'" in fp or "\n" in fp:raise ValueError("unsupported temporary folder")
    attrs="ElapsedSecs EarthMJ2000Eq.X EarthMJ2000Eq.Y EarthMJ2000Eq.Z EarthMJ2000Eq.VX EarthMJ2000Eq.VY EarthMJ2000Eq.VZ Earth.SMA Earth.ECC INC Earth.Altitude".split()
    return "\n".join(["Create Spacecraft TleSat;",f"TleSat.EphemerisName = '{fp}';",f"TleSat.Id = '{one[2:7]}';","Create Propagator TProp;","TProp.Type = SPICESGP4;",f"TProp.InitialStepSize = {t.sampleS};","Create ReportFile TLog;","TLog.Filename = 'telemetry.txt';","TLog.Precision = 14;","TLog.WriteHeaders = true;","TLog.Add = {"+", ".join("TleSat."+x for x in attrs)+"};","BeginMissionSequence;",f"Propagate TProp(TleSat) {{TleSat.ElapsedSecs = {t.durationS}}};"])
async def run_existing(raw,runner):
    from orbitlab_simulation_engine import GmatExecutionRequest
    exp,script=compile_exp(raw)
    extra=[]
    for e in (getattr(exp,"events",[]) or []):extra.append(event_report_filename(e.type,e.id))
    outputs=getattr(exp,"outputs",None)
    if outputs and getattr(outputs,"ephemerisFormat",None):extra.append(ephemeris_filename(outputs.ephemerisFormat))
    result=await runner.execute(GmatExecutionRequest(compiled_script=script,extra_report_filenames=tuple(extra)))
    p=result.trajectory.full
    return {"model":"GMAT", "experiment":raw, "first":asdict(p[0]),"last":asdict(p[-1]),
            "samples":len(p),"reports":result.extra_reports,
            "columns":["time_s","altitude_km","eccentricity"],
            "rows":[[u.elapsed_secs,u.altitude_km,u.eccentricity] for u in result.trajectory.visualization]}
async def execute(body,resources=None,runner=None):
    req=StudentRequest.model_validate(body);t=req.task;ctx=resources or {}
    if not isinstance(ctx,dict) or set(ctx)-{"observations","tle","missions"}:raise ValueError("unknown resource collection")
    if t.op not in ("import_tle","reopen_mission"):return taught(t,ctx)
    from orbitlab_simulation_engine import GmatRunner,GmatExecutionRequest
    if runner is None:runner=GmatRunner()
    if t.op=="reopen_mission":
        if t.savedName not in ctx.get("missions",{}):raise ValueError("provide the named saved mission; no placeholder orbit will be generated")
        raw=ctx["missions"][t.savedName]
        # Accept complete lab snapshots only. Never silently discard unknown
        # settings or restore parameters from defaults on a partial upload.
        exp,_=compile_exp(raw)
        if exp.model_dump(mode="json",exclude_none=True)!=raw:
            raise ValueError("Use the complete mission.json saved by Student lab")
        if (exp.centralBody!="Earth" or exp.propagation.stopCondition.type!="ElapsedSeconds"
                or exp.propagation.stopCondition.value>86400 or exp.propagation.stepSizeSecs<10
                or (exp.outputs and exp.outputs.ephemerisFormat not in (None,"STK"))):
            raise ValueError("Use an Earth lab snapshot of at most 24 hours with supported outputs")
        return await run_existing(raw,runner)
    if t.elementSet not in ctx.get("tle",{}):raise ValueError("provide the two lines of the named TLE")
    one,two=_tle(ctx["tle"][t.elementSet])
    with tempfile.TemporaryDirectory(prefix="orbitlab-school-tle-") as td:
        p=Path(td)/"elements.txt"
        p.write_text("ClassTLE\n"+one+"\n"+two+"\n",encoding="ascii")
        script=make_tle_script(t,[one,two],p)
        result=await runner.execute(GmatExecutionRequest(compiled_script=script))
        pts=result.trajectory.full
        # GMAT ElapsedSecs includes the offset from its default spacecraft epoch.
        rows=[[u.elapsed_secs-pts[0].elapsed_secs,u.x_km,u.y_km,u.z_km] for u in pts]
        if abs(rows[-1][0]-t.durationS)>.01 or any(abs(r[0]-i*t.sampleS)>.01 for i,r in enumerate(rows[:-1])):
            raise ValueError("GMAT did not return the requested TLE time grid")
        return {"model":"GMAT SPICESGP4; seconds from first TLE state","catalogue":one[2:7],
                "epochYYDDD":one[18:32],"sample_s":t.sampleS,"columns":["time_s","x_km","y_km","z_km"],"rows":rows}


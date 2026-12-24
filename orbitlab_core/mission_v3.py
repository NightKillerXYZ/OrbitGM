"""Versioned model boundary. Never treat a requested encounter as an orbit."""
from typing import Literal,Annotated,Union
from pydantic import BaseModel,ConfigDict,Field,TypeAdapter,model_validator
from orbitlab_core.ast.models import OrbitLabExperiment
from orbitlab_core.ast.validation import AstrodynamicValidator,normalize_point_masses
from orbitlab_core.compiler.generator import GmatScriptCompiler
from pathlib import Path
import json,re
ROOT=Path(__file__).resolve().parents[1]
DEST=Literal['Moon','Mercury','Venus','Mars','Jupiter','Saturn','Uranus','Neptune']
DATES={b:json.loads((ROOT/'solutions'/f'{b}.verified.json').read_text())['epoch'] for b in DEST.__args__}
SYSTEM="""OrbitLab v3.0. Return exactly one JSON object with version "3.0". For a local orbit return kind "orbit", gravity "single" or "third_body" according to pointMasses, and experiment (OrbitLabExperiment 1.0/1.1). One centralBody, only external perturbers in pointMasses. For Earth departure return kind "flyby", origin "Earth", destination, departureUTC (YYYY-MM-DD or null for selected preset), preset (boolean), mass (null or {value,unit} kg or g), parking (null or {value,unit} km or m), report (summary, speed, time, altitude or distance), and phases (references Earth then Sun for planets then destination, Earth then Moon for lunar). Never calculate a trajectory. If unsupported or incomplete return kind "clarify", destination or null and reason (choose_encounter, departure, capture, landing, return, assist, constraints, destination). Do not treat capture as a flyby. Preserve explicit values. Available departure dates at 00:00 UTC with 400 km circular parking: """+json.dumps(DATES)
class Strict(BaseModel):
    model_config=ConfigDict(extra='forbid',allow_inf_nan=False)
    version:Literal['3.0']
class Orbit(Strict):
    kind:Literal['orbit']
    gravity:Literal['single','third_body']
    experiment:OrbitLabExperiment
    @model_validator(mode='after')
    def check(self):
        e=self.experiment
        pm=e.forceModel.pointMasses
        if normalize_point_masses(e.centralBody,pm,True)[0]!=pm or bool(pm)!=(self.gravity=='third_body'):
            raise ValueError('gravity mismatch')
        v=AstrodynamicValidator.validate(e)
        if not v.is_valid:raise ValueError(str(v.errors))
        GmatScriptCompiler().compile_to_string(e)
        return self
class Quantity(BaseModel):
    model_config=ConfigDict(extra='forbid',allow_inf_nan=False)
    value:float=Field(gt=0,strict=True)
    unit:Literal['kg','g','km','m']
class Flyby(Strict):
    kind:Literal['flyby']
    origin:Literal['Earth']
    destination:DEST
    phases:list[str]
    departureUTC:str|None
    preset:bool
    mass:Quantity|None
    parking:Quantity|None
    report:Literal['summary','speed','time','altitude','distance']
    def kg(self):
        return 500 if self.mass is None else self.mass.value/(1000 if self.mass.unit=='g' else 1)
    @model_validator(mode='after')
    def check(self):
        if self.phases!=phases(self.destination):raise ValueError('invalid references')
        if self.departureUTC!=DATES[self.destination] and not (self.preset and self.departureUTC is None):raise ValueError('departure')
        if self.mass and (self.mass.unit not in ('kg','g') or not 1<=self.kg()):raise ValueError('mass')
        if self.parking and self.parking.value!={'km':400,'m':400000}.get(self.parking.unit):raise ValueError('parking')
        return self
class Clarify(Strict):
    kind:Literal['clarify']
    destination:DEST|None
    reason:Literal['choose_encounter','departure','capture','landing','return','assist','constraints','destination']
Adapter=TypeAdapter(Annotated[Union[Orbit,Flyby,Clarify],Field(discriminator='kind')])
def phases(b):return ['Earth']+([] if b=='Moon' else ['Sun'])+[b]
def interpret(raw,prompt=None):
    obj=Adapter.validate_json(raw)
    if isinstance(obj,Orbit):
        from phase3_ai_interpreter.interpreter.json_interpreter import JsonExperimentInterpreter
        payload=json.loads(raw)['experiment']
        result=JsonExperimentInterpreter().interpret(json.dumps(payload))
        if not result.success:raise ValueError(str(result.errors))
        if prompt:
            from orbitlab_backend.frontstep.verify import verify_experiment
            from orbitlab_backend.frontstep.demo import demo_build_experiment
            if payload!=canonical(prompt):raise ValueError('canonical Experiment mismatch')
    elif prompt and parse(prompt)!=obj:raise ValueError('request mismatch')
    return obj

def parse(text):
    t=' '.join(text.lower().replace('→',' to ').replace('–',' to ').split()).strip(' .?!')
    names=[b for b in DATES if re.search(r'\b'+b.lower()+r'\b',t)]
    if re.search(r'\blunar\b',t) and 'Moon' not in names:names.append('Moon')
    if not re.search(r'\b(flyby|fly by|fly past|encounter|swingby|journey|visit|capture|orbit insertion|landing|touchdown|return|round trip|slingshot|land|assist|transfer to|travel to|go to)\b|earth(?: orbit)? to ',t):return
    if not names and not re.search(r'\b(flyby|fly past|encounter|earth to|pluto)\b',t):return
    b=names[0] if len(names)==1 else None
    def ask(reason):return Clarify(version='3.0',kind='clarify',destination=b,reason=reason)
    if not b:return ask('destination')
    for word,reason in [(r'capture|orbit insertion|enter orbit|orbit around','capture'),(r'land|touchdown','landing'),(r'return|round trip','return'),(r'assist|slingshot','assist')]:
        if re.search(word,t):return ask(reason)
    if not re.search(r'\b(flyby|fly by|fly past|encounter)\b',t):return ask('choose_encounter')
    preset=bool(re.search(r'\bpreset\b',t))
    dates=re.findall(r'\b\d{4}-\d\d-\d\d\b',t)
    if len(dates)>1 or (dates and dates[0]!=DATES[b]) or (not dates and not preset):return ask('departure')
    t=re.sub(r'\bearth-to-(?=[a-z])','earth to ',t)
    # Accept only reviewed sentence constituents. No numeric or negative leftovers.
    dest=r'(?:the )?'+('(?:moon|lunar)' if b=='Moon' else b.lower())
    routes=[r'(?:from )?earth(?: orbit)? to '+dest+r' (?:flyby|encounter)',
            r'(?:a )?(?:flyby of|encounter with|fly past|fly by) '+dest+r' from earth(?: orbit)?',
            r'(?:a )?'+dest+r' (?:flyby|encounter) from earth(?: orbit)?',
            r'from earth(?: orbit)? (?:fly past|fly by|encounter) '+dest,
            r'from earth(?: orbit)? to '+dest+r' for a flyby']
    t=re.sub(r'^(?:please )?(?:(?:run|show|simulate|model|plan|plot|use|try|trace|calculate|send|give me|can you simulate) )?(?:the |an |a )?(?:verified |reviewed )?(?:preset )?(?:probe |spacecraft )?','',t)
    route=re.match('(?:'+'|'.join(routes)+r')\b',t)
    if not route:return ask('constraints')
    rest=t[route.end():].strip(' ,;')
    # Split a continuous date / mass / parking phrase without discarding qualifiers.
    rest=re.sub(r'(?<=\d) (?=with (?:a )?\d)',', ',rest)
    rest=re.sub(r'(?<=\w) (?=from (?:a )?\d+ ?(?:km|m)\b)',', ',rest)
    mass=parking=None
    report='summary'
    for part in re.split(r'[,;]\s*',rest):
        if part in ('','preset','verified preset','use the preset','use preset','reviewed preset'):continue
        if re.fullmatch(r'(?:(?:on|depart|departing|launch|leave earth|departure|depart on) )?\d{4}-\d\d-\d\d(?: 00:00 utc| utc)?',part):continue
        m=re.fullmatch(r'(?:with |mass |dry mass |with a |use |spacecraft mass )?(\d+(?:\.\d+)?(?:e\+?\d+)?) ?(kg|g)(?: dry mass| probe| spacecraft| satellite)?',part)
        if m and not mass:mass=dict(value=float(m[1]),unit=m[2]);continue
        m=re.fullmatch(r'(?:from |parking |start at |from a )?(\d+) ?(km|m)(?: circular)? (?:earth parking orbit|parking orbit|earth orbit|parking altitude)',part)
        if m and not parking:parking=dict(value=float(m[1]),unit=m[2]);continue
        m=re.fullmatch(r'(?:show|report|give|find|measure) (?:the )?(?:closest approach |relative |flyby )?(time|speed|distance|altitude)',part)
        if m and report=='summary':report=m[1];continue
        return ask('constraints')
    try:return Flyby(version='3.0',kind='flyby',origin='Earth',destination=b,departureUTC=dates[0] if dates else None,preset=preset,phases=phases(b),mass=mass,parking=parking,report=report)
    except ValueError:return ask('constraints')

def canonical(prompt):
    from orbitlab_backend.frontstep.demo import demo_build_experiment
    e=demo_build_experiment(prompt)
    fm=e['forceModel']
    fm['pointMasses']=normalize_point_masses(e['centralBody'],fm['pointMasses'],'point masses ' in prompt)[0]
    return e


def check_hosted_orbit(prompt):
    """Reject non-orbit input before charging. Use the same checks as the reply."""
    number = r'[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?'
    vector = r'\[' + ', '.join([number] * 3) + r'\]'
    cartesian = (r'Cartesian state: Initial state: r = ' + vector + r' km; v = '
                 + vector + r' km/s in Cartesian coordinates')
    keplerian = (r'semi-major axis ' + number + r' km and eccentricity ' + number
                 + r', inclination ' + number + r' degrees, RAAN ' + number
                 + r' degrees, argument of periapsis ' + number
                 + r' degrees, and true anomaly ' + number + r' degrees')
    base = (r'Configure experiment \w+ for \w+, dry mass ' + number
            + r' kg, in a \w+ orbit with (?:' + cartesian + '|' + keplerian
            + r'); propagate for ' + number + r' (?:seconds|hours|days|orbital periods)'
            + r' using integrator (?:RungeKutta89|PrinceDormand78)\.')
    if not re.match(base, prompt):
        raise ValueError("Expected a prepared orbit with supported propagation")
    if re.search(r'\b(?:fly[- ]?by|encounter|capture|landing|interplanetary)\b', prompt.split(', dry mass ', 1)[1], re.I):
        raise ValueError("Transfer requests are local")
    interpret(json.dumps(orbit_request(prompt)), prompt)


def orbit_request(prompt):
    e=canonical(prompt)
    return dict(version='3.0',kind='orbit',gravity='third_body' if e['forceModel']['pointMasses'] else 'single',experiment=e)



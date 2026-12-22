"""Sparse, text-only constraints. Never infer requested values from an Experiment."""
import math
import re
from .conversions import convert_au_to_km

NUMBER = r"[+-]?(?:\d+(?:\.\d+)?|\.\d+)(?:[Ee][+-]?\d+)?"
BODY = r"Earth|Moon|Luna|Mars|Mercury|Venus|Jupiter|Saturn|Uranus|Neptune|Sun"
ANGLE_KEYS = ("inclinationDeg", "raanDeg", "argumentOfPeriapsisDeg", "trueAnomalyDeg")


def _one(values, label):
    unique = set(values)
    if len(unique) > 1:
        raise ValueError("one consistent " + label)
    return next(iter(unique), None)


def _name(text, patterns, label):
    found = []
    for pattern in patterns:
        for m in re.finditer(pattern + r"""(?:["“']([^"”'\n]+)["”']|([A-Za-z][\w-]*))""", text, re.I):
            value = m[1] or m[2]
            if not m[1] and value.lower() in {"a","an","the","in","for","configuration","name","named","is","with","at","around","has","orbit","and","using","should","mass","called","dry","that","to","of","data","weighs","on","from","which","will","only","needs","as","must","json"}:
                continue
            if not re.fullmatch("[A-Za-z][A-Za-z0-9_]{0,29}", value):
                raise ValueError(label+" starting with a letter, using up to 30 letters, digits or underscores")
            found.append(value)
    return _one(found,label)


def stated(text):
    text = re.sub(r"(?<=\d),(?=\d{3}(?:,\d{3})*(?:\.\d+)?\s*(?:kg|kilograms?|km)\b)", "", text, flags=re.I)
    exp = _name(text, [
        r"\b(?:experimentName|experiment label|case name|experiment name)\s*(?:is|=|:)?\s*(?=[\"“])",
        r"\buse\s+(?=[\"“][^\"”]+[\"”] as the experiment name)",
        r"\b(?:experiment (?:called|named)|for the experiment use)\s+",
        r"\b(?:name (?:the |this )?experiment|experimentName|experiment name|call (?:this|the) (?:run|experiment)|lab submission for)\s*[:=]?\s+",
        r"\b(?:make|configure|create|use|set up)(?: an?)? experiment (?!definition\b|label\b)(?:called |named )?",
        r'\b(?:experiment|run)\s*:?\s*(?=["“])',
        r"\b(?:experiment|case)\s+(?!object\b|representation\b|definition\b)(?=[A-Za-z][\w]*\s+for\s+[A-Za-z])",
        r"\bworking on (?=\w+ with spacecraft )",
    ],"experiment name")
    sc = _name(text, [
        r"\b(?:spacecraft|vehicle|satellite) (?:label|identifier)\s*(?:is|=|:)?\s+",
        r"(?=[\"“][^\"”]+[\"”] as the (?:spacecraft|vehicle) (?:name|identifier))",
        r"\b(?:vehicle|spacecraft|satellite) is (?:already )?named\s+",
        r"\b(?:vehicle|spacecraft|satellite)\s+(?:name|named|called|id)\s*[:=]?\s+",
        r'\b(?:vehicle|spacecraft|satellite)\s*:?\s*(?:is\s+)?(?=["“])',
        r"\b(?:vehicle|spacecraft|satellite|for)\s+(?=SC_)",
        r"\b(?:case|experiment)\s+\w+\s+for\s+(?=\w+,\s*dry mass)",
        r"\bname (?:the |this )?(?:spacecraft|satellite|vehicle)\s+",
    ],"spacecraft name")
    masses=[]
    unqualified=[]
    for m in re.finditer(r"(?<![\w.])("+NUMBER+r")\s*(?:kg|kilograms?)\b", text, re.I):
        left,right=text[:m.start()],text[m.end():]
        dry = re.search(r"\b(?:dry\s*mass(?:kg)?|mass without propellant)\s*(?:is|of|comes to|=|:)?\s*$",left,re.I) or re.match(r"\s*(?:(?:as|for) (?:the )?(?:vehicle )?)?dry\s*mass",right,re.I)
        if dry:
            masses.append(float(m[1]))
        elif not (re.search(r"\b(?:fuel|propellant|wet mass|payload|tank)\s*(?:mass|of|is|=|:)?\s*$",left,re.I)
                  or re.match(r"\s*(?:of )?(?:fuel|propellant|payload|wet mass)\b",right,re.I)):
            unqualified.append(float(m[1]))
    masses.extend(float(x) for x in re.findall(r"\bdry mass in kilograms\s*[:=]\s*("+NUMBER+")",text,re.I))
    masses.extend(float(x) for x in re.findall(r"\bdryMassKg\s*(?:to|is|:|=)\s*("+NUMBER+")",text,re.I))
    mass = _one(masses + unqualified,"dry mass in kg")
    if mass is None and re.search(r"\b(?:kg|kilograms?)\b",text,re.I):
        raise ValueError("spacecraft dry mass separately from fuel or payload mass")
    durations=[float(v)*{"s":1,"m":60,"h":3600,"d":86400}[unit[0].lower()]
               for v,unit in re.findall(r"\bfor\s+("+NUMBER+r")\s*(?:elapsed\s+)?(seconds?|minutes?|hours?|days?)\b",text,re.I)]
    _one(durations,"mission duration")
    bodies=[]
    for pattern in (r"\b(?:around|orbiting|state is about|central body (?:is|to)|primary body:)\s+(?:the )?("+BODY+r")\b",
                    r"\b("+BODY+r")\s+as (?:the )?(?:central|primary) body\b",
                    r"\b("+BODY+r")[- ]cent(?:ered|red)\b",
                    r"\b("+BODY+r")(?:[- ]cent(?:er|re)ed)?\s+orbit(?:er)?\b"):
        for b in re.findall(pattern,text,re.I):
            bodies.append("Moon" if b.lower()=="luna" else b.capitalize())
    for adjective,body in (("lunar","Moon"),("martian","Mars")):
        if re.search(r"\b"+adjective+r" orbit\b",text,re.I):
            bodies.append(body)
    if not bodies:
        bodies=["Moon" if b.lower()=="luna" else b.capitalize() for b in re.findall(r"\b("+BODY+r")MJ2000(?:Eq|Ec)\b",text,re.I)]
    sizes=re.findall(r"\b(?:semi[- ]?major axis|sma|a\s*=)\s*(?:of|is|=|:)?\s*("+NUMBER+r")\s*(km|m|au|kilomet(?:er|re)s?|met(?:er|re)s?)\b",text,re.I)
    sma=_one([convert_au_to_km(float(v)) if u.lower()=="au" else float(v)/(1000 if u.lower().startswith("m") else 1)
              for v,u in sizes],"semi-major axis")
    initial=re.sub(r"\btarget(?:[- ]orbit)? eccentricity\b","",text,flags=re.I)
    ecc=_one([float(v) for v in re.findall(r"\b(?:eccentricity|e\b)\s*(?:of|is|=|:)?\s*("+NUMBER+r")(?![\w])",initial,re.I)],"eccentricity")
    facts=dict(experimentName=exp,spacecraftName=sc,dryMassKg=mass,centralBody=_one(bodies,"central body"),
               semiMajorAxisKm=sma,eccentricity=ecc)
    group=re.search(r"\(\s*i,\s*RAAN,\s*argument of peri(?:gee|apsis),\s*true anomaly\)\s*=\s*\(([^)]+)\)\s*degrees",text,re.I)
    angles=group[1].split(",") if group else []
    if group and (len(angles)!=4 or not all(re.fullmatch(NUMBER,x.strip()) for x in angles)):
        raise ValueError("four numeric orbit angles")
    for i,pattern in enumerate((r"inclination|inclined|tilt(?:ed| it)?|i",r"RAAN|ascending node",
                                r"argument of peri(?:apsis|gee|center|centre)|periapsis argument|aop",r"true[- ]anomaly|anomaly \(true\)")):
        values=[float(angles[i])] if group else []
        for m in re.finditer(r"\b(?:"+pattern+r")\b(?:\s+angle)?\s*(?:of|is|at|=|:)?\s*("+NUMBER+r")\s*(degrees?\b|deg\b|°|rad(?:ians?)?\b)",text,re.I):
            values.append(math.degrees(float(m[1])) if m[2].lower().startswith("rad") else float(m[1]))
        facts[ANGLE_KEYS[i]]=_one(values,ANGLE_KEYS[i])
    return {k:v for k,v in facts.items() if v is not None}


def unsupported(text):
    for pattern,topic in (
        (r"\b(?:TLE|two-line elements|saved mission|saved scenario)\b","import or reopen a file"),
        (r"\b(?:lambert|rendezvous|phasing maneuver|orbit fitting|fit (?:an |the )?orbit|constellation|two satellites|multiple spacecraft)\b","specialised orbit exercise"),
        (r"\b(?:finite[- ](?:duration )?(?:thrust|burn)|steady thrust|\d+\s*newtons?\b|thrust of)\b","finite thrust"),
        (r"\b(?:ground track|parameter sweep|sweep (?:circular |the )?altitude|compare two runs|compare (?:ideal|point.mass) gravity)\b","plots or comparisons"),
        (r"\bguided (?:moon|mars|lunar|transfer)\b","guided transfers"),
    ):
        if re.search(pattern,text,re.I):
            return f"Use Student lab for {topic}. Chat accepts a single Experiment."
    return None

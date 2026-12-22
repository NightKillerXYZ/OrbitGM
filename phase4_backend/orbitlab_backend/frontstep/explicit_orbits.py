"""Conservative extraction of explicit orbit constraints from user text."""
import re

N = r"([+-]?(?:\d+(?:\.\d*)?|\.\d+))"
U = r"(km|kilomet(?:er|re)s?|miles?|met(?:er|re)s?)"

def explicit_apsides(text):
    radii=re.search(r"\bRp\s*=?\s*"+N+r"\s*km[,\s]+Ra\s*=?\s*"+N+r"\s*km\b",text,re.I)
    if radii:
        return dict(kind="apoPeriRadii",periapsisRadius=float(radii[1]),apoapsisRadius=float(radii[2])),None
    pair=re.search(r"\bapsis radii\s*\(low,\s*high\)\s*=\s*\("+N+r",\s*"+N+r"\)\s*km\b",text,re.I)
    if pair:
        return dict(kind="apoPeriRadii",periapsisRadius=float(pair[1]),apoapsisRadius=float(pair[2])),None
    items=[]
    for name in (r"(?:periapsis|perigee|closest(?:\s+point)?|lowest(?:\s+point)?)", r"(?:apoapsis|apogee|farthest(?:\s+point)?|highest(?:\s+point)?)"):
        m=re.search(r"\b"+name+r"\b\s*(?:(altitude|height|radius)(?:\s+from\s+(?:the\s+)?cent(?:er|re))?\s*)?(?:(?:it\s+goes\s+|it\s+)?(?:should\s+be|is|at|of)\s+|make\s+it\s+|be\s+|=\s*)?"+N+r"\s*"+U+r"(?:\s*(above\s+(?:the\s+)?(?:surface|ground|earth)|up\b|from\s+(?:the\s+)?cent(?:er|re)))?",text,re.I)
        if not m:
            # Reverse wording: "7000 km at periapsis", provided a shared
            # radius/altitude qualifier elsewhere disambiguates the pair.
            reverse=re.search(N+r"\s*"+U+r"\s+at\s+(?:its\s+)?"+name+r"\b",text,re.I)
            if reverse and not re.search(r"\b(?:hohmann|transfer)\b", text[max(0,text.rfind(".",0,reverse.start())+1):reverse.start()],re.I):
                v,u=reverse.groups(); u=u.lower()
                scale=1.609344 if u.startswith("mile") else .001 if u in ("m","meter","meters","metre","metres") else 1
                items.append((float(v)*scale,None)); continue
            items.append(None)
            continue
        kind,v,u,suffix=m.groups()
        kind="alt" if (kind and kind.lower() in ("altitude","height")) or (suffix and (suffix.lower().startswith("above") or suffix.lower()=="up")) else "radius" if (kind and kind.lower()=="radius") or (suffix and suffix.lower().startswith("from")) else None
        u=u.lower()
        scale=1.609344 if u.startswith("mile") else .001 if u in ("m","meter","meters","metre","metres") else 1
        items.append((float(v)*scale,kind))
    if items[0] is None and items[1] is not None:
        low=re.search(r"\b(?:comes|gets)\s+down\s+to\s+"+N+r"\s*"+U+r"\s+above\s+(?:the\s+)?(?:surface|ground|earth)\b",text,re.I)
        if low:
            value,unit=low.groups(); unit=unit.lower()
            scale=1.609344 if unit.startswith("mile") else .001 if unit in ("m","meter","meters","metre","metres") else 1
            items[0]=(float(value)*scale,"alt")
    if not any(items): return None,None
    if not all(items):
        em=re.search(r"\b(?:eccentricity|e)\b\s*(?:=|of)?\s*([+-]?(?:\d+(?:\.\d*)?|\.\d+))",text,re.I)
        if items[0] and em and items[0][1]=="alt":
            e=float(em.group(1))
            if 0<=e<1: return {"kind":"periapsisAltitudeKm","value":items[0][0],"eccentricity":e},None
        return None,"both apsides, or a periapsis altitude and valid eccentricity"
    (p,pk),(a,ak)=items
    if pk is None and ak is None and re.search(r"\b(?:radius|radii)\s+(?:measured\s+)?from\s+(?:the\s+)?cent(?:er|re)\b",text,re.I): pk=ak="radius"
    if pk is None and ak is not None: pk=ak
    if ak is None and pk is not None: ak=pk
    if pk is None or ak is None or pk!=ak: return None,"clarify whether both apsides are altitudes or radii"
    if p<0 or a<p or (pk=="radius" and p<=0): return None,"apsis values and their ordering"
    em=re.search(r"\beccentricity\s*(?:=|of)?\s*([+-]?(?:\d+(?:\.\d*)?|\.\d+))",text,re.I)
    result={"kind":"apsisAltitudes","periapsisAltitude":p,"apoapsisAltitude":a} if pk=="alt" else {"kind":"apoPeriRadii","periapsisRadius":p,"apoapsisRadius":a}
    if em: result["declared_eccentricity"]=float(em.group(1))
    return result,None

def explicit_circular_altitude_above_body(text):
    """Recognize a body-qualified altitude directly in a circular-orbit clause."""
    body=r"(?:Earth|Moon|Mars|Mercury|Venus|Jupiter|Saturn|Uranus|Neptune|Sun)"
    pattern=(r"\bcircular\s+(?:(?P<orbit_body>"+body+r")\s+)?orbit\s+(?:at\s+)?"
             r"(?P<alt>\d+(?:\.\d+)?)\s*km\s+above\s+(?:the\s+)?(?P<surface_body>"+body+r")\b")
    matches=list(re.finditer(pattern,text,re.I))
    if not matches: return None,None
    values=[]
    for match in matches:
        orbit_body=match.group("orbit_body"); surface=match.group("surface_body").capitalize()
        if orbit_body and orbit_body.lower()!=surface.lower(): return None,"consistent orbit and altitude reference bodies"
        values.append((surface,float(match.group("alt"))))
    if len(set(values))!=1: return None,"one consistent circular orbit altitude and central body"
    return values[0],None

def explicit_cartesian(text):
    text=re.sub(r"\b(position|velocity)\s+(?:components\s+)?v?x,\s*v?y,\s*v?z\s*=",r"\1 =",text,flags=re.I)
    text=re.sub(r"\b([rv])\s*=\s*\(([^()]+)\)",r"\1=[\2]",text,flags=re.I)
    text=re.sub(r"\bcartesian (?:state|start)\s+(?=\[)", "Cartesian position ",text,flags=re.I)
    text=re.sub(r"(\bposition\s*\[[^]]+\]\s*(?:km|m))\s*,\s*(?=\[)",r"\1, velocity ",text,flags=re.I)
    text=re.sub(r"(?<![-\w])([rv])\s*(?=\[)",r"\1=",text,flags=re.I)
    # A LocalVNB burn's V= component is not an initial velocity.
    text=re.sub(r"\bV\s*=\s*"+N+r"\s*(?:km/s|m/s)", "", text,flags=re.I)
    text=re.sub(r"\b(position|velocity)\s+to\s+(?=\[)",r"\1 ",text,flags=re.I)
    if not re.search(r"\b(?:cartesian|position|velocity)\b|\b[rv]\s*=",text,re.I): return None,None
    number=r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?"
    vec=r"\[\s*("+number+r")\s*,\s*("+number+r")\s*,\s*("+number+r")\s*\]"
    pos=re.search(r"(?:\bposition|\br\s*=)\s*(?:=|:)?\s*"+vec+r"\s*(km|m)\b",text,re.I)
    vel=re.search(r"(?:\bvelocity|\bv\s*=)\s*(?:=|:)?\s*"+vec+r"\s*(km/s|m/s)\b",text,re.I)
    if pos and vel:
        p=[float(pos.group(i))*(.001 if pos.group(4).lower()=="m" else 1) for i in range(1,4)]
        v=[float(vel.group(i))*(.001 if vel.group(4).lower()=="m/s" else 1) for i in range(1,4)]
        return dict(zip(("x","y","z","vx","vy","vz"),p+v)),None
    values={}
    for key in ("x","y","z","vx","vy","vz"):
        m=re.search(r"\b"+key+r"\s*(?:=|:)?\s*("+number+r")\s*(km/s|m/s|km|m)\b",text,re.I)
        if m:
            unit=m.group(2).lower()
            if (key.startswith("v") and unit not in ("km/s","m/s")) or (not key.startswith("v") and unit not in ("km","m")): return None,"Cartesian position and velocity units"
            values[key]=float(m.group(1))*(.001 if unit in ("m","m/s") else 1)
    if len(values)==6: return values,None
    if re.search(r"\bcartesian\b|\b(?:position|velocity)\s*(?:=|:)|\br\s*=|\bv\s*=",text,re.I): return None,"complete Cartesian position and velocity with units"
    return None,None

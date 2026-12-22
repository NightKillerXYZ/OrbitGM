"""Conservative, explicit user constraints for the front step."""
import re

def duration(text):
    # A burn epoch is not the requested propagation stop.
    text=re.sub(r"(?i)\bat elapsed mission time\b","at",text)
    text=re.sub(r"(?i)(\d)\s+elapsed\s+(?=seconds?|minutes?|hours?|days?)",r"\1 ",text)
    text=re.sub(r"(?i)\b(?:(?:full|complete)\s+)?orbit(?:al)? (?:laps?|periods?)\b","orbits",text)
    # A duration preceded by 'for' or 'total mission time' is distinct from 'at/after' burn times.
    n=r"(\d+(?:\.\d+)?|one|two|three|half)"
    u=r"(seconds?|minutes?|hours?|days?|orbital periods?|orbits?)"
    patterns=(r"\bfor\s+"+n+r"\s*"+u, r"\b(?:total mission time|mission time|duration)\s*(?:is|of|=)?\s*"+n+r"\s*"+u, r"\b(?:run|propagate)\s+"+n+r"\s*"+u, r"\b(?:whole|entire)\s+(?:run|mission)(?:\s*,[^.;]{0,100},)?\s+is\s+"+n+r"\s*"+u, r"\bmission\s+has\s+accumulated\s+"+n+r"\s*"+u+r"\s+total\b")
    patterns += (
        r"\b(?:set\s+the\s+)?(?:run|mission)\s+length\s+(?:to|is|of|=)\s*"+n+r"\s*"+u,
        r"\b(?:overall|whole|entire|total)\s+mission\s+lasts?\s+"+n+r"\s*"+u,
        r"\btotal\s+elapsed\s+time\s+limit\s+(?:is|of|=)\s*"+n+r"\s*"+u,
        r"\b(?:stop|end)\s+(?:at|after)\s+"+n+r"\s*(?:elapsed\s+)?"+u+r"(?:\s+total)?\b",
        r"\b(?:within|for)\s+(?:a\s+)?"+n+r"[- ]"+u+r"\s+(?:mission|partial\s+arc)\b",
        r"\b"+n+r"\s*"+u+r"\s+is\s+the\s+entire\s+(?:run|mission)\b",
        r"\b(?:simulate|propagate)\s+the\s+first\s+"+n+r"\s*"+u,
        r"\b(?:ground\s+)?contacts?\s+over\s+"+n+r"\s*"+u,
        r"\bwithin\s+(?:a\s+)?(?:run|mission)\s+of\s+"+n+r"\s*"+u,
        r"\bterminate\s+(?:the\s+)?mission\s+clock\s+at\s+"+n+r"\s*"+u,
    )
    patterns += (r"\bstop (?:the )?propagation after\s+"+n+r"\s*"+u,
                 r"\b(?:advance the orbit|end the run after|propagation stop point to|simulation should last|let it complete|propagation span of|terminate propagation at)\s+"+n+r"\s*"+u,
                 r"\bpropagation interval of\s+"+n+r"\s*"+u,
                 r",\s*"+n+r"\s*"+u+r"\s*[.!?]?\s*$")
    hits=[]
    for pattern in patterns:
        for m in re.finditer(pattern,text,re.I):
            val={"one":1,"two":2,"three":3,"half":.5}.get(m.group(1).lower(),m.group(1))
            hits.append((m.start(),{"value":float(val),"unit":m.group(2).lower()}))
    for m in re.finditer(r"\b(?:stop|end)\s+at\s+mission\s+(seconds?|minutes?|hours?)\s+(\d+(?:\.\d+)?)",text,re.I):
        hits.append((m.start(),{"value":float(m.group(2)),"unit":m.group(1).lower()}))
    if re.search(r"\bfor\s+one\s+and\s+a\s+half\s+(?:orbital\s+)?(?:periods?|orbits?)\b",text,re.I): hits.append((len(text),{"value":1.5,"unit":"orbits"}))
    if not hits: return None
    return sorted(hits)[-1][1]

def explicit_maneuvers(text, body_radius):
    text=re.sub(r"\badd impulsive burn (\w+) at (periapsis|apoapsis) (?:in LocalVNB with vector|with VNB components)",r"at \2 apply impulse \1 in LocalVNB",text,flags=re.I)
    text=re.sub(r"\badd impulsive burn (\w+) at elapsed mission time (\d+) seconds",r"at mission second \2 apply impulse \1",text,flags=re.I)
    text=re.sub(r"\bapply an impulsive burn once (\d+(?:\.\d+)?) sec have elapsed:",r"at \1 seconds apply an impulsive burn:",text,flags=re.I)
    text=re.sub(r"\bimpulse (\w+) in LocalVNB,\s*delta-v\b",r"impulse \1 in LocalVNB",text,flags=re.I)
    text=re.sub(r"\bexactly (\d+) seconds after the start\b",r"at mission second \1",text,flags=re.I)
    text=re.sub(r"\bthe (?:specified|supplied) impulse\b","",text,flags=re.I)
    # Only rewrite a bounded time expression tied to launch/mission start.
    # Other written numbers remain untouched and cannot become burn sizes.
    small={"zero":0,"one":1,"two":2,"three":3,"four":4,"five":5,"six":6,"seven":7,"eight":8,"nine":9,"ten":10,"eleven":11,"twelve":12,"thirteen":13,"fourteen":14,"fifteen":15,"sixteen":16,"seventeen":17,"eighteen":18,"nineteen":19}
    tens={"twenty":20,"thirty":30,"forty":40,"fifty":50,"sixty":60,"seventy":70,"eighty":80,"ninety":90}
    word="(?:"+"|".join(list(tens)+list(small))+r")(?:[- ](?:one|two|three|four|five|six|seven|eight|nine))?"
    pattern=r"\b("+word+r"|\d+)\s+(seconds?|minutes?|hours?)\s+after\s+(?:the\s+)?(?:launch|mission\s+start)\b"
    def _elapsed_words(m):
        if m.start() and text[m.start()-1] in "-−": return m.group(0)
        # Do not interpret a suffix of an unsupported larger/malformed
        # number (e.g. "one hundred twenty" or "twenty ten") as the time.
        if re.search(r"\b(?:zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|thousand)\s+$",text[:m.start()],re.I):
            return m.group(0)
        raw=m.group(1).lower(); pieces=re.split(r"[- ]",raw)
        if raw.isdigit(): value=int(raw)
        elif len(pieces)==1: value=small.get(raw,tens.get(raw))
        elif len(pieces)==2 and pieces[0] in tens and pieces[1] in small and 1<=small[pieces[1]]<=9: value=tens[pieces[0]]+small[pieces[1]]
        else: return m.group(0)
        return "At %d %s"%(value,m.group(2))
    text=re.sub(pattern,_elapsed_words,text,flags=re.I)
    n=r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?"
    apsis=re.search(r"\bat (periapsis|apoapsis) apply impulse (\w+) in LocalVNB\s*\[\s*("+n+r"),\s*("+n+r"),\s*("+n+r")\s*\]\s*(km/s|m/s)",text,re.I)
    if apsis:
        if len(re.findall(r"\b(?:burn|impulse)\b",text,re.I))!=1:
            return None,"one apsis impulse or a sequence of timed burns"
        return [dict(type="ImpulsiveBurn",id=apsis[2],apsis=apsis[1].lower(),trigger="At"+apsis[1].capitalize(),
                     deltaV=[float(apsis[i])*(.001 if apsis[6].lower()=="m/s" else 1) for i in (3,4,5)])],None
    trig=r"\b(?:(?:at|after)\s+|when\s+(?:the\s+)?(?:mission\s+)?clock\s+reaches\s+)(?:mission\s+)?(?:(seconds?|minutes?|hours?)\s+("+n+r")|("+n+r")\s*(seconds?|minutes?|hours?))\b"
    # A LocalVNB vector may precede its timestamp. Bind only a nearby
    # timestamp in the same clause; do not associate it with the next burn.
    post=(r"\bLocalVNB\s+(?:impulse|delta[ -]?v(?:\s+vector)?|burn)\s*"
          r"\[\s*("+n+r")\s*,\s*("+n+r")\s*,\s*("+n+r")\s*\]\s*(km/s|m/s)"
          r"[^.;]{0,35}?\b(?:at|after|exactly)\s+(?:mission\s+)?"
          r"(?:(seconds?|minutes?|hours?)\s+("+n+r")|("+n+r")\s*(seconds?|minutes?|hours?))\b")
    post_matches=list(re.finditer(post,text,re.I))
    action_text=re.sub(r"\b(?:the|each|that|this)\s+burn\b", "", text, flags=re.I)
    action_text=re.sub(r"\bspecific\s+impulse\b", "", action_text, flags=re.I)
    action_count=len(re.findall(r"\b(?:impulse|burn|delta[ -]?v)\b",action_text,re.I))
    if post_matches and len(post_matches)==action_count:
        result=[]
        for m in post_matches:
            unit=m.group(4).lower(); amount,time_unit=(m.group(6),m.group(5)) if m.group(5) else (m.group(7),m.group(8))
            scale=.001 if unit=="m/s" else 1
            result.append({"type":"ImpulsiveBurn","id":"M%d"%(len(result)+1),"trigger":"ElapsedTimeSecs",
                           "elapsedSecs":float(amount)*({"m":60,"h":3600}.get(time_unit[0].lower(),1)),
                           "deltaV":[float(m.group(j))*scale for j in (1,2,3)]})
        return result,None
    # Axis-labelled components followed by a timestamp. Each axis carries
    # its own unit so mixed units cannot silently change vector magnitude.
    named=(r"\bLocalVNB\s+(?:impulse|burn)\s+with\s+([^;]{1,140}?)\s+"
           r"(?:at|after|exactly)\s+(?:mission\s+)?(?:(seconds?|minutes?|hours?)\s+("+n+r")|("+n+r")\s*(seconds?|minutes?|hours?))\b")
    named_matches=list(re.finditer(named,text,re.I))
    if named_matches and len(named_matches)==action_count:
        result=[]
        for m in named_matches:
            axes={}
            for axis in re.finditer(r"\b([VNB])\s*(?:=|:)?\s*("+n+r"|zero)\s*(km/s|m/s)\b",m.group(1),re.I):
                key=axis.group(1).upper()
                if key in axes: return None,"distinct V, N and B burn components"
                axes[key]=0.0 if axis.group(2).lower()=="zero" else float(axis.group(2))*(.001 if axis.group(3).lower()=="m/s" else 1)
            if set(axes)!={"V","N","B"}: return None,"burn vector, units and trigger"
            amount,time_unit=(m.group(3),m.group(2)) if m.group(2) else (m.group(4),m.group(5))
            result.append({"type":"ImpulsiveBurn","id":"M%d"%(len(result)+1),"trigger":"ElapsedTimeSecs",
                           "elapsedSecs":float(amount)*({"m":60,"h":3600}.get(time_unit[0].lower(),1)),"deltaV":[axes[x] for x in "VNB"]})
        return result,None
    # Prograde burns can also be stated before their mission timestamp.
    prograde=(r"\b(?:impulsive\s+)?("+n+r")\s*(km/s|m/s)\s+prograde\s+(?:burn|impulse)"
              r"[^.;]{0,30}?(?:(?:\b(?:at|after)\s+(?:mission\s+)?"
              r"(?:(seconds?|minutes?|hours?)\s+("+n+r")|("+n+r")\s*(seconds?|minutes?|hours?))\b)"
              r"|\b("+n+r")\s*(seconds?|minutes?|hours?)\s+into\s+(?:the\s+)?(?:mission|run)\b)")
    prograde_matches=list(re.finditer(prograde,text,re.I))
    if prograde_matches and len(prograde_matches)==action_count:
        result=[]
        for m in prograde_matches:
            amount,time_unit=(m.group(4),m.group(3)) if m.group(3) else ((m.group(5),m.group(6)) if m.group(5) else (m.group(7),m.group(8)))
            result.append({"type":"ImpulsiveBurn","id":"M%d"%(len(result)+1),"trigger":"ElapsedTimeSecs",
                           "elapsedSecs":float(amount)*({"m":60,"h":3600}.get(time_unit[0].lower(),1)),
                           "deltaV":[float(m.group(1))*(.001 if m.group(2).lower()=="m/s" else 1),0,0]})
        return result,None
    starts=list(re.finditer(trig,text,re.I))
    out=[]
    for i,m in enumerate(starts):
        chunk=text[m.end(): starts[i+1].start() if i+1<len(starts) else len(text)]
        if not re.search(r"\b(?:burn|impuls(?:e|ive)|delta[ -]?v|LocalVNB\s+vector)\b",chunk,re.I): continue
        amount,unit=(m.group(2),m.group(1)) if m.group(1) else (m.group(3),m.group(4))
        secs=float(amount)*({"m":60,"h":3600}.get(unit[0].lower(),1))
        v=re.search(r"\[\s*("+n+r")\s*,\s*("+n+r")\s*,\s*("+n+r")\s*\]\s*(km/s|m/s)",chunk,re.I)
        vector=None
        if v:
            scale=.001 if v.group(4).lower()=="m/s" else 1
            vector=[float(v.group(j))*scale for j in (1,2,3)]
        else:
            unit=re.search(r"(km/s|m/s|met(?:er|re)s?\s+per\s+second)",chunk,re.I)
            if unit:
                scale=1 if unit.group(1).lower()=="km/s" else .001
                axes={}
                for a in re.finditer(r"\b([VNB])\s*(?:=|:)?\s*("+n+r"|zero)\b(?:\s*(km/s|m/s|met(?:er|re)s?\s+per\s+second))?",chunk,re.I):
                    key=a.group(1).upper()
                    if key in axes: return None,"distinct V, N and B burn components"
                    axes[key]=(0.0 if a.group(2).lower()=="zero" else float(a.group(2)),a.group(3))
                if len(axes)==3:
                    named_units={"km/s" if u and u.lower()=="km/s" else "m/s" for _,u in axes.values() if u}
                    converted=[]
                    for axis in "VNB":
                        value,axis_unit=axes[axis]
                        if not axis_unit and value and len(named_units)>1: return None,"units for every burn component"
                        factor=(1 if axis_unit and axis_unit.lower()=="km/s" else .001) if axis_unit else scale
                        converted.append(value*factor)
                    vector=converted
                elif re.search(r"\bprograde\b",chunk,re.I):
                    s=re.search(r"("+n+r")\s*(?:km/s|m/s|met(?:er|re)s?\s+per\s+second)",chunk,re.I)
                    if s: vector=[float(s.group(1))*scale,0,0]
        if vector is None: return None,"burn vector, units and trigger"
        out.append({"type":"ImpulsiveBurn","id":"M%d"%(len(out)+1),"trigger":"ElapsedTimeSecs","elapsedSecs":secs,"deltaV":vector})
    if out and action_count>len(out): return None,"all burn triggers and vectors"
    if out: return out,None
    return None,None

"""Clause-scoped student vocabulary consumed by the deterministic front step."""
from dataclasses import dataclass
import re


@dataclass(frozen=True)
class StudentIntent:
    text: str
    switches: dict[str, bool]
    point_masses: tuple[str, ...] | None
    report_sma: bool


_FORCE = r"(?:atmospheric\s+drag|drag|solar\s+radiation\s+pressure|SRP)"
_STATE = r"(?:on|off|enabled|disabled|true|false)"
_ACTION = r"(?:(?:turn|switch)\s+(?:on|off)|do not (?:include|enable|use)|include|enable|disable|exclude|without|no)"
_POSITIVE = {"turn on", "switch on", "include", "enable", "on", "enabled", "true"}


def _switches(text):
    result = {}
    # A trailing state belongs to both members only for a coordinated pair.
    group = rf"({_FORCE})(?:\s+(?:and|&)\s+({_FORCE}))?"
    rules = (
        rf"\b{group}\s+(?:(?:is|are|turned|switched|to)\s+)?({_STATE})\b",
        rf"\b({_ACTION})\s+(?:both\s+)?{group}\b(?!\s+(?:area|coefficient|model))",
    )
    for prefix, rule in enumerate(rules):
        for m in re.finditer(rule, text, re.I):
            action, a, b = (m[1], m[2], m[3]) if prefix else (m[3], m[1], m[2])
            enabled = " ".join(action.lower().split()) in _POSITIVE
            for term in (a, b):
                if not term:
                    continue
                key = "dragEnabled" if term.lower().endswith("drag") else "srpEnabled"
                if result.setdefault(key, enabled) != enabled:
                    raise ValueError("one consistent setting for " + term)
    return result


def _names(text):
    # Expand only naming constructions. Keep identifier spelling and let
    # the existing name parser check conflicts and valid GMAT identifiers.
    ident = r"([A-Za-z][\w-]*)"
    obj = r"(experiment|spacecraft|satellite|vehicle)"
    for pattern, replacement in (
        (rf"\buse\s+{ident}\s+for the {obj} name\b", r"name the \2 \1"),
        (rf"\b(call|name)\s+the {obj}\s+{ident}\s+and the {obj}\s+{ident}\b",
         r"name the \2 \3 and name the \4 \5"),
        (rf"\b{obj}\s+is (?:named|called)\s+{ident}\b", r"name the \1 \2"),
        (rf"\bsave (?:this|the) experiment as {ident}\b", r"name the experiment \1"),
        (rf"\b(?:for|run) experiment {ident}\s+(?:with|use) (spacecraft|satellite) {ident}(?=[.,;]|$)",
         r"name the experiment \1 and name the \2 \3"),
        (rf"\bworking on {ident} with spacecraft {ident}(?=[.,;]|$)",
         r"name the experiment \1 and name the spacecraft \2"),
        (rf"\b(name the {obj} {ident}) and {ident} for the {obj} name\b",
         r"\1 and name the \5 \4"),
    ):
        text = re.sub(pattern, replacement, text, flags=re.I)
    return text


def _clock(text):
    units = {"s":"seconds","sec":"seconds","min":"minutes","hr":"hours","hrs":"hours"}
    text = re.sub(r"\bfor a day\b", "for 1 day", text, flags=re.I)
    # "at 34 S" is a station latitude, not an elapsed time.
    text = re.sub(r"\b(for|propagate|run)\s+(\d+(?:\.\d+)?)\s*(secs?|s|min|hrs?)\b(?!/)",
                  lambda m: f"{m[1]} {m[2]} {units.get(m[3].lower(), 'seconds')}", text, flags=re.I)
    return re.sub(r"\bfor\s+(\d+)\s+hours?\s+(?:and\s+)?(\d+)\s+minutes?\b",
                  lambda m: f"for {int(m[1])*60+int(m[2])} minutes", text, flags=re.I)


def _burns(text):
    when = r"(?:at|after)\s+(?:elapsed (?:mission )?time\s+)?\d+(?:\.\d+)?\s*(?:seconds?|minutes?|hours?)"
    def canonical(m):
        stamp = re.sub(r"elapsed (?:mission )?time\s+", "", m["stamp"], flags=re.I)
        sign = "-" if m["direction"].lower()=="retrograde" else ""
        return f"{stamp} apply impulse [{sign}{m['speed']}, 0, 0] {m['unit']}"
    delta = r"(?P<speed>\d+(?:\.\d+)?)\s*(?P<unit>km/s|m/s)\s+(?P<direction>prograde|retrograde)"
    stamp = rf"(?P<stamp>{when})"
    for pattern in (rf"\bburn\s+{delta}\s+{stamp}\b",
                    rf"\b{stamp},?\s+(?:apply|perform)\s+(?:an?\s+)?(?:impulsive\s+)?burn of\s+{delta}\b",
                    rf"\b{stamp},?\s+(?:apply|perform)\s+(?:an?\s+)?(?:impulsive\s+)?{delta}\s+(?:burn|impulse)\b"):
        text = re.sub(pattern, canonical, text, flags=re.I)
    return text


def parse_student(text: str) -> StudentIntent:
    if re.search(r"\bground track\b", text, re.I):
        raise ValueError("Use Student lab for a ground track.")
    if re.search(r"\b(?:underground|beneath (?:the )?surface|inside (?:the )?(?:earth|moon|mercury|mars)|below (?:the )?(?:surface|ground))\b|(?:-|−)\s*\d+(?:\.\d+)?\s*km\s+(?:altitude|above)|altitude\s*(?:of|=|:)?\s*[-−]\s*\d", text, re.I):
        raise ValueError("Invalid underground start. Choose a positive altitude above the surface.")
    if re.search(r"\b(?:touchdown|landing|land on|crash into|impact (?:the |on )?(?:moon|mercury|mars|earth)|powered descent)\b",text,re.I):
        raise ValueError("Use School lab for an explicit surface approach or rocket descent.")
    text = _names(text)
    text = re.sub(r"(?<![\w.])([+-]?\d+(?:\.\d+)?)\s*(°|degrees?|deg|radians?|rad)\s+inclination\b",
                  r"inclination \1 \2", text, flags=re.I)
    text = re.sub(r"(?<![-+\w.,])(\d+(?:\.\d+)?)\s*(?:metres?|meters?|m)\s+(?=above (?:the )?(?:Earth|Moon|Mars|Mercury|Jupiter|Saturn|Uranus|Venus|Neptune|Sun)\b)",
                  lambda m: f"{float(m[1])/1000} km ", text, flags=re.I)
    text = re.sub(r"(\bCartesian state around \w+:\s*)(?=\[)",r"\1position ",text,flags=re.I)
    text = _burns(_clock(text))
    points = None
    if re.search(r"\b(?:do not include|exclude|no|without) (?:third bodies|point masses)\b", text, re.I):
        points = ()
    pair = (r"\b(?:include|use|add) (?:the )?(Sun|Luna|Moon) and (?:the )?"
            r"(Sun|Luna|Moon) as (?:third bodies|point masses)\b")
    for match in re.finditer(pair, text, re.I):
        if points is not None or re.search(r"\bnot\s+$", text[:match.start()], re.I):
            raise ValueError("one consistent list of third bodies")
        points = tuple("Luna" if s.lower()=="moon" else s.capitalize() for s in match.groups())
        if len(set(points)) != 2:
            raise ValueError("distinct third bodies")
    report = bool(re.search(r"\b(?:report|show|give me)\s+(?:the )?(?:starting|initial) (?:semi[- ]?major axis|SMA)\b",text,re.I))
    return StudentIntent(text, _switches(text), points, report)

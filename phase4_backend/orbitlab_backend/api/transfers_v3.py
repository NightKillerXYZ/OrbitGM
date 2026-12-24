import re
from decimal import Decimal

from orbitlab_core.mission_v3 import parse,interpret,Clarify,Flyby,ROOT,DATES
import asyncio,subprocess,json,os,sys


def request(text):
    row = parse(text)
    if row is None:
        # Catch journey phrasing outside the reviewed grammar before orbit extraction.
        t = ' '.join(text.casefold().split())
        names = [b for b in DATES if re.search(r'\b' + b.lower() + r'\b', t)]
        if (re.search(r'\bfly[- ]?by\b|\bfly\s+(?:past|to)\b|\b(?:journey|voyage)\s+to\b', t)
                or (names and re.search(r'\bearth(?: orbit)?(?:\s*(?:→|->)\s*|(?:-|\s+)(?:to[- ]|towards? ))', t))):
            return Clarify(version='3.0',kind='clarify',destination=names[0] if len(names)==1 else None,
                           reason='constraints' if len(names)==1 else 'destination')
        return None
    return interpret(row.model_dump_json(),text)


# Diagnostics only. Never feed these matches back into the orbit or change the request.
_HEIGHT = r'(?<![\d.])(?<!\d,)([+-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?)\s*(km|m|kilomet(?:er|re)s?|met(?:er|re)s?)\b'
_PARK = r'(?:circular\s+)?(?:earth\s+)?parking(?:\s+orbit)?(?:\s+altitude)?'
_PARKING = [
    re.compile(_HEIGHT + r'\s+(?:' + _PARK + r'|(?:circular )?earth orbit)\b', re.I),
    re.compile(r'\b' + _PARK + r'\s*(?:is|at|of|=|:)?\s*' + _HEIGHT, re.I),
]


def explain(q, text=''):
    dest = q.destination
    prefix = (f"Earth to {dest}" if dest else "Earth departure") + " · Reviewed local preset check. "
    problems = []
    if dest:
        parking = {m.groups() for pattern in _PARKING for m in pattern.finditer(text)}
        for number, unit in sorted(parking):
            km = unit.lower().startswith('k')
            amount = Decimal(number.replace(',', ''))
            if amount != (400 if km else 400000):
                problems.append(f"You requested a {amount:,} {unit} parking orbit. "
                                "This flyby requires a 400 km circular Earth parking orbit.")
        dates = re.findall(r'\b\d{4}-\d\d-\d\d\b', text)
        if len(dates) > 1:
            problems.append(f"Choose one departure date. The reviewed date is {DATES[dest]}.")
        elif dates and dates[0] != DATES[dest]:
            problems.append(f"You requested departure on {dates[0]}. The reviewed date is {DATES[dest]}.")
        elif not dates and q.reason == 'departure':
            problems.append(f"Specify departure on {DATES[dest]} or choose the reviewed preset.")
        for m in re.finditer(r'(?<![\d.])(?<!\d,)([+-]?\d+(?:\.\d+)?)\s*(kg|g)\b', text, re.I):
            if Decimal(m[1]) < (1 if m[2].lower() == 'kg' else 1000):
                problems.append(f"The requested mass of {m[1]} {m[2]} is below the 1 kg minimum.")
        if q.reason == 'constraints' and not problems:
            field = re.search(r'\b(inclination|raan|eccentricity|apoapsis|periapsis)\b', text, re.I)
            if field:
                problems.append(f"This preset fixes the trajectory. You cannot set {field[0]} independently.")
            else:
                problems.append("Use an Earth departure, the reviewed date or preset, a 400 km circular "
                                "parking orbit and a spacecraft mass in kg or g. Custom trajectories are unavailable.")
    why = {'destination':'Choose one supported flyby destination.',
           'choose_encounter':'Do you want a flyby? This preset cannot capture or land.',
           'capture':'Orbit capture is unavailable. The reviewed trajectory flies past the target.',
           'landing':'Landing is unavailable on a flyby.',
           'return':'A return leg is unavailable on this flyby.',
           'assist':'Gravity-assist targeting is unavailable on this flyby.'}
    if q.reason in why:
        problems.append(why[q.reason])
    return prefix + ' '.join(problems) + ' No simulation ran. No AI request was used.'


async def execute(q):
    def run():
        result=subprocess.run([sys.executable,'replay_v3.py',q.destination,str(q.kg())],cwd=ROOT,
            capture_output=True,timeout=90,check=True,creationflags=subprocess.CREATE_NO_WINDOW)
        response=json.loads(result.stdout)
        response['transfer']['request']=q.model_dump()
        return response
    return await asyncio.to_thread(run)


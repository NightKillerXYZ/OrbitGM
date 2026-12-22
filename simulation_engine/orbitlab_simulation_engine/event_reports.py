"""Parsers for GMAT event-locator report files (EclipseLocator, ContactLocator).

Both formats were read back from live runs against the installed GMAT build
(see P5 probes): whitespace-separated tables headed by UTC Gregorian
timestamps 'DD Mon YYYY HH:MM:SS.mmm'. Parsing is strict about timestamps
but tolerant of footers/summaries, which are skipped.
"""
from __future__ import annotations

import datetime
import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

_MONTHS = {"Jan": 1, "Feb": 2, "Mar": 3, "Apr": 4, "May": 5, "Jun": 6,
           "Jul": 7, "Aug": 8, "Sep": 9, "Oct": 10, "Nov": 11, "Dec": 12}

_TS_RE = (r"(\d{2}) (Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) "
          r"(\d{4}) (\d{2}):(\d{2}):(\d{2}(?:\.\d+)?)")

_ECLIPSE_ROW_RE = re.compile(
    _TS_RE + r"\s+" + _TS_RE + r"\s+([\d.]+)\s+(\w+)\s+(\w+)\s+(\d+)")

_CONTACT_ROW_RE = re.compile(_TS_RE + r"\s+" + _TS_RE + r"\s+([\d.]+)")


def parse_utc(text: str) -> datetime.datetime:
    """Parse a GMAT 'DD Mon YYYY HH:MM:SS.mmm' timestamp (assumed UTC)."""
    m = re.match(_TS_RE + r"$", text.strip())
    if not m:
        raise ValueError(f"Not a GMAT UTC timestamp: {text!r}")
    day, mon, year, hh, mm, ss = m.groups()
    sec = float(ss)
    whole = int(sec)
    micro = int(round((sec - whole) * 1_000_000))
    return datetime.datetime(int(year), _MONTHS[mon], int(day),
                             int(hh), int(mm), whole, micro)


def mjd_to_utc(mjd: float) -> datetime.datetime:
    """Convert a Modified Julian day number to a UTC datetime."""
    jd = float(mjd) + 2400000.5
    z = int(jd + 0.5)
    f = (jd + 0.5) - z
    if z >= 2299161:
        alpha = int((z - 1867216.25) / 36524.25)
        a = z + 1 + alpha - int(alpha / 4)
    else:
        a = z
    b = a + 1524
    c = int((b - 122.1) / 365.25)
    d = int(365.25 * c)
    e = int((b - d) / 30.6001)
    day = b - d - int(30.6001 * e) + f
    month = e - 1 if e < 14 else e - 13
    year = c - 4716 if month > 2 else c - 4715
    d_int = int(day)
    frac = day - d_int
    secs = int(round(frac * 86400.0))
    base = datetime.datetime(year, month, d_int)
    return base + datetime.timedelta(seconds=secs)


def epoch_to_utc(epoch_format: str, epoch_value: str) -> datetime.datetime:
    """Resolve any supported epoch to a UTC Gregorian datetime."""
    if "ModJulian" in epoch_format:
        return mjd_to_utc(float(epoch_value))
    # Gregorian flavors (UTC/TAI/TT/TDB): same calendar text; leap-second and
    # relativistic offsets are well below event-parsing needs and are ignored.
    m = re.match(r"(\d{1,2}) (Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) "
                 r"(\d{4}) (\d{2}):(\d{2}):(\d{2}(?:\.\d+)?)$",
                 epoch_value.strip())
    if not m:
        raise ValueError(f"Not a Gregorian epoch value: {epoch_value!r}")
    day, mon, year, hh, mm, ss = m.groups()
    sec = float(ss)
    whole = int(sec)
    micro = int(round((sec - whole) * 1_000_000))
    return datetime.datetime(int(year), _MONTHS[mon], int(day),
                             int(hh), int(mm), whole, micro)


@dataclass(frozen=True)
class EclipseInterval:
    event_id: str
    occulting_body: str
    eclipse_type: str
    start_utc: str
    stop_utc: str
    start_elapsed_secs: float
    stop_elapsed_secs: float
    duration_secs: float


@dataclass(frozen=True)
class ContactPass:
    event_id: str
    station: str
    start_utc: str
    stop_utc: str
    start_elapsed_secs: float
    stop_elapsed_secs: float
    duration_secs: float


def _elapsed(start: datetime.datetime, epoch: datetime.datetime) -> float:
    return (start - epoch).total_seconds()


def parse_eclipse_report(text: str, event_id: str,
                         epoch: datetime.datetime) -> List[EclipseInterval]:
    """Parse an EclipseLocator report into intervals."""
    out: List[EclipseInterval] = []
    for line in (text or "").splitlines():
        m = _ECLIPSE_ROW_RE.match(line.strip())
        if not m:
            continue
        (d1, mo1, y1, h1, mi1, s1, d2, mo2, y2, h2, mi2, s2,
         dur, body, etype, _num) = m.groups()
        start = parse_utc(f"{d1} {mo1} {y1} {h1}:{mi1}:{s1}")
        stop = parse_utc(f"{d2} {mo2} {y2} {h2}:{mi2}:{s2}")
        out.append(EclipseInterval(
            event_id=event_id, occulting_body=body, eclipse_type=etype,
            start_utc=start.strftime("%d %b %Y %H:%M:%S.%f")[:-3],
            stop_utc=stop.strftime("%d %b %Y %H:%M:%S.%f")[:-3],
            start_elapsed_secs=_elapsed(start, epoch),
            stop_elapsed_secs=_elapsed(stop, epoch),
            duration_secs=float(dur)))
    return out


def parse_contact_report(text: str, event_id: str,
                         epoch: datetime.datetime) -> List[ContactPass]:
    """Parse a ContactLocator report into per-station passes."""
    out: List[ContactPass] = []
    station = ""
    for line in (text or "").splitlines():
        s = line.strip()
        m_obs = re.match(r"Observer:\s*(\S+)", s)
        if m_obs:
            station = m_obs.group(1)
            continue
        m = _CONTACT_ROW_RE.match(s)
        if not m or not station:
            continue
        (d1, mo1, y1, h1, mi1, s1, d2, mo2, y2, h2, mi2, s2, dur) = m.groups()
        start = parse_utc(f"{d1} {mo1} {y1} {h1}:{mi1}:{s1}")
        stop = parse_utc(f"{d2} {mo2} {y2} {h2}:{mi2}:{s2}")
        out.append(ContactPass(
            event_id=event_id, station=station,
            start_utc=start.strftime("%d %b %Y %H:%M:%S.%f")[:-3],
            stop_utc=stop.strftime("%d %b %Y %H:%M:%S.%f")[:-3],
            start_elapsed_secs=_elapsed(start, epoch),
            stop_elapsed_secs=_elapsed(stop, epoch),
            duration_secs=float(dur)))
    return out

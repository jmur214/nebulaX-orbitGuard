"""Satellite TLE OSINT: parse NORAD two-line element sets and propagate them to
live positions. Pure/tested so it works the same on live Celestrak data and the
bundled cached set.

A TLE source is plain text, 3 lines per object:
    ISS (ZARYA)
    1 25544U 98067A   24023.58668981  .00016717  00000-0  30777-3 0  9990
    2 25544  51.6416 190.0095 0005950  35.7771  62.5039 15.49533759434427
"""
from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional, Tuple

from skyfield.api import EarthSatellite, load, wgs84

_ts = load.timescale()

# NORAD id -> operator/country code (for globe colour). Bundled lookup covers the
# cached set and well-known objects; everything else is "UNK". The full ML
# attribution lives in the heavy `space-tracker`.
_CACHE = Path(__file__).resolve().parent / "cached"
_COUNTRY_FILE = _CACHE / "norad_country.json"
try:
    _COUNTRY = json.loads(_COUNTRY_FILE.read_text())
except Exception:
    _COUNTRY = {}

# CelesTrak SATCAT records (owner, object type, launch, radar cross-section)
# and the downlinks a receive-only RTL-SDR can hear, keyed by NORAD id.
_SATCAT: dict = {}
_DOWNLINKS: dict = {}

_TYPE_CATEGORY = {"PAY": "payload", "R/B": "rocket_body", "DEB": "debris"}


def load_satcat(records) -> None:
    """Install SATCAT records (live or cached) for enrichment."""
    _SATCAT.clear()
    for r in records or []:
        try:
            _SATCAT[int(r["NORAD_CAT_ID"])] = r
        except (KeyError, TypeError, ValueError):
            continue


def load_downlinks(table) -> None:
    _DOWNLINKS.clear()
    for k, v in (table or {}).items():
        if k.isdigit():
            _DOWNLINKS[int(k)] = v


for _f, _fn in (("satcat.json", load_satcat), ("rf_downlinks.json", load_downlinks)):
    try:
        _fn(json.loads((_CACHE / _f).read_text()))
    except Exception:
        pass


def satcat_info(nid: Optional[int]) -> dict:
    r = _SATCAT.get(nid) if nid is not None else None
    if not r:
        return {}
    return {
        "owner": r.get("OWNER") or None,
        "object_type": r.get("OBJECT_TYPE") or None,
        "category": _TYPE_CATEGORY.get(r.get("OBJECT_TYPE")),
        "intl_designator": r.get("OBJECT_ID") or None,
        "launch_date": r.get("LAUNCH_DATE") or None,
        "launch_site": r.get("LAUNCH_SITE") or None,
        "rcs_m2": r.get("RCS"),
        "ops_status": r.get("OPS_STATUS_CODE") or None,
    }


def parse_3le(text: str) -> List[Tuple[str, str, str]]:
    """Parse 3-line-element text into (name, line1, line2) tuples. Tolerates the
    Space-Track '0 ' name prefix and blank lines."""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    out = []
    i = 0
    while i + 2 <= len(lines) - 1:
        # a triple is: name line, then "1 ...", then "2 ..."
        if lines[i + 1].startswith("1 ") and lines[i + 2].startswith("2 "):
            name = lines[i][2:].strip() if lines[i].startswith("0 ") else lines[i]
            out.append((name, lines[i + 1], lines[i + 2]))
            i += 3
        else:
            i += 1
    return out


def norad_id(line1: str) -> Optional[int]:
    try:
        return int(line1[2:7])
    except (ValueError, IndexError):
        return None


def country_for(nid: Optional[int]) -> str:
    return _COUNTRY.get(str(nid), "UNK") if nid is not None else "UNK"


def subpoint(name: str, line1: str, line2: str,
             when: Optional[datetime] = None) -> Optional[dict]:
    """Propagate one TLE to a geodetic subpoint. Returns None on a bad/NaN TLE."""
    when = when or datetime.now(timezone.utc)
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    try:
        sat = EarthSatellite(line1, line2, name, _ts)
        geo = sat.at(_ts.from_datetime(when))
        sp = wgs84.subpoint(geo)
        lat, lon, alt = sp.latitude.degrees, sp.longitude.degrees, sp.elevation.km
    except Exception:
        return None
    if not all(math.isfinite(v) for v in (lat, lon, alt)):
        return None
    nid = norad_id(line1)
    cat = satcat_info(nid)
    out = {
        "sat_name": name,
        "norad_id": nid,
        "country": cat.get("owner") or country_for(nid),
        "geo_lat": round(lat, 3),
        "geo_lng": round(lon, 3),
        "geo_alt": round(alt, 1),
        "tle": {"line1": line1, "line2": line2},
    }
    if cat:
        out["satcat"] = {k: v for k, v in cat.items() if k != "owner" and v not in (None, "")}
    if nid in _DOWNLINKS:
        out["downlinks"] = _DOWNLINKS[nid]
    return out


def positions(text: str, when: Optional[datetime] = None,
              limit: Optional[int] = None) -> List[dict]:
    """Parse a TLE source and propagate every object to a current position."""
    out = []
    for name, l1, l2 in parse_3le(text):
        p = subpoint(name, l1, l2, when)
        if p:
            out.append(p)
        if limit and len(out) >= limit:
            break
    return out

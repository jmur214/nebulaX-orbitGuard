"""Space situational-awareness OSINT parsers (pure/tested).

Three real free sources, each normalized to a NebulaX event:
  - Upcoming launches — The Space Devs Launch Library 2 (ll.thespacedevs.com).
  - Space weather — NOAA SWPC planetary K-index + alerts (services.swpc.noaa.gov).
  - Conjunctions — close-approach warnings (Space-Track CDM / CelesTrak SOCRATES);
    parsed from a simple normalized record so any of those can feed it.
"""
from __future__ import annotations

from typing import List


def _event(etype: str, severity: str, payload: dict, asset: str = "SPACE-SA") -> dict:
    return {
        "event_meta": {"origin_module": "space.space-intel", "event_type": etype,
                       "severity": severity, "classification": "SIMULATION"},
        "context": {"related_asset_id": asset},
        "payload": payload,
    }


def parse_launches(body: dict) -> List[dict]:
    """Launch Library 2 /launch/upcoming/ -> LAUNCH_UPCOMING events."""
    out = []
    for r in body.get("results") or []:
        prov = (r.get("launch_service_provider") or {})
        pad = (r.get("pad") or {})
        loc = (pad.get("location") or {})
        out.append(_event("LAUNCH_UPCOMING", "INFO", {
            "name": r.get("name"),
            "provider": prov.get("name"),
            "net": r.get("net"),                     # no-earlier-than time
            "status": (r.get("status") or {}).get("abbrev"),
            "pad": pad.get("name"),
            "location": loc.get("name"),
            "country": loc.get("country_code"),
            "source": "Launch Library 2",
        }))
    return out


_KP_SEVERITY = [(8, "CRITICAL"), (7, "HIGH"), (5, "MEDIUM"), (0, "INFO")]


def parse_kp(rows: list) -> List[dict]:
    """NOAA planetary K-index product (array of rows, first row is a header)
    -> one SPACE_WEATHER event for the latest reading."""
    data = [r for r in rows if r and r[0] != "time_tag"]
    if not data:
        return []
    latest = data[-1]
    try:
        kp = float(latest[1])
    except (ValueError, IndexError):
        return []
    sev = next(s for threshold, s in _KP_SEVERITY if kp >= threshold)
    storm = kp >= 5
    return [_event("SPACE_WEATHER", sev, {
        "kind": "geomagnetic",
        "kp_index": kp,
        "geomagnetic_storm": storm,
        "note": ("Geomagnetic storm — GNSS/satellite ops may be degraded"
                 if storm else "Geomagnetic activity nominal"),
        "time": latest[0],
        "source": "NOAA SWPC",
    })]


def parse_conjunctions(records: List[dict]) -> List[dict]:
    """Close-approach records -> CONJUNCTION events. One record per screened pair:
    {sat_a, sat_b, tca (time of closest approach), miss_km, prob}."""
    out = []
    for r in records:
        miss = r.get("miss_km")
        try:
            miss = float(miss)
        except (TypeError, ValueError):
            miss = None
        sev = "INFO"
        if miss is not None:
            sev = "CRITICAL" if miss < 1 else "HIGH" if miss < 5 else "MEDIUM" if miss < 25 else "INFO"
        out.append(_event("CONJUNCTION", sev, {
            "primary": r.get("sat_a"),
            "secondary": r.get("sat_b"),
            "tca": r.get("tca"),
            "miss_distance_km": miss,
            "probability": r.get("prob"),
            "note": f"Close approach {miss} km" if miss is not None else "Close approach",
            "source": r.get("source", "SOCRATES"),
        }, asset=r.get("sat_a", "SPACE-SA")))
    return out

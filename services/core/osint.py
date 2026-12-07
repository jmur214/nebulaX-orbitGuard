"""OSINT situational-awareness aggregation.

The OSINT tool is a distinct surface over the same event store: it reads the
*intel* subset of events (satellites, CVEs, threat indicators, RF/GNSS, space
weather, conjunctions, launches) that the OSINT feeders publish, and presents
current situational awareness independent of any exercise.

Pure functions over plain event dicts (same row shape as EventModel), so they
unit-test without a DB.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Dict, Iterable, List, Optional


def _ts(e) -> Optional[datetime]:
    v = e.get("timestamp")
    if isinstance(v, datetime):
        return v if v.tzinfo else v.replace(tzinfo=timezone.utc)
    if isinstance(v, str):
        try:
            d = datetime.fromisoformat(v.replace("Z", "+00:00"))
            return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
        except ValueError:
            return None
    return None


def _latest_by(events: Iterable[dict], etype: str, key_path) -> Dict[str, dict]:
    """Keep the newest event per key for a given event type."""
    out: Dict[str, dict] = {}
    for e in events:
        if e.get("event_type") != etype:
            continue
        key = key_path(e)
        if key is None:
            continue
        ts = _ts(e)
        prev = out.get(key)
        if prev is None or (ts and (_ts(prev) is None or ts >= _ts(prev))):
            out[key] = e
    return out


_SEV_RANK = {"CRITICAL": 4, "HIGH": 3, "MEDIUM": 2, "LOW": 1, "INFO": 0}


def satellites(events: List[dict]) -> List[dict]:
    """Current tracked-satellite catalog (newest TLE_UPDATE per object)."""
    # Key on NORAD id: names are not unique in real catalogs (dozens of rocket
    # bodies share "SL-16 R/B"), so keying on name silently drops objects.
    def _key(e):
        p = e.get("payload") or {}
        nid = p.get("norad_id")
        return f"id:{nid}" if nid is not None else p.get("sat_name")
    latest = _latest_by(events, "TLE_UPDATE", _key)
    out = []
    for e in latest.values():
        p = e.get("payload") or {}
        out.append({
            "sat_name": p.get("sat_name"),
            "norad_id": p.get("norad_id"),
            "country": p.get("country", "UNK"),
            "geo_lat": p.get("geo_lat"),
            "geo_lng": p.get("geo_lng"),
            "geo_alt": p.get("geo_alt"),
        })
    return sorted(out, key=lambda s: (s["sat_name"] or "", s["norad_id"] or 0))


def cves(events: List[dict]) -> List[dict]:
    """Current CVEs (newest per CVE id), most severe first."""
    latest = _latest_by(events, "VULN_REPORT",
                        lambda e: (e.get("payload") or {}).get("cve_id"))
    out = []
    for e in latest.values():
        p = e.get("payload") or {}
        out.append({
            "cve_id": p.get("cve_id"),
            "cvss": p.get("cvss"),
            "severity": e.get("severity"),
            "kev": bool(p.get("kev")),
            "epss": p.get("epss"),
            "description": p.get("description"),
            "source": p.get("source"),
        })
    return sorted(out, key=lambda c: (c["kev"], c["epss"] or 0, c["cvss"] or 0), reverse=True)


def iocs(events: List[dict]) -> List[dict]:
    """Current threat indicators (newest per indicator)."""
    latest = _latest_by(events, "IOC_REPORT",
                        lambda e: (e.get("payload") or {}).get("ioc"))
    out = []
    for e in latest.values():
        p = e.get("payload") or {}
        out.append({
            "ioc": p.get("ioc"),
            "ioc_type": p.get("ioc_type"),
            "malware": p.get("malware"),
            "country": p.get("country"),
            "source": p.get("source"),
        })
    return sorted(out, key=lambda i: i["ioc"] or "")


def space_sa(events: List[dict]) -> dict:
    """Space situational awareness: conjunctions, launches, latest space weather."""
    conj = _latest_by(events, "CONJUNCTION",
                      lambda e: f"{(e.get('payload') or {}).get('primary')}|"
                                f"{(e.get('payload') or {}).get('secondary')}")
    conjunctions = sorted(
        ((e.get("payload") or {}) for e in conj.values()),
        key=lambda p: (p.get("miss_distance_km") if p.get("miss_distance_km") is not None else 1e9))
    launches = _latest_by(events, "LAUNCH_UPCOMING",
                          lambda e: (e.get("payload") or {}).get("name"))
    launch_list = sorted(((e.get("payload") or {}) for e in launches.values()),
                         key=lambda p: p.get("net") or "")
    weather = [e for e in events if e.get("event_type") == "SPACE_WEATHER"]
    latest_weather = (weather[0].get("payload") if weather else None)
    return {
        "conjunctions": conjunctions,
        "launches": launch_list,
        "space_weather": latest_weather,
    }


# Products/keywords common in space ground-segment IT (for CVE relevance).
GROUND_SEGMENT_KEYWORDS = [
    "openssh", "ssh", "vpn", "fortinet", "ivanti", "citrix", "apache", "nginx",
    "log4j", "windows", "linux kernel", "postgresql", "rabbitmq", "mqtt",
    "modbus", "scada", "gnu radio", "gpsd", "ntp", "snmp", "ftp",
]


def _is_ground_segment(cve: dict) -> bool:
    text = f"{cve.get('description', '')}".lower()
    return any(k in text for k in GROUND_SEGMENT_KEYWORDS)


def lookup(events: List[dict], indicator: str) -> dict:
    """Reputation check: is this IP/domain/hash/satellite known to our intel?"""
    indicator = (indicator or "").strip()
    matches = []
    for i in iocs(events):
        if i["ioc"] and indicator.lower() == str(i["ioc"]).lower():
            matches.append({"kind": "threat_indicator", **i})
    for s in satellites(events):
        if indicator.lower() == str(s["sat_name"]).lower() or indicator == str(s["norad_id"]):
            matches.append({"kind": "satellite", **s})
    for c in cves(events):
        if indicator.upper() == str(c["cve_id"]).upper():
            matches.append({"kind": "cve", **c})
    return {
        "indicator": indicator,
        "known_bad": any(m["kind"] == "threat_indicator" for m in matches),
        "match_count": len(matches),
        "matches": matches,
    }


def _closest_conjunction(events: List[dict]) -> Dict[str, dict]:
    """sat_name -> its closest conjunction payload."""
    out: Dict[str, dict] = {}
    for e in events:
        if e.get("event_type") != "CONJUNCTION":
            continue
        p = e.get("payload") or {}
        name = p.get("primary")
        miss = p.get("miss_distance_km")
        if name is None or miss is None:
            continue
        if name not in out or miss < out[name]["miss_distance_km"]:
            out[name] = p
    return out


def risk(events: List[dict], limit: int = 50) -> dict:
    """Per-satellite operational risk, fusing conjunctions with the shared
    environment (space weather, GNSS interference, active ground-segment CVEs)."""
    weather = [e for e in events if e.get("event_type") == "SPACE_WEATHER"]
    storm = bool(weather and (weather[0].get("payload") or {}).get("geomagnetic_storm"))
    gnss = any(e.get("event_type") == "GNSS_INTERFERENCE" for e in events)
    kev_ground = sum(1 for c in cves(events) if c["kev"] and _is_ground_segment(c))

    env_score = (15 if storm else 0) + (10 if gnss else 0) + min(20, kev_ground * 5)

    conj = _closest_conjunction(events)
    sat_country = {s["sat_name"]: s["country"] for s in satellites(events)}

    scored = []
    for name, p in conj.items():
        miss = p["miss_distance_km"]
        c_score = 50 if miss < 1 else 30 if miss < 5 else 15 if miss < 25 else 0
        total = min(100, c_score + env_score)
        level = ("CRITICAL" if total > 70 else "HIGH" if total > 45
                 else "ELEVATED" if total > 20 else "NOMINAL")
        scored.append({
            "sat_name": name,
            "country": sat_country.get(name, "UNK"),
            "risk_score": total,
            "risk_level": level,
            "closest_conjunction_km": miss,
            "conjunction_with": p.get("secondary"),
        })
    scored.sort(key=lambda s: -s["risk_score"])
    return {
        "environment": {
            "geomagnetic_storm": storm,
            "gnss_interference": gnss,
            "active_ground_segment_cves": kev_ground,
            "environmental_risk": env_score,
        },
        "satellites_at_risk": scored[:limit],
    }


def overview(events: List[dict]) -> dict:
    """Headline situational-awareness tiles."""
    sats = satellites(events)
    cve_list = cves(events)
    ioc_list = iocs(events)
    space = space_sa(events)

    by_country: Dict[str, int] = {}
    for s in sats:
        by_country[s["country"]] = by_country.get(s["country"], 0) + 1

    gnss = [e for e in events if e.get("event_type") == "GNSS_INTERFERENCE"]
    kev = [c for c in cve_list if c["kev"]]
    return {
        "satellites": {
            "tracked": len(sats),
            "by_country": dict(sorted(by_country.items(), key=lambda kv: -kv[1])),
        },
        "cyber": {
            "cves": len(cve_list),
            "actively_exploited": len(kev),
            "critical": sum(1 for c in cve_list if c["severity"] == "CRITICAL"),
            "indicators": len(ioc_list),
        },
        "rf": {
            "gnss_interference_alerts": len(gnss),
            "latest_region": ((gnss[0].get("payload") or {}).get("region") if gnss else None),
        },
        "space_sa": {
            "conjunction_warnings": len(space["conjunctions"]),
            "critical_conjunctions": sum(
                1 for c in space["conjunctions"]
                if c.get("miss_distance_km") is not None and c["miss_distance_km"] < 1),
            "upcoming_launches": len(space["launches"]),
            "geomagnetic_storm": bool(space["space_weather"]
                                      and space["space_weather"].get("geomagnetic_storm")),
            "kp_index": (space["space_weather"] or {}).get("kp_index"),
        },
        "top_cves": cve_list[:5],
        "top_indicators": ioc_list[:5],
        "top_conjunctions": space["conjunctions"][:5],
    }

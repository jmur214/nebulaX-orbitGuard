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
    latest = _latest_by(events, "TLE_UPDATE",
                        lambda e: (e.get("payload") or {}).get("sat_name"))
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
    return sorted(out, key=lambda s: s["sat_name"] or "")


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


def overview(events: List[dict]) -> dict:
    """Headline situational-awareness tiles."""
    sats = satellites(events)
    cve_list = cves(events)
    ioc_list = iocs(events)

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
        "top_cves": cve_list[:5],
        "top_indicators": ioc_list[:5],
    }

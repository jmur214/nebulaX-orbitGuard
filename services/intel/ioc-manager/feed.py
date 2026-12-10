"""Threat-intel OSINT: parse abuse.ch feeds into IOC_REPORT events.

Two sources, same output:
  - Feodo Tracker IP blocklist (no API key) — active botnet C2 IPs.
  - ThreatFox API (optional free Auth-Key) — recent IOCs of many types.

Pure/tested parsers; the service posts what they return and caches a fallback.
"""
from __future__ import annotations

from typing import List


def _ioc_event(severity, payload) -> dict:
    return {
        "event_meta": {"origin_module": "intel.ioc-manager", "event_type": "IOC_REPORT",
                       "severity": severity, "classification": "SIMULATION"},
        "context": {"related_ip": payload.get("ioc") if payload.get("ioc_type") == "ip" else None},
        "payload": payload,
    }


def parse_feodo(records: List[dict]) -> List[dict]:
    """Feodo Tracker ipblocklist.json -> IOC_REPORT events (botnet C2 IPs)."""
    out = []
    for r in records:
        ip = r.get("ip_address")
        if not ip:
            continue
        out.append(_ioc_event("HIGH", {
            "ioc": ip,
            "ioc_type": "ip",
            "port": r.get("port"),
            "malware": r.get("malware"),
            "country": r.get("country"),
            "status": r.get("status"),
            "first_seen": r.get("first_seen"),
            "last_online": r.get("last_online"),
            "as_number": r.get("as_number"),
            "as_name": r.get("as_name"),
            "hostname": r.get("hostname"),
            "source": "abuse.ch Feodo Tracker",
        }))
    return out


def parse_threatfox(body: dict) -> List[dict]:
    """ThreatFox get_iocs response -> IOC_REPORT events."""
    out = []
    if body.get("query_status") != "ok":
        return out
    for r in body.get("data") or []:
        ioc = r.get("ioc")
        if not ioc:
            continue
        itype = (r.get("ioc_type") or "").split(":")[0] or "unknown"
        out.append(_ioc_event("HIGH", {
            "ioc": ioc,
            "ioc_type": "ip" if itype.startswith("ip") else itype,
            "malware": r.get("malware_printable") or r.get("malware"),
            "threat_type": r.get("threat_type"),
            "confidence": r.get("confidence_level"),
            "first_seen": r.get("first_seen"),
            "source": "abuse.ch ThreatFox",
        }))
    return out

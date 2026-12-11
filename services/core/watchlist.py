"""Watchlists — tell an analyst when OSINT touches something they care about.

A watch is {type, value}: a satellite, an IP/indicator, a CVE, or a keyword.
`evaluate` checks the current intel against the watches and returns hits with a
reason and severity. Pure/tested; the API stores the list and the matcher can
also push a webhook.
"""
from __future__ import annotations

from typing import List

_SEV_RANK = {"CRITICAL": 4, "HIGH": 3, "MEDIUM": 2, "LOW": 1, "INFO": 0}


def _hit(watch, severity, reason, event):
    return {
        "watch": watch,
        "severity": severity,
        "reason": reason,
        "event_type": event.get("event_type"),
        "payload": event.get("payload"),
    }


def _text(event) -> str:
    import json
    return json.dumps(event.get("payload") or {}).lower() + " " + \
        str((event.get("context") or {}).get("related_ip") or "").lower()


def evaluate(watchlist: List[dict], events: List[dict]) -> List[dict]:
    hits = []
    for w in watchlist:
        wtype = w.get("type")
        value = str(w.get("value", "")).strip()
        vlow = value.lower()
        for e in events:
            et = e.get("event_type")
            p = e.get("payload") or {}
            ctx = e.get("context") or {}
            matched = False
            reason = ""
            if wtype == "satellite":
                if et == "CONJUNCTION" and vlow in (str(p.get("primary", "")).lower(),
                                                    str(p.get("secondary", "")).lower()):
                    other = p.get("secondary") if str(p.get("primary", "")).lower() == vlow else p.get("primary")
                    matched, reason = True, f"close approach {p.get('miss_distance_km')} km with {other}"
                elif et == "TLE_UPDATE" and str(p.get("sat_name", "")).lower() == vlow:
                    matched, reason = (e.get("severity") not in (None, "INFO")), "status update"
            elif wtype == "ip":
                if ctx.get("related_ip") == value or (et == "IOC_REPORT" and p.get("ioc") == value):
                    matched, reason = True, f"indicator seen ({p.get('malware') or et})"
            elif wtype == "cve":
                if et == "VULN_REPORT" and str(p.get("cve_id", "")).upper() == value.upper():
                    matched = True
                    reason = "actively exploited (KEV)" if p.get("kev") else "in feed"
            elif wtype == "keyword":
                if vlow and vlow in _text(e):
                    matched, reason = True, "keyword match"
            if matched:
                hits.append(_hit(w, e.get("severity", "INFO"), reason, e))
    # de-dupe identical hits, most severe first
    seen = set()
    unique = []
    for h in sorted(hits, key=lambda h: -_SEV_RANK.get(h["severity"], 0)):
        k = (h["watch"].get("type"), h["watch"].get("value"), h["event_type"], str(h["payload"])[:80])
        if k not in seen:
            seen.add(k)
            unique.append(h)
    return unique

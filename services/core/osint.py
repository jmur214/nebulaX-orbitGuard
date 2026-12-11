"""OSINT situational-awareness aggregation.

The OSINT tool is a distinct surface over the same event store: it reads the
*intel* subset of events (satellites, CVEs, threat indicators, RF/GNSS, space
weather, conjunctions, launches) that the OSINT feeders publish, and presents
current situational awareness independent of any exercise.

Pure functions over plain event dicts (same row shape as EventModel), so they
unit-test without a DB.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import math
import re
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


_MU = 398600.4418          # km^3/s^2, Earth gravitational parameter
_RE = 6378.137             # km, WGS-84 equatorial radius


def orbital_elements(line2: str) -> Optional[dict]:
    """Classical elements from TLE line 2 (fixed columns): inclination, period,
    apogee/perigee altitude and orbit regime. Pure math, no propagator."""
    try:
        inc = float(line2[8:16])
        ecc = float("0." + line2[26:33].strip())
        n = float(line2[52:63])                      # revolutions per day
    except (ValueError, TypeError, IndexError):
        return None
    if n <= 0:
        return None
    n_rad = n * 2 * math.pi / 86400.0
    a = (_MU / (n_rad ** 2)) ** (1 / 3)
    apo, peri = a * (1 + ecc) - _RE, a * (1 - ecc) - _RE
    regime = ("LEO" if apo < 2000 else "GEO" if 35000 < a - _RE < 36500 and ecc < 0.05
              else "HEO" if ecc > 0.25 else "MEO")
    return {"inclination_deg": round(inc, 2), "eccentricity": round(ecc, 5),
            "period_min": round(1440.0 / n, 1), "apogee_km": round(apo),
            "perigee_km": round(peri), "regime": regime}


# Satellites this operator flies (the Range's Astra-1). Their close approaches
# drive the posture; the rest of the catalog is summarised.
OWN_ASSETS = ["ASTRA-1"]


def object_category(name: str) -> str:
    """CelesTrak names encode the object class: rocket bodies ("R/B") and
    debris ("DEB"); everything else is a payload."""
    up = (name or "").upper()
    if "DEB" in up:
        return "debris"
    if "R/B" in up:
        return "rocket_body"
    return "payload"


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
        tle = p.get("tle") if isinstance(p.get("tle"), dict) else None
        cat = p.get("satcat") or {}
        out.append({
            "sat_name": p.get("sat_name"),
            "norad_id": p.get("norad_id"),
            "country": p.get("country", "UNK"),
            "category": cat.get("category") or object_category(p.get("sat_name")),
            "satcat": cat or None,
            "downlinks": p.get("downlinks"),
            "own": p.get("sat_name") in OWN_ASSETS,
            "geo_lat": p.get("geo_lat"),
            "geo_lng": p.get("geo_lng"),
            "geo_alt": p.get("geo_alt"),
            "tle": tle,
            "elements": orbital_elements(tle["line2"]) if tle else None,
        })
    return sorted(out, key=lambda s: (s["sat_name"] or "", s["norad_id"] or 0))


# Space-segment software: flight software, crypto for the space link, mission
# control and ground-station frameworks. A CVE here can reach the spacecraft.
SPACE_SEGMENT_PATTERNS = [
    r"core flight system", r"\bcfs\b", r"cryptolib", r"\bccsds\b", r"ait-core",
    r"\byamcs\b", r"openc3", r"open ?mct", r"gnu ?radio", r"telecommand",
    r"ground station", r"satellite",
]

# What the operator actually runs (Astra Dynamics' stack in this platform),
# so the tool can say "this CVE affects you", not just "this CVE exists".
DEFAULT_INVENTORY = [
    {"asset": "NASA cFS", "role": "Astra-1 flight software",
     "patterns": [r"core flight system", r"\bcfs\b"],
     # CryptoLib advisories mention cFS as the host; the flaw is in CryptoLib
     "exclude": [r"cryptolib"]},
    {"asset": "OpenSSH", "role": "ground-segment remote access",
     "patterns": [r"openssh"]},
    {"asset": "PostgreSQL", "role": "mission data store",
     "patterns": [r"postgresql"]},
    {"asset": "Apache HTTP Server", "role": "operator web portal",
     "patterns": [r"apache http server", r"\bhttpd\b"]},
    {"asset": "Linux kernel", "role": "ground-segment hosts",
     "patterns": [r"linux kernel"]},
]


def _cve_text(p: dict) -> str:
    return f"{p.get('description') or ''} {p.get('kev_product') or ''}".lower()


def cve_segment(p: dict) -> str:
    text = _cve_text(p)
    if any(re.search(pat, text) for pat in SPACE_SEGMENT_PATTERNS):
        return "space"
    if any(k in text for k in GROUND_SEGMENT_KEYWORDS):
        return "ground"
    return "general"


def cve_exposure(p: dict, inventory: Optional[List[dict]] = None) -> List[str]:
    text = _cve_text(p)
    return [item["asset"] for item in (inventory or DEFAULT_INVENTORY)
            if any(re.search(pat, text) for pat in item["patterns"])
            and not any(re.search(pat, text) for pat in item.get("exclude", []))]


def cves(events: List[dict]) -> List[dict]:
    """Current CVEs (newest per CVE id), most urgent first: actively exploited,
    then exploit probability, then severity."""
    latest = _latest_by(events, "VULN_REPORT",
                        lambda e: (e.get("payload") or {}).get("cve_id"))
    out = []
    for e in latest.values():
        p = e.get("payload") or {}
        out.append({
            "cve_id": p.get("cve_id"),
            "cvss": p.get("cvss"),
            "cvss_vector": p.get("cvss_vector"),
            "severity": e.get("severity"),
            "kev": bool(p.get("kev")),
            "kev_date_added": p.get("kev_date_added"),
            "kev_product": p.get("kev_product"),
            "kev_ransomware": p.get("kev_ransomware"),
            "epss": p.get("epss"),
            "published": p.get("published"),
            "description": p.get("description"),
            "source": p.get("source"),
            "segment": cve_segment(p),
            "exposure": cve_exposure(p),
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
            "port": p.get("port"),
            "status": p.get("status"),
            "first_seen": p.get("first_seen"),
            "last_online": p.get("last_online"),
            "as_name": p.get("as_name"),
            "hostname": p.get("hostname"),
            "source": p.get("source"),
        })
    return sorted(out, key=lambda i: (i["status"] != "online", i["ioc"] or ""))


def space_sa(events: List[dict]) -> dict:
    """Space situational awareness: conjunctions, launches, latest space weather."""
    # One encounter = a pair at a time of closest approach. Key on NORAD ids
    # where present: catalog names repeat ("SL-16 R/B").
    def _ckey(e):
        p = e.get("payload") or {}
        a = p.get("primary_norad") or p.get("primary")
        b = p.get("secondary_norad") or p.get("secondary")
        return f"{a}|{b}|{p.get('tca')}"
    conj = _latest_by(events, "CONJUNCTION", _ckey)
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


# --- Briefing: posture, what needs attention, and whether the feeds are healthy

_RANK = {"CRITICAL": 4, "HIGH": 3, "MEDIUM": 2, "LOW": 1, "INFO": 0}

# Every OSINT feed, keyed by the event type it publishes. `expect_min` is how
# often it should refresh; a feed silent for 3x that is reported stale.
FEEDS = [
    {"id": "satellites", "label": "Satellite catalog", "source": "CelesTrak GP",
     "event_type": "TLE_UPDATE", "expect_min": 1},
    {"id": "vulnerabilities", "label": "Vulnerabilities", "source": "NVD + CISA KEV + FIRST EPSS",
     "event_type": "VULN_REPORT", "expect_min": 60},
    {"id": "indicators", "label": "Threat indicators", "source": "abuse.ch Feodo Tracker",
     "event_type": "IOC_REPORT", "expect_min": 60},
    {"id": "launches", "label": "Launches", "source": "Launch Library 2",
     "event_type": "LAUNCH_UPCOMING", "expect_min": 60},
    {"id": "space_weather", "label": "Space weather", "source": "NOAA SWPC",
     "event_type": "SPACE_WEATHER", "expect_min": 60},
    {"id": "conjunctions", "label": "Conjunction screening", "source": "OrbitGuard SGP4 screening",
     "event_type": "CONJUNCTION", "expect_min": 60},
    {"id": "rf", "label": "RF / GNSS", "source": "RTL-SDR ground station",
     "event_type": "GNSS_INTERFERENCE", "expect_min": 10},
]


def feeds(events: List[dict], now: Optional[datetime] = None) -> List[dict]:
    """Per-feed health: last update, volume, live vs cached, stale."""
    now = now or datetime.now(timezone.utc)
    out = []
    for f in FEEDS:
        mine = [e for e in events if e.get("event_type") == f["event_type"]]
        stamps = [t for t in (_ts(e) for e in mine) if t]
        last = max(stamps) if stamps else None
        latest = max(mine, key=lambda e: _ts(e) or now) if mine else None
        mode = ((latest or {}).get("payload") or {}).get("feed_mode") if latest else None
        age_min = (now - last).total_seconds() / 60 if last else None
        status = ("offline" if last is None else
                  "stale" if age_min > 3 * f["expect_min"] else
                  "cached" if mode == "cached" else "live")
        out.append({"id": f["id"], "label": f["label"], "source": f["source"],
                    "count": len(mine), "last_update": last.isoformat() if last else None,
                    "mode": mode, "status": status})
    return out


def _sentence(text: str) -> str:
    return text[:1].upper() + text[1:] + "."


def _item(severity, kind, title, detail, ref=None):
    return {"severity": severity, "kind": kind, "title": title, "detail": detail, "ref": ref}


def briefing(events: List[dict], watch_hits: Optional[List[dict]] = None,
             now: Optional[datetime] = None) -> dict:
    """The analyst's first screen: an overall posture, a ranked queue of what
    needs attention across space and cyber, and feed health."""
    now = now or datetime.now(timezone.utc)
    items = []
    space = space_sa(events)

    own_conj, other_conj = [], []
    for c in space["conjunctions"]:
        miss = c.get("miss_distance_km")
        if miss is None:
            continue
        mine = c.get("primary") in OWN_ASSETS or c.get("secondary") in OWN_ASSETS
        (own_conj if mine else other_conj).append(c)
    for c in own_conj:
        miss = c["miss_distance_km"]
        if miss >= 10:
            continue
        asset = c["primary"] if c.get("primary") in OWN_ASSETS else c.get("secondary")
        other = c.get("secondary") if asset == c.get("primary") else c.get("primary")
        ric = c.get("ric_km") or {}
        detail = f"{miss} km predicted miss"
        if c.get("tca"):
            detail += f" at {c['tca']}"
        if c.get("relative_speed_km_s"):
            detail += f", {c['relative_speed_km_s']} km/s relative"
        if ric.get("radial") is not None:
            detail += f", radial separation {abs(ric['radial'])} km"
        items.append(_item("CRITICAL" if miss < 1 else "HIGH" if miss < 5 else "MEDIUM", "conjunction",
                           f"{asset}: close approach with {other}", detail + ".",
                           {"type": "conjunction", "id": c.get("tca"),
                            "pair": [c.get("primary_norad") or c.get("primary"),
                                     c.get("secondary_norad") or c.get("secondary")]}))
    close_others = [c for c in other_conj if c["miss_distance_km"] < 5]
    if close_others:
        top = close_others[0]
        items.append(_item("LOW", "catalog_conjunction",
                           f"{len(close_others)} close approach{'es' if len(close_others) != 1 else ''} "
                           f"under 5 km elsewhere in the catalog",
                           f"Closest: {top.get('primary')} and {top.get('secondary')}, "
                           f"{top['miss_distance_km']} km at {top.get('tca')}.",
                           {"type": "conjunction", "id": top.get("tca"),
                            "pair": [top.get("primary_norad") or top.get("primary"),
                                     top.get("secondary_norad") or top.get("secondary")]}))

    # Inventory matching is by product, not version, so group by asset and say
    # "verify" rather than claiming each CVE definitely applies.
    cve_list = cves(events)
    exposed = [c for c in cve_list if c["exposure"]]
    role = {i["asset"]: i["role"] for i in DEFAULT_INVENTORY}
    by_asset: Dict[str, List[dict]] = {}
    for c in exposed:
        for a in c["exposure"]:
            by_asset.setdefault(a, []).append(c)
    for asset, lst in by_asset.items():
        n_kev = sum(1 for c in lst if c["kev"])
        top = max(lst, key=lambda c: (c["kev"], c["epss"] or 0))
        sev = "HIGH" if n_kev else "MEDIUM" if (top["epss"] or 0) >= 0.1 else "LOW"
        items.append(_item(sev, "exposure",
                           f"{asset}: {len(lst)} known CVE{'s' if len(lst) != 1 else ''}"
                           + (f", {n_kev} actively exploited" if n_kev else ""),
                           f"{role.get(asset, '')}. Most urgent: {top['cve_id']}"
                           + (f" (EPSS {(top['epss'] or 0) * 100:.1f}%)" if top['epss'] is not None else "")
                           + ". Versions aren't inventoried, so confirm which apply.",
                           {"type": "asset", "id": asset}))

    kev_space = [c for c in cve_list if c["kev"] and c["segment"] != "general" and not c["exposure"]]
    for c in kev_space[:3]:
        items.append(_item("HIGH", "kev",
                           f"Actively exploited: {c['kev_product'] or c['cve_id']}",
                           f"{c['cve_id']} ({c['segment']}-segment software), added to CISA KEV "
                           f"{c['kev_date_added'] or ''}".strip(),
                           {"type": "cve", "id": c["cve_id"]}))

    w = space["space_weather"] or {}
    kp = w.get("kp_index")
    if kp is not None and kp >= 5:
        items.append(_item("HIGH" if kp >= 7 else "MEDIUM", "space_weather",
                           f"Geomagnetic storm, Kp {kp}",
                           "Expect degraded GNSS accuracy, HF comms and increased drag on LEO objects.",
                           {"type": "environment", "id": "kp"}))

    for i in iocs(events):
        if i.get("status") == "online":
            items.append(_item("MEDIUM", "indicator",
                               f"Active botnet C2: {i['ioc']}",
                               f"{i.get('malware') or 'malware'} controller online"
                               + (f", {i['as_name']}" if i.get("as_name") else ""),
                               {"type": "indicator", "id": i["ioc"]}))

    grouped: Dict[str, List[dict]] = {}
    for h in watch_hits or []:
        w_ = h.get("watch") or {}
        grouped.setdefault(str(w_.get("label") or w_.get("value")), []).append(h)
    for label, hs in grouped.items():
        worst = max(hs, key=lambda h: _RANK.get(h.get("severity", "INFO"), 0))
        # A watch flags something for you; the underlying signal (conjunction,
        # KEV, exposure) carries its own item, so a watch alone tops out at HIGH.
        sev = worst.get("severity", "INFO")
        sev = "HIGH" if _RANK.get(sev, 0) > _RANK["HIGH"] else sev
        items.append(_item(sev, "watch",
                           f"Watchlist: {label}",
                           worst.get("reason", "") + (f" (+{len(hs) - 1} more matches)" if len(hs) > 1 else ""),
                           {"type": "watch", "id": label}))

    for l in space["launches"]:
        try:
            net = datetime.fromisoformat(str(l.get("net")).replace("Z", "+00:00"))
        except ValueError:
            continue
        if timedelta(0) <= net - now <= timedelta(hours=48):
            items.append(_item("INFO", "launch", f"Launch within 48h: {l.get('name')}",
                               f"{l.get('provider') or ''} from {l.get('location') or l.get('pad') or 'TBD'}",
                               {"type": "launch", "id": l.get("name")}))

    items.sort(key=lambda i: -_RANK.get(i["severity"], 0))
    n_crit = sum(1 for i in items if i["severity"] == "CRITICAL")
    n_high = sum(1 for i in items if i["severity"] == "HIGH")
    posture = ("SEVERE" if n_crit >= 3 else "HIGH" if n_crit else "ELEVATED" if n_high
               else "GUARDED" if any(i["severity"] == "MEDIUM" for i in items) else "NOMINAL")
    reasons = []
    def _n(n, one, many):
        return f"{n} {one if n == 1 else many}"
    own_close = [c for c in own_conj if c["miss_distance_km"] < 10]
    if own_close:
        c = own_close[0]
        asset = c["primary"] if c.get("primary") in OWN_ASSETS else c.get("secondary")
        other = c.get("secondary") if asset == c.get("primary") else c.get("primary")
        reasons.append(f"{asset} has {_n(len(own_close), 'close approach', 'close approaches')} under 10 km "
                       f"(closest {c['miss_distance_km']} km with {other})")
    if exposed:
        reasons.append(f"{_n(len(exposed), 'known CVE', 'known CVEs')} in software you run, "
                       f"{sum(1 for c in exposed if c['kev'])} actively exploited")
    if kp is not None and kp >= 5:
        reasons.append(f"geomagnetic storm (Kp {kp})")
    return {
        "generated_at": now.isoformat(),
        "posture": posture,
        "posture_reason": (_sentence("; ".join(reasons)) if reasons
                           else "No significant space or cyber threats in current intel."),
        "counts": {"critical": n_crit, "high": n_high, "total": len(items)},
        "attention": items[:15],
        "feeds": feeds(events, now),
        "space_weather": w or None,
        "inventory": [{"asset": i["asset"], "role": i["role"]} for i in DEFAULT_INVENTORY],
        "own_assets": OWN_ASSETS,
    }

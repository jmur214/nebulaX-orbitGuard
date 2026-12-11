"""OSINT aggregation + /osint API (the distinct situational-awareness surface)."""
from datetime import datetime, timedelta, timezone

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import osint  # noqa: E402
from conftest import make_event  # noqa: E402

T0 = datetime(2026, 12, 3, 12, 0, 0, tzinfo=timezone.utc)


def ev(event_type, secs=0, severity="INFO", origin="x", payload=None):
    return {"timestamp": T0 + timedelta(seconds=secs), "origin_module": origin,
            "event_type": event_type, "severity": severity,
            "context": {}, "payload": payload or {}, "channel": "evidence"}


# --- pure aggregation -----------------------------------------------------

def test_satellites_dedupe_newest():
    events = [
        ev("TLE_UPDATE", 0, payload={"sat_name": "ISS", "country": "US", "geo_lat": 1, "geo_lng": 2}),
        ev("TLE_UPDATE", 60, payload={"sat_name": "ISS", "country": "US", "geo_lat": 9, "geo_lng": 9}),
        ev("TLE_UPDATE", 0, payload={"sat_name": "CSS", "country": "PRC"}),
    ]
    sats = osint.satellites(events)
    assert len(sats) == 2
    iss = next(s for s in sats if s["sat_name"] == "ISS")
    assert iss["geo_lat"] == 9              # newest wins


def test_satellites_same_name_different_norad_are_distinct():
    """Real catalogs reuse names (rocket bodies); NORAD id is the identity."""
    events = [
        ev("TLE_UPDATE", payload={"sat_name": "SL-16 R/B", "norad_id": 16182}),
        ev("TLE_UPDATE", payload={"sat_name": "SL-16 R/B", "norad_id": 17590}),
        ev("TLE_UPDATE", 60, payload={"sat_name": "SL-16 R/B", "norad_id": 17590, "geo_lat": 5}),
    ]
    sats = osint.satellites(events)
    assert [s["norad_id"] for s in sats] == [16182, 17590]
    assert sats[1]["geo_lat"] == 5


def test_cves_prioritised_kev_then_epss_then_cvss():
    events = [
        ev("VULN_REPORT", severity="HIGH", payload={"cve_id": "CVE-A", "cvss": 7.5, "epss": 0.1}),
        ev("VULN_REPORT", severity="CRITICAL", payload={"cve_id": "CVE-B", "cvss": 9.8, "kev": True, "epss": 0.9}),
        ev("VULN_REPORT", severity="CRITICAL", payload={"cve_id": "CVE-C", "cvss": 9.0, "epss": 0.5}),
    ]
    ordered = [c["cve_id"] for c in osint.cves(events)]
    assert ordered[0] == "CVE-B"            # KEV first
    assert ordered[1] == "CVE-C"            # higher EPSS next


def test_iocs_dedupe():
    events = [
        ev("IOC_REPORT", 0, payload={"ioc": "1.2.3.4", "malware": "Emotet"}),
        ev("IOC_REPORT", 60, payload={"ioc": "1.2.3.4", "malware": "Emotet"}),
        ev("IOC_REPORT", 0, payload={"ioc": "evil.com", "ioc_type": "domain"}),
    ]
    assert len(osint.iocs(events)) == 2


def test_overview_tiles():
    events = [
        ev("TLE_UPDATE", payload={"sat_name": "ISS", "country": "US"}),
        ev("TLE_UPDATE", payload={"sat_name": "CSS", "country": "PRC"}),
        ev("VULN_REPORT", severity="CRITICAL", payload={"cve_id": "CVE-B", "cvss": 9.8, "kev": True}),
        ev("IOC_REPORT", payload={"ioc": "1.2.3.4", "malware": "Emotet"}),
        ev("GNSS_INTERFERENCE", severity="HIGH", payload={"region": "Eastern Baltic"}),
    ]
    o = osint.overview(events)
    assert o["satellites"]["tracked"] == 2
    assert o["satellites"]["by_country"] == {"US": 1, "PRC": 1}
    assert o["cyber"]["cves"] == 1 and o["cyber"]["actively_exploited"] == 1
    assert o["cyber"]["indicators"] == 1
    assert o["rf"]["gnss_interference_alerts"] == 1
    assert o["rf"]["latest_region"] == "Eastern Baltic"


# --- endpoints ------------------------------------------------------------

async def seed(client):
    for p in [{"sat_name": "ISS (ZARYA)", "country": "US", "norad_id": 25544, "geo_lat": 1, "geo_lng": 2},
              {"sat_name": "CSS (TIANHE)", "country": "PRC", "norad_id": 48274}]:
        await client.post("/events/ingest", json=make_event(origin_module="space.tracker",
                          event_type="TLE_UPDATE", payload=p))
    await client.post("/events/ingest", json=make_event(origin_module="intel.cve-feeder",
                      event_type="VULN_REPORT", severity="CRITICAL",
                      payload={"cve_id": "CVE-2021-44228", "cvss": 10.0, "kev": True}))
    await client.post("/events/ingest", json=make_event(origin_module="intel.ioc-manager",
                      event_type="IOC_REPORT", severity="HIGH",
                      payload={"ioc": "45.142.212.61", "malware": "Emotet"}))


async def test_overview_endpoint(client):
    await seed(client)
    o = (await client.get("/osint/overview")).json()
    assert o["satellites"]["tracked"] == 2
    assert o["cyber"]["actively_exploited"] == 1


async def test_satellites_search_and_filter(client):
    await seed(client)
    assert (await client.get("/osint/satellites", params={"q": "zarya"})).json()["count"] == 1
    assert (await client.get("/osint/satellites", params={"country": "PRC"})).json()["count"] == 1


async def test_cves_kev_only(client):
    await seed(client)
    body = (await client.get("/osint/cves", params={"kev_only": "true"})).json()
    assert body["count"] == 1 and body["cves"][0]["cve_id"] == "CVE-2021-44228"


async def test_iocs_endpoint(client):
    await seed(client)
    assert (await client.get("/osint/iocs")).json()["count"] == 1


def test_space_sa_conjunctions_sorted_and_weather():
    events = [
        ev("CONJUNCTION", severity="MEDIUM", payload={"primary": "A", "secondary": "B", "miss_distance_km": 18.0}),
        ev("CONJUNCTION", severity="CRITICAL", payload={"primary": "C", "secondary": "D", "miss_distance_km": 0.8}),
        ev("LAUNCH_UPCOMING", payload={"name": "Falcon 9", "net": "2026-12-05T14:20:00Z"}),
        ev("SPACE_WEATHER", severity="MEDIUM", payload={"kp_index": 6.0, "geomagnetic_storm": True}),
    ]
    sa = osint.space_sa(events)
    assert [c["primary"] for c in sa["conjunctions"]] == ["C", "A"]   # closest first
    assert len(sa["launches"]) == 1
    assert sa["space_weather"]["geomagnetic_storm"] is True


def test_overview_includes_space_sa():
    events = [
        ev("CONJUNCTION", payload={"primary": "A", "secondary": "B", "miss_distance_km": 0.5}),
        ev("SPACE_WEATHER", payload={"kp_index": 7.0, "geomagnetic_storm": True}),
    ]
    o = osint.overview(events)
    assert o["space_sa"]["conjunction_warnings"] == 1
    assert o["space_sa"]["critical_conjunctions"] == 1
    assert o["space_sa"]["geomagnetic_storm"] is True
    assert o["space_sa"]["kp_index"] == 7.0


async def test_space_endpoint(client):
    await client.post("/events/ingest", json=make_event(origin_module="space.space-intel",
                      event_type="CONJUNCTION", severity="CRITICAL",
                      payload={"primary": "ASTRA-1", "secondary": "DEBRIS", "miss_distance_km": 0.8}))
    body = (await client.get("/osint/space")).json()
    assert len(body["conjunctions"]) == 1
    assert body["conjunctions"][0]["primary"] == "ASTRA-1"


# --- lookup + risk --------------------------------------------------------

def test_lookup_known_bad_ip():
    events = [ev("IOC_REPORT", payload={"ioc": "45.142.212.61", "malware": "Emotet"})]
    r = osint.lookup(events, "45.142.212.61")
    assert r["known_bad"] is True
    assert r["matches"][0]["malware"] == "Emotet"


def test_lookup_clean():
    r = osint.lookup([], "8.8.8.8")
    assert r["known_bad"] is False and r["match_count"] == 0


def test_lookup_satellite_and_cve():
    events = [ev("TLE_UPDATE", payload={"sat_name": "ISS (ZARYA)", "norad_id": 25544, "country": "US"}),
              ev("VULN_REPORT", severity="CRITICAL", payload={"cve_id": "CVE-2021-44228", "cvss": 10.0})]
    assert osint.lookup(events, "25544")["matches"][0]["kind"] == "satellite"
    assert osint.lookup(events, "cve-2021-44228")["matches"][0]["kind"] == "cve"


def test_risk_fuses_conjunction_and_environment():
    events = [
        ev("TLE_UPDATE", payload={"sat_name": "ASTRA-1", "country": "US"}),
        ev("CONJUNCTION", payload={"primary": "ASTRA-1", "secondary": "DEB", "miss_distance_km": 0.5}),
        ev("SPACE_WEATHER", payload={"geomagnetic_storm": True, "kp_index": 7}),
        ev("GNSS_INTERFERENCE", severity="HIGH", payload={"region": "Baltic"}),
        ev("VULN_REPORT", severity="CRITICAL", payload={"cve_id": "CVE-2021-44228", "kev": True,
                                                        "description": "Apache Log4j2 RCE"}),
    ]
    r = osint.risk(events)
    assert r["environment"]["geomagnetic_storm"] is True
    assert r["environment"]["gnss_interference"] is True
    assert r["environment"]["active_ground_segment_cves"] == 1    # log4j matches
    top = r["satellites_at_risk"][0]
    assert top["sat_name"] == "ASTRA-1"
    assert top["risk_level"] == "CRITICAL"       # 50 (sub-1km) + 15 storm + 10 gnss + 5 cve
    assert top["closest_conjunction_km"] == 0.5


async def test_lookup_and_risk_endpoints(client):
    await client.post("/events/ingest", json=make_event(origin_module="intel.ioc-manager",
                      event_type="IOC_REPORT", severity="HIGH",
                      payload={"ioc": "45.142.212.61", "malware": "Emotet"}))
    assert (await client.get("/osint/lookup", params={"indicator": "45.142.212.61"})).json()["known_bad"] is True
    assert "satellites_at_risk" in (await client.get("/osint/risk")).json()


# --- orbital elements, object class, CVE segment/exposure, briefing ---------

ISS_L2 = "2 25544  51.6301 170.2480 0007327  98.9691 261.2127 15.49739650598373"


def test_orbital_elements_iss():
    el = osint.orbital_elements(ISS_L2)
    assert el["inclination_deg"] == 51.63
    assert 92.5 < el["period_min"] < 93.5          # ~92.9 min
    assert 400 < el["perigee_km"] < 430 and 400 < el["apogee_km"] < 440
    assert el["regime"] == "LEO"


def test_orbital_elements_geo_and_bad_input():
    # a GEO object: ~1.0027 rev/day, near-zero eccentricity
    geo = osint.orbital_elements("2 99999   0.0500  90.0000 0001000 270.0000  90.0000  1.00270000    10")
    assert geo["regime"] == "GEO" and 35000 < geo["apogee_km"] < 36500
    assert osint.orbital_elements("garbage") is None


def test_object_category():
    assert osint.object_category("ISS (ZARYA)") == "payload"
    assert osint.object_category("SL-16 R/B") == "rocket_body"
    assert osint.object_category("COSMOS 2251 DEB") == "debris"


def test_satellites_carry_tle_and_elements():
    events = [ev("TLE_UPDATE", payload={"sat_name": "ISS (ZARYA)", "norad_id": 25544,
                                         "tle": {"line1": "1 25544U ...", "line2": ISS_L2}})]
    s = osint.satellites(events)[0]
    assert s["tle"]["line2"] == ISS_L2 and s["elements"]["regime"] == "LEO"
    assert s["category"] == "payload"


def test_cve_segment_and_exposure():
    cfs = {"description": "NASA cFS (Core Flight System) Aquila is vulnerable to path traversal"}
    assert osint.cve_segment(cfs) == "space"
    assert osint.cve_exposure(cfs) == ["NASA cFS"]
    ocfs = {"description": "In the Linux kernel, ocfs2: fix a deadlock"}
    assert osint.cve_segment(ocfs) == "ground"           # word-boundary: ocfs2 is not cFS
    assert osint.cve_exposure(ocfs) == ["Linux kernel"]
    assert osint.cve_segment({"description": "WordPress plugin XSS"}) == "general"
    crypto = {"description": "CryptoLib secures links for spacecraft running the core Flight System (cFS)"}
    assert osint.cve_segment(crypto) == "space" and osint.cve_exposure(crypto) == []


def test_briefing_groups_watch_hits():
    hits = [{"watch": {"label": "OpenSSH"}, "severity": "HIGH", "reason": "keyword match"},
            {"watch": {"label": "OpenSSH"}, "severity": "CRITICAL", "reason": "keyword match"}]
    b = osint.briefing([], hits, now=T0)
    w = [i for i in b["attention"] if i["kind"] == "watch"]
    assert len(w) == 1 and w[0]["severity"] == "HIGH" and "+1 more" in w[0]["detail"]   # capped


def test_briefing_ranks_and_postures():
    events = [
        ev("CONJUNCTION", payload={"primary": "ASTRA-1", "secondary": "DEB", "miss_distance_km": 0.6}),
        ev("VULN_REPORT", severity="HIGH", payload={"cve_id": "CVE-2025-25371", "cvss": 7.5, "epss": 0.006,
           "description": "NASA cFS (Core Flight System) Aquila path traversal"}),
        ev("VULN_REPORT", severity="CRITICAL", payload={"cve_id": "CVE-2024-6387", "cvss": 8.1, "kev": True,
           "epss": 0.99, "description": "A signal handler race condition was found in OpenSSH's server"}),
        ev("SPACE_WEATHER", payload={"kp_index": 7.0, "geomagnetic_storm": True}),
        ev("IOC_REPORT", payload={"ioc": "50.16.16.211", "status": "online", "malware": "QakBot"}),
    ]
    b = osint.briefing(events, now=T0)
    assert b["posture"] == "HIGH"                     # criticals present, fewer than 3
    sev = [i["severity"] for i in b["attention"]]
    assert sev == sorted(sev, key=lambda x: -osint._RANK[x])
    kinds = {i["kind"] for i in b["attention"]}
    assert {"conjunction", "exposure", "space_weather", "indicator"} <= kinds
    ssh = next(i for i in b["attention"] if i["kind"] == "exposure" and "OpenSSH" in i["title"])
    assert ssh["severity"] == "HIGH" and "actively exploited" in ssh["title"]
    assert "CVE-2024-6387" in ssh["detail"] and "confirm" in ssh["detail"]
    assert b["posture_reason"].startswith("ASTRA-1 has 1 close approach under 10 km (closest 0.6 km with DEB)")
    assert "known CVEs in software you run" in b["posture_reason"] and b["posture_reason"].endswith(".")


def test_briefing_nominal_when_quiet():
    b = osint.briefing([ev("SPACE_WEATHER", payload={"kp_index": 2.0})], now=T0)
    assert b["posture"] == "NOMINAL" and b["attention"] == []


def test_feed_health():
    events = [ev("TLE_UPDATE", 0, payload={"sat_name": "A", "feed_mode": "live"}),
              ev("VULN_REPORT", -4 * 3600, payload={"cve_id": "X", "feed_mode": "cached"})]
    f = {x["id"]: x for x in osint.feeds(events, now=T0 + timedelta(seconds=30))}
    assert f["satellites"]["status"] == "live"
    assert f["vulnerabilities"]["status"] == "stale"   # 4h old, expected hourly
    assert f["launches"]["status"] == "offline"


async def test_briefing_endpoint(client):
    await client.post("/events/ingest", json=make_event(origin_module="space.space-intel",
                      event_type="CONJUNCTION", severity="CRITICAL",
                      payload={"primary": "ASTRA-1", "secondary": "DEB", "miss_distance_km": 0.6}))
    b = (await client.get("/osint/briefing")).json()
    assert b["posture"] == "HIGH"
    assert b["attention"][0]["kind"] == "conjunction"
    assert {f["id"] for f in b["feeds"]} >= {"satellites", "conjunctions"}


def test_briefing_prioritises_own_assets_over_catalog():
    events = [
        ev("CONJUNCTION", payload={"primary": "SAOCOM 1B", "secondary": "SL-14 R/B", "primary_norad": 46265,
                                   "secondary_norad": 15945, "miss_distance_km": 1.66, "tca": "2026-12-10T00:11:23Z"}),
        ev("CONJUNCTION", payload={"primary": "SL-16 R/B", "secondary": "SL-16 R/B", "primary_norad": 16182,
                                   "secondary_norad": 17590, "miss_distance_km": 1.71, "tca": "2026-12-08T13:59:16Z"}),
        ev("CONJUNCTION", payload={"primary": "ASTRA-1", "secondary": "ACS3", "primary_norad": 99001,
                                   "secondary_norad": 59588, "miss_distance_km": 5.3, "relative_speed_km_s": 11.39,
                                   "tca": "2026-12-08T00:32:06Z", "ric_km": {"radial": -0.399}}),
    ]
    b = osint.briefing(events, now=T0)
    conj = [i for i in b["attention"] if i["kind"] == "conjunction"]
    assert len(conj) == 1 and conj[0]["title"] == "ASTRA-1: close approach with ACS3"
    assert conj[0]["severity"] == "MEDIUM" and "radial separation 0.399 km" in conj[0]["detail"]
    cat = [i for i in b["attention"] if i["kind"] == "catalog_conjunction"]
    assert cat[0]["severity"] == "LOW" and cat[0]["title"].startswith("2 close approaches under 5 km")
    assert b["posture"] == "GUARDED"           # others' near misses don't raise our posture
    # same-named pairs at different TCAs stay distinct encounters
    assert len(osint.space_sa(events)["conjunctions"]) == 3

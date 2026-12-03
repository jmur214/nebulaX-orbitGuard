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

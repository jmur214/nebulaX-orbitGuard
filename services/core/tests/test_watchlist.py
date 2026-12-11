"""Watchlist matching + /osint/watchlist API."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import watchlist  # noqa: E402
from conftest import make_event  # noqa: E402


def ev(event_type, severity="INFO", payload=None, ctx=None):
    return {"event_type": event_type, "severity": severity,
            "payload": payload or {}, "context": ctx or {}}


def test_satellite_conjunction_hit():
    wl = [{"type": "satellite", "value": "ASTRA-1"}]
    events = [ev("CONJUNCTION", "CRITICAL", {"primary": "ASTRA-1", "secondary": "DEB", "miss_distance_km": 0.8})]
    hits = watchlist.evaluate(wl, events)
    assert len(hits) == 1
    assert hits[0]["severity"] == "CRITICAL"
    assert "close approach" in hits[0]["reason"]


def test_satellite_hit_on_either_side_of_an_encounter():
    wl = [{"type": "satellite", "value": "ACS3"}]
    events = [ev("CONJUNCTION", "MEDIUM", {"primary": "ASTRA-1", "secondary": "ACS3", "miss_distance_km": 5.3})]
    assert watchlist.evaluate(wl, events)[0]["reason"] == "close approach 5.3 km with ASTRA-1"


def test_ip_indicator_hit():
    wl = [{"type": "ip", "value": "45.142.212.61"}]
    events = [ev("IOC_REPORT", "HIGH", {"ioc": "45.142.212.61", "malware": "Emotet"})]
    assert watchlist.evaluate(wl, events)[0]["reason"].startswith("indicator seen")


def test_cve_kev_hit():
    wl = [{"type": "cve", "value": "CVE-2021-44228"}]
    events = [ev("VULN_REPORT", "CRITICAL", {"cve_id": "CVE-2021-44228", "kev": True})]
    assert "actively exploited" in watchlist.evaluate(wl, events)[0]["reason"]


def test_keyword_hit():
    wl = [{"type": "keyword", "value": "log4j"}]
    events = [ev("VULN_REPORT", "HIGH", {"cve_id": "CVE-X", "description": "Apache Log4j2 RCE"})]
    assert len(watchlist.evaluate(wl, events)) == 1


def test_no_false_hit():
    wl = [{"type": "ip", "value": "1.1.1.1"}]
    events = [ev("IOC_REPORT", "HIGH", {"ioc": "45.142.212.61"})]
    assert watchlist.evaluate(wl, events) == []


# --- endpoints ------------------------------------------------------------

async def test_watchlist_crud_and_hits(client):
    # add
    r = await client.post("/osint/watchlist", json={"type": "ip", "value": "45.142.212.61", "label": "known C2"})
    assert r.status_code == 200
    wid = r.json()["id"]
    assert len((await client.get("/osint/watchlist")).json()["watchlist"]) == 1

    # ingest matching intel -> a hit
    await client.post("/events/ingest", json=make_event(origin_module="intel.ioc-manager",
                      event_type="IOC_REPORT", severity="HIGH",
                      payload={"ioc": "45.142.212.61", "malware": "Emotet"}))
    hits = (await client.get("/osint/watchlist/hits")).json()
    assert hits["count"] == 1

    # delete
    assert (await client.delete(f"/osint/watchlist/{wid}")).json()["removed"] == 1
    assert (await client.get("/osint/watchlist/hits")).json()["count"] == 0


async def test_watchlist_rejects_bad_type(client):
    r = await client.post("/osint/watchlist", json={"type": "nonsense", "value": "x"})
    assert r.status_code == 422

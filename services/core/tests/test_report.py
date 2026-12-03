"""OSINT report builder + /osint/report export endpoint."""
import sys
from datetime import datetime, timezone
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import report as report_mod  # noqa: E402
from conftest import make_event  # noqa: E402


def ev(event_type, severity="INFO", payload=None):
    return {"timestamp": datetime(2026, 12, 3, tzinfo=timezone.utc),
            "event_type": event_type, "severity": severity,
            "context": {}, "payload": payload or {}, "channel": "evidence"}


def _sample_events():
    return [
        ev("TLE_UPDATE", payload={"sat_name": "ASTRA-1", "country": "US"}),
        ev("CONJUNCTION", "CRITICAL", {"primary": "ASTRA-1", "secondary": "DEB", "miss_distance_km": 0.6}),
        ev("SPACE_WEATHER", "MEDIUM", {"kp_index": 6.0, "geomagnetic_storm": True}),
        ev("GNSS_INTERFERENCE", "HIGH", {"region": "Baltic"}),
        ev("VULN_REPORT", "CRITICAL", {"cve_id": "CVE-2021-44228", "cvss": 10.0, "kev": True,
                                       "epss": 0.97, "description": "Apache Log4j2 RCE"}),
        ev("IOC_REPORT", "HIGH", {"ioc": "45.142.212.61", "malware": "Emotet"}),
        ev("LAUNCH_UPCOMING", payload={"name": "Falcon 9", "net": "2026-12-05T14:20:00Z"}),
    ]


def test_build_summary_and_risk():
    r = report_mod.build(_sample_events())
    assert r["summary"]["actively_exploited"] == 1
    assert r["summary"]["geomagnetic_storm"] is True
    assert r["summary"]["critical_conjunctions"] == 1
    assert r["environment"]["gnss_interference"] is True
    assert r["satellites_at_risk"][0]["sat_name"] == "ASTRA-1"
    assert r["satellites_at_risk"][0]["risk_level"] == "CRITICAL"


def test_render_markdown_contains_key_facts():
    md = report_mod.render_markdown(report_mod.build(_sample_events()))
    assert "# OrbitGuard OSINT" in md
    assert "CVE-2021-44228" in md
    assert "ASTRA-1" in md
    assert "45.142.212.61" in md


def test_render_html_is_escaped_and_selfcontained():
    events = _sample_events()
    events.append(ev("IOC_REPORT", "HIGH", {"ioc": "<script>evil</script>", "malware": "x"}))
    h = report_mod.render_html(report_mod.build(events))
    assert h.startswith("<!doctype html>")
    assert "<script>evil" not in h          # escaped
    assert "&lt;script&gt;evil" in h


async def test_report_endpoints(client):
    await client.post("/events/ingest", json=make_event(origin_module="intel.cve-feeder",
                      event_type="VULN_REPORT", severity="CRITICAL",
                      payload={"cve_id": "CVE-2021-44228", "cvss": 10.0, "kev": True}))
    html_resp = await client.get("/osint/report")
    assert html_resp.status_code == 200
    assert "text/html" in html_resp.headers["content-type"]
    assert "OrbitGuard OSINT" in html_resp.text

    md_resp = await client.get("/osint/report", params={"format": "md"})
    assert "text/markdown" in md_resp.headers["content-type"]
    assert "# OrbitGuard OSINT" in md_resp.text

    json_resp = await client.get("/osint/report", params={"format": "json"})
    assert json_resp.json()["summary"]["actively_exploited"] == 1

    bad = await client.get("/osint/report", params={"format": "xml"})
    assert bad.status_code == 422

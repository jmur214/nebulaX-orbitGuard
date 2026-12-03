"""Space-intel OSINT parsers (launches, space weather, conjunctions)."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import sources  # noqa: E402

CACHE = Path(__file__).resolve().parents[1] / "cached"


def load(name):
    return json.loads((CACHE / name).read_text())


def test_launches():
    events = sources.parse_launches(load("launches.json"))
    assert len(events) == 2
    f9 = events[0]
    assert f9["event_meta"]["event_type"] == "LAUNCH_UPCOMING"
    assert f9["payload"]["provider"] == "SpaceX"
    assert f9["payload"]["country"] == "USA"
    assert "Starlink" in f9["payload"]["name"]


def test_kp_storm_is_severe():
    events = sources.parse_kp(load("kp.json"))
    assert len(events) == 1
    w = events[0]["payload"]
    assert w["kp_index"] == 6.0
    assert w["geomagnetic_storm"] is True
    assert events[0]["event_meta"]["severity"] == "MEDIUM"      # kp 6 -> MEDIUM band
    assert "degraded" in w["note"]


def test_kp_quiet():
    rows = [["time_tag", "Kp", "f"], ["2026-12-03 09:00:00", "2", "2.0"]]
    w = sources.parse_kp(rows)[0]["payload"]
    assert w["geomagnetic_storm"] is False


def test_kp_handles_header_only():
    assert sources.parse_kp([["time_tag", "Kp", "f"]]) == []


def test_conjunctions_severity_by_miss_distance():
    events = sources.parse_conjunctions(load("conjunctions.json"))
    assert len(events) == 3
    by_sev = {e["payload"]["primary"]: e["event_meta"]["severity"] for e in events}
    assert by_sev["ASTRA-1 (LEO IMAGING)"] == "CRITICAL"   # 0.8 km
    assert by_sev["NOAA 19"] == "HIGH"                     # 3.2 km
    assert by_sev["ISS (ZARYA)"] == "MEDIUM"               # 18 km
    astra = next(e for e in events if e["payload"]["primary"] == "ASTRA-1 (LEO IMAGING)")
    assert astra["payload"]["secondary"] == "COSMOS 2251 DEB"
    assert astra["context"]["related_asset_id"] == "ASTRA-1 (LEO IMAGING)"


def test_conjunctions_missing_distance():
    ev = sources.parse_conjunctions([{"sat_a": "X", "sat_b": "Y"}])[0]
    assert ev["event_meta"]["severity"] == "INFO"
    assert ev["payload"]["miss_distance_km"] is None

"""Space-intel OSINT parsers (launches, space weather, conjunctions)."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import sources  # noqa: E402

CACHE = Path(__file__).resolve().parents[1] / "cached"


def load(name):
    return json.loads((CACHE / name).read_text())


def test_launches_list_mode_real_sample():
    """Cached sample is a real Launch Library `mode=list` response, where
    provider / pad / location are flat strings."""
    events = sources.parse_launches(load("launches.json"))
    assert len(events) == 8
    first = events[0]
    assert first["event_meta"]["event_type"] == "LAUNCH_UPCOMING"
    assert first["payload"]["provider"] == "SpaceX"
    assert first["payload"]["pad"] == "Space Launch Complex 40"
    assert "Cape Canaveral" in first["payload"]["location"]
    assert first["payload"]["net"] == "2026-12-04T12:55:00Z"


def test_launches_normal_mode_nested_objects():
    body = {"results": [{
        "name": "Falcon 9 Block 5 | Starlink", "net": "2026-12-05T14:20:00Z",
        "status": {"abbrev": "Go"},
        "launch_service_provider": {"name": "SpaceX"},
        "pad": {"name": "SLC-40", "location": {"name": "Cape Canaveral", "country_code": "USA"}},
    }]}
    p = sources.parse_launches(body)[0]["payload"]
    assert (p["provider"], p["pad"], p["location"], p["country"]) == \
        ("SpaceX", "SLC-40", "Cape Canaveral", "USA")


def test_kp_object_format_real_sample():
    """NOAA now serves an array of objects; the cached sample is that format."""
    events = sources.parse_kp(load("kp.json"))
    assert len(events) == 1
    w = events[0]["payload"]
    assert w["kp_index"] == 2.0 and w["geomagnetic_storm"] is False
    assert w["time"] == "2026-09-03T18:00:00"
    assert len(w["history"]) == 24 and w["history"][-1]["kp"] == 2.0


def test_kp_storm_is_severe():
    rows = [["time_tag", "Kp", "f"], ["2026-12-03 06:00:00", "3", "3.0"],
            ["2026-12-03 09:00:00", "6", "6.0"]]
    events = sources.parse_kp(rows)
    w = events[0]["payload"]
    assert w["kp_index"] == 6.0
    assert w["geomagnetic_storm"] is True
    assert events[0]["event_meta"]["severity"] == "MEDIUM"      # kp 6 -> MEDIUM band
    assert "degraded" in w["note"]


def test_kp_skips_malformed_rows():
    assert sources.parse_kp([{"time_tag": "x"}, {"time_tag": "t", "Kp": 4.33}])[0]["payload"]["kp_index"] == 4.33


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

"""RF capture decode — the receive-only normalization used by replay and the
real RTL-SDR feed alike. Also validates the shipped sample capture."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import decode  # noqa: E402

CAPTURE = Path(__file__).resolve().parents[1] / "captures" / "sample_adsb_gps.jsonl"


def test_nominal_gps_is_informational():
    e = decode.normalize({"kind": "adsb_gps", "gps_integrity": 0.95, "aircraft": 40})
    assert e["event_meta"]["event_type"] == "RF_SIGNAL_CAPTURED"
    assert e["event_meta"]["severity"] == "INFO"


def test_degraded_gps_flags_interference():
    e = decode.normalize({"kind": "adsb_gps", "gps_integrity": 0.3, "aircraft": 48,
                          "region": "Eastern Baltic"})
    assert e["event_meta"]["event_type"] == "GNSS_INTERFERENCE"
    assert e["event_meta"]["severity"] == "HIGH"
    assert e["payload"]["region"] == "Eastern Baltic"
    assert "interference" in e["payload"]["note"].lower()


def test_pass_event():
    e = decode.normalize({"kind": "pass", "sat_name": "METEOR-M2", "freq_mhz": 137.1,
                          "doppler_khz": 3.1})
    assert e["event_meta"]["event_type"] == "SATELLITE_PASS_RF"
    assert e["payload"]["sat_name"] == "METEOR-M2"
    assert e["payload"]["doppler_khz"] == 3.1


def test_signal_event():
    e = decode.normalize({"kind": "signal", "freq_mhz": 137.1, "snr_db": 8.0})
    assert e["event_meta"]["event_type"] == "RF_SIGNAL_CAPTURED"


def test_unknown_kind_is_ignored():
    assert decode.normalize({"kind": "mystery"}) is None


def test_origin_is_space_not_red():
    e = decode.normalize({"kind": "adsb_gps", "gps_integrity": 0.3})
    assert e["event_meta"]["origin_module"] == "space.rf-ingest"


def test_sample_capture_is_valid_and_contains_an_interference_event():
    records = [json.loads(ln) for ln in CAPTURE.read_text().splitlines()
               if ln.strip() and not ln.startswith("#")]
    assert len(records) >= 5
    events = [decode.normalize(r) for r in records]
    assert all(e is not None for e in events)
    assert any(e["event_meta"]["event_type"] == "GNSS_INTERFERENCE" for e in events)
    assert any(e["event_meta"]["event_type"] == "SATELLITE_PASS_RF" for e in events)

"""Normalize RF capture records into NebulaX evidence events.

The RF pipeline is receive-only. Records come from one of two sources:
  - a recorded/sample capture replayed for demos (no hardware), or
  - a real RTL-SDR feed pushed by the ground-station Pi (see README).

Either way they share this record shape (one JSON object per line):
  {"offset_s": 0, "kind": "adsb_gps|pass", "freq_mhz": 1090.0, "snr_db": 12.3,
   "gps_integrity": 0.4, "aircraft": 37, "sat_name": "METEOR-M2", "region": "Baltic"}

Pure functions, unit-tested; the service just paces and posts them.
"""
from __future__ import annotations

from typing import Optional

# Below this fraction of aircraft reporting good GPS integrity, treat the area
# as experiencing interference (the method GPSJam uses on ADS-B data).
GPS_INTEGRITY_THRESHOLD = 0.6


def normalize(record: dict) -> Optional[dict]:
    """Map one capture record to a UniversalEvent body, or None if unusable."""
    kind = record.get("kind")
    if kind == "adsb_gps":
        return _gnss_event(record)
    if kind == "pass":
        return _pass_event(record)
    if kind == "signal":
        return _signal_event(record)
    return None


def _base(event_type: str, severity: str, payload: dict, asset: str = "GROUND-STATION") -> dict:
    return {
        "event_meta": {
            "origin_module": "space.rf-ingest",
            "event_type": event_type,
            "severity": severity,
            "classification": "SIMULATION",
        },
        "context": {"related_asset_id": asset},
        "payload": payload,
    }


def _gnss_event(r: dict) -> dict:
    integrity = float(r.get("gps_integrity", 1.0))
    aircraft = int(r.get("aircraft", 0))
    degraded = integrity < GPS_INTEGRITY_THRESHOLD
    sev = "HIGH" if degraded else "INFO"
    etype = "GNSS_INTERFERENCE" if degraded else "RF_SIGNAL_CAPTURED"
    note = ("Degraded GPS integrity across tracked aircraft — likely GNSS interference"
            if degraded else "Nominal GPS integrity")
    return _base(etype, sev, {
        "band": "ADS-B 1090 MHz",
        "gps_integrity": round(integrity, 3),
        "aircraft_observed": aircraft,
        "region": r.get("region", "unknown"),
        "note": note,
        "source": r.get("source", "replay"),
    })


def _pass_event(r: dict) -> dict:
    return _base("SATELLITE_PASS_RF", "INFO", {
        "sat_name": r.get("sat_name", "UNKNOWN"),
        "freq_mhz": r.get("freq_mhz"),
        "snr_db": r.get("snr_db"),
        "doppler_khz": r.get("doppler_khz"),
        "note": "Downlink captured during predicted pass",
        "source": r.get("source", "replay"),
    })


def _signal_event(r: dict) -> dict:
    return _base("RF_SIGNAL_CAPTURED", "INFO", {
        "freq_mhz": r.get("freq_mhz"),
        "snr_db": r.get("snr_db"),
        "note": r.get("note", "RF signal captured"),
        "source": r.get("source", "replay"),
    })

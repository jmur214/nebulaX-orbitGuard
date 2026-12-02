"""Forward Suricata alerts (eve.json) to the NebulaX evidence stream.

Suricata watches the lab network and writes one JSON object per line to
eve.json. This tails that file and turns each `alert` record into an evidence
event (origin blue.ids.suricata). Everything else in eve.json (flows, stats,
protocol logs) is ignored for now.
"""
import json
import os
import time
from typing import Iterator, Optional

import requests

CORE_HOST = os.getenv("CORE_HOST", "127.0.0.1")
INGEST_URL = f"http://{CORE_HOST}:8000/events/ingest"
EVE_PATH = os.getenv("EVE_PATH", "/var/log/suricata/eve.json")
SENSOR_NAME = os.getenv("SENSOR_NAME", "lab-net-sensor-01")

# Suricata severity: 1 = most severe.
SEVERITY_MAP = {1: "HIGH", 2: "MEDIUM", 3: "LOW"}


def _first(value):
    if isinstance(value, list):
        return value[0] if value else None
    return value


def alert_to_event(eve: dict) -> Optional[dict]:
    """Map one eve.json record to a UniversalEvent body, or None if not an alert."""
    if eve.get("event_type") != "alert":
        return None
    alert = eve.get("alert") or {}
    meta = alert.get("metadata") or {}
    dest = f"{eve.get('dest_ip')}:{eve.get('dest_port')}" if eve.get("dest_port") else eve.get("dest_ip")
    http = eve.get("http") or {}
    return {
        "event_meta": {
            "origin_module": "blue.ids.suricata",
            "event_type": "THREAT_DETECTED",
            "severity": SEVERITY_MAP.get(alert.get("severity"), "LOW"),
            "classification": "SIMULATION",
        },
        "context": {
            "related_ip": eve.get("src_ip"),
            "related_asset_id": dest,
            "mitre_attack_id": _first(meta.get("mitre_technique_id")),
        },
        "payload": {
            "alert_title": alert.get("signature"),
            "signature_id": alert.get("signature_id"),
            "category": alert.get("category"),
            "tactic": _first(meta.get("mitre_tactic")),
            "proto": eve.get("proto"),
            "app_proto": eve.get("app_proto"),
            "src": f"{eve.get('src_ip')}:{eve.get('src_port')}",
            "dest": dest,
            "http_method": http.get("http_method"),
            "http_url": http.get("url"),
            "sensor": SENSOR_NAME,
            "sensor_timestamp": eve.get("timestamp"),
        },
    }


def follow(path: str, poll: float = 0.5) -> Iterator[str]:
    """Yield new lines appended to `path`, surviving the file not existing yet
    and log rotation/truncation."""
    fh = None
    inode = None
    while True:
        if fh is None:
            try:
                fh = open(path, "r")
                inode = os.fstat(fh.fileno()).st_ino
                fh.seek(0, os.SEEK_END)
            except FileNotFoundError:
                time.sleep(poll)
                continue
        line = fh.readline()
        if line:
            yield line
            continue
        try:
            st = os.stat(path)
            if st.st_ino != inode or st.st_size < fh.tell():
                fh.close()
                fh = None  # rotated or truncated: reopen from the start
                fh = open(path, "r")
                inode = os.fstat(fh.fileno()).st_ino
                continue
        except FileNotFoundError:
            pass
        time.sleep(poll)


def main():
    print(f" [ Suricata shipper ] {EVE_PATH} -> {INGEST_URL}")
    for line in follow(EVE_PATH):
        try:
            event = alert_to_event(json.loads(line))
        except json.JSONDecodeError:
            continue
        if not event:
            continue
        try:
            r = requests.post(INGEST_URL, json=event, timeout=3)
            print(f" [IDS] {event['payload']['alert_title']} "
                  f"{event['payload']['src']} -> {event['payload']['dest']} ({r.status_code})")
        except requests.RequestException as e:
            print(f" [!] Ship failed: {e}")


if __name__ == "__main__":
    main()

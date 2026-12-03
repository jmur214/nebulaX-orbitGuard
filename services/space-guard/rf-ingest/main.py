"""RF ingest — receive-only RF pipeline for the ground station.

Replays a recorded capture (so the space picture works with no hardware) into
the evidence stream, paced to feel live. When the real RTL-SDR + Raspberry Pi
are connected, point RF_SOURCE at the Pi's decoded-event feed instead (see
README). Nothing here transmits.
"""
import json
import os
import time

import requests

from decode import normalize

CORE_HOST = os.getenv("CORE_HOST", "nebulax-core")
INGEST_URL = f"http://{CORE_HOST}:8000/events/ingest"
CAPTURE = os.getenv("RF_CAPTURE", os.path.join(os.path.dirname(__file__),
                                               "captures", "sample_adsb_gps.jsonl"))
# Seconds between replayed records (the capture also carries relative offsets;
# this is a simple fixed cadence for the demo).
INTERVAL = float(os.getenv("RF_INTERVAL", "6"))
LOOP = os.getenv("RF_LOOP", "true").lower() == "true"


def load_capture(path):
    records = []
    with open(path) as fh:
        for line in fh:
            line = line.strip()
            if line and not line.startswith("#"):
                try:
                    records.append(json.loads(line))
                except json.JSONDecodeError:
                    pass
    return records


def post(event):
    try:
        requests.post(INGEST_URL, json=event, timeout=3)
        p = event["payload"]
        print(f" [RF] {event['event_meta']['event_type']} "
              f"{p.get('region') or p.get('sat_name') or p.get('band') or ''} "
              f"(src={p.get('source')})")
    except requests.RequestException as e:
        print(f" [!] RF post failed: {e}")


def main():
    records = load_capture(CAPTURE)
    print(f" [ RF Ingest ] receive-only replay of {len(records)} records from "
          f"{os.path.basename(CAPTURE)} -> {INGEST_URL}")
    if not records:
        print(" [!] no capture records; nothing to replay")
        return
    while True:
        for rec in records:
            event = normalize(rec)
            if event:
                post(event)
            time.sleep(INTERVAL)
        if not LOOP:
            break


if __name__ == "__main__":
    main()

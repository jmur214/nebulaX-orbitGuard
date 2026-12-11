"""Space-intel feeder — launches, space weather, and conjunction warnings.

Three real free OSINT sources, each live-when-reachable and cached-when-not,
republished as events for the OSINT tool's space situational awareness.
"""
import json
import os
import time

import requests

from sources import parse_launches, parse_kp, parse_conjunctions

CORE_HOST = os.getenv("CORE_HOST", "nebulax-core")
INGEST_URL = f"http://{CORE_HOST}:8000/events/ingest"
LAUNCH_URL = "https://ll.thespacedevs.com/2.2.0/launch/upcoming/?limit=10&mode=list"
KP_URL = "https://services.swpc.noaa.gov/products/noaa-planetary-k-index.json"
# Conjunctions are computed by sat-feed's own screening of the catalog. Set
# CONJUNCTION_URL to also ingest an external feed (Space-Track CDMs, SOCRATES)
# normalised to {sat_a, sat_b, tca, miss_km, prob}. The bundled
# cached/conjunctions.json is a parser test fixture and is not published.
CONJUNCTION_URL = os.getenv("CONJUNCTION_URL")
REFRESH_MIN = int(os.getenv("SPACE_INTEL_REFRESH_MIN", "60"))
_CACHE = os.path.join(os.path.dirname(__file__), "cached")


def _json(url, cached):
    try:
        r = requests.get(url, timeout=20)
        r.raise_for_status()
        return r.json(), "live"
    except (requests.RequestException, ValueError):
        with open(os.path.join(_CACHE, cached)) as fh:
            return json.load(fh), "cached"


def collect():
    events = []
    launches, s1 = _json(LAUNCH_URL, "launches.json")
    events += parse_launches(launches)
    kp, s2 = _json(KP_URL, "kp.json")
    events += parse_kp(kp)
    s3 = None
    if CONJUNCTION_URL:
        conj, s3 = _json(CONJUNCTION_URL, "conjunctions.json")
        events += parse_conjunctions(conj)
    mode = {"LAUNCH_UPCOMING": s1, "SPACE_WEATHER": s2, "CONJUNCTION": s3}
    for ev in events:   # lets the OSINT tool show live vs cached per feed
        ev["payload"]["feed_mode"] = mode.get(ev["event_meta"]["event_type"], "cached")
    return events, (s1, s2, s3)


def main():
    print(f" [ space-intel ] launches + space weather + conjunctions -> {INGEST_URL}")
    while True:
        events, sources = collect()
        for ev in events:
            try:
                requests.post(INGEST_URL, json=ev, timeout=3)
            except requests.RequestException:
                pass
        print(f" [ space-intel ] published {len(events)} items "
              f"(launches={sources[0]}, weather={sources[1]}, conjunctions={sources[2]})")
        time.sleep(REFRESH_MIN * 60)


if __name__ == "__main__":
    main()

"""Satellite feeder — the lean, reliable way to populate the globe with real
objects.

OSINT source: live NORAD TLEs from CelesTrak. If the fetch fails (no internet,
rate limit, DNS), it falls back to a bundled cached real TLE set, so the globe
is never empty — the same live-or-cached pattern that makes the data
demo-safe and tool-ready. No ML and no Space-Track account needed; the heavy
`space-tracker` still does full ML attribution + the war detector.
"""
import os
import time

import requests

from tle import positions

CORE_HOST = os.getenv("CORE_HOST", "nebulax-core")
INGEST_URL = f"http://{CORE_HOST}:8000/events/ingest"

# CelesTrak group to track (visual = ~160 bright objects, a nicely populated
# globe; "stations", "active", "weather", "starlink" etc. also work).
CELESTRAK_GROUP = os.getenv("CELESTRAK_GROUP", "visual")
CELESTRAK_URL = f"https://celestrak.org/NORAD/elements/gp.php?GROUP={CELESTRAK_GROUP}&FORMAT=tle"
CACHED_TLE = os.path.join(os.path.dirname(__file__), "cached", "cached_tles.txt")

MAX_SATS = int(os.getenv("MAX_SATS", "120"))          # keep the globe readable
POSITION_REFRESH_SEC = int(os.getenv("POSITION_REFRESH_SEC", "20"))
TLE_REFRESH_MIN = int(os.getenv("TLE_REFRESH_MIN", "60"))


def fetch_tles():
    """Return (tle_text, source). Live CelesTrak, else the bundled cache."""
    try:
        r = requests.get(CELESTRAK_URL, timeout=15)
        r.raise_for_status()
        if r.text.strip() and r.text.lstrip().startswith(("0 ", "1 ")) or "\n1 " in r.text:
            return r.text, "celestrak-live"
    except requests.RequestException as e:
        print(f" [ sat-feed ] CelesTrak fetch failed ({e}); using cached TLEs")
    with open(CACHED_TLE) as fh:
        return fh.read(), "cached"


def emit(sat):
    event = {
        "event_meta": {"origin_module": "space.tracker", "event_type": "TLE_UPDATE",
                       "severity": "INFO", "classification": "SIMULATION"},
        "context": {"related_asset_id": sat["sat_name"]},
        "payload": sat,
    }
    try:
        requests.post(INGEST_URL, json=event, timeout=3)
    except requests.RequestException:
        pass


def main():
    print(f" [ sat-feed ] group={CELESTRAK_GROUP} max={MAX_SATS} -> {INGEST_URL}")
    tle_text, source = fetch_tles()
    last_tle_fetch = time.time()
    first = True
    while True:
        if time.time() - last_tle_fetch > TLE_REFRESH_MIN * 60:
            tle_text, source = fetch_tles()
            last_tle_fetch = time.time()
        sats = positions(tle_text, limit=MAX_SATS)
        for s in sats:
            s["feed_mode"] = "cached" if source == "cached" else "live"
            emit(s)
        if first:
            print(f" [ sat-feed ] {len(sats)} satellites ({source})")
            first = False
        time.sleep(POSITION_REFRESH_SEC)


if __name__ == "__main__":
    main()

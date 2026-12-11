"""Satellite feeder — the lean, reliable way to populate the globe with real
objects.

OSINT source: live NORAD TLEs from CelesTrak. If the fetch fails (no internet,
rate limit, DNS), it falls back to a bundled cached real TLE set, so the globe
is never empty — the same live-or-cached pattern that makes the data
demo-safe and tool-ready. No ML and no Space-Track account needed; the heavy
`space-tracker` still does full ML attribution + the war detector.
"""
import json
import os
import time

import requests

import screening
from tle import load_satcat, positions

CORE_HOST = os.getenv("CORE_HOST", "nebulax-core")
INGEST_URL = f"http://{CORE_HOST}:8000/events/ingest"

# CelesTrak group to track (visual = ~160 bright objects, a nicely populated
# globe; "stations", "active", "weather", "starlink" etc. also work).
CELESTRAK_GROUP = os.getenv("CELESTRAK_GROUP", "visual")
CELESTRAK_URL = f"https://celestrak.org/NORAD/elements/gp.php?GROUP={CELESTRAK_GROUP}&FORMAT=tle"
CACHED_TLE = os.path.join(os.path.dirname(__file__), "cached", "cached_tles.txt")

MAX_SATS = int(os.getenv("MAX_SATS", "400"))          # keep the globe readable
_CACHE = os.path.join(os.path.dirname(__file__), "cached")
SATCAT_URL = f"https://celestrak.org/satcat/records.php?GROUP={CELESTRAK_GROUP}&FORMAT=json"
# Satellites a receive-only RTL-SDR can hear (ISS, Meteor-M2 3/4, SO-50),
# always tracked for the pass planner whatever group is selected.
RF_CATNRS = [c for c in os.getenv("RF_CATNRS", "25544,57166,59051,27607").split(",") if c.strip()]
# Our own satellite (the Range's Astra-1): screened against everything.
OWN_ASSETS = [a.strip() for a in os.getenv("OWN_ASSETS", "ASTRA-1").split(",") if a.strip()]
SCREEN_EVERY_MIN = int(os.getenv("SCREEN_EVERY_MIN", "60"))
SCREEN_HORIZON_H = float(os.getenv("SCREEN_HORIZON_H", "72"))
SCREEN_THRESHOLD_KM = float(os.getenv("SCREEN_THRESHOLD_KM", "25"))
SCREEN_CATALOG_KM = float(os.getenv("SCREEN_CATALOG_KM", "10"))   # report others' encounters below this
SCREEN_CATALOG_MAX = int(os.getenv("SCREEN_CATALOG_MAX", "40"))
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


def _get(url, timeout=15):
    r = requests.get(url, timeout=timeout)
    r.raise_for_status()
    return r


def fetch_rf_tles(have_ids):
    """TLEs for the RF satellites not already in the group: live, else cached."""
    parts = []
    try:
        for c in RF_CATNRS:
            if int(c) in have_ids:
                continue
            t = _get(f"https://celestrak.org/NORAD/elements/gp.php?CATNR={c.strip()}&FORMAT=tle").text
            if "\n1 " in t:
                parts.append(t.strip() + "\n")
        if parts:
            return "".join(parts)
    except requests.RequestException:
        pass
    with open(os.path.join(_CACHE, "rf_tles.txt")) as fh:
        return fh.read()


def astra_tle():
    l1, l2 = os.getenv("ASTRA1_TLE_LINE1"), os.getenv("ASTRA1_TLE_LINE2")
    if l1 and l2:
        return f"ASTRA-1\n{l1.strip()}\n{l2.strip()}\n"
    with open(os.path.join(_CACHE, "astra1.tle")) as fh:
        return fh.read()


def refresh_satcat():
    """Owner / type / launch data: live SATCAT for the group plus the cached
    records (which also cover the RF satellites and Astra-1)."""
    with open(os.path.join(_CACHE, "satcat.json")) as fh:
        recs = json.load(fh)
    try:
        live = _get(SATCAT_URL, timeout=20).json()
        known = {r["NORAD_CAT_ID"] for r in live}
        recs = live + [r for r in recs if r["NORAD_CAT_ID"] not in known]
    except (requests.RequestException, ValueError):
        pass
    load_satcat(recs)


def build_catalog():
    tle_text, source = fetch_tles()
    ids = {int(ln[2:7]) for ln in tle_text.splitlines() if ln.startswith("1 ") and ln[2:7].strip().isdigit()}
    return tle_text + "\n" + fetch_rf_tles(ids) + astra_tle(), source


def post(event):
    try:
        requests.post(INGEST_URL, json=event, timeout=3)
    except requests.RequestException:
        pass


def emit(sat):
    post({
        "event_meta": {"origin_module": "space.tracker", "event_type": "TLE_UPDATE",
                       "severity": "INFO", "classification": "SIMULATION"},
        "context": {"related_asset_id": sat["sat_name"]},
        "payload": sat,
    })


def run_screening(sats, mode):
    """Screen the catalog; publish every encounter involving our own assets and
    the closest catalog-wide ones."""
    entries = [{**s, "category": (s.get("satcat") or {}).get("category", "payload")} for s in sats]
    encounters = screening.screen(screening.build_objects(entries), horizon_h=SCREEN_HORIZON_H,
                                  threshold_km=SCREEN_THRESHOLD_KM, primaries=OWN_ASSETS,
                                  max_events=100000)
    own = [e for e in encounters if e["primary"] in OWN_ASSETS]
    others = [e for e in encounters if e["primary"] not in OWN_ASSETS
              and e["miss_distance_km"] < SCREEN_CATALOG_KM][:SCREEN_CATALOG_MAX]
    meta = {"horizon_h": SCREEN_HORIZON_H, "threshold_km": SCREEN_THRESHOLD_KM,
            "objects": len(entries), "total_found": len(encounters)}
    for enc in own + others:
        ev = screening.to_event(enc, meta)
        ev["payload"]["feed_mode"] = mode
        post(ev)
    print(f" [ sat-feed ] screened {len(entries)} objects over {SCREEN_HORIZON_H:.0f} h: "
          f"{len(encounters)} approaches < {SCREEN_THRESHOLD_KM:.0f} km, {len(own)} involve {OWN_ASSETS}")


def main():
    print(f" [ sat-feed ] group={CELESTRAK_GROUP} max={MAX_SATS} -> {INGEST_URL}")
    refresh_satcat()
    tle_text, source = build_catalog()
    mode = "cached" if source == "cached" else "live"
    last_tle_fetch = last_screen = 0.0
    last_tle_fetch = time.time()
    first = True
    while True:
        if time.time() - last_tle_fetch > TLE_REFRESH_MIN * 60:
            refresh_satcat()
            tle_text, source = build_catalog()
            mode = "cached" if source == "cached" else "live"
            last_tle_fetch = time.time()
        sats = positions(tle_text, limit=MAX_SATS)
        for s in sats:
            s["feed_mode"] = mode
            emit(s)
        if first:
            print(f" [ sat-feed ] {len(sats)} satellites ({source})")
            first = False
        if time.time() - last_screen > SCREEN_EVERY_MIN * 60:
            try:
                run_screening(sats, mode)
            except Exception as e:   # screening must never stop the position feed
                print(f" [ sat-feed ] screening failed: {e}")
            last_screen = time.time()
        time.sleep(POSITION_REFRESH_SEC)


if __name__ == "__main__":
    main()

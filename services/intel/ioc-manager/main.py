"""IOC manager — real threat-intel OSINT from abuse.ch, with cached fallback.

Default source is Feodo Tracker's IP blocklist (active botnet C2 IPs, no API
key). If a free THREATFOX_API_KEY is set, ThreatFox is used instead (broader
IOC types). Unreachable -> a bundled cached sample so the feed still runs. Each
indicator is republished as an IOC_REPORT event; blue could cross-reference
these against observed traffic.
"""
import json
import os
import time

import requests

from feed import parse_feodo, parse_threatfox

CORE_HOST = os.getenv("CORE_HOST", "nebulax-core")
INGEST_URL = f"http://{CORE_HOST}:8000/events/ingest"
FEODO_URL = "https://feodotracker.abuse.ch/downloads/ipblocklist.json"
THREATFOX_URL = "https://threatfox-api.abuse.ch/api/v1/"
THREATFOX_API_KEY = os.getenv("THREATFOX_API_KEY")
MAX_IOCS = int(os.getenv("MAX_IOCS", "40"))
REFRESH_MIN = int(os.getenv("IOC_REFRESH_MIN", "60"))
CACHED = os.path.join(os.path.dirname(__file__), "cached", "feodo_sample.json")


def fetch():
    if THREATFOX_API_KEY:
        try:
            r = requests.post(THREATFOX_URL, timeout=20,
                              headers={"Auth-Key": THREATFOX_API_KEY},
                              json={"query": "get_iocs", "days": 1})
            r.raise_for_status()
            return parse_threatfox(r.json()), "threatfox-live"
        except (requests.RequestException, ValueError) as e:
            print(f" [ ioc-manager ] ThreatFox fetch failed ({e}); trying Feodo")
    try:
        r = requests.get(FEODO_URL, timeout=20)
        r.raise_for_status()
        return parse_feodo(r.json()), "feodo-live"
    except (requests.RequestException, ValueError) as e:
        print(f" [ ioc-manager ] Feodo fetch failed ({e}); using cached sample")
        with open(CACHED) as fh:
            return parse_feodo(json.load(fh)), "cached"


def main():
    print(f" [ ioc-manager ] abuse.ch threat-intel OSINT -> {INGEST_URL}")
    while True:
        events, source = fetch()
        for ev in events[:MAX_IOCS]:
            ev["payload"]["feed_mode"] = "cached" if source == "cached" else "live"
            try:
                requests.post(INGEST_URL, json=ev, timeout=3)
            except requests.RequestException:
                pass
        print(f" [ ioc-manager ] published {min(len(events), MAX_IOCS)} IOCs ({source})")
        time.sleep(REFRESH_MIN * 60)


if __name__ == "__main__":
    main()

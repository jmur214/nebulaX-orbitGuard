"""Build an OSINT snapshot: run the bundled real feed samples through the real
feeder parsers and the real core aggregation, and write the /osint/* API
responses to one JSON file. Used to render the static preview of the tool and
handy for checking what the tool would show for the cached data.

    python scripts/osint_preview/snapshot.py out.json
"""
import datetime as dt
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SVC = ROOT / "services"


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def build(now=None):
    now = now or dt.datetime.now(dt.timezone.utc)
    sys.path.insert(0, str(SVC / "space-guard" / "sat-feed"))
    tle = _load("tle", SVC / "space-guard/sat-feed/tle.py")
    space = _load("space_sources", SVC / "space-guard/space-intel/sources.py")
    cve = _load("cve_feed", SVC / "intel/cve-feeder/feed.py")
    ioc = _load("ioc_feed", SVC / "intel/ioc-manager/feed.py")
    sys.path.insert(0, str(SVC / "core"))
    import osint
    import frameworks
    import watchlist

    def j(rel):
        return json.loads((SVC / rel).read_text())

    raw = []
    for s in tle.positions((SVC / "space-guard/sat-feed/cached/cached_tles.txt").read_text(), when=now):
        raw.append({"event_meta": {"event_type": "TLE_UPDATE", "severity": "INFO"}, "payload": s})
    c = "intel/cve-feeder/cached/"
    raw += cve.enrich(cve.parse_nvd(j(c + "nvd_sample.json")), cve.parse_kev(j(c + "kev_sample.json")),
                      cve.parse_epss(j(c + "epss_sample.json")))
    raw += ioc.parse_feodo(j("intel/ioc-manager/cached/feodo_sample.json"))
    s = "space-guard/space-intel/cached/"
    raw += (space.parse_launches(j(s + "launches.json")) + space.parse_kp(j(s + "kp.json"))
            + space.parse_conjunctions(j(s + "conjunctions.json")))

    events = []
    for e in raw:
        p = json.loads(json.dumps(e["payload"], default=float))
        p.setdefault("feed_mode", "cached")
        events.append({"event_type": e["event_meta"]["event_type"], "severity": e["event_meta"]["severity"],
                       "payload": p, "context": e.get("context") or {}, "timestamp": now})

    watches = [
        {"id": 1, "type": "satellite", "value": "ISS (ZARYA)", "label": "ISS"},
        {"id": 2, "type": "cve", "value": "CVE-2025-25371", "label": "NASA cFS path traversal"},
        {"id": 3, "type": "keyword", "value": "OpenSSH", "label": "OpenSSH (ground access)"},
    ]
    hits = watchlist.evaluate(watches, events)
    return {
        "snapshot": {"taken": "2026-12-07", "built": now.isoformat(),
                     "note": "Real feed snapshot (CelesTrak, NVD, CISA KEV, FIRST EPSS, abuse.ch, "
                             "Launch Library 2, NOAA SWPC). Conjunctions are illustrative."},
        "briefing": osint.briefing(events, hits, now=now),
        "satellites": {"satellites": osint.satellites(events)},
        "cves": {"cves": osint.cves(events)},
        "iocs": {"iocs": osint.iocs(events)},
        "space": osint.space_sa(events),
        "risk": osint.risk(events),
        "frameworks": frameworks.coverage(events),
        "watchlist": {"watchlist": watches},
        "hits": {"count": len(hits), "hits": hits},
    }


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "osint_snapshot.json"
    Path(out).write_text(json.dumps(build(), default=float))
    print(f"wrote {out}")

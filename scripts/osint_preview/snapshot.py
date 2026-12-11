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
    sys.modules[name] = mod          # dataclasses look their module up here
    spec.loader.exec_module(mod)
    return mod


def build(now=None):
    now = now or dt.datetime.now(dt.timezone.utc)
    sys.path.insert(0, str(SVC / "space-guard" / "sat-feed"))
    tle = _load("tle", SVC / "space-guard/sat-feed/tle.py")
    screening = _load("screening", SVC / "space-guard/sat-feed/screening.py")
    space = _load("space_sources", SVC / "space-guard/space-intel/sources.py")
    cve = _load("cve_feed", SVC / "intel/cve-feeder/feed.py")
    ioc = _load("ioc_feed", SVC / "intel/ioc-manager/feed.py")
    sys.path.insert(0, str(SVC / "core"))
    import osint
    import frameworks
    import watchlist

    def j(rel):
        return json.loads((SVC / rel).read_text())

    feed = SVC / "space-guard/sat-feed/cached"
    catalog = "".join((feed / f).read_text() for f in ("cached_tles.txt", "rf_tles.txt", "astra1.tle"))
    sats = tle.positions(catalog, when=now)
    raw = [{"event_meta": {"event_type": "TLE_UPDATE", "severity": "INFO"}, "payload": s} for s in sats]
    c = "intel/cve-feeder/cached/"
    raw += cve.enrich(cve.parse_nvd(j(c + "nvd_sample.json")), cve.parse_kev(j(c + "kev_sample.json")),
                      cve.parse_epss(j(c + "epss_sample.json")))
    raw += ioc.parse_feodo(j("intel/ioc-manager/cached/feodo_sample.json"))
    s = "space-guard/space-intel/cached/"
    raw += space.parse_launches(j(s + "launches.json")) + space.parse_kp(j(s + "kp.json"))
    # Conjunctions: the same screening sat-feed runs, on the same catalog.
    objs = screening.build_objects(
        [{**x, "category": (x.get("satcat") or {}).get("category", "payload")} for x in sats])
    found = screening.screen(objs, start=now, horizon_h=72, threshold_km=25, max_events=100000)
    own = [e for e in found if e["primary"] == "ASTRA-1"]
    others = [e for e in found if e["primary"] != "ASTRA-1" and e["miss_distance_km"] < 10][:40]
    meta = {"horizon_h": 72, "threshold_km": 25, "objects": len(objs), "total_found": len(found)}
    raw += [screening.to_event(e, meta) for e in own + others]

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
                     "note": "Real feed snapshot (CelesTrak GP + SATCAT, NVD, CISA KEV, FIRST EPSS, "
                             "abuse.ch, Launch Library 2, NOAA SWPC). Conjunctions are screened "
                             "from the catalog at build time."},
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

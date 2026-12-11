"""Conjunction screening on the real cached catalog, plus SATCAT enrichment."""
import math
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
from sgp4.api import jday

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))

import screening  # noqa: E402
import tle  # noqa: E402

CACHE = HERE / "cached"
START = datetime(2026, 12, 7, 12, 0, tzinfo=timezone.utc)


def catalog():
    txt = "".join((CACHE / f).read_text() for f in ("cached_tles.txt", "rf_tles.txt", "astra1.tle"))
    pos = tle.positions(txt, when=START)
    return pos, screening.build_objects(
        [{**p, "category": (p.get("satcat") or {}).get("category", "payload")} for p in pos])


def test_finds_astra1_close_approach_with_acs3():
    _, objs = catalog()
    ev = screening.screen(objs, start=START, horizon_h=24, threshold_km=10)
    astra = [e for e in ev if e["primary"] == "ASTRA-1"]
    acs3 = next(e for e in astra if e["secondary"] == "ACS3")
    assert 5.1 < acs3["miss_distance_km"] < 5.5
    assert acs3["tca"].startswith("2026-12-08T00:3")
    assert 10 < acs3["relative_speed_km_s"] < 13
    ric = acs3["ric_km"]
    assert math.isclose(math.sqrt(ric["radial"] ** 2 + ric["in_track"] ** 2 + ric["cross_track"] ** 2),
                        acs3["miss_distance_km"], rel_tol=0.01)
    assert ev == sorted(ev, key=lambda e: e["miss_distance_km"])


def test_refined_tca_is_a_true_minimum():
    _, objs = catalog()
    ev = screening.screen(objs, start=START, horizon_h=24, threshold_km=10)
    e = ev[0]
    by = {o.norad_id: o for o in objs}
    a, b = by[e["primary_norad"]], by[e["secondary_norad"]]
    tca = datetime.fromisoformat(e["tca"].replace("Z", "+00:00"))
    for dt in (-2, 2):
        t = tca + timedelta(seconds=dt)
        jd, fr = jday(t.year, t.month, t.day, t.hour, t.minute, t.second)
        _, ra, _ = a.satrec.sgp4(jd, fr)
        _, rb, _ = b.satrec.sgp4(jd, fr)
        assert np.linalg.norm(np.subtract(ra, rb)) >= e["miss_distance_km"] - 0.05


def test_altitude_bands_that_cannot_meet_are_not_screened():
    pos, objs = catalog()
    iss = [o for o in objs if o.norad_id == 25544]
    ajisai = [o for o in objs if o.norad_id == 16908]       # ~1490 km
    assert screening.screen(iss + ajisai, start=START, horizon_h=24, threshold_km=25) == []


def test_to_event_shape():
    _, objs = catalog()
    enc = screening.screen(objs, start=START, horizon_h=24, threshold_km=10)[0]
    ev = screening.to_event(enc, {"horizon_h": 24})
    assert ev["event_meta"]["event_type"] == "CONJUNCTION"
    assert ev["payload"]["probability"] is None          # no covariance, no Pc claimed
    assert "SGP4" in ev["payload"]["source"] and "severity" not in ev["payload"]


def test_satcat_and_downlink_enrichment():
    pos, _ = catalog()
    by = {p["norad_id"]: p for p in pos}
    iss = by[25544]
    assert iss["country"] == "ISS" and iss["satcat"]["launch_date"] == "1998-11-20"
    assert any(d["mhz"] == 145.8 for d in iss["downlinks"])
    assert by[16182]["satcat"]["category"] == "rocket_body"
    assert by[99001]["sat_name"] == "ASTRA-1" and by[99001]["country"] == "AD"


def test_astra1_element_set_matches_mission_control():
    mc = HERE.parent / "mission-control" / "data" / "astra1_default.tle"
    assert (CACHE / "astra1.tle").read_text() == mc.read_text()

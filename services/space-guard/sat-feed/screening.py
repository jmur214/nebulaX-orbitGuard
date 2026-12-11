"""Conjunction screening: find close approaches in the tracked catalog.

Every object is propagated with SGP4 (vectorised, C-accelerated) over the
screening window. Pairs whose altitude bands can't meet are dropped, every
local minimum of separation that could be under the threshold is refined to
a time of closest approach (TCA) at sub-second resolution, and each
encounter is reported with its miss distance, relative speed and the miss
vector in the primary's radial / in-track / cross-track (RIC) frame.

This is screening on public TLEs, the way SOCRATES works, not a CDM: TLE
positions carry ~1 km error at epoch that grows by a few km a day, and no
covariance is available, so no collision probability is claimed.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

import numpy as np
from sgp4.api import Satrec, SatrecArray, jday

RE_KM = 6378.135   # sgp4 (WGS-72) Earth radius


@dataclass
class Obj:
    name: str
    norad_id: int
    satrec: Satrec
    category: str = "payload"


def _jd(start: datetime, seconds: np.ndarray):
    jd0, fr0 = jday(start.year, start.month, start.day, start.hour, start.minute,
                    start.second + start.microsecond / 1e6)
    return np.full(seconds.shape, jd0), fr0 + seconds / 86400.0


def _band(s: Satrec):
    # alta/altp are altitudes in Earth radii above the surface
    return s.altp * RE_KM, s.alta * RE_KM


def _rank(o: Obj, primary_names) -> tuple:
    return (o.name not in primary_names, o.category != "payload", o.norad_id)


def _ric(rp, vp, rs):
    """Secondary's offset from the primary in the primary's RIC frame (km)."""
    R = rp / np.linalg.norm(rp)
    C = np.cross(rp, vp); C /= np.linalg.norm(C)
    I = np.cross(C, R)
    d = rs - rp
    return {"radial": round(float(d @ R), 3), "in_track": round(float(d @ I), 3),
            "cross_track": round(float(d @ C), 3)}


def _refine(a: Obj, b: Obj, start: datetime, t_coarse: float, step_s: float):
    """Dense search around a coarse minimum, then a parabolic fit."""
    sec = np.arange(t_coarse - step_s, t_coarse + step_s + 0.5, 1.0)
    jd, fr = _jd(start, sec)
    ea, ra, va = a.satrec.sgp4_array(jd, fr)
    eb, rb, vb = b.satrec.sgp4_array(jd, fr)
    if ea.any() or eb.any():
        return None
    d = np.linalg.norm(ra - rb, axis=1)
    k = int(np.argmin(d))
    t = sec[k]
    if 0 < k < len(d) - 1:
        y0, y1, y2 = d[k - 1], d[k], d[k + 1]
        den = y0 - 2 * y1 + y2
        if den > 0:
            t = sec[k] + 0.5 * (y0 - y2) / den
    jd, fr = _jd(start, np.array([t]))
    _, ra1, va1 = a.satrec.sgp4_array(jd, fr)
    _, rb1, vb1 = b.satrec.sgp4_array(jd, fr)
    ra1, va1, rb1, vb1 = ra1[0], va1[0], rb1[0], vb1[0]
    return {
        "t": float(t),
        "miss_km": float(np.linalg.norm(ra1 - rb1)),
        "vrel": float(np.linalg.norm(va1 - vb1)),
        "ric_a": _ric(ra1, va1, rb1),     # secondary relative to a
        "ric_b": _ric(rb1, vb1, ra1),     # ... relative to b
        "alt_km": float(np.linalg.norm(ra1) - RE_KM),
    }


def build_objects(entries: List[dict]) -> List[Obj]:
    """entries: {sat_name, norad_id, tle: {line1, line2}, category}."""
    out, seen = [], set()
    for e in entries:
        tle = e.get("tle") or {}
        nid = e.get("norad_id")
        if not tle.get("line1") or nid in seen:
            continue
        try:
            s = Satrec.twoline2rv(tle["line1"], tle["line2"])
        except Exception:
            continue
        seen.add(nid)
        out.append(Obj(e["sat_name"], nid, s, e.get("category", "payload")))
    return out


def screen(objects: List[Obj], start: Optional[datetime] = None, horizon_h: float = 72,
           step_s: float = 60, threshold_km: float = 25.0, primaries=("ASTRA-1",),
           pad_km: float = 15.0, max_events: int = 60) -> List[dict]:
    """Return close approaches under `threshold_km`, closest first."""
    start = (start or datetime.now(timezone.utc)).astimezone(timezone.utc).replace(tzinfo=None)
    n = len(objects)
    if n < 2:
        return []
    secs = np.arange(0, horizon_h * 3600 + 1, step_s, dtype=float)
    jd, fr = _jd(start, secs)
    e, r, v = SatrecArray([o.satrec for o in objects]).sgp4(jd, fr)
    bad = e.any(axis=1)

    bands = np.array([_band(o.satrec) for o in objects])
    lo, hi = bands[:, 0] - threshold_km - pad_km, bands[:, 1] + threshold_km + pad_km
    ii, jj = np.triu_indices(n, k=1)
    keep = (lo[ii] <= hi[jj]) & (lo[jj] <= hi[ii]) & ~bad[ii] & ~bad[jj]
    ii, jj = ii[keep], jj[keep]

    found = []
    for c in range(0, len(ii), 200):          # chunked: bounded memory on a laptop
        a_idx, b_idx = ii[c:c + 200], jj[c:c + 200]
        d = np.linalg.norm(r[a_idx] - r[b_idx], axis=2)          # pairs x times
        vrel = np.linalg.norm(v[a_idx] - v[b_idx], axis=2)
        local_min = np.zeros_like(d, dtype=bool)
        local_min[:, 1:-1] = (d[:, 1:-1] <= d[:, :-2]) & (d[:, 1:-1] <= d[:, 2:])
        # a true minimum between samples can be up to vrel*step/2 below them
        cand = local_min & (d < threshold_km + 0.5 * vrel * step_s + 1.0)
        for p, k in zip(*np.nonzero(cand)):
            a, b = objects[a_idx[p]], objects[b_idx[p]]
            res = _refine(a, b, start, secs[k], step_s)
            if res and res["miss_km"] < threshold_km:
                found.append((a, b, res))

    names = set(primaries)
    events = []
    for a, b, res in found:
        p, s = sorted((a, b), key=lambda o: _rank(o, names))
        ric = res["ric_a"] if p is a else res["ric_b"]   # always in the primary's frame
        miss = res["miss_km"]
        events.append({
            "primary": p.name, "primary_norad": p.norad_id,
            "secondary": s.name, "secondary_norad": s.norad_id,
            "tca": (start + timedelta(seconds=res["t"])).replace(tzinfo=timezone.utc)
                   .isoformat(timespec="milliseconds").replace("+00:00", "Z"),   # at ~15 km/s, 1 s is 15 km
            "miss_distance_km": round(miss, 3),
            "relative_speed_km_s": round(res["vrel"], 3),
            "ric_km": ric,
            "altitude_km": round(res["alt_km"], 1),
            "probability": None,
            "severity": "CRITICAL" if miss < 1 else "HIGH" if miss < 5 else "MEDIUM",
        })
    events.sort(key=lambda x: x["miss_distance_km"])
    return events[:max_events]


def to_event(enc: Dict, screening: Dict) -> dict:
    return {
        "event_meta": {"origin_module": "space.sat-feed", "event_type": "CONJUNCTION",
                       "severity": enc["severity"], "classification": "SIMULATION"},
        "context": {"related_asset_id": enc["primary"]},
        "payload": {**{k: v for k, v in enc.items() if k != "severity"},
                    "note": f"Close approach {enc['miss_distance_km']} km",
                    "source": "OrbitGuard screening (SGP4 on public TLEs)",
                    "screening": screening},
    }

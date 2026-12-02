"""Astra-1 orbit: real SGP4 propagation and ground-station contact windows.

The shipped default TLE (data/astra1_default.tle) is a real, current LEO
element set, so Astra-1's position and its passes over the ground station are
real orbital mechanics — not a scripted timer. Override with a real
imaging-satellite TLE (e.g. Landsat 9) via ASTRA1_TLE_LINE1 / ASTRA1_TLE_LINE2
where CelesTrak is reachable.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

from skyfield.api import EarthSatellite, load, wgs84

_DEFAULT_TLE = Path(__file__).resolve().parent / "data" / "astra1_default.tle"
# Default ground station. Mid-latitude so it is reachable by the shipped
# default TLE's 51.6-deg inclination orbit. For a near-polar imaging TLE
# (e.g. Landsat), set a high-latitude site like Svalbard (78.23, 15.41).
GS_LAT = float(os.getenv("GROUND_STATION_LAT", "40.43"))
GS_LON = float(os.getenv("GROUND_STATION_LON", "-3.70"))
GS_NAME = os.getenv("GROUND_STATION_NAME", "Astra GS-1 (Madrid)")
ELEVATION_MASK_DEG = float(os.getenv("ELEVATION_MASK_DEG", "10"))

_ts = load.timescale()


@dataclass
class Contact:
    aos: datetime   # acquisition of signal (rise above mask)
    los: datetime   # loss of signal (set below mask)

    @property
    def duration_s(self) -> float:
        return (self.los - self.aos).total_seconds()


class Astra1Orbit:
    def __init__(self, name: str, line1: str, line2: str):
        self.name = name
        self.satellite = EarthSatellite(line1, line2, name, _ts)
        self.ground_station = wgs84.latlon(GS_LAT, GS_LON)

    @classmethod
    def load(cls) -> "Astra1Orbit":
        l1 = os.getenv("ASTRA1_TLE_LINE1")
        l2 = os.getenv("ASTRA1_TLE_LINE2")
        name = os.getenv("ASTRA1_NAME", "ASTRA-1")
        if l1 and l2:
            return cls(name, l1.strip(), l2.strip())
        lines = _DEFAULT_TLE.read_text().strip().splitlines()
        return cls(lines[0].strip(), lines[1].strip(), lines[2].strip())

    def subpoint(self, when: Optional[datetime] = None) -> dict:
        t = _ts.from_datetime(_aware(when))
        geo = self.satellite.at(t)
        sp = wgs84.subpoint(geo)
        return {
            "lat": round(sp.latitude.degrees, 3),
            "lon": round(sp.longitude.degrees, 3),
            "alt_km": round(sp.elevation.km, 1),
        }

    def elevation_deg(self, when: Optional[datetime] = None) -> float:
        t = _ts.from_datetime(_aware(when))
        alt, _, _ = (self.satellite - self.ground_station).at(t).altaz()
        return alt.degrees

    def in_contact(self, when: Optional[datetime] = None) -> bool:
        return bool(self.elevation_deg(when) >= ELEVATION_MASK_DEG)

    def next_contact(self, when: Optional[datetime] = None,
                     search_hours: float = 24) -> Optional[Contact]:
        start = _aware(when)
        t0 = _ts.from_datetime(start)
        t1 = _ts.from_datetime(start + timedelta(hours=search_hours))
        times, events = self.satellite.find_events(
            self.ground_station, t0, t1, altitude_degrees=ELEVATION_MASK_DEG)
        aos = None
        for t, event in zip(times, events):
            when_t = t.utc_datetime()
            if event == 0:          # rise
                aos = when_t
            elif event == 2 and aos:  # set, paired with a prior rise
                return Contact(aos=aos, los=when_t)
        return None

    def status(self, when: Optional[datetime] = None) -> dict:
        now = _aware(when)
        in_contact = self.in_contact(now)
        nxt = None if in_contact else self.next_contact(now)
        out = {
            "name": self.name,
            "ground_station": GS_NAME,
            "subpoint": self.subpoint(now),
            "elevation_deg": round(self.elevation_deg(now), 1),
            "in_contact": in_contact,
        }
        if nxt:
            out["next_contact_utc"] = nxt.aos.isoformat()
            out["next_contact_in_s"] = round((nxt.aos - now).total_seconds())
            out["next_contact_duration_s"] = round(nxt.duration_s)
        return out


def _aware(when: Optional[datetime]) -> datetime:
    if when is None:
        return datetime.now(timezone.utc)
    return when if when.tzinfo else when.replace(tzinfo=timezone.utc)

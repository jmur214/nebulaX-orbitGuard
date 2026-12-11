"""Astra-1 orbit tests — real SGP4 propagation over the shipped default TLE."""
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from orbit import Astra1Orbit, Contact  # noqa: E402

# Fixed epoch near the shipped TLE's own epoch (2025-339) for determinism.
T = datetime(2025, 12, 5, 12, 0, 0, tzinfo=timezone.utc)


def orb():
    return Astra1Orbit.load()


def test_default_tle_loads():
    o = orb()
    assert o.name.startswith("ASTRA-1")


def test_subpoint_is_plausible_leo():
    sp = orb().subpoint(T)
    assert -90 <= sp["lat"] <= 90
    assert -180 <= sp["lon"] <= 180
    # Astra-1 flies a sun-synchronous imaging orbit in the 800-850 km shell
    assert 790 < sp["alt_km"] < 880


def test_position_moves_over_time():
    o = orb()
    a = o.subpoint(T)
    b = o.subpoint(T.replace(minute=5))
    assert (a["lat"], a["lon"]) != (b["lat"], b["lon"])


def test_finds_a_contact_window_within_a_day():
    c = orb().next_contact(T, search_hours=24)
    assert isinstance(c, Contact)
    assert c.los > c.aos
    # A real LEO pass over a ground station lasts a few minutes, not hours.
    assert 60 <= c.duration_s <= 1200


def test_status_shape():
    s = orb().status(T)
    assert s["name"].startswith("ASTRA-1")
    assert set(s) >= {"subpoint", "elevation_deg", "in_contact", "ground_station"}
    assert isinstance(s["in_contact"], bool)

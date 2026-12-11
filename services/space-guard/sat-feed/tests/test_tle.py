"""TLE parse + propagation tests, incl. the bundled cached real set."""
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import tle  # noqa: E402

CACHED = Path(__file__).resolve().parents[1] / "cached" / "cached_tles.txt"

SAMPLE = """ISS (ZARYA)
1 25544U 98067A   24023.58668981  .00016717  00000-0  30777-3 0  9990
2 25544  51.6416 190.0095 0005950  35.7771  62.5039 15.49533759434427
0 CSS (TIANHE)
1 48274U 21035A   24023.50000000  .00031271  00000+0  39601-3 0  9993
2 48274  41.4683  58.0720 0009668 337.6224  22.4191 15.58760067262960
"""

T = datetime(2024, 1, 23, 12, 0, 0, tzinfo=timezone.utc)


def test_parse_3le_handles_name_and_prefix():
    objs = tle.parse_3le(SAMPLE)
    assert len(objs) == 2
    assert objs[0][0] == "ISS (ZARYA)"
    assert objs[1][0] == "CSS (TIANHE)"          # "0 " prefix stripped
    assert objs[0][1].startswith("1 25544")


def test_parse_ignores_garbage_between_triples():
    text = "JUNK HEADER\n" + SAMPLE
    assert len(tle.parse_3le(text)) == 2


def test_norad_and_country():
    assert tle.norad_id("1 25544U 98067A   24023 ...") == 25544
    assert tle.country_for(25544) == "US"
    assert tle.country_for(48274) == "PRC"
    assert tle.country_for(999999) == "UNK"
    assert tle.country_for(None) == "UNK"


def test_subpoint_is_plausible_leo():
    p = tle.subpoint("ISS (ZARYA)",
                     "1 25544U 98067A   24023.58668981  .00016717  00000-0  30777-3 0  9990",
                     "2 25544  51.6416 190.0095 0005950  35.7771  62.5039 15.49533759434427", T)
    assert p is not None
    assert -90 <= p["geo_lat"] <= 90 and -180 <= p["geo_lng"] <= 180
    assert 300 < p["geo_alt"] < 500
    assert p["norad_id"] == 25544 and p["country"] == "ISS"   # SATCAT owner: the ISS partnership
    assert p["tle"]["line1"].startswith("1 25544")


def test_subpoint_rejects_bad_tle():
    assert tle.subpoint("BAD", "garbage", "also garbage") is None


def test_positions_limit():
    assert len(tle.positions(SAMPLE, when=T, limit=1)) == 1


def test_bundled_cache_parses_and_propagates():
    text = CACHED.read_text()
    objs = tle.parse_3le(text)
    assert len(objs) >= 20, "cached TLE set should be well-populated"
    pos = tle.positions(text, when=T)
    assert len(objs) >= 150, "cached set is the real CelesTrak visual group"
    # nearly all real objects propagate (a few decaying ones can fail far from epoch)
    assert len(pos) >= 0.95 * len(objs)
    assert all(-90 <= p["geo_lat"] <= 90 for p in pos)

"""Heights that cannot be right are replaced before anything uses them."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from abovetustin import units
from abovetustin.source import readsb
from abovetustin.source.heights import Heights
from abovetustin.tracker import Tracker, TrackerConfig

RECEIVER = (33.7458, -117.8261)
T0 = datetime(2026, 1, 1, tzinfo=UTC)


def plane(alt_baro, at_s=0.0, seen_pos_s=0.0, hex_code="a1b2c3", lat=33.80):
    entry = {"hex": hex_code, "lat": lat, "lon": -117.82, "seen_pos": seen_pos_s}
    if alt_baro is not None:
        entry["alt_baro"] = alt_baro
    now = (T0 + timedelta(seconds=at_s)).timestamp()
    return readsb.parse({"now": now, "aircraft": [entry]}, RECEIVER).aircraft[0]


def heights_ft(*planes):
    """What each poll of one aircraft comes out as."""
    heights = Heights()
    out = [heights.check([p], p.observed_at)[0].altitude_m for p in planes]
    return [None if m is None else round(m / units.m_from_ft(1.0)) for m in out]


def test_ordinary_flight_is_untouched():
    heights = Heights()
    for s in range(120):
        p = plane(5_000 + 60 * s, at_s=s)
        assert heights.check([p], p.observed_at) == (p,)


def test_a_business_jet_at_its_ceiling_is_believed():
    assert heights_ft(plane(51_000), plane(51_000, 1)) == [51_000, 51_000]


@pytest.mark.parametrize("seen_pos_s", [0.0, 25.0])
def test_above_the_ceiling_is_never_believed(seen_pos_s):
    polls = [plane(74_300, s, seen_pos_s) for s in range(10)]
    assert heights_ft(*polls) == [None] * 10


def test_the_last_good_height_stands_in_and_the_elevation_follows():
    heights = Heights()
    good, bad = plane(500), plane(74_300, 1, 1.0)
    heights.check([good], good.observed_at)
    (fixed,) = heights.check([bad], bad.observed_at)
    assert fixed == replace(
        bad, altitude_m=good.altitude_m, elevation_deg=pytest.approx(good.elevation_deg)
    )


def test_the_last_good_height_is_forgotten_after_a_minute():
    assert heights_ft(plane(500), plane(74_300, 59, 59), plane(74_300, 61, 61)) == [500, 500, None]


def test_a_jump_that_no_new_position_confirms_is_ignored():
    polls = [plane(4_000)] + [plane(47_400, s, float(s)) for s in range(1, 25)]
    assert heights_ft(*polls) == [4_000] * 25


def test_one_garbled_height_between_good_ones():
    polls = [plane(4_000), plane(22_400, 1), plane(4_100, 2)]
    assert heights_ft(*polls) == [4_000, 4_000, 4_100]


def test_a_wrong_first_height_is_corrected_by_new_positions():
    polls = [plane(40_000), plane(4_000, 1), plane(4_000, 2), plane(4_000, 3)]
    assert heights_ft(*polls) == [40_000, 40_000, 40_000, 4_000]


def test_a_first_height_with_an_old_position_waits_for_a_new_one():
    assert heights_ft(plane(47_400, 0, 28.0), plane(3_000, 1, 0.2)) == [None, 3_000]


def test_ground_and_unknown_heights_pass_through():
    assert heights_ft(plane("ground"), plane(None, 1)) == [0, None]


def test_aircraft_do_not_share_heights():
    heights = Heights()
    low, high = plane(1_000), plane(38_000, hex_code="d4e5f6")
    assert heights.check([low, high], T0) == (low, high)


def test_a_false_height_no_longer_makes_a_sighting():
    """An airliner at an airport 5 miles off, "61,800 ft" up."""
    zone = TrackerConfig(distance_alarm_m=1609.0, elevation_alarm_deg=50.0, wait_updates=2)
    bad = plane(61_800, 0, 16.0, lat=33.82)
    assert zone.in_zone(bad)
    tracker = Tracker(zone)
    tracker.update(Heights().check([bad], T0))
    assert tracker.in_progress() == []

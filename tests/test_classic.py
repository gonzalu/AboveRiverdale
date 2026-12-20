"""The classic map style: the drawn page, the tile cache, and the lookups behind the card."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from abovetustin.aircraft import Aircraft
from abovetustin.render import classic, tiles
from abovetustin.render.classic import ClassicConfig, ClassicRenderer
from abovetustin.render.countries import BLOCKS, country_of
from abovetustin.render.tar1090 import RenderConfig, RenderError
from abovetustin.source.skyaware_db import SkyAwareDatabase, us_registration

RECEIVER = (33.7458, -117.8261)
START = datetime(2026, 12, 12, 12, 0, tzinfo=UTC)


def sample(seconds=0, hex_code="a6b4f7", lat_deg=33.75, lon_deg=-117.83, **overrides):
    values = {
        "hex": hex_code,
        "flight": "JBU1371",
        "registration": None,
        "aircraft_type": None,
        "lat_deg": lat_deg,
        "lon_deg": lon_deg,
        "altitude_m": 1714.5,
        "on_ground": False,
        "ground_speed_m_per_s": 121.4,
        "track_deg": 254.0,
        "vertical_rate_m_per_s": 8.0,
        "squawk": "1633",
        "rssi_db": -6.8,
        "seen_s": 0.2,
        "seen_pos_s": 1.6,
        "distance_m": 600.0,
        "bearing_deg": 0.0,
        "elevation_deg": 70.0,
        "observed_at": START + timedelta(seconds=seconds),
    }
    return Aircraft(**(values | overrides))


class FakeCache:
    def __init__(self, broken=()):
        self.broken = broken
        self.names = []

    def get(self, url, name):
        if name.startswith(tuple(self.broken)):
            raise OSError("offline")
        self.names.append(name)
        return b"png"


def renderer(cache=None, classic_config=None, **overrides):
    config = RenderConfig(url="", width_px=816, height_px=720, **overrides)
    own = ClassicConfig(cache_dir=Path("unused"), **(classic_config or {}))
    return ClassicRenderer(config, own, RECEIVER, cache=cache or FakeCache())


def drawn(r, *snapshots, hex_code="a6b4f7"):
    for snapshot in snapshots:
        r.observe(snapshot, snapshot[0].observed_at)
    return r.page(hex_code, (33.75, -117.83))


class TestCard:
    def test_reads_like_the_old_one(self):
        page = drawn(renderer(), [sample()])
        for text in (
            "<b>JBU1371</b>",
            "A6B4F7",
            "N531JL",
            "Country of registration: United States",
            "Altitude: ▲ 1714 m | 5625 ft",
            "Speed: 437 km/h | 236 kt",
            "Track: 254° (West)",
            "Squawk: 1633",
            "RSSI: -6.8 dBFS",
            "Last seen: now",
            "Position: 33.750°, -117.830° (1.6s)",
        ):
            assert text in page

    def test_gaps_say_so(self):
        page = drawn(
            renderer(),
            [
                sample(
                    altitude_m=None,
                    ground_speed_m_per_s=None,
                    track_deg=None,
                    squawk=None,
                    rssi_db=None,
                )
            ],
        )
        for label in ("Altitude", "Speed", "Track", "Squawk", "RSSI"):
            assert f"{label}: n/a" in page

    def test_text_from_the_air_is_escaped(self):
        assert "<script>" not in drawn(renderer(), [sample(flight="<script>")])

    def test_missing_flag_costs_only_the_flag(self):
        assert "JBU1371" in drawn(renderer(FakeCache(broken=["flags/"])), [sample()])


class TestMap:
    def test_receiver_is_not_given_away_by_default(self):
        assert renderer().site == (33.7, -117.8)
        assert renderer(show_receiver=True).site == RECEIVER

    def test_dot_and_a_ring_per_distance(self):
        page = drawn(renderer(ring_distances_m=(1000.0, 5000.0)), [sample()])
        assert page.count("<circle") - page.count('class="marker"') == 3

    def test_the_marker_can_be_turned_off(self):
        page = drawn(renderer(classic_config={"marker": False}), [sample()])
        assert 'class="marker"' not in page

    def test_the_sighted_aircraft_is_marked_and_drawn_on_top(self):
        page = drawn(renderer(), [sample(), sample(hex_code="a00001", lat_deg=33.76)])
        assert page.count('class="marker"') == 1
        marker = page.index('class="marker"')
        assert page.index("<path") < marker < page.rindex("<path")  # over the rest, under it

    def test_trail_is_dashed_across_a_gap(self):
        r = renderer()
        page = drawn(
            r,
            [sample(0, lat_deg=33.70)],
            [sample(5, lat_deg=33.71)],
            [sample(65, lat_deg=33.74)],
            [sample(70, lat_deg=33.75)],
        )
        assert page.count("<polyline") == 3
        assert page.count("stroke-dasharray") == 1

    def test_silent_aircraft_leave_the_map(self):
        r = renderer()
        other = sample(0, hex_code="c00001")
        assert drawn(r, [sample(0), other]).count("<path") == 2
        assert drawn(r, [sample(90)]).count("<path") == 1

    def test_trails_are_forgotten_in_the_end(self):
        r = renderer()
        drawn(r, [sample(0, hex_code="c00001")], [sample(400)])
        assert list(r._planes) == ["a6b4f7"]

    def test_unseen_aircraft_cannot_be_drawn(self):
        with pytest.raises(RenderError):
            drawn(renderer(), [sample()], hex_code="abcdef")

    def test_no_tiles_is_no_image(self):
        with pytest.raises(RenderError):
            drawn(renderer(FakeCache(broken=["tiles/"])), [sample()])

    def test_track_mode_zooms_out_to_fit(self):
        r = renderer(center="track")
        cache = r.cache
        drawn(r, [sample(0, lat_deg=32.5)], [sample(5, lat_deg=34.5)])
        assert all(int(n.split("/")[1]) < 11 for n in cache.names if n.startswith("tiles/"))

    @pytest.mark.parametrize(
        ("lat_deg", "lon_deg", "zoom"),
        [
            (33.75, -117.83, 11),  # overhead: the configured zoom
            (33.70, -117.50, 10),  # 17 miles east, off the edge
            (33.98, -117.70, 10),  # 20 miles north-northeast, off the top
            (33.98, -117.80, 9),  # due north, where one step would leave it on the card's edge
            (33.85, -117.95, 10),  # in the frame, but under the card
            (33.70, -116.50, 8),  # 75 miles east
        ],
    )
    def test_zooms_out_for_an_aircraft_outside_the_frame(self, lat_deg, lon_deg, zoom):
        r = renderer()
        here = sample(lat_deg=lat_deg, lon_deg=lon_deg)
        r.observe([here], here.observed_at)
        assert r._frame(r._planes[here.hex], (lat_deg, lon_deg)) == (zoom, r.site)

    def test_only_the_sighted_aircraft_counts(self):
        r = renderer()
        far = sample(hex_code="c00001", lon_deg=-116.5)
        drawn(r, [sample(), far])
        assert all(n.startswith("tiles/11/") for n in r.cache.names if n.startswith("tiles/"))

    def test_a_small_image_does_not_zoom_out_to_the_world(self):
        r = ClassicRenderer(
            RenderConfig(url="", width_px=400, height_px=300),
            ClassicConfig(cache_dir=Path("unused")),
            RECEIVER,
            cache=FakeCache(),
        )
        here = sample()
        r.observe([here], here.observed_at)
        assert r._frame(r._planes[here.hex], (33.75, -117.83))[0] == 11


@pytest.mark.parametrize(
    ("altitude_m", "on_ground", "expected"),
    [
        (300.0, False, "hsl(20,85%,50%)"),
        (3048.0, False, "hsl(140,85%,50%)"),
        (15000.0, False, "hsl(300,85%,50%)"),
        (0.0, True, "hsl(120,100%,30%)"),
        (None, False, "hsl(0,0%,40%)"),
    ],
)
def test_altitude_colors(altitude_m, on_ground, expected):
    assert classic.altitude_color(altitude_m, on_ground, selected=False) == expected


class TestTiles:
    def test_world_px(self):
        assert tiles.world_px((0.0, 0.0), 0) == pytest.approx((128.0, 128.0))

    def test_covering(self):
        assert tiles.covering((250, 250), 10, 10, 3) == [(0, 0), (1, 0), (0, 1), (1, 1)]

    def test_second_request_comes_from_disk(self, tmp_path):
        asked = []
        cache = tiles.FileCache(tmp_path, lambda url: asked.append(url) or b"data")
        assert cache.get("u", "a/b.png") == cache.get("u", "a/b.png") == b"data"
        assert asked == ["u"]

    def test_old_copy_serves_when_offline(self, tmp_path, monkeypatch):
        tiles.FileCache(tmp_path, lambda url: b"old").get("u", "b.png")
        monkeypatch.setattr(tiles, "MAX_AGE_S", -1.0)

        def offline(url):
            raise OSError("offline")

        assert tiles.FileCache(tmp_path, offline).get("u", "b.png") == b"old"
        with pytest.raises(OSError):
            tiles.FileCache(tmp_path, offline).get("u", "new.png")


class TestCountries:
    def test_blocks_are_in_order_and_apart(self):
        for (_, last, _), (first, _, _) in zip(BLOCKS, BLOCKS[1:], strict=False):
            assert last < first

    @pytest.mark.parametrize(
        ("hex_code", "iso"),
        [("a6b4f7", "us"), ("4d2130", "mt"), ("8990e1", "tw"), ("c83aba", "nz")],
    )
    def test_known(self, hex_code, iso):
        assert country_of(hex_code).iso == iso

    @pytest.mark.parametrize("hex_code", ["ffffff", "000001", "~a6b4f7"])
    def test_unknown(self, hex_code):
        assert country_of(hex_code) is None


class TestDatabase:
    @pytest.mark.parametrize(
        ("hex_code", "registration"),
        [
            ("a00001", "N1"),
            ("a6b4f7", "N531JL"),
            ("a78cfc", "N586JB"),
            ("a4e538", "N414YX"),
            ("a7ec02", "N6097G"),
            ("adf7c7", "N99999"),
            ("adf7c8", None),
            ("4d2130", None),
            ("~a00001", None),
        ],
    )
    def test_us_registrations(self, hex_code, registration):
        assert us_registration(hex_code) == registration

    def test_follows_children(self):
        files = {
            "4": {"children": ["4D"]},
            "4D": {"2130": {"r": "9H-VJU", "t": "GL7T"}},
            "A": {"6B4F7": {"t": "A320"}},
        }
        database = SkyAwareDatabase("http://pi/db/")
        database._file = files.__getitem__
        assert database.lookup("4d2130") == ("9H-VJU", "GL7T")
        assert database.lookup("a6b4f7") == ("N531JL", "A320")
        assert database.lookup("400000") == (None, None)

    def test_unreachable_database_is_not_fatal(self):
        def unreachable(prefix):
            raise OSError("offline")

        database = SkyAwareDatabase("http://pi/db/")
        database._file = unreachable
        assert database.lookup("a6b4f7") == ("N531JL", None)


class TestWaitingForTrail:
    WAIT = {"trail_wait_s": 60.0, "trail_length_m": 5000.0}

    def test_a_short_trail_is_waited_on(self):
        r = renderer(classic_config=self.WAIT)
        r.observe([sample(0, lat_deg=33.75)], START)
        r.observe([sample(5, lat_deg=33.76)], START + timedelta(seconds=5))  # about 1 km
        assert r.wants_more("a6b4f7", 10.0)
        assert not r.wants_more("a6b4f7", 60.0)

    def test_a_long_trail_is_drawn_at_once(self):
        r = renderer(classic_config=self.WAIT)
        r.observe([sample(0, lat_deg=33.70)], START)
        r.observe([sample(5, lat_deg=33.75)], START + timedelta(seconds=5))  # about 5.5 km
        assert not r.wants_more("a6b4f7", 0.0)

    def test_an_aircraft_gone_quiet_is_drawn_at_once(self):
        r = renderer(classic_config=self.WAIT)
        r.observe([sample(0)], START)
        other = sample(30, hex_code="a00001")
        r.observe([other], other.observed_at)
        assert not r.wants_more("a6b4f7", 0.0)

    def test_an_aircraft_still_listed_but_not_heard_is_drawn_at_once(self):
        r = renderer(classic_config=self.WAIT)
        r.observe([sample(0)], START)
        r.observe([sample(5, seen_pos_s=20.0)], START + timedelta(seconds=5))
        assert not r.wants_more("a6b4f7", 0.0)

    def test_off_by_default(self):
        r = renderer()
        r.observe([sample(0)], START)
        assert not r.wants_more("a6b4f7", 0.0)
        assert not r.wants_more("unknown", 0.0)

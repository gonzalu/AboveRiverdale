from dataclasses import replace
from datetime import UTC, datetime, timedelta
from threading import Event

import pytest

from abovetustin.source.readsb import Snapshot, parse
from abovetustin.source.receivers import FROZEN_AFTER_S, RETRY_AFTER_S, Receivers, merge

RECEIVER = (33.7458, -117.8261)
NOW = datetime(2026, 1, 1, tzinfo=UTC)


def heard(*entries, at=NOW) -> Snapshot:
    base = {"lat": 33.75, "lon": -117.82, "alt_baro": 3000}
    return parse({"now": at.timestamp(), "aircraft": [base | e for e in entries]}, RECEIVER)


class Sky:
    """Receivers whose answers a test can change, and a clock it can move."""

    def __init__(self, **answers):
        self.answers = answers
        self.calls = []
        self.time_s = 0.0

    def fetch(self, url):
        self.calls.append(url)
        answer = self.answers[url]
        if isinstance(answer, Exception):
            raise answer
        return answer if answer.observed_at != NOW else replace(answer, observed_at=self.now())

    def now(self):
        return NOW + timedelta(seconds=self.time_s)

    def receivers(self, **kwargs):
        return Receivers(
            list(self.answers), self.fetch, clock=lambda: self.time_s, now=self.now, **kwargs
        )


def test_the_freshest_position_wins_and_gaps_come_from_the_others():
    merged = merge(
        [
            heard({"hex": "a1b2c3", "seen_pos": 9, "flight": "AF1", "lat": 33.7}, {"hex": "a1"}),
            heard({"hex": "a1b2c3", "seen_pos": 1, "lat": 33.8}, {"hex": "b2"}),
        ]
    )
    by_hex = {a.hex: a for a in merged.aircraft}
    assert set(by_hex) == {"a1b2c3", "a1", "b2"}
    assert by_hex["a1b2c3"].lat_deg == 33.8
    assert by_hex["a1b2c3"].flight == "AF1"


def test_a_dead_receiver_is_left_out_retried_and_taken_back(caplog):
    caplog.set_level("INFO")
    sky = Sky(roof=heard({"hex": "a1"}), attic=heard({"hex": "b2"}))
    receivers = sky.receivers()
    assert len(receivers().aircraft) == 2

    sky.answers["attic"] = OSError("unplugged")
    sky.time_s += 1
    assert [a.hex for a in receivers().aircraft] == ["a1"]
    assert [s.problem for s in receivers.status()] == [None, "unplugged"]
    sky.calls.clear()
    sky.time_s += 1
    receivers()
    assert sky.calls == ["roof"]  # not asked again yet

    sky.answers["attic"] = heard({"hex": "b2"})
    for _ in range(50):  # nobody waits for a receiver that is down, so it may take a few polls
        sky.time_s += RETRY_AFTER_S
        if len(receivers().aircraft) == 2:
            break
    assert [s.problem for s in receivers.status()] == [None, None]
    assert caplog.text.count("left out") == 1
    assert "attic is back" in caplog.text


def test_a_frozen_receiver_is_left_out():
    stuck = heard({"hex": "dead00"}, at=NOW + timedelta(seconds=1))
    sky = Sky(roof=heard({"hex": "a1"}), attic=stuck)
    receivers = sky.receivers()
    assert len(receivers().aircraft) == 2
    sky.time_s = FROZEN_AFTER_S + 1
    assert [a.hex for a in receivers().aircraft] == ["a1"]
    assert "stuck" in receivers.status()[1].problem


def test_old_data_is_refused_from_the_start():
    week_old = heard({"hex": "dead00"}, at=NOW - timedelta(days=7))
    receivers = Sky(roof=heard({"hex": "a1"}), attic=week_old).receivers()
    assert [a.hex for a in receivers().aircraft] == ["a1"]


def test_a_hanging_receiver_holds_up_one_poll_only():
    release = Event()
    sky = Sky(roof=heard({"hex": "a1"}), attic=heard({"hex": "b2"}))

    def fetch(url):
        if url == "attic":
            release.wait(5)
        return sky.fetch(url)

    receivers = Receivers(
        ["roof", "attic"], fetch, clock=lambda: sky.time_s, now=sky.now, patience_s=0.2
    )
    try:
        assert [a.hex for a in receivers().aircraft] == ["a1"]
        assert [a.hex for a in receivers().aircraft] == ["a1"]
    finally:
        release.set()


def test_nothing_answering_raises_and_names_them():
    receivers = Sky(roof=OSError("off"), attic=OSError("unplugged")).receivers()
    with pytest.raises(OSError, match="roof: off; attic: unplugged"):
        receivers()


def test_a_single_receiver_is_read_directly():
    receivers = Sky(roof=OSError("off")).receivers()
    with pytest.raises(OSError, match="off"):
        receivers()
    assert receivers.status()[0].problem == "off"

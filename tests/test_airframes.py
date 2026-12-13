import gzip

import pytest
from test_receivers import heard

from abovetustin.source import airframes
from abovetustin.source.airframes import AirframeConfig, AirframeDatabase

CSV = gzip.compress(
    b"ADFDF8;82-8000;B742;10;Boeing VC-25A;;;\n"
    b"A1B2C3;N12345;GLF6;00;GULFSTREAM G650;2014;ACME LLC;\n"
    b"C0FFEE;C-ABCD;DHC2;01;DE HAVILLAND DHC-2 Beaver;;;\n"
    b"short;line\n"
)


def load(tmp_path, data=CSV, now=lambda: 0.0, **kwargs):
    def fetch(url, timeout_s):
        if isinstance(data, Exception):
            raise data
        return data

    return AirframeDatabase.load(
        AirframeConfig(path=tmp_path / "db" / "aircraft.sqlite", **kwargs), fetch, now
    )


def filled(db, hex_code, **extra):
    return db.fill(heard({"hex": hex_code} | extra).aircraft[0])


def test_gaps_are_filled_and_flags_read(tmp_path):
    db = load(tmp_path)
    assert len(db) == 3
    vc25 = filled(db, "adfdf8")
    assert (vc25.description, vc25.aircraft_type, vc25.year) == ("Boeing VC-25A", "B742", None)
    assert vc25.military and not vc25.interesting
    jet = filled(db, "a1b2c3")
    assert (jet.registration, jet.year, jet.owner) == ("N12345", 2014, "ACME LLC")
    assert jet.db_flags is None
    assert filled(db, "c0ffee").interesting


def test_what_the_receiver_says_stands(tmp_path):
    assert filled(load(tmp_path), "a1b2c3", t="GLF5").aircraft_type == "GLF5"


def test_unlisted_aircraft(tmp_path):
    db = load(tmp_path)
    assert filled(db, "a6cd1d").registration == "N5372S"
    assert filled(db, "ae1234").military  # the US military's own addresses
    assert not filled(db, "a6cd1d").military
    anonymous = heard({"hex": "~ae1234"}).aircraft[0]
    assert db.fill(anonymous) is anonymous


def test_a_failed_refresh_keeps_the_old_copy(tmp_path, caplog):
    load(tmp_path)
    db = load(tmp_path, data=OSError("offline"), now=lambda: 1e12)
    assert len(db) == 3
    assert "offline" in caplog.text


def test_no_database_at_all(tmp_path, caplog):
    db = load(tmp_path, data=b"not gzip")
    assert len(db) == 0
    assert filled(db, "ae1234").military
    assert "no aircraft database" in caplog.text


def test_two_builds_at_once_do_not_meet(tmp_path):
    """The second starts while the first is half way, as ``check`` beside ``run`` does."""
    path = tmp_path / "aircraft.sqlite"

    def rows_then_another_build(data):
        monkey.undo()
        assert airframes._build(path, data) == 3
        yield from airframes.rows(data)

    with pytest.MonkeyPatch.context() as monkey:
        monkey.setattr(airframes, "rows", rows_then_another_build)
        assert airframes._build(path, CSV) == 3
    assert [p.name for p in tmp_path.iterdir()] == ["aircraft.sqlite"]


def test_an_empty_download_leaves_nothing_behind(tmp_path):
    with pytest.raises(ValueError, match="no aircraft"):
        airframes._build(tmp_path / "aircraft.sqlite", gzip.compress(b""))
    assert not list(tmp_path.iterdir())

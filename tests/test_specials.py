from pathlib import Path

import pytest
from test_config import MINIMAL, starter
from test_receivers import heard

from abovetustin import config
from abovetustin.post.template import Rule, variables
from abovetustin.source import specials
from abovetustin.source.specials import OwnSpecial, Specials, SpecialsConfig
from abovetustin.tracker import Sighting, TrackerConfig

DATABASE = """$ICAO,$Registration,$Operator,$Type,$ICAO Type,#CMPG,$1,$2,$3,Category,$#Link
C04A51,C-GCDS,Cirque du Soleil,Bombardier Global Express,GLEX,Civ,a,b,c,As Seen on TV,
4243E4,VQ-BMZ,Gov of Jordan,Gulfstream G650,GLF6,Gov,a,b,c,Dictator Alert,
A9B67C,N725DT,Somebody,Cessna Citation X,C750,Civ,a,b,c,Dictator Alert,
4867E6,PH-UTL,Max Verstappen,Dassault Falcon 8X,FA8X,Civ,a,b,c,Don't you know who I am?,
743587,1170,Royal Jordanian Air Force,Pilatus PC-21,PC21,Mil,a,b,c,Other Air Forces,
AE1234,00-0001,USAF,C-17A,C17,Mil,a,b,c,USAF,
A0FEBB,N628TS,Elon Musk,Gulfstream G650,GLF6,Civ,a,b,c,PIA,
A00001,N1,Private,Stearman,ST75,Civ,a,b,c,Joe Cool,
A00002,N2,Reach,EC-135,EC35,Civ,a,b,c,Flying Doctors,
short,row
"""
LIVERIES = "icao,registration,name,source\n71C041,HL8041,Korean Air Bound for More livery,x\n"


def lists(**kwargs):
    return Specials(SpecialsConfig(**kwargs), DATABASE, LIVERIES)


def found(address, registration=None, **kwargs):
    special = lists(**kwargs).find(address, registration)
    return None if special is None else (special.name, special.group)


def test_the_groups():
    assert found("c04a51") == ("Cirque du Soleil", "brands")
    assert found("4243e4") == ("Government of Jordan", "government")
    assert found("a9b67c") == ("Somebody", "famous")
    assert found("4867e6") == ("Max Verstappen", "famous")
    assert found("743587") == ("Royal Jordanian Air Force", "foreign_military")
    assert found("a00001") == ("Stearman", "unusual")  # "Private" says nothing
    assert found("ae1234") is None  # the US military has a rule of its own
    assert found("a0febb") is None  # a privacy address
    assert found("a00002") is None  # not one of the default groups
    assert found("a00002", groups=frozenset({"medical"})) == ("Reach", "medical")


def test_a_livery_is_known_by_address_or_registration():
    livery = ("Korean Air Bound for More livery", "liveries")
    assert found("71c041") == found("123456", "HL-8041") == livery
    assert found("71c041", groups=frozenset({"brands"})) is None


def test_own_entries_come_first_and_exclusions_win():
    own = (OwnSpecial("Max", registration="ph-utl"), OwnSpecial("Circus", "fun", "c04a51"))
    assert found("4867e6", "PH-UTL", own=own) == ("Max", "favorites")
    assert found("c04a51", "C-GCDS", own=own) == ("Circus", "fun")
    assert found("4867e6", "PH-UTL", exclude=frozenset({"PHUTL"})) is None
    assert found("4867e6", exclude=frozenset({"4867e6"})) is None


def test_fill_marks_the_aircraft():
    known, other, anonymous = heard(
        {"hex": "c04a51"}, {"hex": "a6cd1d"}, {"hex": "~c04a51"}
    ).aircraft
    assert lists().fill(known).special == "Cirque du Soleil"
    assert lists().fill(other) is other
    assert lists().fill(anonymous) is anonymous


def test_downloads_are_kept_and_a_bad_one_does_not_replace_them(tmp_path, caplog):
    cfg = SpecialsConfig(path=tmp_path / "d" / "s.csv", liveries_path=tmp_path / "d" / "l.csv")
    texts = {specials.DEFAULT_URL: DATABASE, specials.DEFAULT_LIVERIES_URL: LIVERIES}
    assert len(Specials.load(cfg, lambda url, _: texts[url].encode(), lambda: 0.0)) == 8
    broken = Specials.load(cfg, lambda url, _: b"<html>oops", lambda: 1e12)
    assert broken.find("c04a51", None) is not None
    assert "not the list that was expected" in caplog.text


def test_the_own_list_works_without_any_download(tmp_path):
    def fail(url, timeout_s):
        raise OSError("offline")

    cfg = SpecialsConfig(
        own=(OwnSpecial("Max", address="4867e6"),),
        path=tmp_path / "s.csv",
        liveries_path=tmp_path / "l.csv",
    )
    assert Specials.load(cfg, fail).find("4867e6", None).name == "Max"


def test_specials_have_a_zone_of_their_own():
    far = heard({"hex": "c04a51", "lat": 33.85}).aircraft[0]  # some 12 km away
    special = lists().fill(far)
    wide = TrackerConfig(1000.0, 80.0, special_distance_alarm_m=20000.0)
    assert wide.in_zone(special) and not wide.in_zone(far)
    assert not TrackerConfig(1000.0, 80.0).in_zone(special)
    parked = heard({"hex": "c04a51", "lat": 33.85, "alt_baro": "ground"}).aircraft[0]
    assert not wide.in_zone(lists().fill(parked))


def test_rules_and_text():
    a = lists().fill(heard({"hex": "c04a51"}).aircraft[0])
    s = Sighting(a, a.observed_at, a.observed_at, 1)
    assert variables(s)["special"] == "Cirque du Soleil"
    assert Rule(special=True).matches(s, a.observed_at)
    assert not Rule(special=False).matches(s, a.observed_at)
    assert Rule(special_groups=frozenset({"brands"})).matches(s, a.observed_at)
    assert not Rule(special_groups=frozenset({"famous"})).matches(s, a.observed_at)


def test_config():
    assert config.parse(MINIMAL).specials is None
    assert config.parse(MINIMAL + "[specials]\nenabled = false\n").specials is None
    cfg = config.parse(
        MINIMAL
        + '[specials]\ngroups = ["famous"]\nexclude = ["PH-UTL"]\n'
        + '[[specials.aircraft]]\nregistration = "N1"\nname = "Me"\ngroup = "family"\n'
        + '[[post.rules]]\ntag = "#Us"\nspecial_group = ["family", "famous"]\n'
    )
    assert cfg.specials.groups == {"famous"}
    assert "PHUTL" in cfg.specials.exclude
    assert cfg.specials.own == (OwnSpecial("Me", "family", None, "N1"),)


@pytest.mark.parametrize(
    "text, problem",
    [
        ('[specials]\ngroups = ["celebs"]\n', "celebs"),
        ('[[specials.aircraft]]\nname = "x"\n', "needs an icao"),
        ('[[specials.aircraft]]\nicao = "N12345"\nname = "x"\n', "six hex digits"),
        ('[[specials.aircraft]]\nicao = "A12345"\n', "missing name"),
        ('[[specials.aircraft]]\nicao = "A12345"\nname = "x"\ntail = "y"\n', "unknown key"),
        ('[[post.rules]]\ntag = "#x"\nspecial_group = ["celebs"]\n', "celebs"),
    ],
)
def test_config_mistakes(text, problem):
    with pytest.raises(config.ConfigError, match=problem):
        config.parse(MINIMAL + text)


def test_never_tagged_wins_over_only_tagged():
    from abovetustin.post import Post
    from abovetustin.post.bluesky import not_wanted

    cfg = config.parse(
        MINIMAL
        + '[[post.rules]]\ntag = "#BizJet"\ntype = ["GLF6"]\n'
        + '[[post.rules]]\ntag = "#Famous"\nspecial_group = ["famous"]\n'
        + '[bluesky]\nhandle = "a.b"\napp_password = "p"\n'
        + 'only_tagged = ["#BizJet"]\nnever_tagged = ["#Famous"]\n'
    )

    def why(hex_code, kind="GLF6"):
        a = lists().fill(heard({"hex": hex_code, "t": kind}).aircraft[0])
        post = Post(Sighting(a, a.observed_at, a.observed_at, 1))
        return not_wanted(post, cfg.bluesky_post, cfg.bluesky)

    assert why("a6cd1d") is None
    assert why("4867e6") == "#Famous in never_tagged"
    assert why("a6cd1d", "C172") == "no tag in only_tagged"


def test_the_starter_config_posts_a_special_airliner():
    special = {"special": "Delta Team USA livery", "special_group": "liveries"}
    assert starter(flight="DAL1", t="A359")[0] is not None
    skip, tags = starter(flight="DAL1", t="A359", **special)
    assert skip is None and "#SpecialLivery" in tags


def test_the_liveries_list_is_well_formed():
    text = (Path(__file__).parents[1] / "docs" / "liveries.csv").read_text("utf-8")
    rows = [line.split(",") for line in text.splitlines()[1:]]
    assert all(len(r) == 4 and len(r[0]) == 6 and r[3].startswith("https://") for r in rows)
    assert len({r[0] for r in rows}) == len({r[1] for r in rows}) == len(rows)


def test_the_catalog_has_what_is_off_too_but_no_privacy_addresses(tmp_path):
    (tmp_path / "db.csv").write_text(DATABASE, "utf-8")
    (tmp_path / "liveries.csv").write_text(LIVERIES, "utf-8")
    config = SpecialsConfig(
        path=tmp_path / "db.csv",
        liveries_path=tmp_path / "liveries.csv",
        own=(OwnSpecial("Mine", registration="N54321"),),
        exclude=frozenset({"4243e4"}),
    )
    entries = {
        e.registration: e for e in specials.catalog(config, Specials(config, DATABASE, LIVERIES))
    }
    assert entries["C-GCDS"].used and entries["HL8041"].used and entries["N54321"].used
    assert not entries["VQ-BMZ"].used  # excluded
    assert not entries["N2"].used and entries["N2"].group == "medical"
    assert entries["00-0001"].group == specials.US_MILITARY and not entries["00-0001"].used
    assert "N628TS" not in entries


def test_the_catalog_takes_year_and_owner_only_for_the_same_registration(tmp_path):
    (tmp_path / "db.csv").write_text(DATABASE, "utf-8")
    config = SpecialsConfig(path=tmp_path / "db.csv", liveries_path=tmp_path / "none.csv")

    class Airframes:
        def __init__(self, registration):
            self.registration = registration

        def details(self, address):
            return self.registration, "2003", "CIRQUE LLC"

    def entry(registration):
        found = specials.catalog(config, Specials(config, DATABASE), None, Airframes(registration))
        return next(e for e in found if e.registration == "C-GCDS")

    assert (entry("CGCDS").year, entry("CGCDS").owner) == ("2003", "CIRQUE LLC")
    assert (entry("C-XXXX").year, entry("C-XXXX").owner) == ("", "")


def test_a_registration_that_was_only_reserved_is_left_out(tmp_path):
    row = "A34877,N310SX,Falcon Landing LLC,Not Yet Allocated,ZZZZ,Civ,a,b,c,Bizjets,\n"
    (tmp_path / "db.csv").write_text(DATABASE + row, "utf-8")
    config = SpecialsConfig(
        groups=frozenset(specials.GROUPS),
        path=tmp_path / "db.csv",
        liveries_path=tmp_path / "none.csv",
    )
    found = Specials(config, DATABASE + row)
    assert found.find("a34877", "N310SX") is None
    assert "N310SX" not in {e.registration for e in specials.catalog(config, found)}

import csv

from abovetustin.source.descriptions import PATH, Descriptions

TEXT = """match,name,about,source
Falcon Landing LLC,Elon Musk and SpaceX,Company jets,https://x.example
N1AB,,Just this one,https://x.example
"""


def test_an_aircraft_of_its_own_comes_before_its_owner():
    found = Descriptions(TEXT)
    assert found.find("a1b2c3", "N1-AB", "Falcon Landing LLC").about == "Just this one"
    assert found.find("a1b2c3", "N2", "FALCON LANDING, LLC").name == "Elon Musk and SpaceX"
    assert found.find("a1b2c3", "", "Someone") is None


def test_the_list_is_complete_and_has_its_sources():
    rows = list(csv.reader(PATH.read_text("utf-8").splitlines()))
    assert rows[0] == ["match", "name", "about", "source"]
    for match, _, about, source in rows[1:]:
        assert match and about and source.startswith("https://"), match
    assert len(Descriptions.load()) == len(rows) - 1  # nothing in it twice

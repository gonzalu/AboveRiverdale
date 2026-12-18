"""The settings editor in docs/ is a web page of its own: keep it in step with the bot."""

import csv
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from abovetustin import config
from abovetustin.post.template import VARIABLES
from abovetustin.source.specials import DEFAULT_GROUPS, GROUPS

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
SCHEMA = json.loads((DOCS / "schema.json").read_text("utf-8"))

# Opens a file as the page does, turns things off and on, and prints the result.
SCRIPT = """
import fs from "node:fs";
const L = await import(process.argv[1]);
const schema = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
const text = fs.readFileSync(process.argv[3], "utf8");
const doc = new L.Document(text);
const same = doc.toString() === text;
const codes = L.skippedAirlines(doc);
L.setAirlines(doc, codes.filter((c) => c !== "DAL"));
L.setSpecials(doc, false, schema.defaultGroups);
const without = doc.toString();
L.setSpecials(doc, true, schema.defaultGroups);
for (const kind of L.KINDS) { L.setKind(doc, kind, false); L.setKind(doc, kind, true); }
const own = doc.add("specials.aircraft", { isArray: true, after: doc.find("specials") });
own.set("registration", "N12345");
own.set("name", "x");
process.stdout.write(JSON.stringify({ same, without, text: doc.toString() }));
"""


def test_the_editor_knows_what_the_bot_knows():
    does = {"tag", "template", "append", "skip"}
    assert set(SCHEMA["conditions"]) == config._RULE_KEYS - does
    assert set(SCHEMA["groups"]) == set(GROUPS)
    assert set(SCHEMA["defaultGroups"]) == set(DEFAULT_GROUPS)
    assert set(SCHEMA["variables"]) == set(VARIABLES)
    assert set(SCHEMA["links"]) == set(config.LINK_SITES)


def test_the_editor_offers_only_settings_the_bot_reads():
    source = (ROOT / "src" / "abovetustin" / "config.py").read_text("utf-8")
    for section, settings in SCHEMA["settings"].items():
        for key in settings:
            assert f'"{key}"' in source, f"[{section}] {key}"


def test_starting_from_scratch_is_the_classic_config():
    starter = (DOCS / "starter.toml").read_text("utf-8")
    assert starter == (ROOT / "deploy" / "config.classic.toml").read_text("utf-8")


def test_the_page_talks_to_no_other_site():
    page = (DOCS / "index.html").read_text("utf-8")
    assert "default-src 'none'" in page and "connect-src 'self'" in page
    assert not re.search(r"""(?:src|rel="stylesheet" href)=["']https?:""", page)


def test_the_livery_list_is_tidy():
    with (DOCS / "liveries.csv").open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    assert rows
    for row in rows:
        assert re.fullmatch(r"[0-9A-F]{6}", row["icao"]), row
        assert row["registration"] and row["name"] and row["source"], row
    assert len({row["icao"] for row in rows}) == len(rows)


def test_the_bot_accepts_what_the_editor_writes():
    node = shutil.which("node")
    if node is None:
        pytest.skip("needs node")
    starter = DOCS / "starter.toml"
    run = subprocess.run(
        [node, "--input-type=module", "-e", SCRIPT, (DOCS / "logic.js").as_uri()]
        + [str(DOCS / "schema.json"), str(starter)],
        capture_output=True,
        encoding="utf-8",
        check=True,
    )
    out = json.loads(run.stdout)
    assert out["same"]
    assert config.parse(out["without"]).specials is None
    cfg = config.parse(out["text"])
    assert cfg.specials is not None and cfg.specials.own
    assert not any("DAL" in (rule.airline_codes or ()) for rule in cfg.post.rules if rule.skip)

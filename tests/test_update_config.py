"""update-config.py adds new settings to a config as comments, and nothing else."""

import importlib.util
import json
import re
import sys
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SETTINGS = json.loads((ROOT / "docs" / "schema.json").read_text("utf-8"))["settings"]

spec = importlib.util.spec_from_file_location("update_config", ROOT / "update-config.py")
assert spec is not None and spec.loader is not None
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)


def update(text: str) -> tuple[str, dict[str, list[str]]]:
    return tool.update(text, SETTINGS, "2026-12-19")


@pytest.mark.parametrize("name", ["deploy/config.classic.toml", "config.example.toml"])
def test_every_line_stays_and_a_second_run_adds_nothing(name):
    text = (ROOT / name).read_text("utf-8")
    result, added = update(text)
    assert added
    assert tomllib.loads(result) == tomllib.loads(text)
    rest = iter(result.split("\n"))
    assert all(line in rest for line in text.rstrip("\n").split("\n"))  # all there, in order
    assert update(result) == (result, {})


def test_a_setting_goes_under_its_own_section():
    text = '[post]\nhashtags = [\n  "#A",\n]\n# mine\n[[post.rules]]\ntag = "#B"\n'
    result, added = update(text)
    assert "photo" in added["post"]
    at = result.index('# photo = "none"')
    assert result.index("]\n") < at < result.index("# mine\n[[post.rules]]")
    on = tomllib.loads(result.replace('# photo = "none"', 'photo = "none"'))
    assert on["post"]["photo"] == "none"


def test_what_is_there_as_a_comment_is_not_offered_again():
    _, added = update(
        '[post]\n#photo = "after"\n# links = ["adsb.fi"]\n\n# [x]\n# alt_text = true\n'
    )
    assert not {"photo", "links"} & set(added["post"])
    assert "alt_text" not in added["x"] and "never_tagged" in added["x"]


def test_a_section_that_is_missing_stays_off():
    result, added = update("[receiver]\nlatitude_deg = 1\nlongitude_deg = 2\n")
    assert "threads" in added
    assert "\n# [threads]\n" in result
    assert list(tomllib.loads(result)) == ["receiver"]


def test_settings_that_do_not_apply_are_left_out():
    _, added = update('[source]\nurls = ["http://x/"]\n[render]\nstyle = "classic"\n')
    assert "url" not in added["source"]
    assert "tile_url" in added["render"] and "info_panel" not in added["render"]


def test_brackets_in_lists_and_strings_are_not_sections():
    text = '[post]\ntemplate = """\n[x]\n"""\nhashtags = ["#A"]\n'
    result, _ = update(text)
    assert result.startswith(text)


def test_the_offered_values_are_valid():
    result, _ = update("")
    for line in result.split("\n"):
        if re.match(r"# \w+ = ", line):
            tomllib.loads(line[2:])


def test_the_file_is_backed_up_and_keeps_its_line_endings(tmp_path, monkeypatch, capsys):
    path = tmp_path / "config.toml"
    old = b'[bluesky]\r\napp_password = "hush"\r\n'
    path.write_bytes(old)
    monkeypatch.setattr(sys, "argv", ["update-config.py", str(path)])
    monkeypatch.setattr("builtins.input", lambda _: "")
    assert tool.main() == 0
    assert path.read_bytes() == old
    monkeypatch.setattr("builtins.input", lambda _: "y")
    assert tool.main() == 0
    (backup,) = tmp_path.glob("config.toml.bak_*")
    assert backup.read_bytes() == old
    new = path.read_bytes()
    assert new.startswith(old) and new.count(b"\n") == new.count(b"\r\n")
    assert "hush" not in capsys.readouterr().out


def test_the_schema_has_every_setting_in_the_readme():
    text = (ROOT / "README.md").read_text("utf-8")
    text = text[text.index("## Every setting") :]
    for name, body in re.findall(r"\n### `\[([a-z_0-9]+)\]`(.*?)(?=\n##)", text, re.S):
        table = body[body.index("\n|") :].split("\n\n")[0]
        for cell in re.findall(r"\n\| (`[^|]+) \|", table):
            for key in re.findall(r"`([a-z_0-9]+)`", cell):
                assert key in SETTINGS[name], f"[{name}] {key}"

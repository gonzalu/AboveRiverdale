#!/usr/bin/env python3
"""Add the settings a new version brought to your config.toml, as comments.

Nothing you wrote is changed: the new settings go under their own sections with a
"# " in front, so they do nothing until you take it away. It shows what it found
and asks first, and keeps the old file as config.toml.bak_<date>_<time>.

    python3 update-config.py                  config/config.toml: show, then ask
    python3 update-config.py --yes            don't ask
    python3 update-config.py PATH             another file

Needs Python 3.11 or newer and nothing else. The settings come from docs/schema.json.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import textwrap
from datetime import datetime
from pathlib import Path

try:
    import tomllib
except ImportError:
    sys.exit("This needs Python 3.11 or newer.")

ROOT = Path(__file__).resolve().parent
HEADER = re.compile(r"\s*\[\[?\s*([\w.-]+)\s*\]\]?\s*(?:#.*)?$")
# One space at most after the "#": examples and explanations are indented further.
OFF_HEADER = re.compile(r"#\s?\[\[?([\w.-]+)\]\]?\s*(?:#.*)?$")
OFF_KEY = re.compile(r"#\s?(\w+)\s*=")
#: [render] settings that only one of the two map styles uses.
ONLY_STYLE = {
    "classic": {"tile_url", "attribution", "cache_dir", "aircraft_db_url"},
    "tar1090": {
        "url", "info_panel", "photo_source", "photo_wait", "labels_selected_only", "reload_after",
    },
}  # fmt: skip


def example(key: str, spec: dict) -> list[str]:
    """The comment lines that offer one setting."""
    default = re.sub(r'^("[^"]*") \(.*\)$', r"\1", spec["default"])
    help_text = spec["help"]
    note = "  # default"
    try:
        tomllib.loads(f"{key} = {default}")
    except tomllib.TOMLDecodeError:  # words, such as "Required" or "The computer's"
        if default and default != "None":
            words = default.removeprefix("Not in the file: ")
            help_text += f". {words}" if words.startswith("Required") else f". Default: {words}"
        default = '["..."]' if spec["type"] == "list" else '"..."'
        note = "  # put your value here"
    return [f"# {key} = {default}{note}"] + [
        f"#   {line}" for line in textwrap.wrap(help_text, 88, break_on_hyphens=False)
    ]


def update(text: str, settings: dict, today: str) -> tuple[str, dict[str, list[str]]]:
    """The text with what it lacks added as comments, and the names added by section."""
    before = tomllib.loads(text)
    lines = text.split("\n")
    known: dict[str, set[str]] = {name: set() for name in settings}
    place: dict[str, int] = {}  # section -> the line number to add after
    off: set[str] = set()  # sections that are there as a comment
    current = active = ""  # the section a line is about, and the one that is on
    commented = False
    for i, line in enumerate(lines):
        if m := HEADER.match(line):
            try:  # inside a list or a long string it is not a header
                tomllib.loads("\n".join(lines[:i]))
            except tomllib.TOMLDecodeError:
                pass
            else:
                current, commented = m[1], False
                place[current] = i + 1
                off.discard(current)
                continue
        if not line.strip():
            continue
        if not line.lstrip().startswith("#"):
            if commented:  # back to the section that is on
                current, commented = active, False
            place[current] = i + 1
        elif m := OFF_HEADER.match(line):
            if not commented:
                active = current
            current, commented = m[1], True
            if current not in place:
                off.add(current)
                place[current] = i + 1
        else:
            if m := OFF_KEY.match(line):
                known.get(current, set()).add(m[1])
            if current in off and place[current] == i:  # the same block of comments
                place[current] = i + 1

    style = before.get("render", {}).get("style", "tar1090")
    added: dict[str, list[str]] = {}
    blocks: dict[int, list[str]] = {}
    for section, specs in settings.items():
        mine = before.get(section)
        if isinstance(mine, dict):
            known[section] |= set(mine)
            if section not in place:  # written inline; there is nowhere to add to
                continue
        skip = set(known[section])
        if section == "render":
            skip |= ONLY_STYLE["tar1090" if style == "classic" else "classic"]
        if section == "source" and skip & {"url", "urls"}:
            skip |= {"url", "urls"}  # one or the other
        new = [
            key
            for key, spec in specs.items()
            # Where the bot keeps its own files is not worth offering.
            if key not in skip and not spec["default"].startswith("DATA/")
        ]
        if not new:
            continue
        added[section] = new
        block = [
            f"# Added by update-config.py on {today}. Each is shown with its default, so",
            '# to use one, remove the "# " and change the value.',
        ]
        if section not in place:
            block.append(f"# [{section}]")
        for key in new:
            block += example(key, specs[key])
        blocks.setdefault(place.get(section, len(lines)), []).extend(["", *block])

    for at in sorted(blocks, reverse=True):
        block, tail = blocks[at], lines[at:]
        if not any(line.strip() for line in tail):  # the end of the file
            while at and not lines[at - 1].strip():
                at -= 1
            tail = tail or [""]
        elif tail[0].strip():
            tail = ["", *tail]
        lines[at:] = block + tail
    result = "\n".join(lines)
    if tomllib.loads(result) != before:
        raise RuntimeError("the result would not mean the same, so nothing was changed")
    return result, added


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("config", nargs="?", type=Path, default=ROOT / "config" / "config.toml")
    parser.add_argument("-y", "--yes", action="store_true", help="don't ask")
    args = parser.parse_args()

    settings = json.loads((ROOT / "docs" / "schema.json").read_text("utf-8"))["settings"]
    now = datetime.now()
    try:
        raw = args.config.read_bytes()
        text = raw.decode("utf-8")
        windows = "\r\n" in text
        result, added = update(text.replace("\r\n", "\n"), settings, f"{now:%Y-%m-%d}")
    except (OSError, ValueError, RuntimeError) as e:
        print(f"{args.config}: {e}", file=sys.stderr)
        return 1
    if not added:
        print(f"{args.config} already mentions every setting.")
        return 0

    print("Settings your file doesn't mention. They will be added as comments, so nothing")
    print("changes until you turn one on:")
    for section, keys in added.items():
        print(textwrap.fill(", ".join(keys), 88, initial_indent=f"  [{section}] ",
                            subsequent_indent="      "))  # fmt: skip
    if not args.yes:
        try:
            answer = input(f"Add them to {args.config}? [y/N] ")
        except EOFError:
            answer = ""
        if answer.strip().lower() not in ("y", "yes"):
            print("Nothing changed.")
            return 0

    # The file holds your position and keys, so only you may read the backup.
    backup = args.config.with_name(f"{args.config.name}.bak_{now:%Y%m%d_%H%M%S}")
    try:
        with os.fdopen(os.open(backup, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as f:
            f.write(raw)
        # Written in place, which keeps the file's owner and permissions.
        args.config.write_bytes((result.replace("\n", "\r\n") if windows else result).encode())
    except OSError as e:
        print(f"could not write: {e}", file=sys.stderr)
        return 1
    print(f"Updated {args.config}. The old one is {backup.name}.")
    print("If you turn something on, restart the bot: docker compose restart")
    return 0


if __name__ == "__main__":
    sys.exit(main())

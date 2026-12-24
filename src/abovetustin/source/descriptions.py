"""Who is behind an aircraft whose owner's name says little, for the web page.

``descriptions.csv``, next to this file, is kept by hand: ``match`` is an owner as
the lists of special aircraft write it, a registration or an address; ``name`` is
who that is, when the owner's own name does not say; ``about`` is one plain line;
``source`` is where that comes from. Posts do not use any of it.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

PATH = Path(__file__).with_name("descriptions.csv")


@dataclass(frozen=True, slots=True)
class Description:
    #: Empty when the owner's own name will do.
    name: str
    about: str


class Descriptions:
    def __init__(self, text: str) -> None:
        self._by_match = {
            _plain(row[0]): Description(row[1].strip(), row[2].strip())
            for row in csv.reader(text.splitlines()[1:])
            if len(row) >= 3 and _plain(row[0])
        }

    @classmethod
    def load(cls, path: Path = PATH) -> Descriptions:
        return cls(path.read_text("utf-8-sig"))

    def __len__(self) -> int:
        return len(self._by_match)

    def find(self, address: str, registration: str, owner: str) -> Description | None:
        """The one for this very aircraft, or else for its owner."""
        for match in (registration, address, owner):
            found = self._by_match.get(_plain(match))
            if found is not None:
                return found
        return None


def _plain(text: str) -> str:
    return "".join(filter(str.isalnum, text)).upper()

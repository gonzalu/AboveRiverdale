"""Registration and type from the aircraft database SkyAware serves.

dump1090-fa's ``aircraft.json`` has neither, but its web page ships a
database as JSON files split by address prefix: ``A.json`` holds entries
keyed by the remaining digits and lists under ``children`` the longer
prefixes that have a file of their own. Civil US registrations are left out
of it because they follow from the address, so they are worked out here.
"""

from __future__ import annotations

import json
import logging
from functools import lru_cache
from typing import Any, NamedTuple
from urllib.request import urlopen

log = logging.getLogger(__name__)

# The FAA assigns addresses to N-numbers in order. I and O are not used.
_LETTERS = "ABCDEFGHJKLMNPQRSTUVWXYZ"
_FIRST_US = 0xA00001
_US_COUNT = 915_399
#: Addresses taken by the suffixes "", A, AA, AB ... ZZ after a number.
_SUFFIXES = 601
#: Addresses under each first, second and third digit.
_PER_DIGIT = (101_711, 10_111, 951)
#: Addresses under each fourth digit: none, 24 letters, 10 fifth digits.
_PER_FOURTH = 35


class AirframeDetails(NamedTuple):
    registration: str | None = None
    aircraft_type: str | None = None


def us_registration(hex_code: str) -> str | None:
    """The N-number for a civil US address, else None."""
    try:
        rest = int(hex_code, 16) - _FIRST_US
    except ValueError:
        return None
    if not 0 <= rest < _US_COUNT:
        return None
    number = "N"
    for place, size in enumerate(_PER_DIGIT):
        digit, rest = divmod(rest, size)
        number += str(digit + 1 if place == 0 else digit)  # no N-number starts with 0
        if rest < _SUFFIXES:
            return number + _suffix(rest)
        rest -= _SUFFIXES
    digit, rest = divmod(rest, _PER_FOURTH)
    number += str(digit)
    if rest == 0:
        return number
    return number + (_LETTERS[rest - 1] if rest <= len(_LETTERS) else str(rest - 25))


def _suffix(index: int) -> str:
    if index == 0:
        return ""
    first, second = divmod(index - 1, len(_LETTERS) + 1)
    return _LETTERS[first] + (_LETTERS[second - 1] if second else "")


class SkyAwareDatabase:
    """Looks airframes up in the database under ``url``, e.g.
    ``http://pi/skyaware/db/``. With no ``url`` only US registrations are known."""

    def __init__(self, url: str = "", timeout_s: float = 10.0) -> None:
        self.url = url.rstrip("/")
        self.timeout_s = timeout_s
        self._file = lru_cache(maxsize=32)(self._fetch)

    def lookup(self, hex_code: str) -> AirframeDetails:
        """What is known about the address. A database that cannot be read is
        logged and costs the details, not the image."""
        entry: dict[str, Any] = {}
        if self.url:
            try:
                entry = self._entry(hex_code.upper())
            except Exception as exc:
                log.warning("aircraft database: %s: %s", self.url, exc)
        return AirframeDetails(entry.get("r") or us_registration(hex_code), entry.get("t") or None)

    def _entry(self, address: str) -> dict[str, Any]:
        if address.startswith("~"):
            return {}
        for length in range(1, len(address)):
            data = self._file(address[:length])
            if address[length:] in data:
                return data[address[length:]]
            if address[: length + 1] not in data.get("children", ()):
                break
        return {}

    def _fetch(self, prefix: str) -> dict[str, Any]:
        with urlopen(f"{self.url}/{prefix}.json", timeout=self.timeout_s) as response:
            return json.load(response)

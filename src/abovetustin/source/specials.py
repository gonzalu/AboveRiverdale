"""Which aircraft are special: governments, foreign militaries, famous owners,
company jets and airliners in a special livery.

Three lists, the first that knows the aircraft winning: the config's own
``[[specials.aircraft]]``, this project's list of special liveries, and
plane-alert-db, a list of some 17,000 aircraft kept by the SDR-Enthusiasts
(ODbL). Its categories are gathered into the plainer GROUPS below. Its tags and
category names are jokes, some of them unkind, so none of them is ever shown.

Its list of PIA addresses is left out: those are the temporary addresses the FAA
hands out so that an owner is not recognised.
"""

from __future__ import annotations

import csv
import logging
import os
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass, replace
from pathlib import Path
from uuid import uuid4

from abovetustin.aircraft import Aircraft
from abovetustin.source.airframes import AirframeDatabase
from abovetustin.source.airlines import fetch_bytes
from abovetustin.source.descriptions import Descriptions

log = logging.getLogger(__name__)

DEFAULT_URL = (
    "https://raw.githubusercontent.com/sdr-enthusiasts/plane-alert-db/main/plane-alert-db.csv"
)
DEFAULT_LIVERIES_URL = (
    "https://raw.githubusercontent.com/gonzalu/AboveRiverdale/main/docs/liveries.csv"
)
DEFAULT_PATH = Path("~/.local/share/abovetustin/specials.csv")
DEFAULT_LIVERIES_PATH = Path("~/.local/share/abovetustin/liveries.csv")

LIVERIES = "liveries"
#: The group of a ``[[specials.aircraft]]`` entry that names none.
FAVORITES = "favorites"
#: Only in the catalog; not a group for the config.
US_MILITARY = "us_military"

#: Group names for the config, with what is in each.
GROUPS = {
    "government": "heads of state, royal flights, government departments and the United Nations",
    "foreign_military": "military aircraft of other countries",
    "famous": "jets of well-known people",
    "brands": "jets of well-known companies, teams and churches",
    LIVERIES: "airliners in a special livery",
    "unusual": "NASA, test aircraft, airships, aerobatic teams and other rare sights",
    "historic": "warbirds and other historic aircraft",
    "executive": "other large private and company jets",
    "police": "police and border patrol",
    "medical": "air ambulances",
    "firefighting": "firefighting aircraft",
    "coastguard": "coast guards",
}
DEFAULT_GROUPS = (
    "government",
    "foreign_military",
    "famous",
    "brands",
    LIVERIES,
    "unusual",
)

#: plane-alert-db's categories for aircraft that are not military. What is not here is left out.
_CATEGORY_GROUPS = {
    "Governments": "government",
    "Head of State": "government",
    "Royal Aircraft": "government",
    "Quango": "government",
    "Dictator Alert": "government",
    "Don't you know who I am?": "famous",
    "Oligarch": "famous",
    "Vanity Plate": "famous",
    "As Seen on TV": "brands",
    "Football": "brands",
    "Jesus he Knows me": "brands",
    "Distinctive": "unusual",
    "Joe Cool": "unusual",
    "You came here in that thing?": "unusual",
    "Gas Bags": "unusual",
    "Nuclear": "unusual",
    "Da Comrade": "unusual",
    "Aerobatic Teams": "unusual",
    "Historic": "historic",
    "Climate Crisis": "executive",
    "Bizjets": "executive",
    "Police Forces": "police",
    "UK National Police Air Service": "police",
    "Papers Please": "police",
    "Flying Doctors": "medical",
    "Aerial Firefighter": "firefighting",
    "Fire Fighting": "firefighting",
    "Coastguard": "coastguard",
}
#: The type of a registration that was only reserved; others have had some of them since.
_RESERVED = "Not Yet Allocated"
#: Owners that say nothing; the type is shown instead.
_NAMELESS = frozenset({"", "private", "corporate", "tbc", "unknown", "????"})


@dataclass(frozen=True, slots=True)
class Special:
    name: str
    group: str


@dataclass(frozen=True, slots=True)
class OwnSpecial:
    """One ``[[specials.aircraft]]`` entry: an address, a registration or both."""

    name: str
    group: str = FAVORITES
    address: str | None = None
    registration: str | None = None


@dataclass(frozen=True, slots=True)
class SpecialsConfig:
    groups: frozenset[str] = frozenset(DEFAULT_GROUPS)
    own: tuple[OwnSpecial, ...] = ()
    #: Addresses (lower case) and registrations (see ``_plain``) that are never special.
    exclude: frozenset[str] = frozenset()
    url: str = DEFAULT_URL
    liveries_url: str = DEFAULT_LIVERIES_URL
    path: Path = DEFAULT_PATH
    liveries_path: Path = DEFAULT_LIVERIES_PATH
    timeout_s: float = 60.0
    #: Download again when the local copy is older than this.
    refresh_s: float = 86400.0


@dataclass(frozen=True, slots=True)
class Listed:
    """One entry of the lists, for looking them up."""

    address: str
    registration: str
    name: str
    type: str
    group: str
    #: Whether the bot treats it as special: its group is on and it is not excluded.
    used: bool
    #: Who that is and a line about them, from ``descriptions.csv``; both may be empty.
    known_as: str = ""
    about: str = ""
    #: From the aircraft database, when it knows the same registration.
    year: str = ""
    owner: str = ""


class Specials:
    """Marks the special aircraft among those heard."""

    def __init__(self, config: SpecialsConfig, database: str = "", liveries: str = "") -> None:
        self._exclude = config.exclude
        self._by_address: dict[str, Special] = {}
        self._by_registration: dict[str, Special] = {}
        # Last in wins, so the lists go in from the least to the most particular.
        for address, special in _database_rows(database):
            if special.group in config.groups:
                self._by_address[address] = special
        if LIVERIES in config.groups:
            for address, registration, special in _livery_rows(liveries):
                self._add(address, registration, special)
        self._own_addresses = {o.address for o in config.own if o.address}
        for own in config.own:
            self._add(own.address, own.registration, Special(own.name, own.group))

    def _add(self, address: str | None, registration: str | None, special: Special) -> None:
        if address:
            self._by_address[address] = special
        if registration:
            self._by_registration[plain_registration(registration)] = special

    def __len__(self) -> int:
        return len(set(self._by_address)) + len(self._by_registration)

    def find(self, address: str, registration: str | None) -> Special | None:
        plain = plain_registration(registration or "")
        if address in self._exclude or plain in self._exclude:
            return None
        if address in self._own_addresses:
            return self._by_address[address]
        # The registration first: only the liveries and the config's own list have them.
        return self._by_registration.get(plain) or self._by_address.get(address)

    def fill(self, aircraft: Aircraft) -> Aircraft:
        if aircraft.is_anonymous:
            return aircraft
        special = self.find(aircraft.hex, aircraft.registration)
        if special is None:
            return aircraft
        return replace(aircraft, special=special.name, special_group=special.group)

    @classmethod
    def load(
        cls,
        config: SpecialsConfig,
        fetch: Callable[[str, float], bytes] | None = None,
        now: Callable[[], float] = time.time,
    ) -> Specials:
        """The local copies, refreshed when missing or stale. A download that
        fails leaves the old copy in use, and the config's own list always works."""

        def text(url: str, path: Path, heading: str) -> str:
            path = path.expanduser()
            if not path.exists() or now() - path.stat().st_mtime > config.refresh_s:
                try:
                    _save(path, (fetch or fetch_bytes)(url, config.timeout_s), heading)
                except Exception as exc:
                    log.warning("special aircraft download from %s failed: %s", url, exc)
            return path.read_text("utf-8-sig", "replace") if path.exists() else ""

        database = ""
        if config.groups - {LIVERIES}:
            database = text(config.url, config.path, "$ICAO")
        liveries = ""
        if LIVERIES in config.groups:
            liveries = text(config.liveries_url, config.liveries_path, "icao")
        return cls(config, database, liveries)


def catalog(
    config: SpecialsConfig,
    specials: Specials,
    descriptions: Descriptions | None = None,
    airframes: AirframeDatabase | None = None,
) -> tuple[Listed, ...]:
    """Everything on the local copies of the lists and the config's own, also what
    is in a group that is off. US military aircraft are in it too, under
    US_MILITARY, though the bot knows those by the aircraft database's flag."""

    def text(path: Path) -> str:
        path = path.expanduser()
        return path.read_text("utf-8-sig", "replace") if path.exists() else ""

    entries = [(o.address or "", o.registration or "", o.name, "", o.group) for o in config.own]
    entries += [
        (address, registration, special.name, "", special.group)
        for address, registration, special in _livery_rows(text(config.liveries_path))
    ]
    for row in csv.reader(text(config.path).splitlines()[1:]):
        if len(row) < 10 or len(row[0]) != 6 or row[3].strip() == _RESERVED:
            continue
        us_military = row[5] == "Mil" and row[0].upper().startswith("A")
        group = US_MILITARY if us_military else _group(row[0].upper(), row[5], row[9])
        if group is not None:
            name = _name(row[2], row[3])
            entries.append((row[0].lower(), row[1].strip(), name, row[3].strip(), group))
    listed = []
    for address, registration, name, kind, group in entries:
        used = group != US_MILITARY and specials.find(address, registration) is not None
        found = None if descriptions is None else descriptions.find(address, registration, name)
        known, year, owner = ("", "", "") if airframes is None else airframes.details(address)
        if plain_registration(known) != plain_registration(registration):
            year = owner = ""  # the address has gone to another aircraft since
        listed.append(
            Listed(
                address, registration, name, kind, group, used,
                known_as=found.name if found else "",
                about=found.about if found else "",
                year=year,
                owner=owner,
            )
        )  # fmt: skip
    return tuple(listed)


def plain_registration(registration: str) -> str:
    """``PH-UTL`` and ``phutl`` are the same aircraft."""
    return registration.replace("-", "").replace(" ", "").upper()


def _save(path: Path, data: bytes, heading: str) -> None:
    """Keep a download that starts with the heading its list should have, so an
    error page does not replace a good copy."""
    if not data.decode("utf-8-sig", "replace").startswith(heading):
        raise ValueError("not the list that was expected")
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix(f".{uuid4().hex}.partial")
    try:
        partial.write_bytes(data)
        os.replace(partial, path)
    finally:
        partial.unlink(missing_ok=True)


def _database_rows(text: str) -> Iterator[tuple[str, Special]]:
    """plane-alert-db: address, registration, operator, type, ICAO type, whether it is
    Civ, Mil, Pol or Gov, three tags, category, link."""
    for row in csv.reader(text.splitlines()[1:]):
        if len(row) < 10 or row[3].strip() == _RESERVED:
            continue
        address, operator, kind, sector, category = row[0], row[2], row[3], row[5], row[9]
        group = _group(address.upper(), sector, category)
        if len(address) == 6 and group is not None:
            yield address.lower(), Special(_name(operator, kind), group)


def _group(address: str, sector: str, category: str) -> str | None:
    if sector == "Mil":
        # The US addresses start with A; those are what the military flag is for.
        return None if address.startswith("A") else "foreign_military"
    if category == "Dictator Alert" and sector != "Gov":
        return "famous"
    return _CATEGORY_GROUPS.get(category)


def _name(operator: str, kind: str) -> str:
    name = operator.strip()
    if name.lower() in _NAMELESS:
        return kind.strip()
    return f"Government of {name[7:]}" if name.startswith("Gov of ") else name


def _livery_rows(text: str) -> Iterator[tuple[str, str, Special]]:
    """docs/liveries.csv: icao, registration, name, source."""
    for row in csv.reader(text.splitlines()[1:]):
        if len(row) >= 3 and row[1].strip() and row[2].strip():
            address = row[0].strip().lower()
            yield address, row[1], Special(row[2].strip(), LIVERIES)

"""What each aircraft is, from the tar1090 project's aircraft database.

dump1090-fa says nothing about an aircraft beyond what it transmits, and
readsb only does when it was given a database. This is that database, kept
by the bot: registration, type, long type name, year, owner, and the
military and interesting flags for some 650,000 addresses. It comes as one
compressed CSV and is kept as an SQLite file, so it costs no memory.
"""

from __future__ import annotations

import gzip
import logging
import os
import sqlite3
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path
from uuid import uuid4

from abovetustin.aircraft import Aircraft
from abovetustin.source.airlines import fetch_bytes
from abovetustin.source.skyaware_db import us_registration

log = logging.getLogger(__name__)

DEFAULT_URL = "https://github.com/wiedehopf/tar1090-db/raw/refs/heads/csv/aircraft.csv.gz"
DEFAULT_PATH = Path("~/.local/share/abovetustin/aircraft.sqlite")

#: The addresses the US sets aside for its military, for what is not listed.
_US_MILITARY = range(0xADF7C8, 0xB00000)
_MILITARY = 1

#: hex, registration, type, flags, long type name, year, owner
Row = tuple[str, str, str, int, str, str, str]


@dataclass(frozen=True, slots=True)
class AirframeConfig:
    url: str = DEFAULT_URL
    path: Path = DEFAULT_PATH
    timeout_s: float = 120.0
    #: Download again when the local copy is older than this.
    refresh_s: float = 30 * 86400.0


class AirframeDatabase:
    """Fills in what a receiver does not say about an aircraft."""

    def __init__(self, path: Path | None) -> None:
        self._db = None if path is None else sqlite3.connect(path)
        self._row = lru_cache(maxsize=4096)(self._lookup)

    def __len__(self) -> int:
        if self._db is None:
            return 0
        return int(self._db.execute("SELECT count(*) FROM aircraft").fetchone()[0])

    def fill(self, aircraft: Aircraft) -> Aircraft:
        """The aircraft with its gaps filled; what the receiver did say stands."""
        if aircraft.is_anonymous:
            return aircraft
        row = self._row(aircraft.hex.upper())
        _, registration, kind, flags, description, year, owner = row or ("", "", "", 0, "", "", "")
        if int(aircraft.hex, 16) in _US_MILITARY:
            flags |= _MILITARY
        return replace(
            aircraft,
            registration=aircraft.registration or registration or us_registration(aircraft.hex),
            aircraft_type=aircraft.aircraft_type or kind or None,
            db_flags=aircraft.db_flags or flags or None,
            description=aircraft.description or description or None,
            year=aircraft.year or (int(year) if year.isdigit() else None),
            owner=aircraft.owner or owner or None,
        )

    def details(self, address: str) -> tuple[str, str, str]:
        """The registration, year and owner, each empty when not known."""
        row = self._lookup(address.upper())
        return ("", "", "") if row is None else (row[1], row[5], row[6])

    def _lookup(self, hex_code: str) -> Row | None:
        if self._db is None:
            return None
        return self._db.execute("SELECT * FROM aircraft WHERE hex = ?", (hex_code,)).fetchone()

    @classmethod
    def load(
        cls,
        config: AirframeConfig,
        fetch: Callable[[str, float], bytes] | None = None,
        now: Callable[[], float] = time.time,
    ) -> AirframeDatabase:
        """The local copy, refreshed from ``config.url`` when missing or stale.
        A refresh that fails leaves the old copy in use."""
        path = config.path.expanduser()
        if not path.exists() or now() - path.stat().st_mtime > config.refresh_s:
            try:
                count = _build(path, (fetch or fetch_bytes)(config.url, config.timeout_s))
            except Exception as exc:
                log.warning("aircraft database download from %s failed: %s", config.url, exc)
            else:
                log.info("aircraft database: %d aircraft, saved to %s", count, path)
        if not path.exists():
            log.warning("no aircraft database; only US civil registrations will be known")
            return cls(None)
        return cls(path)


def _build(path: Path, data: bytes) -> int:
    """Write the database beside ``path`` and move it there once it is whole. The
    unfinished file has a name of its own: ``check`` may be run while the bot is
    building the same database."""
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix(f".{uuid4().hex}.partial")
    db = sqlite3.connect(partial)
    try:
        db.execute(
            "CREATE TABLE aircraft (hex TEXT PRIMARY KEY, registration TEXT, type TEXT, "
            "flags INTEGER, description TEXT, year TEXT, owner TEXT) WITHOUT ROWID"
        )
        db.executemany("INSERT OR REPLACE INTO aircraft VALUES (?, ?, ?, ?, ?, ?, ?)", rows(data))
        db.commit()
        count = int(db.execute("SELECT count(*) FROM aircraft").fetchone()[0])
        db.close()
        if not count:
            raise ValueError("no aircraft in the downloaded file")
        os.replace(partial, path)
    finally:
        db.close()
        partial.unlink(missing_ok=True)
    return count


def rows(data: bytes) -> Iterator[Row]:
    """The entries of the compressed CSV: hex;registration;type;flags;name;year;owner;
    with the flags as a string of digits, the first for bit 0."""
    for line in gzip.decompress(data).decode("utf-8", "replace").splitlines():
        fields = line.split(";")
        if len(fields) < 7 or len(fields[0]) != 6:
            continue
        hex_code, registration, kind, digits, description, year, owner = fields[:7]
        flags = sum(1 << bit for bit, digit in enumerate(digits) if digit == "1")
        yield hex_code.upper(), registration, kind, flags, description, year, owner

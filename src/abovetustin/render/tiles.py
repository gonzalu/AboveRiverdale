"""Slippy-map tiles: where they go, and a disk cache for them.

Every image covers nearly the same ground, so after the first one the tiles
come off the disk and the tile server is hardly asked. That, and a
User-Agent that says who is calling, is what OpenStreetMap's tile usage
policy asks for.
"""

from __future__ import annotations

import logging
import math
import os
import time
from collections.abc import Callable
from pathlib import Path
from urllib.request import Request, urlopen

from abovetustin import __version__
from abovetustin.geomath import LatLonDeg

log = logging.getLogger(__name__)

TILE_PX = 256
PROJECT_URL = "https://github.com/kevinabrandon/AboveTustin"
#: How long a cached file is used before it is asked for again.
MAX_AGE_S = 30 * 86_400.0

type PointPx = tuple[float, float]


def world_px(position: LatLonDeg, zoom: int) -> PointPx:
    """Web Mercator pixel coordinates on the whole-world map at ``zoom``."""
    size = TILE_PX * 2**zoom
    sin_lat = math.sin(math.radians(position[0]))
    x = (position[1] + 180) / 360 * size
    y = (0.5 - math.log((1 + sin_lat) / (1 - sin_lat)) / (4 * math.pi)) * size
    return (x, y)


def covering(origin: PointPx, width_px: int, height_px: int, zoom: int) -> list[tuple[int, int]]:
    """The (x, y) tiles that cover a frame whose top left corner is at
    ``origin`` in world pixels."""
    last = 2**zoom - 1
    columns = range(int(origin[0] // TILE_PX), int((origin[0] + width_px - 1) // TILE_PX) + 1)
    rows = range(int(origin[1] // TILE_PX), int((origin[1] + height_px - 1) // TILE_PX) + 1)
    return [(x, y) for y in rows if 0 <= y <= last for x in columns if 0 <= x <= last]


def user_agent(contact: str = "") -> str:
    return f"abovetustin/{__version__} (+{contact or PROJECT_URL})"


def download(url: str, contact: str = "", timeout_s: float = 15.0) -> bytes:
    request = Request(url, headers={"User-Agent": user_agent(contact)})
    with urlopen(request, timeout=timeout_s) as response:
        return response.read()


class FileCache:
    """Files fetched from the web, kept under ``directory``."""

    def __init__(self, directory: Path, fetch: Callable[[str], bytes]) -> None:
        self.directory = directory
        self._fetch = fetch

    def get(self, url: str, name: str) -> bytes:
        """The file at ``url``, from the copy called ``name`` when it is fresh.
        An old copy is used when a new one cannot be had; with no copy at all
        the download error is raised."""
        path = self.directory / name
        if path.is_file() and time.time() - path.stat().st_mtime < MAX_AGE_S:
            return path.read_bytes()
        try:
            data = self._fetch(url)
        except Exception as exc:
            if path.is_file():
                log.warning("using the old copy of %s: %s", name, exc)
                return path.read_bytes()
            raise
        path.parent.mkdir(parents=True, exist_ok=True)
        partial = path.with_name(path.name + ".part")
        partial.write_bytes(data)
        os.replace(partial, path)
        return data

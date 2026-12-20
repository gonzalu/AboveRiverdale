"""Map images in the style of dump1090-mutability's old web page.

The posts of v1 were screenshots of that page: OpenStreetMap underneath, thin
black range rings around a black dot, aircraft coloured by altitude, a black
trail and a white card of details. This module draws that picture from what
the bot polls anyway, so it needs no web map on the receiver: positions come
in through :meth:`ClassicRenderer.observe`, which keeps the trails, and each
image is a self-contained HTML page that a headless browser turns into pixels.

Nothing is copied from dump1090; the look is redrawn.

The dot, the rings and "Distance from Site" all give a position away. Unless
``show_receiver`` is on they are measured from the receiver snapped to the
``grid_deg`` grid, not from the receiver.
"""

from __future__ import annotations

import base64
import html
import logging
from collections import deque
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from abovetustin import geomath, units
from abovetustin.aircraft import Aircraft
from abovetustin.geomath import LatLonDeg
from abovetustin.render import MapImage
from abovetustin.render.countries import Country, country_of
from abovetustin.render.tar1090 import RenderConfig, RenderError, launch_options, snap
from abovetustin.render.tiles import TILE_PX, FileCache, PointPx, covering, download, world_px
from abovetustin.source.photos import Photo
from abovetustin.source.skyaware_db import AirframeDetails, SkyAwareDatabase

log = logging.getLogger(__name__)

DEFAULT_TILE_URL = "https://tile.openstreetmap.org/{z}/{x}/{y}.png"
DEFAULT_ATTRIBUTION = "© OpenStreetMap contributors"
FLAG_URL = "https://flagcdn.com/w40/{iso}.png"

#: An aircraft not heard for this long leaves the map.
VANISH_AFTER_S = 60.0
#: Its trail is kept longer, in case it comes back.
FORGET_AFTER_S = 300.0
#: An aircraft not heard for this long is drawn without waiting for more trail.
QUIET_AFTER_S = 15.0
#: A hole in the trail longer than this is drawn dashed.
TRAIL_GAP_S = 30.0
MAX_TRAIL_POINTS = 4000
#: The disc that marks the sighted aircraft.
MARKER_RADIUS_PX = 22
#: Below this climb or descent rate the altitude gets no arrow.
LEVEL_M_PER_S = units.m_per_s_from_ft_per_min(250)

#: The sighted aircraft is kept this far inside the edges of the image, ...
EDGE_PX = 40
#: ... and out of the corner the details card covers (its right and bottom edges,
#: with its heading on two lines, and half an aircraft to spare).
CARD_CORNER_PX = (420, 200)

#: Hue by altitude in feet, interpolated: orange low, green, blue, magenta high.
_HUES = ((2_000, 20), (10_000, 140), (40_000, 300))

_POINT_NAMES = {
    "N": "North",
    "NE": "Northeast",
    "E": "East",
    "SE": "Southeast",
    "S": "South",
    "SW": "Southwest",
    "W": "West",
    "NW": "Northwest",
}

# Silhouettes pointing north, centred on the origin, about 26 pixels long.
_AIRLINER = (
    "M0,-13 C1.6,-12 1.9,-9.5 1.9,-5 L12.5,3 L12.5,5.6 L1.9,2.4 L1.5,8.8 "
    "L5,11.4 L5,13 L0,11.8 L-5,13 L-5,11.4 L-1.5,8.8 L-1.9,2.4 L-12.5,5.6 "
    "L-12.5,3 L-1.9,-5 C-1.9,-9.5 -1.6,-12 0,-13 Z"
)
_LIGHT = (
    "M0,-10 C2.4,-9.5 2.6,-7.5 2.6,-5.5 L12.5,-5 L12.5,-0.6 L2.4,0.2 L1.6,6 "
    "L5.5,6.8 L5.5,9.8 L0,9.4 L-5.5,9.8 L-5.5,6.8 L-1.6,6 L-2.4,0.2 L-12.5,-0.6 "
    "L-12.5,-5 L-2.6,-5.5 C-2.6,-7.5 -2.4,-9.5 0,-10 Z"
)
_HELICOPTER = (
    "M0,-7 C3,-7 3.2,-1 1.2,1.5 L0.8,9 L3,9 L3,11 L-3,11 L-3,9 L-0.8,9 "
    "L-1.2,1.5 C-3.2,-1 -3,-7 0,-7 Z M-9,-10.5 L9,7.5 L10.5,6 L-7.5,-12 Z "
    "M9,-10.5 L-9,7.5 L-10.5,6 L7.5,-12 Z"
)

_STYLE = """
* { box-sizing: border-box; }
body { margin: 0; overflow: hidden; background: #ddd;
       font-family: Tahoma, "DejaVu Sans", Verdana, sans-serif; }
#map { position: relative; overflow: hidden; }
#map > img { position: absolute; width: 256px; height: 256px; }
#map > svg { position: absolute; left: 0; top: 0; }
#card { position: absolute; left: 8px; top: 8px; width: 390px; padding: 3px 4px;
        background: #fff; color: #000; font-size: 13px; line-height: 20px;
        box-shadow: 2px 2px 6px 1px rgba(0, 0, 0, .55); }
#card .head { font-size: 10px; line-height: 23px; }
#card .head b { font-size: 17px; }
#card .head .arrow { font-size: 14px; }
#card .head img { width: 20px; height: 12px; vertical-align: -1px; }
#card .link { color: #00f; }
#card .row { display: flex; }
#card .row > :first-child { width: 55%; }
#credit { position: absolute; right: 0; bottom: 0; padding: 1px 6px; font-size: 10px;
          background: rgba(255, 255, 255, .8); }
"""

#: Turns a position into pixels from the top left of the image.
type Place = Callable[[LatLonDeg], PointPx]


@dataclass(frozen=True, slots=True)
class ClassicConfig:
    """What this style needs beyond the shared :class:`RenderConfig`."""

    cache_dir: Path
    tile_url: str = DEFAULT_TILE_URL
    attribution: str = DEFAULT_ATTRIBUTION
    #: SkyAware's aircraft database, e.g. ``http://pi/skyaware/db/``; "" for none.
    aircraft_db_url: str = ""
    #: Draw a yellow disc under the sighted aircraft.
    marker: bool = True
    #: Put off drawing an aircraft whose trail is shorter than trail_length_m for
    #: up to this long, while it flies on. 0 draws at once.
    trail_wait_s: float = 0.0
    trail_length_m: float = 5000.0


@dataclass(slots=True)
class _Plane:
    latest: Aircraft
    #: When each position was heard, and the position.
    trail: deque[tuple[datetime, LatLonDeg]] = field(
        default_factory=lambda: deque(maxlen=MAX_TRAIL_POINTS)
    )


class ClassicRenderer:
    """Draws sightings from the snapshots it has been shown."""

    def __init__(
        self,
        config: RenderConfig,
        classic: ClassicConfig,
        receiver: LatLonDeg,
        database: SkyAwareDatabase | None = None,
        cache: FileCache | None = None,
    ) -> None:
        self.config = config
        self.classic = classic
        self.site = receiver if config.show_receiver else snap(receiver, config.grid_deg)
        self.database = database or SkyAwareDatabase(classic.aircraft_db_url)
        self.cache = cache or FileCache(
            classic.cache_dir, lambda url: download(url, config.operator_contact)
        )
        self._planes: dict[str, _Plane] = {}

    def observe(self, aircraft: Iterable[Aircraft], observed_at: datetime) -> None:
        """Take in one snapshot: move the aircraft and extend their trails."""
        for sample in aircraft:
            plane = self._planes.get(sample.hex)
            if plane is None:
                plane = self._planes[sample.hex] = _Plane(sample)
            plane.latest = sample
            position = (sample.lat_deg, sample.lon_deg)
            if not plane.trail or plane.trail[-1][1] != position:
                plane.trail.append((sample.observed_at, position))
        gone = [
            code
            for code, plane in self._planes.items()
            if _age_s(plane.latest, observed_at) > FORGET_AFTER_S
        ]
        for code in gone:
            del self._planes[code]

    def wants_more(self, hex_code: str, waited_s: float) -> bool:
        """Whether to wait longer before drawing ``hex_code``: while its trail is
        shorter than ``trail_length_m``, it was heard lately, and it has been
        waited on for less than ``trail_wait_s``."""
        plane = self._planes.get(hex_code)
        if plane is None or waited_s >= self.classic.trail_wait_s:
            return False
        now = max(p.latest.observed_at for p in self._planes.values())
        # The receiver keeps listing an aircraft for a while after its last position.
        if _age_s(plane.latest, now) + (plane.latest.seen_pos_s or 0.0) > QUIET_AFTER_S:
            return False
        points = [where for _, where in plane.trail]
        length_m = sum(geomath.distance_m(a, b) for a, b in zip(points, points[1:], strict=False))
        return length_m < self.classic.trail_length_m

    def render(self, hex_code: str, position: LatLonDeg, photo: Photo | None = None) -> MapImage:
        """Image of the map with ``hex_code`` selected. ``position`` is its
        closest approach, where ``center = "aircraft"`` puts the frame. The
        card has no room for ``photo``; the post can carry it separately."""
        page = self.page(hex_code, position)
        return MapImage(
            self._screenshot(page),
            f"image/{self.config.image_format}",
            self.config.width_px,
            self.config.height_px,
        )

    def page(self, hex_code: str, position: LatLonDeg) -> str:
        """The image as an HTML document with everything inlined."""
        selected = self._planes.get(hex_code)
        if selected is None:
            raise RenderError(f"{hex_code} has not been seen")
        width_px, height_px = self.config.width_px, self.config.height_px
        zoom, center = self._frame(selected, position)
        middle = world_px(center, zoom)
        origin = (round(middle[0] - width_px / 2), round(middle[1] - height_px / 2))

        def place(where: LatLonDeg) -> PointPx:
            x, y = world_px(where, zoom)
            return (x - origin[0], y - origin[1])

        now = max(plane.latest.observed_at for plane in self._planes.values())
        others = [
            plane.latest
            for code, plane in self._planes.items()
            if code != hex_code and _age_s(plane.latest, now) <= VANISH_AFTER_S
        ]
        shapes = [
            *_site_svg(self.site, self.config.ring_distances_m, place),
            *_trail_svg(list(selected.trail), place),
            *(_plane_svg(a, place, selected=False) for a in others),
            *([_marker_svg(selected.latest, place)] if self.classic.marker else []),
            _plane_svg(selected.latest, place, selected=True),
        ]
        country = country_of(hex_code)
        card = card_html(
            selected.latest,
            self._details(selected.latest),
            country,
            self._flag(country),
            geomath.distance_m(self.site, (selected.latest.lat_deg, selected.latest.lon_deg)),
            now,
        )
        return (
            f'<!DOCTYPE html><html><head><meta charset="utf-8"><style>{_STYLE}</style></head>'
            f'<body><div id="map" style="width:{width_px}px;height:{height_px}px">'
            f"{self._tiles_html(origin, zoom)}"
            f'<svg width="{width_px}" height="{height_px}">{"".join(shapes)}</svg>'
            f'{card}<div id="credit">{html.escape(self.classic.attribution)}</div>'
            "</div></body></html>"
        )

    def _details(self, aircraft: Aircraft) -> AirframeDetails:
        """What the card needs and the sample lacks; nothing is looked up when it has both."""
        if aircraft.registration and aircraft.aircraft_type:
            return AirframeDetails()
        return self.database.lookup(aircraft.hex)

    def _frame(self, plane: _Plane, position: LatLonDeg) -> tuple[int, LatLonDeg]:
        """Zoom and centre for ``config.center``. Centred on the site, the map
        zooms out for an aircraft it would otherwise miss."""
        zoom = self.config.zoom
        if self.config.center == "aircraft":
            return zoom, position
        if self.config.center == "track":
            points = [where for _, where in plane.trail] + [position]
            south, north = min(p[0] for p in points), max(p[0] for p in points)
            west, east = min(p[1] for p in points), max(p[1] for p in points)
            while zoom > 1:
                left, top = world_px((north, west), zoom)
                right, bottom = world_px((south, east), zoom)
                if (
                    right - left <= self.config.width_px * 0.8
                    and bottom - top <= self.config.height_px * 0.8
                ):
                    break
                zoom -= 1
            return zoom, ((south + north) / 2, (west + east) / 2)
        while zoom > 1 and not self._in_view(plane, position, zoom):
            zoom -= 1
        return zoom, self.site

    def _in_view(self, plane: _Plane, position: LatLonDeg, zoom: int) -> bool:
        """Whether an image centred on the site shows the closest approach, and
        the aircraft where it is drawn, clear of the card."""
        middle = world_px(self.site, zoom)
        half_width, half_height = self.config.width_px / 2, self.config.height_px / 2
        # In a small image the card covers the middle too, and no zoom gets clear of it.
        dodge_card = half_width >= CARD_CORNER_PX[0] or half_height >= CARD_CORNER_PX[1]
        latest = (plane.latest.lat_deg, plane.latest.lon_deg)
        for where in (position, latest):
            x, y = world_px(where, zoom)
            left = x - middle[0] + half_width
            top = y - middle[1] + half_height
            if not (
                EDGE_PX <= left <= self.config.width_px - EDGE_PX
                and EDGE_PX <= top <= self.config.height_px - EDGE_PX
            ):
                return False
            if dodge_card and left < CARD_CORNER_PX[0] and top < CARD_CORNER_PX[1]:
                return False
        return True

    def _tiles_html(self, origin: PointPx, zoom: int) -> str:
        """The base map. A tile that cannot be had leaves a grey square; when
        none can, there is no map worth posting."""
        images = []
        for x, y in covering(origin, self.config.width_px, self.config.height_px, zoom):
            url = self.classic.tile_url.format(z=zoom, x=x, y=y)
            try:
                data = self.cache.get(url, f"tiles/{zoom}/{x}/{y}.png")
            except Exception as exc:
                log.warning("map tile %s: %s", url, exc)
                continue
            left, top = x * TILE_PX - origin[0], y * TILE_PX - origin[1]
            images.append(f'<img src="{_data_url(data)}" style="left:{left}px;top:{top}px">')
        if not images:
            raise RenderError("no map tiles could be loaded")
        return "".join(images)

    def _flag(self, country: Country | None) -> str:
        if country is None:
            return ""
        url = FLAG_URL.format(iso=country.iso)
        try:
            return _data_url(self.cache.get(url, f"flags/{country.iso}.png"))
        except Exception as exc:
            log.warning("no flag for %s: %s", country.name, exc)
            return ""

    def _screenshot(self, page_html: str) -> bytes:
        """The browser is started for each image and closed again: a couple of
        seconds a few dozen times a day, and nothing left in memory between."""
        from playwright.sync_api import Error as PlaywrightError
        from playwright.sync_api import sync_playwright

        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(**launch_options(self.config))
                try:
                    page = browser.new_page(
                        viewport={"width": self.config.width_px, "height": self.config.height_px}
                    )
                    page.set_content(page_html, wait_until="load")
                    if self.config.image_format == "jpeg":
                        return page.screenshot(type="jpeg", quality=self.config.jpeg_quality)
                    return page.screenshot(type="png")
                finally:
                    browser.close()
        except PlaywrightError as exc:
            raise RenderError(f"browser failure: {exc}") from exc


def altitude_color(altitude_m: float | None, on_ground: bool, selected: bool) -> str:
    """The fill for an aircraft: hue from altitude, paler when selected."""
    if on_ground:
        hue, saturation, lightness = 120, 100, 30
    elif altitude_m is None:
        hue, saturation, lightness = 0, 0, 40
    else:
        hue, saturation, lightness = round(_hue(_to(altitude_m, "m", "ft"))), 85, 50
    if selected:
        saturation, lightness = max(saturation - 10, 0), lightness + 20
    return f"hsl({hue},{saturation}%,{lightness}%)"


def _hue(altitude_ft: float) -> float:
    if altitude_ft <= _HUES[0][0]:
        return _HUES[0][1]
    for (low, low_hue), (high, high_hue) in zip(_HUES, _HUES[1:], strict=False):
        if altitude_ft <= high:
            return low_hue + (high_hue - low_hue) * (altitude_ft - low) / (high - low)
    return _HUES[-1][1]


def card_html(
    aircraft: Aircraft,
    details: AirframeDetails,
    country: Country | None,
    flag: str,
    site_distance_m: float,
    now: datetime,
) -> str:
    """The white details card, laid out as it was. ``flag`` is an image URL or ""."""
    e = html.escape
    registration = aircraft.registration or details.registration or ""
    kind = aircraft.aircraft_type or details.aircraft_type or ""
    flag_img = f'<img src="{flag}">' if flag else ""
    links = " ".join(
        f'<span class="link">[{name}]</span>'
        for name in ("FlightAware", "FR24", "FlightStats", "PlaneFinder")
    )
    rssi = "n/a" if aircraft.rssi_db is None else f"{aircraft.rssi_db:.1f} dBFS"
    late_s = _age_s(aircraft, now)
    position = f"{aircraft.lat_deg:.3f}°, {aircraft.lon_deg:.3f}°"
    distance_km = _to(site_distance_m, "m", "km")
    distance_nm = _to(site_distance_m, "m", "nautical_mile")
    rows = [
        (f"Altitude: {_altitude(aircraft)}", f"Squawk: {e(aircraft.squawk or 'n/a')}"),
        (f"Speed: {_speed(aircraft.ground_speed_m_per_s)}", f"RSSI: {rssi}"),
        (f"Track: {_track(aircraft.track_deg)}", f"Last seen: {_ago(aircraft.seen_s + late_s)}"),
    ]
    body = "".join(
        f'<div class="row"><span>{left}</span><span>{right}</span></div>' for left, right in rows
    )
    return (
        f'<div id="card"><div class="head"><b>{e(aircraft.ident)}</b> '
        f'<span class="arrow">⇒</span> {flag_img} '
        f'<span class="link">{e(aircraft.hex.upper())}</span> {e(registration)} {e(kind)} '
        f"{links}</div>"
        f"<div>Country of registration: {e(country.name) if country else 'n/a'}</div>{body}"
        f"<div>Position: {position} ({aircraft.seen_pos_s + late_s:.1f}s)</div>"
        f"<div>Distance from Site: {distance_km:.1f} km | {distance_nm:.1f} NM</div></div>"
    )


def _altitude(aircraft: Aircraft) -> str:
    if aircraft.on_ground:
        return "on ground"
    if aircraft.altitude_m is None:
        return "n/a"
    rate = aircraft.vertical_rate_m_per_s or 0.0
    arrow = "▲ " if rate > LEVEL_M_PER_S else "▼ " if rate < -LEVEL_M_PER_S else ""
    return f"{arrow}{aircraft.altitude_m:.0f} m | {_to(aircraft.altitude_m, 'm', 'ft'):.0f} ft"


def _speed(speed_m_per_s: float | None) -> str:
    if speed_m_per_s is None:
        return "n/a"
    speed = units.Quantity(speed_m_per_s, "m/s")
    return f"{speed.to('km/hour').magnitude:.0f} km/h | {speed.to('knot').magnitude:.0f} kt"


def _track(track_deg: float | None) -> str:
    if track_deg is None:
        return "n/a"
    return f"{track_deg:.0f}° ({_POINT_NAMES[geomath.compass_point(track_deg)]})"


def _ago(seen_s: float) -> str:
    return "now" if seen_s < 1 else f"{seen_s:.1f}s"


def _to(value: units.Magnitude, unit: str, wanted: str) -> float:
    return float(units.Quantity(value, unit).to(wanted).magnitude)


def _age_s(aircraft: Aircraft, now: datetime) -> float:
    return (now - aircraft.observed_at).total_seconds()


def _data_url(data: bytes) -> str:
    return f"data:image/png;base64,{base64.b64encode(data).decode('ascii')}"


def _site_svg(site: LatLonDeg, ring_distances_m: Sequence[float], place: Place) -> list[str]:
    x, y = place(site)
    shapes = [f'<circle cx="{x:.1f}" cy="{y:.1f}" r="6" fill="#000"/>']
    one_degree_m = geomath.distance_m(site, (site[0] + 1, site[1]))
    for ring_m in ring_distances_m:
        # Mercator keeps a circle this small round, so one radius is enough.
        radius = y - place((site[0] + ring_m / one_degree_m, site[1]))[1]
        shapes.append(
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{radius:.1f}" fill="none" '
            'stroke="#000" stroke-width="1"/>'
        )
    return shapes


def _trail_svg(trail: Sequence[tuple[datetime, LatLonDeg]], place: Place) -> list[str]:
    """Solid runs, joined by dashes where the aircraft was not heard."""
    runs: list[tuple[bool, list[PointPx]]] = []
    for (before, start), (after, end) in zip(trail, trail[1:], strict=False):
        gap = (after - before).total_seconds() > TRAIL_GAP_S
        if not runs or runs[-1][0] != gap:
            runs.append((gap, [place(start)]))
        runs[-1][1].append(place(end))
    return [
        '<polyline fill="none" stroke="#000" stroke-width="2" stroke-linejoin="round"'
        + (' stroke-dasharray="6 5"' if gap else "")
        + f' points="{" ".join(f"{x:.1f},{y:.1f}" for x, y in points)}"/>'
        for gap, points in runs
    ]


def _marker_svg(aircraft: Aircraft, place: Place) -> str:
    """A yellow disc under the sighted aircraft, so it stands out among the rest
    even with no trail behind it."""
    x, y = place((aircraft.lat_deg, aircraft.lon_deg))
    return (
        f'<circle class="marker" cx="{x:.1f}" cy="{y:.1f}" r="{MARKER_RADIUS_PX}" '
        'fill="#ffd400" fill-opacity="0.55" stroke="#000" stroke-width="1.5"/>'
    )


def _plane_svg(aircraft: Aircraft, place: Place, selected: bool) -> str:
    x, y = place((aircraft.lat_deg, aircraft.lon_deg))
    shape, scale = _AIRLINER, 1
    if aircraft.category == "A7":
        shape = _HELICOPTER
    elif aircraft.category in ("A1", "B1", "B4"):
        shape = _LIGHT
    elif aircraft.category == "A5":
        scale = 1.4
    fill = altitude_color(aircraft.altitude_m, aircraft.on_ground, selected)
    return (
        f'<path d="{shape}" transform="translate({x:.1f},{y:.1f}) '
        f'rotate({aircraft.track_deg or 0:.0f}) scale({scale})" fill="{fill}" '
        f'stroke="#000" stroke-width="{2 if selected else 1}" stroke-linejoin="round"/>'
    )

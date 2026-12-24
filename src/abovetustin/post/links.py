"""Links to the flight on tracking sites and to photos of the aircraft, for
the foot of a post.

Each link is built from the aircraft's address, callsign or registration,
so a link says nothing about where the receiver is. adsb.fi, adsb.lol and
airplanes.live run tar1090's globe, which replays the day's trace of an
address for free; FlightAware and Flightradar24 go by callsign, so a
flight without one gets no link there. JetPhotos and Airliners.net list their
photos of a registration, the newest first. Anonymous (MLAT and TIS-B)
addresses identify nothing and get no links at all.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC
from urllib.parse import quote

from abovetustin.aircraft import Aircraft
from abovetustin.tracker import Sighting


@dataclass(frozen=True, slots=True)
class Link:
    #: What the post shows: the site's name, or its short name.
    label: str
    url: str
    #: The name where the URL is written out after it, if not the label. X and
    #: Threads would make a link of "jp.net", to a site that has nothing to do with it.
    written: str | None = None

    @property
    def line(self) -> str:
        """The link where a post cannot hide a URL behind a label."""
        return f"{self.written or self.label}: {self.url}"


def _globe(host: str) -> Callable[[Aircraft], str | None]:
    """tar1090's globe at ``host``, opened on the address with the trace for
    the day of the sighting. tar1090 files its history by UTC day."""

    def build(a: Aircraft) -> str | None:
        day = a.observed_at.astimezone(UTC).strftime("%Y-%m-%d")
        return f"https://{host}/?icao={a.hex.lower()}&showTrace={day}"

    return build


def _by_callsign(pattern: str) -> Callable[[Aircraft], str | None]:
    def build(a: Aircraft) -> str | None:
        if not a.flight:
            return None
        return pattern.format(callsign=quote(a.flight))

    return build


def _by_registration(pattern: str) -> Callable[[Aircraft], str | None]:
    def build(a: Aircraft) -> str | None:
        if not a.registration:
            return None
        return pattern.format(registration=quote(a.registration, safe=""))

    return build


#: Site name as the config writes it, to what the post shows and the URL for an aircraft.
SITES: dict[str, tuple[str, Callable[[Aircraft], str | None]]] = {
    "adsb.fi": ("adsb.fi", _globe("globe.adsb.fi")),
    "adsb.lol": ("adsb.lol", _globe("globe.adsb.lol")),
    "airplanes.live": ("airplanes.live", _globe("globe.airplanes.live")),
    "flightaware": (
        "FlightAware",
        _by_callsign("https://www.flightaware.com/live/flight/{callsign}"),
    ),
    "flightradar24": ("Flightradar24", _by_callsign("https://www.flightradar24.com/{callsign}")),
    "jetphotos": (
        "jp.net",
        _by_registration("https://www.jetphotos.com/registration/{registration}"),
    ),
    "airliners.net": (
        "a.net",
        _by_registration("https://www.airliners.net/search?registrationActual={registration}"),
    ),
}

#: Names for the short labels that look like the address of another site.
_WRITTEN = {"jetphotos": "JetPhotos", "airliners.net": "Airliners"}


def photo_links(address: str, registration: str) -> list[Link]:
    """Where to see photos of an aircraft, for the web page."""
    links = []
    if registration:
        plain = quote(registration, safe="")
        links = [
            Link("JetPhotos", f"https://www.jetphotos.com/registration/{plain}"),
            Link("Airliners.net", f"https://www.airliners.net/search?registrationActual={plain}"),
        ]
    if address:
        links.append(Link("Planespotters", f"https://www.planespotters.net/hex/{address.upper()}"))
    return links


def live_links(address: str) -> list[Link]:
    """Where to see an aircraft now, for the web page. Not FlightAware, which hides
    many private aircraft when their owners ask."""
    if not address:
        return []
    return [
        Link(host, f"https://globe.{host}/?icao={address.lower()}")
        for host in ("adsb.lol", "adsb.fi")
    ]


def tracking_links(sighting: Sighting, sites: tuple[str, ...]) -> list[Link]:
    """The links the config asks for, in its order, that apply to this sighting."""
    a = sighting.closest
    if a.is_anonymous:
        return []
    out = []
    for name in sites:
        label, build = SITES[name]
        url = build(a)
        if url:
            out.append(Link(label, url, _WRITTEN.get(name)))
    return out

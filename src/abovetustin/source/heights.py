"""Heights no aircraft is at, taken out before anything uses them.

A garbled message can carry any height: a helicopter at 74,300 ft, an
airliner on the runway at 61,800. Besides looking silly in a post, a false
height lifts an aircraft far above the horizon and so into the alarm zone.

A height is not believed when it is

* above ``CEILING_FT``, about the most a business jet is approved for;
* further from the last believed one than any aircraft climbs or dives in
  the time between them; or
* the first one heard, with a position already ``FIRST_POSITION_S`` old.
  An aircraft's position comes with its height, so a height without a
  fresh position came some other way, with less checking.

In its place goes the last believed height for up to ``REMEMBER_S``, and
after that none. A jump is believed after all once ``CONFIRMATIONS`` new
positions in a row agree with it, in case the earlier height was the wrong
one.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import datetime

from abovetustin import geomath, units
from abovetustin.aircraft import Aircraft

CEILING_FT = 51_000.0
#: Faster than anything but a fighter showing off.
CLIMB_FT_PER_MIN = 30_000.0
#: Allowed on top, for rounding and receivers that differ a little.
SLACK_FT = 1_000.0
REMEMBER_S = 60.0
FIRST_POSITION_S = 10.0
CONFIRMATIONS = 3
#: Positions closer together than this are the same one, its age rounded.
SAME_POSITION_S = 0.5

_CEILING_M = units.m_from_ft(CEILING_FT)
_SLACK_M = units.m_from_ft(SLACK_FT)
_CLIMB_M_PER_S = units.m_per_s_from_ft_per_min(CLIMB_FT_PER_MIN)


@dataclass(frozen=True, slots=True)
class _Height:
    altitude_m: float
    at: datetime

    def reaches(self, altitude_m: float, at: datetime) -> bool:
        apart_s = abs((at - self.at).total_seconds())
        return abs(altitude_m - self.altitude_m) <= _SLACK_M + _CLIMB_M_PER_S * apart_s


@dataclass(slots=True)
class _Doubted:
    """A jump waiting to be confirmed."""

    height: _Height
    #: When its latest position was read, and how old it was then.
    position: tuple[datetime, float]
    confirmations: int = 1


class Heights:
    """Remembers each aircraft's last believed height. Give ``check`` every
    poll, whole and in order."""

    def __init__(self) -> None:
        self._believed: dict[str, _Height] = {}
        self._doubted: dict[str, _Doubted] = {}

    def check(self, aircraft: Iterable[Aircraft], now: datetime) -> tuple[Aircraft, ...]:
        """The same aircraft, with the heights that cannot be right replaced."""
        for hex_code, height in list(self._believed.items()):
            if (now - height.at).total_seconds() > REMEMBER_S:
                del self._believed[hex_code]
        checked = tuple(map(self._check, aircraft))
        present = {a.hex for a in checked}
        for hex_code in [h for h in self._doubted if h not in present]:
            del self._doubted[hex_code]
        return checked

    def _check(self, a: Aircraft) -> Aircraft:
        if a.altitude_m is None:
            return a
        if a.on_ground or self._believes(a, a.altitude_m):
            self._believed[a.hex] = _Height(a.altitude_m, a.observed_at)
            self._doubted.pop(a.hex, None)
            return a
        last = self._believed.get(a.hex)
        if last is None:
            return replace(a, altitude_m=None, elevation_deg=None)
        return replace(
            a,
            altitude_m=last.altitude_m,
            elevation_deg=geomath.elevation_angle_deg(a.distance_m, last.altitude_m),
        )

    def _believes(self, a: Aircraft, altitude_m: float) -> bool:
        if altitude_m > _CEILING_M:
            self._doubted.pop(a.hex, None)
            return False
        last = self._believed.get(a.hex)
        if last is None:
            return a.seen_pos_s <= FIRST_POSITION_S
        return last.reaches(altitude_m, a.observed_at) or self._confirmed(a, altitude_m)

    def _confirmed(self, a: Aircraft, altitude_m: float) -> bool:
        height = _Height(altitude_m, a.observed_at)
        position = (a.observed_at, a.seen_pos_s)
        doubted = self._doubted.get(a.hex)
        if doubted is None or not doubted.height.reaches(altitude_m, a.observed_at):
            self._doubted[a.hex] = _Doubted(height, position)
            return False
        doubted.height = height
        read_at, age_s = doubted.position
        newer_s = (a.observed_at - read_at).total_seconds() + age_s - a.seen_pos_s
        if newer_s > SAME_POSITION_S:
            doubted.position = position
            doubted.confirmations += 1
        return doubted.confirmations >= CONFIRMATIONS

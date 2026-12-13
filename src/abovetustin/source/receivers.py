"""Several receivers read as one.

Every receiver is polled each time and the answers are merged by address:
an aircraft heard by more than one is taken from whichever has the freshest
position. One that stops answering, or keeps answering with the same old
data, is left out and tried again now and then, so the rest carry on
without it and without waiting for it.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable, Iterable, Sequence
from concurrent.futures import Future, ThreadPoolExecutor, wait
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta

from abovetustin.aircraft import Aircraft
from abovetustin.source.readsb import Snapshot

log = logging.getLogger(__name__)

#: How long a receiver that is down is left alone between tries.
RETRY_AFTER_S = 5.0
#: How long one poll waits for the receivers that were fine last time.
PATIENCE_S = 3.0
#: A receiver whose clock has not moved for this long has stopped.
FROZEN_AFTER_S = 30.0
#: As has one whose data is this far from the present when it is first read.
MAX_AGE = timedelta(minutes=2)

#: Reads one receiver's aircraft.json.
Fetch = Callable[[str], Snapshot]


@dataclass(frozen=True, slots=True)
class ReceiverStatus:
    url: str
    #: None when it is working, else what is wrong.
    problem: str | None
    #: Aircraft with positions in its last good answer.
    aircraft: int


class _Receiver:
    def __init__(self, url: str) -> None:
        self.url = url
        self.pending: Future[Snapshot] | None = None
        self.problem: str | None = None
        self.retry_at_s = 0.0
        self.aircraft = 0
        self.observed_at: datetime | None = None
        self.moved_at_s = 0.0


class Receivers:
    """Call it for a :class:`Snapshot` of everything all of them hear."""

    def __init__(
        self,
        urls: Sequence[str],
        fetch: Fetch,
        *,
        clock: Callable[[], float] = time.monotonic,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
        patience_s: float = PATIENCE_S,
    ) -> None:
        self._receivers = [_Receiver(url) for url in urls]
        self._fetch = fetch
        self._clock = clock
        self._now = now
        self._patience_s = patience_s
        self._pool = ThreadPoolExecutor(max_workers=len(urls), thread_name_prefix="receiver")

    def status(self) -> list[ReceiverStatus]:
        return [ReceiverStatus(r.url, r.problem, r.aircraft) for r in self._receivers]

    def __call__(self) -> Snapshot:
        """One merged snapshot. Raises when no receiver has anything."""
        if len(self._receivers) == 1:
            return self._only(self._receivers[0])
        any_up = any(r.problem is None for r in self._receivers)
        for r in self._receivers:
            due = r.problem is None or not any_up or self._clock() >= r.retry_at_s
            if r.pending is None and due:
                r.pending = self._pool.submit(self._fetch, r.url)
        # A receiver that is down must not slow the others, so nobody waits for it.
        awaited = [
            r.pending
            for r in self._receivers
            if r.pending is not None and (r.problem is None or not any_up)
        ]
        wait(awaited, timeout=self._patience_s)
        snapshots = [s for s in (self._collect(r) for r in self._receivers) if s is not None]
        if not snapshots:
            raise OSError(
                "no receiver is answering: "
                + "; ".join(f"{r.url}: {r.problem or 'no answer yet'}" for r in self._receivers)
            )
        return merge(snapshots)

    def _only(self, r: _Receiver) -> Snapshot:
        try:
            snapshot = self._fetch(r.url)
        except Exception as exc:
            r.problem = str(exc)
            raise
        r.problem, r.aircraft = None, len(snapshot.aircraft)
        return snapshot

    def _collect(self, r: _Receiver) -> Snapshot | None:
        if r.pending is None:
            return None
        if not r.pending.done():
            self._down(r, "no answer")
            return None
        pending, r.pending = r.pending, None
        try:
            snapshot = pending.result()
        except Exception as exc:
            # urllib wraps the reason in "<urlopen error ...>".
            self._down(r, str(getattr(exc, "reason", exc)) or type(exc).__name__)
            return None
        if snapshot.observed_at != r.observed_at:
            r.observed_at, r.moved_at_s = snapshot.observed_at, self._clock()
        if (
            self._clock() - r.moved_at_s > FROZEN_AFTER_S
            or abs(self._now() - snapshot.observed_at) > MAX_AGE
        ):
            self._down(r, f"stuck at {snapshot.observed_at:%Y-%m-%d %H:%M:%S} UTC")
            return None
        if r.problem is not None:
            log.info("receiver %s is back", r.url)
        r.problem, r.aircraft = None, len(snapshot.aircraft)
        return snapshot

    def _down(self, r: _Receiver, problem: str) -> None:
        if r.problem is None:
            log.warning("receiver %s left out: %s", r.url, problem)
        r.problem, r.aircraft = problem, 0
        r.retry_at_s = self._clock() + RETRY_AFTER_S


def merge(snapshots: Iterable[Snapshot]) -> Snapshot:
    """One snapshot of every aircraft, each from whoever has its freshest position."""
    snapshots = list(snapshots)
    heard: dict[str, list[Aircraft]] = {}
    for snapshot in snapshots:
        for a in snapshot.aircraft:
            heard.setdefault(a.hex, []).append(a)
    return Snapshot(
        max(s.observed_at for s in snapshots),
        sum(s.messages for s in snapshots),
        tuple(_combine(samples) for samples in heard.values()),
    )


def _combine(samples: list[Aircraft]) -> Aircraft:
    """The sample with the freshest position. What it lacks, such as a
    callsign only the other receiver caught, comes from the others."""
    samples = sorted(
        samples, key=lambda a: a.observed_at - timedelta(seconds=a.seen_pos_s), reverse=True
    )
    best = samples[0]
    missing = {
        name: value
        for name in ("flight", "squawk", "category")
        if getattr(best, name) is None
        and (value := next((v for s in samples if (v := getattr(s, name)) is not None), None))
    }
    return replace(best, **missing) if missing else best

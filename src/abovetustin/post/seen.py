"""How often each aircraft has been posted, counted from the sightings log.

The log already holds every sighting, so the count is one pass over it at
startup and one increment per posted sighting after that: no second store
to keep. Counting is by 24-bit address; anonymous (MLAT and TIS-B)
addresses identify nothing, so they are neither counted nor numbered.
Records written before the ``posted`` key existed are judged by the
current skip rules, as the ``compose`` command judges them. A dry run
counts like a live run: the log cannot tell them apart.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping
from datetime import datetime, timedelta
from pathlib import Path

from abovetustin.post import Post
from abovetustin.post.jsonl import from_record, records
from abovetustin.post.template import PostConfig, skipped_by
from abovetustin.tracker import Sighting


class SeenCounter:
    """Posted sightings per address. A sink as well: feed it every post and
    it keeps itself current."""

    def __init__(self, counts: Mapping[str, int] | None = None) -> None:
        self.counts: Counter[str] = Counter(counts or {})
        #: When each aircraft was last posted.
        self.posted_at: dict[str, datetime] = {}

    @classmethod
    def load(cls, path: Path, config: PostConfig) -> SeenCounter:
        """Counts from the log at ``path``; empty when there is no log yet."""
        seen = cls()
        if path.exists():
            for rec in records(path):
                hex_code = str(rec["closest"]["hex"])
                if hex_code.startswith("~"):
                    continue
                posted = rec.get("posted")
                if posted is None:
                    posted = skipped_by(from_record(rec), config) is None
                if posted:
                    seen._count(
                        hex_code.lower(), datetime.fromisoformat(rec["closest"]["observed_at"])
                    )
        return seen

    def _count(self, hex_code: str, when: datetime) -> None:
        self.counts[hex_code] += 1
        self.posted_at[hex_code] = when

    def too_soon(self, sighting: Sighting, repeat_after_s: float) -> bool:
        """Whether this aircraft was posted less than ``repeat_after_s`` ago. Never
        for an anonymous address, which may be another aircraft each time."""
        a = sighting.closest
        last = None if a.is_anonymous else self.posted_at.get(a.hex.lower())
        return last is not None and a.observed_at - last < timedelta(seconds=repeat_after_s)

    def seen(self, hex_code: str) -> int | None:
        """How many posted sightings this aircraft will have once the one in
        hand is posted: 1 the first time. None for an anonymous address."""
        if hex_code.startswith("~"):
            return None
        return self.counts[hex_code.lower()] + 1

    def post(self, post: Post) -> None:
        """Count the sighting once it has gone to the posters."""
        a = post.sighting.closest
        if post.skipped_by is None and not a.is_anonymous:
            self._count(a.hex.lower(), a.observed_at)

    @property
    def aircraft(self) -> int:
        return sum(1 for n in self.counts.values() if n)

    @property
    def total(self) -> int:
        return sum(self.counts.values())

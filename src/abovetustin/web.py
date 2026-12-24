"""A web page of what the bot has been doing.

It reads the sightings log and the image directory and changes nothing:
what was caught, what each post said or would have said, what was skipped,
and how the receivers are. A search goes through the sightings and, on a tab of
its own, the lists of special aircraft. It has no login, so it belongs on the home
network and not on the internet.
"""

from __future__ import annotations

import difflib
import html
import json
import logging
import re
import threading
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlencode, urlsplit

from abovetustin.aircraft import Aircraft
from abovetustin.post.jsonl import from_record, records
from abovetustin.post.links import Link, live_links, photo_links
from abovetustin.post.template import PostConfig, compose, variables
from abovetustin.source.photos import PhotoLookup
from abovetustin.source.receivers import ReceiverStatus
from abovetustin.source.specials import US_MILITARY, Listed
from abovetustin.tracker import Sighting

log = logging.getLogger(__name__)

PAGE_SIZE = 30
NEAREST = 6
#: The tabs of sightings, and the one of the special aircraft lists.
VIEWS = {"posts": "Posts", "skipped": "Skipped", "all": "Everything"}
SPECIALS = "specials"
MAX_QUERY = 80
SUGGESTIONS = 5

#: A green and a red dot.
_WORKING, _DOWN = "&#x1F7E2;", "&#x1F534;"

_IMAGE_NAME = re.compile(r"^[0-9A-Za-z_]+\.(jpg|jpeg|png)$")


@dataclass(frozen=True, slots=True)
class WebConfig:
    host: str = "0.0.0.0"
    port: int = 8095


@dataclass(slots=True)
class Live:
    """What only the running bot knows; the poll loop keeps it current."""

    mode: str
    receivers: Callable[[], Sequence[ReceiverStatus]]
    dry_run: bool = True
    started_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    polled_at: datetime | None = None
    aircraft: tuple[Aircraft, ...] = ()


class Page:
    """Builds the page from the log, which is read again only when it has grown."""

    def __init__(
        self,
        log_path: Path,
        image_dir: Path,
        post: PostConfig,
        max_length: int,
        live: Live,
        listed: Sequence[Listed] | None = None,
        photos: PhotoLookup | None = None,
    ) -> None:
        self.log_path = log_path
        self.image_dir = image_dir
        self.post = post
        self.max_length = max_length
        self.live = live
        self._lock = threading.Lock()
        self._size = -1
        self._records: list[dict[str, Any]] = []
        #: The special aircraft lists with the text to search, None when they are off.
        self._listed = None if listed is None else [(e, _listed_text(e)) for e in listed]
        #: The first entry of an address is the one the bot goes by.
        self._by_address = {e.address: e for e in reversed(listed or ()) if e.address}
        self._photos = photos
        self._photo_lock = threading.Lock()

    def records(self) -> list[dict[str, Any]]:
        """Every logged sighting, oldest first."""
        with self._lock:
            size = self.log_path.stat().st_size if self.log_path.exists() else 0
            if size != self._size:
                self._records = list(records(self.log_path)) if size else []
                self._size = size
            return self._records

    def image(self, name: str) -> bytes | None:
        """An image by file name, None for anything that is not one of ours."""
        if not _IMAGE_NAME.match(name):
            return None
        path = self.image_dir / name
        return path.read_bytes() if path.is_file() else None

    def photo(self, address: str) -> dict[str, str] | None:
        """A photo of an aircraft on the lists, with its credit; None when there is none.
        One at a time, to go easy on planespotters.net."""
        if self._photos is None or address not in self._by_address:
            return None
        with self._photo_lock:
            photo = self._photos.lookup(address)
        if photo is None:
            return None
        return {"src": photo.data_url, "link": photo.link, "photographer": photo.photographer}

    def html(
        self, view: str = "posts", page: int = 1, now: datetime | None = None, query: str = ""
    ) -> str:
        now = now or datetime.now(UTC)
        query = query.strip()[:MAX_QUERY]
        words = _words(query)
        if not words:
            query = ""
        views = VIEWS if self._listed is None else {**VIEWS, SPECIALS: "Special aircraft lists"}
        if view not in views:
            view = "posts"
        logged = self.records()
        found = [r for r in logged if _matches(words, self._text(r))] if words else logged
        listed = [e for e, text in self._listed or () if _matches(words, text)]
        posts = [r for r in found if _posted(r)]
        counts = {
            "posts": len(posts),
            "skipped": len(found) - len(posts),
            "all": len(found),
            SPECIALS: len(listed),
        }
        pages = max(1, -(-counts[view] // PAGE_SIZE))
        page = min(max(1, page), pages)
        part = slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE)
        if view == SPECIALS:
            seen = Counter(r["closest"]["hex"] for r in logged)
            exact = "".join(words)  # the very aircraft before those that only mention it
            listed.sort(key=lambda e: exact not in (_plain(e.registration), _plain(e.address)))
            cards = "".join(self._listed_card(e, seen[e.address]) for e in listed[part])
        else:
            wanted = [
                r for r in reversed(found) if view == "all" or _posted(r) == (view == "posts")
            ]
            cards = "".join(self._card(r) for r in wanted[part])
        if not cards:
            cards = self._nothing(view, query, counts, logged)
        tabs = "".join(
            f'<a href="{_link(key, query)}"{" class=on" if key == view else ""}>'
            f"{title} <b>{counts[key]:,}</b></a>"
            for key, title in views.items()
        )
        pager = "" if pages == 1 else self._pager(view, page, pages, query)
        script = f"<script>{_PHOTOS}</script>" if view == SPECIALS and self._photos else ""
        # A reader on page 1 wants the news; one further back, or searching, wants to be left alone.
        live = page == 1 and not query and view != SPECIALS
        refresh = '<meta http-equiv="refresh" content="30">' if live else ""
        return (
            '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            f"{refresh}<title>AboveRiverdale</title><style>{_STYLE}</style></head><body>"
            '<header><h1><a href="/">&#x2708;&#xFE0F; AboveRiverdale</a></h1>'
            f"{'' if query else self._status(now) + self._last_day(logged, now)}</header>"
            f"{self._search(view, query)}"
            f"<nav>{tabs}</nav><main>{cards}</main>{pager}{script}</body></html>"
        )

    def _text(self, record: dict[str, Any]) -> str:
        """What a search of the sightings looks through."""
        entry = self._by_address.get(record["closest"]["hex"])
        text = _sighting_text(record)
        return text if entry is None else " ".join([text, *_words(_who(entry))])

    def _last_day(self, logged: Sequence[dict[str, Any]], now: datetime) -> str:
        day = [r for r in logged if now - _closest_at(r) < timedelta(hours=24)]
        posts = sum(_posted(r) for r in day)
        verb = "would have been posted" if self.live.dry_run else "posted"
        return f"<p><b>Last 24 hours:</b> {posts} {verb}, {len(day) - posts} skipped.</p>"

    @staticmethod
    def _search(view: str, query: str) -> str:
        clear = f' <a href="{_link(view)}">Clear</a>' if query else ""
        return (
            f'<form action="/" role="search"><input type="hidden" name="view" value="{view}">'
            f'<input type="search" name="q" value="{_e(query)}" maxlength="{MAX_QUERY}" '
            'aria-label="Search" placeholder="Registration, callsign, type, owner...">'
            f"<button>Search</button>{clear}</form>"
        )

    def _nothing(
        self, view: str, query: str, counts: dict[str, int], logged: Sequence[dict[str, Any]]
    ) -> str:
        """What to say in place of an empty list, with the nearest names for a typo."""
        if not query:
            return "<p class=empty>Nothing here yet.</p>"
        quoted = f"<b>{_e(query)}</b>"
        if view in VIEWS and counts["all"]:
            other = "skipped" if view == "posts" else "posts"
            return (
                f"<p class=empty>No {view} match {quoted}, but there are "
                f'<a href="{_link(other, query)}">{counts[other]} under {VIEWS[other]}</a>.</p>'
            )
        if view == SPECIALS:
            text = f"{quoted} is not on the lists."
            names = {e.registration for e, _ in self._listed or ()}
        else:
            text = f"No sightings match {quoted}, posted or skipped."
            names = {r["closest"].get(k) for r in logged for k in ("registration", "flight")}
        plain = {_plain(name): name.strip() for name in names if name}
        near = difflib.get_close_matches(_plain(query), plain, SUGGESTIONS, 0.75)
        links = ", ".join(f'<a href="{_link(view, plain[n])}">{_e(plain[n])}</a>' for n in near)
        return f"<p class=empty>{text}{f' Close to it: {links}' if links else ''}</p>"

    @staticmethod
    def _listed_card(entry: Listed, seen: int) -> str:
        aircraft = [f for f in (entry.registration, entry.type, entry.year) if f]
        title = entry.known_as or entry.name
        # The type stands in for an owner without a name.
        title = "" if title == entry.type and entry.registration else title
        owners = {_plain(n): n for n in (entry.owner, entry.name) if n and n != entry.type}
        owners.pop(_plain(title), None)
        if len(owners) == 2 and _plain(entry.owner).startswith(_plain(entry.name)):
            del owners[_plain(entry.name)]  # DJT Operations, DJT OPERATIONS I LLC
        owner = f"Owner: {_e(' / '.join(reversed(owners.values())))}<br>" if owners else ""
        about = f"<p>{_e(entry.about)}</p>" if entry.about else ""
        if entry.group == US_MILITARY:
            use = "US military: the bot knows these from its aircraft database"
        else:
            use = f"Group {entry.group}: " + ("on" if entry.used else "off in your settings")
        times = "once" if seen == 1 else f"{seen} times"
        sightings = (
            f'<a href="{_link("all", entry.address)}">Seen {times}</a>' if seen else "Not seen yet"
        )
        address = f" <i>{_e(entry.address.upper())}</i>" if entry.address else ""
        return (
            f'<article class=skip data-photo="{_e(entry.address)}">'
            + (f"<h2>{_e(title)}</h2>" if title else "")
            + f"{about}<p><b>{' &#xB7; '.join(map(_e, aircraft))}</b>{address}</p>"
            f"<p class=facts>{owner}{_e(use)}</p>"
            f"{_links('Photos', photo_links(entry.address, entry.registration))}"
            f"{_links('Track', live_links(entry.address))}"
            f"<p>{sightings}</p></article>"
        )

    def _status(self, now: datetime) -> str:
        live = self.live
        mode = (
            "<span class=dry>DRY RUN: nothing is posted</span>"
            if live.dry_run
            else f"<span class=live>LIVE: {_e(live.mode)}</span>"
        )
        stale = live.polled_at is None or now - live.polled_at > timedelta(minutes=1)
        heard = "<span class=bad>no data in the last minute</span>" if stale else "working"
        receivers = "".join(
            f"<li>{_WORKING if r.problem is None else _DOWN} {_e(urlsplit(r.url).netloc)}: "
            + (f"{r.aircraft} aircraft" if r.problem is None else _e(r.problem))
            + "</li>"
            for r in live.receivers()
        )
        near = sorted(live.aircraft, key=lambda a: a.distance_m)[:NEAREST]
        nearest = "".join(f"<li>{self._nearby(a, now)}</li>" for a in near)
        return (
            f"<p>{mode} &#xB7; {heard} &#xB7; running since {self._local(live.started_at)}</p>"
            f"<div class=lists><div><b>Receivers</b><ul>{receivers}</ul></div>"
            f"<div><b>Nearest now</b><ul>{nearest or '<li>nothing</li>'}</ul></div></div>"
        )

    def _nearby(self, aircraft: Aircraft, now: datetime) -> str:
        v = variables(Sighting(aircraft, now, now, 1), self.post.tz)
        kind = "" if v["desc"] == "?" else f" ({v['desc']})"
        return _e(f"{v['flight']}{kind}: {v['dist_mi']} mi, {v['alt_ft_comma']} ft")

    def _card(self, record: dict[str, Any]) -> str:
        sighting = from_record(record)
        v = variables(sighting, self.post.tz)
        facts = [
            v[name]
            for name in ("registration", "desc", "year", "operator", "route")
            if v[name] not in ("?", "")
        ]
        if sighting.closest.military:
            facts.append("military")
        if sighting.closest.special:
            facts.append(f"special: {sighting.closest.special}")
        known = " &#xB7; ".join(map(_e, facts))
        c = sighting.closest
        entry = self._by_address.get(c.hex)
        who = _e(_who(entry)) if entry else ""
        more = f"<p>{who}</p>" if who else ""
        if not c.is_anonymous:
            more += _links("Photos", photo_links(c.hex, c.registration or ""))
        when = self._local(sighting.closest.observed_at)
        if not _posted(record):
            rule = record.get("skipped_by")
            why = f"skipped by {_e(rule)}" if rule else "skipped"
            return (
                f"<article class=skip><p><b>{_e(v['flight'])}</b> <i>{why}</i> &#xB7; {when}</p>"
                f"<p class=facts>{known}<br>{v['dist_mi']} mi away at "
                f"{v['alt_ft_comma']} ft</p>{more}</article>"
            )
        name = record.get("image")
        picture = ""
        if name and _IMAGE_NAME.match(name):
            picture = (
                f'<a href="/images/{name}"><img loading="lazy" src="/images/{name}" alt=""></a>'
            )
        text = compose(sighting, self.post, self.max_length)
        return (
            f"<article>{picture}<p class=post>{_e(text)}</p>"
            f"<p class=facts>{known}</p>{more}"
            f"<p>{_outcome(record)} &#xB7; {when}</p></article>"
        )

    def _local(self, moment: datetime) -> str:
        return f"{moment.astimezone(self.post.tz):%a %b %d, %H:%M}"

    @staticmethod
    def _pager(view: str, page: int, pages: int, query: str) -> str:
        newer = older = ""
        if page > 1:
            newer = f'<a href="{_link(view, query, page - 1)}">&#x2190; Previous</a>'
        if page < pages:
            older = f'<a href="{_link(view, query, page + 1)}">Next &#x2192;</a>'
        return f"<footer>{newer} Page {page} of {pages} {older}</footer>"


def serve(config: WebConfig, page: Page) -> ThreadingHTTPServer:
    """Start answering in the background and return the server."""

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            url = urlsplit(self.path)
            if url.path == "/":
                query = parse_qs(url.query)
                view = query.get("view", ["posts"])[0]
                number = query.get("page", ["1"])[0]
                try:
                    body = page.html(
                        view,
                        int(number[:9]) if number.isascii() and number.isdigit() else 1,
                        query=query.get("q", [""])[0],
                    ).encode()
                except Exception:
                    log.exception("web page failed")
                    self.send_error(500)
                    return
                self._send(body, "text/html; charset=utf-8", "no-store")
                return
            if url.path.startswith("/images/"):
                name = url.path.removeprefix("/images/")
                image = page.image(name)
                if image is not None:
                    kind = "image/png" if name.endswith(".png") else "image/jpeg"
                    self._send(image, kind, "max-age=86400")
                    return
            if url.path.startswith("/photo/"):
                photo = page.photo(url.path.removeprefix("/photo/"))
                # No photo may only mean not now, so the browser is not to remember that.
                cache = "no-store" if photo is None else "max-age=3600"
                self._send(json.dumps(photo).encode(), "application/json", cache)
                return
            self.send_error(404)

        def _send(self, body: bytes, content_type: str, cache: str) -> None:
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", cache)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: Any) -> None:
            log.debug("web: " + format, *args)

    server = ThreadingHTTPServer((config.host, config.port), Handler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, name="web", daemon=True).start()
    return server


def _posted(record: dict[str, Any]) -> bool:
    """Whether the skip rules let it through; older records do not say, and were."""
    return record.get("posted") is not False


def _plain(text: str) -> str:
    """``T7-CZW`` and ``t7czw`` are the same."""
    return "".join(filter(str.isalnum, text)).upper()


def _words(text: str) -> list[str]:
    return [plain for word in text.split() if (plain := _plain(word))]


def _search_text(address: str, *parts: str | None) -> str:
    """What a search looks through. The address is only found whole, marked so by
    _matches, as three or four of its digits turn up in many others."""
    return " ".join([f"={_plain(address)}=", *_words(" ".join(p for p in parts if p))])


def _matches(words: Sequence[str], text: str) -> bool:
    """Whether every word is somewhere in the text, or is the address."""
    return all(word in text.partition(" ")[2] or f"={word}=" in text for word in words)


def _sighting_text(record: dict[str, Any]) -> str:
    c = record["closest"]
    airports = (record.get("route") or {}).get("airports", ())
    return _search_text(
        c["hex"],
        *(c.get(k) for k in ("registration", "flight", "aircraft_type", "description", "owner")),
        c.get("special"),
        c.get("special_group"),
        record.get("operator"),
        "military" if (c.get("db_flags") or 0) & 1 else None,
        *(a.get(k) for a in airports for k in ("icao", "iata", "location")),
    )


def _listed_text(entry: Listed) -> str:
    return _search_text(
        entry.address,
        entry.registration, entry.name, entry.type, entry.group,
        entry.known_as, entry.about, entry.owner,
    )  # fmt: skip


def _who(entry: Listed) -> str:
    """``Donald Trump: His own Boeing 757...``, or just the part there is."""
    return ": ".join(part for part in (entry.known_as, entry.about) if part)


def _links(title: str, links: Sequence[Link]) -> str:
    if not links:
        return ""
    shown = " &#xB7; ".join(
        f'<a href="{_e(link.url)}" target="_blank" rel="noopener noreferrer">{_e(link.label)}</a>'
        for link in links
    )
    return f"<p class=links>{title}: {shown}</p>"


def _link(view: str, query: str = "", page: int = 1) -> str:
    """The address of a tab, ready for an href."""
    parts: dict[str, str | int] = {"view": view}
    if query:
        parts["q"] = query
    if page > 1:
        parts["page"] = page
    return _e("/?" + urlencode(parts))


def _closest_at(record: dict[str, Any]) -> datetime:
    return datetime.fromisoformat(record["closest"]["observed_at"])


def _outcome(record: dict[str, Any]) -> str:
    """Where the post went, with links, or that it went nowhere."""
    went = record.get("posts") or {}
    if not went:
        return "Not sent"
    parts = []
    for where, result in went.items():
        if isinstance(result, str) and result.startswith("https://"):
            parts.append(f'<a href="{_e(result)}">On {_e(where)}</a>')
        else:
            parts.append(f"{_e(where)}: {'sent' if result else 'FAILED'}")
    return ", ".join(parts)


def _e(text: str) -> str:
    return html.escape(text)


_STYLE = """
:root { color-scheme: light dark; --card: #fff; --page: #eef1f4; --line: #d5dbe1; --dim: #5b6670; }
@media (prefers-color-scheme: dark) {
  :root { --card: #1c2127; --page: #12161a; --line: #333b44; --dim: #9aa6b2; } }
* { box-sizing: border-box; }
body { margin: 0 auto; padding: 16px; max-width: 1280px; background: var(--page);
  font: 15px/1.45 system-ui, sans-serif; }
h1 { margin: 0; font-size: 24px; } p { margin: 6px 0; } a { color: #1d7fd6; }
ul { margin: 4px 0; padding: 0; list-style: none; }
.lists { display: flex; flex-wrap: wrap; gap: 8px 48px; margin: 10px 0; }
.dry, .live { padding: 2px 8px; border-radius: 4px; color: #fff; font-weight: 600; }
.dry { background: #8a5a00; } .live { background: #14713d; } .bad { color: #d33; }
h1 a { color: inherit; text-decoration: none; }
form { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin: 16px 0; }
input[type=search], button { font: inherit; padding: 8px 12px; border-radius: 8px;
  border: 1px solid var(--line); }
input[type=search] { flex: 1 1 200px; min-width: 0; max-width: 480px; background: var(--card);
  color: inherit; }
button { background: #1d6fb8; border-color: #1d6fb8; color: #fff; cursor: pointer; }
nav { display: flex; flex-wrap: wrap; gap: 8px; margin: 16px 0; }
nav a { padding: 6px 14px; border: 1px solid var(--line); border-radius: 16px;
  text-decoration: none; }
nav a.on { background: #1d6fb8; border-color: #1d6fb8; color: #fff; }
main { display: grid; gap: 16px; align-items: start;
  grid-template-columns: repeat(auto-fill, minmax(min(100%, 360px), 1fr)); }
article { padding: 12px; background: var(--card); border: 1px solid var(--line);
  border-radius: 8px; overflow-wrap: anywhere; }
article img { display: block; width: 100%; height: auto; border-radius: 4px; }
h2 { margin: 0; font-size: 18px; line-height: 1.25; }
figure { margin: 0 0 10px; } figcaption { color: var(--dim); font-size: 12px; margin-top: 4px; }
.links { font-size: 14px; }
.facts, .skip i, .empty { color: var(--dim); } footer { margin: 20px 0; text-align: center; }
"""

#: Asks for a card's photo when it comes into view, one after the other. A card that was
#: scrolled past before its turn waits until it is in view again.
_PHOTOS = """
let last = Promise.resolve();
async function show(card) {
  const box = card.getBoundingClientRect();
  if (box.bottom < 0 || box.top > innerHeight) return seen.observe(card);
  try {
    const photo = await (await fetch("/photo/" + card.dataset.photo)).json();
    if (!photo) return;
    const figure = document.createElement("figure"), image = new Image();
    image.src = photo.src;
    image.alt = "";
    const credit = document.createElement("a");
    credit.href = /^https:/.test(photo.link) ? photo.link : "https://www.planespotters.net/";
    credit.target = "_blank";
    credit.rel = "noopener noreferrer";
    credit.textContent = "\u00a9 " + (photo.photographer || "unknown") + " / planespotters.net";
    const caption = document.createElement("figcaption");
    caption.append(credit);
    figure.append(image, caption);
    card.prepend(figure);
  } catch {}
}
const seen = new IntersectionObserver((entries) => {
  for (const entry of entries) {
    if (!entry.isIntersecting) continue;
    seen.unobserve(entry.target);
    last = last.then(() => show(entry.target));
  }
});
for (const card of document.querySelectorAll("[data-photo]:not([data-photo=''])"))
  seen.observe(card);
"""

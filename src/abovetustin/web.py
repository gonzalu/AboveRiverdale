"""A web page of what the bot has been doing.

It reads the sightings log and the image directory and changes nothing:
what was caught, what each post said or would have said, what was skipped,
and how the receivers are. It has no login, so it belongs on the home
network and not on the internet.
"""

from __future__ import annotations

import html
import logging
import re
import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

from abovetustin.aircraft import Aircraft
from abovetustin.post.jsonl import from_record, records
from abovetustin.post.template import PostConfig, compose, variables
from abovetustin.source.receivers import ReceiverStatus
from abovetustin.tracker import Sighting

log = logging.getLogger(__name__)

PAGE_SIZE = 30
NEAREST = 6
VIEWS = {"posts": "Posts", "skipped": "Skipped", "all": "Everything"}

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
        self, log_path: Path, image_dir: Path, post: PostConfig, max_length: int, live: Live
    ) -> None:
        self.log_path = log_path
        self.image_dir = image_dir
        self.post = post
        self.max_length = max_length
        self.live = live
        self._lock = threading.Lock()
        self._size = -1
        self._records: list[dict[str, Any]] = []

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

    def html(self, view: str = "posts", page: int = 1, now: datetime | None = None) -> str:
        now = now or datetime.now(UTC)
        logged = self.records()
        wanted = [r for r in reversed(logged) if view == "all" or _posted(r) == (view == "posts")]
        pages = max(1, -(-len(wanted) // PAGE_SIZE))
        page = min(max(1, page), pages)
        shown = wanted[(page - 1) * PAGE_SIZE : page * PAGE_SIZE]
        day = [r for r in logged if now - _closest_at(r) < timedelta(hours=24)]
        posts = sum(_posted(r) for r in day)
        counts = {
            "posts": sum(_posted(r) for r in logged),
            "all": len(logged),
        }
        counts["skipped"] = counts["all"] - counts["posts"]
        tabs = "".join(
            f'<a href="/?view={key}"{" class=on" if key == view else ""}>'
            f"{title} <b>{counts[key]}</b></a>"
            for key, title in VIEWS.items()
        )
        cards = "".join(self._card(r) for r in shown) or "<p class=empty>Nothing here yet.</p>"
        pager = "" if pages == 1 else self._pager(view, page, pages)
        # A reader on page 1 wants the news; one further back wants to be left alone.
        refresh = '<meta http-equiv="refresh" content="30">' if page == 1 else ""
        verb = "would have been posted" if self.live.dry_run else "posted"
        return (
            '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            f"{refresh}<title>AboveRiverdale</title><style>{_STYLE}</style></head><body>"
            f"<header><h1>&#x2708;&#xFE0F; AboveRiverdale</h1>{self._status(now)}"
            f"<p><b>Last 24 hours:</b> {posts} {verb}, {len(day) - posts} skipped.</p></header>"
            f"<nav>{tabs}</nav><main>{cards}</main>{pager}</body></html>"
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
        when = self._local(sighting.closest.observed_at)
        if not _posted(record):
            return (
                f"<article class=skip><p><b>{_e(v['flight'])}</b> <i>skipped</i> &#xB7; {when}</p>"
                f"<p class=facts>{known}<br>{v['dist_mi']} mi away at "
                f"{v['alt_ft_comma']} ft</p></article>"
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
            f"<p class=facts>{known}</p>"
            f"<p>{_outcome(record)} &#xB7; {when}</p></article>"
        )

    def _local(self, moment: datetime) -> str:
        return f"{moment.astimezone(self.post.tz):%a %b %d, %H:%M}"

    @staticmethod
    def _pager(view: str, page: int, pages: int) -> str:
        newer = f'<a href="/?view={view}&page={page - 1}">&#x2190; Newer</a>' if page > 1 else ""
        older = (
            f'<a href="/?view={view}&page={page + 1}">Older &#x2192;</a>' if page < pages else ""
        )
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
                        view if view in VIEWS else "posts",
                        int(number) if number.isascii() and number.isdigit() else 1,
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
nav { display: flex; gap: 8px; margin: 16px 0; }
nav a { padding: 6px 14px; border: 1px solid var(--line); border-radius: 16px;
  text-decoration: none; }
nav a.on { background: #1d6fb8; border-color: #1d6fb8; color: #fff; }
main { display: grid; gap: 16px; align-items: start;
  grid-template-columns: repeat(auto-fill, minmax(min(100%, 360px), 1fr)); }
article { padding: 12px; background: var(--card); border: 1px solid var(--line);
  border-radius: 8px; overflow-wrap: anywhere; }
article img { display: block; width: 100%; height: auto; border-radius: 4px; }
.facts, .skip i, .empty { color: var(--dim); } footer { margin: 20px 0; text-align: center; }
"""

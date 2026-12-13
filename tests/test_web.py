from datetime import UTC, datetime, timedelta
from urllib.error import HTTPError
from urllib.request import urlopen

import pytest
from test_receivers import NOW, heard

from abovetustin.post import Post
from abovetustin.post.jsonl import JsonlLog
from abovetustin.post.template import PostConfig
from abovetustin.render import MapImage
from abovetustin.source.receivers import ReceiverStatus
from abovetustin.tracker import Sighting
from abovetustin.web import PAGE_SIZE, Live, Page, WebConfig, serve


def sighting(flight, minutes_ago=5, **extra):
    at = NOW - timedelta(minutes=minutes_ago)
    a = heard({"hex": "a1b2c3", "flight": flight} | extra, at=at).aircraft[0]
    return Sighting(a, at, at, 3)


@pytest.fixture
def page(tmp_path):
    live = Live(
        "dry run",
        lambda: [
            ReceiverStatus("http://roof/x.json", None, 42),
            ReceiverStatus("http://attic/", "off", 0),
        ],
        polled_at=NOW,
        aircraft=heard({"hex": "a1", "flight": "NEAR1"}).aircraft,
    )
    return Page(tmp_path / "log.jsonl", tmp_path, PostConfig("${flight} passed", tz=UTC), 280, live)


def log(page, flight, skipped_by=None, posts=None, **extra):
    image = None if skipped_by else MapImage(b"jpeg bytes", "image/jpeg", 8, 8)
    post = Post(sighting(flight, **extra), image, skipped_by=skipped_by)
    JsonlLog(page.log_path).post(post, posts or {})
    return post


def test_posts_and_skipped_are_kept_apart(page):
    assert "Nothing here yet" in page.html(now=NOW)
    log(page, "AF1")
    log(page, "UAL1", skipped_by="post.rules[0]")
    posts, skipped = page.html(now=NOW), page.html("skipped", now=NOW)
    assert "AF1 passed" in posts and "UAL1" not in posts
    assert "UAL1" in skipped and "AF1" not in skipped
    assert "1 would have been posted, 1 skipped" in posts
    assert "AF1" in page.html("all", now=NOW) and "UAL1" in page.html("all", now=NOW)


def test_status(page):
    text = page.html(now=NOW)
    assert "DRY RUN" in text and "42 aircraft" in text and "attic: off" in text
    assert "NEAR1" in text and "working" in text
    assert "no data in the last minute" in page.html(now=NOW + timedelta(minutes=5))


def test_where_a_post_went(page):
    log(page, "AF1", posts={"x": "https://x.com/i/1", "threads": False})
    text = page.html(now=NOW)
    assert '<a href="https://x.com/i/1">On x</a>' in text and "threads: FAILED" in text


def test_text_from_the_air_is_escaped(page):
    log(page, "<b>HI")
    text = page.html(now=NOW)
    assert "&lt;b&gt;HI passed" in text
    assert "&amp;#x" not in text


def test_older_sightings_are_on_further_pages(page):
    for n in range(PAGE_SIZE + 1):
        log(page, f"N{n}X")
    assert "N0X passed" not in page.html(now=NOW)
    assert "N0X passed" in page.html(page=2, now=NOW)
    assert "N0X passed" in page.html(page=99, now=NOW)


def test_server(page):
    post = log(page, "AF1")
    (page.image_dir / post.image_name).write_bytes(b"jpeg bytes")
    (page.image_dir.parent / "secret.jpg").write_bytes(b"secret")
    server = serve(WebConfig("127.0.0.1", 0), page)
    base = f"http://127.0.0.1:{server.server_address[1]}"
    try:
        assert b"AF1 passed" in urlopen(f"{base}/?view=nonsense&page=x").read()
        assert urlopen(f"{base}/images/{post.image_name}").read() == b"jpeg bytes"
        for path in (
            "/images/log.jsonl",
            "/images/../secret.jpg",
            "/images/%2e%2e/secret.jpg",
            "/x",
        ):
            with pytest.raises(HTTPError, match="404"):
                urlopen(base + path)
    finally:
        server.shutdown()
        server.server_close()


def test_started_at_is_aware():
    assert Live("", list).started_at <= datetime.now(UTC)

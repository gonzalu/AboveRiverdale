from datetime import UTC, datetime, timedelta
from urllib.error import HTTPError
from urllib.request import urlopen

import pytest
from test_receivers import NOW, heard

from abovetustin.post import Post
from abovetustin.post.jsonl import JsonlLog
from abovetustin.post.template import PostConfig
from abovetustin.render import MapImage
from abovetustin.source.photos import Photo
from abovetustin.source.receivers import ReceiverStatus
from abovetustin.source.specials import Listed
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


def test_search_ignores_dashes_and_capitals_and_keeps_the_tabs_apart(page):
    log(page, "T7CZW", hex="500296", r="T7-CZW")
    log(page, "QTR1", skipped_by="post.rules[0]", r="A7-CGI", hex="06a1ce")
    text = page.html("all", now=NOW, query="t7-czw")
    assert "T7CZW passed" in text and "QTR1" not in text
    assert 'http-equiv="refresh"' not in text
    assert "skipped by post.rules[0]" in page.html("skipped", now=NOW, query="a7cgi")
    assert "T7CZW passed" in page.html("all", now=NOW, query="500296")
    assert "No sightings match" in page.html("all", now=NOW, query="5002")  # not part of one
    assert "No posts match" in page.html(now=NOW, query="QTR1")
    assert "1 under Skipped" in page.html(now=NOW, query="QTR1")


def test_a_typo_gets_a_suggestion(page):
    log(page, "N757TD")
    text = page.html("all", now=NOW, query="N2757TD")
    assert "No sightings match" in text and "q=N757TD" in text


def test_a_search_is_escaped_and_carried_to_the_next_page(page):
    text = page.html(now=NOW, query='"><script>x')
    assert "<script" not in text
    for n in range(PAGE_SIZE + 1):
        log(page, f"N{n}X")
    assert "/?view=posts&amp;q=n+x&amp;page=2" in page.html(now=NOW, query="n x")


def test_the_lists_have_a_tab_of_their_own(page):
    assert "Special aircraft lists" not in page.html(now=NOW)
    listed = [
        Listed("ae0001", "99-0003", "United States Air Force", "C-32A", "us_military", False),
        Listed("a00002", "N1", "NASA, not N2", "Gulfstream", "unusual", True),
        Listed("a00003", "N2", "City <police>", "Bell 429", "police", False),
    ]
    page = Page(page.log_path, page.image_dir, page.post, 280, page.live, listed)
    log(page, "NYPD1", hex="a00003")
    text = page.html("specials", now=NOW, query="N2")
    assert text.index("<b>N2 ") < text.index("<b>N1 ")
    assert "Group police: off" in text and "Group unusual: on" in text
    assert "Seen once" in text and "Not seen yet" in text
    assert "&lt;police&gt;" in text and "NYPD1" not in text
    assert "aircraft database" in page.html("specials", now=NOW, query="990003")
    assert "is not on the lists" in page.html("specials", now=NOW, query="ZZZ")


class FakePhotos:
    def __init__(self):
        self.asked = []

    def lookup(self, address):
        self.asked.append(address)
        return Photo(b"jpeg", "image/jpeg", "https://www.planespotters.net/photo/1", "Jo")


def test_a_card_says_who_is_behind_the_owner(page):
    entry = Listed(
        "aa3410", "N757AF", "DJT Operations", "Boeing 757", "famous", True,
        known_as="Donald Trump", about="His own <757>", year="1991", owner="DJT OPERATIONS I LLC",
    )  # fmt: skip
    photos = FakePhotos()
    page = Page(page.log_path, page.image_dir, page.post, 280, page.live, [entry], photos)
    log(page, "N757AF", skipped_by="post.rules[0]", hex="aa3410", r="N757AF")
    text = page.html("specials", now=NOW, query="trump")
    assert "<h2>Donald Trump</h2><p>His own &lt;757&gt;</p>" in text
    assert "N757AF &#xB7; Boeing 757 &#xB7; 1991" in text
    assert "Owner: DJT OPERATIONS I LLC" in text
    assert "https://www.jetphotos.com/registration/N757AF" in text
    assert "https://www.planespotters.net/hex/AA3410" in text
    assert "/photo/" in text and not photos.asked  # only when the card is looked at
    sightings = page.html("skipped", now=NOW, query="trump")
    assert "Donald Trump: His own &lt;757&gt;" in sightings and "/hex/AA3410" in sightings
    assert page.photo("aa3410")["photographer"] == "Jo"
    assert page.photo("a00001") is None and photos.asked == ["aa3410"]


def test_an_anonymous_sighting_gets_no_photo_links(page):
    log(page, "TISB", skipped_by="x", hex="~2af51c")
    assert "planespotters" not in page.html("skipped", now=NOW)


def test_server(page):
    post = log(page, "AF1")
    (page.image_dir / post.image_name).write_bytes(b"jpeg bytes")
    (page.image_dir.parent / "secret.jpg").write_bytes(b"secret")
    server = serve(WebConfig("127.0.0.1", 0), page)
    base = f"http://127.0.0.1:{server.server_address[1]}"
    try:
        assert b"AF1 passed" in urlopen(f"{base}/?view=nonsense&page=x").read()
        assert b"AF1 passed" in urlopen(f"{base}/?view=all&q=af%2D1").read()
        assert urlopen(f"{base}/images/{post.image_name}").read() == b"jpeg bytes"
        assert urlopen(f"{base}/photo/a1b2c3").read() == b"null"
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

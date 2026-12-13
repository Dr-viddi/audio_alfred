import requests

from audio_alfred.links import LinkItem, LinkKind, parse_message
from audio_alfred.models import Source, Status
from audio_alfred.resolvers import Resolver, page_meta, parse_shazam_page_title

from .conftest import FakeResponse

DEEZER_TRACK = {
    "id": 77,
    "title": "Haus am See",
    "duration": 190,
    "isrc": "DEA620800455",
    "artist": {"name": "Peter Fox"},
    "album": {"title": "Stadtaffe"},
}


def resolve(session, text):
    (item,) = parse_message(text)
    return Resolver(session).resolve(item, Source.TELEGRAM, "1")


def test_deezer_short_link_follows_redirect(fake_session):
    fake_session.routes = {
        "https://link.deezer.com/s/abc": FakeResponse("https://www.deezer.com/de/track/77?host=0"),
        "https://api.deezer.com/track/77": FakeResponse("d", json_data=DEEZER_TRACK),
    }
    t = resolve(fake_session, "https://link.deezer.com/s/abc")
    assert (t.artist, t.title, t.isrc, t.deezer_id, t.status) == ("Peter Fox", "Haus am See", "DEA620800455", "77", None)


def test_deezer_short_link_falls_back_to_share_text(fake_session):
    fake_session.routes = {"https://link.deezer.com/": requests.ConnectionError("offline")}
    t = resolve(fake_session, "Hör dir „Haus am See“ von Peter Fox auf #deezer an https://link.deezer.com/s/abc")
    assert (t.artist, t.title, t.status) == ("Peter Fox", "Haus am See", None)


def test_shazam_page_fallback(fake_session):
    html = '<html><head><meta property="og:title" content="Halo - Beyoncé: Song Lyrics, Music Videos &amp; Concerts"></head></html>'
    fake_session.routes = {"https://www.shazam.com/track/1/halo": FakeResponse("u", text=html)}
    t = resolve(fake_session, "https://www.shazam.com/track/1/halo")
    assert (t.artist, t.title, t.status) == ("Beyoncé", "Halo", None)


def test_shazam_without_info_goes_to_review(fake_session):
    fake_session.routes = {"https://www.shazam.com/": requests.HTTPError("403")}
    t = resolve(fake_session, "https://www.shazam.com/track/1/blinding-lights")
    assert t.status == Status.REVIEW
    assert t.title == "blinding lights"


def test_spotify_page(fake_session):
    html = (
        '<meta property="og:title" content="Blinding Lights">'
        '<meta property="og:description" content="The Weeknd · After Hours · Song · 2020">'
    )
    fake_session.routes = {"https://open.spotify.com/": FakeResponse("u", text=html)}
    t = resolve(fake_session, "https://open.spotify.com/track/0VjIjW4GlUZAMYd2vXMi3b")
    assert (t.artist, t.title) == ("The Weeknd", "Blinding Lights")


def test_youtube_without_oembed_keeps_id(fake_session):
    t = resolve(fake_session, "https://youtu.be/aaaaaaaaaaa")  # keine Route → Fehler
    assert t.youtube_id == "aaaaaaaaaaa" and t.status is None


def test_deezer_api_failure_goes_to_review(fake_session):
    fake_session.routes = {"https://api.deezer.com/": requests.ConnectionError("offline")}
    t = resolve(fake_session, "https://www.deezer.com/track/77")
    assert t.status == Status.REVIEW and "fehlgeschlagen" in t.note


def test_text_without_artist_goes_to_review(fake_session):
    t = resolve(fake_session, "Blinding Lights")
    assert t.status == Status.REVIEW and t.title == "Blinding Lights"


def test_unsupported(fake_session):
    t = Resolver(fake_session).resolve(
        LinkItem(LinkKind.UNSUPPORTED, "x", note="nicht unterstützt"), Source.TELEGRAM, "1"
    )
    assert t.status == Status.REVIEW


def test_page_meta_and_shazam_title():
    meta, title = page_meta("<title>Song by Artist | Shazam</title><meta name='x' content='y'>")
    assert meta == {"x": "y"}
    assert parse_shazam_page_title(title) == ("Artist", "Song")
    assert parse_shazam_page_title("Shazam") == (None, None)

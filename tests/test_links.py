import pytest

from audio_alfred.links import LinkKind, classify_url, find_urls, parse_message, parse_share_text


@pytest.mark.parametrize(
    ("url", "kind", "value"),
    [
        ("https://youtu.be/dQw4w9WgXcQ?si=abc", LinkKind.YOUTUBE, "dQw4w9WgXcQ"),
        ("https://www.youtube.com/watch?v=dQw4w9WgXcQ&list=WL", LinkKind.YOUTUBE, "dQw4w9WgXcQ"),
        ("https://music.youtube.com/watch?v=dQw4w9WgXcQ&feature=share", LinkKind.YOUTUBE, "dQw4w9WgXcQ"),
        ("https://m.youtube.com/shorts/dQw4w9WgXcQ", LinkKind.YOUTUBE, "dQw4w9WgXcQ"),
        ("https://www.deezer.com/de/track/3135556", LinkKind.DEEZER_TRACK, "3135556"),
        ("https://deezer.com/track/3135556?utm_source=x", LinkKind.DEEZER_TRACK, "3135556"),
        ("https://link.deezer.com/s/30abcd", LinkKind.DEEZER_SHORT, "https://link.deezer.com/s/30abcd"),
        ("https://www.youtube.com/playlist?list=PL123", LinkKind.UNSUPPORTED, None),
        ("https://www.deezer.com/de/album/302127", LinkKind.UNSUPPORTED, None),
        ("https://open.spotify.com/intl-de/track/0VjIjW4GlUZAMYd2vXMi3b", LinkKind.SPOTIFY_TRACK, None),
    ],
)
def test_classify_url(url, kind, value):
    item = classify_url(url)
    assert item is not None and item.kind == kind
    if value:
        assert item.value == value


def test_classify_unknown_host():
    assert classify_url("https://example.com/song") is None


def test_shazam_link_slug_title():
    item = classify_url("https://www.shazam.com/track/509464046/blinding-lights")
    assert item.kind == LinkKind.SHAZAM
    assert item.title == "blinding lights"


def test_find_urls_strips_punctuation():
    assert find_urls("Hör mal: https://youtu.be/dQw4w9WgXcQ.") == ["https://youtu.be/dQw4w9WgXcQ"]
    assert find_urls("(siehe https://deezer.com/track/1)") == ["https://deezer.com/track/1"]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("I used Shazam to discover Blinding Lights by The Weeknd. https://www.shazam.com/track/1",
         ("The Weeknd", "Blinding Lights")),
        ("Ich habe mit Shazam „Blinding Lights“ von The Weeknd entdeckt. https://shz.am/t1",
         ("The Weeknd", "Blinding Lights")),
        ("Ich habe Haus am See von Peter Fox mit Shazam entdeckt. https://shz.am/t1", ("Peter Fox", "Haus am See")),
        ("Hör dir „Haus am See“ von Peter Fox auf #deezer an https://link.deezer.com/s/1",
         ("Peter Fox", "Haus am See")),
        ("Listen to Get Lucky by Daft Punk on Deezer https://dzr.page.link/x", ("Daft Punk", "Get Lucky")),
        ("Ich habe Bolero von Herbert von Karajan mit Shazam entdeckt.", ("Herbert von Karajan", "Bolero")),
        ("https://youtu.be/dQw4w9WgXcQ", None),
    ],
)
def test_parse_share_text(text, expected):
    assert parse_share_text(text) == expected


def test_parse_message_share_text_fills_shazam_item():
    items = parse_message("I used Shazam to discover Halo by Beyoncé. https://www.shazam.com/track/42/halo")
    assert len(items) == 1
    assert items[0].kind == LinkKind.SHAZAM
    assert (items[0].artist, items[0].title) == ("Beyoncé", "Halo")


def test_parse_message_dedupes_preview_url():
    items = parse_message("https://youtu.be/dQw4w9WgXcQ", ["https://www.youtube.com/watch?v=dQw4w9WgXcQ"])
    assert [i.value for i in items] == ["dQw4w9WgXcQ"]


def test_parse_message_hidden_link():
    items = parse_message("Hör dir das an", ["https://www.deezer.com/track/99"])
    assert items[0].kind == LinkKind.DEEZER_TRACK and items[0].value == "99"


def test_parse_message_multiple_links():
    items = parse_message("https://youtu.be/dQw4w9WgXcQ und https://deezer.com/track/5")
    assert [i.kind for i in items] == [LinkKind.YOUTUBE, LinkKind.DEEZER_TRACK]


def test_parse_message_plain_text():
    items = parse_message("Daft Punk - Around the World")
    assert items[0].kind == LinkKind.TEXT
    assert (items[0].artist, items[0].title) == ("Daft Punk", "Around the World")


def test_parse_message_long_text_unsupported():
    items = parse_message("Zeile eins\nZeile zwei\nZeile drei\nZeile vier")
    assert items[0].kind == LinkKind.UNSUPPORTED


def test_parse_message_unknown_link_only():
    items = parse_message("https://example.com/foo")
    assert items[0].kind == LinkKind.UNSUPPORTED


def test_parse_message_empty():
    assert parse_message("") == []

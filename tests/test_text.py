import pytest

from audio_alfred.text import clean_channel, dedup_key, parse_video_title, strip_noise


@pytest.mark.parametrize(
    ("title", "channel", "expected"),
    [
        ("The Weeknd - Blinding Lights (Official Video)", "TheWeekndVEVO", ("The Weeknd", "Blinding Lights")),
        ("Blinding Lights", "The Weeknd - Topic", ("The Weeknd", "Blinding Lights")),
        ("Queen – Bohemian Rhapsody [Official Video Remastered]", "Queen", ("Queen", "Bohemian Rhapsody")),
        ("Avicii - Levels (Skrillex Remix) [HD]", "x", ("Avicii", "Levels (Skrillex Remix)")),
        ("Song Name | Official Music Video", "Artist Official", ("Artist", "Song Name")),
        ("Peter Fox - Haus am See (offizielles Video)", "Peter Fox", ("Peter Fox", "Haus am See")),
        ("Nirvana - Smells Like Teen Spirit (Live)", "Nirvana", ("Nirvana", "Smells Like Teen Spirit (Live)")),
        ("Artist - Song (Lyrics)", None, ("Artist", "Song")),
        ("Nur ein Titel", None, (None, "Nur ein Titel")),
    ],
)
def test_parse_video_title(title, channel, expected):
    assert parse_video_title(title, channel) == expected


def test_strip_noise_keeps_versions():
    assert strip_noise("Song (Acoustic) [4K]") == "Song (Acoustic)"
    assert strip_noise("Song (Official Lyric Video)") == "Song"


def test_clean_channel():
    assert clean_channel("Daft Punk - Topic") == "Daft Punk"
    assert clean_channel("TaylorSwiftVEVO") == "TaylorSwift"
    assert clean_channel(None) is None


def test_dedup_key_ignores_feat_and_remaster():
    a = dedup_key("Daft Punk", "Get Lucky (feat. Pharrell Williams & Nile Rodgers)")
    b = dedup_key("Daft Punk, Pharrell Williams", "Get Lucky ft. Pharrell Williams")
    assert a == b == "daft punk|get lucky"
    assert dedup_key("Queen", "Bohemian Rhapsody - Remastered 2011") == dedup_key("Queen", "Bohemian Rhapsody")


def test_dedup_key_keeps_remix_apart():
    assert dedup_key("Avicii", "Levels") != dedup_key("Avicii", "Levels (Skrillex Remix)")


def test_dedup_key_folds_accents_and_case():
    assert dedup_key("Beyoncé", "Halo") == dedup_key("BEYONCE", "halo")
    assert dedup_key(None, "x") is None

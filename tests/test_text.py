import pytest

from audio_alfred.text import clean_channel, dedup_key, parse_video_title, strip_noise, version_words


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
        # echte Titel aus „Später ansehen“
        ("Mehro - \"Balloons\"", "mehro", ("Mehro", "Balloons")),
        ("SYML - \"Where's My Love\" [Live from the Maxton Hall Premiere]", "SYML",
         ("SYML", "Where's My Love [Live from the Maxton Hall Premiere]")),
        ("LORD OF THE LOST - Meine Königin | Napalm Records", "x", ("LORD OF THE LOST", "Meine Königin")),
        ("LORD OF THE LOST - Meine Königin (Official Video) | Napalm Records", "x",
         ("LORD OF THE LOST", "Meine Königin")),
        ("Provinz - „Walzer“ (Timo Görnhardt) | TVOG 2026", "x", ("Provinz", "Walzer (Timo Görnhardt) | TVOG 2026")),
        ("The Emptiness Machine (Live Acoustic Cover) - Linkin Park", "x",
         ("Linkin Park", "The Emptiness Machine (Live Acoustic Cover)")),
        ("TIEFUNDTON & ALPHABEAT - ICH WEISS NICHT (LIVE TECHNO REMIX) @airbeat1festival", "x",
         ("TIEFUNDTON & ALPHABEAT", "ICH WEISS NICHT (LIVE TECHNO REMIX)")),
        ("MADONNA - FROZEN (Metal Version) – Nicoletta Rosellini feat. @IreneShapes", "x",
         ("MADONNA", "FROZEN (Metal Version) – Nicoletta Rosellini feat. @IreneShapes")),
        ("Electric Callboy - CRAWLING by LINKIN PARK (Acoustic Cover)", "x",
         ("Electric Callboy", "CRAWLING by LINKIN PARK (Acoustic Cover)")),
        ("Natalia Sarsgård - While your lips are still red (Nightwish | NFM 2025 | Live at Kitee Sali)", "x",
         ("Natalia Sarsgård", "While your lips are still red (Nightwish | NFM 2025 | Live at Kitee Sali)")),
        ("Passenger | It Was Gonna Be You (Official Video)", "Passenger", ("Passenger", "It Was Gonna Be You")),
        ("Session | Berlin", "Passenger", ("Passenger", "Session | Berlin")),
        ("In Extremo - Feine Seele (feat. Doro)", "x", ("In Extremo", "Feine Seele (feat. Doro)")),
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


@pytest.mark.parametrize(("title", "expected"), [
    ("In Your Arms (Duett Version)", {"duett", "version"}),
    ("Dein Hurra (Akustikversion)", {"akustik"}),
    ("Shake It Off (Taylor's Version)", {"taylor's", "version"}),
    ("Levels (Radio Edit)", {"edit"}),
    ("Can We Start Again (Original Mix)", {"mix"}),
    ("The Version of Me", {"version"}),
    ("Leiser", set()),
])
def test_version_words(title, expected):
    assert version_words(title) == expected

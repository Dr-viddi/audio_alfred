import pytest

from audio_alfred.naming import MAX_STEM, file_stem


@pytest.mark.parametrize(
    ("artist", "title", "expected"),
    [
        ("Queen", "Bohemian Rhapsody", "Queen - Bohemian Rhapsody"),
        ("AC/DC", "Back in Black", "AC-DC - Back in Black"),
        ("Ghost", "Year Zero: Live", "Ghost - Year Zero - Live"),
        ("P!nk", "So What?", "P!nk - So What"),
        ("Artist", 'The "Best" <Song>', "Artist - The 'Best' Song"),
        ("Artist", "Warte...", "Artist - Warte"),
        ("Die Ärzte", "Schrei nach Liebe", "Die Ärzte - Schrei nach Liebe"),
        (None, "CON", "_CON"),
        (None, "Nur Titel", "Nur Titel"),
        ("Artist", None, "abc"),
        (None, "???", "abc"),
    ],
)
def test_file_stem(artist, title, expected):
    assert file_stem(artist, title, "abc") == expected


def test_file_stem_length():
    assert len(file_stem("A" * 200, "B" * 200, "abc")) <= MAX_STEM

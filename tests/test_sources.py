from datetime import UTC, datetime

import pytest

from audio_alfred.config import YouTubeConfig
from audio_alfred.models import Source, Status
from audio_alfred.resolvers import Resolver
from audio_alfred.sources import deezer, shazam, youtube
from audio_alfred.sources.telegram import RawMessage, tracks_from_messages

from .conftest import FakeResponse

# --- YouTube ------------------------------------------------------------------


def test_youtube_entries():
    entries = [
        {"id": "aaaaaaaaaaa", "title": "Queen - Bohemian Rhapsody (Official Video)", "channel": "Queen Official",
         "duration": 359.0},
        {"id": "bbbbbbbbbbb", "title": "Blinding Lights", "channel": "The Weeknd - Topic"},
        {"id": "ccccccccccc", "title": "[Private video]"},
        None,
    ]
    tracks = youtube.tracks_from_entries(entries)
    assert [(t.artist, t.title, t.youtube_id) for t in tracks[:2]] == [
        ("Queen", "Bohemian Rhapsody", "aaaaaaaaaaa"),
        ("The Weeknd", "Blinding Lights", "bbbbbbbbbbb"),
    ]
    assert tracks[0].duration == 359
    assert tracks[2].status == Status.SKIPPED
    # Auch ein unlesbarer Eintrag taucht auf, statt still zu verschwinden.
    assert (tracks[3].status, tracks[3].note) == (Status.SKIPPED, "YouTube nennt kein Video dazu")
    assert len(tracks) == len(entries)


def test_youtube_auth_options():
    assert youtube.ydl_auth_options(YouTubeConfig()) == {"cookiesfrombrowser": ("firefox", None, None, None)}
    from pathlib import Path

    cfg = YouTubeConfig(cookies_file=Path("c.txt"))
    assert youtube.ydl_auth_options(cfg) == {"cookiefile": "c.txt"}


# --- Deezer -------------------------------------------------------------------

DEEZER_ITEM = {
    "id": 3135556,
    "title": "Harder, Better, Faster, Stronger",
    "duration": 224,
    "time_add": 1700000000,
    "artist": {"name": "Daft Punk"},
    "album": {"title": "Discovery", "cover_xl": "https://cdn/cover.jpg"},
    "type": "track",
}


def test_deezer_favorites_paginates(fake_session):
    item2 = {**DEEZER_ITEM, "id": 2, "title": "One More Time"}
    fake_session.routes = {
        "https://api.deezer.com/user/42/tracks?index=1": FakeResponse("p2", json_data={"data": [item2]}),
        "https://api.deezer.com/user/42/tracks": FakeResponse(
            "p1", json_data={"data": [DEEZER_ITEM], "next": "https://api.deezer.com/user/42/tracks?index=1"}
        ),
    }
    tracks = list(deezer.fetch_favorites(fake_session, "42"))
    assert [t.title for t in tracks] == ["Harder, Better, Faster, Stronger", "One More Time"]
    t = tracks[0]
    assert (t.source, t.source_id, t.deezer_id, t.artist, t.album) == (
        Source.DEEZER, "3135556", "3135556", "Daft Punk", "Discovery"
    )
    assert t.added_at == datetime.fromtimestamp(1700000000, UTC)
    assert t.cover_url == "https://cdn/cover.jpg"


def test_deezer_error_is_raised(fake_session):
    fake_session.routes = {
        "https://api.deezer.com/": FakeResponse(
            "x", json_data={"error": {"type": "OAuthException", "message": "invalid", "code": 300}}
        )
    }
    with pytest.raises(deezer.DeezerError, match="OAuthException"):
        list(deezer.fetch_favorites(fake_session, "42"))


def test_deezer_needs_user_id(fake_session):
    with pytest.raises(deezer.DeezerError):
        list(deezer.fetch_favorites(fake_session, ""))


# --- Shazam-CSV ---------------------------------------------------------------


def test_shazam_old_myshazam_format():
    text = (
        "Shazam Library\n"
        "Index,TagTime,Title,Artist,URL,TrackKey\n"
        "1,2024-05-01,Blinding Lights,The Weeknd,https://www.shazam.com/track/509464046,509464046\n"
        "2,2024-05-02,Haus am See,Peter Fox,https://www.shazam.com/track/1,1\n"
    )
    tracks = shazam.parse_csv(text)
    assert [(t.artist, t.title) for t in tracks] == [("The Weeknd", "Blinding Lights"), ("Peter Fox", "Haus am See")]
    assert tracks[0].source_id == "key:509464046|2024-05-01"
    assert tracks[0].added_at == datetime(2024, 5, 1, tzinfo=UTC)


@pytest.mark.parametrize("sep", [",", ";"])
def test_shazam_other_columns_without_key(sep):
    text = f"date{sep}title{sep}artist\n1714550400000{sep}Halo{sep}Beyoncé\n"
    (t,) = shazam.parse_csv(text)
    assert (t.artist, t.title) == ("Beyoncé", "Halo")
    assert t.source_id.startswith("row:")
    assert t.added_at == datetime(2024, 5, 1, 8, 0, tzinfo=UTC)


def test_real_shazam_export_format():
    """Aufbau der echten SyncedSongs.csv, Inhalt erfunden."""
    header = '"artist","title","status","date","longitude","latitude"\n'
    rows = [("Band", "Lied (Live)", "2026-12-21T08:29:23.391Z", "N/A"),
            ("Band", "Lied (with Gast) [Live]", "2020-01-01T10:00:00.000Z", "0.0"),
            ("BAND", "lied (live)", "2017-06-28T09:01:51.524Z", "0.0")]
    text = header + "".join(f'"{a}","{t}","N/A","{d}","{p}","{p}"\n' for a, t, d, p in rows)
    first, second = shazam.group_songs(shazam.parse_csv(text))
    assert (first.track.artist, first.track.title, first.count) == ("Band", "Lied (Live)", 2)
    assert first.track.added_at == datetime(2026, 12, 21, 8, 29, 23, 391000, tzinfo=UTC)
    # Vielleicht eine andere Aufnahme: nicht schon beim Import zusammenlegen
    assert (second.track.title, second.count) == ("Lied (with Gast) [Live]", 1)
    assert first.track.source_id != second.track.source_id


def test_unreadable_entries_are_kept_visible(fake_session):
    good, bad = shazam.parse_csv("title,artist\nHalo,Beyoncé\n,Nur Künstler\n,\n")
    assert (good.title, bad.status, bad.raw) == ("Halo", Status.SKIPPED, "Nur Künstler")
    fake_session.routes = {"https://api.deezer.com/user/42/tracks": FakeResponse(
        "p", json_data={"data": [DEEZER_ITEM, {"id": 5, "type": "episode", "title": "Podcast"}]})}
    song, episode = deezer.fetch_favorites(fake_session, "42")
    assert (episode.title, episode.status) == ("Podcast", Status.SKIPPED)


def test_shazam_no_header():
    with pytest.raises(shazam.ShazamError):
        shazam.parse_csv("a,b\n1,2\n")


def test_shazam_import_dir(tmp_path):
    (tmp_path / "SyncedShazams.csv").write_text("title,artist\nHalo,Beyoncé\n", encoding="utf-8")
    (tmp_path / "kaputt.csv").write_text("x,y\n1,2\n", encoding="utf-8")
    tracks, errors = shazam.import_dir(tmp_path)
    assert [t.title for t in tracks] == ["Halo"]
    assert len(errors) == 1 and "kaputt.csv" in errors[0]
    assert shazam.import_dir(tmp_path / "fehlt") == ([], [])


def test_shazam_cp1252_file(tmp_path):
    (tmp_path / "s.csv").write_bytes("title,artist\nCafé,Künstler\n".encode("cp1252"))
    tracks, _ = shazam.import_dir(tmp_path)
    assert (tracks[0].artist, tracks[0].title) == ("Künstler", "Café")


# --- Telegram -----------------------------------------------------------------


def test_telegram_messages_to_tracks(fake_session):
    fake_session.routes = {
        "https://www.youtube.com/oembed": FakeResponse(
            "o", json_data={"title": "Queen - Bohemian Rhapsody (Official Video)", "author_name": "Queen Official"}
        ),
        "https://api.deezer.com/track/3135556": FakeResponse("d", json_data=DEEZER_ITEM),
    }
    date = datetime(2026, 12, 1, tzinfo=UTC)
    msgs = [
        RawMessage(10, date, "https://youtu.be/aaaaaaaaaaa", []),
        RawMessage(11, date, "I used Shazam to discover Halo by Beyoncé. https://www.shazam.com/track/1/halo", []),
        RawMessage(12, date, "https://www.deezer.com/de/track/3135556 https://youtu.be/bbbbbbbbbbb", []),
        RawMessage(13, date, "", []),
    ]
    tracks = tracks_from_messages(msgs, Resolver(fake_session))
    assert [(t.source_id, t.artist, t.title) for t in tracks] == [
        ("10", "Queen", "Bohemian Rhapsody"),
        ("11", "Beyoncé", "Halo"),
        ("12", "Daft Punk", "Harder, Better, Faster, Stronger"),
        ("12-1", "Queen", "Bohemian Rhapsody"),
        ("13", None, None),
    ]
    assert tracks[4].status == Status.SKIPPED and "kein Link" in tracks[4].note
    assert tracks[0].youtube_id == "aaaaaaaaaaa"
    assert tracks[2].deezer_id == "3135556"
    assert all(t.source == Source.TELEGRAM and t.added_at == date for t in tracks)

"""Ersatz für nicht mehr verfügbare Videos, vom Fehlschlag bis zur fertigen Datei."""

import pytest

from audio_alfred.cli import ConsoleListener
from audio_alfred.db import Database
from audio_alfred.downloader import FetchError
from audio_alfred.models import Source, Status, Track
from audio_alfred.pipeline import load_songs

from .test_downloader import ID_A, ID_B, ID_C, cfg, db, media, needs_ffmpeg, temp, youtube  # noqa: F401
from .test_matcher import song

GONE = FetchError("Video unavailable. This video is not available")


@pytest.fixture
def load(cfg, db):  # noqa: F811
    def run(hits, **options):
        queries = []

        def search(query, kind):
            queries.append(query)
            return hits if kind == "songs" else []

        listener = ConsoleListener(cfg.music_dir)
        load_songs(cfg, db, lambda: search, lambda _q: [], listener, sleep=lambda _s: None, **options)
        return queries

    return run


def add(db, video_id, artist, title):  # noqa: F811
    db.add_track(Track(Source.YOUTUBE, video_id, artist=artist, title=title, youtube_id=video_id, duration=200))


@needs_ffmpeg
def test_replacement_is_loaded_in_the_same_run(cfg, db, youtube, load):  # noqa: F811
    add(db, ID_A, "Mark Ambor", "I Hope It All Works Out")
    youtube[ID_A] = GONE
    youtube[ID_B] = {"title": "I Hope It All Works Out", "channel": "Mark Ambor - Topic", "track": "I Hope It",
                     "artists": ["Mark Ambor"], "album": "Rockwood", "duration": 201}
    hits = [song(ID_A, "Mark Ambor", "I Hope It All Works Out", 200),  # das kaputte Video selbst
            song(ID_B, "Mark Ambor", "I Hope It All Works Out", 201)]
    assert load(hits) == ["Mark Ambor I Hope It All Works Out"]
    (row,) = db.tracks()
    assert (row.status, row.youtube_id, row.album) == (Status.DOWNLOADED, ID_B, "Rockwood")
    assert [p.name for p in cfg.music_dir.iterdir()] == ["Mark Ambor - I Hope It All Works Out.opus"]
    # Die Quelle nennt weiter das alte Video: Es bleibt bekannt und wird nicht neu geladen.
    add(db, ID_A, "Mark Ambor", "I Hope It All Works Out")
    assert load(hits) == [] and len(db.tracks()) == 1


@needs_ffmpeg
def test_uncertain_replacement_needs_a_decision(db, youtube, load):  # noqa: F811
    add(db, ID_A, "Stanfour", "In Your Arms (Duett Version)")
    youtube[ID_A] = GONE
    load([song(ID_B, "Stanfour", "In Your Arms", 200)])
    (row,) = db.tracks()
    assert (row.status, row.note) == (Status.REVIEW, "Dein Video ist nicht mehr verfügbar")
    assert [c.youtube_id for c in db.candidates(row.id)] == [ID_B]


@needs_ffmpeg
def test_gone_replacement_is_never_tried_twice(db, youtube, load):  # noqa: F811
    add(db, ID_A, "A", "Lied")
    youtube[ID_A] = youtube[ID_B] = GONE
    hits = [song(ID_A, "A", "Lied", 200), song(ID_B, "A", "Lied", 200)]
    load(hits)
    assert db.tracks()[0].status == Status.FAILED and db.dead_video_ids() == {ID_A, ID_B}
    load(hits)
    assert db.tracks()[0].status == Status.REVIEW  # nichts mehr übrig
    assert [c[0] for c in youtube["calls"]] == [ID_A, ID_B]


@needs_ffmpeg
def test_duplicate_is_used_before_searching(db, youtube, load):  # noqa: F811
    add(db, ID_A, "A", "Lied")
    add(db, ID_B, "A", "Lied")
    youtube[ID_A], youtube[ID_B] = GONE, {"title": "A - Lied"}
    assert load([]) == []
    assert [r.status for r in db.tracks()] == [Status.DUPLICATE, Status.DOWNLOADED]


@needs_ffmpeg
def test_limit_counts_songs_not_searches(db, youtube, load):  # noqa: F811
    for video_id, title in ((ID_A, "Eins"), (ID_B, "Zwei"), (ID_C, "Drei")):
        add(db, video_id, "A", title)
        youtube[video_id] = GONE if video_id == ID_A else {"title": f"A - {title}"}
    load([], limit=1)
    assert [r.status for r in db.tracks()] == [Status.REVIEW, Status.NEW, Status.NEW]


def test_failures_from_older_versions_are_picked_up(tmp_path):
    """Datenbank, wie sie auf dem PC liegt: fehlgeschlagen, aber noch ohne Tabelle dead_videos."""
    path = tmp_path / "alt.db"
    old = Database(path)
    add(old, ID_A, "Stanfour", "Take Me Or Leave Me")
    add(old, ID_B, "A", "Serverfehler")
    old.mark_failed(1, "Video unavailable. This video is not available")
    old.mark_failed(2, "HTTP Error 500")
    old.conn.execute("DROP TABLE dead_videos")
    old.close()
    db = Database(path)  # noqa: F811
    assert [r.title for r in db.pending_replacements()] == ["Take Me Or Leave Me"]
    assert [r.title for r in db.pending_downloads(3)] == ["Serverfehler"]
    db.close()

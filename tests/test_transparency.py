"""Kein Eintrag verschwindet: Verlauf, Duplikate, fehlende Dateien, Sicherung."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from audio_alfred.backup import KEEP, backup_database
from audio_alfred.db import Candidate, Database
from audio_alfred.files import check_files
from audio_alfred.models import Source, Status, Track

from .test_downloader import ID_A, ID_B, cfg, media, needs_ffmpeg, run, temp, youtube  # noqa: F401
from .test_web import client, config_path, session  # noqa: F401


@pytest.fixture
def db(tmp_path):
    db = Database(tmp_path / "data" / "alfred.db")
    yield db
    db.close()


def add(db, video_id, artist="LEA", title="Leiser", source=Source.YOUTUBE, **kw):
    raw = f"{artist} - {title} (Video) | https://www.youtube.com/watch?v={video_id}"
    db.add_track(Track(source, video_id, artist=artist, title=title, youtube_id=video_id, raw=raw, **kw))
    return db.tracks()[-1].id


def texts(db, track_id):
    return [text for _, text in db.history(track_id)]


def test_whole_life_of_a_song_is_recorded(db):
    song = add(db, ID_A)
    db.mark_failed(song, "Video unavailable")
    db.mark_failed(song, "Video unavailable")  # derselbe Fehler noch einmal: eine Zeile reicht
    db.give_up_video(song)
    db.set_review(song, "Treffer unsicher", [Candidate(ID_B, "LEA", "Leiser")])
    db.set_match(song, ID_B, 1.0, by_user=True)
    db.mark_downloaded(song, Path("Musik/LEA - Leiser.opus"))
    db.rename(song, Path("Musik/Lea - Leiser.opus"), "Lea", "Leiser")
    assert texts(db, song) == [
        "Von YouTube „Später ansehen“ übernommen: LEA - Leiser (Video)",
        "Fehlgeschlagen: Video unavailable",
        f"Video aufgegeben: youtu.be/{ID_A}",
        "Auf der Prüfliste: Treffer unsicher",
        f"Von dir ausgewählt: youtu.be/{ID_B}",
        f"Geladen von youtu.be/{ID_B} als „LEA - Leiser.opus“",
        "Umbenannt von „LEA - Leiser“ in „Lea - Leiser“",
    ]


@pytest.mark.parametrize(("track", "reason"), [
    (Track(Source.TELEGRAM, "1", youtube_id=ID_A), "dasselbe Video"),
    (Track(Source.TELEGRAM, "1", artist="x", title="y", deezer_id="77"), "derselbe Song bei Deezer"),
    (Track(Source.DEEZER, "1", artist="Lea", title="LEISER"), "gleicher Künstler und Titel"),
    (Track(Source.DEEZER, "1", artist="Leiser", title="LEA"), "gleicher Künstler und Titel, nur vertauscht"),
])
def test_duplicates_say_why(db, track, reason):
    add(db, ID_A, deezer_id="77")
    db.add_track(track)
    duplicate = db.tracks(status=Status.DUPLICATE)[0]
    assert duplicate.note == reason
    assert texts(db, duplicate.id)[-1] == f"Duplikat von „LEA - Leiser“: {reason}"


@needs_ffmpeg
def test_wrongly_sorted_out_song_can_be_loaded(client, db, cfg, youtube):  # noqa: F811
    first = add(db, ID_A)
    second = add(db, ID_B)
    detail = client.get(f"/api/entries/{second}").json()
    assert (detail["entry"]["state"], detail["can_load"]) == ("duplicate", True)
    assert detail["duplicate_of"]["id"] == first
    assert [d["id"] for d in client.get(f"/api/entries/{first}").json()["duplicates"]] == [second]

    assert client.post(f"/api/entries/{second}/load").status_code == 204
    for video_id in (ID_A, ID_B):
        youtube[video_id] = {"title": "LEA - Leiser"}
    run(cfg, db)
    # Beide sind da, obwohl sie gleich heißen, und werden nicht wieder zusammengelegt.
    assert [r.status for r in db.tracks()] == [Status.DOWNLOADED, Status.DOWNLOADED]
    assert len(list(cfg.music_dir.iterdir())) == 2
    assert client.post(f"/api/entries/{second}/load").status_code == 400


def test_same_video_cannot_be_loaded_twice(client, db):  # noqa: F811
    add(db, ID_A)
    db.add_track(Track(Source.TELEGRAM, "5", youtube_id=ID_A))
    detail = client.get("/api/entries/2").json()
    assert detail["can_load"] is False
    assert client.post("/api/entries/2/load").status_code == 400


def test_every_entry_is_listed_exactly_once(client, db):  # noqa: F811
    ids = [f"{i:011d}" for i in range(6)]
    for i, video_id in enumerate(ids):
        add(db, video_id, title=f"Lied {i}x{i}")
    db.mark_downloaded(1, Path("a.opus"))
    db.mark_failed(2, "Video unavailable")
    db.set_review(3, "Treffer unsicher", [])
    db.mark_skipped(4, "von dir aussortiert")
    db.mark_duplicate(5, 1)
    db.mark_downloaded(6, Path("weg.opus"))
    db.set_file_missing(6, "weg.opus")
    entries = client.get("/api/entries").json()
    assert {e["id"]: e["state"] for e in entries} == {
        1: "downloaded", 2: "failed", 3: "review", 4: "skipped", 5: "duplicate", 6: "missing"}
    assert client.get("/api/sync").json()["missing"] == 1
    assert client.get("/api/entries/99").status_code == 404


# --- Fehlende Dateien ----------------------------------------------------------


@needs_ffmpeg
def test_missing_and_moved_files(client, db, tmp_path, media):  # noqa: F811
    import shutil

    from audio_alfred.tagger import SongInfo, write_tags

    music = tmp_path / "Musik"
    music.mkdir()
    paths = []
    for video_id, title in ((ID_A, "Bleibt"), (ID_B, "Umbenannt"), ("ccccccccccc", "Gelöscht")):
        path = music / f"LEA - {title}.opus"
        shutil.copy(media / "song.opus", path)
        write_tags(path, SongInfo("LEA", title), f"https://www.youtube.com/watch?v={video_id}")
        db.mark_downloaded(add(db, video_id, title=title), path)
        paths.append(path)
    assert check_files(db, music) == 0

    paths[1].rename(music / "von mir umbenannt.opus")
    paths[2].unlink()
    assert check_files(db, music) == 1
    assert check_files(db, music) == 1  # zweite Prüfung: keine zweite Meldung
    assert db.track(2).file_path.endswith("von mir umbenannt.opus")
    assert texts(db, 2)[-1] == "Datei wiedergefunden: „von mir umbenannt.opus“"
    assert texts(db, 3).count("Datei nicht mehr gefunden: „LEA - Gelöscht.opus“") == 1

    assert client.post("/api/entries/1/dismiss").status_code == 400
    assert client.post("/api/entries/3/dismiss").status_code == 204
    assert (db.track(3).status, db.track(3).note) == (Status.SKIPPED, "Datei von dir gelöscht")
    assert db.count_missing_files() == 0
    assert client.post("/api/entries/3/load").status_code == 204
    assert (db.track(3).status, db.track(3).file_path) == (Status.NEW, None)


def test_unplugged_drive_is_not_a_missing_song(db, tmp_path):
    db.mark_downloaded(add(db, ID_A), tmp_path / "gibt es nicht" / "x.opus")
    assert check_files(db, tmp_path / "gibt es nicht") == 0
    assert db.track(1).file_missing == 0


# --- Sicherung -----------------------------------------------------------------


def test_backups_keep_the_last_ten_changes(db, tmp_path):
    start = datetime(2026, 12, 26, 12, 0)
    assert backup_database(db, tmp_path) is None  # nichts zu sichern
    song = add(db, ID_A)
    first = backup_database(db, tmp_path, start)
    assert backup_database(db, tmp_path, start + timedelta(minutes=1)) is None  # nichts geändert
    for i in range(KEEP + 2):
        db.mark_failed(song, f"Fehler {i}")
        assert backup_database(db, tmp_path, start + timedelta(hours=i + 1))
    files = sorted((tmp_path / "backups").iterdir())
    assert len(files) == KEEP and first not in files
    copy = sqlite3.connect(files[-1])
    assert copy.execute("SELECT note FROM tracks").fetchone() == (f"Fehler {KEEP + 1}",)
    copy.close()


# --- Datenbank von vorher --------------------------------------------------------


def test_history_is_reconstructed_for_older_databases(tmp_path):
    path = tmp_path / "alt.db"
    old = Database(path)
    loaded = add(old, ID_A)
    old.conn.execute("UPDATE tracks SET youtube_id = ? WHERE id = ?", (ID_B, loaded))
    old.mark_downloaded(loaded, Path("LEA - Leiser.opus"))
    old.add_track(Track(Source.DEEZER, "9", artist="Leiser", title="LEA"))
    old.conn.execute("UPDATE tracks SET note = NULL WHERE id = 2")
    old.conn.execute("DROP TABLE events")
    old.close()

    db = Database(path)
    assert texts(db, 1) == [
        "Von YouTube „Später ansehen“ übernommen: LEA - Leiser (Video)",
        f"Video nicht mehr verfügbar, ersetzt durch youtu.be/{ID_B}",
        f"Geladen von youtu.be/{ID_B} als „LEA - Leiser.opus“",
    ]
    assert db.track(2).note == "gleicher Künstler und Titel, nur vertauscht"
    before = db.last_event_id()
    db.close()
    db = Database(path)  # nur einmal nachtragen
    assert db.last_event_id() == before
    db.close()

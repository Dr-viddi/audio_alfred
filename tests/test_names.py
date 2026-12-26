from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import mutagen
import pytest
import requests

from audio_alfred import library
from audio_alfred.catalog import CatalogHit
from audio_alfred.db import AddResult, Database
from audio_alfred.library import RenameError, rename_song
from audio_alfred.models import Source, Status, Track
from audio_alfred.names import Suggestion, check_names, find_swapped
from audio_alfred.tagger import SongInfo, read_cover, read_video_id, write_tags
from audio_alfred.text import fold, parse_video_title

needs_ffmpeg = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg fehlt")

CATALOG = [
    ("Udo Jürgens", "Griechischer Wein"), ("Yiruma", "Kiss the Rain"), ("Keane", "Somewhere Only We Know"),
    ("t.A.T.u.", "All The Things She Said"), ("Amy Macdonald", "This Is the Life"), ("Robert Miles", "Children"),
    ("Flo Rida", "Whistle (feat. Sia)"), ("Astrid S", "It's Ok If You Forget Me"), ("Josh.", "Cordula Grün"),
    ("3 Doors Down", "Here Without You"), ("LEA", "Leiser"), ("Dido", "White Flag"), ("BANNERS", "Serenade"),
    ("Coldplay", "The Scientist"), ("Passenger", "Let Her Go"), ("Wolfgang Petry", "Wahnsinn"),
    ("Phil Collins", "In The Air Tonight"), ("Angst", "Der Hut"), ("Juli", "Perfekte Welle"), ("Juli", "Leiser Regen"),
]


def catalog_lookup(query: str):
    if query.startswith('track:"'):
        wanted = fold(query[7:-1])
        return [CatalogHit(a, t) for a, t in CATALOG if wanted in fold(t)]
    return [CatalogHit(a, t) for a, t in CATALOG if all(w in f"{fold(a)} {fold(t)}".split() for w in fold(query).split())]


def suggestion(video_title: str, known=()):
    artist, title = parse_video_title(video_title, "Irgendein Kanal")
    return find_swapped(artist, title, catalog_lookup, {fold(k): 2 for k in known})


@pytest.mark.parametrize(("video_title", "artist", "title"), [
    ("Kiss the Rain - Yiruma", "Yiruma", "Kiss the Rain"),
    ("Griechischer Wein - Udo Jürgens Laura & Mark (Cover)", "Laura & Mark", "Griechischer Wein (Udo Jürgens Cover)"),
    ("Somewhere Only We Know - Keane (cover) | Reneé Dominique", "Reneé Dominique",
     "Somewhere Only We Know (Keane Cover)"),
    ("All The Things She Said - t.A.T.u. (Rock Cover by Our Last Night)", "Our Last Night",
     "All The Things She Said (t.A.T.u. Cover)"),
    ("This Is The Life - Amy Macdonald (Cover by Jack & Daisy)", "Jack & Daisy", "This Is The Life (Amy Macdonald Cover)"),
    ("Children - Robert Miles | Handpan Cover", "Robert Miles", "Children (Handpan Cover)"),
    ("Whistle - Flo Rida (Cover)", "Flo Rida", "Whistle (Cover)"),
    ("It's Ok If You Forget Me - Astrid S [Lyrics]", "Astrid S", "It's Ok If You Forget Me"),
    ("Here Without You - DREW JACOBS (@3doorsdown HARD ROCK Cover)", "DREW JACOBS",
     "Here Without You (@3doorsdown HARD ROCK Cover)"),
])
def test_swapped_names_are_found(video_title, artist, title):
    assert suggestion(video_title) == Suggestion(artist, title)


@pytest.mark.parametrize("video_title", [
    "LEA - Leiser",
    "BANNERS - White Flag (Dido Cover)",
    "Sons of Legion - In The Air Tonight",
    "Antje Schomaker - Wahnsinn (Wolfgang Petry Cover) (live bei TV Noir)",
    "Passenger - Let Her Go (Feat. Ed Sheeran - Anniversary Edition)",
    "Unbekannte Band - Unbekanntes Lied",
    "Angst - Anstandslos & Durchgeknallt x nils fie",
])
def test_correct_names_are_left_alone(video_title):
    assert suggestion(video_title) is None


def test_own_library_helps_where_the_catalog_does_not():
    assert suggestion("HERE WITH ME - TIEFUNDTON (TECHNO EDIT)", known=["Tiefundton"]) == Suggestion(
        "TIEFUNDTON", "HERE WITH ME (TECHNO EDIT)")
    # Der Künstler links ist gut bekannt: dann stimmt die Reihenfolge
    assert suggestion("Yiruma - Kiss the Rain", known=["Yiruma"]) is None


@pytest.fixture
def db(tmp_path):
    db = Database(tmp_path / "a.db")
    yield db
    db.close()


def add(db, n, artist, title, source=Source.YOUTUBE, **kw):
    video_id = f"{n:011d}"
    result = db.add_track(Track(source, video_id, artist=artist, title=title, youtube_id=video_id, **kw))
    return result


def test_duplicates_are_found_in_both_directions(db):
    add(db, 1, "Kiss the Rain", "Yiruma")
    db.mark_downloaded(1, Path("x.opus"))
    deezer = Track(Source.DEEZER, "9", artist="Yiruma", title="Kiss The Rain", deezer_id="9")
    assert db.add_track(deezer) == AddResult.DUPLICATE
    assert db.find_downloaded("Yiruma", "Kiss the Rain", except_id=0) == 1
    assert add(db, 2, "Yiruma", "River Flows In You") == AddResult.NEW


def test_check_names_runs_once_per_song(db):
    add(db, 1, "Kiss the Rain", "Yiruma")
    add(db, 2, "LEA", "Leiser")
    add(db, 3, "Coldplay", "The Scientist", deezer_id="5")  # von Deezer: stimmt immer
    add(db, 4, "Noch nicht", "Geladen")
    for i in (1, 2, 3):
        db.mark_downloaded(i, Path(f"{i}.opus"))
    queries, progress = [], []

    def lookup(query):
        queries.append(query)
        return catalog_lookup(query)

    summary = check_names(db, lookup, lambda i, n, row: progress.append((i, n)), sleep=lambda _s: None)
    assert (summary.checked, summary.suspicious, progress) == (2, 1, [(1, 2), (2, 2)])
    assert [(row.id, a, t) for row, a, t in db.name_suggestions()] == [(1, "Yiruma", "Kiss the Rain")]
    before = len(queries)
    check_names(db, lookup, lambda *_: None, sleep=lambda _s: None)
    assert len(queries) == before
    db.confirm_name(1)
    assert db.name_suggestions() == [] and db.unchecked_names() == []


def test_check_names_survives_an_outage(db):
    for i in range(1, 6):
        add(db, i, f"Band {i}", f"Lied {i}")
        db.mark_downloaded(i, Path(f"{i}.opus"))

    def offline(_query):
        raise requests.ConnectionError("offline")

    summary = check_names(db, offline, lambda *_: None, sleep=lambda _s: None)
    assert "offline" in summary.error and len(db.unchecked_names()) == 5


# --- Umbenennen --------------------------------------------------------------


@pytest.fixture
def song(db, tmp_path):
    """Fertig geladener Song mit Album, Cover und YouTube-Link."""
    path = tmp_path / "Kiss the Rain - Yiruma.opus"
    for args in (["-i", "sine=duration=1", "-c:a", "libopus", str(path)],
                 ["-i", "color=red:size=64x64", "-frames:v", "1", str(tmp_path / "c.jpg")]):
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", *args], check=True)
    cover = (tmp_path / "c.jpg").read_bytes()
    (tmp_path / "c.jpg").unlink()
    write_tags(path, SongInfo("Kiss the Rain", "Yiruma", "Album", "2003"),
               "https://www.youtube.com/watch?v=00000000001", cover)
    add(db, 1, "Kiss the Rain", "Yiruma")
    db.mark_downloaded(1, path)
    db.suggest_name(1, "Yiruma", "Kiss the Rain")
    return db.track(1)


def audio_files(folder: Path) -> list[str]:
    return sorted(p.name for p in folder.iterdir() if p.suffix != ".db")


@needs_ffmpeg
def test_rename_changes_file_tags_and_database(db, song, tmp_path):
    updated = rename_song(db, song, "Yiruma", "Kiss the Rain")
    assert audio_files(tmp_path) == ["Yiruma - Kiss the Rain.opus"]
    path = tmp_path / "Yiruma - Kiss the Rain.opus"
    assert (updated.artist, updated.title, updated.file_path) == ("Yiruma", "Kiss the Rain", str(path))
    tags = mutagen.File(path)
    assert (tags["artist"], tags["title"], tags["album"], tags["date"]) == (
        ["Yiruma"], ["Kiss the Rain"], ["Album"], ["2003"])
    assert read_video_id(path) == "00000000001" and read_cover(path) is not None
    assert db.name_suggestions() == [] and db.find_downloaded("Yiruma", "Kiss the Rain", 0) == 1


@needs_ffmpeg
def test_rename_never_overwrites_another_song(db, song, tmp_path):
    (tmp_path / "Yiruma - Kiss the Rain.mp3").write_bytes(b"meine eigene Datei")
    rename_song(db, song, "Yiruma", "Kiss the Rain")
    assert audio_files(tmp_path) == ["Yiruma - Kiss the Rain [00000000001].opus", "Yiruma - Kiss the Rain.mp3"]
    assert (tmp_path / "Yiruma - Kiss the Rain.mp3").read_bytes() == b"meine eigene Datei"


@needs_ffmpeg
def test_rename_with_same_filename_only_updates_tags(db, song, tmp_path):
    rename_song(db, song, "Kiss the Rain", "Yiruma?")  # „?“ ist im Dateinamen nicht erlaubt
    assert audio_files(tmp_path) == ["Kiss the Rain - Yiruma.opus"]
    assert mutagen.File(tmp_path / "Kiss the Rain - Yiruma.opus")["title"] == ["Yiruma?"]


@needs_ffmpeg
def test_rename_of_a_file_in_use_leaves_everything(db, song, tmp_path, monkeypatch):
    """Windows sperrt Dateien, die gerade abgespielt werden."""
    before = Path(song.file_path).read_bytes()
    real = Path.unlink

    def locked(self, missing_ok=False):
        if self == Path(song.file_path):
            raise PermissionError(32, "wird von einem anderen Prozess verwendet")
        return real(self, missing_ok=missing_ok)

    monkeypatch.setattr(Path, "unlink", locked)
    with pytest.raises(RenameError, match="Halte den Song an"):
        rename_song(db, song, "Yiruma", "Kiss the Rain", attempts=2, pause=0)
    assert audio_files(tmp_path) == ["Kiss the Rain - Yiruma.opus"]
    assert Path(song.file_path).read_bytes() == before
    assert db.track(1).artist == "Kiss the Rain" and len(db.name_suggestions()) == 1


def test_rename_missing_file(db, tmp_path):
    add(db, 1, "A", "B")
    db.mark_downloaded(1, tmp_path / "weg.opus")
    with pytest.raises(RenameError, match="nicht mehr im Musikordner"):
        rename_song(db, db.track(1), "B", "A")
    assert db.tracks()[0].status == Status.DOWNLOADED
    assert library._is_same_file(tmp_path / "a", tmp_path / "b") is False

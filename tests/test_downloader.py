from __future__ import annotations

import http.server
import shutil
import subprocess
import threading
from functools import partial
from pathlib import Path

import mutagen
import pytest

from audio_alfred import downloader as dl
from audio_alfred.config import Config, DownloadConfig
from audio_alfred.db import Database
from audio_alfred.downloader import MAX_ATTEMPTS, Downloader, FetchError, Outcome, song_info
from audio_alfred.models import Source, Status, Track
from audio_alfred.tagger import SongInfo, read_video_id, write_tags

needs_ffmpeg = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg fehlt")

ID_A, ID_B, ID_C = "aaaaaaaaaaa", "bbbbbbbbbbb", "ccccccccccc"


# --- Songinfos ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("info", "expected"),
    [
        pytest.param(
            {"title": "Blinding Lights", "channel": "The Weeknd - Topic", "artists": ["The Weeknd"],
             "track": "Blinding Lights", "album": "After Hours", "release_year": 2020},
            SongInfo("The Weeknd", "Blinding Lights", "After Hours", "2020"),
            id="offizielle Audiospur",
        ),
        pytest.param(
            {"title": "Peter Fox - Haus am See (offizielles Video)", "channel": "Peter Fox",
             "artists": ["Peter Fox"], "track": "Haus am See", "album": "Stadtaffe"},
            SongInfo("Peter Fox", "Haus am See", "Stadtaffe"),
            id="Musikvideo bekommt das Album",
        ),
        pytest.param(
            {"title": "Haus am See OFFIZIELLES VIDEO", "channel": "Musikfan99",
             "artists": ["Peter Fox"], "track": "Haus am See"},
            SongInfo("Peter Fox", "Haus am See"),
            id="ohne Trenner gelten die YouTube-Angaben",
        ),
        pytest.param(
            {"title": "Queen - Bohemian Rhapsody (Live Aid 1985)", "channel": "Queen",
             "artists": ["Queen"], "track": "Bohemian Rhapsody", "album": "A Night at the Opera"},
            SongInfo("Queen", "Bohemian Rhapsody (Live Aid 1985)"),
            id="Live bleibt Live",
        ),
        pytest.param(
            {"title": "Blinding Lights - The Weeknd", "channel": "x", "artists": ["The Weeknd"],
             "track": "Blinding Lights"},
            SongInfo("The Weeknd", "Blinding Lights"),
            id="vertauscht",
        ),
        pytest.param(
            {"title": "Boiler Room Berlin", "channel": "DJ X", "artists": ["Foo"], "track": "Bar"},
            SongInfo("DJ X", "Boiler Room Berlin"),
            id="Set mit einem erkannten Song",
        ),
        pytest.param({"title": "Artist - Song", "channel": "x"}, SongInfo("Artist", "Song"), id="ohne Angaben"),
    ],
)
def test_song_info(info, expected):
    assert song_info(info)[0] == expected


def test_cover_is_not_mistaken_for_the_original():
    meta = {"artists": ["Phil Collins"], "track": "In the Air Tonight", "album": "Face Value"}
    # Künstler steht im Videotitel: er gilt, und das Album des Originals nicht
    song, certain = song_info({"title": "Sons of Legion - In The Air Tonight", "channel": "Sons of Legion", **meta})
    assert (song, certain) == (SongInfo("Sons of Legion", "In The Air Tonight"), True)
    # Künstler steht nicht im Titel: unsicher, also nie als Duplikat verwerfen
    assert song_info({"title": "In The Air Tonight", "channel": "Sons of Legion", **meta})[1] is False


# --- echte Audiodateien ------------------------------------------------------


def ffmpeg(*args: str) -> None:
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True)


@pytest.fixture(scope="session")
def media(tmp_path_factory) -> Path:
    """Kurze Töne in den Formaten, die YouTube liefert, plus ein Vorschaubild."""
    d = tmp_path_factory.mktemp("media")
    tone = ["-f", "lavfi", "-i", "sine=frequency=440:duration=1"]
    ffmpeg(*tone, "-c:a", "libopus", "-metadata", "title=Videotitel", str(d / "song.webm"))
    ffmpeg(*tone, "-c:a", "libopus", str(d / "song.opus"))
    ffmpeg(*tone, "-c:a", "aac", str(d / "song.m4a"))
    ffmpeg(*tone, "-c:a", "libmp3lame", str(d / "song.mp3"))
    ffmpeg("-f", "lavfi", "-i", "color=red:size=1280x720", "-frames:v", "1", str(d / "thumb.webp"))
    return d


@pytest.fixture
def server(media):
    handler = partial(http.server.SimpleHTTPRequestHandler, directory=str(media))
    handler.log_message = lambda *a: None
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}"
    srv.shutdown()
    srv.server_close()


def packets(path: Path) -> str:
    """Prüfsumme der kodierten Audiodaten – gleich heißt: nicht neu kodiert."""
    out = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(path), "-map", "0:a", "-c", "copy", "-f", "streamhash", "-"],
        check=True, capture_output=True, text=True,
    )
    return out.stdout


@needs_ffmpeg
@pytest.mark.parametrize(("name", "suffix"), [("song.webm", ".opus"), ("song.m4a", ".m4a")])
def test_fetch_audio_keeps_original_stream(server, media, tmp_path, name, suffix):
    seen = []
    path = dl.fetch_audio(f"{server}/{name}", tmp_path, {}, lambda info: seen.append(info["title"]))
    assert path.suffix == suffix and path.parent == tmp_path
    assert packets(path) == packets(media / name)
    assert seen


@needs_ffmpeg
def test_fetch_audio_respects_accept(server, tmp_path):
    assert dl.fetch_audio(f"{server}/song.webm", tmp_path, {}, lambda info: "nein") is None
    assert not list(tmp_path.glob("audio*"))


@needs_ffmpeg
def test_fetch_audio_errors(server, tmp_path):
    with pytest.raises(FetchError, match="404") as e:
        dl.fetch_audio(f"{server}/fehlt.webm", tmp_path, {}, lambda info: None)
    assert "ERROR" not in str(e.value) and "\x1b" not in str(e.value)

    def reject(_info):
        raise FetchError("Livestream")

    with pytest.raises(FetchError, match="Livestream"):
        dl.fetch_audio(f"{server}/song.webm", tmp_path, {}, reject)


@needs_ffmpeg
@pytest.mark.parametrize("name", ["song.opus", "song.m4a", "song.mp3"])
def test_tags_roundtrip(media, tmp_path, name):
    path = Path(shutil.copy(media / name, tmp_path))
    shutil.copy(media / "thumb.webp", tmp_path / "audio.webp")
    assert read_video_id(path) is None
    cover = dl.make_cover(tmp_path, square=True)
    write_tags(path, SongInfo("Die Ärzte", "Schrei nach Liebe", "Album", "1993"),
               f"https://www.youtube.com/watch?v={ID_A}", cover)
    assert read_video_id(path) == ID_A
    easy = mutagen.File(path, easy=True)
    assert (easy["artist"], easy["title"], easy["album"]) == (["Die Ärzte"], ["Schrei nach Liebe"], ["Album"])
    streams = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "stream=width,height",
         "-of", "csv=p=0", str(path)], check=True, capture_output=True, text=True).stdout
    assert streams.strip().strip(",") == "720,720"


# --- Ablauf mit Datenbank ----------------------------------------------------


@pytest.fixture
def cfg(tmp_path):
    return Config(music_dir=tmp_path / "Musik", data_dir=tmp_path / "data", download=DownloadConfig(5))


@pytest.fixture(autouse=True)
def temp(tmp_path, monkeypatch):
    d = tmp_path / "temp"
    d.mkdir()
    monkeypatch.setattr(dl.tempfile, "tempdir", str(d))
    return d


@pytest.fixture
def db(cfg):
    db = Database(cfg.db_path)
    yield db
    db.close()


@pytest.fixture
def youtube(monkeypatch, media):
    """Ersetzt nur die Verbindung zu YouTube. Werte: Songinfos oder eine Exception."""
    videos: dict[str, dict | Exception] = {}
    calls: list[tuple[str, bool]] = []

    def fake_fetch(url, workdir, auth, accept):
        video_id = url.split("v=")[1]
        calls.append((video_id, bool(auth)))
        entry = videos[video_id]
        if callable(entry):
            entry = entry(bool(auth))
        if isinstance(entry, BaseException):
            raise entry
        if accept(entry) is not None:
            return None
        shutil.copy(media / "thumb.webp", workdir / "audio.webp")
        return Path(shutil.copy(media / "song.opus", workdir / "audio.opus"))

    monkeypatch.setattr(dl, "fetch_audio", fake_fetch)
    videos["calls"] = calls
    return videos


def add(db, video_id, artist="Artist", title=None):
    db.add_track(Track(Source.YOUTUBE, video_id, artist=artist, title=title or video_id, youtube_id=video_id))


def run(cfg, db, **kw):
    events, sleeps = [], []
    loader = Downloader(cfg, db, sleep=sleeps.append)
    summary = loader.run(db.pending_downloads(MAX_ATTEMPTS, **kw), lambda e: events.append((e.outcome, e.message)))
    return summary, events, sleeps


@needs_ffmpeg
def test_download_end_to_end(cfg, db, youtube, temp):
    add(db, ID_A, "Peter Fox", "Haus am See")
    youtube[ID_A] = {"title": "Peter Fox - Haus am See", "artists": ["Peter Fox"], "track": "Haus am See",
                     "album": "Stadtaffe"}
    summary, _, sleeps = run(cfg, db)
    target = cfg.music_dir / "Peter Fox - Haus am See.opus"
    assert summary.get(Outcome.DOWNLOADED) == 1 and not summary.aborted
    assert [p.name for p in cfg.music_dir.iterdir()] == [target.name]
    assert read_video_id(target) == ID_A
    (row,) = db.tracks()
    assert (row.status, row.file_path, row.album) == (Status.DOWNLOADED, str(target), "Stadtaffe")
    assert list(temp.iterdir()) == []
    assert [p.name for p in cfg.data_dir.iterdir()] == ["alfred.db"]  # keine Zwischendateien im Projekt
    assert sleeps == []  # nach dem letzten Song keine Pause
    assert run(cfg, db)[0].counts == {}  # zweiter Lauf: nichts zu tun
    assert youtube["calls"] == [(ID_A, False)]  # ohne Anmeldung geladen


@needs_ffmpeg
def test_duplicate_found_with_exact_metadata(cfg, db, youtube):
    add(db, ID_A, "Peter Fox", "Haus am See")
    add(db, ID_B, "Peter Fox", "Haus am See HD Qualität")
    youtube[ID_A] = {"title": "Peter Fox - Haus am See"}
    youtube[ID_B] = {"title": "Haus am See HD Qualität", "channel": "Peter Fox", "artists": ["Peter Fox"],
                     "track": "Haus am See"}
    summary, _, sleeps = run(cfg, db)
    assert summary.counts == {Outcome.DOWNLOADED: 1, Outcome.DUPLICATE: 1}
    first, second = db.tracks()
    assert (second.status, second.duplicate_of) == (Status.DUPLICATE, first.id)
    assert len(sleeps) == 1 and 3 <= sleeps[0] <= 7


@needs_ffmpeg
def test_cover_is_downloaded_next_to_the_original(cfg, db, youtube):
    add(db, ID_A, "Phil Collins", "In the Air Tonight")
    add(db, ID_B, "Sons of Legion", "In the Air Tonight")
    youtube[ID_A] = {"title": "Phil Collins - In the Air Tonight"}
    youtube[ID_B] = {"title": "In the Air Tonight", "channel": "Sons of Legion", "artists": ["Phil Collins"],
                     "track": "In the Air Tonight"}
    assert run(cfg, db)[0].counts == {Outcome.DOWNLOADED: 2}
    assert len(list(cfg.music_dir.iterdir())) == 2


@needs_ffmpeg
def test_same_filename_different_song(cfg, db, youtube):
    add(db, ID_A, "A", "Song?")
    add(db, ID_B, "A", "Song (Live)")
    youtube[ID_A] = {"title": "A - Song/x"}
    youtube[ID_B] = {"title": "A - Song-x (Live)"}
    run(cfg, db)
    db.conn.execute("UPDATE tracks SET dedup_key = 'anders' WHERE youtube_id = ?", (ID_A,))
    add(db, ID_C, "A", "Song-x")
    youtube[ID_C] = {"title": "A - Song-x"}
    run(cfg, db)
    assert sorted(p.name for p in cfg.music_dir.iterdir()) == [
        "A - Song-x (Live).opus", f"A - Song-x [{ID_C}].opus", "A - Song-x.opus"]


@needs_ffmpeg
def test_lost_database_does_not_download_again(cfg, db, youtube, media):
    cfg.music_dir.mkdir()
    ours = Path(shutil.copy(media / "song.opus", cfg.music_dir / "irgendein Name.opus"))
    write_tags(ours, SongInfo("A", "B"), f"https://www.youtube.com/watch?v={ID_A}")
    own = Path(shutil.copy(media / "song.mp3", cfg.music_dir / "Queen - Innuendo.mp3"))
    before = own.read_bytes()
    add(db, ID_A, "A", "B")
    add(db, ID_B, "Queen", "Innuendo")
    youtube[ID_B] = {"title": "Queen - Innuendo"}
    summary, _, _ = run(cfg, db)
    assert summary.counts == {Outcome.EXISTS: 2}
    assert [r.file_path for r in db.tracks()] == [str(ours), str(own)]
    assert own.read_bytes() == before
    assert youtube["calls"] == [(ID_B, False)]
    assert len(list(cfg.music_dir.iterdir())) == 2


@needs_ffmpeg
def test_failures_are_retried_then_given_up(cfg, db, youtube):
    error = "HTTP Error 500: Internal Server Error"
    add(db, ID_A)
    add(db, ID_B)
    youtube[ID_A] = FetchError(error)
    youtube[ID_B] = {"title": "A - B"}
    summary, events, _ = run(cfg, db)
    assert summary.counts == {Outcome.FAILED: 1, Outcome.DOWNLOADED: 1}
    assert (Outcome.FAILED, error) in events
    assert db.pending_replacements() == []  # vielleicht nur ein Aussetzer
    for _ in range(MAX_ATTEMPTS - 1):
        assert run(cfg, db)[0].get(Outcome.FAILED) == 1
    assert run(cfg, db)[0].counts == {}
    assert [r.note for r in db.pending_replacements()] == [error]
    assert db.reset_failed() == 1 and db.dead_video_ids() == set()
    assert run(cfg, db)[0].get(Outcome.FAILED) == 1


@needs_ffmpeg
def test_duplicate_steps_in_when_original_is_gone(cfg, db, youtube):
    for i in (ID_A, ID_B, ID_C):
        add(db, i, "A", "B")
    youtube[ID_A] = FetchError("Video unavailable")
    youtube[ID_B] = {"title": "A - B"}
    summary, _, _ = run(cfg, db)
    assert summary.counts == {Outcome.FAILED: 1} and summary.promoted == {2}
    assert run(cfg, db)[0].counts == {Outcome.DOWNLOADED: 1}
    first, second, third = db.tracks()
    assert [r.status for r in (first, second, third)] == [Status.DUPLICATE, Status.DOWNLOADED, Status.DUPLICATE]
    assert first.duplicate_of == third.duplicate_of == second.id


@needs_ffmpeg
def test_dead_duplicates_do_not_step_in_again(cfg, db, youtube):
    for i in (ID_A, ID_B):
        add(db, i, "A", "B")
        youtube[i] = FetchError("Video unavailable")
    run(cfg, db)
    run(cfg, db)
    first, second = db.tracks()
    assert (first.status, second.status) == (Status.DUPLICATE, Status.FAILED)
    assert [r.id for r in db.pending_replacements()] == [second.id]
    assert run(cfg, db)[0].counts == {}


@needs_ffmpeg
def test_mass_failure_is_not_blamed_on_the_videos(cfg, db, youtube):
    """Fällt alles aus, liegt es an YouTube oder yt-dlp. Dann wird nichts ersetzt."""
    for i in range(6):
        add(db, f"{i:011d}")
        youtube[f"{i:011d}"] = FetchError("Video unavailable. This video is not available")
    assert run(cfg, db)[0].aborted
    assert db.dead_video_ids() == set() and db.pending_replacements() == []


@needs_ffmpeg
def test_many_dead_videos_in_a_row_do_not_stop_a_working_youtube(cfg, db, youtube):
    add(db, ID_A, title="Geht")
    youtube[ID_A] = {"title": "A - Geht"}
    run(cfg, db)
    ids = [f"{i:011d}" for i in range(7)]
    for i in ids:
        add(db, i)
        youtube[i] = FetchError("Video unavailable. This video is not available")
    files = list(cfg.music_dir.iterdir())
    summary, _, _ = run(cfg, db)
    assert not summary.aborted and summary.counts == {Outcome.FAILED: 7}
    assert db.dead_video_ids() == set(ids)
    assert youtube["calls"].count((ID_A, False)) == 2  # Laden und eine Gegenprobe
    assert list(cfg.music_dir.iterdir()) == files


@needs_ffmpeg
def test_stops_after_many_failures_and_new_songs_come_first(cfg, db, youtube):
    ids = [f"{i:011d}" for i in range(8)]
    for i in ids:
        add(db, i)
        youtube[i] = FetchError("kaputt")
    summary, _, _ = run(cfg, db)
    assert "update.bat" in summary.aborted and summary.get(Outcome.FAILED) == 5
    assert [r.youtube_id for r in db.pending_downloads(MAX_ATTEMPTS)] == ids[5:] + ids[:5]


@needs_ffmpeg
def test_login_only_when_needed(cfg, db, youtube):
    for i in (ID_A, ID_B, ID_C):
        add(db, i)
    youtube[ID_A] = lambda auth: {"title": "A - 1"} if auth else FetchError("Sign in to confirm your age")
    youtube[ID_B] = lambda auth: {"title": "A - 2"} if auth else FetchError("Sign in to confirm you’re not a bot")
    youtube[ID_C] = {"title": "A - 3"}
    summary, _, _ = run(cfg, db)
    assert summary.counts == {Outcome.DOWNLOADED: 3}
    assert youtube["calls"] == [(ID_A, False), (ID_A, True), (ID_B, False), (ID_B, True), (ID_C, True)]


@needs_ffmpeg
@pytest.mark.parametrize("message", [
    "HTTP Error 429: Too Many Requests",
    "Video unavailable. This content isn't available, try again later.",
    "Sign in to confirm you’re not a bot",
])
def test_blocked_stops_without_counting(cfg, db, youtube, message):
    add(db, ID_A)
    add(db, ID_B)
    youtube[ID_A] = FetchError(message)
    summary, _, _ = run(cfg, db)
    assert summary.aborted and summary.counts == {}
    assert [r.attempts for r in db.pending_downloads(MAX_ATTEMPTS)] == [0, 0]


@needs_ffmpeg
def test_livestream_and_interrupt(cfg, db, youtube, temp):
    add(db, ID_A)
    youtube[ID_A] = {"title": "A - B", "is_live": True}
    assert "Livestream" in run(cfg, db)[1][-1][1]
    youtube[ID_A] = KeyboardInterrupt()
    with pytest.raises(KeyboardInterrupt):
        run(cfg, db)
    assert list(temp.iterdir()) == []
    assert list(cfg.music_dir.iterdir()) == []


def test_missing_ffmpeg(cfg, db, monkeypatch):
    add(db, ID_A)
    monkeypatch.setattr(dl.shutil, "which", lambda name: None)
    with pytest.raises(dl.SetupError, match="winget install --id Gyan.FFmpeg"):
        run(cfg, db)


def test_only_and_limit(db):
    add(db, ID_A)
    db.add_track(Track(Source.TELEGRAM, "1", youtube_id=ID_B))
    db.add_track(Track(Source.DEEZER, "2", artist="X", title="Y"))
    assert [r.youtube_id for r in db.pending_downloads(3, {Source.TELEGRAM})] == [ID_B]
    assert len(db.pending_downloads(3, limit=1)) == 1
    assert [r.title for r in db.pending_matches()] == ["Y"]
    assert db.pending_matches({Source.TELEGRAM}) == []


@needs_ffmpeg
def test_cli_sync_downloads(tmp_path, youtube, monkeypatch, capsys):
    from audio_alfred import cli, sync

    (tmp_path / "config.toml").write_text(
        "[general]\nmusic_dir = 'Musik'\n[deezer]\nuser_id = '42'\n[download]\npause_seconds = 0\n", encoding="utf-8"
    )
    monkeypatch.setattr(sync.youtube, "fetch_watch_later", lambda _cfg: [
        Track(Source.YOUTUBE, i, artist="A", title=i, youtube_id=i) for i in (ID_A, ID_B)])
    monkeypatch.setattr(sync.deezer, "fetch_favorites", lambda *_: [Track(Source.DEEZER, "1", artist="X", title="Y")])
    youtube[ID_A] = {"title": "Peter Fox - Haus am See"}
    youtube[ID_B] = FetchError("Video unavailable")
    monkeypatch.setattr(cli, "ytmusic_search", lambda: lambda query, kind: [])
    monkeypatch.setattr(cli, "deezer_lookup", lambda _session: lambda query: [])
    args = ["-c", str(tmp_path / "config.toml"), "sync"]

    assert cli.main([*args, "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "Ein echter Lauf würde bis zu 3 Songs laden" in out
    assert not (tmp_path / "Musik").exists()

    assert cli.main([*args, "--limit", "1"]) == 0
    out = capsys.readouterr().out
    assert f"[1/1] A - {ID_A} … OK (opus" in out and "1 geladen" in out
    assert "[1/1] X - Y … ? unsicher" in out and "1 Songs warten auf deine Entscheidung" in out

    assert cli.main(args) == 0  # nicht mehr verfügbar: kein Ersatz gefunden, also entscheidest du
    out = capsys.readouterr().out
    assert "FEHLER: Video unavailable" in out and "1 fehlgeschlagen" in out
    assert "Suche 1 Songs bei YouTube Music, davon 1 Ersatz" in out
    assert "2 Songs warten auf deine Entscheidung" in out
    assert [p.name for p in (tmp_path / "Musik").iterdir()] == ["Peter Fox - Haus am See.opus"]


@needs_ffmpeg
def test_matched_song_keeps_deezer_metadata(cfg, db, youtube, tmp_path):
    from .conftest import FakeResponse, FakeSession

    ffmpeg("-f", "lavfi", "-i", "color=blue:size=1000x1000", "-frames:v", "1", str(tmp_path / "album.jpg"))
    jpeg = (tmp_path / "album.jpg").read_bytes()
    db.add_track(Track(Source.DEEZER, "7", artist="Peter Fox", title="Haus am See", album="Stadtaffe",
                       deezer_id="7", cover_url="https://cdn/cover.jpg"))
    (row,) = db.pending_matches()
    db.set_match(row.id, ID_A, 0.97)
    youtube[ID_A] = {"title": "HAUS AM SEE", "channel": "Peter Fox - Topic", "artists": ["Peter Fox"],
                     "track": "HAUS AM SEE", "album": "Best of", "release_year": 2008}
    response = FakeResponse("c")
    response.content = jpeg
    loader = Downloader(cfg, db, sleep=lambda _s: None)
    loader.session = FakeSession({"https://cdn/": response})
    loader.run(db.pending_downloads(MAX_ATTEMPTS), lambda e: None)
    audio = mutagen.File(cfg.music_dir / "Peter Fox - Haus am See.opus")
    assert (audio["title"], audio["album"], audio["date"]) == (["Haus am See"], ["Stadtaffe"], ["2008"])
    import base64

    from mutagen.flac import Picture
    assert Picture(base64.b64decode(audio["metadata_block_picture"][0])).data == jpeg

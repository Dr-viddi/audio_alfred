from __future__ import annotations

import shutil
import subprocess
import threading
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from audio_alfred import downloader as dl
from audio_alfred import sync
from audio_alfred.db import Candidate, Database
from audio_alfred.lock import AlreadyRunning, sync_lock
from audio_alfred.models import Source, Status, Track
from audio_alfred.sources import telegram
from audio_alfred.web.app import create_app
from audio_alfred.web.settings import ensure_config, update_config

from .conftest import FakeResponse, FakeSession

needs_ffmpeg = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg fehlt")
EXAMPLE = Path(__file__).parent.parent / "config.example.toml"


@pytest.fixture
def config_path(tmp_path):
    shutil.copy(EXAMPLE, tmp_path / "config.example.toml")
    path = tmp_path / "config.toml"
    assert ensure_config(path) and not ensure_config(path)
    update_config(path, {"general": {"music_dir": str(tmp_path / "Musik")}, "download": {"pause_seconds": 0}})
    return path


@pytest.fixture
def db(tmp_path):
    db = Database(tmp_path / "data" / "alfred.db")
    yield db
    db.close()


@pytest.fixture
def session():
    return FakeSession()


@pytest.fixture
def client(config_path, session, tmp_path):
    static = tmp_path / "static"
    (static / "assets").mkdir(parents=True)
    (static / "index.html").write_text("<title>Alfred</title>")
    hits = [{"resultType": "song", "videoId": "neuneuneune", "title": "Erde", "artists": [{"name": "Versengold"}],
             "duration_seconds": 221}]
    app = create_app(config_path, lambda: lambda query, kind: hits if kind == "songs" else [], session, static)
    with TestClient(app, base_url="http://127.0.0.1:8420") as c:
        yield c


def youtube_track(video_id, artist="LEA", title="Leiser"):
    return Track(Source.YOUTUBE, video_id, artist=artist, title=title, youtube_id=video_id, duration=200)


# --- Songs -------------------------------------------------------------------


@needs_ffmpeg
def test_songs_audio_and_cover(client, db, tmp_path):
    from audio_alfred.tagger import SongInfo, write_tags

    song = tmp_path / "Lied.opus"
    cover = tmp_path / "c.jpg"
    run = lambda *a: subprocess.run(["ffmpeg", "-v", "error", "-y", *a], check=True)  # noqa: E731
    run("-f", "lavfi", "-i", "sine=duration=1", "-c:a", "libopus", str(song))
    run("-f", "lavfi", "-i", "color=red:size=64x64", "-frames:v", "1", str(cover))
    write_tags(song, SongInfo("LEA", "Leiser"), "https://www.youtube.com/watch?v=aaaaaaaaaaa", cover.read_bytes())
    db.add_track(youtube_track("aaaaaaaaaaa"))
    db.add_track(youtube_track("bbbbbbbbbbb", title="Weg"))
    db.add_track(youtube_track("ccccccccccc", title="Noch nicht geladen"))
    db.mark_downloaded(1, song)
    db.mark_downloaded(2, tmp_path / "gelöscht.opus")

    songs = client.get("/api/songs").json()
    assert [(x["title"], x["source"]) for x in songs] == [("Weg", "youtube"), ("Leiser", "youtube")]
    assert songs[0]["downloaded_at"]
    assert songs[1]["video_url"] == "https://www.youtube.com/watch?v=aaaaaaaaaaa"
    assert songs[1]["file_name"] == "Lied.opus"

    audio = client.get("/api/songs/1/audio")
    assert audio.headers["content-type"] == "audio/ogg" and audio.content == song.read_bytes()
    part = client.get("/api/songs/1/audio", headers={"Range": "bytes=10-19"})  # zum Vorspulen nötig
    assert part.status_code == 206 and part.content == song.read_bytes()[10:20]
    assert client.get("/api/songs/1/cover").content == cover.read_bytes()
    assert client.get("/api/songs/2/audio").status_code == 404
    assert client.get("/api/songs/99/audio").json()["detail"].startswith("Die Datei")
    assert [client.get(f"/api/songs/{i}/cover").status_code for i in (2, 99)] == [204, 204]


@needs_ffmpeg
def test_names_are_checked_during_sync_and_corrected(client, db, session, tmp_path, monkeypatch):
    path = tmp_path / "Kiss the Rain - Yiruma.opus"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=duration=1", "-c:a", "libopus", str(path)],
                   check=True)
    track = youtube_track("aaaaaaaaaaa", "Kiss the Rain", "Yiruma")
    track.raw = "Kiss the Rain - Yiruma | Piano | https://www.youtube.com/watch?v=aaaaaaaaaaa"
    db.add_track(track)
    db.mark_downloaded(1, path)
    db.add_track(youtube_track("bbbbbbbbbbb", "Yiruma", "Kiss the Rain"))  # Duplikat, andersherum
    assert client.get("/api/sync").json()["waiting"] == 0
    monkeypatch.setattr(sync.youtube, "fetch_watch_later", lambda _cfg: [])
    session.routes = {"https://api.deezer.com/search": FakeResponse(
        "d", json_data={"data": [{"title": "Kiss the Rain", "artist": {"name": "Yiruma"}}]})}
    client.post("/api/sync/start")
    client.app.state.alfred.job.wait(5)
    status = client.get("/api/sync").json()
    assert (status["names"], status["last_result"]["problems"]) == (1, [])
    (item,) = client.get("/api/names").json()
    assert (item["song"]["artist"], item["artist"], item["title"]) == ("Kiss the Rain", "Yiruma", "Kiss the Rain")
    assert item["original"] == "Kiss the Rain - Yiruma | Piano"

    song = client.patch("/api/songs/1", json={"artist": " Yiruma ", "title": "Kiss the Rain"}).json()
    assert (song["artist"], song["title"]) == ("Yiruma", "Kiss the Rain")
    assert (tmp_path / "Yiruma - Kiss the Rain.opus").exists() and not path.exists()
    assert client.get("/api/songs/1/audio").status_code == 200
    assert client.get("/api/names").json() == []
    assert client.patch("/api/songs/1", json={"artist": "  ", "title": "x"}).status_code == 422
    assert client.patch("/api/songs/99", json={"artist": "a", "title": "x"}).status_code == 404


def test_keep_name(client, db, tmp_path):
    db.add_track(youtube_track("aaaaaaaaaaa"))
    db.mark_downloaded(1, tmp_path / "x.opus")
    db.suggest_name(1, "Leiser", "LEA")
    assert client.post("/api/names/1/keep").status_code == 204
    assert client.get("/api/names").json() == [] and db.unchecked_names() == []


def test_old_database_gets_download_dates(tmp_path):
    song = tmp_path / "a.opus"
    song.write_bytes(b"x")
    db = Database(tmp_path / "alt.db")
    db.add_track(youtube_track("aaaaaaaaaaa"))
    db.mark_downloaded(1, song)
    db.conn.execute("ALTER TABLE tracks DROP COLUMN downloaded_at")
    db.close()
    db = Database(tmp_path / "alt.db")
    assert db.library()[0].downloaded_at.startswith("20")
    db.close()


# --- Sync --------------------------------------------------------------------


@pytest.fixture
def sources(monkeypatch, client):
    tracks = [youtube_track(f"{i:011d}", title=f"Song {i}") for i in range(3)]
    monkeypatch.setattr(sync.youtube, "fetch_watch_later", lambda _cfg: tracks)
    monkeypatch.setattr(dl, "ensure_ready", lambda folder: folder.mkdir(exist_ok=True))
    return tracks


def test_sync_reports_progress_and_can_be_stopped(client, sources, monkeypatch):
    started, go_on = threading.Event(), threading.Event()

    def process(self, row):
        started.set()
        assert go_on.wait(5)
        self.db.mark_downloaded(row.id, self.cfg.music_dir / "x.opus")
        return dl.Outcome.DOWNLOADED, self.cfg.music_dir / "x.opus"

    monkeypatch.setattr(dl.Downloader, "_process", process)
    assert client.get("/api/sync").json()["state"] == "idle"
    assert client.post("/api/sync/start").json()["state"] != "idle"
    assert started.wait(5)
    status = client.get("/api/sync").json()
    assert (status["state"], status["index"], status["total"], status["waiting"]) == ("downloading", 1, 3, 3)
    assert (status["current"], status["current_source"]) == ("LEA - Song 0", "youtube")
    client.post("/api/sync/start")  # zweiter Start ändert nichts

    assert client.post("/api/sync/stop").json()["stopping"] is True
    go_on.set()
    client.app.state.alfred.job.wait(5)
    status = client.get("/api/sync").json()
    assert (status["state"], status["downloaded"], status["waiting"]) == ("idle", 1, 2)
    assert status["last_result"]["stopped"] is True and status["last_result"]["downloaded"] == 1


def test_songs_without_replacement_go_to_review(client, sources, monkeypatch):
    def broken(self, row):
        raise dl.FetchError("Video unavailable")

    monkeypatch.setattr(dl.Downloader, "_process", broken)
    client.post("/api/sync/start")
    client.app.state.alfred.job.wait(5)
    # Kein sicherer Ersatz: Die Songs stehen auf der Prüfliste. Der Lauf selbst war in Ordnung,
    # auch ohne Deezer-ID.
    status = client.get("/api/sync").json()
    assert status["last_result"]["problems"] == []
    assert (status["review"], status["failed"], status["waiting"]) == (3, 0, 0)
    item = client.get("/api/review").json()[0]
    assert item["note"].startswith("Dein Video ist nicht mehr verfügbar")


def test_failed_songs_and_retry(client, db):
    for i, (message, attempts) in enumerate([
        ("Video unavailable. This video is not available", 1), ("HTTP Error 500", 1), ("HTTP Error 500", 3),
    ]):
        db.add_track(youtube_track(f"{i:011d}", title=f"Song {i}"))
        for _ in range(attempts):
            db.mark_failed(i + 1, message)
    db.give_up_video(1)
    failed = client.get("/api/failed").json()
    assert [f["next_step"] for f in failed] == ["replace", "retry", "none"]
    assert failed[0]["reason"].startswith("YouTube zeigt dieses Video nicht mehr")
    assert failed[1]["reason"] == "HTTP Error 500."
    assert failed[0]["video_url"] == "https://www.youtube.com/watch?v=00000000000"
    assert client.get("/api/sync").json()["failed"] == 3
    assert client.post("/api/failed/retry").status_code == 204
    status = client.get("/api/sync").json()
    assert (status["failed"], status["waiting"]) == (0, 3)


def test_only_one_sync_at_a_time(client, sources, tmp_path):
    with sync_lock(tmp_path / "data"):
        with pytest.raises(AlreadyRunning), sync_lock(tmp_path / "data"):
            pass
        client.post("/api/sync/start")
        client.app.state.alfred.job.wait(5)
    problems = client.get("/api/sync").json()["last_result"]["problems"]
    assert "Es läuft schon ein Sync" in problems[0]["message"]
    with sync_lock(tmp_path / "data"):
        pass


# --- Prüfliste ---------------------------------------------------------------


@pytest.fixture
def review(client, db):
    db.add_track(Track(Source.DEEZER, "1", artist="Versengold", title="Erde", duration=221))
    db.set_review(1, "Treffer unsicher", [
        Candidate("livelivelive"[:11], "Versengold", "Erde (Live)", None, 225, 0.6),
        Candidate("coverecover", "Andere Band", "Erde", None, 160, 0.5),
        Candidate("passtpasstp", "Versengold", "Erde", None, 222, 0.7),
    ])
    return client.get("/api/review").json()[0]


def test_review_explains_differences(review):
    assert (review["artist"], review["note"], review["original"]) == ("Versengold", "Treffer unsicher", None)
    assert [c["differences"] for c in review["candidates"]] == [
        ["Andere Fassung: Live"], ["Anderer Künstler", "61 Sekunden kürzer"], []]


def test_review_choose(client, db, review):
    assert client.post("/api/review/1/choose", json={"youtube_id": "passtpasstp"}).json() == {"duplicate": False}
    assert (db.track(1).status, db.track(1).youtube_id) == (Status.NEW, "passtpasstp")
    assert client.get("/api/review").json() == []
    assert client.post("/api/review/1/choose", json={"youtube_id": "passtpasstp"}).status_code == 404
    assert client.post("/api/review/1/choose", json={"youtube_id": "../../etc"}).status_code == 422


def test_review_skip(client, db, review):
    assert client.post("/api/review/1/skip").status_code == 204
    assert db.track(1).status == Status.SKIPPED


def test_review_search_by_text_and_link(client, session, review):
    found = client.post("/api/review/1/search", json={"text": "Versengold - Erde"}).json()
    assert [(c["youtube_id"], c["differences"]) for c in found] == [("neuneuneune", [])]
    session.routes = {"https://www.youtube.com/oembed": FakeResponse(
        "o", json_data={"title": "Versengold - Erde (Akustik)", "author_name": "x"})}
    (found,) = client.post("/api/review/1/search", json={"text": "https://youtu.be/dQw4w9WgXcQ"}).json()
    assert (found["youtube_id"], found["title"]) == ("dQw4w9WgXcQ", "Erde (Akustik)")
    assert found["differences"] == ["Andere Fassung: Akustik"]


# --- Einstellungen -----------------------------------------------------------


def test_settings_roundtrip_keeps_comments(client, config_path, tmp_path):
    before = client.get("/api/settings").json()
    assert before["telegram"] == {"state": "off", "api_id": None, "api_hash_set": False, "channel": "Alfred 🎵"}
    body = {"music_dir": str(tmp_path / "Neu"), "youtube_enabled": False, "deezer_user_id": "42"}
    after = client.put("/api/settings", json=body).json()
    assert (after["music_dir"], after["youtube_enabled"], after["deezer_user_id"]) == (
        str(tmp_path / "Neu"), False, "42")
    text = config_path.read_text(encoding="utf-8")
    assert "# Die Zahl aus deezer.com/profile/…" in text and 'browser = "firefox"' in text
    assert client.put("/api/settings", json={**body, "music_dir": "Musik"}).status_code == 400
    assert client.put("/api/settings", json={**body, "deezer_user_id": "abc"}).status_code == 422


def test_windows_paths_survive(config_path):
    import tomllib

    update_config(config_path, {"general": {"music_dir": r"D:\neu\Musik"}})
    text = config_path.read_text(encoding="utf-8")
    assert r"music_dir = 'D:\neu\Musik'" in text
    assert tomllib.loads(text)["general"]["music_dir"] == r"D:\neu\Musik"


def test_shazam_preview_and_import(client, db):
    db.add_track(youtube_track("aaaaaaaaaaa", "Beyoncé", "Halo"))
    csv = ("Shazam Library\nIndex,TagTime,Title,Artist,URL,TrackKey\n"
           "1,2019-05-01,Halo,Beyoncé,,1\n2,2021-01-01,Leiser,LEA,,2\n3,2023-07-01,LEISER,Lea,,2\n"
           "4,,Ohne Datum,Band,,3\n")
    songs = client.post("/api/shazam/preview", files={"file": ("x.csv", csv)}).json()["songs"]
    assert [(x["title"], x["count"], (x["last_at"] or "")[:10], x["known"]) for x in songs] == [
        ("Leiser", 2, "2023-07-01", False), ("Halo", 1, "2019-05-01", True), ("Ohne Datum", 1, "", False)]
    assert len(db.tracks()) == 1  # die Vorschau speichert nichts

    assert client.post("/api/shazam/import", json={"songs": songs[:1]}).json() == {"songs": 1}
    (row,) = db.tracks(source="shazam")
    assert (row.artist, row.title, row.status) == ("LEA", "Leiser", "new")
    # Ein späterer Export mit denselben Songs bringt nichts doppelt.
    again = client.post("/api/shazam/preview", files={"file": ("x.csv", csv)}).json()["songs"]
    assert [x["known"] for x in again] == [True, True, False]
    assert client.post("/api/shazam/import", json={"songs": again[:1]}).json() == {"songs": 0}
    assert client.post("/api/shazam/preview", files={"file": ("x.csv", "a,b\n1,2\n")}).status_code == 400


def test_large_shazam_import_is_fast(client, db):
    import time

    rows = "\n".join(f"{n},2020-01-{n % 28 + 1:02d},Lied {n}x{n},Band {n % 400},,{n}" for n in range(3905))
    start = time.monotonic()
    songs = client.post("/api/shazam/preview", files={
        "file": ("x.csv", "Index,TagTime,Title,Artist,URL,TrackKey\n" + rows)}).json()["songs"]
    assert client.post("/api/shazam/import", json={"songs": songs}).json() == {"songs": 3905}
    assert time.monotonic() - start < 10


def test_telegram_login(client, monkeypatch, tmp_path):
    calls = []

    def request_code(cfg, _session, phone):
        calls.append((cfg.api_id, cfg.api_hash, cfg.channel, phone))
        return "hash"

    def finish_login(_cfg, session_path, phone, code_hash, code=None, password=None):
        calls.append((phone, code_hash, code, password))
        if not password:
            raise telegram.PasswordNeeded
        session_path.parent.mkdir(exist_ok=True)
        session_path.with_suffix(".session").touch()

    monkeypatch.setattr(telegram, "request_code", request_code)
    monkeypatch.setattr(telegram, "finish_login", finish_login)
    assert client.post("/api/telegram/login", json={"code": "1"}).status_code == 400
    body = {"api_id": 7, "api_hash": "geheim", "channel": "Alfred", "phone": "+49 170 1234567"}
    assert client.post("/api/telegram/code", json=body).json() == {"state": "code_sent"}
    assert client.get("/api/settings").json()["telegram"]["state"] == "needs_login"
    assert client.post("/api/telegram/login", json={"code": " 12345 "}).json() == {"state": "password_needed"}
    assert client.post("/api/telegram/login", json={"password": "pw"}).json() == {"state": "ready"}
    assert calls == [(7, "geheim", "Alfred", "+491701234567"), ("+491701234567", "hash", "12345", None),
                     ("+491701234567", "hash", None, "pw")]
    settings = client.get("/api/settings")
    assert settings.json()["telegram"]["state"] == "ready" and "geheim" not in settings.text


# --- Schutz und Auslieferung -------------------------------------------------


def test_foreign_sites_are_blocked(client):
    evil = {"Origin": "https://evil.example"}
    assert client.post("/api/sync/start", headers=evil).status_code == 403
    assert client.get("/api/sync").json()["state"] == "idle"
    assert client.get("/api/songs", headers={"Host": "evil.example"}).status_code == 400
    assert client.post("/api/sync/stop", headers={"Origin": "http://127.0.0.1:8420"}).status_code == 200


def test_frontend_is_served(client):
    assert "Alfred" in client.get("/").text
    assert "Alfred" in client.get("/pruefliste?x=1").text
    assert client.get("/api/gibt-es-nicht").status_code == 404

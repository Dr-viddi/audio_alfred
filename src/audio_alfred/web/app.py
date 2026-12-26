"""FastAPI-Anwendung. Läuft nur lokal (127.0.0.1) und nur, solange das Fenster offen ist."""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Awaitable, Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated
from urllib.parse import urlsplit

import requests
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.routing import APIRoute
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from ..catalog import deezer_lookup
from ..check import run_checks
from ..config import Config, load_config
from ..db import AddResult, Candidate, Database, TrackRow
from ..downloader import MAX_ATTEMPTS
from ..failures import explain
from ..library import RenameError, rename_song
from ..links import LinkKind, parse_message
from ..matcher import SearchFn, differences, find_candidates, ytmusic_search
from ..models import Source, Status, Track
from ..net import make_session
from ..resolvers import Resolver
from ..sources import shazam, telegram
from ..tagger import read_cover
from ..text import dedup_keys, split_artist_title
from . import schemas as s
from .jobs import SyncJob
from .settings import update_config

STATIC_DIR = Path(__file__).parent / "static"
LOCAL_HOSTS = ["127.0.0.1", "localhost"]
AUDIO_TYPES = {
    ".opus": "audio/ogg",
    ".ogg": "audio/ogg",
    ".m4a": "audio/mp4",
    ".mp3": "audio/mpeg",
    ".flac": "audio/flac",
}
ERROR: dict[int | str, dict] = {400: {"model": s.ErrorMessage}}
NOT_FOUND: dict[int | str, dict] = {404: {"model": s.ErrorMessage}}


@dataclass
class PendingLogin:
    phone: str
    code_hash: str


class AppState:
    """Was sich das Backend zwischen zwei Anfragen merkt."""

    def __init__(self, config_path: Path, search: Callable[[], SearchFn], session: requests.Session):
        self.config_path = config_path
        self.search = search
        self.session = session
        self.job = SyncJob(self.load, search, deezer_lookup(session))
        self.login: PendingLogin | None = None

    def load(self) -> Config:
        return load_config(self.config_path)


def get_state(request: Request) -> AppState:
    return request.app.state.alfred


def get_config(state: Annotated[AppState, Depends(get_state)]) -> Config:
    return state.load()


def get_db(cfg: Annotated[Config, Depends(get_config)]) -> Iterator[Database]:
    # check_same_thread: FastAPI kann Abhängigkeit und Route in verschiedenen Threads ausführen.
    db = Database(cfg.db_path, check_same_thread=False)
    try:
        yield db
    finally:
        db.close()


State = Annotated[AppState, Depends(get_state)]
Cfg = Annotated[Config, Depends(get_config)]
Db = Annotated[Database, Depends(get_db)]

api = APIRouter(prefix="/api")


# --- Songs -------------------------------------------------------------------


def _song(r: TrackRow) -> s.Song:
    return s.Song(
        id=r.id,
        artist=r.artist,
        title=r.title or r.display(),
        album=r.album,
        duration=r.duration,
        source=r.source,
        downloaded_at=r.downloaded_at,
        video_url=f"https://www.youtube.com/watch?v={r.youtube_id}" if r.youtube_id else None,
        file_name=Path(r.file_path).name if r.file_path else None,
    )


@api.get("/songs")
def list_songs(db: Db) -> list[s.Song]:
    return [_song(r) for r in db.library()]


@api.patch("/songs/{song_id}", responses={**ERROR, **NOT_FOUND})
def update_song(song_id: int, body: s.SongUpdate, db: Db) -> s.Song:
    """Künstler und Titel ändern, auch in der Datei und im Dateinamen."""
    row = db.track(song_id)
    if row is None or row.status != Status.DOWNLOADED:
        raise HTTPException(404, "Diesen Song gibt es nicht mehr.")
    try:
        return _song(rename_song(db, row, body.artist, body.title))
    except RenameError as e:
        raise HTTPException(400, str(e)) from e


@api.get("/names")
def list_name_suggestions(db: Db) -> list[s.NameSuggestion]:
    return [
        s.NameSuggestion(
            song=_song(row),
            artist=artist,
            title=title,
            original=row.raw.rsplit(" | https://", 1)[0] if row.raw else None,
        )
        for row, artist, title in db.name_suggestions()
    ]


@api.post("/names/{song_id}/keep", status_code=204)
def keep_song_name(song_id: int, db: Db) -> None:
    """Der jetzige Name stimmt, den Vorschlag verwerfen."""
    db.confirm_name(song_id)


def _song_file(db: Database, song_id: int) -> Path:
    row = db.track(song_id)
    path = Path(row.file_path) if row and row.file_path else None
    if path is None or not path.is_file():
        raise HTTPException(404, "Die Datei liegt nicht mehr im Musikordner.")
    return path


@api.get("/songs/{song_id}/audio", response_class=FileResponse, responses=NOT_FOUND)
def get_song_audio(song_id: int, db: Db) -> FileResponse:
    path = _song_file(db, song_id)
    return FileResponse(path, media_type=AUDIO_TYPES.get(path.suffix.lower(), "application/octet-stream"))


@api.get("/songs/{song_id}/cover", response_class=Response)
def get_song_cover(song_id: int, db: Db) -> Response:
    """Das Cover aus der Datei. 204 ohne Cover: normal, also kein Fehler in der Browser-Konsole."""
    row = db.track(song_id)
    cover = read_cover(Path(row.file_path)) if row and row.file_path else None
    if cover is None:
        return Response(status_code=204)
    data, mime = cover
    return Response(data, media_type=mime, headers={"Cache-Control": "private, max-age=86400"})


@api.post("/music-folder/open", status_code=204, responses=ERROR)
def open_music_folder(cfg: Cfg) -> None:
    try:
        if sys.platform == "win32":
            os.startfile(cfg.music_dir)
        else:
            subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(cfg.music_dir)])
    except OSError as e:
        raise HTTPException(400, f"Der Ordner {cfg.music_dir} lässt sich nicht öffnen.") from e


# --- Alle Einträge ------------------------------------------------------------


def _entry(r: TrackRow) -> s.Entry:
    return s.Entry(
        id=r.id,
        source=r.source,
        artist=r.artist,
        title=r.title or r.display(),
        state="missing" if r.status == Status.DOWNLOADED and r.file_missing else r.status,
        reason=explain(r.note) if r.status == Status.FAILED else r.note,
        first_seen=r.first_seen,
        original=r.raw.split(" | https://", 1)[0] if r.raw else None,
        video_url=f"https://www.youtube.com/watch?v={r.youtube_id}" if r.youtube_id else None,
        file_name=Path(r.file_path).name if r.file_path else None,
    )


def _can_load(row: TrackRow, original: TrackRow | None) -> bool:
    if row.status == Status.DUPLICATE:
        # Dasselbe Video ergäbe dieselbe Datei noch einmal.
        return original is None or row.youtube_id is None or row.youtube_id != original.youtube_id
    return row.status in (Status.SKIPPED, Status.FAILED) or bool(row.file_missing)


def _entry_row(db: Database, entry_id: int) -> TrackRow:
    row = db.track(entry_id)
    if row is None:
        raise HTTPException(404, "Diesen Eintrag gibt es nicht.")
    return row


@api.get("/entries")
def list_entries(db: Db) -> list[s.Entry]:
    """Wirklich alles, was je auf einer Liste stand, neueste zuerst."""
    return [_entry(r) for r in reversed(db.tracks())]


@api.get("/entries/{entry_id}", responses=NOT_FOUND)
def get_entry(entry_id: int, db: Db) -> s.EntryDetail:
    row = _entry_row(db, entry_id)
    original = db.track(row.duplicate_of) if row.duplicate_of else None
    return s.EntryDetail(
        entry=_entry(row),
        history=[s.HistoryEvent(at=at, text=text) for at, text in db.history(row.id)],
        duplicate_of=_entry(original) if original else None,
        duplicates=[_entry(d) for d in db.duplicates_of(row.id)],
        can_load=_can_load(row, original),
    )


@api.post("/entries/{entry_id}/load", status_code=204, responses={**ERROR, **NOT_FOUND})
def request_entry_load(entry_id: int, db: Db) -> None:
    """Einen aussortierten, fehlgeschlagenen oder gelöschten Song beim nächsten Sync doch laden."""
    row = _entry_row(db, entry_id)
    if not _can_load(row, db.track(row.duplicate_of) if row.duplicate_of else None):
        raise HTTPException(400, "Dieser Song ist schon geladen oder vorgemerkt.")
    db.request_load(row.id)


@api.post("/entries/{entry_id}/dismiss", status_code=204, responses={**ERROR, **NOT_FOUND})
def dismiss_missing_file(entry_id: int, db: Db) -> None:
    """Die Datei fehlt mit Absicht."""
    row = _entry_row(db, entry_id)
    if not row.file_missing:
        raise HTTPException(400, "Die Datei dieses Songs fehlt nicht.")
    db.mark_skipped(row.id, "Datei von dir gelöscht")


# --- Sync --------------------------------------------------------------------


def _sync_status(state: AppState, db: Database) -> s.SyncStatus:
    p = state.job.progress
    counts: dict[str, int] = {}
    for (_, status), n in db.counts().items():
        counts[status] = counts.get(status, 0) + n
    last = p.last_result
    return s.SyncStatus(
        state=p.state,
        stopping=p.stopping,
        current=p.current,
        current_source=p.source,
        index=p.index,
        total=p.total,
        downloaded=counts.get(Status.DOWNLOADED, 0),
        waiting=counts.get(Status.NEW, 0),
        review=counts.get(Status.REVIEW, 0),
        failed=counts.get(Status.FAILED, 0),
        names=len(db.name_suggestions()),
        missing=db.count_missing_files(),
        last_result=s.SyncResult(
            downloaded=last.downloaded,
            stopped=last.stopped,
            problems=[s.SyncProblem(subject=x.subject, message=x.message) for x in last.problems],
        )
        if last
        else None,
    )


@api.get("/sync")
def get_sync_status(state: State, db: Db) -> s.SyncStatus:
    return _sync_status(state, db)


@api.post("/sync/start")
def start_sync(state: State, db: Db) -> s.SyncStatus:
    state.job.start()
    return _sync_status(state, db)


@api.post("/sync/stop")
def stop_sync(state: State, db: Db) -> s.SyncStatus:
    state.job.stop()
    return _sync_status(state, db)


# --- Fehlgeschlagene Songs ---------------------------------------------------


@api.get("/failed")
def list_failed_songs(db: Db) -> list[s.FailedSong]:
    dead = db.dead_video_ids()
    return [
        s.FailedSong(
            id=r.id,
            artist=r.artist,
            title=r.title or r.display(),
            source=r.source,
            reason=explain(r.note),
            video_url=f"https://www.youtube.com/watch?v={r.youtube_id}",
            next_step="replace" if r.youtube_id in dead else "retry" if r.attempts < MAX_ATTEMPTS else "none",
        )
        for r in db.tracks(status=Status.FAILED)
    ]


@api.post("/failed/retry", status_code=204)
def retry_failed_songs(db: Db) -> None:
    """Alle noch einmal mit ihrem ursprünglichen Video versuchen, beim nächsten Sync."""
    db.reset_failed()


# --- Prüfliste ---------------------------------------------------------------


def _candidate(row: TrackRow, c: Candidate) -> s.ReviewCandidate:
    return s.ReviewCandidate(
        youtube_id=c.youtube_id,
        artist=c.artist,
        title=c.title,
        album=c.album,
        duration=c.duration,
        differences=differences(row, c),
    )


def _review_row(db: Database, song_id: int) -> TrackRow:
    row = db.track(song_id)
    if row is None or row.status != Status.REVIEW:
        raise HTTPException(404, "Dieser Song steht nicht mehr auf der Prüfliste.")
    return row


@api.get("/review")
def list_review(db: Db) -> list[s.ReviewItem]:
    return [
        s.ReviewItem(
            id=r.id,
            source=r.source,
            artist=r.artist,
            title=r.title,
            album=r.album,
            duration=r.duration,
            cover_url=r.cover_url,
            original=r.raw if r.source == Source.TELEGRAM else None,
            note=r.note,
            candidates=[_candidate(r, c) for c in db.candidates(r.id)],
        )
        for r in db.tracks(status=Status.REVIEW)
    ]


@api.post("/review/{song_id}/choose", responses=NOT_FOUND)
def choose_review_candidate(song_id: int, body: s.ReviewChoice, db: Db) -> s.ReviewChoiceResult:
    row = _review_row(db, song_id)
    return s.ReviewChoiceResult(duplicate=db.set_match(row.id, body.youtube_id, 1.0, by_user=True))


@api.post("/review/{song_id}/skip", status_code=204, responses=NOT_FOUND)
def skip_review_item(song_id: int, db: Db) -> None:
    db.mark_skipped(_review_row(db, song_id).id, "von dir aussortiert")


@api.post("/review/{song_id}/search", responses={**ERROR, **NOT_FOUND})
def search_review_candidates(song_id: int, body: s.ReviewSearch, state: State, db: Db) -> list[s.ReviewCandidate]:
    """Neue Vorschläge zu einem Suchtext oder zu einem eingefügten YouTube-Link."""
    row = _review_row(db, song_id)
    items = parse_message(body.text)
    if len(items) == 1 and items[0].kind == LinkKind.YOUTUBE:
        track = Resolver(state.session).resolve(items[0], Source.TELEGRAM, "")
        found = [Candidate(items[0].value, track.artist, track.title or "YouTube-Video")]
    else:
        artist, title = split_artist_title(body.text)
        try:
            found, _ = find_candidates(state.search(), artist or row.artist, title, row.duration)
            if not found:
                found, _ = find_candidates(state.search(), None, body.text, row.duration)
        except Exception as e:  # Netzwerk weg oder Antwort von YouTube Music geändert
            raise HTTPException(400, f"YouTube Music antwortet nicht: {e}") from e
    return [_candidate(row, c) for c in found]


# --- Einstellungen -----------------------------------------------------------


def _settings(cfg: Config) -> s.Settings:
    tg = cfg.telegram
    logged_in = cfg.telegram_session.with_suffix(".session").exists()
    return s.Settings(
        music_dir=str(cfg.music_dir),
        youtube_enabled=cfg.youtube.enabled,
        deezer_user_id=cfg.deezer.user_id,
        telegram=s.TelegramSettings(
            state="ready" if tg.enabled and tg.configured and logged_in else "needs_login" if tg.configured else "off",
            api_id=tg.api_id or None,
            api_hash_set=bool(tg.api_hash),
            channel=tg.channel,
        ),
    )


@api.get("/settings")
def get_settings(cfg: Cfg) -> s.Settings:
    return _settings(cfg)


@api.put("/settings", responses=ERROR)
def update_settings(body: s.SettingsUpdate, state: State) -> s.Settings:
    folder = Path(body.music_dir.strip())
    if not folder.is_absolute():
        raise HTTPException(400, r"Bitte den ganzen Pfad angeben, zum Beispiel D:\Musik.")
    try:
        folder.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        raise HTTPException(400, f"Der Ordner {folder} lässt sich nicht anlegen.") from e
    update_config(
        state.config_path,
        {
            "general": {"music_dir": str(folder)},
            "youtube": {"enabled": body.youtube_enabled},
            "deezer": {"user_id": body.deezer_user_id},
        },
    )
    return _settings(state.load())


@api.get("/checks")
def check_setup(cfg: Cfg, state: State) -> list[s.Check]:
    states = {True: "ok", False: "problem", None: "off"}
    return [s.Check(name=r.name, state=states[r.ok], message=r.message) for r in run_checks(cfg, state.session)]


@api.post("/shazam/preview", responses=ERROR)
def preview_shazam_export(file: UploadFile, db: Db) -> s.ShazamPreview:
    """Was in einem CSV-Export steckt. Gespeichert wird dabei nichts."""
    try:
        grouped = shazam.group_songs(shazam.parse_csv(shazam.decode(file.file.read(50_000_000))))
    except shazam.ShazamError as e:
        raise HTTPException(400, f"Das ist kein Shazam-Export: {e}.") from e
    songs = [song for song in grouped if song.track.title]
    if not songs:
        raise HTTPException(400, "In der Datei stehen keine Songs.")
    have = db.all_dedup_keys()
    return s.ShazamPreview(
        songs=[
            s.ShazamSong(
                id=song.track.source_id,
                artist=song.track.artist,
                title=song.track.title or "",
                count=song.count,
                last_at=song.track.added_at,
                known=not have.isdisjoint(dedup_keys(song.track.artist, song.track.title)),
            )
            for song in songs
        ],
        unreadable=[song.track.raw or "" for song in grouped if not song.track.title],
    )


@api.post("/shazam/import")
def import_shazam_songs(body: s.ShazamSelection, db: Db) -> s.ShazamImport:
    """Ausgewählte Songs vormerken. Geladen werden sie beim nächsten Sync."""
    with db.transaction():
        results = [
            db.add_track(
                Track(Source.SHAZAM, song.id, artist=song.artist, title=song.title, added_at=song.last_at)
            )
            for song in body.songs
        ]
    return s.ShazamImport(songs=results.count(AddResult.NEW))


@api.post("/telegram/code", responses=ERROR)
def request_telegram_code(body: s.TelegramCodeRequest, state: State) -> s.TelegramCodeResult:
    values: dict[str, object] = {"api_id": body.api_id, "channel": body.channel.strip()}
    if body.api_hash:
        values["api_hash"] = body.api_hash.strip()
    update_config(state.config_path, {"telegram": values})
    cfg = state.load()
    if not cfg.telegram.configured:
        raise HTTPException(400, "Der api_hash fehlt.")
    phone = body.phone.replace(" ", "")
    try:
        code_hash = telegram.request_code(cfg.telegram, cfg.telegram_session, phone)
    except telegram.TelegramError as e:
        raise HTTPException(400, str(e)) from e
    except Exception as e:
        raise HTTPException(400, f"Telegram hat keinen Code geschickt: {e}") from e
    if code_hash is None:
        update_config(state.config_path, {"telegram": {"enabled": True}})
        return s.TelegramCodeResult(state="ready")
    state.login = PendingLogin(phone, code_hash)
    return s.TelegramCodeResult(state="code_sent")


@api.post("/telegram/login", responses=ERROR)
def finish_telegram_login(body: s.TelegramLogin, state: State) -> s.TelegramLoginResult:
    if state.login is None:
        raise HTTPException(400, "Bitte zuerst einen Code anfordern.")
    cfg = state.load()
    code = body.code.strip() if body.code else None
    try:
        telegram.finish_login(
            cfg.telegram, cfg.telegram_session, state.login.phone, state.login.code_hash, code, body.password
        )
    except telegram.PasswordNeeded:
        return s.TelegramLoginResult(state="password_needed")
    except Exception as e:
        raise HTTPException(400, f"Anmeldung fehlgeschlagen: {e}") from e
    state.login = None
    update_config(state.config_path, {"telegram": {"enabled": True}})
    return s.TelegramLoginResult(state="ready")


# --- Anwendung ---------------------------------------------------------------


async def block_foreign_sites(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """Andere Webseiten im selben Browser dürfen nichts auslösen (Schutz vor CSRF)."""
    origin = request.headers.get("origin")
    if request.method not in ("GET", "HEAD") and origin and urlsplit(origin).netloc != request.headers.get("host"):
        return JSONResponse({"detail": "Anfrage von fremder Seite abgelehnt."}, status_code=403)
    return await call_next(request)


def operation_id(route: APIRoute) -> str:
    return route.name  # kurze Funktionsnamen im generierten Client


def create_app(
    config_path: Path,
    search: Callable[[], SearchFn] = ytmusic_search,
    session: requests.Session | None = None,
    static_dir: Path = STATIC_DIR,
) -> FastAPI:
    app = FastAPI(title="Alfred", version="1", generate_unique_id_function=operation_id)
    app.state.alfred = AppState(config_path, search, session or make_session())
    app.middleware("http")(block_foreign_sites)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=LOCAL_HOSTS)
    app.include_router(api)

    if (static_dir / "index.html").exists():
        app.mount("/assets", StaticFiles(directory=static_dir / "assets"), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        def frontend(path: str) -> FileResponse:
            if path.startswith("api/"):
                raise HTTPException(404, "Diese Adresse gibt es nicht.")
            # Alle Seiten der Oberfläche laufen über index.html, das Routing macht der Browser.
            return FileResponse(static_dir / "index.html", headers={"Cache-Control": "no-cache"})

    return app

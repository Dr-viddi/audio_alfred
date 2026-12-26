"""Songs mit bekannter YouTube-ID laden, taggen und in den Musikordner legen.

Es wird die beste Audiospur ohne Umwandlung gespeichert (Opus oder M4A). Jeder Song wird
zuerst im Temp-Ordner des Systems fertiggestellt und erst dann in den Musikordner verschoben,
damit dort nie halbe Dateien liegen. Im Projektordner wird nicht gearbeitet: Liegt er auf dem
Desktop, melden Virenscanner sonst jede Zwischendatei.
"""

from __future__ import annotations

import logging
import os
import random
import shutil
import subprocess
import tempfile
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, replace
from enum import StrEnum
from pathlib import Path

import requests
from mutagen import MutagenError

from .catalog import CatalogHit, LookupFn
from .config import Config
from .db import Database, TrackRow
from .failures import is_blocked, is_unavailable, needs_login
from .matcher import find_in_catalog
from .naming import file_stem
from .net import TIMEOUT, make_session
from .sources.deezer import DeezerError
from .sources.youtube import error_text, ydl_auth_options
from .tagger import AUDIO_SUFFIXES, SongInfo, read_video_id, write_tags
from .text import (
    explicit_artist_title,
    fold,
    normalize_title,
    parse_video_title,
    primary_artist,
    version_words,
)

log = logging.getLogger(__name__)

MAX_ATTEMPTS = 3  # danach wird ein Song nur noch mit --retry-failed versucht
MAX_CONSECUTIVE_FAILURES = 5  # dann stimmt etwas Grundsätzliches nicht


class SetupError(Exception):
    """Etwas fehlt auf dem PC (ffmpeg, Musikordner …)."""


class Blocked(Exception):
    """YouTube nimmt gerade keine Anfragen mehr an."""


class FetchError(Exception):
    """Dieser eine Song konnte nicht geladen werden."""


class Outcome(StrEnum):
    DOWNLOADED = "downloaded"
    EXISTS = "exists"  # Datei lag schon im Musikordner
    DUPLICATE = "duplicate"
    FAILED = "failed"


@dataclass
class Event:
    index: int
    total: int
    row: TrackRow
    outcome: Outcome | None = None  # None = fängt gerade an
    path: Path | None = None
    message: str | None = None


@dataclass
class Summary:
    counts: dict[Outcome, int] = field(default_factory=dict)
    aborted: str | None = None
    promoted: set[int] = field(default_factory=set)  # Duplikate, die eingesprungen sind

    def add(self, outcome: Outcome) -> None:
        self.counts[outcome] = self.counts.get(outcome, 0) + 1

    def get(self, outcome: Outcome) -> int:
        return self.counts.get(outcome, 0)


# --- Songinfos -------------------------------------------------------------


def is_art_track(info: dict) -> bool:
    """Offizielle Audiospur eines Labels (Standbild mit Cover) statt Musikvideo."""
    channel = info.get("channel") or info.get("uploader") or ""
    return channel.endswith(" - Topic") or (info.get("description") or "").startswith(
        "Provided to YouTube by"
    )


def _same_artist(a: str | None, b: str | None) -> bool:
    return bool(a and b) and fold(primary_artist(a)) == fold(primary_artist(b))


def song_info(info: dict) -> tuple[SongInfo, bool]:
    """Künstler, Titel, Album und Jahr aus den Angaben von YouTube bestimmen.

    YouTube nennt bei vielen Videos den enthaltenen Song. Diese Angabe meint aber immer die
    Studiofassung, auch wenn das Video ein Live-Mitschnitt oder Remix ist. Deshalb gilt sie
    nur, wenn sie zum Videotitel passt.

    Der zweite Wert sagt, ob der Künstler sicher ist. Bei Covern nennt YouTube oft den
    Künstler des Originals; solche Songs dürfen nicht als Duplikat des Originals gelten.
    """
    raw_title = info.get("title") or ""
    artist, title = parse_video_title(raw_title, info.get("channel") or info.get("uploader"))
    title = title or raw_title

    meta_artist = ", ".join(info.get("artists") or []) or info.get("artist")
    meta_title = info.get("track")
    parsed = SongInfo(artist, title)
    if not (meta_artist and meta_title):
        return parsed, True

    year = info.get("release_year") or (info.get("release_date") or "")[:4]
    meta = SongInfo(meta_artist, meta_title, info.get("album"), str(year) if year else None)
    if is_art_track(info):
        return meta, True

    if version_words(raw_title) - version_words(meta_title):
        return parsed, True

    explicit_artist, explicit_title = explicit_artist_title(raw_title)
    if explicit_artist is None:
        # Kein „Künstler - Titel“ im Videotitel: den Angaben glauben, wenn der Song darin vorkommt.
        if fold(meta_title) in fold(raw_title):
            return meta, _same_artist(meta_artist, artist)
        return parsed, True

    if _same_artist(meta_artist, artist) and normalize_title(meta_title) == normalize_title(title):
        return SongInfo(artist, title, meta.album, meta.year), True
    if normalize_title(meta_title) == normalize_title(explicit_artist) and _same_artist(
        meta_artist, explicit_title
    ):
        return meta, True  # Videotitel war „Titel - Künstler“
    return parsed, True


# --- Musikordner -----------------------------------------------------------


def index_untracked_files(music_dir: Path, known: set[str]) -> dict[str, Path]:
    """Dateien im Musikordner, die die Datenbank nicht kennt, nach YouTube-ID.

    Wichtig nach einem PC-Wechsel: Ist die Datenbank weg, der Musikordner aber noch da,
    wird nichts doppelt geladen.
    """
    found: dict[str, Path] = {}
    for path in music_dir.iterdir():
        if path.suffix.lower() in AUDIO_SUFFIXES and str(path) not in known:
            if video_id := read_video_id(path):
                found[video_id] = path
    return found


def find_by_stem(music_dir: Path, stem: str) -> Path | None:
    """Gibt es den Song unter diesem Namen schon, egal in welchem Audioformat?"""
    for suffix in sorted(AUDIO_SUFFIXES):
        path = music_dir / f"{stem}{suffix}"
        if path.exists():
            return path
    return None


def move_into(source: Path, target: Path) -> None:
    """Verschieben, auch zwischen Laufwerken, ohne dass eine halbe Datei sichtbar wird."""
    part = target.with_name(target.name + ".part")
    try:
        shutil.copyfile(source, part)
        os.replace(part, target)
    finally:
        part.unlink(missing_ok=True)
    source.unlink()


# --- Laden -----------------------------------------------------------------


class _QuietLogger:
    """yt-dlp-Meldungen nur mit -v zeigen; Fehler kommen als Exception."""

    def debug(self, msg: str) -> None:
        log.debug(msg)

    info = warning = error = debug


def fetch_audio(url: str, workdir: Path, auth: dict, accept: Callable[[dict], str | None]) -> Path | None:
    """Beste Audiospur und Vorschaubild nach workdir laden.

    accept bekommt die Songinfos vor dem Laden. Gibt es einen Text zurück, wird nicht
    geladen und das Ergebnis ist None.
    """
    from yt_dlp import YoutubeDL
    from yt_dlp.utils import YoutubeDLError

    def match_filter(info: dict, *, incomplete: bool = False) -> str | None:
        return None if incomplete else accept(info)

    opts = {
        "quiet": True,
        "noprogress": True,
        "color": "no_color",
        "logger": _QuietLogger(),
        "format": "bestaudio/best",
        "noplaylist": True,
        "paths": {"home": str(workdir)},
        "outtmpl": "audio.%(ext)s",
        "overwrites": True,
        "writethumbnail": True,
        "retries": 5,
        "socket_timeout": 30,
        "match_filter": match_filter,
        # „best“ = nur umpacken, nicht neu kodieren
        "postprocessors": [{"key": "FFmpegExtractAudio", "preferredcodec": "best"}],
        **auth,
    }
    try:
        with YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=True)
    except YoutubeDLError as e:
        raise FetchError(error_text(e)) from e
    # Abgelehnte Songs stehen auch in requested_downloads, aber ohne Dateipfad.
    for download in (info or {}).get("requested_downloads") or []:
        if filepath := download.get("filepath"):
            return Path(filepath)
    return None


def make_cover(workdir: Path, square: bool) -> bytes | None:
    """Vorschaubild als JPEG. Bei Audiospuren mit Standbild wird das Cover ausgeschnitten."""
    images = [p for p in workdir.glob("audio.*") if p.suffix.lower() in {".webp", ".jpg", ".jpeg", ".png"}]
    if not images:
        return None
    out = workdir / "cover_out.jpg"
    crop = ["-vf", "crop=min(iw\\,ih):min(iw\\,ih)"] if square else []
    cmd = ["ffmpeg", "-v", "error", "-y", "-i", str(images[0]), *crop, "-frames:v", "1", "-q:v", "2", str(out)]
    try:
        subprocess.run(cmd, check=True, capture_output=True, stdin=subprocess.DEVNULL, timeout=60)
        return out.read_bytes()
    except (OSError, subprocess.SubprocessError) as e:
        log.info("Cover nicht lesbar: %s", e)
        return None


def ensure_ready(music_dir: Path) -> None:
    """Prüft vor dem ersten Song, ob ffmpeg und der Musikordner da sind."""
    missing = [name for name in ("ffmpeg", "ffprobe") if not shutil.which(name)]
    if missing:
        raise SetupError(
            f"{' und '.join(missing)} nicht gefunden. In PowerShell installieren und sie danach "
            "neu öffnen:\n  winget install --id Gyan.FFmpeg -e"
        )
    try:
        music_dir.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        raise SetupError(f"Musikordner {music_dir} kann nicht angelegt werden: {e}") from e


class Downloader:
    def __init__(
        self,
        cfg: Config,
        db: Database,
        sleep: Callable[[float], None] = time.sleep,
        lookup: LookupFn | None = None,
    ):
        self.cfg = cfg
        self.db = db
        self.sleep = sleep
        self.lookup = lookup
        self.session = make_session()
        self.tmp = ""
        self.workdir = Path()  # für jeden Song ein eigener, leerer Ordner in tmp
        self.untracked: dict[str, Path] = {}
        # Erst ohne Konto laden: YouTube kann Konten sperren, die viel herunterladen.
        self.use_login = False

    def run(
        self,
        rows: Iterable[TrackRow],
        on_event: Callable[[Event], None],
        should_stop: Callable[[], bool] = lambda: False,
    ) -> Summary:
        rows = list(rows)
        summary = Summary()
        if not rows:
            return summary
        ensure_ready(self.cfg.music_dir)
        self.untracked = index_untracked_files(self.cfg.music_dir, self.db.known_files())

        with tempfile.TemporaryDirectory(prefix="audio_alfred_", ignore_cleanup_errors=True) as tmp:
            self.tmp = tmp
            self._run_all(rows, on_event, summary, should_stop)
        return summary

    def _run_all(
        self,
        rows: list[TrackRow],
        on_event: Callable[[Event], None],
        summary: Summary,
        should_stop: Callable[[], bool],
    ) -> None:
        # Fehler seit dem letzten Erfolg. Erst wenn danach wieder etwas klappt, liegt es sicher
        # am Video und nicht an YouTube oder yt-dlp, und es darf ersetzt werden.
        failing: list[tuple[TrackRow, str]] = []
        for i, row in enumerate(rows, 1):
            if should_stop():
                break
            event = Event(i, len(rows), row)
            on_event(event)
            try:
                event.outcome, event.path = self._process(row)
                if event.outcome != Outcome.EXISTS:  # dafür wird YouTube nicht immer gefragt
                    self._give_up(failing, summary)
                    failing = []
            except Blocked as e:
                summary.aborted = (
                    f"YouTube bremst gerade aus ({e}). Warte eine Stunde und starte dann neu, "
                    "es geht an derselben Stelle weiter."
                )
                break
            except (FetchError, MutagenError, OSError, ValueError) as e:
                event.outcome, event.message = Outcome.FAILED, str(e)
                self.db.mark_failed(row.id, str(e))
                failing.append((row, str(e)))
            summary.add(event.outcome)
            on_event(event)
            if (
                len(failing) >= MAX_CONSECUTIVE_FAILURES
                and all(is_unavailable(message) for _, message in failing)
                and self._youtube_works()
            ):
                self._give_up(failing, summary)  # es sind wirklich nur diese Videos weg
                failing = []
            if len(failing) >= MAX_CONSECUTIVE_FAILURES:
                summary.aborted = (
                    f"{len(failing)} Fehler hintereinander. Meist hilft ein Update: "
                    "update.bat ausführen, danach: uv run alfred sync --retry-failed"
                )
                break
            if i < len(rows) and event.outcome != Outcome.EXISTS:
                self.sleep(self.cfg.download.pause_seconds * random.uniform(0.6, 1.4))
        if not summary.aborted:
            self._give_up(failing, summary)

    def _youtube_works(self) -> bool:
        """Gegenprobe: Lässt sich ein Video abfragen, das schon einmal geladen wurde?"""
        known = [row.youtube_id for row in self.db.library() if row.youtube_id]
        for video_id in random.sample(known, min(3, len(known))):
            try:
                self._fetch(video_id, lambda _info: "nur eine Probe")
                return True
            except Blocked:
                return False
            except FetchError as e:
                log.info("Gegenprobe mit %s fehlgeschlagen: %s", video_id, e)
        return False

    def _give_up(self, failed: list[tuple[TrackRow, str]], summary: Summary) -> None:
        for row, message in failed:
            if is_unavailable(message) or row.attempts + 1 >= MAX_ATTEMPTS:
                promoted = self.db.give_up_video(row.id)
                if promoted is not None:
                    summary.promoted.add(promoted)

    def _process(self, row: TrackRow) -> tuple[Outcome, Path | None]:
        if path := self.untracked.pop(row.youtube_id, None):
            self.db.mark_downloaded(row.id, path, note="Datei war schon da")
            return Outcome.EXISTS, path

        song = SongInfo(row.artist, row.title)
        square = False
        duplicate_of: int | None = None
        existing: Path | None = None
        duration: int | None = None
        catalog: CatalogHit | None = None
        looked_up = False

        def accept(info: dict) -> str | None:
            """Mit den genauen Songinfos noch einmal prüfen, ob wir den Song schon haben."""
            nonlocal song, square, duplicate_of, existing, duration, catalog, looked_up
            if info.get("is_live") or info.get("live_status") in ("is_live", "is_upcoming"):
                raise FetchError("Livestream, noch nicht als Aufnahme verfügbar")
            square = is_art_track(info)
            duration = int(info["duration"]) if info.get("duration") else None
            if row.has_own_metadata:
                meta = song_info(info)[0] if square else SongInfo(None, None)
                song, certain = SongInfo(row.artist, row.title, row.album or meta.album, meta.year), True
            else:
                song, certain = song_info(info)
            if certain and not row.keep_separate:
                duplicate_of = self.db.find_downloaded(song.artist, song.title, row.id)
            if duplicate_of is not None:
                return "Duplikat"
            found = find_by_stem(self.cfg.music_dir, self._stem(row, song))
            if found and str(found) not in self.db.known_files():
                existing = found  # z. B. von dir selbst abgelegt: nicht noch einmal laden
                return "schon vorhanden"
            if certain and song.album is None and not looked_up:
                looked_up = True  # yt-dlp fragt manchmal zweimal
                catalog = self._catalog_info(song, duration)
            if catalog and song.album is None:
                song = replace(song, album=catalog.album)
            return None

        audio = self._fetch(row.youtube_id, accept)
        if duplicate_of is not None:
            self.db.mark_duplicate(row.id, duplicate_of)
            return Outcome.DUPLICATE, None
        if existing is not None:
            self.db.mark_downloaded(
                row.id, existing, song.artist, song.title, song.album, "Datei war schon da", duration
            )
            return Outcome.EXISTS, existing
        if audio is None:
            raise FetchError("YouTube hat keine Audiospur geliefert")

        url = f"https://www.youtube.com/watch?v={row.youtube_id}"
        cover_url = row.cover_url or (catalog.cover_url if catalog else None)
        cover = self._album_cover(cover_url) or make_cover(self.workdir, square)
        write_tags(audio, song, url, cover)
        target = self._target(row, song, audio.suffix)
        move_into(audio, target)
        self.db.mark_downloaded(row.id, target, song.artist, song.title, song.album, duration=duration)
        return Outcome.DOWNLOADED, target

    def _catalog_info(self, song: SongInfo, duration: int | None) -> CatalogHit | None:
        """Album und Cover, wenn der Deezer-Katalog genau diese Aufnahme kennt."""
        if not (self.lookup and song.artist and song.title and duration):
            return None
        try:
            return find_in_catalog(self.lookup, song.artist, song.title, duration)
        except (requests.RequestException, DeezerError, ValueError) as e:
            log.info("Kein Album für %s: %s", song.title, e)
            return None

    def _album_cover(self, url: str | None) -> bytes | None:
        """Das echte Albumcover von Deezer, wenn bekannt."""
        if not url:
            return None
        try:
            resp = self.session.get(url, timeout=TIMEOUT)
            resp.raise_for_status()
        except requests.RequestException as e:
            log.info("Cover von Deezer nicht ladbar: %s", e)
            return None
        return resp.content if resp.content.startswith(b"\xff\xd8") else None  # nur JPEG

    def _stem(self, row: TrackRow, song: SongInfo) -> str:
        return file_stem(song.artist, song.title, fallback=row.youtube_id)

    def _target(self, row: TrackRow, song: SongInfo, suffix: str) -> Path:
        stem = self._stem(row, song)
        if find_by_stem(self.cfg.music_dir, stem):
            stem = f"{stem} [{row.youtube_id}]"  # anderer Song mit gleichem Namen
        return self.cfg.music_dir / f"{stem}{suffix}"

    def _fetch(self, video_id: str, accept: Callable[[dict], str | None]) -> Path | None:
        url = f"https://www.youtube.com/watch?v={video_id}"
        if not self.use_login:
            try:
                return self._fetch_once(url, {}, accept)
            except FetchError as e:
                if not needs_login(str(e)):
                    if is_blocked(str(e)):
                        raise Blocked(str(e)) from e
                    raise
                log.info("%s: neuer Versuch mit Anmeldung (%s)", video_id, e)
                # Hält YouTube uns für einen Bot, gilt das auch für alle weiteren Songs.
                self.use_login = is_blocked(str(e))
        try:
            return self._fetch_once(url, ydl_auth_options(self.cfg.youtube), accept)
        except FetchError as e:
            if is_blocked(str(e)):
                raise Blocked(str(e)) from e
            raise

    def _fetch_once(self, url: str, auth: dict, accept: Callable[[dict], str | None]) -> Path | None:
        if self.workdir != Path():
            shutil.rmtree(self.workdir, ignore_errors=True)
        self.workdir = Path(tempfile.mkdtemp(dir=self.tmp))
        return fetch_audio(url, self.workdir, auth, accept)

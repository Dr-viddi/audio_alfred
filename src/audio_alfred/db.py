"""SQLite-Datenbank: welche Songs erfasst sind und in welchem Zustand."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path

from .catalog import CatalogHit
from .failures import is_unavailable
from .models import SOURCE_LABELS, STATUS_LABELS, Source, Status, Track
from .text import dedup_key, dedup_keys

SCHEMA = """
CREATE TABLE IF NOT EXISTS tracks (
    id           INTEGER PRIMARY KEY,
    source       TEXT NOT NULL,
    source_id    TEXT NOT NULL,
    artist       TEXT,
    title        TEXT,
    album        TEXT,
    duration     INTEGER,
    isrc         TEXT,
    youtube_id   TEXT,
    deezer_id    TEXT,
    cover_url    TEXT,
    raw          TEXT,
    added_at     TEXT,
    first_seen   TEXT NOT NULL,
    dedup_key    TEXT,
    status       TEXT NOT NULL,
    duplicate_of INTEGER REFERENCES tracks(id),
    match_score  REAL,
    file_path    TEXT,
    note         TEXT,
    attempts     INTEGER NOT NULL DEFAULT 0,
    downloaded_at TEXT,
    name_checked INTEGER NOT NULL DEFAULT 0,  -- Künstler/Titel geprüft (names.py) oder von Hand geändert
    keep_separate INTEGER NOT NULL DEFAULT 0,  -- von dir angefordert: nicht mehr als Duplikat aussortieren
    file_missing INTEGER NOT NULL DEFAULT 0,  -- geladen, aber die Datei ist nicht mehr da
    UNIQUE (source, source_id)
);
CREATE INDEX IF NOT EXISTS idx_tracks_youtube ON tracks(youtube_id);
CREATE INDEX IF NOT EXISTS idx_tracks_dedup ON tracks(dedup_key);
CREATE INDEX IF NOT EXISTS idx_tracks_status ON tracks(status);

-- Alles, was mit einem Eintrag passiert ist. Wird nur ergänzt, nie geändert.
CREATE TABLE IF NOT EXISTS events (
    id       INTEGER PRIMARY KEY,
    track_id INTEGER NOT NULL REFERENCES tracks(id) ON DELETE CASCADE,
    at       TEXT NOT NULL,
    text     TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_events_track ON events(track_id);

CREATE TABLE IF NOT EXISTS candidates (
    track_id   INTEGER NOT NULL REFERENCES tracks(id) ON DELETE CASCADE,
    rank       INTEGER NOT NULL,
    youtube_id TEXT NOT NULL,
    artist     TEXT,
    title      TEXT NOT NULL,
    album      TEXT,
    duration   INTEGER,
    score      REAL NOT NULL,
    PRIMARY KEY (track_id, rank)
);

CREATE TABLE IF NOT EXISTS name_suggestions (
    track_id INTEGER PRIMARY KEY REFERENCES tracks(id) ON DELETE CASCADE,
    artist   TEXT NOT NULL,
    title    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS dead_videos (
    youtube_id TEXT PRIMARY KEY  -- nicht mehr ladbar, wird nie als Ersatz vorgeschlagen
);

CREATE TABLE IF NOT EXISTS cursors (
    source TEXT PRIMARY KEY,
    value  TEXT NOT NULL
);
"""


class AddResult(StrEnum):
    KNOWN = "known"  # schon bekannt, nichts geändert
    NEW = "new"
    DUPLICATE = "duplicate"
    REVIEW = "review"
    SKIPPED = "skipped"


@dataclass
class Candidate:
    """Ein möglicher Treffer bei YouTube Music."""

    youtube_id: str
    artist: str | None
    title: str
    album: str | None = None
    duration: int | None = None
    score: float = 0.0
    other_names: tuple[str, ...] = ()  # weitere Künstlernamen, nur für die Bewertung

    def display(self) -> str:
        return f"{self.artist} - {self.title}" if self.artist else self.title


@dataclass
class TrackRow:
    id: int
    source: str
    source_id: str
    artist: str | None
    title: str | None
    album: str | None
    youtube_id: str | None
    status: str
    added_at: str | None
    first_seen: str
    raw: str | None
    note: str | None
    duplicate_of: int | None
    file_path: str | None
    attempts: int
    duration: int | None
    cover_url: str | None
    match_score: float | None
    downloaded_at: str | None
    keep_separate: int
    file_missing: int

    @property
    def has_own_metadata(self) -> bool:
        """Künstler und Titel stammen von Deezer/Shazam, nicht aus einem Videotitel."""
        return self.match_score is not None and bool(self.artist and self.title)

    def display(self) -> str:
        if self.artist and self.title:
            return f"{self.artist} - {self.title}"
        return self.title or (f"YouTube {self.youtube_id}" if self.youtube_id else self.raw or "?")


_ROW_COLUMNS = (
    "id, source, source_id, artist, title, album, youtube_id, status, added_at, "
    "first_seen, raw, note, duplicate_of, file_path, attempts, duration, cover_url, match_score, "
    "downloaded_at, keep_separate, file_missing"
)


# Warum zwei Einträge derselbe Song sind
SAME_VIDEO = "dasselbe Video"
SAME_DEEZER_SONG = "derselbe Song bei Deezer"
SAME_NAME = "gleicher Künstler und Titel"
SWAPPED_NAME = "gleicher Künstler und Titel, nur vertauscht"


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _added_text(source: str, raw: str | None, name: str) -> str:
    original = (raw or name).split(" | https://")[0]
    return f"Von {SOURCE_LABELS[Source(source)]} übernommen: {original}"


def _loaded_text(file_path: Path, youtube_id: str | None) -> str:
    origin = f" von youtu.be/{youtube_id}" if youtube_id else ""
    return f"Geladen{origin} als „{file_path.name}“"


def _duplicate_reason(row: TrackRow, original: TrackRow) -> str:
    """Für Duplikate aus älteren Versionen, bei denen der Grund nicht gespeichert wurde."""
    if row.youtube_id and row.youtube_id == original.youtube_id:
        return SAME_VIDEO
    if dedup_key(row.artist, row.title) == dedup_key(original.title, original.artist):
        return SWAPPED_NAME
    return SAME_NAME


class Database:
    def __init__(self, path: Path | str, check_same_thread: bool = True):
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        # isolation_level=None: Transaktionen steuern wir selbst (begin/commit/rollback).
        # timeout: Oberfläche und Sync greifen gleichzeitig zu, kurz warten statt abbrechen.
        self.conn = sqlite3.connect(str(path), isolation_level=None, timeout=30, check_same_thread=check_same_thread)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        existing = {r["name"] for r in self.conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        self.conn.executescript(SCHEMA)
        self._add_download_dates()
        for column in ("name_checked", "keep_separate", "file_missing"):
            if column not in self._columns():
                self.conn.execute(f"ALTER TABLE tracks ADD COLUMN {column} INTEGER NOT NULL DEFAULT 0")
        if "tracks" in existing and "dead_videos" not in existing:
            self._collect_dead_videos()
        if "tracks" in existing and "events" not in existing:
            self._reconstruct_history()

    # --- Verlauf -------------------------------------------------------
    def _log(self, track_id: int, text: str, at: str | None = None) -> None:
        self.conn.execute(
            "INSERT INTO events (track_id, at, text) VALUES (?, ?, ?)", (track_id, at or _now(), text)
        )

    def _log_state(self, track_id: int, text: str) -> None:
        """Wie _log, aber Wiederholungen („noch einmal derselbe Fehler“) nur einmal."""
        last = self.conn.execute(
            "SELECT text FROM events WHERE track_id = ? ORDER BY id DESC LIMIT 1", (track_id,)
        ).fetchone()
        if last is None or last["text"] != text:
            self._log(track_id, text)

    def history(self, track_id: int) -> list[tuple[str, str]]:
        """Alles, was mit einem Eintrag passiert ist: (Zeitpunkt, Text), Ältestes zuerst."""
        rows = self.conn.execute("SELECT at, text FROM events WHERE track_id = ? ORDER BY id", (track_id,))
        return [(r["at"], r["text"]) for r in rows]

    def last_event_id(self) -> int:
        return self.conn.execute("SELECT COALESCE(MAX(id), 0) FROM events").fetchone()[0]

    def _reconstruct_history(self) -> None:
        """Ältere Version ohne Verlauf: eintragen, was sich noch feststellen lässt."""
        with self.transaction():
            for row in self.tracks():
                self._log(row.id, _added_text(row.source, row.raw, row.display()), row.first_seen)
                if row.source == Source.YOUTUBE and row.youtube_id and row.youtube_id != row.source_id:
                    self._log(
                        row.id,
                        f"Video nicht mehr verfügbar, ersetzt durch youtu.be/{row.youtube_id}",
                        row.downloaded_at,
                    )
                if row.status == Status.DOWNLOADED and row.file_path:
                    self._log(row.id, _loaded_text(Path(row.file_path), row.youtube_id), row.downloaded_at)
                elif row.status == Status.DUPLICATE and row.duplicate_of:
                    original = self.track(row.duplicate_of)
                    reason = _duplicate_reason(row, original) if original else "Grund nicht mehr bekannt"
                    self.conn.execute("UPDATE tracks SET note = ? WHERE id = ?", (reason, row.id))
                    self._log(row.id, f"Duplikat von „{original.display() if original else '?'}“: {reason}")
                elif row.note:
                    self._log(row.id, f"Stand bei Beginn des Verlaufs: {row.note}")

    def _collect_dead_videos(self) -> None:
        """Ältere Version: schon fehlgeschlagene Videos für die Ersatzsuche vormerken."""
        rows = self.conn.execute(
            "SELECT youtube_id, note FROM tracks WHERE status = ? AND youtube_id IS NOT NULL", (Status.FAILED,)
        ).fetchall()
        self.conn.executemany(
            "INSERT OR IGNORE INTO dead_videos VALUES (?)",
            [(r["youtube_id"],) for r in rows if is_unavailable(r["note"] or "")],
        )

    def _columns(self) -> set[str]:
        return {r["name"] for r in self.conn.execute("PRAGMA table_info(tracks)")}

    def _add_download_dates(self) -> None:
        """Ältere Version: Spalte downloaded_at ergänzen."""
        if "downloaded_at" in self._columns():
            return
        self.conn.execute("ALTER TABLE tracks ADD COLUMN downloaded_at TEXT")
        # Für schon geladene Songs gilt das Datum der Datei.
        for row in self.conn.execute("SELECT id, file_path FROM tracks WHERE file_path IS NOT NULL").fetchall():
            try:
                changed = datetime.fromtimestamp(Path(row["file_path"]).stat().st_mtime, UTC)
            except OSError:
                continue
            self.conn.execute(
                "UPDATE tracks SET downloaded_at = ? WHERE id = ?",
                (changed.isoformat(timespec="seconds"), row["id"]),
            )

    def close(self) -> None:
        self.conn.close()

    # --- Transaktionen -------------------------------------------------
    def begin(self) -> None:
        self.conn.execute("BEGIN")

    @contextmanager
    def transaction(self) -> Iterator[None]:
        """Viele Änderungen auf einmal speichern. Bei einem Fehler wird keine davon übernommen."""
        self.begin()
        try:
            yield
        except BaseException:
            self.rollback()
            raise
        self.conn.execute("COMMIT")

    def rollback(self) -> None:
        self.conn.execute("ROLLBACK")

    # --- Songs ---------------------------------------------------------
    def _find_duplicate(self, track: Track) -> tuple[int, str] | None:
        """ID des Originals und warum es derselbe Song ist."""
        if track.youtube_id:
            row = self.conn.execute(
                "SELECT id FROM tracks WHERE youtube_id = ? AND duplicate_of IS NULL "
                "ORDER BY id LIMIT 1",
                (track.youtube_id,),
            ).fetchone()
            if row:
                return row["id"], SAME_VIDEO
        if track.deezer_id:
            row = self.conn.execute(
                "SELECT id FROM tracks WHERE deezer_id = ? AND duplicate_of IS NULL "
                "ORDER BY id LIMIT 1",
                (track.deezer_id,),
            ).fetchone()
            if row:
                return row["id"], SAME_DEEZER_SONG
        own_key = dedup_key(track.artist, track.title)
        for key in dedup_keys(track.artist, track.title):
            row = self.conn.execute(
                "SELECT id FROM tracks WHERE dedup_key = ? AND duplicate_of IS NULL "
                "AND status NOT IN (?, ?) ORDER BY id LIMIT 1",
                (key, Status.SKIPPED, Status.REVIEW),
            ).fetchone()
            if row:
                return row["id"], SAME_NAME if key == own_key else SWAPPED_NAME
        return None

    def add_track(self, track: Track) -> AddResult:
        exists = self.conn.execute(
            "SELECT 1 FROM tracks WHERE source = ? AND source_id = ?",
            (track.source, track.source_id),
        ).fetchone()
        if exists:
            return AddResult.KNOWN

        key = dedup_key(track.artist, track.title)
        duplicate_of, note = None, track.note
        status = track.status or Status.NEW
        if status == Status.NEW and (found := self._find_duplicate(track)):
            duplicate_of, note = found
            status = Status.DUPLICATE

        track_id = self.conn.execute(
            """INSERT INTO tracks (source, source_id, artist, title, album, duration, isrc,
                   youtube_id, deezer_id, cover_url, raw, added_at, first_seen, dedup_key,
                   status, duplicate_of, note)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                track.source,
                track.source_id,
                track.artist,
                track.title,
                track.album,
                track.duration,
                track.isrc,
                track.youtube_id,
                track.deezer_id,
                track.cover_url,
                track.raw,
                track.added_at.isoformat() if track.added_at else None,
                _now(),
                key,
                status,
                duplicate_of,
                note,
            ),
        ).lastrowid
        assert track_id is not None
        self._log(track_id, _added_text(track.source, track.raw, track.display()))
        if duplicate_of is not None:
            self._log_duplicate(track_id, duplicate_of, note or "")
        elif status != Status.NEW:
            self._log(track_id, f"{STATUS_LABELS[status].capitalize()}: {note or 'ohne Angabe'}")
        return AddResult(status) if status != Status.NEW else AddResult.NEW

    def tracks(
        self,
        source: str | None = None,
        status: str | None = None,
        limit: int | None = None,
    ) -> list[TrackRow]:
        sql = f"SELECT {_ROW_COLUMNS} FROM tracks WHERE 1=1"
        args: list = []
        if source:
            sql += " AND source = ?"
            args.append(source)
        if status:
            sql += " AND status = ?"
            args.append(status)
        sql += " ORDER BY id"
        if limit:
            sql += " LIMIT ?"
            args.append(limit)
        return [TrackRow(**dict(r)) for r in self.conn.execute(sql, args)]

    def track(self, track_id: int) -> TrackRow | None:
        row = self.conn.execute(f"SELECT {_ROW_COLUMNS} FROM tracks WHERE id = ?", (track_id,)).fetchone()
        return TrackRow(**dict(row)) if row else None

    def library(self) -> list[TrackRow]:
        """Alle geladenen Songs, neueste zuerst."""
        rows = self.conn.execute(
            f"SELECT {_ROW_COLUMNS} FROM tracks WHERE status = ? ORDER BY downloaded_at DESC, id DESC",
            (Status.DOWNLOADED,),
        )
        return [TrackRow(**dict(r)) for r in rows]

    def counts(self) -> dict[tuple[str, str], int]:
        rows = self.conn.execute(
            "SELECT source, status, COUNT(*) AS n FROM tracks GROUP BY source, status"
        )
        return {(r["source"], r["status"]): r["n"] for r in rows}

    # --- Download ------------------------------------------------------
    def pending_downloads(
        self, max_attempts: int, sources: Iterable[str] | None = None, limit: int | None = None
    ) -> list[TrackRow]:
        """Songs mit bekannter YouTube-ID, die noch geladen werden müssen.

        Fehlgeschlagene stehen hinten, damit sie neue Songs nicht aufhalten.
        """
        sql = (
            f"SELECT {_ROW_COLUMNS} FROM tracks WHERE youtube_id IS NOT NULL "
            "AND (status = ? OR (status = ? AND attempts < ? "
            "AND youtube_id NOT IN (SELECT youtube_id FROM dead_videos)))"
        )
        args: list = [Status.NEW, Status.FAILED, max_attempts]
        if sources is not None:
            wanted = list(sources)
            sql += f" AND source IN ({','.join('?' * len(wanted))})"
            args.extend(wanted)
        sql += " ORDER BY attempts, id"
        if limit is not None:
            sql += " LIMIT ?"
            args.append(limit)
        return [TrackRow(**dict(r)) for r in self.conn.execute(sql, args)]

    # --- Abgleich mit YouTube Music ------------------------------------
    def pending_matches(
        self, sources: Iterable[str] | None = None, limit: int | None = None
    ) -> list[TrackRow]:
        """Neue Songs, für die noch keine YouTube-Fassung bekannt ist."""
        sql = f"SELECT {_ROW_COLUMNS} FROM tracks WHERE status = ? AND youtube_id IS NULL"
        args: list = [Status.NEW]
        if sources is not None:
            wanted = list(sources)
            sql += f" AND source IN ({','.join('?' * len(wanted))})"
            args.extend(wanted)
        sql += " ORDER BY id"
        if limit is not None:
            sql += " LIMIT ?"
            args.append(limit)
        return [TrackRow(**dict(r)) for r in self.conn.execute(sql, args)]

    def pending_replacements(self, sources: Iterable[str] | None = None) -> list[TrackRow]:
        """Fehlgeschlagene Songs, deren Video es nicht mehr gibt: Sie brauchen ein anderes."""
        wanted = None if sources is None else set(sources)
        rows = self.conn.execute(
            f"SELECT {_ROW_COLUMNS} FROM tracks WHERE status = ? "
            "AND youtube_id IN (SELECT youtube_id FROM dead_videos) ORDER BY id",
            (Status.FAILED,),
        )
        return [TrackRow(**dict(r)) for r in rows if wanted is None or r["source"] in wanted]

    def add_catalog_info(self, track_id: int, hit: CatalogHit) -> bool:
        """Fehlende Songinfos ergänzen. True, wenn wir diese Aufnahme schon haben (Duplikat)."""
        other = self.conn.execute(
            "SELECT id FROM tracks WHERE deezer_id = ? AND id != ? AND status IN (?, ?) ORDER BY id LIMIT 1",
            (hit.deezer_id, track_id, Status.NEW, Status.DOWNLOADED),
        ).fetchone()
        if other and not self._is_kept_separate(track_id):
            self.mark_duplicate(track_id, other["id"], SAME_DEEZER_SONG)
            return True
        facts = [f"Album „{hit.album}“"] if hit.album else []
        if hit.duration:
            facts.append(f"Länge {hit.duration // 60}:{hit.duration % 60:02d}")
        self._log(track_id, f"Im Deezer-Katalog gefunden: {', '.join(facts) or hit.title}")
        self.conn.execute(
            "UPDATE tracks SET album = COALESCE(album, ?), duration = COALESCE(duration, ?), "
            "cover_url = COALESCE(cover_url, ?), deezer_id = COALESCE(deezer_id, ?) WHERE id = ?",
            (hit.album, hit.duration, hit.cover_url, hit.deezer_id, track_id),
        )
        return False

    def all_dedup_keys(self) -> set[str]:
        """Alle Songs, die wir haben oder noch laden wollen."""
        rows = self.conn.execute(
            "SELECT DISTINCT dedup_key FROM tracks WHERE dedup_key IS NOT NULL AND status != ?", (Status.SKIPPED,)
        )
        return {r["dedup_key"] for r in rows}

    def dead_video_ids(self) -> set[str]:
        return {r["youtube_id"] for r in self.conn.execute("SELECT youtube_id FROM dead_videos")}

    def _is_kept_separate(self, track_id: int) -> bool:
        row = self.conn.execute("SELECT keep_separate FROM tracks WHERE id = ?", (track_id,)).fetchone()
        return bool(row and row["keep_separate"])

    def set_match(self, track_id: int, youtube_id: str, score: float, by_user: bool = False) -> bool:
        """YouTube-Fassung eintragen. True, wenn wir dieses Video schon haben (Duplikat)."""
        how = "Von dir ausgewählt" if by_user else f"Bei YouTube Music gefunden ({score:.0%} Übereinstimmung)"
        self._log(track_id, f"{how}: youtu.be/{youtube_id}")
        self.conn.execute("DELETE FROM candidates WHERE track_id = ?", (track_id,))
        other = self.conn.execute(
            "SELECT id FROM tracks WHERE youtube_id = ? AND id != ? AND status IN (?, ?) ORDER BY id LIMIT 1",
            (youtube_id, track_id, Status.NEW, Status.DOWNLOADED),
        ).fetchone()
        if other:
            self.mark_duplicate(track_id, other["id"], SAME_VIDEO)
            return True
        self.conn.execute(
            "UPDATE tracks SET status = ?, youtube_id = ?, match_score = ?, note = NULL, attempts = 0 WHERE id = ?",
            (Status.NEW, youtube_id, score, track_id),
        )
        return False

    def set_review(self, track_id: int, note: str, candidates: Iterable[Candidate]) -> None:
        self.conn.execute("DELETE FROM candidates WHERE track_id = ?", (track_id,))
        self.conn.executemany(
            "INSERT INTO candidates (track_id, rank, youtube_id, artist, title, album, duration, score) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (track_id, rank, c.youtube_id, c.artist, c.title, c.album, c.duration, c.score)
                for rank, c in enumerate(candidates, 1)
            ],
        )
        self.conn.execute(
            "UPDATE tracks SET status = ?, note = ? WHERE id = ?", (Status.REVIEW, note, track_id)
        )
        self._log_state(track_id, f"Auf der Prüfliste: {note}")

    def candidates(self, track_id: int) -> list[Candidate]:
        rows = self.conn.execute(
            "SELECT youtube_id, artist, title, album, duration, score FROM candidates "
            "WHERE track_id = ? ORDER BY rank",
            (track_id,),
        )
        return [Candidate(**dict(r)) for r in rows]

    def mark_skipped(self, track_id: int, note: str) -> None:
        self.conn.execute("DELETE FROM candidates WHERE track_id = ?", (track_id,))
        self.conn.execute(
            "UPDATE tracks SET status = ?, note = ? WHERE id = ?", (Status.SKIPPED, note, track_id)
        )
        self._log(track_id, f"Wird nicht geladen: {note}")

    # --- Nach dem Laden --------------------------------------------------
    def find_downloaded(self, artist: str | None, title: str | None, except_id: int) -> int | None:
        """Ist derselbe Song (gleicher Künstler und Titel) schon geladen?"""
        for key in dedup_keys(artist, title):
            row = self.conn.execute(
                "SELECT id FROM tracks WHERE dedup_key = ? AND status = ? AND id != ? ORDER BY id LIMIT 1",
                (key, Status.DOWNLOADED, except_id),
            ).fetchone()
            if row:
                return row["id"]
        return None

    def mark_downloaded(
        self,
        track_id: int,
        file_path: Path,
        artist: str | None = None,
        title: str | None = None,
        album: str | None = None,
        note: str | None = None,
        duration: int | None = None,
    ) -> None:
        """Als geladen markieren. Angegebene Songinfos ersetzen die bisher geratenen."""
        self.conn.execute(
            """UPDATE tracks SET status = ?, file_path = ?, note = ?,
                   artist = COALESCE(?, artist), title = COALESCE(?, title),
                   album = COALESCE(?, album), dedup_key = COALESCE(?, dedup_key),
                   duration = COALESCE(duration, ?), downloaded_at = ?, file_missing = 0
               WHERE id = ?""",
            (
                Status.DOWNLOADED,
                str(file_path),
                note,
                artist,
                title,
                album,
                dedup_key(artist, title),
                duration,
                _now(),
                track_id,
            ),
        )
        row = self.track(track_id)
        loaded = _loaded_text(file_path, row.youtube_id if row else None)
        self._log(track_id, f"{note}: „{file_path.name}“" if note else loaded)

    def _log_duplicate(self, track_id: int, duplicate_of: int, reason: str) -> None:
        original = self.track(duplicate_of)
        self._log(track_id, f"Duplikat von „{original.display() if original else '?'}“: {reason}")

    def mark_duplicate(self, track_id: int, duplicate_of: int, reason: str = "") -> None:
        """reason: Leer heißt gleicher Name, erst beim Laden mit den genauen Angaben bemerkt."""
        reason = reason or SAME_NAME
        self.conn.execute(
            "UPDATE tracks SET status = ?, duplicate_of = ?, note = ? WHERE id = ?",
            (Status.DUPLICATE, duplicate_of, reason, track_id),
        )
        self._log_duplicate(track_id, duplicate_of, reason)
        # Songs, die bisher auf diesen verwiesen haben, zeigen jetzt auf das Original.
        self.conn.execute(
            "UPDATE tracks SET duplicate_of = ? WHERE duplicate_of = ?", (duplicate_of, track_id)
        )

    def mark_failed(self, track_id: int, error: str) -> None:
        self.conn.execute(
            "UPDATE tracks SET status = ?, note = ?, attempts = attempts + 1 WHERE id = ?",
            (Status.FAILED, error, track_id),
        )
        self._log_state(track_id, f"Fehlgeschlagen: {error}")

    def give_up_video(self, track_id: int) -> int | None:
        """Das Video eines Songs ist nicht ladbar. Gibt es ein Duplikat, springt es ein.

        Rückgabe: ID des Duplikats. Bei None bleibt der Song fehlgeschlagen, und beim Abgleich
        wird Ersatz gesucht.
        """
        self.conn.execute(
            "INSERT OR IGNORE INTO dead_videos SELECT youtube_id FROM tracks "
            "WHERE id = ? AND youtube_id IS NOT NULL",
            (track_id,),
        )
        gone = self.track(track_id)
        if gone and gone.youtube_id:
            self._log(track_id, f"Video aufgegeben: youtu.be/{gone.youtube_id}")
        # Duplikate mit eigenem Video zuerst; die anderen (z. B. von Deezer) werden erst gesucht.
        row = self.conn.execute(
            "SELECT id FROM tracks WHERE duplicate_of = ? AND status = ? "
            "AND (youtube_id IS NULL OR youtube_id NOT IN (SELECT youtube_id FROM dead_videos)) "
            "ORDER BY youtube_id IS NULL, id LIMIT 1",
            (track_id, Status.DUPLICATE),
        ).fetchone()
        if not row:
            return None
        new_id = row["id"]
        self.conn.execute(
            "UPDATE tracks SET status = ?, duplicate_of = NULL, note = NULL WHERE id = ?", (Status.NEW, new_id)
        )
        self._log(new_id, f"Springt ein für „{gone.display() if gone else '?'}“, dessen Video es nicht mehr gibt")
        self.mark_duplicate(track_id, new_id, "Video nicht mehr verfügbar, dafür wird dieser Eintrag geladen")
        return new_id

    def reset_failed(self) -> int:
        """Alle fehlgeschlagenen Songs mit ihrem ursprünglichen Video wieder freigeben."""
        for row in self.tracks(status=Status.FAILED):
            self._log(row.id, "Neuer Versuch, von dir angefordert")
        self.conn.execute(
            "DELETE FROM dead_videos WHERE youtube_id IN (SELECT youtube_id FROM tracks WHERE status = ?)",
            (Status.FAILED,),
        )
        return self.conn.execute(
            "UPDATE tracks SET status = ?, attempts = 0, note = NULL WHERE status = ?", (Status.NEW, Status.FAILED)
        ).rowcount

    # --- Künstler und Titel korrigieren ----------------------------------
    def unchecked_names(self) -> list[TrackRow]:
        """Geladene Songs, deren Name aus einem Videotitel stammt und noch nicht geprüft ist."""
        rows = self.conn.execute(
            f"SELECT {_ROW_COLUMNS} FROM tracks WHERE status = ? AND name_checked = 0 "
            "AND deezer_id IS NULL AND artist IS NOT NULL AND title IS NOT NULL ORDER BY id",
            (Status.DOWNLOADED,),
        )
        return [TrackRow(**dict(r)) for r in rows]

    def confirm_name(self, track_id: int) -> None:
        self.conn.execute("DELETE FROM name_suggestions WHERE track_id = ?", (track_id,))
        self.conn.execute("UPDATE tracks SET name_checked = 1 WHERE id = ?", (track_id,))

    def suggest_name(self, track_id: int, artist: str, title: str) -> None:
        self.conn.execute(
            "INSERT OR REPLACE INTO name_suggestions VALUES (?, ?, ?)", (track_id, artist, title)
        )
        self.conn.execute("UPDATE tracks SET name_checked = 1 WHERE id = ?", (track_id,))

    def name_suggestions(self) -> list[tuple[TrackRow, str, str]]:
        """Offene Vorschläge: (Song, neuer Künstler, neuer Titel)."""
        rows = self.conn.execute(
            "SELECT track_id, artist, title FROM name_suggestions "
            "WHERE track_id IN (SELECT id FROM tracks WHERE status = ?) ORDER BY track_id",
            (Status.DOWNLOADED,),
        ).fetchall()
        return [(row, r["artist"], r["title"]) for r in rows if (row := self.track(r["track_id"]))]

    def rename(self, track_id: int, file_path: Path, artist: str, title: str) -> None:
        before = self.track(track_id)
        if before:
            self._log(track_id, f"Umbenannt von „{before.display()}“ in „{artist} - {title}“")
        self.conn.execute(
            "UPDATE tracks SET artist = ?, title = ?, dedup_key = ?, file_path = ? WHERE id = ?",
            (artist, title, dedup_key(artist, title), str(file_path), track_id),
        )
        self.confirm_name(track_id)

    # --- Eintrag für Eintrag ----------------------------------------------
    def request_load(self, track_id: int) -> None:
        """Einen aussortierten, fehlgeschlagenen oder gelöschten Song doch laden."""
        row = self.track(track_id)
        if row is None:
            return
        self._log(track_id, "Von dir angefordert: wird beim nächsten Holen geladen")
        self.conn.execute("DELETE FROM dead_videos WHERE youtube_id = ?", (row.youtube_id,))
        self.conn.execute(
            """UPDATE tracks SET status = ?, duplicate_of = NULL, note = NULL, attempts = 0,
                   file_path = NULL, file_missing = 0, keep_separate = MAX(keep_separate, ?)
               WHERE id = ?""",
            (Status.NEW, int(row.status == Status.DUPLICATE), track_id),
        )

    def set_file_missing(self, track_id: int, file_path: str) -> None:
        self.conn.execute("UPDATE tracks SET file_missing = 1 WHERE id = ?", (track_id,))
        self._log(track_id, f"Datei nicht mehr gefunden: „{Path(file_path).name}“")

    def set_file_found(self, track_id: int, file_path: Path) -> None:
        self.conn.execute(
            "UPDATE tracks SET file_missing = 0, file_path = ? WHERE id = ?", (str(file_path), track_id)
        )
        self._log(track_id, f"Datei wiedergefunden: „{file_path.name}“")

    def count_missing_files(self) -> int:
        return self.conn.execute(
            "SELECT COUNT(*) FROM tracks WHERE status = ? AND file_missing = 1", (Status.DOWNLOADED,)
        ).fetchone()[0]

    def duplicates_of(self, track_id: int) -> list[TrackRow]:
        rows = self.conn.execute(
            f"SELECT {_ROW_COLUMNS} FROM tracks WHERE duplicate_of = ? ORDER BY id", (track_id,)
        )
        return [TrackRow(**dict(r)) for r in rows]

    def known_files(self) -> set[str]:
        rows = self.conn.execute("SELECT file_path FROM tracks WHERE file_path IS NOT NULL")
        return {r["file_path"] for r in rows}

    # --- Merker pro Quelle (z. B. letzte Telegram-Nachricht) -------------
    def get_cursor(self, source: Source | str) -> str | None:
        row = self.conn.execute("SELECT value FROM cursors WHERE source = ?", (source,)).fetchone()
        return row["value"] if row else None

    def set_cursor(self, source: Source | str, value: str) -> None:
        self.conn.execute(
            "INSERT INTO cursors (source, value) VALUES (?, ?) "
            "ON CONFLICT(source) DO UPDATE SET value = excluded.value",
            (source, value),
        )

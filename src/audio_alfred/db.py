"""SQLite-Datenbank: welche Songs erfasst sind und in welchem Zustand."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path

from .models import Source, Status, Track
from .text import dedup_key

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
    UNIQUE (source, source_id)
);
CREATE INDEX IF NOT EXISTS idx_tracks_youtube ON tracks(youtube_id);
CREATE INDEX IF NOT EXISTS idx_tracks_dedup ON tracks(dedup_key);
CREATE INDEX IF NOT EXISTS idx_tracks_status ON tracks(status);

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

    def display(self) -> str:
        if self.artist and self.title:
            return f"{self.artist} - {self.title}"
        return self.title or (f"YouTube {self.youtube_id}" if self.youtube_id else self.raw or "?")


class Database:
    def __init__(self, path: Path | str):
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        # isolation_level=None: Transaktionen steuern wir selbst (begin/commit/rollback).
        self.conn = sqlite3.connect(str(path), isolation_level=None)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.executescript(SCHEMA)

    def close(self) -> None:
        self.conn.close()

    # --- Transaktionen -------------------------------------------------
    def begin(self) -> None:
        self.conn.execute("BEGIN")

    def commit(self) -> None:
        self.conn.execute("COMMIT")

    def rollback(self) -> None:
        self.conn.execute("ROLLBACK")

    # --- Songs ---------------------------------------------------------
    def _find_duplicate(self, track: Track, key: str | None) -> int | None:
        if track.youtube_id:
            row = self.conn.execute(
                "SELECT id FROM tracks WHERE youtube_id = ? AND duplicate_of IS NULL "
                "ORDER BY id LIMIT 1",
                (track.youtube_id,),
            ).fetchone()
            if row:
                return row["id"]
        if track.deezer_id:
            row = self.conn.execute(
                "SELECT id FROM tracks WHERE deezer_id = ? AND duplicate_of IS NULL "
                "ORDER BY id LIMIT 1",
                (track.deezer_id,),
            ).fetchone()
            if row:
                return row["id"]
        if key:
            row = self.conn.execute(
                "SELECT id FROM tracks WHERE dedup_key = ? AND duplicate_of IS NULL "
                "AND status NOT IN (?, ?) ORDER BY id LIMIT 1",
                (key, Status.SKIPPED, Status.REVIEW),
            ).fetchone()
            if row:
                return row["id"]
        return None

    def add_track(self, track: Track) -> AddResult:
        exists = self.conn.execute(
            "SELECT 1 FROM tracks WHERE source = ? AND source_id = ?",
            (track.source, track.source_id),
        ).fetchone()
        if exists:
            return AddResult.KNOWN

        key = dedup_key(track.artist, track.title)
        duplicate_of = None
        status = track.status or Status.NEW
        if status == Status.NEW:
            duplicate_of = self._find_duplicate(track, key)
            if duplicate_of is not None:
                status = Status.DUPLICATE

        self.conn.execute(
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
                datetime.now(UTC).isoformat(timespec="seconds"),
                key,
                status,
                duplicate_of,
                track.note,
            ),
        )
        return AddResult(status) if status != Status.NEW else AddResult.NEW

    def tracks(
        self,
        source: str | None = None,
        status: str | None = None,
        limit: int | None = None,
    ) -> list[TrackRow]:
        sql = (
            "SELECT id, source, source_id, artist, title, album, youtube_id, status, added_at, "
            "first_seen, raw, note, duplicate_of FROM tracks WHERE 1=1"
        )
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

    def counts(self) -> dict[tuple[str, str], int]:
        rows = self.conn.execute(
            "SELECT source, status, COUNT(*) AS n FROM tracks GROUP BY source, status"
        )
        return {(r["source"], r["status"]): r["n"] for r in rows}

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

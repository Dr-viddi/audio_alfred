"""Gemeinsame Datentypen."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum


class Source(StrEnum):
    YOUTUBE = "youtube"
    DEEZER = "deezer"
    TELEGRAM = "telegram"
    SHAZAM = "shazam"


SOURCE_LABELS = {
    Source.YOUTUBE: "YouTube „Später ansehen“",
    Source.DEEZER: "Deezer-Favoriten",
    Source.TELEGRAM: "Telegram",
    Source.SHAZAM: "Shazam-CSV",
}


class Status(StrEnum):
    NEW = "new"  # erfasst, noch nichts passiert
    REVIEW = "review"  # braucht deinen Blick (nicht erkannt / unsicher)
    DUPLICATE = "duplicate"  # gleicher Song schon aus anderer Quelle erfasst
    SKIPPED = "skipped"  # bewusst übersprungen (z. B. privates Video)
    DOWNLOADED = "downloaded"  # ab Phase 2
    FAILED = "failed"  # ab Phase 2


STATUS_LABELS = {
    Status.NEW: "neu",
    Status.REVIEW: "prüfen",
    Status.DUPLICATE: "Duplikat",
    Status.SKIPPED: "übersprungen",
    Status.DOWNLOADED: "geladen",
    Status.FAILED: "fehlgeschlagen",
}


@dataclass
class Track:
    """Ein Song, so wie ihn eine Quelle liefert."""

    source: Source
    source_id: str  # eindeutig innerhalb der Quelle
    artist: str | None = None
    title: str | None = None
    album: str | None = None
    duration: int | None = None  # Sekunden
    isrc: str | None = None
    youtube_id: str | None = None
    deezer_id: str | None = None
    cover_url: str | None = None
    added_at: datetime | None = None
    raw: str | None = None  # Originaltext/-link, für die Prüfliste
    # Wenn gesetzt, wird der Song direkt mit diesem Status erfasst.
    status: Status | None = None
    note: str | None = None

    def display(self) -> str:
        if self.artist and self.title:
            return f"{self.artist} - {self.title}"
        if self.title:
            return self.title
        if self.youtube_id:
            return f"YouTube {self.youtube_id}"
        return self.raw or self.source_id

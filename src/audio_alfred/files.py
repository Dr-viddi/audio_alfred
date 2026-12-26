"""Abgleich zwischen Datenbank und Musikordner."""

from __future__ import annotations

import logging
from pathlib import Path

from .db import Database
from .downloader import index_untracked_files
from .models import Status

log = logging.getLogger(__name__)


def check_files(db: Database, music_dir: Path) -> int:
    """Fehlende Dateien vermerken und wieder aufgetauchte übernehmen. Gibt zurück, wie viele fehlen.

    Hier wird nichts geladen oder gelöscht. Hast du eine Datei nur umbenannt, erkennt Alfred sie
    am YouTube-Link in den Tags.
    """
    if not music_dir.is_dir():
        # Laufwerk nicht angeschlossen: Dann fehlen nicht die Songs, sondern der ganze Ordner.
        log.info("Musikordner %s ist nicht da, Dateien werden nicht geprüft", music_dir)
        return db.count_missing_files()

    missing = []
    for row in db.tracks(status=Status.DOWNLOADED):
        path = Path(row.file_path) if row.file_path else None
        if path and path.is_file():
            if row.file_missing:
                db.set_file_found(row.id, path)
        elif path and path.parent.is_dir():
            missing.append(row)

    if missing:
        moved = index_untracked_files(music_dir, db.known_files())
        for row in missing:
            found = moved.pop(row.youtube_id, None) if row.youtube_id else None
            if found:
                db.set_file_found(row.id, found)
            elif not row.file_missing:
                db.set_file_missing(row.id, row.file_path or "")
    return db.count_missing_files()

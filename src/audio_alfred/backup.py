"""Sicherungskopien der Datenbank in data/backups/."""

from __future__ import annotations

import logging
import re
import sqlite3
from datetime import datetime
from pathlib import Path

from .db import Database

log = logging.getLogger(__name__)

KEEP = 10
_NAME = re.compile(r"^alfred-\d{8}-\d{6}-(\d+)\.db$")


def backup_database(db: Database, data_dir: Path, now: datetime | None = None) -> Path | None:
    """Kopie anlegen, wenn sich seit der letzten etwas geändert hat. Die letzten zehn bleiben.

    Die Zahl am Ende des Namens ist der letzte Verlaufseintrag: Läufe ohne Änderung verdrängen
    so keine älteren Sicherungen.
    """
    version = db.last_event_id()
    if version == 0:
        return None
    folder = data_dir / "backups"
    folder.mkdir(parents=True, exist_ok=True)
    existing = sorted(p for p in folder.iterdir() if _NAME.match(p.name))
    if existing and (m := _NAME.match(existing[-1].name)) and int(m.group(1)) == version:
        return None

    stamp = (now or datetime.now()).strftime("%Y%m%d-%H%M%S")
    target = folder / f"alfred-{stamp}-{version}.db"
    part = target.with_suffix(".part")
    copy = sqlite3.connect(part)
    try:
        db.conn.backup(copy)
    finally:
        copy.close()
    part.replace(target)
    for old in [*existing, target][:-KEEP]:
        old.unlink(missing_ok=True)
    return target

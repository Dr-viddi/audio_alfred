"""Songs in der Sammlung umbenennen: Datei, Tags und Datenbank zusammen."""

from __future__ import annotations

import shutil
import tempfile
import time
from pathlib import Path

import mutagen

from .db import Database, TrackRow
from .downloader import find_by_stem, move_into
from .naming import file_stem


class RenameError(Exception):
    pass


def _is_same_file(a: Path, b: Path) -> bool:
    """Unter Windows sind „LEA - x“ und „Lea - x“ dieselbe Datei."""
    return a.exists() and b.exists() and a.samefile(b)


def rename_song(
    db: Database, row: TrackRow, artist: str, title: str, attempts: int = 6, pause: float = 0.3
) -> TrackRow:
    """Künstler und Titel ändern. Klappt ein Schritt nicht, bleibt alles, wie es war."""
    old = Path(row.file_path) if row.file_path else None
    if old is None or not old.is_file():
        raise RenameError("Die Datei liegt nicht mehr im Musikordner.")

    stem = file_stem(artist, title, fallback=row.youtube_id or old.stem)
    other = find_by_stem(old.parent, stem)
    if other and not _is_same_file(other, old):
        stem = f"{stem} [{row.youtube_id or row.id}]"  # ein anderer Song heißt schon so
    target = old.with_name(stem + old.suffix)

    with tempfile.TemporaryDirectory(prefix="audio_alfred_", ignore_cleanup_errors=True) as tmp:
        for attempt in range(attempts):
            copy = Path(tmp) / f"{attempt}{old.suffix}"
            try:
                shutil.copyfile(old, copy)
                _write_names(copy, artist, title)
                move_into(copy, target)
                if not _is_same_file(old, target):
                    try:
                        old.unlink()
                    except OSError:
                        target.unlink()  # sonst läge der Song doppelt im Ordner
                        raise
                break
            except PermissionError as e:  # Windows: Die Datei wird gerade gelesen
                if attempt == attempts - 1:
                    raise RenameError(
                        "Die Datei wird gerade benutzt. Halte den Song an und versuch es noch einmal."
                    ) from e
                time.sleep(pause)
            except (OSError, mutagen.MutagenError, ValueError) as e:
                raise RenameError(f"Die Datei lässt sich nicht ändern: {e}") from e

    db.rename(row.id, target, artist, title)
    updated = db.track(row.id)
    assert updated is not None
    return updated


def _write_names(path: Path, artist: str, title: str) -> None:
    """Nur Künstler und Titel ändern. Album, Cover und YouTube-Link bleiben erhalten."""
    audio = mutagen.File(path, easy=True)
    if audio is None:
        raise ValueError("unbekanntes Format")
    if audio.tags is None:
        audio.add_tags()
    audio["artist"], audio["title"] = [artist], [title]
    audio.save()

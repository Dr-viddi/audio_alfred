"""Verhindert, dass zwei Syncs gleichzeitig laufen (z. B. sync.bat und die Oberfläche)."""

from __future__ import annotations

import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path


class AlreadyRunning(Exception):
    def __init__(self) -> None:
        super().__init__("Es läuft schon ein Sync. Bitte warten, bis er fertig ist.")


@contextmanager
def sync_lock(data_dir: Path) -> Iterator[None]:
    """Sperre über das Betriebssystem: Sie löst sich auch nach einem Absturz von selbst."""
    data_dir.mkdir(parents=True, exist_ok=True)
    with (data_dir / "sync.lock").open("a+b") as f:
        try:
            if sys.platform == "win32":
                import msvcrt

                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as e:
            raise AlreadyRunning from e
        try:
            yield
        finally:
            if sys.platform == "win32":
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)

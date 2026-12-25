"""Erfasste Songs abgleichen und laden. Gemeinsamer Ablauf für Konsole und Oberfläche."""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import Protocol

from .config import Config
from .db import Candidate, Database, TrackRow
from .downloader import MAX_ATTEMPTS, Downloader, Event, Summary
from .matcher import MatchOutcome, MatchSummary, SearchFn, match_all
from .models import Source


class Listener(Protocol):
    """Wird über den Fortschritt informiert."""

    def matching(self, rows: list[TrackRow], replacements: int) -> None: ...
    def matched(
        self, i: int, total: int, row: TrackRow, outcome: MatchOutcome | None, best: Candidate | None
    ) -> None: ...
    def match_done(self, summary: MatchSummary) -> None: ...
    def downloading(self, rows: list[TrackRow]) -> None: ...
    def download_event(self, event: Event) -> None: ...
    def download_done(self, summary: Summary) -> None: ...


def load_songs(
    cfg: Config,
    db: Database,
    search: Callable[[], SearchFn],
    listener: Listener,
    *,
    only: set[Source] | None = None,
    limit: int | None = None,
    sleep: Callable[[float], None] = time.sleep,
    should_stop: Callable[[], bool] = lambda: False,
) -> None:
    """Fehlende Songs bei YouTube Music suchen und laden.

    Stellt sich beim Laden heraus, dass ein Video nicht mehr verfügbar ist, wird noch im
    selben Lauf Ersatz gesucht. Ist auch der Ersatz weg, geht es erst beim nächsten Lauf weiter.
    """

    def match(rows: list[TrackRow], replacements: int) -> None:
        if rows and not should_stop():
            listener.matching(rows, replacements)
            listener.match_done(match_all(db, rows, search(), listener.matched, sleep, should_stop))

    def download(rows: list[TrackRow]) -> Summary:
        if not rows or should_stop():
            return Summary()
        listener.downloading(rows)
        summary = Downloader(cfg, db, sleep).run(rows, listener.download_event, should_stop)
        listener.download_done(summary)
        return summary

    gone = db.pending_replacements(only)[:limit]
    match((gone + db.pending_matches(only))[:limit], len(gone))
    first = download(db.pending_downloads(MAX_ATTEMPTS, only, limit))
    if first.aborted:
        return

    tried = {row.id for row in gone}
    gone = [row for row in db.pending_replacements(only) if row.id not in tried]
    unmatched = [row for row in db.pending_matches(only) if row.id in first.promoted]
    match(gone + unmatched, len(gone))
    again = {row.id for row in gone} | first.promoted
    download([row for row in db.pending_downloads(MAX_ATTEMPTS, only) if row.id in again])

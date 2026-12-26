"""Erfasste Songs abgleichen und laden. Gemeinsamer Ablauf für Konsole und Oberfläche."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Protocol

from .catalog import LookupFn
from .config import Config
from .db import Candidate, Database, TrackRow
from .downloader import MAX_ATTEMPTS, Downloader, Event, Summary
from .matcher import MatchOutcome, MatchSummary, SearchFn, match_all
from .models import Source, Status
from .names import NamesSummary, check_names


BATCH_SIZE = 50  # so viele Songs suchen, dann erst einmal laden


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
    def checking_name(self, i: int, total: int, row: TrackRow) -> None: ...
    def names_done(self, summary: NamesSummary) -> None: ...


def load_songs(
    cfg: Config,
    db: Database,
    search: Callable[[], SearchFn],
    lookup: LookupFn,
    listener: Listener,
    *,
    only: set[Source] | None = None,
    limit: int | None = None,
    sleep: Callable[[float], None] = time.sleep,
    should_stop: Callable[[], bool] = lambda: False,
) -> None:
    """Fehlende Songs bei YouTube Music suchen und laden, vorher und nachher Namen prüfen.

    Gesucht und geladen wird in Portionen, damit auch bei Tausenden Songs bald die ersten da
    sind. limit begrenzt, wie viele Songs dieser Lauf zu laden anfängt.
    """

    def check() -> bool:
        if should_stop() or not db.unchecked_names():
            return True
        summary = check_names(db, lookup, listener.checking_name, sleep, should_stop)
        listener.names_done(summary)
        return summary.error is None

    reachable = check()
    run = _Run(cfg, db, search, lookup, listener, only, limit, sleep, should_stop)
    while not should_stop() and run.next_batch():
        pass
    if reachable:
        check()  # die gerade geladenen


@dataclass
class _Run:
    """Ein Durchgang durch alle offenen Songs, eine Portion nach der anderen."""

    cfg: Config
    db: Database
    search: Callable[[], SearchFn]
    lookup: LookupFn
    listener: Listener
    only: set[Source] | None
    limit: int | None
    sleep: Callable[[float], None]
    should_stop: Callable[[], bool]

    begun: set[int] = field(default_factory=set)  # Songs, die auf das Limit angerechnet sind
    searched: set[int] = field(default_factory=set)  # jeder Song wird pro Lauf einmal gesucht …
    loaded: set[int] = field(default_factory=set)  # … und jedes Video einmal versucht
    can_search: bool = True

    def next_batch(self) -> bool:
        """False, wenn nichts mehr zu tun ist oder YouTube nicht mitspielt."""
        searching = self._to_search()
        if searching:
            self._match(searching)
        loading = self._within_limit(self._ready(), 0)
        self.begun |= {row.id for row in loading}
        aborted = bool(loading) and self._download(loading)
        return not aborted and bool(searching or loading)

    def _ready(self) -> list[TrackRow]:
        pending = self.db.pending_downloads(MAX_ATTEMPTS, self.only)
        return [row for row in pending if row.id not in self.loaded]

    def _to_search(self) -> list[TrackRow]:
        if not self.can_search:
            return []
        rows = self.db.pending_replacements(self.only) + self.db.pending_matches(self.only)
        rows = [row for row in rows if row.id not in self.searched]
        # Nicht mehr suchen, als das Limit noch zu laden erlaubt
        ready = sum(row.id not in self.begun for row in self._ready())
        return self._within_limit(rows, ready)[:BATCH_SIZE]

    def _within_limit(self, rows: list[TrackRow], reserved: int) -> list[TrackRow]:
        """Angefangene Songs werden immer zu Ende gebracht, neue nur bis zum Limit begonnen."""
        if self.limit is None:
            return rows
        free = max(0, self.limit - len(self.begun) - reserved)
        new = [row.id for row in rows if row.id not in self.begun][:free]
        return [row for row in rows if row.id in self.begun or row.id in new]

    def _match(self, rows: list[TrackRow]) -> None:
        replacements = sum(row.status == Status.FAILED for row in rows)
        self.listener.matching(rows, replacements)
        summary = match_all(
            self.db, rows, self.search(), self.listener.matched, self.sleep, self.should_stop, self.lookup
        )
        self.listener.match_done(summary)
        ids = {row.id for row in rows}
        self.searched |= ids
        self.loaded -= ids  # Ersatz gefunden: Das neue Video wurde noch nicht versucht
        self.can_search = not summary.aborted

    def _download(self, rows: list[TrackRow]) -> bool:
        """True, wenn der Lauf hier enden muss."""
        self.listener.downloading(rows)
        loader = Downloader(self.cfg, self.db, self.sleep, self.lookup)
        summary = loader.run(rows, self.listener.download_event, self.should_stop)
        self.listener.download_done(summary)
        self.loaded |= {row.id for row in rows}
        self.begun |= summary.promoted  # springt für einen angefangenen Song ein
        return summary.aborted is not None

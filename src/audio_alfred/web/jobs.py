"""Der Sync als Hintergrundaufgabe, mit Fortschritt und Anhalten."""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import Literal

from ..backup import backup_database
from ..catalog import LookupFn
from ..config import Config
from ..db import Candidate, Database, TrackRow
from ..downloader import Event, Outcome, Summary
from ..files import check_files
from ..lock import sync_lock
from ..matcher import MatchOutcome, MatchSummary, SearchFn
from ..models import SOURCE_LABELS
from ..names import NamesSummary
from ..pipeline import load_songs
from ..sync import run_sync

log = logging.getLogger(__name__)

State = Literal["idle", "collecting", "checking", "matching", "downloading"]


@dataclass(frozen=True)
class Problem:
    subject: str
    message: str


@dataclass(frozen=True)
class Result:
    downloaded: int = 0
    stopped: bool = False
    problems: tuple[Problem, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class Progress:
    state: State = "idle"
    stopping: bool = False
    current: str | None = None
    source: str | None = None  # auf welcher Liste der aktuelle Song steht
    index: int = 0
    total: int = 0
    last_result: Result | None = None


class JobListener:
    """Übersetzt den Ablauf in den Fortschritt, den die Oberfläche anzeigt.

    Einzelne fehlgeschlagene Songs sind kein Problem des Laufs: Sie stehen in einer eigenen
    Liste (GET /api/failed), bis sie geladen oder entschieden sind.
    """

    def __init__(self, update: Callable[..., None], problems: list[Problem]):
        self._update = update
        self._problems = problems
        self._rows: list[TrackRow] = []
        self.downloaded = 0

    def _show(self, state: State, i: int, total: int, row: TrackRow) -> None:
        self._update(state=state, current=row.display(), source=row.source, index=i, total=total)

    def matching(self, rows: list[TrackRow], replacements: int) -> None:
        self._rows = rows
        self._show("matching", 1, len(rows), rows[0])

    def matched(
        self, i: int, total: int, row: TrackRow, outcome: MatchOutcome | None, best: Candidate | None
    ) -> None:
        if i < total:
            self._show("matching", i + 1, total, self._rows[i])

    def match_done(self, summary: MatchSummary) -> None:
        if summary.errors:
            self._problems.append(Problem("YouTube Music", summary.last_error or "keine Antwort"))

    def downloading(self, rows: list[TrackRow]) -> None:
        self._show("downloading", 1, len(rows), rows[0])

    def download_event(self, event: Event) -> None:
        if event.outcome is None:
            self._show("downloading", event.index, event.total, event.row)
        elif event.outcome == Outcome.DOWNLOADED:
            self.downloaded += 1

    def download_done(self, summary: Summary) -> None:
        if summary.aborted:
            self._problems.append(Problem("Vorzeitig beendet", summary.aborted))

    def checking_name(self, i: int, total: int, row: TrackRow) -> None:
        self._show("checking", i, total, row)

    def names_done(self, summary: NamesSummary) -> None:
        if summary.error:
            self._problems.append(Problem("Namen prüfen", summary.error))


class SyncJob:
    """Höchstens ein Sync gleichzeitig. Gelesen wird aus vielen Threads, geändert unter Lock."""

    def __init__(self, load: Callable[[], Config], search: Callable[[], SearchFn], lookup: LookupFn):
        self._load = load
        self._search = search
        self._lookup = lookup
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._progress = Progress()

    @property
    def progress(self) -> Progress:
        return self._progress

    def start(self) -> bool:
        """False, wenn schon ein Sync läuft."""
        with self._lock:
            if self._progress.state != "idle":
                return False
            self._stop.clear()
            self._progress = Progress(state="collecting")
            # daemon: Schließt man das Fenster, endet das Programm sofort. Halbe Songs
            # landen nie im Musikordner, der nächste Lauf macht weiter.
            self._thread = threading.Thread(target=self._run, name="sync", daemon=True)
            self._thread.start()
            return True

    def stop(self) -> None:
        with self._lock:
            if self._progress.state != "idle":
                self._stop.set()
                self._progress = replace(self._progress, stopping=True)

    def wait(self, timeout: float | None = None) -> None:
        if self._thread:
            self._thread.join(timeout)

    def _update(self, **changes) -> None:
        with self._lock:
            self._progress = replace(self._progress, **changes)

    def _run(self) -> None:
        problems: list[Problem] = []
        downloaded = 0
        try:
            cfg = self._load()
            with sync_lock(cfg.data_dir):
                db = Database(cfg.db_path)
                try:
                    downloaded = self._sync(cfg, db, problems)
                finally:
                    db.close()
        except Exception as e:  # Musikordner fehlt, ffmpeg fehlt, anderer Sync läuft …
            log.debug("Sync abgebrochen", exc_info=True)
            problems.append(Problem("Sync", str(e) or type(e).__name__))
        result = Result(downloaded, self._stop.is_set(), tuple(problems))
        with self._lock:
            self._progress = Progress(last_result=result)

    def _sync(self, cfg: Config, db: Database, problems: list[Problem]) -> int:
        stopped = self._stop.is_set
        backup_database(db, cfg.data_dir)
        check_files(db, cfg.music_dir)

        for report in run_sync(cfg, db, should_stop=stopped):
            if report.error:
                problems.append(Problem(SOURCE_LABELS[report.source], report.error))

        listener = JobListener(self._update, problems)
        try:
            load_songs(cfg, db, self._search, self._lookup, listener, sleep=self._sleep, should_stop=stopped)
        except Exception as e:  # z. B. ffmpeg fehlt
            log.debug("Laden abgebrochen", exc_info=True)
            problems.append(Problem("Download", str(e) or type(e).__name__))
        return listener.downloaded

    def _sleep(self, seconds: float) -> None:
        self._stop.wait(seconds)  # „Anhalten“ beendet auch die Pause

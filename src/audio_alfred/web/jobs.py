"""Der Sync als Hintergrundaufgabe, mit Fortschritt und Anhalten."""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import Literal

from ..config import Config
from ..db import Candidate, Database, TrackRow
from ..downloader import MAX_ATTEMPTS, Downloader, Event, Outcome
from ..lock import sync_lock
from ..matcher import MatchOutcome, SearchFn, match_all
from ..models import SOURCE_LABELS
from ..sync import run_sync

log = logging.getLogger(__name__)

State = Literal["idle", "collecting", "matching", "downloading"]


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
    index: int = 0
    total: int = 0
    last_result: Result | None = None


class SyncJob:
    """Höchstens ein Sync gleichzeitig. Gelesen wird aus vielen Threads, geändert unter Lock."""

    def __init__(self, load: Callable[[], Config], search: Callable[[], SearchFn]):
        self._load = load
        self._search = search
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

        for report in run_sync(cfg, db, should_stop=stopped):
            if report.error:
                problems.append(Problem(SOURCE_LABELS[report.source], report.error))

        rows = [] if stopped() else db.pending_matches()
        if rows:
            self._update(state="matching", current=rows[0].display(), index=1, total=len(rows))

            def on_match(i: int, total: int, _row: TrackRow, _o: MatchOutcome | None, _c: Candidate | None) -> None:
                if i < total:
                    self._update(index=i + 1, current=rows[i].display())

            summary = match_all(db, rows, self._search(), on_match, sleep=self._sleep, should_stop=stopped)
            if summary.errors:
                problems.append(Problem("YouTube Music", summary.last_error or "keine Antwort"))

        rows = [] if stopped() else db.pending_downloads(MAX_ATTEMPTS)
        if not rows:
            return 0
        self._update(state="downloading", current=rows[0].display(), index=1, total=len(rows))
        done = 0

        def on_event(e: Event) -> None:
            nonlocal done
            if e.outcome is None:
                self._update(index=e.index, current=e.row.display())
            elif e.outcome == Outcome.DOWNLOADED:
                done += 1
            elif e.outcome == Outcome.FAILED:
                problems.append(Problem(e.row.display(), e.message or "unbekannter Fehler"))

        try:
            loaded = Downloader(cfg, db, sleep=self._sleep).run(rows, on_event, stopped)
        except Exception as e:
            problems.append(Problem("Download", str(e) or type(e).__name__))
            return done
        if loaded.aborted:
            problems.insert(0, Problem("Vorzeitig beendet", loaded.aborted))
        return done

    def _sleep(self, seconds: float) -> None:
        self._stop.wait(seconds)  # „Anhalten“ beendet auch die Pause

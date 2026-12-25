"""Alle Quellen abfragen und neue Songs in die Datenbank übernehmen."""

from __future__ import annotations

import logging
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field

import requests

from .config import Config
from .db import AddResult, Database
from .models import Source, Track
from .net import make_session
from .resolvers import Resolver
from .sources import deezer, shazam, telegram, youtube

log = logging.getLogger(__name__)

SOURCE_ORDER = (Source.YOUTUBE, Source.TELEGRAM, Source.DEEZER, Source.SHAZAM)


@dataclass
class SourceReport:
    source: Source
    seen: int = 0
    results: Counter = field(default_factory=Counter)
    added: list[tuple[AddResult, Track]] = field(default_factory=list)
    error: str | None = None
    disabled: str | None = None
    info: str | None = None

    @property
    def new_total(self) -> int:
        return sum(n for r, n in self.results.items() if r != AddResult.KNOWN)


def _store(db: Database, report: SourceReport, tracks: Iterable[Track]) -> None:
    # Erst alles abholen, dann speichern: Die Datenbank soll nicht auf das Netzwerk warten.
    for track in list(tracks):
        report.seen += 1
        result = db.add_track(track)
        report.results[result] += 1
        if result != AddResult.KNOWN:
            report.added.append((result, track))


def _youtube(cfg: Config, db: Database, _s: requests.Session, report: SourceReport) -> None:
    _store(db, report, youtube.fetch_watch_later(cfg.youtube))


def _deezer(cfg: Config, db: Database, session: requests.Session, report: SourceReport) -> None:
    if not cfg.deezer.user_id:
        report.disabled = "user_id fehlt in config.toml"
        return
    _store(db, report, deezer.fetch_favorites(session, cfg.deezer.user_id))


def _telegram(cfg: Config, db: Database, session: requests.Session, report: SourceReport) -> None:
    if not cfg.telegram.configured:
        report.disabled = "nicht eingerichtet (siehe README)"
        return
    cursor_key = f"telegram:{cfg.telegram.channel}"
    after_id = int(db.get_cursor(cursor_key) or 0)
    messages = telegram.fetch_messages(cfg.telegram, cfg.telegram_session, after_id)
    report.info = f"{len(messages)} neue Nachrichten"
    _store(db, report, telegram.tracks_from_messages(messages, Resolver(session)))
    if messages:
        db.set_cursor(cursor_key, str(max(m.id for m in messages)))


def _shazam(cfg: Config, db: Database, _s: requests.Session, report: SourceReport) -> None:
    folder = cfg.shazam.import_dir
    files = sorted(folder.glob("*.csv")) if folder.exists() else []
    report.info = f"{len(files)} CSV-Datei(en) in {folder}"
    tracks, errors = shazam.import_dir(folder)
    _store(db, report, tracks)
    if errors:
        report.error = "; ".join(errors)


HANDLERS: dict[Source, Callable[[Config, Database, requests.Session, SourceReport], None]] = {
    Source.YOUTUBE: _youtube,
    Source.TELEGRAM: _telegram,
    Source.DEEZER: _deezer,
    Source.SHAZAM: _shazam,
}


def _enabled(cfg: Config, source: Source) -> bool:
    return {
        Source.YOUTUBE: cfg.youtube.enabled,
        Source.DEEZER: cfg.deezer.enabled,
        Source.TELEGRAM: cfg.telegram.enabled,
        Source.SHAZAM: cfg.shazam.enabled,
    }[source]


def run_sync(
    cfg: Config,
    db: Database,
    only: set[Source] | None = None,
    dry_run: bool = False,
    session: requests.Session | None = None,
    should_stop: Callable[[], bool] = lambda: False,
) -> list[SourceReport]:
    """Fragt die Quellen nacheinander ab. Fällt eine aus, laufen die anderen weiter.

    Bei dry_run wird am Ende alles zurückgerollt – die Datenbank bleibt unverändert.
    Sonst wird jede Quelle einzeln gespeichert.
    """
    session = session or make_session()
    reports: list[SourceReport] = []
    if dry_run:
        db.begin()
    try:
        for source in SOURCE_ORDER:
            if should_stop():
                break
            if only and source not in only:
                continue
            report = SourceReport(source)
            reports.append(report)
            if not _enabled(cfg, source):
                report.disabled = "in config.toml ausgeschaltet"
                continue
            db.conn.execute("SAVEPOINT source")  # ohne offene Transaktion speichert RELEASE sofort
            try:
                HANDLERS[source](cfg, db, session, report)
                db.conn.execute("RELEASE SAVEPOINT source")
            except Exception as e:  # eine kaputte Quelle soll den Rest nicht stoppen
                log.debug("Fehler bei %s", source, exc_info=True)
                db.conn.execute("ROLLBACK TO SAVEPOINT source")
                db.conn.execute("RELEASE SAVEPOINT source")
                report.error = str(e) or e.__class__.__name__
                report.results.clear()
                report.added.clear()
                report.seen = 0
    finally:
        if db.conn.in_transaction:  # Probelauf oder Abbruch mitten in einer Quelle
            db.rollback()
    return reports

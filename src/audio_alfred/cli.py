"""Befehle: alfred gui | sync | review | check | status | list | export | telegram-login"""

from __future__ import annotations

import argparse
import csv
import logging
import sys
from pathlib import Path

from . import __version__
from .backup import backup_database
from .catalog import deezer_lookup
from .config import DEFAULT_CONFIG_NAME, Config, ConfigError, load_config
from .db import AddResult, Candidate, Database, TrackRow
from .downloader import MAX_ATTEMPTS, Event, Outcome, SetupError, Summary
from .files import check_files
from .lock import sync_lock
from .matcher import MatchOutcome, MatchSummary, ytmusic_search
from .models import SOURCE_LABELS, STATUS_LABELS, Source, Status
from .names import NamesSummary
from .net import make_session
from .pipeline import load_songs
from .sync import SourceReport, run_sync

MAX_LISTED = 40

RESULT_MARK = {
    AddResult.NEW: ("+", None),
    AddResult.DUPLICATE: ("=", "Duplikat"),
    AddResult.REVIEW: ("?", "prüfen"),
    AddResult.SKIPPED: ("-", "übersprungen"),
}


SHORT_LABELS = {
    Source.YOUTUBE: "YouTube",
    Source.DEEZER: "Deezer",
    Source.TELEGRAM: "Telegram",
    Source.SHAZAM: "Shazam",
}


def _status_label(status: str) -> str:
    try:
        return STATUS_LABELS[Status(status)]
    except ValueError:
        return status


# --- Befehle -------------------------------------------------------------


def cmd_sync(cfg: Config, args: argparse.Namespace) -> int:
    if not args.dry_run:
        with sync_lock(cfg.data_dir):
            return _sync(cfg, args)
    return _sync(cfg, args)


def _sync(cfg: Config, args: argparse.Namespace) -> int:
    only = {Source(s) for s in args.only} if args.only else None
    db = Database(cfg.db_path)
    try:
        if not args.dry_run:
            backup_database(db, cfg.data_dir)
            if missing := check_files(db, cfg.music_dir):
                print(f"Achtung: {missing} geladene Dateien fehlen in {cfg.music_dir}. Mehr dazu in Alfred.bat.")
        print("Sammle Songs …" + ("  (Probelauf, es wird nichts gespeichert)" if args.dry_run else ""))
        reports = run_sync(cfg, db, only=only, dry_run=args.dry_run)
        ok = _print_reports(reports, args.verbose, args.dry_run)

        if args.dry_run:
            fresh = [t for r in reports for res, t in r.added if res == AddResult.NEW]
            open_songs = sum(
                len(rows)
                for rows in (
                    db.pending_downloads(MAX_ATTEMPTS, only),
                    db.pending_matches(only),
                    db.pending_replacements(only),
                )
            )
            print(
                "Probelauf: Es wurde nichts gespeichert. "
                f"Ein echter Lauf würde bis zu {open_songs + len(fresh)} Songs laden."
            )
            return 0 if ok else 1

        if not args.no_download:
            ok = _load(cfg, db, args, only) and ok
        waiting = len(db.tracks(status=Status.REVIEW))
        if waiting:
            print(f"{waiting} Songs warten auf deine Entscheidung: uv run alfred review")
        return 0 if ok else 1
    finally:
        db.close()


class ConsoleListener:
    """Schreibt den Fortschritt von Abgleich und Download in die Konsole."""

    def __init__(self, music_dir: Path):
        self.music_dir = music_dir
        self.ok = True
        self.idle = True
        self._open_line = False

    def matching(self, rows: list[TrackRow], replacements: int) -> None:
        self.idle = False
        extra = f", davon {replacements} Ersatz für nicht mehr verfügbare Videos" if replacements else ""
        print(
            f"\nSuche {len(rows)} Songs bei YouTube Music{extra} …  "
            "(Abbrechen mit Strg+C, der Stand bleibt erhalten)"
        )

    def matched(
        self, i: int, total: int, row: TrackRow, outcome: MatchOutcome | None, best: Candidate | None
    ) -> None:
        text = {
            MatchOutcome.MATCHED: "gefunden",
            MatchOutcome.DUPLICATE: "= Duplikat",
            MatchOutcome.REVIEW: "? unsicher, kommt auf die Prüfliste",
            None: "FEHLER bei der Suche, nächster Versuch beim nächsten Lauf",
        }[outcome]
        print(f"  [{i}/{total}] {row.display()} … {text}")

    def match_done(self, summary: MatchSummary) -> None:
        print(
            f"Abgleich: {summary.get(MatchOutcome.MATCHED)} gefunden · "
            f"{summary.get(MatchOutcome.DUPLICATE)} Duplikate · {summary.get(MatchOutcome.REVIEW)} unsicher"
        )
        if summary.errors:
            self.ok = False
            stopped = "Abgleich vorzeitig beendet. " if summary.aborted else ""
            print(f"{stopped}YouTube Music hat nicht richtig geantwortet: {summary.last_error}")
            print("Beim nächsten Lauf geht es weiter. Bleibt der Fehler, update.bat ausführen.")

    def downloading(self, rows: list[TrackRow]) -> None:
        self.idle = False
        print(
            f"\nLade {len(rows)} Songs nach {self.music_dir} …  "
            "(Abbrechen mit Strg+C, der Stand bleibt erhalten)"
        )

    def download_event(self, event: Event) -> None:
        if event.outcome is None:
            print(f"  [{event.index}/{event.total}] {event.row.display()} … ", end="", flush=True)
            self._open_line = True
            return
        self._open_line = False
        match event.outcome:
            case Outcome.DOWNLOADED:
                size = event.path.stat().st_size / 1_000_000
                print(f"OK ({event.path.suffix[1:]}, {size:.1f} MB)")
            case Outcome.EXISTS:
                print("OK (war schon da)")
            case Outcome.DUPLICATE:
                print("= Duplikat, übersprungen")
            case Outcome.FAILED:
                print(f"FEHLER: {event.message}")

    def download_done(self, summary: Summary) -> None:
        self.close_line()
        print(
            f"\nFertig: {summary.get(Outcome.DOWNLOADED)} geladen · {summary.get(Outcome.EXISTS)} schon da · "
            f"{summary.get(Outcome.DUPLICATE)} Duplikate · {summary.get(Outcome.FAILED)} fehlgeschlagen"
        )
        if summary.aborted:
            self.ok = False
            print(f"Vorzeitig beendet: {summary.aborted}")

    def checking_name(self, i: int, total: int, row: TrackRow) -> None:
        self.idle = False
        if i == 1:
            print()
        print(f"\rPrüfe Künstler und Titel: {i} von {total}", end="", flush=True)
        self._open_line = True

    def names_done(self, summary: NamesSummary) -> None:
        self.close_line()
        if summary.error:
            print(f"Namen nicht vollständig geprüft. {summary.error}")
        if summary.suspicious:
            print(f"{summary.suspicious} Namen sehen vertauscht aus. Korrigieren in der Oberfläche: Alfred.bat")

    def close_line(self) -> None:
        if self._open_line:
            print()
            self._open_line = False


def _load(cfg: Config, db: Database, args: argparse.Namespace, only: set[Source] | None) -> bool:
    if args.retry_failed:
        db.reset_failed()
    listener = ConsoleListener(cfg.music_dir)
    try:
        load_songs(
            cfg, db, ytmusic_search, deezer_lookup(make_session()), listener, only=only, limit=args.limit
        )
    finally:
        listener.close_line()
    if listener.idle:
        print("\nNichts zu laden.")
    failed = len(db.tracks(status=Status.FAILED))
    if failed:
        print(f"{failed} Songs konnten nicht geladen werden. Gründe: uv run alfred list --status failed")
    return listener.ok and not failed


def _print_reports(reports: list[SourceReport], verbose: bool, dry_run: bool) -> bool:
    """Ergebnis je Quelle ausgeben. False, wenn eine Quelle einen Fehler hatte."""
    width = max(len(SOURCE_LABELS[r.source]) for r in reports) if reports else 0
    indent = " " * (width + 6)

    def fmt_error(msg: str) -> str:
        return msg.removeprefix("ERROR: ").replace("\n", "\n" + indent)

    totals: dict[AddResult, int] = {}
    errors = 0
    for r in reports:
        label = SOURCE_LABELS[r.source].ljust(width)
        if r.disabled:
            print(f"  {label}  – {r.disabled}")
            continue
        parts = []
        if r.info:
            parts.append(r.info)
        if r.error and not r.seen:
            errors += 1
            print(f"  {label}  FEHLER: {fmt_error(r.error)}")
            continue
        parts.append(f"{r.seen} gefunden")
        new = r.results.get(AddResult.NEW, 0)
        extra = [
            f"{n} {RESULT_MARK[res][1]}"
            for res, n in r.results.items()
            if res not in (AddResult.NEW, AddResult.KNOWN) and n
        ]
        parts.append(f"{new} neu" + (f" ({', '.join(extra)})" if extra else ""))
        print(f"  {label}  " + " · ".join(parts))
        if r.error:
            errors += 1
            print(f"  {' ' * width}  Achtung: {fmt_error(r.error)}")
        for res, n in r.results.items():
            totals[res] = totals.get(res, 0) + n

    added = [(r.source, res, t) for r in reports for res, t in r.added]
    if added:
        print("\nNeu erfasst:")
        shown = added if verbose else added[:MAX_LISTED]
        for source, res, track in shown:
            mark, word = RESULT_MARK[res]
            note = f"  ({word}{': ' + track.note if track.note else ''})" if word else ""
            print(f"  {mark} [{SHORT_LABELS[source]}] {track.display()}{note}")
        if len(added) > len(shown):
            command = "sync --dry-run -v" if dry_run else "list"
            print(f"  … und {len(added) - len(shown)} weitere (alle anzeigen: uv run alfred {command})")

    print(
        f"\nGesamt: {totals.get(AddResult.NEW, 0)} neu · "
        f"{totals.get(AddResult.DUPLICATE, 0)} Duplikate · "
        f"{totals.get(AddResult.REVIEW, 0)} zur Prüfung · "
        f"{totals.get(AddResult.SKIPPED, 0)} übersprungen"
    )
    return not errors


def cmd_review(cfg: Config, args: argparse.Namespace) -> int:
    from .review import review_all

    db = Database(cfg.db_path)
    try:
        rows = db.tracks(status=Status.REVIEW)
        if not rows:
            print("Die Prüfliste ist leer.")
            return 0
        chosen = review_all(db, rows, ytmusic_search())
        left = len(db.tracks(status=Status.REVIEW))
    finally:
        db.close()
    print(f"\n{chosen} Songs zugeordnet, {left} noch offen." + (" Laden mit: uv run alfred sync" if chosen else ""))
    return 0


def cmd_gui(args: argparse.Namespace) -> int:
    from .web.server import run

    return run(Path(args.config), args.port, not args.no_browser)


def cmd_check(cfg: Config, args: argparse.Namespace) -> int:
    from .check import run_checks

    results = run_checks(cfg, make_session())
    width = max(len(r.name) for r in results)
    for r in results:
        mark = {True: "OK    ", False: "FEHLT ", None: "-     "}[r.ok]
        print(f"  {mark} {r.name.ljust(width)}  " + r.message.replace("\n", "\n" + " " * (width + 11)))
    if any(r.ok is False for r in results):
        print("\nBitte die Punkte mit FEHLT beheben. Quellen, die du nicht nutzt, kannst du ignorieren.")
        return 1
    print("\nAlles bereit. Weiter mit: uv run alfred sync --dry-run")
    return 0


def cmd_status(cfg: Config, args: argparse.Namespace) -> int:
    if not cfg.db_path.exists():
        print("Noch keine Daten. Zuerst ausführen: alfred sync")
        return 0
    db = Database(cfg.db_path)
    try:
        counts = db.counts()
    finally:
        db.close()
    statuses = [s for s in Status if any(st == s for (_, st) in counts)]
    sources = [s for s in Source if any(src == s for (src, _) in counts)]
    if not sources:
        print("Noch keine Songs erfasst.")
        return 0
    width = max(len(SOURCE_LABELS[s]) for s in sources + [Source.YOUTUBE])
    cols = [STATUS_LABELS[s] for s in statuses] + ["gesamt"]
    print("Quelle".ljust(width) + "".join(c.rjust(max(len(c), 6) + 2) for c in cols))
    grand = {s: 0 for s in statuses}
    for src in sources:
        row = SOURCE_LABELS[src].ljust(width)
        total = 0
        for st, col in zip(statuses, cols):
            n = counts.get((src, st), 0)
            grand[st] += n
            total += n
            row += str(n).rjust(max(len(col), 6) + 2)
        row += str(total).rjust(max(len("gesamt"), 6) + 2)
        print(row)
    row = "Summe".ljust(width)
    for st, col in zip(statuses, cols):
        row += str(grand[st]).rjust(max(len(col), 6) + 2)
    row += str(sum(grand.values())).rjust(8)
    print(row)
    return 0


def cmd_list(cfg: Config, args: argparse.Namespace) -> int:
    if not cfg.db_path.exists():
        print("Noch keine Daten. Zuerst ausführen: alfred sync")
        return 0
    db = Database(cfg.db_path)
    try:
        rows = db.tracks(source=args.source, status=args.status, limit=args.limit)
    finally:
        db.close()
    for r in rows:
        note = f"  ({r.note})" if r.note else ""
        dup = f"  (wie #{r.duplicate_of})" if r.duplicate_of else ""
        if r.status == Status.FAILED and r.youtube_id:
            note += f"  https://youtu.be/{r.youtube_id}"
        print(f"#{r.id:<5} {r.source:<8} {_status_label(r.status):<13} {r.display()}{dup}{note}")
    print(f"{len(rows)} Einträge")
    return 0


EXPORT_COLUMNS = (
    "Nr",
    "Zustand",
    "Künstler",
    "Titel",
    "Album",
    "Länge",
    "Quelle",
    "YouTube-Link",
    "Datei",
    "Hinweis",
    "Duplikat von Nr",
    "Original",
    "Erfasst am",
    "Geladen am",
)


def _excel_safe(value: object) -> object:
    """Excel hält Text, der mit =, +, - oder @ beginnt, für eine Formel („#NAME?“)."""
    return f"'{value}" if isinstance(value, str) and value.startswith(("=", "+", "-", "@")) else value


def cmd_export(cfg: Config, args: argparse.Namespace) -> int:
    if not cfg.db_path.exists():
        print("Noch keine Daten. Zuerst ausführen: alfred sync")
        return 0
    db = Database(cfg.db_path)
    try:
        rows = db.tracks()
    finally:
        db.close()
    out = Path(args.file)
    # Semikolon und BOM, damit Excel (deutsch) die Datei direkt richtig öffnet.
    with out.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(EXPORT_COLUMNS)
        for r in rows:
            values = (
                r.id,
                _status_label(r.status),
                r.artist,
                r.title,
                r.album,
                f"{r.duration // 60}:{r.duration % 60:02d}" if r.duration else None,
                SHORT_LABELS[Source(r.source)],
                f"https://youtu.be/{r.youtube_id}" if r.youtube_id else None,
                r.file_path,
                r.note,
                r.duplicate_of,
                r.raw,
                r.first_seen[:10],
                (r.downloaded_at or "")[:10],
            )
            w.writerow([_excel_safe(v) for v in values])
    print(f"{len(rows)} Songs exportiert nach {out}. Die Datei zeigt den Stand von jetzt und ändert sich nicht mehr.")
    return 0


def cmd_telegram_login(cfg: Config, args: argparse.Namespace) -> int:
    from .sources import telegram

    print("Anmeldung bei Telegram. Telefonnummer im Format +49…, dann den Code aus der Telegram-App.")
    name = telegram.login(cfg.telegram, cfg.telegram_session)
    print(f"Angemeldet als {name}. Die Sitzung liegt in {cfg.telegram_session}.session – nicht weitergeben!")
    if cfg.telegram.channel:
        print(f"Chat „{cfg.telegram.channel}“ gefunden.")
    return 0


# --- Einstieg --------------------------------------------------------------


def _positive_int(value: str) -> int:
    n = int(value)
    if n < 1:
        raise argparse.ArgumentTypeError("muss mindestens 1 sein")
    return n


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="alfred", description="Lieblingsmusik lokal sammeln.")
    p.add_argument("--version", action="version", version=f"audio_alfred {__version__}")
    p.add_argument(
        "-c", "--config", default=DEFAULT_CONFIG_NAME, help="Pfad zur config.toml (Standard: ./config.toml)"
    )
    p.add_argument("-v", "--verbose", action="store_true", help="mehr Details ausgeben")
    # -v soll auch hinter dem Befehl funktionieren (alfred sync -v).
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("-v", "--verbose", action="store_true", default=argparse.SUPPRESS, help=argparse.SUPPRESS)
    sub = p.add_subparsers(dest="command", required=True)

    g = sub.add_parser("gui", parents=[common], help="grafische Oberfläche im Browser öffnen")
    g.add_argument("--port", type=_positive_int, default=8420)
    g.add_argument("--no-browser", action="store_true", help="nur starten, Browser nicht öffnen")
    g.set_defaults(func=None)

    s = sub.add_parser("sync", parents=[common], help="neue Songs aus allen Quellen erfassen und laden")
    s.add_argument("--dry-run", action="store_true", help="nur anzeigen, nichts speichern")
    s.add_argument(
        "--only", nargs="+", choices=[x.value for x in Source], metavar="QUELLE",
        help="nur diese Quellen: youtube, deezer, telegram, shazam",
    )
    s.add_argument("--no-download", action="store_true", help="nur erfassen, nichts laden")
    s.add_argument("--limit", type=_positive_int, metavar="N", help="höchstens N Songs laden")
    s.add_argument("--retry-failed", action="store_true", help="auch endgültig fehlgeschlagene Songs neu versuchen")
    s.set_defaults(func=cmd_sync)

    sub.add_parser("review", parents=[common], help="unsichere Songs von Hand zuordnen").set_defaults(func=cmd_review)
    sub.add_parser("check", parents=[common], help="prüfen, ob alles eingerichtet ist").set_defaults(func=cmd_check)
    sub.add_parser("status", parents=[common], help="Übersicht nach Quelle und Zustand").set_defaults(func=cmd_status)

    ls = sub.add_parser("list", parents=[common], help="erfasste Songs auflisten")
    ls.add_argument("--source", choices=[x.value for x in Source])
    ls.add_argument("--status", choices=[x.value for x in Status])
    ls.add_argument("--limit", type=int)
    ls.set_defaults(func=cmd_list)

    ex = sub.add_parser("export", parents=[common], help="alle Songs als CSV exportieren (für Excel)")
    ex.add_argument("file", help="Zieldatei, z. B. songs.csv")
    ex.set_defaults(func=cmd_export)

    sub.add_parser("telegram-login", parents=[common], help="einmalige Anmeldung bei Telegram").set_defaults(
        func=cmd_telegram_login
    )
    return p


def main(argv: list[str] | None = None) -> int:
    # Windows-Konsole: Sonderzeichen ersetzen statt abzustürzen.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")

    args = build_parser().parse_args(argv)
    # Nur unsere eigenen Meldungen ausführlich, nicht die der Bibliotheken.
    logging.basicConfig(level=logging.WARNING, format="  ! %(message)s")
    logging.getLogger("audio_alfred").setLevel(logging.DEBUG if args.verbose else logging.WARNING)
    logging.getLogger("telethon").setLevel(logging.ERROR)
    try:
        if args.command == "gui":  # legt config.toml beim ersten Start selbst an
            return cmd_gui(args)
        cfg = load_config(Path(args.config))
        return args.func(cfg, args)
    except ConfigError as e:
        print(f"Konfigurationsfehler: {e}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("\nAbgebrochen. Beim nächsten Lauf geht es weiter.", file=sys.stderr)
        return 130
    except SetupError as e:
        print(f"Es fehlt noch etwas: {e}", file=sys.stderr)
        return 2
    except Exception as e:
        if args.verbose:
            raise
        print(f"Fehler: {e}", file=sys.stderr)
        return 1

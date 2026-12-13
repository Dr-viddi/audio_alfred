"""Befehle: alfred sync | status | list | export | telegram-login"""

from __future__ import annotations

import argparse
import csv
import logging
import sys
from pathlib import Path

from . import __version__
from .config import DEFAULT_CONFIG_NAME, Config, ConfigError, load_config
from .db import AddResult, Database
from .models import SOURCE_LABELS, STATUS_LABELS, Source, Status
from .sync import run_sync

MAX_LISTED = 40

RESULT_MARK = {
    AddResult.NEW: ("+", None),
    AddResult.DUPLICATE: ("=", "Duplikat"),
    AddResult.REVIEW: ("?", "prüfen"),
    AddResult.SKIPPED: ("-", "übersprungen"),
}


def _label(source: str) -> str:
    try:
        return SOURCE_LABELS[Source(source)]
    except ValueError:
        return source


def _status_label(status: str) -> str:
    try:
        return STATUS_LABELS[Status(status)]
    except ValueError:
        return status


# --- Befehle -------------------------------------------------------------


def cmd_sync(cfg: Config, args: argparse.Namespace) -> int:
    only = {Source(s) for s in args.only} if args.only else None
    db = Database(cfg.db_path)
    try:
        print("Sammle Songs …" + ("  (Probelauf, es wird nichts gespeichert)" if args.dry_run else ""))
        reports = run_sync(cfg, db, only=only, dry_run=args.dry_run)
    finally:
        db.close()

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
            print(f"  {label}  ✗ Fehler: {fmt_error(r.error)}")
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
            print(f"  {' ' * width}  ⚠ {fmt_error(r.error)}")
        for res, n in r.results.items():
            totals[res] = totals.get(res, 0) + n

    added = [(r.source, res, t) for r in reports for res, t in r.added]
    if added:
        print("\nNeu erfasst:")
        shown = added if args.verbose else added[:MAX_LISTED]
        for source, res, track in shown:
            mark, word = RESULT_MARK[res]
            note = f"  ({word}{': ' + track.note if track.note else ''})" if word else ""
            print(f"  {mark} [{_label(source)}] {track.display()}{note}")
        if len(added) > len(shown):
            print(f"  … und {len(added) - len(shown)} weitere (alle anzeigen: alfred sync -v)")

    print(
        f"\nGesamt: {totals.get(AddResult.NEW, 0)} neu · "
        f"{totals.get(AddResult.DUPLICATE, 0)} Duplikate · "
        f"{totals.get(AddResult.REVIEW, 0)} zur Prüfung"
    )
    print("Hinweis: Der Download kommt in Phase 2. Bisher werden die Songs nur erfasst.")
    if args.dry_run:
        print("Probelauf: Es wurde nichts gespeichert.")
    return 1 if errors else 0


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
        dup = f"  → #{r.duplicate_of}" if r.duplicate_of else ""
        print(f"#{r.id:<5} {r.source:<8} {_status_label(r.status):<13} {r.display()}{dup}{note}")
    print(f"{len(rows)} Einträge")
    return 0


def cmd_export(cfg: Config, args: argparse.Namespace) -> int:
    if not cfg.db_path.exists():
        print("Noch keine Daten. Zuerst ausführen: alfred sync")
        return 0
    db = Database(cfg.db_path)
    try:
        cur = db.conn.execute("SELECT * FROM tracks ORDER BY id")
        header = [d[0] for d in cur.description]
        rows = cur.fetchall()
    finally:
        db.close()
    out = Path(args.file)
    # Semikolon und BOM, damit Excel (deutsch) die Datei direkt richtig öffnet.
    with out.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(header)
        w.writerows([tuple(r) for r in rows])
    print(f"{len(rows)} Songs exportiert nach {out}")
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


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="alfred", description="Lieblingsmusik lokal sammeln.")
    p.add_argument("--version", action="version", version=f"audio_alfred {__version__}")
    p.add_argument(
        "-c", "--config", default=DEFAULT_CONFIG_NAME, help="Pfad zur config.toml (Standard: ./config.toml)"
    )
    p.add_argument("-v", "--verbose", action="store_true", help="mehr Details ausgeben")
    sub = p.add_subparsers(dest="command", required=True)

    s = sub.add_parser("sync", help="Quellen abfragen und neue Songs erfassen")
    s.add_argument("--dry-run", action="store_true", help="nur anzeigen, nichts speichern")
    s.add_argument(
        "--only", nargs="+", choices=[x.value for x in Source], metavar="QUELLE",
        help="nur diese Quellen: youtube, deezer, telegram, shazam",
    )
    s.set_defaults(func=cmd_sync)

    sub.add_parser("status", help="Übersicht nach Quelle und Zustand").set_defaults(func=cmd_status)

    ls = sub.add_parser("list", help="erfasste Songs auflisten")
    ls.add_argument("--source", choices=[x.value for x in Source])
    ls.add_argument("--status", choices=[x.value for x in Status])
    ls.add_argument("--limit", type=int)
    ls.set_defaults(func=cmd_list)

    ex = sub.add_parser("export", help="alle Songs als CSV exportieren (für Excel)")
    ex.add_argument("file", help="Zieldatei, z. B. songs.csv")
    ex.set_defaults(func=cmd_export)

    sub.add_parser("telegram-login", help="einmalige Anmeldung bei Telegram").set_defaults(
        func=cmd_telegram_login
    )
    return p


def main(argv: list[str] | None = None) -> int:
    # Windows-Konsole: Sonderzeichen ersetzen statt abzustürzen.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")

    args = build_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.WARNING,
        format="  ! %(message)s" if not args.verbose else "%(levelname)s %(name)s: %(message)s",
    )
    if not args.verbose:
        logging.getLogger("telethon").setLevel(logging.ERROR)
    try:
        cfg = load_config(Path(args.config))
        return args.func(cfg, args)
    except ConfigError as e:
        print(f"Konfigurationsfehler: {e}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("\nAbgebrochen.", file=sys.stderr)
        return 130
    except Exception as e:
        if args.verbose:
            raise
        print(f"Fehler: {e}", file=sys.stderr)
        return 1

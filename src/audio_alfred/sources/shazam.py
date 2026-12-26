"""Shazam: CSV-Dateien aus dem Datenexport importieren (z. B. SyncedShazams.csv).

Die Dateien werden bei jedem Sync komplett gelesen; schon erfasste Einträge erkennt die
Datenbank und überspringt sie. Spaltennamen werden flexibel erkannt, weil sich das
Exportformat geändert hat.
"""

from __future__ import annotations

import csv
import hashlib
import io
import logging
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path

from ..models import Source, Status, Track
from ..text import fold

log = logging.getLogger(__name__)

COLUMNS = {
    "title": ("title", "track title", "song", "song title", "songtitle", "track", "name"),
    "artist": ("artist", "artist name", "artists", "subtitle", "interpret"),
    "date": ("tagtime", "tag time", "date", "timestamp", "time", "datum", "created"),
    "key": ("trackkey", "track key", "key", "shazam id", "shazamid", "track id", "trackid"),
    "url": ("url", "link", "shazam url"),
}


class ShazamError(Exception):
    pass


def decode(raw: bytes) -> str:
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16")
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp1252", errors="replace")


def _find_header(lines: list[str]) -> tuple[int, str]:
    """Kopfzeile und Trennzeichen finden. Manche Exporte haben davor noch eine Titelzeile."""
    titles = set(COLUMNS["title"])
    for i, line in enumerate(lines[:10]):
        delimiter = ";" if line.count(";") > line.count(",") else ","
        cells = [c.strip().strip('"').lower() for c in next(csv.reader([line], delimiter=delimiter), [])]
        if titles & set(cells):
            return i, delimiter
    raise ShazamError("keine Kopfzeile mit einer Titel-Spalte gefunden")


def _parse_date(value: str | None) -> datetime | None:
    if not value:
        return None
    v = value.strip()
    if v.isdigit():  # Unix-Zeit, ggf. in Millisekunden
        n = int(v)
        return datetime.fromtimestamp(n / 1000 if n > 10**11 else n, UTC)
    try:
        dt = datetime.fromisoformat(v.replace("Z", "+00:00"))
    except ValueError:
        for fmt in ("%Y-%m-%d %H:%M:%S", "%d.%m.%Y %H:%M", "%d.%m.%Y", "%m/%d/%Y %H:%M", "%Y-%m-%d"):
            try:
                dt = datetime.strptime(v, fmt)
                break
            except ValueError:
                continue
        else:
            return None
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def parse_csv(text: str, file_label: str = "") -> list[Track]:
    lines = text.splitlines()
    if not lines:
        return []
    start, delimiter = _find_header(lines)
    reader = csv.DictReader(io.StringIO("\n".join(lines[start:])), delimiter=delimiter)
    fields = {(f or "").strip().lower(): f for f in reader.fieldnames or []}

    def col(name: str) -> str | None:
        for candidate in COLUMNS[name]:
            if candidate in fields:
                return fields[candidate]
        return None

    c_title, c_artist, c_date, c_key, c_url = (col(n) for n in ("title", "artist", "date", "key", "url"))
    tracks: list[Track] = []
    for row in reader:
        title = (row.get(c_title) or "").strip() if c_title else ""
        artist = (row.get(c_artist) or "").strip() if c_artist else ""
        if not title:
            content = ", ".join(str(v).strip() for v in row.values() if v)
            if content:  # leere Zeilen am Ende zählen nicht
                tracks.append(
                    Track(
                        source=Source.SHAZAM,
                        source_id=f"unlesbar:{hashlib.sha1(content.encode()).hexdigest()[:16]}",
                        artist=artist or None,
                        raw=content,
                        status=Status.SKIPPED,
                        note="Zeile ohne Songtitel",
                    )
                )
            continue
        date_raw = (row.get(c_date) or "").strip() if c_date else ""
        key = (row.get(c_key) or "").strip() if c_key else ""
        url = (row.get(c_url) or "").strip() if c_url else ""
        if key:
            source_id = f"key:{key}|{date_raw}"
        else:
            digest = hashlib.sha1(f"{date_raw}|{artist}|{title}".encode()).hexdigest()[:16]
            source_id = f"row:{digest}"
        tracks.append(
            Track(
                source=Source.SHAZAM,
                source_id=source_id,
                artist=artist or None,
                title=title,
                added_at=_parse_date(date_raw),
                raw=f"{artist} - {title}" + (f" | {url}" if url else "") + (f" ({file_label})" if file_label else ""),
            )
        )
    return tracks


@dataclass
class ShazamSong:
    """Ein Song mit allen Malen, die er erkannt wurde."""

    track: Track  # added_at = zuletzt erkannt
    count: int


def group_songs(tracks: list[Track]) -> list[ShazamSong]:
    """Mehrfach erkannte Songs zusammenfassen, zuletzt erkannte zuerst.

    Nur bei gleichem Namen. Ob „Song (Live)“ und „Song (with X) [Live]“ dieselbe Aufnahme sind,
    entscheidet die Datenbank, dort bleibt es als Duplikat sichtbar.
    """
    songs: dict[str, ShazamSong] = {}
    for track in tracks:
        if track.status == Status.SKIPPED:  # unlesbare Zeilen einzeln lassen
            songs[track.source_id] = ShazamSong(track, 1)
            continue
        key = f"{fold(track.artist or '')}|{fold(track.title or '')}"
        song = songs.get(key)
        if song is None:
            # Die ID hängt nur am Song: Ein neuer Export bringt nichts doppelt.
            songs[key] = ShazamSong(replace(track, source_id=f"song:{key}"), 1)
            continue
        song.count += 1
        if track.added_at and (song.track.added_at is None or track.added_at > song.track.added_at):
            song.track.added_at = track.added_at
    oldest = datetime.min.replace(tzinfo=UTC)
    return sorted(songs.values(), key=lambda s: s.track.added_at or oldest, reverse=True)


def import_dir(directory: Path) -> tuple[list[Track], list[str]]:
    """Alle CSV-Dateien eines Ordners. Gibt (Songs, Fehlermeldungen) zurück."""
    if not directory.exists():
        return [], []
    tracks: list[Track] = []
    errors: list[str] = []
    for path in sorted(directory.glob("*.csv")):
        try:
            tracks.extend(parse_csv(decode(path.read_bytes()), path.name))
        except (ShazamError, csv.Error) as e:
            errors.append(f"{path.name}: {e}")
    return [song.track for song in group_songs(tracks)], errors

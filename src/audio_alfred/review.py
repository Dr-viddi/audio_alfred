"""Prüfliste durchgehen: unsichere Songs von Hand zuordnen (alfred review)."""

from __future__ import annotations

from collections.abc import Callable

from .db import Candidate, Database, TrackRow
from .links import LinkKind, parse_message
from .matcher import SearchFn, find_candidates
from .text import split_artist_title

HELP = (
    "  Nummer = diesen Song laden · Text = damit neu suchen · YouTube-Link = dieses Video laden\n"
    "  n = nie laden · Enter = später entscheiden · q = aufhören"
)


def _length(seconds: int | None) -> str:
    return f"{seconds // 60}:{seconds % 60:02d}" if seconds else "?"


def _show(candidates: list[Candidate], out: Callable[[str], None]) -> None:
    if not candidates:
        out("  Keine Vorschläge.")
    for i, c in enumerate(candidates, 1):
        album = f" · {c.album}" if c.album else ""
        out(f"  {i}) {c.display()}{album} · {_length(c.duration)} · {c.score:.0%}")
        out(f"     https://music.youtube.com/watch?v={c.youtube_id}")


def _youtube_id(text: str) -> str | None:
    items = parse_message(text)
    return items[0].value if len(items) == 1 and items[0].kind == LinkKind.YOUTUBE else None


def review_all(
    db: Database,
    rows: list[TrackRow],
    search: SearchFn,
    ask: Callable[[str], str] = input,
    out: Callable[[str], None] = print,
) -> int:
    """Gibt zurück, wie viele Songs jetzt geladen werden können."""
    chosen = 0
    out(HELP)
    for i, row in enumerate(rows, 1):
        length = f" ({_length(row.duration)})" if row.duration else ""
        out(f"\n[{i}/{len(rows)}] {row.display()}{length}" + (f"  – {row.note}" if row.note else ""))
        if row.raw and row.raw != row.display():
            out(f"  Original: {row.raw}")
        candidates = db.candidates(row.id)
        _show(candidates, out)
        while True:
            answer = ask("> ").strip()
            if not answer:
                break
            if answer.lower() == "q":
                return chosen
            if answer.lower() == "n":
                db.mark_skipped(row.id, "von dir aussortiert")
                break
            video_id = _youtube_id(answer)
            if answer.isdigit() and len(answer) <= 2:
                if not 1 <= int(answer) <= len(candidates):
                    out("  Diese Nummer gibt es nicht.")
                    continue
                video_id = candidates[int(answer) - 1].youtube_id
            if video_id:
                if db.set_match(row.id, video_id, 1.0, by_user=True):
                    out("  Den Song hast du schon.")
                else:
                    chosen += 1
                    out("  Wird beim nächsten Sync geladen.")
                break
            try:
                artist, title = split_artist_title(answer)
                candidates, _ = find_candidates(search, artist or row.artist, title, row.duration)
                if not candidates:  # der eingegebene Text enthält den Künstler vielleicht schon
                    candidates, _ = find_candidates(search, None, answer, row.duration)
            except Exception as e:
                out(f"  Suche fehlgeschlagen: {e}")
                continue
            _show(candidates, out)
    return chosen

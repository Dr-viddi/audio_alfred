"""Dateinamen, die unter Windows funktionieren."""

from __future__ import annotations

import re
import unicodedata

MAX_STEM = 150  # lässt Platz für Ordner und Endung (Windows: 260 Zeichen pro Pfad)
_RESERVED = re.compile(r"^(?:con|prn|aux|nul|com[0-9]|lpt[0-9])(?:\.|$)", re.IGNORECASE)


def safe_part(text: str) -> str:
    """Verbotene Zeichen ersetzen: „AC/DC“ → „AC-DC“, „Song: Teil 2“ → „Song - Teil 2“."""
    t = unicodedata.normalize("NFC", text)
    t = re.sub(r"\s*:\s+", " - ", t)
    t = re.sub(r"[/\\|:]", "-", t)
    t = t.replace('"', "'")
    t = re.sub(r"[?*<>\x00-\x1f\x7f]", "", t)
    return re.sub(r"\s+", " ", t).strip()


def file_stem(artist: str | None, title: str | None, fallback: str) -> str:
    """„Künstler - Titel“ ohne Endung. Ohne Titel wird fallback (die Video-ID) benutzt."""
    parts = [safe_part(p) for p in (artist, title) if p]
    stem = " - ".join(p for p in parts if p) if title else ""
    # Windows schneidet Punkte und Leerzeichen am Ende ab.
    stem = stem[:MAX_STEM].rstrip(" .")
    if not stem:
        return fallback
    return f"_{stem}" if _RESERVED.match(stem) else stem

"""Vertauschte Künstler und Titel erkennen („Kiss the Rain - Yiruma“) und eine Korrektur vorschlagen.

Nachgeschlagen wird im öffentlichen Deezer-Katalog, ohne Anmeldung. Geändert wird hier nichts:
Jeder Vorschlag muss in der Oberfläche bestätigt werden.
"""

from __future__ import annotations

import logging
import re
import time
from collections.abc import Callable
from dataclasses import dataclass

import requests

from .db import Database, TrackRow
from .matcher import artist_similarity, title_similarity
from .sources import deezer
from .text import fold, normalize_title, primary_artist, strip_noise

log = logging.getLogger(__name__)

Hit = tuple[str, str]  # (Künstler, Titel)
LookupFn = Callable[[str], list[Hit]]  # Deezer-Suchtext → Treffer

MAX_ERRORS = 3
PAUSE = 0.1  # Deezer erlaubt 50 Anfragen in 5 Sekunden

_BRACKET = re.compile(r"[(\[]([^()\[\]]*)[)\]]")
_COVER_BY = re.compile(r"\bcover(?:ed)?\s+(?:by|von)\s+(.+)$", re.IGNORECASE)
_COVER = re.compile(r"\bcover\b", re.IGNORECASE)
_EDGES = " \t-–—|,&+/:"


@dataclass(frozen=True)
class Suggestion:
    artist: str
    title: str


@dataclass
class NamesSummary:
    checked: int = 0
    suspicious: int = 0
    error: str | None = None


def deezer_lookup(session: requests.Session) -> LookupFn:
    def lookup(query: str) -> list[Hit]:
        data = deezer.get_json(session, f"{deezer.API}/search", {"q": query, "limit": 50})
        return [
            (item["artist"]["name"], item["title"])
            for item in data.get("data", [])
            if item.get("title") and (item.get("artist") or {}).get("name")
        ]

    return lookup


def _plain(text: str) -> str:
    """Ohne Klammern und ohne alles hinter einem senkrechten Strich."""
    return _BRACKET.sub(" ", text).split("|")[0].strip(_EDGES)


def _mentions(text: str, artist: str) -> bool:
    """Kommt der Künstler im Text vor? Auch als „@3doorsdown“, wenn der Name lang genug ist."""
    words, name = f" {fold(text)} ", fold(artist)
    if not name:
        return False
    return f" {name} " in words or (len(name) >= 8 and name.replace(" ", "") in words.replace(" ", ""))


def _same_song(a: str, b: str) -> bool:
    return bool(a and b) and title_similarity(_plain(a), _plain(b), True) >= 0.9


def find_swapped(artist: str, title: str, lookup: LookupFn, known_artists: dict[str, int]) -> Suggestion | None:
    """artist und title sind so gespeichert, wie sie im Videonamen standen: „artist - title“."""
    left, right = _plain(artist), _plain(title)
    if not left or not right:
        return None

    # Songs desselben Künstlers in der eigenen Sammlung sind der einfachste Beleg.
    def in_library(name: str) -> int:
        return known_artists.get(fold(primary_artist(name)), 0)

    if in_library(artist) > 1:
        return None
    if in_library(right) > 1:
        return build_suggestion(artist, title, right)

    hits = lookup(f"{left} {right}")
    if any(artist_similarity(artist, [a]) >= 0.8 and _same_song(title, t) for a, t in hits):
        return None  # so herum bekannt
    hits += lookup(f'track:"{left.replace(chr(34), "")}"')
    for hit_artist, hit_title in hits:
        if _same_song(artist, hit_title) and _mentions(title, hit_artist):
            return build_suggestion(artist, title, hit_artist)
    return None


def build_suggestion(song: str, rest: str, original: str) -> Suggestion:
    """song ist der Songtitel, rest enthält den Künstler original und bei Covern oft noch mehr.

    Cover heißen danach wie die anderen in der Sammlung: „BANNERS - White Flag (Dido Cover)“.
    """
    rest = strip_noise(rest)
    extras = [m.group(1).strip() for m in _BRACKET.finditer(rest)]
    names: list[str] = []
    for part in _BRACKET.sub(" ", rest).split("|"):
        part = re.sub(r"\s+", " ", part).strip(_EDGES)
        if part:
            (extras if _COVER.search(part) else names).append(part)

    for extra in extras:
        if m := _COVER_BY.search(extra):
            return Suggestion(m.group(1).strip(_EDGES), f"{song} ({original} Cover)")

    credited = " | ".join(names)
    others = re.sub(re.escape(original), " ", credited, flags=re.IGNORECASE)
    others = re.sub(r"\s+", " ", others).strip(_EDGES)
    if any(_COVER.search(extra) for extra in extras) and others and others != credited:
        return Suggestion(others, f"{song} ({original} Cover)")
    return Suggestion(credited or original, " ".join([song, *(f"({extra})" for extra in extras if extra)]))


def check_names(
    db: Database,
    lookup: LookupFn,
    on_progress: Callable[[int, int, TrackRow], None],
    sleep: Callable[[float], None] = time.sleep,
    should_stop: Callable[[], bool] = lambda: False,
) -> NamesSummary:
    """Alle noch nicht geprüften Songs nachschlagen. Der Stand bleibt bei jedem Abbruch erhalten."""
    rows = db.unchecked_names()
    known: dict[str, int] = {}
    for row in db.library():
        if row.artist:
            key = fold(primary_artist(row.artist))
            known[key] = known.get(key, 0) + 1

    summary = NamesSummary()
    errors = 0
    for i, row in enumerate(rows, 1):
        if should_stop():
            break
        on_progress(i, len(rows), row)
        try:
            found = find_swapped(row.artist or "", row.title or "", lookup, known)
        except (requests.RequestException, deezer.DeezerError, ValueError) as e:
            log.info("Name von %s nicht prüfbar: %s", row.display(), e)
            errors += 1
            if errors >= MAX_ERRORS:
                summary.error = f"Deezer antwortet nicht: {e}"
                break
            continue
        errors = 0
        summary.checked += 1
        if found and (fold(found.artist), normalize_title(found.title)) != (
            fold(row.artist or ""),
            normalize_title(row.title or ""),
        ):
            summary.suspicious += 1
            db.suggest_name(row.id, found.artist, found.title)
        else:
            db.confirm_name(row.id)
        sleep(PAUSE)
    return summary

"""Songs ohne YouTube-Link (Deezer, Shazam, Text) bei YouTube Music suchen.

Nur eindeutige Treffer werden automatisch übernommen. Alles andere landet mit den besten
Vorschlägen auf der Prüfliste (alfred review).
"""

from __future__ import annotations

import logging
import re
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from enum import StrEnum

import requests
from rapidfuzz import fuzz

from .catalog import CatalogHit, LookupFn
from .db import Candidate, Database, TrackRow
from .models import Status
from .sources.deezer import DeezerError
from .text import fold, normalize_title, parse_video_title, primary_artist, version_words

log = logging.getLogger(__name__)

AUTO_SCORE = 0.85  # ab hier wird ohne Nachfrage geladen
MIN_SCORE = 0.45  # darunter ist es auch kein sinnvoller Vorschlag
MAX_CANDIDATES = 5
MAX_ERRORS = 3  # so viele Fehler hintereinander, dann ist YouTube Music nicht erreichbar
PAUSE = 0.5

# Unterscheiden sich zwei Titel nur hierin und ist die Länge gleich, ist es derselbe Song
# („Song (Album Version)“, „Song (Radio Edit)“).
_SOFT_VERSIONS = {"version", "edit", "mix"}
_ANY_BRACKET = re.compile(r"\s*[(\[][^)\]]*[)\]]")

SearchFn = Callable[[str, str], list[dict]]  # (Suchtext, "songs" | "videos") → Treffer


class MatchOutcome(StrEnum):
    MATCHED = "matched"
    DUPLICATE = "duplicate"
    REVIEW = "review"


@dataclass
class MatchSummary:
    counts: dict[MatchOutcome, int] = field(default_factory=dict)
    errors: int = 0
    last_error: str | None = None
    aborted: bool = False

    def get(self, outcome: MatchOutcome) -> int:
        return self.counts.get(outcome, 0)


def ytmusic_search() -> SearchFn:
    """Suche über ytmusicapi, ohne Anmeldung."""
    from ytmusicapi import YTMusic

    client: YTMusic | None = None

    def search(query: str, kind: str) -> list[dict]:
        nonlocal client
        client = client or YTMusic()
        return client.search(query, filter=kind, limit=10)

    return search


# --- Bewertung ---------------------------------------------------------------


def _ratio(a: str, b: str) -> float:
    return fuzz.ratio(a, b) / 100 if a and b else 0.0


def artist_similarity(wanted: str, names: list[str]) -> float:
    joined = ", ".join(names)
    pairs = [(fold(wanted), fold(joined))]
    pairs += [(fold(primary_artist(wanted)), fold(primary_artist(n))) for n in names]
    pairs += [(fold(wanted), fold(n)) for n in names]
    return max(_ratio(a, b) for a, b in pairs)


def title_similarity(a: str, b: str, same_length: bool) -> float:
    score = _ratio(normalize_title(a), normalize_title(b))
    # „Song (From "Film")“ und „Song“ sind bei gleicher Länge derselbe Song.
    if same_length and normalize_title(_ANY_BRACKET.sub("", a)) == normalize_title(_ANY_BRACKET.sub("", b)):
        score = max(score, 0.92)
    return score


def score(artist: str, title: str, duration: int | None, cand: Candidate) -> tuple[float, bool]:
    """Wie gut passt ein Treffer (0–1), und darf er automatisch übernommen werden?"""
    diff = abs(duration - cand.duration) if duration and cand.duration else None
    same_length = diff is not None and diff <= 3

    a = artist_similarity(artist, [n for n in (cand.artist, *cand.other_names) if n])
    t = title_similarity(title, cand.title, same_length)
    if diff is None:
        total = 0.55 * t + 0.45 * a
    else:
        d = max(0.0, 1 - max(0, diff - 3) / 30)
        total = 0.45 * t + 0.35 * a + 0.2 * d

    versions = version_words(title) ^ version_words(cand.title)
    if same_length:
        versions -= _SOFT_VERSIONS
    if versions:  # z. B. Live statt Studio
        return min(total, 0.6), False

    strict = 0.8 if diff is not None else 0.9  # ohne Länge fehlt eine Kontrolle
    auto = total >= AUTO_SCORE and t >= strict and a >= strict and (diff is None or diff <= 10)
    return total, auto


def differences(row: TrackRow, cand: Candidate) -> list[str]:
    """Warum ein Vorschlag unsicher ist, in Worten. Leer heißt: passt wahrscheinlich."""
    title = row.title or ""
    out: list[str] = []
    if row.artist and artist_similarity(row.artist, [n for n in (cand.artist, *cand.other_names) if n]) < 0.8:
        out.append("Anderer Künstler")
    diff = cand.duration - row.duration if row.duration and cand.duration else None
    same_length = diff is not None and abs(diff) <= 3
    # Klammerzusätze wie „(Live)“ nennt schon die Zeile zur Fassung.
    base, cand_base = (normalize_title(_ANY_BRACKET.sub("", t)) for t in (title, cand.title))
    if max(title_similarity(title, cand.title, same_length), _ratio(base, cand_base)) < 0.8:
        out.append("Anderer Titel")
    extra, missing = version_words(cand.title) - version_words(title), version_words(title) - version_words(cand.title)
    # „Duett“ sagt schon alles, „Duett, Version“ wäre doppelt.
    extra = extra - _SOFT_VERSIONS or (set() if same_length else extra)
    missing = missing - _SOFT_VERSIONS or (set() if same_length else missing)
    if extra:
        out.append(f"Andere Fassung: {', '.join(sorted(w.capitalize() for w in extra))}")
    elif missing:
        out.append(f"Nicht die Fassung „{', '.join(sorted(w.capitalize() for w in missing))}“")
    if diff is not None and abs(diff) > 10:
        seconds = abs(diff)
        length = f"{seconds} Sekunden" if seconds < 90 else f"{round(seconds / 60)} Minuten"
        out.append(f"{length} {'länger' if diff > 0 else 'kürzer'}")
    return out


def _candidate(hit: dict) -> Candidate | None:
    video_id, title = hit.get("videoId"), hit.get("title")
    if not video_id or not title:
        return None
    names = [a["name"] for a in hit.get("artists") or [] if a.get("name")]
    other: list[str] = []
    artist = ", ".join(names)
    if hit.get("resultType") == "video":
        # Bei Videos steht der Künstler oft im Titel, und als Künstler der Kanal.
        parsed_artist, parsed_title = parse_video_title(title, artist)
        other, artist, title = names, parsed_artist or artist, parsed_title
    return Candidate(
        youtube_id=video_id,
        artist=artist or None,
        title=title,
        album=(hit.get("album") or {}).get("name"),
        duration=hit.get("duration_seconds"),
        other_names=tuple(other or names),
    )


def find_in_catalog(
    lookup: LookupFn, artist: str, title: str, duration: int | None = None
) -> CatalogHit | None:
    """Genau diese Aufnahme im Deezer-Katalog: gleicher Künstler, Titel und gleiche Fassung."""
    query = f"{primary_artist(artist)} {_ANY_BRACKET.sub('', title)}"
    for hit in lookup(query):
        close = duration is None or hit.duration is None or abs(duration - hit.duration) <= 5
        if (
            close
            and artist_similarity(artist, [hit.artist]) >= 0.9
            and title_similarity(title, hit.title, False) >= 0.9
            and version_words(title) == version_words(hit.title)
        ):
            return hit
    return None


def find_candidates(
    search: SearchFn, artist: str | None, title: str, duration: int | None, exclude: Iterable[str] = ()
) -> tuple[list[Candidate], bool]:
    """Beste Treffer, absteigend sortiert, und ob der erste sicher ist."""
    skip = set(exclude)
    query = f"{artist or ''} {title}".strip()
    found: dict[str, tuple[Candidate, bool]] = {}
    for kind in ("songs", "videos"):  # zuerst Studioaufnahmen, Videos nur wenn nötig
        for hit in search(query, kind):
            cand = _candidate(hit)
            if cand is None or cand.youtube_id in skip or cand.youtube_id in found:
                continue
            if artist:
                cand.score, auto = score(artist, title, duration, cand)
            else:  # nur ein Titel bekannt: nie automatisch
                cand.score, auto = 0.6 * title_similarity(title, cand.title, False), False
            found[cand.youtube_id] = (cand, auto)
        if any(auto for _, auto in found.values()):
            break
    # Sichere Treffer nach vorn, bei Gleichstand entscheidet die Reihenfolge von YouTube Music.
    ranked = sorted(found.values(), key=lambda x: (not x[1], -x[0].score))
    best = [c for c, auto in ranked if auto or c.score >= MIN_SCORE][:MAX_CANDIDATES]
    return best, bool(ranked and ranked[0][1])


def _look_up(lookup: LookupFn, row: TrackRow) -> CatalogHit | None:
    try:
        return find_in_catalog(lookup, row.artist or "", row.title or "")
    except (requests.RequestException, DeezerError, ValueError) as e:
        log.info("Deezer kennt %s nicht oder antwortet nicht: %s", row.display(), e)
        return None  # es geht auch ohne, nur vorsichtiger


# --- Ablauf ------------------------------------------------------------------


def match_all(
    db: Database,
    rows: list[TrackRow],
    search: SearchFn,
    on_result: Callable[[int, int, TrackRow, MatchOutcome | None, Candidate | None], None],
    sleep: Callable[[float], None] = time.sleep,
    should_stop: Callable[[], bool] = lambda: False,
    lookup: LookupFn | None = None,
) -> MatchSummary:
    """Alle Songs nacheinander suchen. Der Stand wird nach jedem Song gespeichert.

    Von Shazam und aus Textnachrichten kennen wir nur Künstler und Titel. Mit lookup kommen
    Länge, Album und Cover aus dem Deezer-Katalog dazu. Erst mit der Länge lässt sich ein
    Treffer bei YouTube Music sicher beurteilen.
    """
    summary = MatchSummary()
    in_a_row = 0
    for i, row in enumerate(rows, 1):
        if should_stop():
            break
        if lookup and row.duration is None and row.artist and row.title:
            hit = _look_up(lookup, row)
            if hit:
                if db.add_catalog_info(row.id, hit):
                    summary.counts[MatchOutcome.DUPLICATE] = summary.get(MatchOutcome.DUPLICATE) + 1
                    on_result(i, len(rows), row, MatchOutcome.DUPLICATE, None)
                    continue
                row = db.track(row.id) or row
        try:
            candidates, certain = (
                find_candidates(search, row.artist, row.title, row.duration, db.dead_video_ids())
                if row.title
                else ([], False)
            )
        except Exception as e:  # Netzwerk weg oder Antwort von YouTube Music geändert
            log.info("Suche nach %s fehlgeschlagen: %r", row.display(), e)
            in_a_row += 1
            summary.errors += 1
            summary.last_error = str(e) or type(e).__name__
            on_result(i, len(rows), row, None, None)
            if in_a_row >= MAX_ERRORS:
                summary.aborted = True
                break
            continue
        in_a_row = 0
        if certain:
            best = candidates[0]
            duplicate = db.set_match(row.id, best.youtube_id, best.score)
            outcome = MatchOutcome.DUPLICATE if duplicate else MatchOutcome.MATCHED
        else:
            best = None
            outcome = MatchOutcome.REVIEW
            note = "Treffer unsicher" if candidates else "nichts Passendes gefunden"
            if row.status == Status.FAILED:
                note = "Dein Video ist nicht mehr verfügbar" + ("" if candidates else ", kein Ersatz gefunden")
            db.set_review(row.id, note, candidates)
        summary.counts[outcome] = summary.get(outcome) + 1
        on_result(i, len(rows), row, outcome, best)
        if i < len(rows):
            sleep(PAUSE)
    return summary

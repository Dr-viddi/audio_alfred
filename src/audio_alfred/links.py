"""Links und Text aus geteilten Nachrichten erkennen (ohne Netzwerk)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum
from urllib.parse import parse_qs, urlsplit

from .text import split_artist_title


class LinkKind(StrEnum):
    YOUTUBE = "youtube"  # value = Video-ID
    DEEZER_TRACK = "deezer_track"  # value = Deezer-Track-ID
    DEEZER_SHORT = "deezer_short"  # value = Kurzlink, muss aufgelöst werden
    SHAZAM = "shazam"  # value = Link
    SPOTIFY_TRACK = "spotify_track"  # value = Link
    TEXT = "text"  # value = Text, artist/title geraten
    UNSUPPORTED = "unsupported"  # value = Link oder Text, landet in der Prüfliste


@dataclass
class LinkItem:
    kind: LinkKind
    value: str
    url: str | None = None
    artist: str | None = None
    title: str | None = None
    note: str | None = None


_URL_RE = re.compile(r"https?://[^\s<>\"'«»“”„]+", re.IGNORECASE)
_YT_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")
_LOCALE = r"(?:[a-z]{2}(?:[-_][a-z]{2})?/)?"
_DEEZER_TRACK_PATH = re.compile(rf"^/{_LOCALE}track/(\d+)", re.IGNORECASE)
_DEEZER_TRACK_ANY = re.compile(rf"deezer\.com/{_LOCALE}track/(\d+)", re.IGNORECASE)
_SHAZAM_PATH = re.compile(rf"^/{_LOCALE}(?:track|song)/(\d+)(?:/([^/?#]+))?", re.IGNORECASE)
_SPOTIFY_TRACK_PATH = re.compile(r"^/(?:intl-[a-z]{2}/)?track/([A-Za-z0-9]+)", re.IGNORECASE)

DEEZER_SHORT_HOSTS = {"link.deezer.com", "deezer.page.link", "dzr.page.link"}
YOUTUBE_HOSTS = {"youtube.com", "music.youtube.com", "youtube-nocookie.com"}

# Typische Teilen-Texte von Shazam, Deezer & Co. (deutsch und englisch).
_QUOTES = "„“”\"«»‚‘’'"
_ON_SERVICE = r"(?:\s+(?:auf|on|bei|in)\s+#?\w+(?:\s+an)?)?"
_SHARE_PATTERNS = [
    # I used Shazam to discover Song by Artist.
    re.compile(
        r"shazam\s+to\s+discover\s+(?P<title>.+?)\s+by\s+(?P<artist>.+?)[.!]?\s*$",
        re.IGNORECASE,
    ),
    # Ich habe (mit Shazam) „Song“ von Artist (mit Shazam) entdeckt.
    re.compile(
        r"^(?:ich\s+habe\s+)?(?:mit\s+shazam\s+)?(?P<title>.+?)\s+von\s+(?P<artist>.+?)"
        r"\s+(?:mit\s+shazam\s+)?entdeckt[.!]?\s*$",
        re.IGNORECASE,
    ),
    # … „Song“ von Artist (auf Deezer an)
    re.compile(
        rf"[{_QUOTES}](?P<title>[^{_QUOTES}]+)[{_QUOTES}]\s+(?:von|by)\s+(?P<artist>.+?)"
        rf"{_ON_SERVICE}[.!]?\s*$",
        re.IGNORECASE,
    ),
    # Hör dir Song von Artist auf Deezer an / Listen to Song by Artist on Deezer
    re.compile(
        r"(?:discover(?:ed)?|found|hör(?:e)?\s+dir|listen\s+to)\s+"
        rf"(?P<title>.+?)\s+(?:von|by)\s+(?P<artist>.+?){_ON_SERVICE}[.!]?\s*$",
        re.IGNORECASE,
    ),
]


def find_urls(text: str) -> list[str]:
    urls = []
    for m in _URL_RE.finditer(text or ""):
        url = m.group(0).rstrip(".,;:!?")
        if url.endswith(")") and "(" not in url:
            url = url[:-1]
        urls.append(url)
    return urls


def strip_urls(text: str) -> str:
    return re.sub(r"\s+", " ", _URL_RE.sub(" ", text or "")).strip()


def _host(url: str) -> str:
    host = (urlsplit(url).hostname or "").lower()
    for prefix in ("www.", "m."):
        if host.startswith(prefix):
            host = host[len(prefix) :]
    return host


def classify_url(url: str) -> LinkItem | None:
    """Einen Link einordnen. None = unbekannte Seite (wird ignoriert)."""
    parts = urlsplit(url)
    host = _host(url)
    path = parts.path or "/"

    if host == "youtu.be":
        vid = path.strip("/").split("/")[0]
        if _YT_ID.match(vid):
            return LinkItem(LinkKind.YOUTUBE, vid, url)
    if host in YOUTUBE_HOSTS:
        vid = (parse_qs(parts.query).get("v") or [""])[0]
        if not vid:
            m = re.match(r"^/(?:shorts|embed|live|v)/([^/?#]+)", path)
            vid = m.group(1) if m else ""
        if _YT_ID.match(vid):
            return LinkItem(LinkKind.YOUTUBE, vid, url)
        return LinkItem(LinkKind.UNSUPPORTED, url, url, note="YouTube-Link ohne Video (z. B. Playlist)")

    if host in DEEZER_SHORT_HOSTS:
        return LinkItem(LinkKind.DEEZER_SHORT, url, url)
    if host == "deezer.com" or host.endswith(".deezer.com"):
        m = _DEEZER_TRACK_PATH.match(path)
        if m:
            return LinkItem(LinkKind.DEEZER_TRACK, m.group(1), url)
        return LinkItem(LinkKind.UNSUPPORTED, url, url, note="Deezer-Link ist kein einzelner Song")

    if host == "shz.am":
        return LinkItem(LinkKind.SHAZAM, url, url)
    if host == "shazam.com":
        m = _SHAZAM_PATH.match(path)
        if m:
            slug = m.group(2)
            title = slug.replace("-", " ") if slug else None
            return LinkItem(LinkKind.SHAZAM, url, url, title=title, note="slug")
        return LinkItem(LinkKind.UNSUPPORTED, url, url, note="Shazam-Link ist kein einzelner Song")

    if host == "spotify.link":
        return LinkItem(LinkKind.SPOTIFY_TRACK, url, url)
    if host == "open.spotify.com":
        if _SPOTIFY_TRACK_PATH.match(path):
            return LinkItem(LinkKind.SPOTIFY_TRACK, url, url)
        return LinkItem(LinkKind.UNSUPPORTED, url, url, note="Spotify-Link ist kein einzelner Song")

    return None


def _unquote(s: str) -> str:
    return s.strip().strip(_QUOTES).strip()


def parse_share_text(text: str) -> tuple[str, str] | None:
    """(Artist, Title) aus einem Teilen-Text wie „Ich habe mit Shazam X von Y entdeckt“."""
    rest = strip_urls(text)
    if not rest:
        return None
    for pattern in _SHARE_PATTERNS:
        m = pattern.search(rest)
        if m:
            artist, title = _unquote(m.group("artist")), _unquote(m.group("title"))
            if artist and title:
                return artist, title
    return None


def deezer_track_id_in(text: str) -> str | None:
    m = _DEEZER_TRACK_ANY.search(text or "")
    return m.group(1) if m else None


def parse_message(text: str, extra_urls: list[str] | tuple[str, ...] = ()) -> list[LinkItem]:
    """Alle Songs aus einer Nachricht (Text plus versteckte Links/Vorschau-Links)."""
    text = text or ""
    urls: list[str] = []
    for u in [*find_urls(text), *extra_urls]:
        if u and u not in urls:
            urls.append(u)

    share = parse_share_text(text)
    items: list[LinkItem] = []
    seen: set[tuple[str, str]] = set()
    for url in urls:
        item = classify_url(url)
        if item is None:
            continue
        key = (item.kind, item.value)
        if key in seen:
            continue
        seen.add(key)
        if share and item.kind in (LinkKind.SHAZAM, LinkKind.DEEZER_SHORT, LinkKind.SPOTIFY_TRACK):
            item.artist, item.title = share
            item.note = "share_text"
        items.append(item)

    if items:
        return items

    rest = strip_urls(text)
    if share:
        return [LinkItem(LinkKind.TEXT, rest, artist=share[0], title=share[1])]
    lines = [ln for ln in _URL_RE.sub(" ", text).splitlines() if ln.strip()]
    if rest and len(rest) <= 150 and len(lines) <= 2:
        artist, title = split_artist_title(rest)
        return [LinkItem(LinkKind.TEXT, rest, artist=artist, title=title)]
    if rest:
        return [LinkItem(LinkKind.UNSUPPORTED, rest, note="Text nicht als Song erkannt")]
    if urls:
        return [LinkItem(LinkKind.UNSUPPORTED, urls[0], urls[0], note="Link nicht unterstützt")]
    return []

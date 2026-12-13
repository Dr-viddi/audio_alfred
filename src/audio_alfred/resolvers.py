"""Erkannte Links in Songs umwandeln (mit Netzwerk: Deezer-API, YouTube-oEmbed, Seiten-Metadaten)."""

from __future__ import annotations

import logging
import re
from datetime import datetime
from html.parser import HTMLParser

import requests

from .links import LinkItem, LinkKind, deezer_track_id_in
from .models import Source, Status, Track
from .net import TIMEOUT
from .sources import deezer
from .text import parse_video_title

log = logging.getLogger(__name__)


class _MetaParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.meta: dict[str, str] = {}
        self._in_title = False
        self.title = ""

    def handle_starttag(self, tag, attrs):
        if tag == "meta":
            a = dict(attrs)
            key = (a.get("property") or a.get("name") or "").lower()
            if key and a.get("content") is not None and key not in self.meta:
                self.meta[key] = a["content"]
        elif tag == "title":
            self._in_title = True

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False

    def handle_data(self, data):
        if self._in_title:
            self.title += data


def page_meta(html: str) -> tuple[dict[str, str], str]:
    p = _MetaParser()
    p.feed(html)
    return p.meta, p.title.strip()


def parse_shazam_page_title(title: str) -> tuple[str | None, str | None]:
    """„Song - Artist: Song Lyrics, …“ bzw. „Song by Artist | Shazam“ → (Artist, Song)."""
    t = re.split(r"\s+[|]\s+|:\s+(?:song|songtext|lyrics|paroles|letra)", title, flags=re.IGNORECASE)[0]
    t = t.strip()
    m = re.match(r"^(?P<title>.+?)\s+(?:by|von)\s+(?P<artist>.+)$", t)
    if not m:
        m = re.match(r"^(?P<title>.+?)\s+[-–]\s+(?P<artist>.+)$", t)
    if m:
        return m.group("artist").strip(), m.group("title").strip()
    return None, None


class Resolver:
    def __init__(self, session: requests.Session):
        self.session = session

    def _get(self, url: str, **kw) -> requests.Response:
        resp = self.session.get(url, timeout=TIMEOUT, **kw)
        resp.raise_for_status()
        return resp

    def resolve(
        self,
        item: LinkItem,
        source: Source,
        source_id: str,
        added_at: datetime | None = None,
        raw: str | None = None,
    ) -> Track:
        base = dict(source=source, source_id=source_id, added_at=added_at, raw=raw or item.value)
        try:
            match item.kind:
                case LinkKind.YOUTUBE:
                    return self._youtube(item, base)
                case LinkKind.DEEZER_TRACK:
                    return self._deezer(item.value, base)
                case LinkKind.DEEZER_SHORT:
                    return self._deezer_short(item, base)
                case LinkKind.SHAZAM:
                    return self._shazam(item, base)
                case LinkKind.SPOTIFY_TRACK:
                    return self._spotify(item, base)
                case LinkKind.TEXT:
                    return self._text(item, base)
                case _:
                    return Track(**base, status=Status.REVIEW, note=item.note or "nicht unterstützt")
        except (requests.RequestException, deezer.DeezerError, ValueError) as e:
            log.warning("Konnte %s nicht auflösen: %s", item.value, e)
            # Was wir schon wissen, behalten wir – der Song geht nicht verloren.
            return Track(
                **base,
                artist=item.artist,
                title=item.title,
                youtube_id=item.value if item.kind == LinkKind.YOUTUBE else None,
                status=Status.REVIEW,
                note=f"Auflösen fehlgeschlagen: {e}",
            )

    # --- einzelne Dienste ------------------------------------------------
    def _youtube(self, item: LinkItem, base: dict) -> Track:
        artist = title = None
        try:
            data = self._get(
                "https://www.youtube.com/oembed",
                params={"url": f"https://www.youtube.com/watch?v={item.value}", "format": "json"},
            ).json()
            artist, title = parse_video_title(data.get("title", ""), data.get("author_name"))
        except (requests.RequestException, ValueError) as e:
            # Titel ist nur zur Anzeige; geladen wird später direkt über die Video-ID.
            log.info("Kein Titel für YouTube %s: %s", item.value, e)
        return Track(**base, artist=artist, title=title or None, youtube_id=item.value)

    def _deezer(self, deezer_id: str, base: dict) -> Track:
        info = deezer.get_track(self.session, deezer_id)
        track = deezer.track_from_item(info, base["source"], base["source_id"])
        track.added_at = base["added_at"]
        track.raw = base["raw"]
        return track

    def _deezer_short(self, item: LinkItem, base: dict) -> Track:
        try:
            resp = self._get(item.value, allow_redirects=True)
            deezer_id = deezer_track_id_in(resp.url) or deezer_track_id_in(resp.text)
        except requests.RequestException as e:
            log.info("Deezer-Kurzlink %s nicht auflösbar: %s", item.value, e)
            deezer_id = None
        if deezer_id:
            return self._deezer(deezer_id, base)
        return self._text(item, base)

    def _shazam(self, item: LinkItem, base: dict) -> Track:
        if item.note == "share_text" and item.artist and item.title:
            return Track(**base, artist=item.artist, title=item.title)
        artist = title = None
        try:
            meta, page_title = page_meta(self._get(item.value, allow_redirects=True).text)
            artist, title = parse_shazam_page_title(meta.get("og:title") or page_title)
        except requests.RequestException as e:
            log.info("Shazam-Seite %s nicht abrufbar: %s", item.value, e)
        if artist and title:
            return Track(**base, artist=artist, title=title)
        # Nur der Titel aus dem Link (z. B. /track/123/blinding-lights) – zu wenig für Automatik.
        return Track(
            **base,
            title=item.title,
            status=Status.REVIEW,
            note="Künstler unbekannt (nur Shazam-Link ohne Text)",
        )

    def _spotify(self, item: LinkItem, base: dict) -> Track:
        if item.artist and item.title:
            return Track(**base, artist=item.artist, title=item.title)
        meta, _ = page_meta(self._get(item.value, allow_redirects=True).text)
        title = meta.get("og:title")
        desc = meta.get("og:description", "")
        # Beschreibung z. B. „Artist · Album · Song · 2020“
        artist = desc.split("·")[0].strip() if "·" in desc else meta.get("music:musician_description")
        if artist and title:
            return Track(**base, artist=artist, title=title)
        return Track(**base, title=title, status=Status.REVIEW, note="Spotify-Seite unvollständig")

    def _text(self, item: LinkItem, base: dict) -> Track:
        if not item.title:
            return Track(**base, status=Status.REVIEW, note="kein Songtitel erkannt")
        if not item.artist:
            return Track(
                **base,
                title=item.title,
                status=Status.REVIEW,
                note="Künstler unbekannt – am besten als „Künstler - Titel“ schicken",
            )
        return Track(**base, artist=item.artist, title=item.title)

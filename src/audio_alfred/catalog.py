"""Songinfos aus dem öffentlichen Deezer-Katalog, ohne Anmeldung. Von dort kommt nie Audio."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import requests

from .sources import deezer


@dataclass(frozen=True)
class CatalogHit:
    artist: str
    title: str
    album: str | None = None
    duration: int | None = None  # Sekunden
    deezer_id: str | None = None
    cover_url: str | None = None


LookupFn = Callable[[str], list[CatalogHit]]  # Deezer-Suchtext → Treffer


def deezer_lookup(session: requests.Session) -> LookupFn:
    def lookup(query: str) -> list[CatalogHit]:
        data = deezer.get_json(session, f"{deezer.API}/search", {"q": query, "limit": 50})
        hits = []
        for item in data.get("data", []):
            artist, album = item.get("artist") or {}, item.get("album") or {}
            if item.get("title") and artist.get("name"):
                hits.append(
                    CatalogHit(
                        artist=artist["name"],
                        title=item["title"],
                        album=album.get("title"),
                        duration=item.get("duration") or None,
                        deezer_id=str(item["id"]) if item.get("id") else None,
                        cover_url=album.get("cover_xl") or album.get("cover_big"),
                    )
                )
        return hits

    return lookup

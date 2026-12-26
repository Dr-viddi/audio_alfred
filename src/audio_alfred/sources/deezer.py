"""Deezer: Favoritenliste und Songinfos über die öffentliche API (ohne Login).

Es werden nur Songinfos gelesen, keine Audiodaten.
"""

from __future__ import annotations

import time
from collections.abc import Iterator
from datetime import UTC, datetime

import requests

from ..models import Source, Status, Track
from ..net import TIMEOUT

API = "https://api.deezer.com"
QUOTA_ERROR = 4


class DeezerError(Exception):
    pass


def get_json(session: requests.Session, url: str, params: dict | None = None) -> dict:
    """GET mit Fehlerbehandlung. Deezer meldet Fehler mit HTTP 200 und einem "error"-Feld."""
    for attempt in range(5):
        resp = session.get(url, params=params, timeout=TIMEOUT)
        resp.raise_for_status()
        data = resp.json()
        err = data.get("error") if isinstance(data, dict) else None
        if not err:
            return data
        if err.get("code") == QUOTA_ERROR and attempt < 4:
            time.sleep(2 + attempt * 2)  # Limit: 50 Anfragen pro 5 Sekunden
            continue
        raise DeezerError(f"{err.get('type', 'Fehler')}: {err.get('message', err)}")
    raise DeezerError("Deezer antwortet nicht")  # pragma: no cover


def track_from_item(item: dict, source: Source, source_id: str) -> Track:
    album = item.get("album") or {}
    added = item.get("time_add")
    return Track(
        source=source,
        source_id=source_id,
        artist=(item.get("artist") or {}).get("name"),
        title=item.get("title"),
        album=album.get("title"),
        duration=item.get("duration") or None,
        isrc=item.get("isrc"),
        deezer_id=str(item["id"]),
        cover_url=album.get("cover_xl") or album.get("cover_big"),
        added_at=datetime.fromtimestamp(added, UTC) if added else None,
    )


def fetch_favorites(session: requests.Session, user_id: str) -> Iterator[Track]:
    """Alle als Favorit markierten Songs eines Profils."""
    if not user_id:
        raise DeezerError("Keine Deezer-User-ID in config.toml ([deezer] user_id)")
    url: str | None = f"{API}/user/{user_id}/tracks"
    params: dict | None = {"limit": 100}
    while url:
        data = get_json(session, url, params)
        for item in data.get("data", []):
            if item.get("type", "track") != "track":
                name = item.get("title") or f"Eintrag {item.get('id')}"
                yield Track(
                    source=Source.DEEZER,
                    source_id=f"{item.get('type')}:{item.get('id')}",
                    title=name,
                    raw=name,
                    status=Status.SKIPPED,
                    note=f"kein Song, sondern „{item.get('type')}“",
                )
                continue
            yield track_from_item(item, Source.DEEZER, str(item["id"]))
        url = data.get("next")
        params = None  # "next" enthält die Parameter schon


def get_track(session: requests.Session, deezer_id: str) -> dict:
    """Songinfos zu einer Deezer-Track-ID (inkl. ISRC)."""
    return get_json(session, f"{API}/track/{deezer_id}")

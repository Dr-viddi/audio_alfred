"""YouTube „Später ansehen“ über yt-dlp mit den Cookies des eingeloggten Browsers."""

from __future__ import annotations

import logging
import re
from collections.abc import Iterable

from ..config import YouTubeConfig
from ..models import Source, Status, Track
from ..text import parse_video_title

log = logging.getLogger(__name__)

UNAVAILABLE_TITLES = {"[private video]", "[deleted video]", "[unavailable video]"}


class YouTubeError(Exception):
    pass


class YdlLogger:
    """Leitet yt-dlp-Meldungen in unser Logging um."""

    def debug(self, msg: str) -> None:
        log.debug(msg)

    def info(self, msg: str) -> None:
        log.debug(msg)

    def warning(self, msg: str) -> None:
        log.warning(msg)

    def error(self, msg: str) -> None:
        log.debug(msg)  # Fehler kommen zusätzlich als Exception


def error_text(e: Exception) -> str:
    """Fehlermeldung von yt-dlp ohne „ERROR: [youtube] <ID>:“ davor."""
    text = re.sub(r"\x1b\[[0-9;]*m", "", str(e)).strip()
    text = re.sub(r"^(?:ERROR:\s*)+", "", text)
    return re.sub(r"^\[[\w:+-]+\]\s+[\w-]+:\s+", "", text)


def ydl_auth_options(cfg: YouTubeConfig) -> dict:
    if cfg.cookies_file:
        return {"cookiefile": str(cfg.cookies_file)}
    # (Browser, Profil, Schlüsselbund, Container)
    return {"cookiesfrombrowser": (cfg.browser, cfg.browser_profile, None, None)}


def tracks_from_entries(entries: Iterable[dict | None]) -> list[Track]:
    tracks: list[Track] = []
    for entry in entries:
        if not entry or not entry.get("id"):
            name = (entry or {}).get("title") or "Eintrag ohne Titel"
            tracks.append(
                Track(
                    source=Source.YOUTUBE,
                    source_id=f"unlesbar:{name}",
                    title=name,
                    raw=name,
                    status=Status.SKIPPED,
                    note="YouTube nennt kein Video dazu",
                )
            )
            continue
        video_id = entry["id"]
        raw_title = entry.get("title") or ""
        url = f"https://www.youtube.com/watch?v={video_id}"
        if raw_title.strip().lower() in UNAVAILABLE_TITLES:
            tracks.append(
                Track(
                    source=Source.YOUTUBE,
                    source_id=video_id,
                    youtube_id=video_id,
                    title=raw_title,
                    raw=url,
                    status=Status.SKIPPED,
                    note="Video nicht verfügbar (privat oder gelöscht)",
                )
            )
            continue
        artist, title = parse_video_title(raw_title, entry.get("channel") or entry.get("uploader"))
        duration = entry.get("duration")
        tracks.append(
            Track(
                source=Source.YOUTUBE,
                source_id=video_id,
                artist=artist,
                title=title or raw_title,
                duration=int(duration) if duration else None,
                youtube_id=video_id,
                raw=f"{raw_title} | {url}",
            )
        )
    return tracks


def fetch_watch_later(cfg: YouTubeConfig) -> list[Track]:
    from yt_dlp import YoutubeDL
    from yt_dlp.utils import DownloadError

    opts = {
        "quiet": True,
        "color": "no_color",
        "skip_download": True,
        "extract_flat": "in_playlist",
        "logger": YdlLogger(),
        **ydl_auth_options(cfg),
    }
    try:
        with YoutubeDL(opts) as ydl:
            info = ydl.extract_info(cfg.playlist, download=False)
    except DownloadError as e:
        raise YouTubeError(
            f"{error_text(e)}\nHinweis: Bist du in {cfg.browser} bei YouTube eingeloggt? "
            "Ggf. browser_profile oder cookies_file in config.toml setzen."
        ) from e
    except Exception as e:  # z. B. Cookie-Datenbank nicht gefunden
        raise YouTubeError(f"Cookies aus {cfg.browser} nicht lesbar: {e}") from e
    if not info:
        raise YouTubeError("Leere Antwort von YouTube")
    return tracks_from_entries(info.get("entries") or [])

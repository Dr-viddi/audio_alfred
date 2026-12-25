"""Prüft, ob auf diesem PC alles eingerichtet ist (alfred check)."""

from __future__ import annotations

import os
import shutil
import sysconfig
from collections.abc import Callable
from dataclasses import dataclass

import requests

from .config import Config
from .downloader import SetupError, ensure_ready
from .sources import deezer
from .sources.youtube import YdlLogger, error_text, ydl_auth_options


@dataclass
class CheckResult:
    name: str
    ok: bool | None  # None = nicht eingerichtet, aber auch nicht nötig
    message: str


def check_download(cfg: Config) -> CheckResult:
    try:
        ensure_ready(cfg.music_dir)
        probe = cfg.music_dir / ".alfred-test"
        probe.write_bytes(b"")
        probe.unlink()
    except (SetupError, OSError) as e:
        return CheckResult("Musikordner und ffmpeg", False, str(e))
    return CheckResult("Musikordner und ffmpeg", True, str(cfg.music_dir))


def check_deno(_cfg: Config) -> CheckResult:
    search = os.pathsep.join([sysconfig.get_path("scripts"), os.environ.get("PATH", "")])
    path = shutil.which("deno", path=search)
    if path:
        return CheckResult("Deno (für YouTube)", True, path)
    return CheckResult("Deno (für YouTube)", False, "nicht gefunden – bitte „uv sync“ ausführen")


def check_youtube(cfg: Config) -> CheckResult:
    name = "YouTube-Anmeldung"
    if not cfg.youtube.enabled:
        return CheckResult(name, None, "ausgeschaltet")
    from yt_dlp import YoutubeDL

    opts = {"quiet": True, "color": "no_color", "logger": YdlLogger(), **ydl_auth_options(cfg.youtube)}
    try:
        with YoutubeDL(opts) as ydl:
            cookies = {c.name for c in ydl.cookiejar if c.domain.endswith("youtube.com")}
    except Exception as e:  # Browser fehlt, Profil falsch, Datei gesperrt …
        return CheckResult(name, False, error_text(e))
    where = cfg.youtube.cookies_file or cfg.youtube.browser
    if "LOGIN_INFO" in cookies:
        return CheckResult(name, True, f"angemeldet ({where})")
    return CheckResult(name, False, f"in {where} bist du nicht bei YouTube angemeldet")


def check_deezer(cfg: Config, session: requests.Session) -> CheckResult:
    if not cfg.deezer.enabled:
        return CheckResult("Deezer", None, "ausgeschaltet")
    if not cfg.deezer.user_id:
        return CheckResult("Deezer", None, "keine Deezer-ID eingetragen (optional)")
    try:
        data = deezer.get_json(session, f"{deezer.API}/user/{cfg.deezer.user_id}/tracks", {"limit": 1})
    except (deezer.DeezerError, requests.RequestException, ValueError) as e:
        return CheckResult("Deezer", False, str(e))
    return CheckResult("Deezer", True, f"{data.get('total', '?')} Favoriten")


def check_telegram(cfg: Config) -> CheckResult:
    if not cfg.telegram.enabled:
        return CheckResult("Telegram", None, "ausgeschaltet (optional)")
    if not cfg.telegram.configured:
        return CheckResult("Telegram", False, "api_id, api_hash oder channel fehlt in config.toml")
    if not cfg.telegram_session.with_suffix(".session").exists():
        return CheckResult("Telegram", False, "noch nicht angemeldet: uv run alfred telegram-login")
    return CheckResult("Telegram", True, f"eingerichtet, Kanal „{cfg.telegram.channel}“")


def run_checks(cfg: Config, session: requests.Session) -> list[CheckResult]:
    checks: list[Callable[[], CheckResult]] = [
        lambda: check_download(cfg),
        lambda: check_deno(cfg),
        lambda: check_youtube(cfg),
        lambda: check_deezer(cfg, session),
        lambda: check_telegram(cfg),
    ]
    return [check() for check in checks]

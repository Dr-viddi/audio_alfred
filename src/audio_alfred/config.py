"""Einstellungen aus config.toml laden."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_CONFIG_NAME = "config.toml"


class ConfigError(Exception):
    pass


@dataclass
class YouTubeConfig:
    enabled: bool = True
    browser: str = "firefox"
    browser_profile: str | None = None
    cookies_file: Path | None = None
    playlist: str = ":ytwatchlater"


@dataclass
class DeezerConfig:
    enabled: bool = True
    user_id: str = ""


@dataclass
class TelegramConfig:
    enabled: bool = False
    api_id: int = 0
    api_hash: str = ""
    channel: str = ""

    @property
    def configured(self) -> bool:
        return bool(self.api_id and self.api_hash and self.channel)


@dataclass
class ShazamConfig:
    enabled: bool = True
    import_dir: Path = Path("imports/shazam")


@dataclass
class DownloadConfig:
    # Pause zwischen zwei Songs, damit YouTube nicht wegen zu vieler Anfragen sperrt.
    pause_seconds: float = 5.0


@dataclass
class Config:
    music_dir: Path
    data_dir: Path
    youtube: YouTubeConfig = field(default_factory=YouTubeConfig)
    deezer: DeezerConfig = field(default_factory=DeezerConfig)
    telegram: TelegramConfig = field(default_factory=TelegramConfig)
    shazam: ShazamConfig = field(default_factory=ShazamConfig)
    download: DownloadConfig = field(default_factory=DownloadConfig)

    @property
    def db_path(self) -> Path:
        return self.data_dir / "alfred.db"

    @property
    def telegram_session(self) -> Path:
        # Telethon hängt ".session" selbst an.
        return self.data_dir / "telegram"


def _resolve(base: Path, value: str | None) -> Path | None:
    if not value:
        return None
    p = Path(value).expanduser()
    return p if p.is_absolute() else (base / p)


def _section(data: dict, name: str) -> dict:
    value = data.get(name, {})
    if not isinstance(value, dict):
        raise ConfigError(f"[{name}] muss ein Abschnitt sein")
    return value


def load_config(path: Path) -> Config:
    if not path.exists():
        raise ConfigError(
            f"Keine Konfiguration gefunden: {path}\n"
            "Kopiere config.example.toml nach config.toml und passe sie an."
        )
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as e:
        raise ConfigError(f"{path}: {e}") from e

    base = path.resolve().parent
    general = _section(data, "general")
    yt = _section(data, "youtube")
    dz = _section(data, "deezer")
    tg = _section(data, "telegram")
    sz = _section(data, "shazam")
    dl = _section(data, "download")

    music_dir = _resolve(base, general.get("music_dir"))
    if music_dir is None:
        raise ConfigError("[general] music_dir fehlt")

    try:
        api_id = int(tg.get("api_id", 0) or 0)
    except (TypeError, ValueError) as e:
        raise ConfigError("[telegram] api_id muss eine Zahl sein") from e
    try:
        pause = max(0.0, float(dl.get("pause_seconds", 5)))
    except (TypeError, ValueError) as e:
        raise ConfigError("[download] pause_seconds muss eine Zahl sein") from e

    return Config(
        music_dir=music_dir,
        data_dir=_resolve(base, general.get("data_dir", "data")),
        youtube=YouTubeConfig(
            enabled=bool(yt.get("enabled", True)),
            browser=str(yt.get("browser", "firefox")),
            browser_profile=yt.get("browser_profile") or None,
            cookies_file=_resolve(base, yt.get("cookies_file")),
            playlist=str(yt.get("playlist", ":ytwatchlater")),
        ),
        deezer=DeezerConfig(
            enabled=bool(dz.get("enabled", True)),
            user_id=str(dz.get("user_id", "") or "").strip(),
        ),
        telegram=TelegramConfig(
            enabled=bool(tg.get("enabled", False)),
            api_id=api_id,
            api_hash=str(tg.get("api_hash", "")).strip(),
            channel=str(tg.get("channel", "")).strip(),
        ),
        shazam=ShazamConfig(
            enabled=bool(sz.get("enabled", True)),
            import_dir=_resolve(base, sz.get("import_dir", "imports/shazam")),
        ),
        download=DownloadConfig(pause_seconds=pause),
    )

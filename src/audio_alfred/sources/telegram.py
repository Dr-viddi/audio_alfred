"""Telegram-Posteingang: einen privaten Kanal (oder „me“ = Gespeicherte Nachrichten) auslesen.

Gelesen wird mit Telethon über das eigene Konto. Telegram speichert den Verlauf dauerhaft,
deshalb muss nichts dauerhaft laufen: bei jedem Sync werden nur neue Nachrichten geholt.
Gelesen wird ausschließlich der in config.toml eingetragene Chat.
"""

from __future__ import annotations

import asyncio
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from ..config import TelegramConfig
from ..links import parse_message
from ..models import Source, Track
from ..resolvers import Resolver


class TelegramError(Exception):
    pass


@dataclass
class RawMessage:
    id: int
    date: datetime | None
    text: str
    urls: list[str]


def _message_urls(msg) -> list[str]:
    """Versteckte Links (Text mit Link) und Link-Vorschau einer Telethon-Nachricht."""
    from telethon.tl.types import MessageEntityTextUrl, MessageEntityUrl, MessageMediaWebPage

    urls: list[str] = []
    for entity, inner in msg.get_entities_text() or []:
        if isinstance(entity, MessageEntityTextUrl):
            urls.append(entity.url)
        elif isinstance(entity, MessageEntityUrl):
            urls.append(inner)
    media = getattr(msg, "media", None)
    if isinstance(media, MessageMediaWebPage):
        url = getattr(media.webpage, "url", None)
        if url:
            urls.append(url)
    return urls


def _client(cfg: TelegramConfig, session_path: Path):
    from telethon import TelegramClient

    session_path.parent.mkdir(parents=True, exist_ok=True)
    return TelegramClient(str(session_path), cfg.api_id, cfg.api_hash)


async def _find_chat(client, name: str):
    if name.lower() in ("me", "self"):
        return "me"
    if name.startswith("@") or name.lstrip("-").isdigit():
        return await client.get_entity(int(name) if name.lstrip("-").isdigit() else name)
    async for dialog in client.iter_dialogs():
        if dialog.name == name or dialog.name.casefold() == name.casefold():
            return dialog.entity
    raise TelegramError(
        f"Chat „{name}“ nicht gefunden. In config.toml den genauen Namen, @benutzername oder 'me' eintragen."
    )


async def _fetch(cfg: TelegramConfig, session_path: Path, after_id: int) -> list[RawMessage]:
    from telethon.tl.custom.message import Message

    client = _client(cfg, session_path)
    await client.connect()
    try:
        if not await client.is_user_authorized():
            raise TelegramError("Nicht bei Telegram angemeldet. Einmalig ausführen: alfred telegram-login")
        chat = await _find_chat(client, cfg.channel)
        out: list[RawMessage] = []
        async for msg in client.iter_messages(chat, min_id=after_id, reverse=True):
            if not isinstance(msg, Message) or getattr(msg, "action", None):
                continue  # Service-Nachrichten (Kanal erstellt o. ä.)
            out.append(RawMessage(msg.id, msg.date, msg.message or "", _message_urls(msg)))
        return out
    finally:
        await client.disconnect()


def fetch_messages(cfg: TelegramConfig, session_path: Path, after_id: int) -> list[RawMessage]:
    if not cfg.configured:
        raise TelegramError("Telegram ist in config.toml nicht vollständig eingerichtet")
    return asyncio.run(_fetch(cfg, session_path, after_id))


def login(cfg: TelegramConfig, session_path: Path) -> str:
    """Einmalige, interaktive Anmeldung (Telefonnummer, Code, ggf. Passwort)."""
    if not (cfg.api_id and cfg.api_hash):
        raise TelegramError("api_id und api_hash fehlen in config.toml (von my.telegram.org)")

    async def run() -> str:
        client = _client(cfg, session_path)
        await client.start()
        try:
            me = await client.get_me()
            if cfg.channel:
                await _find_chat(client, cfg.channel)
            return me.first_name or me.username or "?"
        finally:
            await client.disconnect()

    return asyncio.run(run())


def tracks_from_messages(messages: Iterable[RawMessage], resolver: Resolver) -> list[Track]:
    tracks: list[Track] = []
    for msg in messages:
        items = parse_message(msg.text, msg.urls)
        for i, item in enumerate(items):
            source_id = str(msg.id) if i == 0 else f"{msg.id}-{i}"
            raw = msg.text.strip() or (item.url or item.value)
            tracks.append(resolver.resolve(item, Source.TELEGRAM, source_id, msg.date, raw))
    return tracks

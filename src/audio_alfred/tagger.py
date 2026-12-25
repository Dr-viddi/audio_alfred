"""Tags und Cover in Audiodateien schreiben und die YouTube-ID wieder auslesen."""

from __future__ import annotations

import base64
import re
from dataclasses import dataclass
from pathlib import Path

import mutagen
from mutagen.flac import FLAC, Picture
from mutagen.id3 import APIC, COMM, ID3, TALB, TDRC, TIT2, TPE1
from mutagen.mp3 import MP3
from mutagen.mp4 import MP4, MP4Cover
from mutagen.oggopus import OggOpus
from mutagen.oggvorbis import OggVorbis

AUDIO_SUFFIXES = {".opus", ".m4a", ".mp3", ".ogg", ".flac"}
_VIDEO_ID = re.compile(r"youtube\.com/watch\?v=([A-Za-z0-9_-]{11})")


@dataclass(frozen=True)
class SongInfo:
    artist: str | None
    title: str | None
    album: str | None = None
    year: str | None = None


def write_tags(path: Path, song: SongInfo, video_url: str, cover_jpeg: bytes | None = None) -> None:
    """Schreibt Künstler, Titel, Album, Jahr, Cover und als Kommentar den YouTube-Link."""
    audio = mutagen.File(path)
    if isinstance(audio, (OggOpus, OggVorbis)):
        _write_vorbis(audio, song, video_url, cover_jpeg)
    elif isinstance(audio, MP4):
        _write_mp4(audio, song, video_url, cover_jpeg)
    elif isinstance(audio, MP3):
        _write_mp3(audio, song, video_url, cover_jpeg)
    else:
        raise ValueError(f"Unbekanntes Audioformat: {path.name}")
    audio.save()


def _write_vorbis(audio, song: SongInfo, video_url: str, cover: bytes | None) -> None:
    audio.delete()  # Reste aus dem YouTube-Container (Encoder, Videotitel)
    fields = {
        "artist": song.artist,
        "title": song.title,
        "album": song.album,
        "date": song.year,
        "comment": video_url,
    }
    for key, value in fields.items():
        if value:
            audio[key] = value
    if cover:
        pic = Picture()
        pic.type = 3  # Titelbild
        pic.mime = "image/jpeg"
        pic.data = cover
        audio["metadata_block_picture"] = base64.b64encode(pic.write()).decode("ascii")


def _write_mp4(audio: MP4, song: SongInfo, video_url: str, cover: bytes | None) -> None:
    fields = {
        "\xa9ART": song.artist,
        "\xa9nam": song.title,
        "\xa9alb": song.album,
        "\xa9day": song.year,
        "\xa9cmt": video_url,
    }
    for key, value in fields.items():
        if value:
            audio[key] = value
    if cover:
        audio["covr"] = [MP4Cover(cover, imageformat=MP4Cover.FORMAT_JPEG)]


def _write_mp3(audio: MP3, song: SongInfo, video_url: str, cover: bytes | None) -> None:
    audio.tags = ID3()
    for frame, value in ((TPE1, song.artist), (TIT2, song.title), (TALB, song.album), (TDRC, song.year)):
        if value:
            audio.tags.add(frame(encoding=3, text=value))
    audio.tags.add(COMM(encoding=3, lang="deu", desc="", text=video_url))
    if cover:
        audio.tags.add(APIC(encoding=3, mime="image/jpeg", type=3, desc="Cover", data=cover))


def read_cover(path: Path) -> tuple[bytes, str] | None:
    """Eingebettetes Cover und sein Bildtyp."""
    try:
        audio = mutagen.File(path)
    except (mutagen.MutagenError, OSError):
        return None
    if audio is None:
        return None
    if isinstance(audio, FLAC):
        return (audio.pictures[0].data, audio.pictures[0].mime) if audio.pictures else None
    if audio.tags is None:
        return None
    if isinstance(audio, MP4):
        covers = audio.tags.get("covr") or []
        if not covers:
            return None
        png = covers[0].imageformat == MP4Cover.FORMAT_PNG
        return bytes(covers[0]), "image/png" if png else "image/jpeg"
    if isinstance(audio.tags, ID3):
        pictures = audio.tags.getall("APIC")
        return (pictures[0].data, pictures[0].mime) if pictures else None
    for block in audio.tags.get("metadata_block_picture", []):
        try:
            picture = Picture(base64.b64decode(block))
        except (ValueError, mutagen.MutagenError):
            continue
        return picture.data, picture.mime
    return None


def read_video_id(path: Path) -> str | None:
    """Die YouTube-ID aus dem Kommentar einer Datei, die wir selbst getaggt haben."""
    try:
        audio = mutagen.File(path)
    except (mutagen.MutagenError, OSError):
        return None
    if audio is None or audio.tags is None:
        return None
    if isinstance(audio, MP4):
        values = audio.tags.get("\xa9cmt", [])
    elif isinstance(audio.tags, ID3):
        values = [str(f) for f in audio.tags.getall("COMM")]
    else:
        values = audio.tags.get("comment", [])
    for value in values:
        if m := _VIDEO_ID.search(str(value)):
            return m.group(1)
    return None

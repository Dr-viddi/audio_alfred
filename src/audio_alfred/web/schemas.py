"""Datenmodelle der API. Daraus entstehen die TypeScript-Typen des Frontends."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

SourceName = Literal["youtube", "deezer", "telegram", "shazam"]
YouTubeId = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{11}$")]


class ErrorMessage(BaseModel):
    detail: str


class Song(BaseModel):
    id: int
    artist: str | None
    title: str
    album: str | None
    duration: int | None
    source: SourceName  # auf welcher Liste der Song steht; die Musik kommt immer von YouTube
    downloaded_at: datetime | None
    video_url: str | None  # das Video, aus dem die Datei stammt
    file_name: str | None


SongText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]


class SongUpdate(BaseModel):
    artist: SongText
    title: SongText


class NameSuggestion(BaseModel):
    """Vorschlag für einen Song, dessen Künstler und Titel vertauscht aussehen."""

    song: Song  # wie er jetzt heißt
    artist: str
    title: str
    original: str | None  # ursprünglicher Name des Videos


EntryState = Literal["downloaded", "missing", "new", "review", "failed", "duplicate", "skipped"]


class Entry(BaseModel):
    """Ein Eintrag von einer deiner Listen. Jeder steht in genau einem Zustand."""

    id: int
    source: SourceName
    artist: str | None
    title: str
    state: EntryState
    reason: str | None  # warum er in diesem Zustand ist
    first_seen: datetime
    original: str | None  # wie er auf der Liste hieß
    video_url: str | None
    file_name: str | None


class HistoryEvent(BaseModel):
    at: datetime
    text: str


class EntryDetail(BaseModel):
    entry: Entry
    history: list[HistoryEvent]  # Ältestes zuerst
    duplicate_of: Entry | None
    duplicates: list[Entry]  # Einträge, die als Duplikat hiervon gelten
    can_load: bool  # lässt sich noch (einmal) anfordern


class SyncProblem(BaseModel):
    """Etwas, das beim letzten Lauf nicht geklappt hat."""

    subject: str  # Quelle oder Song
    message: str


class SyncResult(BaseModel):
    downloaded: int
    stopped: bool
    problems: list[SyncProblem]


class SyncStatus(BaseModel):
    state: Literal["idle", "collecting", "checking", "matching", "downloading"]
    stopping: bool
    current: str | None  # Song, der gerade bearbeitet wird
    current_source: SourceName | None  # und auf welcher Liste er steht
    index: int  # bearbeiteter Song in diesem Schritt, ab 1
    total: int
    downloaded: int  # geladene Songs insgesamt
    waiting: int  # erfasst, aber noch nicht geladen
    review: int  # Songs auf der Prüfliste
    failed: int  # Songs, die sich nicht laden ließen
    names: int  # Songs, deren Künstler und Titel vermutlich vertauscht sind
    missing: int  # geladene Songs, deren Datei nicht mehr da ist
    last_result: SyncResult | None


class FailedSong(BaseModel):
    id: int
    artist: str | None
    title: str
    source: SourceName
    reason: str
    video_url: str
    # Was beim nächsten Sync passiert: noch ein Versuch, Ersatz suchen, oder nichts mehr
    next_step: Literal["retry", "replace", "none"]


class ReviewCandidate(BaseModel):
    youtube_id: YouTubeId
    artist: str | None
    title: str
    album: str | None
    duration: int | None
    differences: list[str]  # leer = passt wahrscheinlich


class ReviewItem(BaseModel):
    id: int
    source: SourceName
    artist: str | None
    title: str | None
    album: str | None
    duration: int | None
    cover_url: str | None
    original: str | None  # Originaltext oder -link, wenn der Song nicht erkannt wurde
    note: str | None
    candidates: list[ReviewCandidate]


class ReviewChoice(BaseModel):
    youtube_id: YouTubeId


class ReviewChoiceResult(BaseModel):
    duplicate: bool  # dieses Video hast du schon


class ReviewSearch(BaseModel):
    text: Annotated[str, Field(min_length=1, max_length=300)]


class TelegramSettings(BaseModel):
    state: Literal["off", "needs_login", "ready"]
    api_id: int | None
    api_hash_set: bool  # der Wert selbst verlässt das Backend nie
    channel: str


class Settings(BaseModel):
    music_dir: str
    youtube_enabled: bool
    deezer_user_id: str
    telegram: TelegramSettings


class SettingsUpdate(BaseModel):
    music_dir: Annotated[str, Field(min_length=1)]
    youtube_enabled: bool
    deezer_user_id: Annotated[str, Field(pattern=r"^\d*$")]


class Check(BaseModel):
    name: str
    state: Literal["ok", "problem", "off"]
    message: str


class TelegramCodeRequest(BaseModel):
    api_id: Annotated[int, Field(gt=0)]
    api_hash: str | None  # None = gespeicherten Wert behalten
    channel: Annotated[str, Field(min_length=1)]
    phone: Annotated[str, Field(pattern=r"^\+[\d ]{6,20}$")]


class TelegramCodeResult(BaseModel):
    state: Literal["code_sent", "ready"]  # ready = war schon angemeldet


class TelegramLogin(BaseModel):
    code: str | None = None
    password: str | None = None


class TelegramLoginResult(BaseModel):
    state: Literal["ready", "password_needed"]


class ShazamSong(BaseModel):
    """Ein Song aus dem Shazam-Export, mehrfach erkannte zusammengefasst."""

    id: Annotated[str, Field(min_length=1)]
    artist: str | None
    title: Annotated[str, Field(min_length=1)]
    count: Annotated[int, Field(ge=1)]  # wie oft erkannt
    last_at: datetime | None  # zuletzt erkannt
    known: bool  # schon geladen oder vorgemerkt


class ShazamPreview(BaseModel):
    songs: list[ShazamSong]
    unreadable: list[str]  # Zeilen ohne Songtitel


class ShazamSelection(BaseModel):
    songs: list[ShazamSong]


class ShazamImport(BaseModel):
    songs: int  # neu vorgemerkt

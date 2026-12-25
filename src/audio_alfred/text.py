"""Titel zerlegen und Songs vergleichbar machen."""

from __future__ import annotations

import re
import unicodedata

# Zusätze in Videotiteln, die nichts über den Song aussagen.
_NOISE_WORDS = (
    r"official|offizielles?|oficial|officiel(?:le)?|ufficiale"
    r"|music\s*video|musikvideo|video\s*clip|videoclip|clip|video|audio|mv|m/v"
    r"|lyrics?|lyric\s*video|songtext|visuali[sz]er|hd|hq|4k|8k|uhd|full\s*hd|1080p|720p"
    r"|explicit|clean|remaster(?:ed)?|remastered\s*version|\d{4}\s*remaster(?:ed)?"
    r"|remaster(?:ed)?\s*\d{4}|out\s*now|new\s*song|premiere"
)
_NOISE_TOKEN = rf"(?:{_NOISE_WORDS})"
# Ein Klammerinhalt gilt als Rauschen, wenn er nur aus Rausch-Wörtern besteht.
_NOISE_CONTENT = re.compile(
    rf"^\s*(?:{_NOISE_TOKEN}[\s/&+,.\-|]*)+$",
    re.IGNORECASE,
)
_BRACKETS = re.compile(r"\s*[\(\[【「](?P<inner>[^\)\]】」]*)[\)\]】」]")
_FEAT_BRACKET = re.compile(
    r"\s*[\(\[]\s*(?:feat\.?|ft\.?|featuring|with)\s+[^\)\]]*[\)\]]", re.IGNORECASE
)
_FEAT_TAIL = re.compile(r"\s+(?:feat\.?|ft\.?|featuring)\s+.*$", re.IGNORECASE)
_REMASTER_TAIL = re.compile(
    r"\s+-\s+(?:\d{4}\s+)?remaster(?:ed)?(?:\s+\d{4})?(?:\s+version)?\s*$", re.IGNORECASE
)
_SEPARATORS = (" - ", " – ", " — ", " -- ", " ~ ")
_ARTIST_SPLIT = re.compile(
    r"\s*(?:,|&|\+|\bx\b|\band\b|\bund\b|\bfeat\.?|\bft\.?|\bfeaturing\b|\bvs\.?|\bwith\b)\s*",
    re.IGNORECASE,
)


# Wörter, die eine andere Fassung des Songs bezeichnen.
_VERSION = re.compile(
    r"\b(?:live|remix(?:ed)?|rmx|mix|mashup|medley|cover|acoustic|akustik|akustisch|unplugged|instrumental|karaoke"
    r"|edit|version|demo|sessions?|reprise|duett?|bootleg|sped\s*up|slowed|nightcore|orchestral?)\b",
    re.IGNORECASE,
)


# „Duett Version“, „Akustikversion“, „De Hofnar Edit“: Das Wort davor macht die Fassung aus …
_QUALIFIED_VERSION = re.compile(r"([\w'’]+?)(?:[\s-]+(?:version|edit|mix)|version)\b", re.IGNORECASE)
# … außer bei diesen, die nur die gewöhnliche Aufnahme meinen.
_NEUTRAL_QUALIFIERS = {
    "album", "single", "radio", "original", "main", "standard", "studio", "video", "full", "official", "the",
}


def version_words(title: str) -> set[str]:
    """Hinweise auf eine besondere Fassung, z. B. {"live"} oder {"duett", "version"}."""
    words = {m.group(0).casefold() for m in _VERSION.finditer(title)}
    qualifiers = {m.group(1).casefold() for m in _QUALIFIED_VERSION.finditer(title)}
    return words | (qualifiers - _NEUTRAL_QUALIFIERS)


def strip_noise(title: str) -> str:
    """Entfernt Zusätze wie „(Official Video)“ oder „[HD]“, lässt „(Remix)“ stehen."""

    def repl(m: re.Match) -> str:
        return "" if _NOISE_CONTENT.match(m.group("inner")) else m.group(0)

    cleaned = _BRACKETS.sub(repl, title)
    # „Song | Official Video“ – Rauschen hinter einem senkrechten Strich
    parts = [p for p in re.split(r"\s+\|\s+", cleaned) if not _NOISE_CONTENT.match(p)]
    cleaned = " | ".join(parts) if parts else cleaned
    return re.sub(r"\s{2,}", " ", cleaned).strip(" -–—|")


def clean_channel(channel: str | None) -> str | None:
    """„Artist - Topic“ → „Artist“, „ArtistVEVO“ → „Artist“."""
    if not channel:
        return None
    name = re.sub(r"\s*-\s*Topic$", "", channel.strip(), flags=re.IGNORECASE)
    name = re.sub(r"\s*VEVO$", "", name, flags=re.IGNORECASE)
    name = re.sub(r"\s*\b(?:official|offiziell)\b\s*", " ", name, flags=re.IGNORECASE)
    return name.strip() or None


def split_artist_title(text: str) -> tuple[str | None, str]:
    """„Artist - Title“ → (Artist, Title). Ohne Trenner: (None, text)."""
    for sep in _SEPARATORS:
        if sep in text:
            artist, title = text.split(sep, 1)
            artist, title = artist.strip(), title.strip()
            if artist and title:
                return artist, title
    return None, text.strip()


# „Song | Napalm Records“ – Plattenfirma am Ende
_LABEL_TAIL = re.compile(r"\s+\|\s+[^|()\[\]]*\b(?:records|recordings|music|entertainment)\s*$", re.IGNORECASE)
# „Song @festival“ – angehängtes Profil, aber nicht „feat. @kuenstler“
_HANDLE_TAIL = re.compile(r"(?<!feat\.)(?<!ft\.)(?<!\bx)(?<!&)(?<!with)(?<!mit)(?<!by)\s+@[\w.-]+\s*$", re.IGNORECASE)
_QUOTE_CHARS = "\"„“”«»"
_QUOTED_START = re.compile(rf"^[{_QUOTE_CHARS}](?P<inner>[^{_QUOTE_CHARS}]+)[{_QUOTE_CHARS}](?=\s|$)")


def explicit_artist_title(title: str) -> tuple[str | None, str]:
    """Künstler und Titel, wenn sie im Videotitel stehen („Künstler - Titel“)."""
    cleaned = _HANDLE_TAIL.sub("", _LABEL_TAIL.sub("", strip_noise(title)))
    artist, song = split_artist_title(strip_noise(cleaned))
    if artist and any(version_words(m.group("inner")) for m in _BRACKETS.finditer(artist)):
        # „Song (Acoustic Cover) - Künstler“: Fassungen stehen beim Titel, nicht beim Künstler.
        artist, song = song, artist
    # Anführungszeichen um den ganzen Titel weglassen: „"Balloons"“ → „Balloons“
    song = _QUOTED_START.sub(lambda m: m.group("inner"), strip_noise(song))
    return artist, song


def parse_video_title(title: str, channel: str | None = None) -> tuple[str | None, str]:
    """Künstler und Titel aus einem YouTube-Videotitel raten."""
    artist, song = explicit_artist_title(title)
    if artist:
        return artist, song
    artist = clean_channel(channel)
    # „Künstler | Song“ auf dem Kanal des Künstlers
    left, sep, right = song.partition(" | ")
    if sep and artist and right.strip() and fold(left) == fold(artist):
        return left.strip(), right.strip()
    return artist, song


def fold(text: str) -> str:
    """Vergleichsform: klein, ohne Akzente und Satzzeichen."""
    text = unicodedata.normalize("NFKD", text.casefold())
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = text.replace("ß", "ss")
    text = re.sub(r"[^\w]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def primary_artist(artist: str) -> str:
    first = _ARTIST_SPLIT.split(artist.strip(), maxsplit=1)[0]
    return first or artist


def normalize_title(title: str) -> str:
    t = _FEAT_BRACKET.sub("", title)
    t = strip_noise(t)
    t = _FEAT_TAIL.sub("", t)
    t = _REMASTER_TAIL.sub("", t)
    return fold(t)


def dedup_keys(artist: str | None, title: str | None) -> list[str]:
    """Der Schlüssel in beiden Richtungen, für Videos, die „Titel - Künstler“ heißen."""
    return [key for key in (dedup_key(artist, title), dedup_key(title, artist)) if key]


def dedup_key(artist: str | None, title: str | None) -> str | None:
    """Schlüssel, um denselben Song aus verschiedenen Quellen zu erkennen."""
    if not artist or not title:
        return None
    a = fold(primary_artist(artist))
    t = normalize_title(title)
    if not a or not t:
        return None
    return f"{a}|{t}"

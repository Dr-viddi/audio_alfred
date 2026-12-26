# audio_alfred – Plan

Lieblingsmusik aus **YouTube „Später ansehen"**, **Deezer-Favoriten**, **Shazam** und
einem **Telegram-Posteingang** in einem lokalen Ordner sammeln. Per Hand gestartet,
lädt nur neu dazugekommene Songs.

## Rahmenbedingungen (entschieden)

| Thema            | Entscheidung                                                          |
|------------------|-----------------------------------------------------------------------|
| PC               | Windows                                                               |
| Handy            | Android                                                               |
| Browser          | Firefox (für die YouTube-Cookies)                                     |
| YouTube-Liste    | „Später ansehen" enthält nur Musik → alles wird geladen               |
| Qualität         | Beste Audiospur ohne Umwandlung (Opus ca. 160 kbps, kein Premium)     |
| Deezer & Shazam  | Songinfos von dort, Audio per **Abgleich mit YouTube Music**          |
| Shazam           | Laufend über Telegram teilen, ältere Shazams einmalig per CSV-Import  |
| Ziel             | `D:\Musik`, flach: `Künstler - Titel.opus`                            |
| Start            | Per Hand (Doppelklick auf `sync.bat`), lädt nur Neues                 |

Deezer-Streams werden **nicht** entschlüsselt (Kopierschutz, §95a UrhG). Von Deezer
kommt nur die Liste, das Audio kommt immer von YouTube.

Persönliche Angaben (Deezer-User-ID, Telegram-Zugangsdaten) stehen nur in der lokalen
`config.toml` bzw. Sitzungsdatei, beide in `.gitignore`, nie im Repo.

## Ablauf

```
 YouTube WL ──► Video-IDs ───────────────────────────┐
 Telegram   ──► Links/Text ─┬─ YouTube-Link ─────────┤
                            └─ Deezer/Shazam/Text ─┐ │
 Deezer     ──► Favoriten ─────────────────────────┤ ├─► Download ─► Tags ─► D:\Musik
 Shazam-CSV ──► Songs ─────────────────────────────┴─► Abgleich (YT Music)
                                    │
                          SQLite: was ist schon da, Prüfliste, Fehler, Duplikate
```

## Die Quellen

### YouTube „Später ansehen"
- Die offizielle API liefert die Liste nicht. Deshalb liest **yt-dlp** sie mit den
  Firefox-Cookies aus (`--cookies-from-browser firefox`, `:ytwatchlater`).
- Künstler und Titel kommen aus den Musikinfos von YouTube. Fehlen sie, wird der
  Videotitel zerlegt („Künstler – Titel (Official Video)").

### Deezer-Favoriten
Nur die Liste (Künstler, Titel, Album, Dauer, ISRC, Cover). Wege in dieser Reihenfolge:
1. Öffentliche API: `api.deezer.com/user/<ID>/tracks` (ohne Login, falls das Profil das erlaubt)
2. Eigene Deezer-API-App mit Login (falls Deezer neue Apps zulässt)
3. Deezer-Login-Cookie aus Firefox, nur zum Lesen der eigenen Favoritenliste
4. Notlösung: DSGVO-Datenexport von Deezer als Datei einlesen

### Telegram-Posteingang (neu)
Songs aus **jeder** App über „Teilen" an Telegram schicken: Shazam, YouTube, Deezer,
Radio-Apps, Links von Freunden oder einfach Text wie „Künstler - Titel".

**Umsetzung: privater Kanal, ausgelesen mit Telethon**
- Du legst einen privaten Kanal an, z. B. „Alfred 🎵", und teilst Songs dorthin.
- Bei `alfred sync` liest das Tool mit **Telethon** (Telegram-API mit deinem eigenen
  Konto) alle Nachrichten seit der zuletzt verarbeiteten. Telegram behält den Verlauf
  dauerhaft, also muss **nichts rund um die Uhr laufen**.
- Einmalig: `api_id` und `api_hash` auf my.telegram.org anlegen und am PC mit Code
  anmelden. Die Sitzungsdatei gibt vollen Zugriff auf dein Telegram-Konto. Sie bleibt
  lokal und kommt nicht ins Repo. Das Tool liest ausschließlich diesen einen Kanal.

**Warum kein klassischer Bot (vorerst):** Ein Bot bekommt Nachrichten nur, solange er
läuft. Telegram hebt nicht abgeholte Nachrichten für Bots höchstens **24 Stunden** auf,
danach sind sie weg. Weil der Sync nur ab und zu läuft, bräuchte ein Bot einen Rechner,
der immer an ist (Raspberry Pi, kleiner Server). Vorteil eines Bots wäre die sofortige
Rückmeldung („✅ erkannt: Künstler – Titel"). Das kommt als Ausbaustufe in Frage.

**Was erkannt wird:**
| Eingang                                         | Verarbeitung                                    |
|-------------------------------------------------|-------------------------------------------------|
| `youtube.com/watch?v=…`, `youtu.be/…`, `music.youtube.com/…` | direkt laden                        |
| `deezer.com/track/…`, `link.deezer.com/…` (Kurzlink auflösen) | Deezer-Katalog-API (kein Login) → Abgleich |
| `shazam.com/track/…`, `shazam.com/song/…`       | Künstler und Titel aus dem Teilen-Text bzw. der Seite → Abgleich |
| `open.spotify.com/track/…` (Bonus)              | Titel aus den Seiten-Metadaten → Abgleich       |
| Freier Text „Künstler - Titel"                  | direkt → Abgleich                               |
| Nicht erkannt                                   | landet in der Prüfliste                         |

### Shazam
- **Laufend:** In Shazam (Android) auf Teilen tippen → Telegram-Kanal. Das ist ein Tipp
  pro Song, und du entscheidest bewusst, was du willst.
- **Ältere Shazams einmalig:** Datenexport als CSV in `imports/shazam/` legen. Ob und wie
  der Export unter Android geht, prüfen wir. Laut Anleitungen von Drittanbietern enthält
  er eine `SyncedSongs.csv` (geprüft im Dezember 2026). Falls es nicht geht, teilst du die wichtigsten Songs von
  Hand an Telegram.

## Abgleich mit YouTube Music (Deezer, Shazam, Telegram-Text)
- Suche über `ytmusicapi` (kein Login nötig), Filter „Songs". Bevorzugt werden die
  offiziellen Studio-Audiospuren der „Künstler – Topic"-Kanäle.
- Bewertung pro Treffer: Ähnlichkeit von Künstler und Titel (`rapidfuzz`),
  Abweichung der Dauer (±3–5 s), ISRC wenn vorhanden.
- Sicherer Treffer → automatisch laden. Unsicherer Treffer → **Prüfliste**
  (`alfred review`). Kein Treffer → als „nicht gefunden" markieren.

## Datenhaltung (SQLite)
Tabelle `tracks`: Quelle, ID bei der Quelle, Künstler, Titel, Album, Dauer, ISRC,
YouTube-Video-ID, Trefferbewertung, Status (`neu`, `abgeglichen`, `prüfen`, `geladen`,
`fehlgeschlagen`, `übersprungen`), Dateipfad, Fehler, Versuche.
Tabelle `cursor`: pro Quelle der letzte verarbeitete Stand (z. B. letzte Telegram-Nachrichten-ID).

- **Nur Neues:** Was schon geladen ist, wird übersprungen.
- **Duplikate:** gleiche Video-ID, oder gleicher normalisierter Künstler und Titel
  (z. B. auf Deezer geliked *und* per Shazam geteilt).
- **Fehler** werden beim nächsten Lauf erneut versucht, höchstens N-mal.

## Bedienung
```
alfred sync            # alle Quellen holen, abgleichen, laden, Zusammenfassung anzeigen
alfred sync --dry-run  # nur anzeigen, was passieren würde
alfred review          # unsichere Treffer durchgehen
alfred status          # Übersicht
alfred telegram-login  # einmalige Anmeldung bei Telegram
sync.bat               # Doppelklick unter Windows = alfred sync
```
Einstellungen in `config.toml` (nicht im Repo, Vorlage: `config.example.toml`):
Musikordner, Browser, Deezer-User-ID, Telegram-Kanal und -Zugangsdaten, Shazam-Ordner,
Schwelle für sichere Treffer.

## Technik
- Python 3.12+, Paketverwaltung mit `uv`
- `yt-dlp` (Liste und Download), `ytmusicapi` (Suche), `telethon` (Telegram),
  `mutagen` (Tags und Cover), `rapidfuzz` (Vergleich), `requests`, `sqlite3`
- Unter Windows zusätzlich: **ffmpeg** per `winget`. **Deno** (yt-dlp braucht inzwischen eine
  JavaScript-Laufzeit für YouTube) kommt als Python-Paket automatisch mit.

```
audio_alfred/
├─ pyproject.toml
├─ config.example.toml
├─ sync.bat
├─ src/audio_alfred/
│  ├─ cli.py            # Befehle
│  ├─ config.py
│  ├─ db.py             # SQLite
│  ├─ models.py         # Track-Datenklasse
│  ├─ links.py          # Links/Text → Track (YouTube, Deezer, Shazam, Spotify, Text)
│  ├─ sources/
│  │  ├─ youtube.py     # Später ansehen
│  │  ├─ deezer.py      # Favoriten
│  │  ├─ telegram.py    # Kanal auslesen (Telethon)
│  │  └─ shazam.py      # CSV-Import
│  ├─ matcher.py        # Abgleich mit YouTube Music
│  ├─ downloader.py     # yt-dlp, beste Audiospur, keine Umwandlung
│  ├─ tagger.py         # Tags und Cover
│  └─ naming.py         # Windows-taugliche Dateinamen
└─ tests/
```

## Entwicklung und Test
Der Code entsteht in der Cloud-Session und wird mit Beispieldaten getestet.
Echte Läufe gegen YouTube, Deezer, Telegram und Shazam gehen nur auf dem Windows-PC
(Browser-Cookies; YouTube sperrt Server-IPs; Deezer ist aus der Cloud nicht erreichbar).
Ablauf: Code pushen → auf Windows `git pull` und starten → Ausgabe zurückmelden.

## Phasen
1. ✅ **Grundgerüst und Bestandsaufnahme** (YouTube auf Windows getestet, Telegram und Deezer noch offen):
   Config, DB, Link-Erkennung, alle Quellen auslesen (YouTube, Deezer, Telegram,
   Shazam-CSV), `alfred sync`, `--dry-run`, `status`, `list`, `export`.
2. ✅ **Download** (auf Windows getestet): yt-dlp mit bester Audiospur
   ohne Umwandlung, Tags, Cover, Dateinamen, nur Neues. Für alles mit YouTube-ID (Später
   ansehen, YouTube-Links aus Telegram). Dazu `alfred check` und `update.bat`.
3. ✅ **Abgleich** (Suche auf Windows getestet, Deezer und Shazam noch offen): Deezer, Shazam und Telegram-Text
   bei YouTube Music suchen, Bewertung nach Künstler, Titel, Länge und Fassung, Prüfliste mit
   `alfred review`. Der ISRC wird nicht gebraucht.
4. ✅ **Oberfläche** (auf Windows getestet): `Alfred.bat` startet ein lokales
   FastAPI-Backend und öffnet die Seite im Browser. Frontend mit React und TypeScript nach
   `frontend/CLAUDE.md`, bewusst größer als nötig, weil es auch zum Lernen dient. Bereiche: Songs
   mit Player, Prüfliste, Einstellungen.
   Nach dem ersten großen Lauf (729 von 738 Songs) dazugekommen: automatischer Ersatz für nicht
   mehr verfügbare Videos und eine Liste der fehlgeschlagenen Songs.
   Außerdem Künstler und Titel korrigieren. Vertauschte Namen findet `names.py` über den
   Deezer-Katalog; Vorschläge werden nie ohne Bestätigung übernommen, weil Cover oft mehrdeutig sind.

5. ✅ **Große Listen** (Shazam mit rund 3900 Songs): Vorschau mit Auswahl vor dem Import, Suche und
   Download in Portionen (`pipeline.py`). Songs ohne Länge werden zuerst im Deezer-Katalog
   nachgeschlagen (`catalog.py`), weil ein Treffer bei YouTube Music erst mit der Länge sicher ist.

6. ✅ **Transparenz:** Tabelle `events` mit dem Verlauf jedes Eintrags, geschrieben in den Methoden
   von `db.py`, damit nichts vergessen wird. Seite „Einträge“, Prüfung auf fehlende Dateien
   (`files.py`), Sicherung vor jedem Lauf (`backup.py`). Unlesbare Einträge werden als
   „übersprungen“ gespeichert statt ausgelassen.

Offene Aufgaben und Ideen stehen in [TODO.md](TODO.md).

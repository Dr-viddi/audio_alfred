# audio_alfred – Plan

Lieblingsmusik aus **YouTube „Später ansehen"**, **Deezer-Favoriten** und **Shazam**
in einem lokalen Ordner sammeln. Per Hand gestartet, lädt nur neu dazugekommene Songs.

## Rahmenbedingungen (entschieden)

| Thema            | Entscheidung                                                         |
|------------------|----------------------------------------------------------------------|
| System           | Windows                                                              |
| YouTube-Liste    | „Später ansehen" enthält nur Musik → alles wird geladen              |
| Qualität         | Beste verfügbare Audiospur, **keine Umwandlung** (Opus oder M4A)     |
| Deezer & Shazam  | Songinfos von dort, Audio per **Abgleich mit YouTube Music**         |
| Ziel             | Ein Ordner, flach: `Künstler - Titel.opus`                           |
| Start            | Per Hand (Doppelklick auf `sync.bat`), lädt nur Neues                |

Deezer-Streams werden **nicht** entschlüsselt (Kopierschutz, §95a UrhG). Von Deezer
kommt nur die Liste, das Audio kommt immer von YouTube.

## Ablauf

```
 YouTube WL ──► Videos ──────────────────────────┐
 Deezer     ──► Favoriten ─┐                     ├─► Download ─► Tags ─► Musikordner
 Shazam     ──► Songs ─────┴─► Abgleich (YT Music)┘   (yt-dlp)   (mutagen)
                                    │
                          SQLite: was ist schon da, Prüfliste, Fehler, Duplikate
```

## Die drei Quellen

### YouTube „Später ansehen"
- Die offizielle API liefert die Liste nicht. Deshalb liest **yt-dlp** sie mit den
  Cookies des eingeloggten Browsers aus (`:ytwatchlater`).
- Auf Windows geht das nur mit **Firefox** zuverlässig. Chrome und Edge verschlüsseln
  Cookies seit 2024 so, dass andere Programme sie nicht lesen können. Notlösung:
  `cookies.txt` mit einer Browser-Erweiterung exportieren.
- Künstler und Titel kommen aus den Musikinfos von YouTube. Fehlen sie, wird der
  Videotitel zerlegt („Künstler – Titel (Official Video)").
- Qualität: Opus mit ca. 160 kbps, mit YouTube Premium ca. 256 kbps.

### Deezer-Favoriten
Nur die Liste (Künstler, Titel, Album, Dauer, ISRC, Cover). Der Weg wird in Phase 1 auf
Windows getestet, in dieser Reihenfolge:
1. Öffentliche API mit Deezer-User-ID (falls die Favoriten ohne Login sichtbar sind)
2. Eigene Deezer-API-App mit Login (falls Deezer neue Apps zulässt)
3. Deezer-Login-Cookie aus Firefox, nur zum Lesen der eigenen Favoritenliste
4. Notlösung: DSGVO-Datenexport von Deezer als Datei einlesen

### Shazam
Shazam hat keine offizielle Schnittstelle, und die Anmeldung im Desktop-Browser gibt es
nicht mehr. Mögliche Wege:
- **A) Datei-Import:** Ab und zu den Datenexport anfordern (laut Anleitungen von
  Drittanbietern enthält er eine `SyncedShazams.csv`) und in `imports/shazam/` legen.
  Das Tool übernimmt nur neue Einträge.
- **B) Ohne Code:** Erkannte Songs in Shazam direkt in Deezer öffnen und dort liken.
  Dann übernimmt der Deezer-Weg alles automatisch.

Welcher Weg passt, hängt vom Handy ab (iPhone oder Android), siehe offene Fragen.

## Abgleich mit YouTube Music (Deezer und Shazam)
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

- **Nur Neues:** Was schon geladen ist, wird übersprungen.
- **Duplikate:** gleiche Video-ID, oder gleicher normalisierter Künstler und Titel
  (z. B. auf Deezer geliked *und* bei Shazam erkannt).
- **Fehler** werden beim nächsten Lauf erneut versucht, höchstens N-mal.

## Bedienung
```
alfred sync            # Listen holen, abgleichen, laden, Zusammenfassung anzeigen
alfred sync --dry-run  # nur anzeigen, was passieren würde
alfred review          # unsichere Treffer durchgehen
alfred status          # Übersicht
sync.bat               # Doppelklick unter Windows = alfred sync
```
Einstellungen in `config.toml`: Musikordner, Browser, Deezer-User-ID, Shazam-Ordner,
Schwelle für sichere Treffer.

## Technik
- Python 3.12+, Paketverwaltung mit `uv`
- `yt-dlp` (Liste und Download), `ytmusicapi` (Suche), `mutagen` (Tags und Cover),
  `rapidfuzz` (Vergleich), `requests`, `sqlite3`
- Unter Windows zusätzlich nötig: **ffmpeg** und **Deno** (yt-dlp braucht inzwischen
  eine JavaScript-Laufzeit für YouTube). Beides per `winget`.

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
│  ├─ sources/
│  │  ├─ youtube.py     # Später ansehen
│  │  ├─ deezer.py      # Favoriten
│  │  └─ shazam.py      # CSV-Import
│  ├─ matcher.py        # Abgleich mit YouTube Music
│  ├─ downloader.py     # yt-dlp, beste Audiospur, keine Umwandlung
│  ├─ tagger.py         # Tags und Cover
│  └─ naming.py         # Windows-taugliche Dateinamen
└─ tests/
```

## Entwicklung und Test
Der Code entsteht in der Cloud-Session und wird mit Beispieldaten getestet.
Echte Läufe gegen YouTube, Deezer und Shazam gehen nur auf dem Windows-PC (Browser-Cookies;
YouTube sperrt Server-IPs; Deezer ist aus der Cloud nicht erreichbar). Ablauf: Code
pushen → auf Windows `git pull` und starten → Ausgabe zurückmelden.

## Phasen
1. **Grundgerüst und Bestandsaufnahme:** Config, DB, alle drei Quellen auslesen,
   `alfred status` und `--dry-run`. Klärt, welcher Deezer- und Shazam-Weg funktioniert.
2. **Download „Später ansehen":** yt-dlp mit bester Audiospur ohne Umwandlung,
   Tags, Cover, Dateinamen, nur Neues.
3. **Abgleich Deezer und Shazam:** Suche bei YouTube Music, Bewertung, Prüfliste.
4. **Feinschliff:** Duplikate, erneute Versuche, `sync.bat`, Windows-Anleitung im README.
5. **Später, optional:** einheitliche Lautstärke (ReplayGain); bei Musikvideos aus
   „Später ansehen" stattdessen die Studio-Audiospur laden (ohne Intro und Sketche).

## Offene Fragen
1. iPhone oder Android? (bestimmt den Shazam-Weg)
2. Shazam: Datei-Import (A), Deezer-Like-Workflow (B) oder beides?
3. In welchem Browser bist du bei YouTube eingeloggt? (Firefox empfohlen)
4. Hast du YouTube Premium? (ca. 256 statt 160 kbps)
5. Deezer-User-ID (Zahl in `deezer.com/profile/…`) und: Ist dein Profil öffentlich?
6. Pfad des Musikordners (z. B. `D:\Musik`)?

# audio_alfred

Sammelt deine Lieblingsmusik aus **YouTube „Später ansehen“**, **Deezer-Favoriten**,
**Shazam** und einem **Telegram-Posteingang** in einem lokalen Ordner. Du startest es
per Hand, und es holt nur Songs, die neu dazugekommen sind. Details stehen in [PLAN.md](PLAN.md).

> **Stand: Phase 1.** Die Songs werden erfasst und angezeigt, aber noch **nicht heruntergeladen**.
> Der Download kommt in Phase 2.

## Einrichtung unter Windows (einmalig)

1. **Programme installieren.** In PowerShell:
   ```powershell
   winget install --id Git.Git -e
   winget install --id astral-sh.uv -e
   ```
   Danach PowerShell schließen und neu öffnen. Python musst du nicht installieren,
   das erledigt `uv` beim ersten Start. (ffmpeg und Deno kommen erst in Phase 2 dazu.)

2. **Projekt holen:**
   ```powershell
   cd D:\
   git clone https://github.com/Dr-viddi/audio_alfred.git
   cd audio_alfred
   git checkout claude/stoic-newton-1je1oe
   ```

3. **Einstellungen:** `config.example.toml` nach `config.toml` kopieren und anpassen:
   ```powershell
   copy config.example.toml config.toml
   notepad config.toml
   ```
   Mindestens `user_id` unter `[deezer]` eintragen. `config.toml` bleibt nur auf deinem PC.

4. **YouTube:** In **Firefox** bei YouTube eingeloggt sein. Firefox darf dabei offen
   sein. Mit mehreren Firefox-Profilen trägst du unter `browser_profile` das richtige ein.

5. **Probelauf** (speichert nichts):
   ```powershell
   uv run alfred sync --dry-run
   ```
   Beim ersten Mal lädt `uv` Python und alle Pakete, das dauert einen Moment.

6. **Echter Lauf:** `uv run alfred sync` oder Doppelklick auf **`sync.bat`**.

## Telegram-Posteingang einrichten (optional)

Damit kannst du Songs aus jeder App per „Teilen“ einsammeln, zum Beispiel aus Shazam,
YouTube, Deezer, Spotify-Links von Freunden oder als Text „Künstler - Titel“.

1. In Telegram einen **privaten Kanal** anlegen, z. B. „Alfred 🎵“.
2. Auf <https://my.telegram.org> anmelden → **API development tools** → eine App anlegen
   (Name und Beschreibung beliebig). Die angezeigten Werte `api_id` und `api_hash`
   in `config.toml` unter `[telegram]` eintragen, dazu `enabled = true` und
   bei `channel` den genauen Kanalnamen.
3. Einmalig anmelden:
   ```powershell
   uv run alfred telegram-login
   ```
   Telefonnummer (+49…) eingeben, dann den Code, den Telegram dir schickt.
4. Ab jetzt: in Shazam, YouTube usw. auf **Teilen → Telegram → Alfred 🎵** tippen.
   Beim nächsten `alfred sync` werden alle neuen Nachrichten übernommen.

**Sicherheit:** Die Datei `data\telegram.session` gibt Zugriff auf dein Telegram-Konto.
Gib sie nicht weiter. Falls sie verloren geht: In Telegram unter *Einstellungen → Geräte*
die Sitzung beenden. Das Tool liest nur den eingetragenen Kanal.

## Shazam-Verlauf importieren (optional)

CSV-Dateien aus dem Shazam-Datenexport (z. B. `SyncedShazams.csv`) in den Ordner
`imports\shazam\` legen. Bei jedem Sync werden nur neue Einträge übernommen.

## Befehle

| Befehl | Was passiert |
|---|---|
| `uv run alfred sync` | alle Quellen abfragen, neue Songs erfassen |
| `uv run alfred sync --dry-run` | nur anzeigen, nichts speichern |
| `uv run alfred sync --only deezer youtube` | nur bestimmte Quellen |
| `uv run alfred status` | Übersicht nach Quelle und Zustand |
| `uv run alfred list --status review` | Songs auflisten (z. B. alle, die geprüft werden müssen) |
| `uv run alfred export songs.csv` | alles als CSV für Excel |
| `uv run alfred telegram-login` | einmalige Telegram-Anmeldung |

Mit `-v` siehst du mehr Details, z. B. `uv run alfred -v sync`.

**Zustände:** *neu* (erfasst) · *Duplikat* (gleicher Song schon aus einer anderen Quelle
da) · *prüfen* (nicht sicher erkannt, z. B. Text ohne Künstler) · *übersprungen*
(z. B. privates Video).

## Aktualisieren

```powershell
git pull
```

## Entwicklung

```bash
uv run --group dev pytest
```

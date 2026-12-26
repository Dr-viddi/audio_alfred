# audio_alfred

Sammelt deine Lieblingsmusik aus **YouTube „Später ansehen“**, **Deezer-Favoriten**,
**Shazam** und einem **Telegram-Posteingang** in einem lokalen Ordner. Du startest es
per Hand, und es holt nur Songs, die neu dazugekommen sind. Details stehen in
[PLAN.md](PLAN.md), offene Aufgaben in [TODO.md](TODO.md).

> **Stand: Phase 3.** Alle Quellen werden erfasst und geladen. Von Deezer und Shazam kommen
> nur die Songinfos, das Audio kommt immer von YouTube.

## Einrichtung unter Windows (einmalig)

1. **Programme installieren.** In PowerShell:
   ```powershell
   winget install --id Git.Git -e
   winget install --id astral-sh.uv -e
   winget install --id Gyan.FFmpeg -e
   ```
   Danach PowerShell schließen und neu öffnen. Um Python und alles Weitere kümmert
   sich `uv` beim ersten Start.

2. **Projekt holen:** Im Explorer den Ordner öffnen, in dem das Projekt liegen soll (z. B.
   „Projekte“), oben in die Adresszeile `powershell` tippen und Enter drücken. Dann:
   ```powershell
   git clone https://github.com/Dr-viddi/audio_alfred.git
   cd audio_alfred
   ```

3. **Einstellungen:** `config.example.toml` nach `config.toml` kopieren und anpassen:
   ```powershell
   copy config.example.toml config.toml
   notepad config.toml
   ```
   Mindestens `user_id` unter `[deezer]` eintragen und den Musikordner prüfen.
   `config.toml` bleibt nur auf deinem PC.

4. **YouTube:** In **Firefox** bei YouTube eingeloggt sein. Firefox darf dabei offen
   sein. Mit mehreren Firefox-Profilen trägst du unter `browser_profile` das richtige ein.

5. **Prüfen, ob alles eingerichtet ist:**
   ```powershell
   uv run alfred check
   ```
   Beim ersten Mal lädt `uv` Python und alle Pakete, das dauert einen Moment.

6. **Probelauf** (speichert nichts), danach **drei Songs** zum Testen:
   ```powershell
   uv run alfred sync --dry-run
   uv run alfred sync --limit 3
   ```

7. **Ab jetzt:** Doppelklick auf **`Alfred.bat`**.

## Die Oberfläche

`Alfred.bat` öffnet Alfred im Browser. Dort holst du neue Songs, hörst sie an, gehst die
Prüfliste durch und änderst die Einstellungen, auch Deezer und Telegram.

- **Prüfliste:** Links stehen alle offenen Songs, ein grüner Haken heißt „ein Vorschlag passt
  wahrscheinlich“. Blättern geht per Klick, mit den Pfeilen oder den Pfeiltasten ← →.
- **Woher kommt ein Song?** Die Spalte „Deine Liste“ zeigt, wo du ihn gemerkt hast (Später
  ansehen, Deezer, Telegram, Shazam). Die Musik selbst kommt immer von YouTube. Der Stift zeigt die
  Details mit Link zum Video und Dateiname.

- Alfred läuft nur, solange das schwarze Fenster offen ist, und ist nur von deinem PC aus
  erreichbar. Schließt du nur den Browser-Tab, lädt Alfred weiter.
- Lieber ohne Oberfläche? `sync.bat` holt neue Songs direkt. Beides gleichzeitig geht nicht,
  dann meldet sich Alfred.

## So wird geladen

- Gespeichert wird die beste Audiospur von YouTube **ohne Umwandlung**, meist Opus, als
  `Künstler - Titel.opus` mit Tags und Cover.
- Zwischen zwei Songs liegt eine Pause von etwa 5 Sekunden, damit YouTube nicht sperrt.
  Eine lange Liste dauert beim ersten Mal also. Mit Strg+C kannst du jederzeit abbrechen,
  der nächste Lauf macht dort weiter.
- Geladen wird zuerst ohne dein YouTube-Konto. Nur wenn YouTube es verlangt (z. B. bei
  Altersbeschränkung), werden die Firefox-Cookies benutzt.
- Gesucht und geladen wird in Portionen von 50 Songs. So kommen auch bei langen Listen bald die ersten.
- Von Shazam und aus Textnachrichten kennt Alfred nur Künstler und Titel. Länge, Album und Cover
  schlägt er erst im Deezer-Katalog nach (ohne Anmeldung). Neue YouTube-Songs bekommen von dort
  auch ihr Album.
- Songs von Deezer, Shazam oder als Text werden bei **YouTube Music** gesucht. Nur eindeutige
  Treffer (Künstler, Titel, Länge und Fassung passen) werden automatisch geladen. Alles andere
  kommt auf die **Prüfliste**: `uv run alfred review` zeigt dir Vorschläge zur Auswahl.
- Gibt es ein Video nicht mehr, sucht Alfred **Ersatz**: zuerst ein Duplikat aus deinen Listen,
  dann bei YouTube Music. Sichere Treffer werden gleich geladen, unsichere kommen auf die Prüfliste.
- Andere Fehler werden bis zu dreimal versucht. Was dann noch fehlt, steht mit Grund und Link in
  der Oberfläche unter **„… Songs ließen sich nicht laden“** und hier:
  `uv run alfred list --status failed`.
- Heißt ein Video „Titel - Künstler“, landet der Song unter falschem Namen. Alfred schlägt solche
  Songs im Deezer-Katalog nach (ohne Anmeldung) und zeigt auf der Startseite **„… Namen sehen
  vertauscht aus“**. Geändert wird nur, was du bestätigst. Jeden Namen kannst du auch selbst mit
  dem Stift in der Songliste ändern. Datei und Tags werden mit umbenannt.
- Löschst du eine Datei aus dem Musikordner, zeigt die Startseite **„Datei fehlt“**. Du entscheidest,
  ob Alfred sie neu lädt oder ob das Absicht war. Umbenannte Dateien erkennt er am YouTube-Link in
  den Tags von selbst wieder.
- Dateien, die schon im Musikordner liegen, werden erkannt und nicht doppelt geladen. Das gilt
  auch, wenn die Datenbank verloren geht, etwa nach einem neu aufgesetzten PC.

## Nichts geht verloren

- **Einträge:** Die Seite „Einträge“ zeigt alles, was je auf deinen Listen stand, auch Duplikate,
  private Videos und unlesbare Zeilen. Jeder Eintrag steht in genau einer Gruppe, die Zahlen gehen
  also immer auf.
- **Verlauf:** Ein Klick auf einen Eintrag zeigt, was mit ihm passiert ist: woher er kam, welches
  Video geladen oder ersetzt wurde, warum er als Duplikat gilt und wie er umbenannt wurde.
- **Doch laden:** Zu Unrecht aussortiert? „Trotzdem laden“ holt den Song beim nächsten Mal, auch
  neben einem gleichnamigen.
- **Sicherung:** Vor jedem Lauf sichert Alfred die Datenbank in `data\backups\`, wenn sich etwas
  geändert hat. Die letzten zehn bleiben. Zum Zurückholen Alfred schließen und die gewünschte Datei
  als `alfred.db` nach `data\` kopieren.

## Telegram-Posteingang einrichten (optional)

Am einfachsten in der Oberfläche unter **Einstellungen → Telegram-Kanal**. Von Hand geht es so:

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

1. In der Shazam-App nachsehen, ob du angemeldet bist (unter Android mit Google-Konto oder
   E-Mail). Nur dann ist deine Liste bei Shazam gespeichert.
2. Auf <https://www.shazam.com/privacy> **Download Your Data** wählen, mit demselben Konto anmelden
   und eine E-Mail-Adresse angeben. Die E-Mail kann bis zu 30 Tage dauern, oft geht es schneller.
   Landest du beim Download-Link wieder auf der Startseite, bist du jetzt angemeldet: Klick den Link
   in der E-Mail im selben Browser noch einmal an.
3. Das Archiv entpacken und die Datei `SyncedSongs.csv` in der Oberfläche unter
   **Einstellungen → Shazam-Verlauf → Importieren** auswählen. Alfred zeigt, was drinsteht und was
   du schon hast. Du wählst Jahre aus, wie oft ein Song mindestens erkannt wurde, oder hakst einzelne
   ab. Erst nach „vormerken“ und „Neue Songs holen“ wird geladen.

Die Datei ist eine Momentaufnahme. Neue Shazams kommen über Telegram dazu, oder du likest sie bei
Deezer.

## Befehle

| Befehl | Was passiert |
|---|---|
| `uv run alfred gui` | Oberfläche öffnen (wie `Alfred.bat`) |
| `uv run alfred check` | prüfen, ob alles eingerichtet ist |
| `uv run alfred sync` | alle Quellen abfragen, neue Songs erfassen und laden |
| `uv run alfred sync --dry-run` | nur anzeigen, nichts speichern |
| `uv run alfred sync --only deezer youtube` | nur bestimmte Quellen |
| `uv run alfred sync --limit 10` | höchstens 10 Songs laden |
| `uv run alfred sync --no-download` | nur erfassen, nichts laden |
| `uv run alfred sync --retry-failed` | auch endgültig fehlgeschlagene Songs neu versuchen |
| `uv run alfred review` | unsichere Songs von Hand zuordnen |
| `uv run alfred status` | Übersicht nach Quelle und Zustand |
| `uv run alfred list --status review` | Songs auflisten (z. B. alle, die geprüft werden müssen) |
| `uv run alfred export D:\Musik\songs.csv` | den jetzigen Stand als CSV für Excel (ändert sich danach nicht mehr) |
| `uv run alfred telegram-login` | einmalige Telegram-Anmeldung |

Mit `-v` siehst du mehr Details, z. B. `uv run alfred sync -v`.

**Zustände:** *neu* (erfasst) · *Duplikat* (gleicher Song schon aus einer anderen Quelle
da) · *prüfen* (nicht sicher erkannt, z. B. Text ohne Künstler) · *übersprungen*
(z. B. privates Video) · *geladen* · *fehlgeschlagen* (Grund: `uv run alfred list --status failed`).

## Aktualisieren

Alfred schließen, dann Doppelklick auf **`update.bat`**. Das holt die neueste Version des Tools und von yt-dlp.
YouTube ändert sich oft: Wenn plötzlich viele Songs fehlschlagen, hilft das meistens.

## Entwicklung

```bash
uv run --group dev pytest
```

### Am Frontend arbeiten

Nur dafür brauchst du Node. Die Oberfläche selbst ist fertig gebaut dabei.

```powershell
winget install --id OpenJS.NodeJS.LTS -e
winget install --id pnpm.pnpm -e
# PowerShell neu öffnen
cd frontend
pnpm install
pnpm dev
```

Dazu in einem zweiten Fenster im Projektordner `uv run alfred gui --no-browser` starten und
<http://localhost:5173> öffnen. Jede gespeicherte Änderung ist sofort zu sehen. Regeln und Befehle
stehen in [frontend/CLAUDE.md](frontend/CLAUDE.md), der Aufbau von null in
[frontend/SETUP.md](frontend/SETUP.md).

Vor dem Commit: `pnpm check`, `pnpm test:e2e` (vorher einmal `pnpm exec playwright install chromium`)
und `pnpm build`.

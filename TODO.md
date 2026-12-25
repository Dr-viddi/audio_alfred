# TODO

Offene Aufgaben für Alfred. Erledigtes abhaken (`[x]`) und nach unten verschieben.
Warum etwas so gebaut ist, steht in [PLAN.md](PLAN.md).

## Als Nächstes

**Einrichten und ausprobieren (am PC)**
- [ ] Prüfliste: die zwei offenen Songs entscheiden
- [ ] Deezer-ID in den Einstellungen eintragen und die Favoriten laden. Danach prüfen, ob auf der
      Prüfliste zu viele oder zu wenige Songs landen
- [ ] Telegram-Kanal einrichten und einen YouTube-Link vom Handy teilen
- [ ] Einen Song aus Shazam (Android) in den Kanal teilen. Den genauen Text brauchen wir, um die
      Erkennung zu prüfen

**Bauen**
- [ ] Künstler und Titel in der App korrigieren, auch in den Tags und im Dateinamen. Bei Covern sind
      sie manchmal vertauscht, z. B. „Griechischer Wein“ als Künstler

## Ideen

- [ ] Alfred automatisch starten, z. B. einmal am Tag über die Windows-Aufgabenplanung
- [ ] Links zu ganzen YouTube-Playlists und Deezer-Alben unterstützen
- [ ] MP3-Kopien fürs Auto oder ältere Geräte (Originale bleiben)
- [ ] Einheitliche Lautstärke (ReplayGain)
- [ ] Bei Musikvideos wahlweise die Studiofassung laden
- [ ] Tests automatisch auf GitHub laufen lassen (CI)
- [ ] Musikgeschmack-Klassifikator einbauen: liegt fertig im Branch `claude/peaceful-wright-yOqHm`
      und könnte aus den geladenen Songs lernen
- [ ] Telegram-Bot mit sofortiger Rückmeldung (bräuchte einen Rechner, der immer an ist)

## Lernen

- [ ] Den Weg eines Songs durch das Frontend nachvollziehen: `frontend/src/features/songs/`
- [ ] `pnpm dev` starten und eine kleine Änderung selbst machen, z. B. einen Text oder eine Farbe

## Erledigt

- [x] „Später ansehen“ laden: 736 von 738 Songs (25.12.2026)
- [x] Ersatz für nicht mehr verfügbare Videos, 7 von 9 automatisch gefunden
- [x] Oberfläche mit Player, Prüfliste und Einstellungen
- [x] Abgleich mit YouTube Music
- [x] Doppelten Projektordner aufgeräumt

# TODO

Offene Aufgaben für Alfred. Erledigtes abhaken (`[x]`) und nach unten verschieben.
Warum etwas so gebaut ist, steht in [PLAN.md](PLAN.md).

## Als Nächstes

**Einrichten und ausprobieren (am PC)**
- [ ] Prüfliste: die zwei offenen Songs entscheiden
- [ ] Vertauschte Namen durchgehen (Startseite: „… Namen sehen vertauscht aus“). Sind die Vorschläge
      brauchbar, und fehlen welche?
- [ ] Deezer-ID in den Einstellungen eintragen und die Favoriten laden. Danach prüfen, ob auf der
      Prüfliste zu viele oder zu wenige Songs landen
- [ ] Shazam-Verlauf: am 26.12.2026 angefordert, die E-Mail kommt bis spätestens 25.01.2027. Dann die
      ersten Zeilen der CSV-Datei ansehen (Aufbau noch unbekannt) und unter Einstellungen →
      Shazam-Verlauf auswählen, was von den 3905 Einträgen geladen wird
- [ ] Entscheiden, ob Telegram gebraucht wird. Lohnt sich nur für neue Shazams und Links von
      Freunden. Wenn ja: Kanal einrichten und einen Song aus Shazam teilen, um den Text zu prüfen

## Ideen

- [ ] Alfred automatisch starten, z. B. einmal am Tag über die Windows-Aufgabenplanung
- [ ] Links zu ganzen YouTube-Playlists und Deezer-Alben unterstützen
- [ ] MP3-Kopien fürs Auto oder ältere Geräte (Originale bleiben)
- [ ] Einheitliche Lautstärke (ReplayGain)
- [ ] Album und Albumcover für die schon geladenen YouTube-Songs ergänzen. Neue bekommen sie
      automatisch aus dem Deezer-Katalog
- [ ] Beste Quelle je Song finden: Was ist besser, YouTube oder YouTube Music?
  - Abgleichen, welcher Song wo vorhanden ist, und bei Musikvideos wahlweise die Studiofassung laden
  - Eventuell zuerst bei Deezer suchen (saubere Songinfos: Künstler, Titel, Album, Länge), dann damit
    bei YouTube Music. Das Audio kommt weiterhin nur von YouTube
  - Live-Versionen und Cover dürfen dabei nicht durch das Original ersetzt werden
- [ ] Weitere legale Quellen anbinden, vor allem für Songs, die es bei YouTube nicht (mehr) gibt
  - Gekaufte Musik übernehmen (Bandcamp, Qobuz, 7digital, eigene CDs), auch in FLAC: Ordner angeben,
    Alfred sortiert ein und erkennt, was schon da ist
  - Kostenlose Downloads, die Künstler selbst freigeben (Bandcamp, SoundCloud, Jamendo)
  - Internet Archive: viele freigegebene Konzertmitschnitte, passt zu den vielen Live-Versionen
  - Auf der Prüfliste Kauf-Links zeigen, wenn nichts Passendes gefunden wird
- [ ] Lieder bereinigen: Intros, Kommentare und Geräusche entfernen, die nicht zum Lied gehören
  - Möglicher Weg: SponsorBlock. Dort markieren Nutzer Stellen ohne Musik, und yt-dlp kann sie
    herausschneiden. Vorher prüfen, für wie viele unserer Songs es Markierungen gibt
  - Sonst die Studiofassung laden (siehe oben)
- [ ] Tests automatisch auf GitHub laufen lassen (CI)
- [ ] Musikgeschmack-Klassifikator einbauen: liegt fertig im Branch `claude/peaceful-wright-yOqHm`
      und könnte aus den geladenen Songs lernen
- [ ] Musiksammlung analysieren und als Karte darstellen
  - Songs Genres zuordnen, entweder aus Songinfos (z. B. Deezer) oder aus dem Klang
  - Ähnliche Songs finden, z. B. über MFCC-Koeffizienten. Zum Vergleich fertige Modelle wie PANNs
    oder MERT, weil MFCCs vor allem die Klangfarbe erfassen und weniger Stimmung oder Melodie
  - Die Sammlung grafisch zeigen: Jeder Song ist ein Punkt, ähnliche liegen nah beieinander
    (UMAP oder t-SNE), Farbe nach Genre, Anklicken spielt den Song. Dazu „ähnliche Songs“ im Player
  - Der Branch des Klassifikators (siehe oben) berechnet MFCC, Chroma, Tempo, PANNs und MERT schon.
    Beide Ideen am besten zusammen angehen
- [ ] Telegram-Bot mit sofortiger Rückmeldung (bräuchte einen Rechner, der immer an ist)

## Lernen

- [ ] Den Weg eines Songs durch das Frontend nachvollziehen: `frontend/src/features/songs/`
- [ ] `pnpm dev` starten und eine kleine Änderung selbst machen, z. B. einen Text oder eine Farbe

## Erledigt

- [x] Alles nachvollziehbar: Seite „Einträge“ mit Verlauf, Duplikate vergleichen und trotzdem laden,
      Warnung bei fehlenden Dateien, automatische Sicherung der Datenbank
- [x] Shazam-Import mit Vorschau und Auswahl, Songs erst bei Deezer nachschlagen, Suche und Download in
      Portionen
- [x] Prüfliste mit Übersicht und Pfeilen durchblättern
- [x] In der App zeigen, von welcher Liste ein Song ist und dass die Musik von YouTube kommt
- [x] Künstler und Titel in der App korrigieren, mit Vorschlägen für vertauschte Namen und
      Duplikaterkennung in beiden Richtungen
- [x] „Später ansehen“ laden: 736 von 738 Songs (25.12.2026)
- [x] Ersatz für nicht mehr verfügbare Videos, 7 von 9 automatisch gefunden
- [x] Oberfläche mit Player, Prüfliste und Einstellungen
- [x] Abgleich mit YouTube Music
- [x] Doppelten Projektordner aufgeräumt

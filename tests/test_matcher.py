import pytest

from audio_alfred.db import Candidate, Database
from audio_alfred.matcher import MAX_ERRORS, MatchOutcome, find_candidates, match_all
from audio_alfred.models import Source, Status, Track
from audio_alfred.review import review_all


def song(video_id, artist, title, seconds, album="Album"):
    return {"resultType": "song", "videoId": video_id, "title": title, "artists": [{"name": artist, "id": "x"}],
            "album": {"name": album, "id": "y"}, "duration_seconds": seconds}


def video(video_id, channel, title, seconds):
    return {"resultType": "video", "videoId": video_id, "title": title, "artists": [{"name": channel, "id": None}],
            "duration_seconds": seconds}


def searcher(songs=(), videos=()):
    calls = []

    def search(query, kind):
        calls.append((query, kind))
        return list(songs if kind == "songs" else videos)

    search.calls = calls
    return search


@pytest.mark.parametrize(
    ("artist", "title", "seconds", "hit", "auto"),
    [
        ("Peter Fox", "Haus am See", 216, song("a", "Peter Fox", "Haus am See", 217), True),
        ("Daft Punk", "Get Lucky (feat. Pharrell Williams)", 248, song("a", "Daft Punk", "Get Lucky", 249), True),
        ("Queen", "Bohemian Rhapsody - Remastered 2011", 354, song("a", "Queen", "Bohemian Rhapsody", 355), True),
        ("Beyoncé", "Halo", 261, song("a", "Beyonce", "HALO", 262), True),
        ("Avicii", "Levels (Radio Edit)", 199, song("a", "Avicii", "Levels", 200), True),
        ("Céline Dion", 'My Heart Will Go On (Love Theme from "Titanic")', 280,
         song("a", "Céline Dion", "My Heart Will Go On", 281), True),
        # falsche Fassung
        ("Versengold", "Erde", 225, song("a", "Versengold", "Erde (Live)", 226), False),
        ("Versengold", "Erde (Live)", 225, song("a", "Versengold", "Erde", 225), False),
        ("Avicii", "Levels (Radio Edit)", 199, song("a", "Avicii", "Levels", 338), False),
        ("Avicii", "Levels", 199, song("a", "Avicii", "Levels (Skrillex Remix)", 199), False),
        ("Queen", "Innuendo", 390, song("a", "Queen", "Innuendo", 420), False),
        ("Stanfour", "In Your Arms (Duett Version)", 200, song("a", "Stanfour", "In Your Arms", 200), False),
        ("Unheilig", "An deiner Seite", 240, song("a", "Unheilig", "An deiner Seite (Piano Version)", 240), False),
        ("Bosse", "Dein Hurra (Akustikversion)", 240, song("a", "Bosse", "Dein Hurra", 240), False),
        ("Sophie Hunger", "Le Vent (De Hofnar Edit)", 240, song("a", "Sophie Hunger", "Le Vent", 240), False),
        ("Sum 41", "Best Of Me (Album Version)", 265, song("a", "Sum 41", "Best of Me", 266), True),
        ("Stanfour", "In Your Arms (Duett Version)", 200, song("a", "Stanfour", "In Your Arms (Duet Version)", 201),
         False),
        # falscher Künstler oder Titel
        ("Phil Collins", "In the Air Tonight", 336, song("a", "Sons of Legion", "In the Air Tonight", 336), False),
        ("Queen", "Innuendo", 390, song("a", "Karaoke Band", "Innuendo", 390), False),
        ("Florian Künstler", "Weiße Haare", 200, song("a", "Florian Künstler", "Alles geht vorbei", 200), False),
        # ohne Länge (Shazam-Text): nur bei genauer Übereinstimmung
        ("The Weeknd", "Blinding Lights", None, song("a", "The Weeknd", "Blinding Lights", 200), True),
        ("The Weeknd", "Blinding Light", None, song("a", "The Weekend Band", "Blinding Lights", 200), False),
    ],
)
def test_automatic_only_when_certain(artist, title, seconds, hit, auto):
    assert find_candidates(searcher([hit]), artist, title, seconds)[1] is auto


def test_certain_match_wins_over_better_ranked_live_version():
    search = searcher([song("live", "LEA", "Leiser (Live)", 200), song("studio", "LEA", "Leiser", 201)])
    found, certain = find_candidates(search, "LEA", "Leiser", 201)
    assert certain and found[0].youtube_id == "studio"
    assert search.calls == [("LEA Leiser", "songs")]  # Videos nicht nötig


def test_videos_are_searched_when_no_song_fits():
    search = searcher(videos=[video("v", "Musikfan99", "Sons of Legion - In The Air Tonight (Official Video)", 251)])
    found, certain = find_candidates(search, "Sons of Legion", "In the Air Tonight", 250)
    assert certain and (found[0].artist, found[0].title) == ("Sons of Legion", "In The Air Tonight")


def test_title_only_is_never_automatic():
    found, certain = find_candidates(searcher([song("a", "Juli", "Egal wohin", 200)]), None, "Egal wohin", None)
    assert not certain and len(found) == 1


@pytest.fixture
def db():
    db = Database(":memory:")
    yield db
    db.close()


def deezer(db, n, artist, title, seconds=200):
    db.add_track(Track(Source.DEEZER, str(n), artist=artist, title=title, duration=seconds, deezer_id=str(n)))


def run(db, search):
    results = []
    summary = match_all(db, db.pending_matches(), search, lambda *a: results.append(a[3]), sleep=lambda _s: None)
    return summary, results


def test_match_all_updates_database(db):
    db.add_track(Track(Source.YOUTUBE, "vid", artist="Kanal", title="Anderer Titel", youtube_id="vid"))
    deezer(db, 1, "LEA", "Leiser")
    deezer(db, 2, "Juli", "Egal wohin")
    deezer(db, 3, "PIPPA", "Geh Weg")
    deezer(db, 4, "Niemand", "Unbekannt")
    hits = {"LEA Leiser": [song("lea", "LEA", "Leiser", 200)],
            "Juli Egal wohin": [song("vid", "Juli", "Egal wohin", 200)],
            "PIPPA Geh Weg": [song("live", "PIPPA", "Geh Weg (Live)", 230)]}
    summary, results = run(db, lambda q, kind: hits.get(q, []) if kind == "songs" else [])
    assert results == [MatchOutcome.MATCHED, MatchOutcome.DUPLICATE, MatchOutcome.REVIEW, MatchOutcome.REVIEW]
    lea, juli, pippa, nobody = db.tracks(source=Source.DEEZER)
    assert (lea.status, lea.youtube_id) == (Status.NEW, "lea") and lea.has_own_metadata
    assert (juli.status, juli.duplicate_of) == (Status.DUPLICATE, 1)
    assert pippa.note == "Treffer unsicher" and [c.youtube_id for c in db.candidates(pippa.id)] == ["live"]
    assert nobody.note == "nichts Passendes gefunden"
    assert [r.youtube_id for r in db.pending_downloads(3)] == ["vid", "lea"]
    assert db.pending_matches() == []


def test_match_all_stops_when_offline(db):
    for i in range(5):
        deezer(db, i, "A", f"Song {i}x{i}")

    def broken(_q, _k):
        raise ConnectionError("offline")

    summary, results = run(db, broken)
    assert summary.aborted and summary.last_error == "offline" and len(results) == MAX_ERRORS
    assert len(db.pending_matches()) == 5  # nichts verloren


def test_unavailable_video_is_not_matched_again(db):
    db.add_track(Track(Source.YOUTUBE, "weg", artist="LEA", title="Leiser", youtube_id="weg"))
    deezer(db, 1, "LEA", "Leiser")
    db.mark_failed(1, "Video unavailable")
    assert db.give_up_video(1) == 2
    run(db, searcher([song("weg", "LEA", "Leiser", 200), song("neu", "LEA", "Leiser", 200)]))
    assert db.tracks(source=Source.DEEZER)[0].youtube_id == "neu"


def test_review_dialog(db):
    for i, title in enumerate(["Eins", "Zwei", "Drei", "Vier", "Fünf", "Sechs", "Sieben"]):
        deezer(db, i, "A", title)
        db.set_review(i + 1, "Treffer unsicher", [Candidate(f"cand{i}", "A", title + " (Live)", None, 230, 0.6)])
    answers = iter([
        "9", "1",  # erst eine falsche Nummer, dann Vorschlag 1
        "https://youtu.be/dQw4w9WgXcQ?si=x",  # eigener Link
        "n",  # nie laden
        "",  # später
        "B - Anderer", "1",  # neu suchen, dann nehmen
        "https://youtu.be/dQw4w9WgXcQ",  # haben wir schon
        "q",
    ])
    search = searcher([song("neu", "B", "Anderer", 200)])
    out = []
    chosen = review_all(db, db.tracks(status=Status.REVIEW), search, ask=lambda _p: next(answers), out=out.append)
    assert chosen == 3
    rows = db.tracks()
    assert [r.youtube_id for r in rows] == ["cand0", "dQw4w9WgXcQ", None, None, "neu", None, None]
    assert [r.status for r in rows] == ["new", "new", "skipped", "review", "new", "duplicate", "review"]
    assert search.calls[0] == ("B Anderer", "songs")
    assert any("Diese Nummer gibt es nicht" in line for line in out)

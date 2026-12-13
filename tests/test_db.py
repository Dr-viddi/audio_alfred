from audio_alfred.db import AddResult, Database
from audio_alfred.models import Source, Status, Track


def make_db():
    return Database(":memory:")


def test_add_new_and_known():
    db = make_db()
    t = Track(Source.DEEZER, "1", artist="Queen", title="Bohemian Rhapsody", deezer_id="1")
    assert db.add_track(t) == AddResult.NEW
    assert db.add_track(t) == AddResult.KNOWN
    assert len(db.tracks()) == 1


def test_duplicate_across_sources_by_name():
    db = make_db()
    db.add_track(Track(Source.YOUTUBE, "vid1", artist="Queen", title="Bohemian Rhapsody", youtube_id="vid1"))
    r = db.add_track(Track(Source.DEEZER, "7", artist="Queen", title="Bohemian Rhapsody - Remastered 2011"))
    assert r == AddResult.DUPLICATE
    dup = db.tracks(status=Status.DUPLICATE)[0]
    assert dup.duplicate_of == db.tracks(source=Source.YOUTUBE)[0].id


def test_duplicate_by_youtube_id():
    db = make_db()
    db.add_track(Track(Source.YOUTUBE, "abc", youtube_id="abc", title="x"))
    assert db.add_track(Track(Source.TELEGRAM, "5", youtube_id="abc")) == AddResult.DUPLICATE


def test_duplicate_by_deezer_id():
    db = make_db()
    db.add_track(Track(Source.DEEZER, "9", deezer_id="9", artist="A", title="B"))
    assert db.add_track(Track(Source.TELEGRAM, "1", deezer_id="9", artist="A", title="B")) == AddResult.DUPLICATE


def test_review_and_skipped_are_not_dedup_targets():
    db = make_db()
    db.add_track(Track(Source.TELEGRAM, "1", artist="A", title="B", status=Status.REVIEW))
    assert db.add_track(Track(Source.DEEZER, "2", artist="A", title="B")) == AddResult.NEW


def test_explicit_status_is_kept():
    db = make_db()
    r = db.add_track(Track(Source.YOUTUBE, "x", title="[Private video]", status=Status.SKIPPED))
    assert r == AddResult.SKIPPED


def test_counts_and_cursor():
    db = make_db()
    db.add_track(Track(Source.DEEZER, "1", artist="A", title="B"))
    db.add_track(Track(Source.DEEZER, "2", artist="C", title="D"))
    assert db.counts() == {("deezer", "new"): 2}
    assert db.get_cursor("telegram:x") is None
    db.set_cursor("telegram:x", "10")
    db.set_cursor("telegram:x", "12")
    assert db.get_cursor("telegram:x") == "12"


def test_rollback(tmp_path):
    db = Database(tmp_path / "a.db")
    db.begin()
    db.add_track(Track(Source.DEEZER, "1", artist="A", title="B"))
    db.rollback()
    assert db.tracks() == []

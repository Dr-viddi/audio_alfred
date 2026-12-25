from pathlib import Path

import pytest

from audio_alfred import cli, sync
from audio_alfred.config import ConfigError, load_config
from audio_alfred.db import AddResult, Database
from audio_alfred.models import Source, Track

CONFIG = """
[general]
music_dir = 'D:\\Musik'

[youtube]
enabled = true

[deezer]
user_id = "42"

[telegram]
enabled = false

[shazam]
import_dir = "imports/shazam"
"""


@pytest.fixture
def cfg_path(tmp_path):
    p = tmp_path / "config.toml"
    p.write_text(CONFIG, encoding="utf-8")
    return p


@pytest.fixture
def fake_sources(monkeypatch):
    def fake_watch_later(_cfg):
        return [Track(Source.YOUTUBE, "aaaaaaaaaaa", artist="Queen", title="Bohemian Rhapsody", youtube_id="aaaaaaaaaaa")]

    def fake_favorites(_session, _uid):
        yield Track(Source.DEEZER, "1", artist="Queen", title="Bohemian Rhapsody", deezer_id="1")
        yield Track(Source.DEEZER, "2", artist="Daft Punk", title="One More Time", deezer_id="2")

    monkeypatch.setattr(sync.youtube, "fetch_watch_later", fake_watch_later)
    monkeypatch.setattr(sync.deezer, "fetch_favorites", fake_favorites)


def test_load_config(cfg_path):
    cfg = load_config(cfg_path)
    assert cfg.music_dir == Path("D:\\Musik") or str(cfg.music_dir).endswith("D:\\Musik")
    assert cfg.data_dir == cfg_path.parent / "data"
    assert cfg.shazam.import_dir == cfg_path.parent / "imports" / "shazam"
    assert cfg.deezer.user_id == "42"
    assert not cfg.telegram.enabled


def test_load_config_missing(tmp_path):
    with pytest.raises(ConfigError, match="config.example.toml"):
        load_config(tmp_path / "nope.toml")


def test_run_sync_and_dedup(cfg_path, fake_sources):
    cfg = load_config(cfg_path)
    db = Database(cfg.db_path)
    reports = sync.run_sync(cfg, db)
    by_source = {r.source: r for r in reports}
    assert by_source[Source.YOUTUBE].results[AddResult.NEW] == 1
    assert by_source[Source.DEEZER].results[AddResult.DUPLICATE] == 1
    assert by_source[Source.DEEZER].results[AddResult.NEW] == 1
    assert by_source[Source.TELEGRAM].disabled
    # zweiter Lauf: nichts Neues
    reports = sync.run_sync(cfg, db)
    assert all(r.new_total == 0 for r in reports)
    db.close()


def test_dry_run_changes_nothing(cfg_path, fake_sources):
    cfg = load_config(cfg_path)
    db = Database(cfg.db_path)
    sync.run_sync(cfg, db, dry_run=True)
    assert db.tracks() == []
    db.close()


def test_failing_source_does_not_stop_others(cfg_path, fake_sources, monkeypatch):
    def boom(_cfg):
        raise RuntimeError("Cookies kaputt")

    monkeypatch.setattr(sync.youtube, "fetch_watch_later", boom)
    cfg = load_config(cfg_path)
    db = Database(cfg.db_path)
    reports = {r.source: r for r in sync.run_sync(cfg, db)}
    assert reports[Source.YOUTUBE].error == "Cookies kaputt"
    assert reports[Source.DEEZER].results[AddResult.NEW] == 2
    db.close()


def test_only_filter(cfg_path, fake_sources):
    cfg = load_config(cfg_path)
    db = Database(cfg.db_path)
    reports = sync.run_sync(cfg, db, only={Source.DEEZER})
    assert [r.source for r in reports] == [Source.DEEZER]
    db.close()


def test_cli_end_to_end(cfg_path, fake_sources, capsys, tmp_path):
    args = ["-c", str(cfg_path)]
    assert cli.main([*args, "sync", "--no-download", "-v"]) == 0
    out = capsys.readouterr().out
    assert "Gesamt: 2 neu · 1 Duplikate · 0 zur Prüfung" in out
    assert "+ [YouTube] Queen - Bohemian Rhapsody" in out

    assert cli.main([*args, "status"]) == 0
    out = capsys.readouterr().out
    assert "Deezer-Favoriten" in out and "Summe" in out

    assert cli.main([*args, "list", "--status", "duplicate"]) == 0
    out = capsys.readouterr().out
    assert "Queen - Bohemian Rhapsody  (wie #1)" in out

    target = tmp_path / "songs.csv"
    assert cli.main([*args, "export", str(target)]) == 0
    content = target.read_text(encoding="utf-8-sig")
    assert content.splitlines()[0].startswith("Nr;Zustand;Künstler;Titel")
    assert "1;neu;Queen;Bohemian Rhapsody" in content and "https://youtu.be/aaaaaaaaaaa" in content
    assert len(content.splitlines()) == 4


def test_cli_missing_config(tmp_path, capsys):
    assert cli.main(["-c", str(tmp_path / "x.toml"), "status"]) == 2
    assert "Konfigurationsfehler" in capsys.readouterr().err


def test_export_is_safe_for_excel(cfg_path, tmp_path):
    db = Database(load_config(cfg_path).db_path)
    db.add_track(Track(Source.YOUTUBE, "-abcdefghij", artist="=SUMME(A1)", title="+ - @", youtube_id="-abcdefghij"))
    db.close()
    target = tmp_path / "songs.csv"
    assert cli.main(["-c", str(cfg_path), "export", str(target)]) == 0
    row = target.read_text(encoding="utf-8-sig").splitlines()[1].split(";")
    assert row[2:4] == ["'=SUMME(A1)", "'+ - @"] and row[7] == "https://youtu.be/-abcdefghij"

"""Start der Oberfläche."""

from __future__ import annotations

from audio_alfred.web import server


def test_starts_even_if_music_files_cannot_be_checked(tmp_path, monkeypatch, capsys):
    started = []

    class FakeServer:
        started = True

        def __init__(self, config):
            pass

        def run(self):
            started.append(True)

    def broken(db, music_dir):
        raise OSError("E/A-Gerätefehler")

    config = tmp_path / "config.toml"
    config.write_text(f"[general]\nmusic_dir = '{tmp_path}'\ndata_dir = '{tmp_path / 'data'}'\n", encoding="utf-8")
    (tmp_path / "index.html").touch()
    monkeypatch.setattr(server, "STATIC_DIR", tmp_path)
    monkeypatch.setattr(server.uvicorn, "Server", FakeServer)
    monkeypatch.setattr(server, "check_files", broken)
    monkeypatch.setattr(server, "_port_in_use", lambda port: False)
    assert server.run(config, open_browser=False) == 0
    assert started == [True]
    assert "E/A-Gerätefehler" in capsys.readouterr().out

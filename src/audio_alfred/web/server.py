"""Startet die Oberfläche und öffnet sie im Browser (alfred gui)."""

from __future__ import annotations

import socket
import threading
import time
import webbrowser
from pathlib import Path

import requests
import uvicorn

from ..config import load_config
from ..db import Database
from ..files import check_files
from .app import STATIC_DIR, create_app
from .settings import ensure_config

DEFAULT_PORT = 8420


def _port_in_use(port: int) -> bool:
    with socket.socket() as sock:
        return sock.connect_ex(("127.0.0.1", port)) == 0


def _is_alfred(url: str) -> bool:
    try:
        return requests.get(f"{url}/openapi.json", timeout=3).json()["info"]["title"] == "Alfred"
    except (requests.RequestException, ValueError, KeyError):
        return False


def run(config_path: Path, port: int = DEFAULT_PORT, open_browser: bool = True) -> int:
    url = f"http://127.0.0.1:{port}"
    if _port_in_use(port):
        if _is_alfred(url):
            print(f"Alfred läuft schon: {url}")
            if open_browser:
                webbrowser.open(url)
            return 0
        print(f"Port {port} ist belegt. Bitte einen anderen nehmen: uv run alfred gui --port {port + 1}")
        return 1
    if not (STATIC_DIR / "index.html").exists():
        print("Das Frontend ist nicht gebaut. Im Ordner frontend ausführen: pnpm build")
        return 1
    if ensure_config(config_path):
        print("config.toml wurde neu angelegt.")

    cfg = load_config(config_path)
    db = Database(cfg.db_path)  # stellt eine ältere Datenbank um, bevor Anfragen kommen
    try:
        check_files(db, cfg.music_dir)
    except Exception as e:  # z. B. ein Laufwerk mit Lesefehlern: kein Grund, nicht zu starten
        print(f"Die Musikdateien ließen sich nicht prüfen: {e}")
    finally:
        db.close()

    server = uvicorn.Server(
        uvicorn.Config(create_app(config_path), host="127.0.0.1", port=port, log_level="warning")
    )

    def announce() -> None:
        while not server.started:
            time.sleep(0.1)
        # Der Ordner hilft, wenn es das Projekt versehentlich zweimal gibt.
        print(
            f"Alfred läuft: {url}\nProjektordner: {config_path.resolve().parent}\n"
            "Zum Beenden dieses Fenster schließen oder Strg+C drücken."
        )
        if open_browser:
            webbrowser.open(url)

    threading.Thread(target=announce, daemon=True).start()
    server.run()
    return 0

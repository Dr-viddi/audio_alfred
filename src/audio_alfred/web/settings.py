"""config.toml aus der Oberfläche ändern, ohne Kommentare zu verlieren."""

from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Any

import tomlkit


def ensure_config(path: Path) -> bool:
    """Beim ersten Start config.toml aus der Vorlage anlegen. True, wenn sie neu ist."""
    if path.exists():
        return False
    example = path.with_name("config.example.toml")
    if not example.exists():
        return False
    shutil.copyfile(example, path)
    return True


def update_config(path: Path, changes: dict[str, dict[str, Any]]) -> None:
    """changes = {"deezer": {"user_id": "42"}}. Nicht genannte Werte bleiben, wie sie sind."""
    doc = tomlkit.parse(path.read_text(encoding="utf-8"))
    for section, values in changes.items():
        table = doc.setdefault(section, tomlkit.table())
        for key, value in values.items():
            # Windows-Pfade in einfachen Anführungszeichen, damit \ kein Sonderzeichen ist
            literal = isinstance(value, str) and "\\" in value and "'" not in value
            table[key] = tomlkit.string(value, literal=True) if literal else value
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(tomlkit.dumps(doc), encoding="utf-8")
    os.replace(tmp, path)

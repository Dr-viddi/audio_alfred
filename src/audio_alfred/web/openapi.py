"""Schreibt das API-Schema für `pnpm gen:api`. Dafür muss kein Backend laufen.

    uv run python -m audio_alfred.web.openapi frontend/openapi.json
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from .app import create_app


def main() -> None:
    schema = create_app(Path("config.toml")).openapi()
    Path(sys.argv[1]).write_text(json.dumps(schema, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()

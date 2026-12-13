"""Gemeinsame HTTP-Sitzung."""

from __future__ import annotations

import requests

from . import __version__

USER_AGENT = f"audio_alfred/{__version__}"
TIMEOUT = 20


def make_session() -> requests.Session:
    s = requests.Session()
    s.headers["User-Agent"] = USER_AGENT
    return s

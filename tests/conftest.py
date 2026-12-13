from __future__ import annotations

import json
from dataclasses import dataclass, field

import pytest
import requests


@dataclass
class FakeResponse:
    url: str
    status_code: int = 200
    text: str = ""
    json_data: object = None

    def json(self):
        if self.json_data is None:
            return json.loads(self.text)
        return self.json_data

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code} for {self.url}")


@dataclass
class FakeSession:
    """Antwortet anhand von URL-Präfixen; protokolliert alle Anfragen."""

    routes: dict[str, FakeResponse | Exception] = field(default_factory=dict)
    calls: list[tuple[str, dict | None]] = field(default_factory=list)

    def get(self, url, params=None, timeout=None, allow_redirects=True):
        self.calls.append((url, params))
        for prefix, resp in sorted(self.routes.items(), key=lambda kv: -len(kv[0])):
            if url.startswith(prefix):
                if isinstance(resp, Exception):
                    raise resp
                return resp
        raise requests.ConnectionError(f"keine Route für {url}")


@pytest.fixture
def fake_session():
    return FakeSession()

"""swccg-guild/work#1486: regen_gemp_from_wiki.py POSTs its API queries with urllib.

https://wiki.swccg.com/api.php answers "308 Permanent Redirect" to https://swccg.com/wiki/api.php, and urllib does not
re-send a POST across a 307/308 (it raises HTTPError 308), so every run against the old host failed before reading a
page (the 24 Dec 2026 passes used a patched local copy, regen_local.py). The API constant must be the canonical endpoint.
"""
from __future__ import annotations

import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import regen_gemp_from_wiki as regen  # noqa: E402


def test_api_is_the_canonical_endpoint():
    assert regen.API == "https://swccg.com/wiki/api.php"


def test_api_posts_to_the_endpoint_without_a_redirect(monkeypatch):
    seen = []

    def fake_urlopen(req, timeout=None):
        seen.append((req.full_url, req.get_method()))
        if req.full_url != "https://swccg.com/wiki/api.php":
            raise urllib.error.HTTPError(req.full_url, 308, "Permanent Redirect", {}, None)
        return object()

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(regen.json, "load", lambda r: {"query": {"pages": []}})
    monkeypatch.setattr(regen.time, "sleep", lambda s: None)
    assert regen.api(action="query", titles="X") == {"query": {"pages": []}}
    assert seen == [("https://swccg.com/wiki/api.php", "POST")]

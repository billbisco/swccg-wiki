"""Blocked saver rechecks archive.org at most once per 6 h and recovers on 200."""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import offline_guard  # noqa: F401  hermetic: fixture keys, loopback-only sockets
import io
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import wayback_worker as W
from wayback_control import Control

HOUR = 3600


class Resp:
    def __init__(self, status=200):
        self.status = status
        self.headers = {}
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def read(self, *a): return b"{}"


class AuthRecheck(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name) / "control"
        self.clock = 1_800_000_000.0

    def blocked(self):
        with Control(self.dir, "LOW fixture:secret", lambda: self.clock) as c:
            c.state.update(mode="auth_blocked", reason="authentication rejected")
            c.save()

    def mode(self):
        import json
        return json.loads((self.dir / "control.json").read_text())

    def recheck(self, outcome):
        calls = []
        def fake(req, timeout=None):
            calls.append(req.full_url)
            if isinstance(outcome, Exception):
                raise outcome
            return Resp(outcome)
        with Control(self.dir, "LOW fixture:secret", lambda: self.clock) as c, \
                patch.object(W, "AUTH", "LOW fixture:secret"), \
                patch.object(W.urllib.request, "urlopen", fake), \
                patch("sys.stdout", new_callable=io.StringIO) as out:
            W.auth_status_recheck(c)
        self.log = out.getvalue()
        return calls

    def test_blocked_recheck_200_moves_to_half_open(self):
        self.blocked()
        calls = self.recheck(200)
        self.assertEqual(1, len(calls))
        self.assertIn("/save/status/user", calls[0])
        self.assertEqual("half_open", self.mode()["mode"])
        self.assertIn("half_open", self.log)
        self.assertNotIn("secret", self.log)

    def test_recheck_401_stays_blocked(self):
        self.blocked()
        err = urllib.error.HTTPError("https://web.archive.org/save/status/user", 401, "Unauthorized", {}, None)
        calls = self.recheck(err)
        self.assertEqual(1, len(calls))
        state = self.mode()
        self.assertEqual("auth_blocked", state["mode"])
        self.assertEqual(401, state["auth_recheck_status"])

    def test_six_hour_rate_limit_across_runs(self):
        self.blocked()
        err = urllib.error.HTTPError("https://web.archive.org/save/status/user", 403, "Forbidden", {}, None)
        self.assertEqual(1, len(self.recheck(err)))
        self.clock += 5 * HOUR
        self.assertEqual(0, len(self.recheck(200)))
        self.assertEqual("auth_blocked", self.mode()["mode"])
        self.clock += 1 * HOUR + 1
        self.assertEqual(1, len(self.recheck(200)))
        self.assertEqual("half_open", self.mode()["mode"])

    def test_retry_after_longer_than_six_hours_is_honored(self):
        self.blocked()
        err = urllib.error.HTTPError("https://web.archive.org/save/status/user", 403, "Forbidden",
                                     {"Retry-After": str(8 * HOUR)}, None)
        self.recheck(err)
        self.clock += 7 * HOUR
        self.assertEqual(0, len(self.recheck(200)))
        self.clock += 2 * HOUR
        self.assertEqual(1, len(self.recheck(200)))

    def test_shared_cooldown_holds_the_recheck(self):
        self.blocked()
        with Control(self.dir, "LOW fixture:secret", lambda: self.clock) as c:
            c.state["next_attempt"] = self.clock + HOUR
            c.save()
        self.assertEqual(0, len(self.recheck(200)))


if __name__ == "__main__":
    unittest.main()


"""Captures of outside sources that can no longer be compared with the live page (#1518). No network."""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import offline_guard  # noqa: F401  hermetic: fixture keys, loopback-only sockets
import json
import socket
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import wayback_source_gone as G  # noqa: E402
import wayback_worker as W  # noqa: E402

GONE = "http://www.decktech.net/starwarsccg/deck/1"
OLD = "https://web.archive.org/web/20261020000000/" + GONE
GOOD = "https://web.archive.org/web/20080101000000/" + GONE


class Candidates(unittest.TestCase):
    def test_outside_open_rows_only(self):
        done = {GONE: {"status": "unverified", "capture": OLD, "verify": {"reason": "capture HTTP 404"}},
                "https://www.youtube.com/watch?v=x": {"status": "unverified"},
                "https://swccg.com/wiki/Foo": {"status": "failed"},
                "https://forum.starwarsccg.org/viewtopic.php?t=1": {"status": "retry"},
                "https://stevetotheizz0.github.io/decktech_archives/1/": {"status": "failed"},
                "https://a.com/ok": {"status": "verified"}}
        rows = G.candidates(done, W)
        self.assertEqual([GONE], [r["url"] for r in rows])
        self.assertEqual("capture HTTP 404", rows[0]["reason"])


class Check(unittest.TestCase):
    def run_check(self, source, cdx, judged):
        state = {}
        with mock.patch.object(G, "probe_source", return_value=source), \
                mock.patch.object(G, "cdx_200", return_value=cdx), \
                mock.patch.object(G, "judge_capture", side_effect=judged), \
                mock.patch.object(G.time, "sleep"):
            verdict = G.check([{"url": GONE, "capture": OLD}], state, 60, log=lambda *a, **k: None)
        return verdict, state

    def test_gone_source_adopts_first_capture_that_opens(self):
        cdx = [["20080101000000", GONE, "200", "text/html", "9000"]]
        verdict, state = self.run_check({"state": "gone", "detail": "host does not resolve"}, cdx,
                                        [(False, "HTTP 404", {}), (True, "ok", {"title": "Deck", "bytes": 9000})])
        self.assertEqual("done", verdict)
        self.assertEqual(GOOD, state["results"][GONE]["capture"]["capture"])
        rec = G.receipt([{"url": GONE, "capture": OLD}], state)
        u = rec["updates"][GONE]
        self.assertEqual(("source-gone", "verified", G.METHOD, OLD),
                         (rec["lane"], u["status"], u["verify"]["method"], u["replaces_capture"]))

    def test_alive_source_is_left_to_the_worker(self):
        verdict, state = self.run_check({"state": "alive", "detail": "HTTP 200"}, [], [])
        self.assertEqual({}, G.receipt([{"url": GONE}], state)["updates"])
        self.assertEqual({}, G.retry_batch(state, 1518)["updates"])

    def test_alive_source_with_a_bad_recorded_capture_goes_back_to_retry(self):
        state = {}
        with mock.patch.object(G, "probe_source", return_value={"state": "alive", "detail": "HTTP 200"}), \
                mock.patch.object(G, "cdx_200", side_effect=AssertionError("no archive.org read")):
            G.check([{"url": GONE, "capture": OLD, "reason": "capture HTTP 404"}], state, 60, log=lambda *a, **k: None)
        batch = G.retry_batch(state, 1518)
        self.assertEqual("retry", batch["updates"][GONE]["action"])
        self.assertEqual(1518, batch["ticket"])

    def test_no_capture_opens(self):
        _, state = self.run_check({"state": "blocked", "detail": "HTTP 403"}, [], [(False, "HTTP 404", {})])
        self.assertIsNone(state["results"][GONE]["capture"])

    def test_refusal_stops_the_pass(self):
        with mock.patch.object(G, "probe_source", return_value={"state": "gone", "detail": "x"}), \
                mock.patch.object(G, "cdx_200", side_effect=G.Refused("HTTP 429")), \
                mock.patch.object(G.time, "sleep"):
            state = {}
            self.assertEqual("refused", G.check([{"url": GONE}], state, 60, log=lambda *a, **k: None))
        self.assertEqual({}, state["results"])

    def test_dead_host_is_probed_once(self):
        hosts = {}
        with mock.patch.object(G, "_open", side_effect=urllib.error.URLError(socket.gaierror(-2, "no"))) as o:
            G.probe_source(GONE, hosts)
            self.assertEqual("gone", G.probe_source("http://www.decktech.net/other", hosts)["state"])
        self.assertEqual(1, o.call_count)

    def test_probe_classifies(self):
        def boom(reason):
            return mock.patch.object(G, "_open", side_effect=urllib.error.URLError(reason))
        with boom(socket.gaierror(-2, "no")):
            self.assertEqual("gone", G.probe_source(GONE)["state"])
        with mock.patch.object(G, "_open", return_value=(410, {}, b"")):
            self.assertEqual("gone", G.probe_source(GONE)["state"])
        with mock.patch.object(G, "_open", return_value=(403, {}, b"")):
            self.assertEqual("blocked", G.probe_source(GONE)["state"])
        with mock.patch.object(G, "_open", return_value=(200, {}, b"")):
            self.assertEqual("alive", G.probe_source(GONE)["state"])


class Inbox(unittest.TestCase):
    def apply(self, done, payload):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        (root / "verify-inbox").mkdir()
        (root / "verify-inbox" / "source-gone-1.json").write_text(json.dumps(payload))
        control = W.Control(root, None)
        control.initial_done = json.loads(json.dumps(done))
        n = W.apply_verify_inbox(control, done, {})
        return n, list((root / "verify-inbox").glob("*.json"))

    def test_replaces_named_capture_and_is_not_retained(self):
        other = "https://a.com/x"
        done = {GONE: {"status": "unverified", "capture": OLD, "tries": 1, "last": "2026-10-20T00:00:00Z"},
                other: {"status": "unverified", "capture": "https://web.archive.org/web/1/" + other,
                        "last": "2026-10-20T00:00:00Z"}}
        payload = {"schema": 1, "lane": "source-gone", "updates": {
            GONE: {"capture": GOOD, "status": "verified", "replaces_capture": OLD, "verify": {"method": G.METHOD}},
            other: {"capture": "https://web.archive.org/web/2/" + other, "status": "verified",
                    "replaces_capture": "https://web.archive.org/web/9/" + other, "verify": {"method": G.METHOD}}}}
        n, left = self.apply(done, payload)
        self.assertEqual(1, n)
        self.assertEqual(("verified", GOOD, "source-gone"),
                         (done[GONE]["status"], done[GONE]["capture"], done[GONE]["verify"]["lane"]))
        self.assertEqual("unverified", done[other]["status"])  # wrong replaces_capture: conflict
        self.assertEqual([], left)

    def test_manpc_lane_still_refuses_a_different_capture(self):
        done = {GONE: {"status": "unverified", "capture": OLD, "last": "2026-10-20T00:00:00Z"}}
        payload = {"schema": 1, "lane": "manpc", "updates": {
            GONE: {"capture": GOOD, "status": "verified", "replaces_capture": OLD, "verify": {}}}}
        n, left = self.apply(done, payload)
        self.assertEqual(0, n)
        self.assertEqual(1, len(left))


if __name__ == "__main__":
    unittest.main()

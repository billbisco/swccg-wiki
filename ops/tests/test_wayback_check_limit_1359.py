"""swccg-guild/work#1359, 25 Dec 2026: one archive.org answer that trickled in kept a check waiting until
systemd killed the run; the result was not saved and the next run began with the same page."""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import offline_guard  # noqa: F401  hermetic: fixture keys, loopback-only sockets
import signal
import socketserver
import sys
import threading
import time
import unittest
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import wayback_worker as W  # noqa: E402

WHY = "redirects to another capture 20261025125351 (no capture at 20261225160120)"


def page(n):
    return f"https://www.stephenskilton.com/decktech_archives/{n}/"


def row(n, status="unverified"):
    return {"capture": "https://web.archive.org/web/20261225160120/" + page(n), "status": status,
            "last": f"2026-12-25T16:{n:02}:00Z", "verify": {"method": "strict", "reason": WHY}}


class Trickle(socketserver.BaseRequestHandler):
    """One byte every 0.1 s: never silent long enough for a socket timeout."""
    def handle(self):
        self.request.recv(4096)
        try:
            self.request.sendall(b"HTTP/1.1 " + self.server.status + b" X\r\nContent-Type: text/html\r\nContent-Length: 100000\r\n\r\n")
            while True:
                self.request.sendall(b"x"); time.sleep(0.1)
        except OSError:
            pass


class Control:
    """Counts what a killed run would still find in the journal."""
    def __init__(self, done):
        self.initial_done, self.saved = {u: dict(e) for u, e in done.items()}, []

    def checkpoint(self, done, baseline):
        self.saved.append(sorted(u for u, e in done.items() if e != baseline.get(u)))


@unittest.skipUnless(hasattr(signal, "setitimer"), "needs SIGALRM")
class CheckLimit(unittest.TestCase):
    def serve(self, status=b"200"):
        server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), Trickle)
        server.daemon_threads, server.status = True, status
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close); self.addCleanup(server.shutdown)
        return f"http://127.0.0.1:{server.server_address[1]}/page"

    def timed(self, call, *args):
        start = time.monotonic()
        with patch.object(W, "CHECK_SECONDS", 1.0):
            try:
                result = call(*args)
            except W.VerifyRetry as error:
                result = error
        self.assertLess(time.monotonic() - start, 4)
        self.assertEqual((0.0, 0.0), signal.getitimer(signal.ITIMER_REAL))
        return result

    def test_trickling_answer_is_stopped(self):
        self.assertIsInstance(self.timed(W.fetch, self.serve()), W.CheckTimeout)

    def test_limit_covers_the_whole_check_not_each_request(self):
        def slow(_url):
            time.sleep(0.4)
            return 302, {"Location": "https://web.archive.org/web/20261225160120id_/" + page(1)}, b""
        with patch.object(W, "_raw_get", slow):
            error = self.timed(W.verify, page(1), row(1)["capture"])
        self.assertIsInstance(error, W.CheckTimeout)

    def test_a_broad_except_cannot_swallow_the_limit(self):
        def stubborn(_url):
            try:
                time.sleep(20)
            except Exception:  # noqa: BLE001
                pass
            time.sleep(20)  # the next wait must be stopped too
        real = signal.setitimer
        with patch.object(W.signal, "setitimer", lambda which, first, again=0: real(which, first, 0.5 if again else 0)):
            self.assertIsInstance(self.timed(W.limited(stubborn), "x"), W.CheckTimeout)

    def test_near_the_end_of_the_run_a_check_gets_less_time(self):
        start = time.monotonic()
        with patch.multiple(W, CHECK_UNTIL=start - 5, CHECK_MIN_SECONDS=0.5):
            with self.assertRaises(W.CheckTimeout):
                W.limited(lambda _x: time.sleep(20))("x")
        self.assertLess(time.monotonic() - start, 3)

    def test_timeout_costs_the_row_no_try(self):
        e = row(1, "ok")
        with patch.object(W, "strict_check", side_effect=W.CheckTimeout("slow")):
            W.try_verify(page(1), e)
        self.assertEqual("ok", e["status"]); self.assertNotIn("verify_tries", e)
        self.assertEqual("manpc", e["verify"]["defer"])


class AdoptSlot(unittest.TestCase):
    def run_slot(self, answers):
        done = {page(n): row(n) for n in range(1, 5)}
        control, changed, asked = Control(done), {}, []
        def verify_entry(url, e, get=None):
            asked.append(url)
            answer = answers.get(url)
            if answer:
                raise answer
            e.update(status="verified", verify={"method": "sha256"})
            return True
        with patch.multiple(W, verify_entry=verify_entry, VERIFY_GAP_S=0):
            W.adopt_slot(control, done, changed, time.monotonic() + 600)
        return done, control, changed, asked

    def test_every_page_is_saved_before_the_next_one(self):
        _, control, _, asked = self.run_slot({})
        self.assertEqual(4, len(asked))
        self.assertEqual([1, 2, 3, 4], [len(saved) for saved in control.saved])

    def test_page_without_answer_waits_and_the_others_go_on(self):
        slow = page(4)  # the newest row, so the first in line
        done, control, changed, asked = self.run_slot({slow: W.CheckTimeout("no answer")})
        self.assertEqual(slow, asked[0]); self.assertEqual(4, len(asked))
        self.assertEqual([slow], control.saved[0])
        self.assertEqual("unverified", done[slow]["status"]); self.assertEqual(WHY, done[slow]["verify"]["reason"])
        self.assertIn(slow, changed)
        self.assertEqual([], W.adoption_candidates(done))
        later = W.now() + W.ADOPT_WAIT + timedelta(minutes=1)
        with patch.object(W, "now", lambda: later):
            self.assertEqual([slow], W.adoption_candidates(done))

    def test_refusal_still_ends_the_slot(self):
        _, _, _, asked = self.run_slot({page(4): W.VerifyRetry("HTTP 503", side="capture")})
        self.assertEqual([page(4)], asked)


class OwnFiles(unittest.TestCase):
    """swccg-guild/work#1565: captures of our own files that never existed stayed "ok" for ever."""
    URL = "https://swccg.com/snapshots/pc/2026-world-championship-example.html"

    def own(self, hours, url=None, **extra):
        return {"capture": "https://web.archive.org/web/20261224144824/" + (url or self.URL), "status": "ok",
                "last": W.iso(W.now() - timedelta(hours=hours)), "tries": 1,
                "verify": {"at": W.iso(W.now()), "defer": "cdx-batch"}, **extra}

    def test_daily_check_has_a_day_then_the_row_is_checked_directly(self):
        self.assertEqual([], W.backlog_rows({self.URL: self.own(23)}))
        self.assertEqual([self.URL], W.backlog_rows({self.URL: self.own(25)}))
        self.assertEqual([], W.backlog_rows({self.URL: self.own(25)}, scope=set()))

    def test_own_overdue_files_come_before_newer_pages_of_other_sites(self):
        older = self.URL.replace("example", "older")
        done = {page(1): {**row(1, "ok"), "last": W.iso(W.now())}, older: self.own(90, older), self.URL: self.own(30)}
        self.assertEqual([self.URL, older, page(1)], W.backlog_rows(done))

    def test_missing_capture_is_saved_again_and_goes_first(self):
        import tempfile
        with tempfile.TemporaryDirectory() as root:
            (Path(root) / "pc").mkdir()
            (Path(root) / "pc/2026-world-championship-example.html").write_text("page")
            e = self.own(30)
            with patch.dict(_os.environ, SWCCG_SNAPSHOT_ROOT=root), \
                    patch.object(W, "strict_check", return_value=(False, "capture HTTP 404")):
                self.assertTrue(W.verify_backlog_row(self.URL, e))
        self.assertEqual(("retry", 0, True), (e["status"], e["tries"], e["recapture"]))
        self.assertGreaterEqual(W.now() - W.parse(e["last"]), W.RETRY_AFTER - timedelta(seconds=5))
        self.assertIn("404", e["verify"]["reason"])
        self.assertEqual(self.URL, W.order_queue([page(1), self.URL], {self.URL: e})[0])

    def test_matching_capture_becomes_verified(self):
        same = {"status": 200, "ctype": "text/html", "sha256": "a" * 64, "size": 4, "body": b"page"}
        e = self.own(30)
        with patch.multiple(W, strict_check=lambda c: (True, "ok"), fetch=lambda u: same):
            W.verify_backlog_row(self.URL, e)
        self.assertEqual("verified", e["status"])

    def test_other_sites_are_not_saved_again_from_here(self):
        e = row(1, "ok")
        with patch.object(W, "strict_check", return_value=(False, "capture HTTP 404")):
            W.verify_backlog_row(page(1), e)
        self.assertEqual("unverified", e["status"])

    def test_html_snapshot_does_not_wait_behind_files_with_an_item_copy(self):
        image = "https://swccg.com/snapshots/pc/picture.png"
        covered = {"swccg-com-snapshots/pc/2026-world-championship-example.html", "swccg-com-snapshots/pc/picture.png"}
        order = W.order_queue([image, "https://swccg.com/wiki/Deck", self.URL], {}, covered)
        self.assertEqual([self.URL, "https://swccg.com/wiki/Deck", image], order)


if __name__ == "__main__":
    unittest.main()

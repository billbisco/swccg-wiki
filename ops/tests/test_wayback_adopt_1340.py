"""swccg-guild/work#1340 (25 Dec 2026): Save Page Now said "success" for re-saves of pages that were
already archived, but the new timestamps never reached the Wayback index; replay redirected to the
older capture and every such row ended "unverified". The worker now adopts the older capture when it
matches the live page, and checks a row's held capture before saving it again."""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import offline_guard  # noqa: F401  hermetic: fixture keys, loopback-only sockets
import hashlib
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import wayback_worker as W  # noqa: E402

URL = "https://www.stephenskilton.com/decktech_archives/17976/"
NEW = "https://web.archive.org/web/20261225160120/" + URL
OLD = "https://web.archive.org/web/20261025125351/" + URL
PAGE = (b"<html><head><title>Deck 17976</title></head><body><h1>Hidden Base</h1>"
        b"<p>Decklist and strategy notes for a Hidden Base deck from the old decktech archive.</p></body></html>")


def resp(body, ctype="text/html", status=200):
    return {"status": status, "ctype": ctype, "sha256": hashlib.sha256(body).hexdigest(),
            "size": len(body), "body": body}


def fake_get(table):
    def get(url):
        if url not in table:
            raise AssertionError(f"unexpected fetch {url}")
        return table[url]
    return get


def strict(table):
    """strict_check stand-in: NEW redirects to OLD, OLD is a real indexed capture."""
    def check(capture):
        return table[capture]
    return check


PHANTOM = {NEW: (False, "redirects to another capture 20261025125351 (no capture at 20261225160120)"),
           OLD: (True, "ok")}


class Adoption(unittest.TestCase):
    def setUp(self):
        p = patch.multiple(W, strict_check=strict(PHANTOM), VERIFY_GAP_S=0)
        p.start()
        self.addCleanup(p.stop)

    def test_redirect_to_matching_older_capture_is_adopted(self):
        e = {"capture": NEW, "status": "ok", "last": "2026-12-25T16:06:53Z"}
        get = fake_get({W.id_url(OLD): resp(PAGE), URL: resp(PAGE)})
        self.assertTrue(W.verify_entry(URL, e, get))
        self.assertEqual(e["status"], "verified")
        self.assertEqual(e["capture"], OLD)
        self.assertEqual(e["verify"]["adopted_from"], NEW)

    def test_older_capture_that_differs_is_not_adopted(self):
        e = {"capture": NEW, "status": "ok", "last": "2026-12-25T16:06:53Z"}
        other = b"<html><body><p>Something else entirely, nothing in common at all here.</p></body></html>"
        get = fake_get({W.id_url(OLD): resp(other), URL: resp(PAGE)})
        W.verify_entry(URL, e, get)
        self.assertEqual(e["status"], "unverified")
        self.assertEqual(e["capture"], NEW)
        self.assertEqual(e["verify"]["adopt"]["capture"], OLD)

    def test_recapture_rows_never_adopt(self):
        for extra in ({"recapture": True}, {"previous_capture": OLD}, {"registered_payload_sha256": "a" * 64}):
            with self.subTest(extra=extra):
                e = {"capture": NEW, "status": "ok", "last": "2026-12-25T16:06:53Z", **extra}
                W.verify_entry(URL, e, fake_get({}))
                self.assertEqual(e["status"], "unverified")
                self.assertEqual(e["capture"], NEW)

    def test_other_strict_failures_do_not_adopt(self):
        with patch.object(W, "strict_check", lambda c: (False, "capture HTTP 404")):
            e = {"capture": NEW, "status": "ok", "last": "2026-12-25T16:06:53Z"}
            W.verify_entry(URL, e, fake_get({}))
        self.assertEqual(e["status"], "unverified")
        self.assertNotIn("adopt", e["verify"])

    def test_archive_trouble_on_the_older_capture_defers(self):
        e = {"capture": NEW, "status": "ok", "last": "2026-12-25T16:06:53Z"}
        get = fake_get({W.id_url(OLD): resp(b"", status=503), URL: resp(PAGE)})
        with self.assertRaises(W.VerifyRetry):
            W.verify_entry(URL, e, get)
        self.assertEqual(e["status"], "ok")
        self.assertEqual(e["capture"], NEW)


class PresubmitCheck(unittest.TestCase):
    def setUp(self):
        p = patch.multiple(W, strict_check=strict({OLD: (True, "ok")}), VERIFY_GAP_S=0)
        p.start()
        self.addCleanup(p.stop)

    def test_retry_row_with_matching_capture_is_not_saved_again(self):
        e = {"capture": OLD, "status": "retry", "tries": 2, "last": "2026-11-14T12:50:38Z",
             "error": "<urlopen error [Errno 111] Connection refused>"}
        self.assertTrue(W.presubmit_verified(URL, e, fake_get({W.id_url(OLD): resp(PAGE), URL: resp(PAGE)})))
        self.assertEqual(e["status"], "verified")
        self.assertEqual(e["capture"], OLD)
        self.assertNotIn("error", e)

    def test_changed_page_is_saved_again(self):
        e = {"capture": OLD, "status": "failed", "tries": 3, "last": "2026-11-14T12:50:38Z"}
        newer = b"<html><body><p>Completely rewritten page with no words shared whatsoever.</p></body></html>"
        self.assertFalse(W.presubmit_verified(URL, e, fake_get({W.id_url(OLD): resp(PAGE), URL: resp(newer)})))
        self.assertEqual(e["status"], "failed")

    def test_errors_fall_back_to_saving(self):
        e = {"capture": OLD, "status": "retry", "tries": 1, "last": "2026-11-14T12:50:38Z"}
        get = fake_get({W.id_url(OLD): resp(b"", status=503)})
        self.assertFalse(W.presubmit_verified(URL, e, get))
        self.assertEqual(e["status"], "retry")

    def test_rows_that_need_a_new_capture_are_left_alone(self):
        for e in ({"capture": "", "status": "retry", "last": "2026-11-14T12:50:38Z"},
                  {"capture": OLD, "status": "retry", "recapture": True, "last": "2026-11-14T12:50:38Z"},
                  {"capture": OLD, "status": "retry", "dead_capture": OLD, "last": "2026-11-14T12:50:38Z"},
                  {"capture": OLD, "status": "unverified", "last": "2026-11-14T12:50:38Z"}):
            with self.subTest(e=e):
                self.assertFalse(W.presubmit_verified(URL, dict(e), fake_get({})))
        own = "https://swccg.com/snapshots/forum/p1.html"
        self.assertFalse(W.presubmit_verified(own, {"capture": "https://web.archive.org/web/20261025125351/" + own,
                                                    "status": "retry", "last": "2026-11-14T12:50:38Z"}, fake_get({})))


class Candidates(unittest.TestCase):
    def test_only_untried_redirect_rows_are_candidates(self):
        why = PHANTOM[NEW][1]
        done = {
            URL: {"capture": NEW, "status": "unverified", "last": "2026-12-25T16:06:53Z",
                  "verify": {"method": "strict", "reason": why}},
            URL + "tried": {"capture": NEW, "status": "unverified", "last": "2026-12-25T16:06:53Z",
                            "verify": {"method": "strict", "reason": why, "adopt": {"capture": OLD}}},
            URL + "404": {"capture": NEW, "status": "unverified", "last": "2026-12-25T16:06:53Z",
                          "verify": {"method": "strict", "reason": "capture HTTP 404"}},
            URL + "ok": {"capture": NEW, "status": "ok", "last": "2026-12-25T16:06:53Z"},
        }
        self.assertEqual(W.adoption_candidates(done), [URL])


if __name__ == "__main__":
    unittest.main()

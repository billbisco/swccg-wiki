"""Tests for the capture verification in ops/wayback_worker.py. Run: python3 -m unittest discover -s ops/tests"""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import offline_guard  # noqa: F401  hermetic: fixture keys, loopback-only sockets
import hashlib
import json
import time
import os
import sys
import tempfile
import unittest
from unittest.mock import patch
import urllib.error
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import wayback_worker as W  # noqa: E402

REAL_STRICT, REAL_DELETE_CHECK = W.strict_check, W.delete_check


def setUpModule():
    global control_patch, strict_patch
    strict_patch = patch.object(W, "strict_check", lambda capture: (True, "ok"))  # network check; exercised in StrictCheck below
    strict_patch.start()
    control_patch = patch.object(W, "control_directory", lambda repo: repo / ".test-control")
    control_patch.start()


def tearDownModule():
    strict_patch.stop()
    control_patch.stop()

CAP = "https://web.archive.org/web/20261020174512/https://res.starwarsccg.org/legacyblocks/VirtualBlock7_1.pdf"
PDF = b"%PDF-1.4 fake pdf bytes " * 100
PAGE = (b"<!DOCTYPE html><html><head><title>Ultimate Power Rules Questions</title><script>var x=1;</script></head>"
        b"<body><h1>Ultimate Power Rules Questions</h1><p>Post your rules questions about Virtual Block 7.1 "
        b"Ultimate Power here. The set came out on 18 June 2010.</p></body></html>")


def resp(body, ctype="application/pdf", status=200):
    return {"status": status, "ctype": ctype, "sha256": hashlib.sha256(body).hexdigest(), "size": len(body), "body": body}


def fake_get(table):
    def get(url):
        if url not in table:
            raise AssertionError(f"unexpected fetch {url}")
        r = table[url]
        if isinstance(r, Exception):
            raise r
        return r
    return get


class LedgerTimestamps(unittest.TestCase):
    def test_aware_iso_forms_normalize_to_the_same_utc_instant(self):
        expected = datetime(2026, 11, 14, 14, 29, 49, 413003, timezone.utc)
        for value in ("2026-11-14T14:29:49.413003Z",
                      "2026-11-14T14:29:49.413003+00:00",
                      "2026-11-14T10:29:49.413003-04:00",
                      "2026-11-14T20:14:49.413003+05:45"):
            with self.subTest(value=value):
                self.assertEqual(expected, W.parse(value))
                self.assertIs(timezone.utc, W.parse(value).tzinfo)
        self.assertEqual(expected.replace(microsecond=0), W.parse("2026-11-14T14:29:49Z"))
        self.assertEqual(expected.replace(microsecond=0), W.parse("2026-11-14T14:29:49+00:00"))

    def test_naive_and_invalid_timestamps_are_not_assigned_a_local_timezone(self):
        for value in ("2026-11-14T14:29:49", "2026-11-14", "", "not-a-timestamp"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                W.parse(value)
        self.assertIsNone(W.pending_age({"last": "not-a-timestamp"}))

    def test_pending_cap_uses_instants_not_offset_or_fraction_string_order(self):
        now = datetime(2026, 11, 20, 14, 0, tzinfo=timezone.utc)
        rows = {"older": {"status": "pending", "last": "2026-11-20T18:30:00+05:45"},
                "whole": {"status": "pending", "last": "2026-11-20T13:00:00Z"},
                "fraction": {"status": "pending", "last": "2026-11-20T09:00:00.000001-04:00"}}
        self.assertEqual(["fraction", "whole"], W.pending_confirm_urls(rows, now_t=now, cap=2))


class CanaryVerify(unittest.TestCase):
    """#1359: the half-open canary is verified at once, not left for the bulk CDX check."""
    URL = "https://swccg.com/snapshots/forum/p1.html"

    def test_own_file_waits_for_bulk_check_unless_it_is_the_canary(self):
        from types import SimpleNamespace
        self.assertTrue(W.batch_checked(self.URL))
        for state, verified in (({"mode": "healthy", "probe_url": None}, False),
                                ({"mode": "half_open", "probe_url": "https://example.org/other"}, False),
                                ({"mode": "half_open", "probe_url": "https://swccg.com/snapshots/forum/p1.html"}, True)):
            e = {"status": "ok", "capture": "https://web.archive.org/web/20261207000000/" + self.URL}
            with patch.object(W, "ACTIVE_CONTROL", SimpleNamespace(state=state)), \
                 patch.object(W, "verify_entry") as check:
                W.try_verify(self.URL, e)
            self.assertEqual(verified, check.called, state)
            self.assertEqual(not verified, (e.get("verify") or {}).get("defer") == "cdx-batch")


class IdUrl(unittest.TestCase):
    def test_id_url(self):
        self.assertEqual(W.id_url(CAP), "https://web.archive.org/web/20261020174512id_/https://res.starwarsccg.org/legacyblocks/VirtualBlock7_1.pdf")
        self.assertEqual(W.id_url("https://web.archive.org/web/20261020174512if_/https://x.org/"),
                         "https://web.archive.org/web/20261020174512id_/https://x.org/")


class Verify(unittest.TestCase):
    src = "https://res.starwarsccg.org/legacyblocks/VirtualBlock7_1.pdf"

    def test_file_sha256_match(self):
        st, info = W.verify(self.src, CAP, fake_get({W.id_url(CAP): resp(PDF), self.src: resp(PDF)}))
        self.assertEqual(st, "verified")
        self.assertEqual(info["method"], "sha256")
        self.assertEqual(info["sha256"], hashlib.sha256(PDF).hexdigest())

    def test_file_sha256_mismatch(self):
        st, info = W.verify(self.src, CAP, fake_get({W.id_url(CAP): resp(PDF + b"x"), self.src: resp(PDF)}))
        self.assertEqual(st, "unverified")
        self.assertIn("differs", info["reason"])

    def test_html_text_match_ignores_scripts_and_markup(self):
        url = "https://www.decktech.net/x/"
        cap = "https://web.archive.org/web/20261020174512/" + url
        live = PAGE.replace(b"var x=1;", b"var x=2; tracking()").replace(b"<h1>", b"<h1 class='big'>")
        st, info = W.verify(url, cap, fake_get({W.id_url(cap): resp(PAGE, "text/html; charset=utf-8"),
                                                url: resp(live, "text/html; charset=utf-8")}))
        self.assertEqual(st, "verified")
        self.assertEqual(info["method"], "text")
        self.assertGreaterEqual(info["text_match"], 0.99)

    def test_html_text_differs(self):
        url = "https://example.org/p"
        cap = "https://web.archive.org/web/20261020174512/" + url
        other = b"<html><body><p>Completely different content about something else entirely.</p></body></html>"
        st, info = W.verify(url, cap, fake_get({W.id_url(cap): resp(other, "text/html"), url: resp(PAGE, "text/html")}))
        self.assertEqual(st, "unverified")
        self.assertLess(info["text_match"], W.TEXT_MATCH)

    def test_cloudflare_capture_is_unverified(self):
        url = "https://swccg.com/snapshots/forum/t1.html"
        cap = "https://web.archive.org/web/20261020174512/" + url
        cf = b"<html><head><title>Just a moment...</title></head><body>cf-chl- challenge</body></html>"
        st, info = W.verify(url, cap, fake_get({W.id_url(cap): resp(cf, "text/html"), url: resp(PAGE, "text/html")}))
        self.assertEqual(st, "unverified")
        self.assertIn("Cloudflare", info["reason"])

    def test_source_unreachable_retries_then_gives_up(self):
        e = {"capture": CAP, "status": "ok", "last": "2026-10-20T00:00:00Z"}
        get = fake_get({W.id_url(CAP): resp(PDF), self.src: W.VerifyRetry("URLError: timed out")})
        for i in range(W.VERIFY_TRIES):
            self.assertTrue(W.verify_entry(self.src, e, get))
            self.assertEqual(e["status"], "ok" if i < W.VERIFY_TRIES - 1 else "unverified")
        self.assertIn("could not fetch", e["verify"]["reason"])

    def test_capture_403_counts_against_the_entry(self):
        e = {"capture": CAP, "status": "ok", "last": "2026-10-20T00:00:00Z"}
        get = fake_get({W.id_url(CAP): resp(b"", status=403)})
        for _ in range(W.VERIFY_TRIES):
            self.assertTrue(W.verify_entry(self.src, e, get))  # no raise: the backlog goes on
        self.assertEqual(e["status"], "unverified")
        self.assertIn("403", e["verify"]["error"])

    def test_capture_http_error_is_transient(self):
        get = fake_get({W.id_url(CAP): resp(b"", status=503)})
        with self.assertRaises(W.VerifyRetry):
            W.verify(self.src, CAP, get)


class RunLoop(unittest.TestCase):
    """run() end to end with archive.org and git stubbed out."""

    def setUp(self):
        self.saved = {k: getattr(W, k) for k in ("reset_to_origin", "commit_and_push", "spn2_submit", "spn2_status",
                                                  "capture_ok", "fetch", "AUTH", "GAP_S", "MAX_SUBMITS_PER_RUN",
                                                  "wiki_snapshot_wayback_paths")}
        W.wiki_snapshot_wayback_paths = lambda: set()
        self.sleep = W.time.sleep
        W.time.sleep = lambda s: None
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        (self.repo / "ops/wayback").mkdir(parents=True)
        self.src = "https://res.starwarsccg.org/legacyblocks/VirtualBlock7_1.pdf"
        self.old = "https://res.starwarsccg.org/legacyblocks/VirtualBlock4.pdf"
        (self.repo / W.QUEUE).write_text(self.src + "\n" + self.old + "\n")
        old_cap = "https://web.archive.org/web/20261019000000/" + self.old
        (self.repo / W.DONE).write_text(json.dumps({self.old: {"capture": old_cap, "status": "ok", "tries": 1,
                                                                "last": "2026-10-19T00:00:00Z"}}))
        self.pushed = []
        W.reset_to_origin = lambda repo: None
        W.commit_and_push = lambda repo, paths, msg, redo: bool(redo()) and (self.pushed.append(msg) or True)
        W.AUTH = "LOW test:test"
        W.GAP_S = 0
        W.spn2_submit = lambda url: {"job_id": "spn2-test"}
        W.spn2_status = lambda job: {"status": "success", "timestamp": "20261020193000", "original_url": self.src}
        W.capture_ok = lambda cap: True
        new_cap = "https://web.archive.org/web/20261020193000/" + self.src
        W.fetch = fake_get({W.id_url(new_cap): resp(PDF), self.src: resp(PDF),
                            W.id_url(old_cap): resp(b"old pdf"), self.old: resp(b"old pdf")})

    def tearDown(self):
        for k, v in self.saved.items():
            setattr(W, k, v)
        W.time.sleep = self.sleep
        self.tmp.cleanup()

    def test_retry_with_persisted_fractional_offset_timestamp_reaches_submission(self):
        done = json.loads((self.repo / W.DONE).read_text())
        done[self.src] = {"status": "retry", "tries": 1, "last": "2026-11-14T14:29:49.413003+00:00"}
        (self.repo / W.DONE).write_text(json.dumps(done))
        with patch.object(W, "now", return_value=datetime(2026, 11, 20, 12, tzinfo=timezone.utc)), \
             patch.object(W, "spn2_submit", return_value={"job_id": "spn2-test"}) as submit:
            W.run(self.repo, minutes=5)
        submit.assert_called_once_with(self.src)
        saved = json.loads((self.repo / W.DONE).read_text())
        self.assertEqual("verified", saved[self.src]["status"])
        self.assertEqual("sha256", saved[self.src]["verify"]["method"])
        self.assertEqual(done[self.old]["capture"], saved[self.old]["capture"])

    def test_fractional_retry_boundary_preserves_cooldown_and_due_work(self):
        clock = datetime(2026, 11, 20, 12, tzinfo=timezone.utc)
        (self.repo / W.QUEUE).write_text(self.src + "\n")
        for remaining in (timedelta(microseconds=1), timedelta(0)):
            with self.subTest(remaining=remaining):
                entry = {"status": "retry", "tries": 1,
                         "last": (clock - W.RETRY_AFTER + remaining).astimezone(timezone(timedelta(hours=-4))).isoformat()}
                (self.repo / W.DONE).write_text(json.dumps({self.src: entry}))
                with patch.object(W, "now", return_value=clock), \
                     patch.object(W, "control_directory", return_value=self.repo / ("boundary-" + str(remaining.microseconds))), \
                     patch.object(W, "spn2_submit", return_value={"job_id": "spn2-test"}) as submit:
                    W.run(self.repo, minutes=5)
                saved = json.loads((self.repo / W.DONE).read_text())
                if remaining:
                    submit.assert_not_called()
                    self.assertEqual(entry, saved[self.src])
                else:
                    submit.assert_called_once_with(self.src)
                    self.assertEqual("verified", saved[self.src]["status"])

    def test_new_url_and_backlog_end_verified(self):
        W.run(self.repo, minutes=5)
        done = json.loads((self.repo / W.DONE).read_text())
        self.assertEqual(done[self.src]["status"], "verified")
        self.assertEqual(done[self.src]["capture"], "https://web.archive.org/web/20261020193000/" + self.src)
        self.assertEqual(done[self.src]["verify"]["method"], "sha256")
        self.assertEqual(done[self.old]["status"], "verified")
        self.assertTrue(self.pushed and self.pushed[0].startswith("wayback: 2 verified"))

    def test_verified_urls_are_not_resubmitted(self):
        W.run(self.repo, minutes=5)
        W.spn2_submit = lambda url: self.fail("resubmitted " + url)
        self.pushed.clear()
        W.run(self.repo, minutes=5)
        self.assertEqual(self.pushed, [])

    def test_max_submits_per_run_caps_new_saves(self):
        extra = "https://res.starwarsccg.org/legacyblocks/VirtualBlock8.pdf"
        (self.repo / W.QUEUE).write_text(self.src + "\n" + extra + "\n")
        submitted = []
        W.MAX_SUBMITS_PER_RUN = 1
        W.spn2_submit = lambda url: submitted.append(url) or {"job_id": "spn2-test"}
        W.run(self.repo, minutes=5)
        self.assertEqual(submitted, [self.src])
        done = json.loads((self.repo / W.DONE).read_text())
        self.assertNotIn(extra, done)

    def pace_state(self):
        return json.loads((self.repo / ".test-control" / "pace-state.json").read_text())

    def test_run_writes_pace_state_and_sizes_promotion_from_buffer(self):
        W.MAX_SUBMITS_PER_RUN = 0
        seen = {}
        real = W.OwnerAdapter
        def adapter(*args, **kwargs):
            seen.update(kwargs)
            return real(*args, **kwargs)
        with patch.object(W, "OwnerAdapter", side_effect=adapter):
            W.run(self.repo, minutes=5)
        state = self.pace_state()
        # One submit of a 12 allowance: the queue ran out, so the pace holds.
        self.assertEqual(12, state["allowance"])
        self.assertEqual({"submits": 1, "refusals": 0, "rate_limited": False, "used_full_allowance": False},
                         {k: state["last_run"][k] for k in ("submits", "refusals", "rate_limited",
                                                            "used_full_allowance")})
        self.assertEqual({"target_buffer": 333, "buffer_before": 1, "cap": 200},
                         {k: state["promotion"][k] for k in ("target_buffer", "buffer_before", "cap")})
        self.assertEqual(200, seen["limit"])
        self.assertEqual(6, seen["finish_limit"])
        self.assertEqual(10, seen["observe_max"])
        self.assertLessEqual(seen["prepare_seconds"], 150)

    def test_throttled_submit_halves_the_pace_and_keeps_the_cooldown(self):
        W.MAX_SUBMITS_PER_RUN = 0
        def throttled(url):
            raise W.Throttled("HTTP 429", 429, "120")
        W.spn2_submit = throttled
        W.run(self.repo, minutes=5)
        state = self.pace_state()
        self.assertEqual(6, state["allowance"])
        self.assertTrue(state["last_run"]["rate_limited"])
        control = json.loads((self.repo / ".test-control" / "control.json").read_text())
        self.assertEqual("open", control["mode"])
        log = [json.loads(x) for x in (self.repo / ".test-control" / "pace-log.jsonl").read_text().splitlines()]
        self.assertEqual((12, 6), (log[-1]["from"], log[-1]["to"]))

    # --- #1375 review: refusals stop submitting, pushback blocks raises, paced polls ---
    def fresh_queue(self, n, allowance):
        import wayback_pace as pace
        urls = [f"https://res.starwarsccg.org/legacyblocks/Review{i}.pdf" for i in range(n)]
        (self.repo / W.QUEUE).write_text("".join(u + "\n" for u in urls))
        control = self.repo / ".test-control"
        control.mkdir(parents=True, exist_ok=True)
        (control / "pace-state.json").write_text(json.dumps({"schema_version": pace.SCHEMA_VERSION,
                                                             "allowance": allowance, "gap_s": 15.0}))
        W.MAX_SUBMITS_PER_RUN = 0
        W.spn2_status = lambda job: {"status": "error", "message": "fixture"}
        # time.sleep is stubbed, so the real clock never passes the per-submit
        # spacing; let several submits through (provider pauses still apply).
        spacing = patch.object(W.Control, "may_submit",
                               lambda control, url: control.state["mode"] in {"healthy", "half_open"})
        spacing.start()
        self.addCleanup(spacing.stop)
        return urls

    def control_state(self):
        return json.loads((self.repo / ".test-control" / "control.json").read_text())

    def test_refused_submit_records_cooldown_and_stops_submitting(self):
        import urllib.error
        self.fresh_queue(3, 6)
        calls = []
        def refused(url):
            calls.append(url)
            raise urllib.error.URLError(ConnectionRefusedError(111, "Connection refused"))
        W.spn2_submit = refused
        with patch.dict(os.environ, {"WAYBACK_PACE_MIN": "1"}), patch("builtins.print"):
            W.run(self.repo, minutes=5)
        self.assertEqual(1, len(calls))
        control = self.control_state()
        self.assertEqual("network_refused", control["provider_event"])
        self.assertGreater(control["next_attempt"], time.time() + 600)
        state = self.pace_state()
        self.assertEqual(3, state["allowance"])
        self.assertGreaterEqual(state["last_run"]["refusals"], 1)

    def test_timeout_and_unclassified_submits_are_pushback(self):
        for error in (TimeoutError("timed out"), RuntimeError("no job_id: unclassified response")):
            with self.subTest(error=type(error).__name__):
                (self.repo / ".test-control" / "control.json").unlink(missing_ok=True)
                (self.repo / W.DONE).write_text("{}")
                self.fresh_queue(4, 4)
                def submit(url, error=error):
                    if url.endswith("Review1.pdf"):
                        raise error
                    return {"job_id": "spn2-" + url[-5]}
                W.spn2_submit = submit
                with patch.dict(os.environ, {"WAYBACK_PACE_MIN": "1"}), patch("builtins.print"):
                    W.run(self.repo, minutes=5)
                state = self.pace_state()
                self.assertEqual(2, state["allowance"])  # halved, never raised
                self.assertEqual(1, state["last_run"]["pushback"])
                self.assertEqual(3, state["last_run"]["accepted"])
                self.assertFalse(state["last_run"]["used_full_allowance"])

    def test_scoped_limit_and_answers_without_job_id_never_raise(self):
        urls = self.fresh_queue(4, 4)
        def submit(url):
            if url == urls[1]:
                raise W.ScopedLimit("url_daily_limit")  # per-URL, other URLs still go
            return {"job_id": "spn2-x"}
        W.spn2_submit = submit
        with patch.dict(os.environ, {"WAYBACK_PACE_MIN": "1"}), patch("builtins.print"):
            W.run(self.repo, minutes=5)
        state = self.pace_state()
        self.assertEqual(4, state["allowance"])  # 4 attempts but 3 accepted: hold
        self.assertEqual(1, state["last_run"]["scoped"])
        self.assertEqual(3, state["last_run"]["accepted"])

    def test_status_polls_are_paced(self):
        self.fresh_queue(1, 3)
        answers = iter([{"status": "pending"}, {"status": "pending"}, {"status": "error", "message": "x"}])
        W.spn2_status = lambda job: next(answers)
        sleeps = []
        W.time.sleep = sleeps.append
        with patch("builtins.print"):
            W.run(self.repo, minutes=5)
        self.assertEqual(3, sleeps.count(W.STATUS_POLL_GAP_S))
        self.assertGreaterEqual(W.STATUS_POLL_GAP_S, 3)
        self.assertNotIn(1, sleeps)

    def test_refused_status_poll_is_pushback_and_cooldown(self):
        import urllib.error
        self.fresh_queue(1, 6)
        def refused(job):
            raise urllib.error.URLError(ConnectionRefusedError(111, "Connection refused"))
        W.spn2_status = refused
        with patch.dict(os.environ, {"WAYBACK_PACE_MIN": "1"}), patch("builtins.print"):
            W.run(self.repo, minutes=5)
        self.assertEqual("network_refused", self.control_state()["provider_event"])
        state = self.pace_state()
        self.assertEqual(3, state["allowance"])
        self.assertEqual(1, state["last_run"]["pushback"])

    def test_pace_state_records_measured_run_starts(self):
        self.fresh_queue(1, 3)
        with patch("builtins.print"):
            W.run(self.repo, minutes=5)
            path = self.repo / ".test-control" / "control.json"
            control = json.loads(path.read_text())
            control["next_submission_at"] = 0  # stubbed sleep: lift our own spacing
            path.write_text(json.dumps(control))
            W.run(self.repo, minutes=5)
        starts = self.pace_state()["run_starts"]
        self.assertEqual(2, len(starts))
        self.assertLessEqual(starts[0], starts[1])

    def test_item_copy_phase_default_is_90_seconds(self):
        import wayback_link
        if not os.environ.get("SWCCG_LINK_IA_SECONDS"):
            self.assertEqual(90.0, wayback_link.IA_SECONDS)


class Fetch(unittest.TestCase):
    """fetch() decodes the Content-Encoding Wayback replays (gzip) before hashing."""

    def serve(self, body, headers):
        import http.server
        import threading

        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                for k, v in headers.items():
                    self.send_header(k, v)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *a):
                pass

        srv = http.server.HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.shutdown)
        return f"http://127.0.0.1:{srv.server_address[1]}/x.pdf"

    def test_gzip_capture_hashes_like_source(self):
        import gzip
        url = self.serve(gzip.compress(PDF), {"Content-Type": "application/pdf", "Content-Encoding": "gzip"})
        r = W.fetch(url)
        self.assertEqual(r["sha256"], hashlib.sha256(PDF).hexdigest())
        self.assertEqual(r["size"], len(PDF))

    def test_plain_body(self):
        url = self.serve(PAGE, {"Content-Type": "text/html"})
        r = W.fetch(url)
        self.assertEqual(r["body"], PAGE)
        self.assertTrue(W.is_html(r))


class CaptureSideErrors(unittest.TestCase):
    def test_capture_side_error_does_not_use_up_tries(self):
        e = {"capture": CAP, "status": "ok", "last": "2026-10-20T00:00:00Z"}
        get = fake_get({W.id_url(CAP): W.VerifyRetry("URLError: Connection refused")})
        with self.assertRaises(W.VerifyRetry):
            W.verify_entry("https://res.starwarsccg.org/legacyblocks/VirtualBlock7_1.pdf", e, get)
        self.assertEqual(e["status"], "ok")
        self.assertNotIn("verify_tries", e)


class WikiCiteIndex(unittest.TestCase):
    def test_parses_snapshot_wayback_exturlusage(self):
        calls = []

        def get_json(q):
            calls.append(q)
            if len(calls) == 1:
                return {
                    "query": {"exturlusage": [
                        {"title": "2021 Outrider Cup",
                         "url": "https://web.archive.org/web/20261013141331/https://swccg.com/snapshots/pc/outrider-cup-ii.html"},
                        {"title": "Other", "url": "https://web.archive.org/web/20261001000000/https://www.decktech.net/x"},
                    ]},
                    "continue": {"eucontinue": "1"},
                }
            return {"query": {"exturlusage": [
                {"title": "Forum",
                 "url": "https://web.archive.org/web/20261011184745id_/https://www.swccg.com/snapshots/forum/t86781.html"},
            ]}}

        paths = W.wiki_snapshot_wayback_paths(get_json)
        self.assertEqual(paths, {"pc/outrider-cup-ii.html", "forum/t86781.html"})
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0]["eunamespace"], "0|6")

    def test_cite_index_counts_file_pages(self):
        # #1530: a snapshot cited only on a File page must be re-checked like an article cite
        self.assertIn("p.page_namespace IN (0, 6)", W.WIKI_CITE_SQL)

    def test_parses_el_to_path(self):
        self.assertEqual(
            W.snapshot_rel_from_el_to_path(
                "/web/20261011191428/https://swccg.com/snapshots/pc/outrider-cup-ii.html"
            ),
            "pc/outrider-cup-ii.html",
        )
        self.assertEqual(
            W.snapshot_rel_from_el_to_path(
                "/web/20261011184745id_/https://www.swccg.com/snapshots/forum/t86781.html"
            ),
            "forum/t86781.html",
        )
        self.assertEqual(
            W.snapshot_rel_from_el_to_path(
                "https://web.archive.org/web/20261013141331/https://swccg.com/snapshots/pc/outrider-cup-ii.html"
            ),
            "pc/outrider-cup-ii.html",
        )
        self.assertIsNone(
            W.snapshot_rel_from_el_to_path("/web/20261011191428/https://www.decktech.net/x")
        )
        self.assertIsNone(
            W.snapshot_rel_from_el_to_path(
                "/web/20261011191428/https://swccg.com/snapshots/../etc/passwd"
            )
        )


class SnapshotDelete(unittest.TestCase):
    def setUp(self):
        self._dc = W.delete_check
        W.delete_check = lambda url, e: (True, "ok")
        self.addCleanup(setattr, W, "delete_check", self._dc)
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "snapshots"
        self.root.mkdir()
        self.log = self.root / "DELETED-after-wayback.log"
        (self.root / "pc").mkdir()
        self.fp = self.root / "pc" / "wrap.html"
        self.fp.write_bytes(b"<html>ok</html>")
        self.url = "https://swccg.com/snapshots/pc/wrap.html"
        self.e = {
            "capture": "https://web.archive.org/web/20261022114128/" + self.url,
            "status": "verified",
            "verify": {"method": "sha256"},
        }

    def tearDown(self):
        self.tmp.cleanup()

    def test_relpath_accepts_swccg_snapshot(self):
        self.assertEqual(W.snapshot_relpath(self.url), "pc/wrap.html")
        self.assertEqual(W.snapshot_relpath("https://www.swccg.com/snapshots/forum/t1.html"), "forum/t1.html")

    def test_relpath_rejects_other_hosts_and_traversal(self):
        self.assertIsNone(W.snapshot_relpath("https://www.decktech.net/starwarsccg/deck/14504"))
        self.assertIsNone(W.snapshot_relpath("https://swccg.com/preserved/x.html"))
        self.assertIsNone(W.snapshot_relpath("https://swccg.com/snapshots/../etc/passwd"))
        self.assertIsNone(W.snapshot_relpath("https://swccg.com/snapshots/"))

    def test_verified_snapshot_is_deleted_and_logged(self):
        self.assertTrue(W.delete_verified_snapshot(
            self.url, self.e, self.root, self.log, cited_paths={"pc/wrap.html"}
        ))
        self.assertFalse(self.fp.exists())
        log = self.log.read_text(encoding="utf-8")
        self.assertIn("\tdelete\tpc/wrap.html\t20261022114128\tverified (sha256) cited-on-wiki by wayback_worker", log)

    def test_verified_uncited_is_kept(self):
        self.assertFalse(W.delete_verified_snapshot(
            self.url, self.e, self.root, self.log, cited_paths=set()
        ))
        self.assertTrue(self.fp.exists())
        self.assertFalse(self.log.exists())

    def test_unverified_or_ok_is_kept(self):
        self.e["status"] = "ok"
        self.assertFalse(W.delete_verified_snapshot(self.url, self.e, self.root, self.log))
        self.assertTrue(self.fp.exists())
        self.e["status"] = "unverified"
        self.assertFalse(W.delete_verified_snapshot(self.url, self.e, self.root, self.log))
        self.assertTrue(self.fp.exists())

    def test_missing_file_is_not_an_error(self):
        self.fp.unlink()
        self.assertFalse(W.delete_verified_snapshot(self.url, self.e, self.root, self.log, cited_paths=set()))

    def test_run_prunes_already_verified_without_a_done_json_push(self):
        saved = {k: getattr(W, k) for k in ("reset_to_origin", "commit_and_push", "AUTH", "GAP_S",
                                            "wiki_snapshot_wayback_paths")}
        sleep = W.time.sleep
        W.time.sleep = lambda s: None
        repo = Path(self.tmp.name) / "repo"
        (repo / "ops/wayback").mkdir(parents=True)
        (repo / W.QUEUE).write_text(self.url + "\n")
        (repo / W.DONE).write_text(json.dumps({self.url: self.e}))
        pushed = []
        W.reset_to_origin = lambda repo: None
        W.commit_and_push = lambda repo, paths, msg, redo: bool(redo()) and (pushed.append(msg) or True)
        W.wiki_snapshot_wayback_paths = lambda: {"pc/wrap.html"}
        W.AUTH = "LOW test:test"
        W.GAP_S = 0
        os.environ["SWCCG_SNAPSHOT_ROOT"] = str(self.root)
        os.environ["SWCCG_SNAPSHOT_LOG"] = str(self.log)
        try:
            W.run(repo, minutes=1)
        finally:
            for k, v in saved.items():
                setattr(W, k, v)
            W.time.sleep = sleep
            os.environ.pop("SWCCG_SNAPSHOT_ROOT", None)
            os.environ.pop("SWCCG_SNAPSHOT_LOG", None)
        self.assertFalse(self.fp.exists())
        self.assertEqual(pushed, [])
        self.assertIn("pc/wrap.html", self.log.read_text(encoding="utf-8"))

    def test_run_keeps_verified_if_wiki_has_no_wayback_cite(self):
        saved = {k: getattr(W, k) for k in ("reset_to_origin", "commit_and_push", "AUTH", "GAP_S",
                                            "wiki_snapshot_wayback_paths")}
        sleep = W.time.sleep
        W.time.sleep = lambda s: None
        repo = Path(self.tmp.name) / "repo"
        (repo / "ops/wayback").mkdir(parents=True)
        (repo / W.QUEUE).write_text(self.url + "\n")
        (repo / W.DONE).write_text(json.dumps({self.url: self.e}))
        W.reset_to_origin = lambda repo: None
        W.commit_and_push = lambda repo, paths, msg, redo: bool(redo())
        W.wiki_snapshot_wayback_paths = lambda: set()
        W.AUTH = "LOW test:test"
        W.GAP_S = 0
        os.environ["SWCCG_SNAPSHOT_ROOT"] = str(self.root)
        os.environ["SWCCG_SNAPSHOT_LOG"] = str(self.log)
        try:
            W.run(repo, minutes=1)
        finally:
            for k, v in saved.items():
                setattr(W, k, v)
            W.time.sleep = sleep
            os.environ.pop("SWCCG_SNAPSHOT_ROOT", None)
            os.environ.pop("SWCCG_SNAPSHOT_LOG", None)
        self.assertTrue(self.fp.exists())


def raw(table):
    def get(url):
        if url not in table:
            raise AssertionError(f"unexpected fetch {url}")
        return table[url]
    return get


class StrictCheck(unittest.TestCase):
    """2026-10-26: done.json said verified for captures that 404; the file was then deleted."""
    TS = "20261020232414"
    ORIG = "https://swccg.com/snapshots/pc/bochum.html"
    CAP = f"https://web.archive.org/web/{TS}/{ORIG}"
    ID = f"https://web.archive.org/web/{TS}id_/{ORIG}"
    OLD = f"https://web.archive.org/web/20250101000000/{ORIG}"

    def cdx(self, rows):
        return lambda original, ts: rows

    def test_good_capture(self):
        ok, why = REAL_STRICT(self.CAP, get=raw({self.ID: (200, {}, b"<html>ok</html>")}),
                              cdx=self.cdx([[self.TS, "200", "text/html"]]))
        self.assertTrue(ok, why)

    def test_404_not_archived(self):
        body = b"<p>Hrm.</p><p>The Wayback Machine has not archived that URL.</p>"
        ok, why = REAL_STRICT(self.CAP, get=raw({self.ID: (404, {}, body)}), cdx=self.cdx([]))
        self.assertFalse(ok)
        self.assertIn("404", why)

    def test_200_error_page(self):
        body = b"<title>Wayback Machine</title> Wayback Machine doesn't have that page archived."
        ok, why = REAL_STRICT(self.CAP, get=raw({self.ID: (200, {}, body)}),
                              cdx=self.cdx([[self.TS, "200", "text/html"]]))
        self.assertFalse(ok)
        self.assertIn("error page", why)

    def test_redirect_to_other_timestamp_fails(self):
        loc = f"https://web.archive.org/web/20261013152327id_/{self.ORIG}"
        ok, why = REAL_STRICT(self.CAP, get=raw({self.ID: (302, {"Location": loc}, b"")}),
                              cdx=self.cdx([]))
        self.assertFalse(ok)
        self.assertIn("another capture", why)

    def test_redirect_off_archive_fails(self):
        ok, why = REAL_STRICT(self.CAP, get=raw({self.ID: (302, {"Location": "https://example.com/x"}, b"")}),
                              cdx=self.cdx([]))
        self.assertFalse(ok)

    def test_redirect_same_capture_then_404(self):
        loc = f"https://web.archive.org/web/{self.TS}id_/http://swccg.com/snapshots/pc/bochum.html"
        ok, why = REAL_STRICT(self.CAP, get=raw({self.ID: (302, {"Location": loc}, b""), loc: (404, {}, b"")}),
                              cdx=self.cdx([[self.TS, "200", "text/html"]]))
        self.assertFalse(ok)

    def test_replay_200_but_not_in_cdx_is_replay_only(self):
        ok, why = REAL_STRICT(self.CAP, get=raw({self.ID: (200, {}, b"<html>cached</html>")}), cdx=self.cdx([]))
        self.assertTrue(ok)
        self.assertTrue(why.startswith("replay-only"))

    def test_delete_refuses_replay_only(self):
        saved, gap = W.strict_check, W.VERIFY_GAP_S
        W.strict_check, W.VERIFY_GAP_S = (lambda c: (True, "replay-only: not in CDX")), 0
        W.DeleteBudget.left = 5
        try:
            ok, why = REAL_DELETE_CHECK(self.ORIG, {"capture": self.OLD})
        finally:
            W.strict_check, W.VERIFY_GAP_S = saved, gap
        self.assertFalse(ok)
        self.assertTrue(why.startswith("retry:"))

    def test_cdx_status_404_fails(self):
        ok, why = REAL_STRICT(self.CAP, get=raw({self.ID: (200, {}, b"<html>x</html>")}),
                              cdx=self.cdx([[self.TS, "404", "text/html"]]))
        self.assertFalse(ok)
        self.assertIn("statuscode 404", why)

    def test_cdx_revisit_ok(self):
        ok, _ = REAL_STRICT(self.CAP, get=raw({self.ID: (200, {}, b"<html>x</html>")}),
                            cdx=self.cdx([[self.TS, "-", "warc/revisit"]]))
        self.assertTrue(ok)

    def test_throttle_is_retry(self):
        with self.assertRaises(W.VerifyRetry):
            REAL_STRICT(self.CAP, get=raw({self.ID: (429, {}, b"")}), cdx=self.cdx([]))

    def test_verify_marks_strict_failure_unverified(self):
        saved = W.strict_check
        W.strict_check = lambda c: (False, "capture HTTP 404")
        try:
            status, info = W.verify(self.ORIG, self.CAP, get=raw({}))
        finally:
            W.strict_check = saved
        self.assertEqual(status, "unverified")
        self.assertIn("404", info["reason"])

    def test_delete_refuses_dead_capture_and_demotes(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name) / "snapshots"
        (root / "pc").mkdir(parents=True)
        fp = root / "pc/bochum.html"
        fp.write_text("x")
        e = {"capture": self.OLD, "status": "verified", "verify": {"method": "sha256"}}
        saved, gap = W.strict_check, W.VERIFY_GAP_S
        W.strict_check, W.VERIFY_GAP_S = (lambda c: (False, "capture HTTP 404")), 0
        W.DEMOTED.clear()
        W.DeleteBudget.left = 5
        try:
            self.assertFalse(W.delete_verified_snapshot(self.ORIG, e, root, Path(tmp.name) / "log",
                                                        cited_paths={"pc/bochum.html"}))
        finally:
            W.strict_check, W.VERIFY_GAP_S = saved, gap
        self.assertTrue(fp.exists())
        self.assertEqual(e["status"], "retry")  # staging file still there: re-save it
        self.assertTrue(e["recapture"])
        self.assertEqual(e["dead_capture"], self.OLD)
        self.assertIn(self.ORIG, W.DEMOTED)

    def test_delete_waits_for_young_capture(self):
        cap = "https://web.archive.org/web/" + W.now().strftime("%Y%m%d%H%M%S") + "/" + self.ORIG
        ok, why = REAL_DELETE_CHECK(self.ORIG, {"capture": cap})
        self.assertFalse(ok)
        self.assertIn("younger", why)


class PendingConfirm(unittest.TestCase):
    """Cap stalled pending polls; stop the walk when Wayback is down."""

    def test_skips_old_pending_and_caps_newest(self):
        from datetime import datetime, timedelta, timezone

        now_t = datetime(2026, 10, 25, 1, 0, 0, tzinfo=timezone.utc)
        done = {
            "https://old/1": {"status": "pending", "last": "2026-10-21T00:00:00Z", "job_id": "old"},
            "https://ok/1": {"status": "ok", "last": "2026-10-25T00:55:00Z"},
            "https://new/c": {"status": "pending", "last": "2026-10-25T00:10:00Z", "job_id": "c"},
            "https://new/a": {"status": "pending", "last": "2026-10-25T00:50:00Z", "job_id": "a"},
            "https://new/b": {"status": "pending", "last": "2026-10-25T00:40:00Z", "job_id": "b"},
            "https://new/nodate": {"status": "pending", "job_id": "x"},
        }
        got = W.pending_confirm_urls(done, now_t=now_t, max_age=timedelta(hours=2), cap=2)
        self.assertEqual(got, ["https://new/a", "https://new/b"])

    def test_archive_unreachable_detects_connection_refused(self):
        ex = urllib.error.URLError(ConnectionRefusedError(111, "Connection refused"))
        self.assertTrue(W.archive_unreachable(ex))
        self.assertFalse(W.archive_unreachable(RuntimeError("no job_id: not-found")))

    def test_verify_candidates_prefers_deferred_and_our_hosts(self):
        done = {
            "http://decipher.com/old.jpg": {"status": "unverified", "capture": "https://web.archive.org/web/1/http://decipher.com/old.jpg"},
            "https://example.org/x": {"status": "ok", "capture": "https://web.archive.org/web/1/https://example.org/x"},
            "https://res.starwarsccg.org/a.pdf": {"status": "ok", "capture": "https://web.archive.org/web/1/https://res.starwarsccg.org/a.pdf"},
            "https://swccg.com/robots.txt": {"status": "pending", "job_id": "spn2-x", "capture": "",
                                            "verify": {"defer": "manpc"}},
        }
        got = [row["url"] for row in W.verify_candidates(done, limit=4)]
        self.assertEqual(got[0], "https://swccg.com/robots.txt")
        self.assertEqual(got[1], "https://res.starwarsccg.org/a.pdf")
        self.assertEqual(got[-1], "http://decipher.com/old.jpg")

    def test_apply_verify_inbox_marks_ok_verified(self):
        tmp = tempfile.TemporaryDirectory()
        root = Path(tmp.name)
        inbox = root / "verify-inbox"
        inbox.mkdir()
        url = "https://res.starwarsccg.org/legacyblocks/VirtualBlock7_1.pdf"
        cap = "https://web.archive.org/web/20261020193000/" + url
        done = {url: {"capture": cap, "status": "ok", "tries": 1, "last": "2026-10-20T00:00:00Z"}}
        (inbox / "manpc-1.json").write_text(json.dumps({
            "schema": 1, "lane": "manpc",
            "updates": {url: {"capture": cap, "status": "verified",
                              "verify": {"method": "sha256", "sha256": "abc"}}},
        }))
        control = W.Control(root, None)
        control.initial_done = json.loads(json.dumps(done))
        changed = {}
        n = W.apply_verify_inbox(control, done, changed)
        self.assertEqual(1, n)
        self.assertEqual("verified", done[url]["status"])
        self.assertEqual("manpc", done[url]["verify"]["lane"])
        self.assertFalse(list(inbox.glob("*.json")))
        tmp.cleanup()

    def test_run_keeps_saving_when_confirm_connection_refused(self):
        saved = {k: getattr(W, k) for k in ("reset_to_origin", "commit_and_push", "spn2_submit", "spn2_status",
                                            "capture_ok", "fetch", "AUTH", "GAP_S", "MAX_SUBMITS_PER_RUN",
                                            "wiki_snapshot_wayback_paths")}
        sleep = W.time.sleep
        W.time.sleep = lambda s: None
        tmp = tempfile.TemporaryDirectory()
        repo = Path(tmp.name)
        (repo / "ops/wayback").mkdir(parents=True)
        src = "https://res.starwarsccg.org/legacyblocks/VirtualBlock7_1.pdf"
        (repo / W.QUEUE).write_text(src + "\n")
        (repo / W.DONE).write_text("{}")
        submitted = []
        W.reset_to_origin = lambda repo: None
        W.commit_and_push = lambda repo, paths, msg, redo: bool(redo())
        W.wiki_snapshot_wayback_paths = lambda: set()
        W.AUTH = "LOW test:test"
        W.GAP_S = 0
        W.MAX_SUBMITS_PER_RUN = 0
        W.spn2_submit = lambda url: submitted.append(url) or {"job_id": "spn2-new"}
        W.spn2_status = lambda job: (_ for _ in ()).throw(
            urllib.error.URLError(ConnectionRefusedError(111, "Connection refused"))
        )
        W.capture_ok = lambda cap: True
        try:
            W.run(repo, minutes=5)
            self.assertEqual(submitted, [src])
            mode = json.loads((repo / ".test-control" / "control.json").read_text())["mode"]
            self.assertNotEqual("open", mode)
            self.assertNotEqual("auth_blocked", mode)
        finally:
            for k, v in saved.items():
                setattr(W, k, v)
            W.time.sleep = sleep
            tmp.cleanup()

    def test_confirm_raises_status_retry_on_connection_refused(self):
        saved = {k: getattr(W, k) for k in ("AUTH", "spn2_status")}
        W.AUTH = "LOW test:test"
        W.spn2_status = lambda job: (_ for _ in ()).throw(
            urllib.error.URLError(ConnectionRefusedError(111, "Connection refused"))
        )
        try:
            with self.assertRaises(W.StatusRetry):
                W.confirm("https://swccg.com/snapshots/pc/x.html", {
                    "status": "pending", "job_id": "spn2-x", "last": "2026-10-25T00:50:00Z", "tries": 1,
                })
        finally:
            for k, v in saved.items():
                setattr(W, k, v)

    def test_run_reconciles_one_stale_pending_without_resubmitting(self):
        saved = {k: getattr(W, k) for k in ("reset_to_origin", "commit_and_push", "spn2_submit", "spn2_status",
                                            "capture_ok", "fetch", "AUTH", "GAP_S",
                                            "wiki_snapshot_wayback_paths")}
        sleep = W.time.sleep
        W.time.sleep = lambda s: None
        tmp = tempfile.TemporaryDirectory()
        repo = Path(tmp.name)
        (repo / "ops/wayback").mkdir(parents=True)
        src = "https://res.starwarsccg.org/legacyblocks/VirtualBlock7_1.pdf"
        stale = "https://example.org/stale"
        (repo / W.QUEUE).write_text(src + "\n")
        (repo / W.DONE).write_text(json.dumps({
            stale: {"capture": "", "status": "pending", "tries": 1,
                    "last": "2026-10-21T00:00:00Z", "job_id": "spn2-stale"},
        }))
        polled = []
        W.reset_to_origin = lambda repo: None
        W.commit_and_push = lambda repo, paths, msg, redo: bool(redo())
        W.wiki_snapshot_wayback_paths = lambda: set()
        W.AUTH = "LOW test:test"
        W.GAP_S = 0
        W.spn2_submit = lambda url: {"job_id": "spn2-new"}
        def status(job):
            polled.append(job)
            if job == "spn2-stale":
                return {"status":"pending"}
            return {"status": "success", "timestamp": "20261020193000", "original_url": src}
        W.spn2_status = status
        W.capture_ok = lambda cap: True
        new_cap = "https://web.archive.org/web/20261020193000/" + src
        W.fetch = fake_get({W.id_url(new_cap): resp(PDF), src: resp(PDF)})
        try:
            W.run(repo, minutes=5)
        finally:
            for k, v in saved.items():
                setattr(W, k, v)
            W.time.sleep = sleep
            tmp.cleanup()
        self.assertEqual(1,polled.count("spn2-stale"))
        self.assertIn("spn2-new", polled)

    def test_run_stops_pending_walk_but_keeps_saving_on_confirm_miss(self):
        from datetime import datetime, timezone

        saved = {k: getattr(W, k) for k in ("reset_to_origin", "commit_and_push", "spn2_submit", "spn2_status",
                                            "capture_ok", "fetch", "AUTH", "GAP_S", "now",
                                            "wiki_snapshot_wayback_paths")}
        sleep = W.time.sleep
        W.time.sleep = lambda s: None
        tmp = tempfile.TemporaryDirectory()
        repo = Path(tmp.name)
        (repo / "ops/wayback").mkdir(parents=True)
        src = "https://res.starwarsccg.org/legacyblocks/VirtualBlock7_1.pdf"
        y1 = "https://example.org/y1"
        y2 = "https://example.org/y2"
        (repo / W.QUEUE).write_text(src + "\n")
        (repo / W.DONE).write_text(json.dumps({
            y1: {"capture": "", "status": "pending", "tries": 1,
                 "last": "2026-10-25T00:50:00Z", "job_id": "spn2-y1"},
            y2: {"capture": "", "status": "pending", "tries": 1,
                 "last": "2026-10-25T00:40:00Z", "job_id": "spn2-y2"},
        }))
        polled = []
        submitted = []
        W.now = lambda: datetime(2026, 10, 25, 1, 0, 0, tzinfo=timezone.utc)
        W.reset_to_origin = lambda repo: None
        W.commit_and_push = lambda repo, paths, msg, redo: bool(redo())
        W.wiki_snapshot_wayback_paths = lambda: set()
        W.AUTH = "LOW test:test"
        W.GAP_S = 0
        def submit(url):
            submitted.append(url)
            return {"job_id": "spn2-new"}
        W.spn2_submit = submit
        def status(job):
            polled.append(job)
            raise urllib.error.URLError(ConnectionRefusedError(111, "Connection refused"))
        W.spn2_status = status
        W.capture_ok = lambda cap: True
        new_cap = "https://web.archive.org/web/20261020193000/" + src
        W.fetch = fake_get({W.id_url(new_cap): resp(PDF), src: resp(PDF)})
        try:
            W.run(repo, minutes=5)
        finally:
            for k, v in saved.items():
                setattr(W, k, v)
            W.time.sleep = sleep
            tmp.cleanup()
        self.assertEqual(polled[0], "spn2-y1")
        self.assertNotIn("spn2-y2", polled)
        self.assertEqual(submitted, [src])


if __name__ == "__main__":
    unittest.main()


class StaleEntries(unittest.TestCase):
    def test_old_pending_is_stale(self):
        e = {"status": "pending", "last": W.iso(W.now() - W.timedelta(days=3)), "job_id": "spn2-x"}
        self.assertTrue(W.stale(e))

    def test_fresh_pending_is_not_stale(self):
        e = {"status": "pending", "last": W.iso(W.now() - W.timedelta(hours=1)), "job_id": "spn2-x"}
        self.assertFalse(W.stale(e))

    def test_failed_transient_retried_after_a_week(self):
        e = {"status": "failed", "last": W.iso(W.now() - W.timedelta(days=8)), "tries": 6,
             "error": "stalled SPN2 pending since 2026-10-21; poked ?copy=2"}
        self.assertTrue(W.stale(e))
        e["last"] = W.iso(W.now() - W.timedelta(days=2))
        self.assertFalse(W.stale(e))

    def test_failed_permanent_is_left_alone(self):
        e = {"status": "failed", "last": W.iso(W.now() - W.timedelta(days=30)), "error": "error:not-found"}
        self.assertFalse(W.stale(e))

    def test_verified_never_stale(self):
        e = {"status": "verified", "last": W.iso(W.now() - W.timedelta(days=90))}
        self.assertFalse(W.stale(e))

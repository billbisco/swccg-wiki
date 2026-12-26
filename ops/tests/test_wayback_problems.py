"""Settle resolved Archive Droid problems; retry transient failures outside queue.txt (#1515). No network."""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import offline_guard  # noqa: F401  hermetic: fixture keys, loopback-only sockets
import io
import contextlib
import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import wayback_problems as P  # noqa: E402
import wayback_worker as W  # noqa: E402

NOW = datetime(2026, 12, 7, 18, 0, tzinfo=timezone.utc)
OLD = "2026-10-20T00:00:00Z"


def run_settle(urls, done, covered=None, root=None):
    changed = {}
    with tempfile.TemporaryDirectory() as d, patch.dict(os.environ, {"SWCCG_SNAPSHOT_ROOT": root or d}):
        with contextlib.redirect_stdout(io.StringIO()):
            n = P.settle(urls, done, changed, worker=W, ia_covered=covered, now_t=NOW)
    return n, changed


class Settle(unittest.TestCase):
    def test_alias_with_verified_target(self):
        gh = "https://stevetotheizz0.github.io/decktech_archives/14907/"
        sk = "https://www.stephenskilton.com/decktech_archives/14907/"
        done = {gh: {"status": "failed", "error": "<urlopen error [Errno 111] Connection refused>", "last": OLD,
                     "tries": 6, "capture": ""}, sk: {"status": "verified"}}
        n, changed = run_settle([], done)
        self.assertEqual(1, n)
        self.assertEqual("settled", done[gh]["status"])
        self.assertEqual(sk, done[gh]["settled"]["by"])
        self.assertEqual("failed", done[gh]["settled"]["was"])
        self.assertEqual("<urlopen error [Errno 111] Connection refused>", done[gh]["error"])  # history kept
        self.assertIn(gh, changed)

    def test_waiting_rows_settle_only_on_a_verified_covering_url(self):
        gh = "https://stevetotheizz0.github.io/decktech_archives/5/"
        sk = "https://www.stephenskilton.com/decktech_archives/5/"
        own = "https://swccg.com/wiki/images/0/00/Has_copy.png"
        other = "https://a.com/x"
        done = {gh: {"status": "pending", "job_id": "spn2-1", "last": OLD}, sk: {"status": "verified"},
                own: {"status": "ok", "capture": "https://web.archive.org/web/1/" + own, "last": OLD},
                other: {"status": "pending", "job_id": "spn2-2", "last": OLD}}
        n, _ = run_settle([], done, covered={"swccg-wiki-images-0/00/Has_copy.png"})
        self.assertEqual(1, n)
        self.assertEqual("pending", done[gh]["settled"]["was"])
        self.assertEqual("ok", done[own]["status"])  # has a capture on its way: verify it, don't settle
        self.assertEqual("pending", done[other]["status"])

    def test_alias_with_unverified_target_stays_open(self):
        gh = "https://stevetotheizz0.github.io/decktech_archives/1/"
        done = {gh: {"status": "failed", "last": OLD},
                "https://www.stephenskilton.com/decktech_archives/1/": {"status": "retry"}}
        self.assertEqual(0, run_settle([], done)[0])

    def test_bf_snapshot_superseded_only_when_file_gone_and_twin_verified(self):
        bf = "https://swccg.com/snapshots/pc/2022-x-ds-bf.html"
        twin = "https://swccg.com/snapshots/pc/2022-x-ds.html"
        done = {bf: {"status": "failed", "error": "stalled SPN2 pending", "last": OLD}, twin: {"status": "verified"}}
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "pc").mkdir()
            (Path(d) / "pc" / "2022-x-ds-bf.html").write_text("x")
            self.assertEqual(0, run_settle([], dict(done), root=d)[0])  # file still there: leave it
        n, _ = run_settle([], done)
        self.assertEqual(1, n)
        self.assertEqual(twin, done[bf]["settled"]["by"])

    def test_own_file_with_verified_item_copy(self):
        url = "https://swccg.com/wiki/images/0/00/Has_copy.png"
        done = {url: {"status": "retry", "last": OLD}}
        self.assertEqual(0, run_settle([], dict(done))[0])
        n, _ = run_settle([], done, covered={"swccg-wiki-images-0/00/Has_copy.png"})
        self.assertEqual(1, n)
        self.assertIn("item copy", done[url]["settled"]["reason"])

    def test_dead_capture_row_is_not_settled_by_item_copy(self):
        # #1530: a demoted row (its cited Wayback capture vanished) needs a fresh capture
        url = "https://swccg.com/snapshots/forum/p1270352.html"
        done = {url: {"status": "retry", "last": OLD, "recapture": True, "tries": 0}}
        n, _ = run_settle([], done, covered={"swccg-com-snapshots/forum/p1270352.html"})
        self.assertEqual(0, n)
        self.assertEqual("retry", done[url]["status"])

    def test_dead_capture_row_settled_on_item_copy_reopens(self):
        url = "https://swccg.com/snapshots/forum/p1083744.html"
        other = "https://swccg.com/snapshots/forum/p1.html"
        hand = "https://swccg.com/snapshots/forum/p2.html"
        item = "verified archive.org item copy (SHA-1 checked) is the archive.org backup (#1375 D2)"
        done = {url: {"status": "settled", "recapture": True, "tries": 0, "last": OLD,
                      "settled": {"reason": item, "was": "retry", "ticket": 1515}},
                other: {"status": "settled", "last": OLD, "settled": {"reason": item, "was": "retry"}},
                hand: {"status": "settled", "recapture": True, "last": OLD,
                       "settled": {"reason": item, "by": "settle-inbox", "was": "retry"}}}
        covered = {"swccg-com-snapshots/forum/p1083744.html", "swccg-com-snapshots/forum/p1.html",
                   "swccg-com-snapshots/forum/p2.html"}
        n, changed = run_settle([], done, covered=covered)
        self.assertEqual(0, n)
        self.assertEqual("retry", done[url]["status"])
        self.assertNotIn("settled", done[url])
        self.assertEqual(1530, done[url]["reopened"]["ticket"])
        self.assertIn(url, changed)
        self.assertEqual("settled", done[other]["status"])
        self.assertEqual("settled", done[hand]["status"])
        self.assertIn(url, P.retry_walk([], done, worker=W, now_t=NOW))

    def test_wayback_capture_and_private_repo(self):
        wb = "https://web.archive.org/web/20071024153847/http://www.swccgpc.com/Resources/VirtualCards1.pdf"
        priv = "https://github.com/billbisco/ai-team-skills/blob/824fa96/shared/x.md"
        pub = "https://github.com/PlayersCommittee/gemp-swccg-public/blob/master/x"
        done = {u: {"status": "failed", "error": "error:not-found", "last": OLD} for u in (wb, priv, pub)}
        n, _ = run_settle([], done)
        self.assertEqual(2, n)
        self.assertEqual("failed", done[pub]["status"])
        self.assertIn("private GitHub repository billbisco/ai-team-skills", done[priv]["settled"]["reason"])

    def test_banned_live_queue_line_with_verified_snapshot(self):
        live = "https://www.starwarsccg.org/2021-regional-championships/"
        other = "https://www.starwarsccg.org/2026-04-san-diego/"
        done = {"https://swccg.com/snapshots/pc/2021-regional-championships.html": {"status": "verified"},
                "https://swccg.com/snapshots/pc/2026-04-san-diego.html": {"status": "unverified"}}
        n, _ = run_settle([live, other], done)
        self.assertEqual(1, n)
        self.assertEqual("settled", done[live]["status"])
        self.assertEqual("new", done[live]["settled"]["was"])
        self.assertNotIn(other, done)

    def test_route_c_mapping(self):
        self.assertEqual("https://swccg.com/snapshots/forum/p1300861.html",
                         P.route_c_snapshot("https://forum.starwarsccg.org/viewtopic.php?p=1300861"))
        self.assertEqual("https://swccg.com/snapshots/forum/t83672-start20.html",
                         P.route_c_snapshot("https://forum.starwarsccg.org/viewtopic.php?start=20&t=83672"))
        self.assertEqual("https://swccg.com/snapshots/forum/t83968.html",
                         P.route_c_snapshot("https://forum.starwarsccg.org/viewtopic.php?t=83968"))
        self.assertIsNone(P.route_c_snapshot("https://example.com/x/"))

    def test_untried_queue_lines_settle_only_when_never_open_work(self):
        wb = "https://web.archive.org/web/20071218114340/http://www.swccgpc.com/cards/v1/ds/x.gif"
        priv = "https://github.com/billbisco/ai-team-skills/blob/abc/x.md"
        img = "https://swccg.com/wiki/images/0/00/Has_copy.png"
        done = {}
        n, _ = run_settle([wb, priv, img], done, covered={"swccg-wiki-images-0/00/Has_copy.png"})
        self.assertEqual(2, n)
        self.assertNotIn(img, done)

    def test_real_failures_stay(self):
        done = {"https://x.com/swccg/status/1": {"status": "failed", "error": "HTTP Error 401", "last": OLD},
                "http://www.angelfire.com/x": {"status": "failed", "error": "Cannot resolve host", "last": OLD}}
        self.assertEqual(0, run_settle([], done)[0])

    def test_worker_never_submits_settled(self):
        self.assertIn("settled", W.__dict__["problems"].SETTLED)


class RetryWalk(unittest.TestCase):
    def test_transient_failures_outside_queue_come_back(self):
        yt = "https://www.youtube.com/channel/UC1"
        refused = "https://www.stephenskilton.com/decktech_archives/2/"
        dead = "https://garbagerollers.com/x"
        queued = "https://a.com/1"
        own = "https://swccg.com/wiki/images/0/00/X.png"
        recent = "https://b.com/1"
        done = {yt: {"status": "failed", "error": "no job_id: This host has been already captured 250 times today",
                     "last": OLD},
                refused: {"status": "retry", "error": "<urlopen error [Errno 111] Connection refused>", "last": OLD},
                dead: {"status": "failed", "error": "error:not-found", "last": OLD},
                queued: {"status": "failed", "error": "Connection refused", "last": OLD},
                own: {"status": "failed", "error": "Connection refused", "last": OLD},
                recent: {"status": "failed", "error": "Connection refused", "last": "2026-12-07T17:00:00Z"},
                "https://forum.starwarsccg.org/viewtopic.php?t=1": {"status": "retry", "last": OLD}}
        self.assertEqual([yt, refused], P.retry_walk([queued], done, worker=W, now_t=NOW))

    def test_outside_retries_walk_before_own_wiki(self):
        yt = "https://www.youtube.com/channel/UC1"
        done = {yt: {"status": "failed", "error": "host has been already captured", "last": OLD}}
        new_own = "https://swccg.com/wiki/Foo"
        new_out = "https://a.com/1"
        self.assertEqual([new_out, yt, new_own], W.order_queue([new_own, new_out, yt], done))


class RecaptureOrder(unittest.TestCase):
    def test_dead_capture_row_walks_with_outside_sources(self):
        snap = "https://swccg.com/snapshots/forum/p1270352.html"
        wiki = "https://swccg.com/wiki/images/0/00/X.png"
        outside = "https://a.example.com/1"
        done = {snap: {"status": "retry", "recapture": True}}
        covered = {"swccg-com-snapshots/forum/p1270352.html"}
        self.assertEqual([snap, outside], W.order_queue([wiki, snap, outside], done, covered)[:2])
        self.assertEqual(wiki, W.order_queue([wiki, snap, outside], done, covered)[-1])
        done[snap].pop("recapture")
        # Without the mark it is an ordinary retry: after the new outside page, before our own files (#1565).
        self.assertEqual([outside, snap, wiki], W.order_queue([wiki, snap, outside], done, covered))

    def test_dead_capture_row_on_a_banned_host_stays_last(self):
        url = "https://forum.starwarsccg.org/viewtopic.php?p=1"
        done = {url: {"status": "retry", "recapture": True}}
        self.assertEqual(url, W.order_queue([url, "https://a.example.com/1"], done)[-1])


class PromotionAndPolicy(unittest.TestCase):
    """#1515: promotion walks outside sources first and leaves item-copy files out;
    the promotion buffer ignores them; older registrations' tickets are read."""

    def test_promotion_order_outside_then_own_and_item_copy_left_out(self):
        from types import SimpleNamespace
        from preservation_owner import OwnerAdapter
        covered_url = "https://swccg.com/wiki/images/0/00/Has_copy.png"
        worker = SimpleNamespace(own_wiki_url=W.own_wiki_url, item_copy_covered=W.item_copy_covered,
                                 ia_covered_keys=lambda: {"swccg-wiki-images-0/00/Has_copy.png"})
        adapter = OwnerAdapter.__new__(OwnerAdapter)
        adapter.worker = worker
        def g(url):
            return {"entry": {"request": {"source": {"url": url}}}, "objects": []}
        ordered = [("a", g("https://swccg.com/wiki/index.php?oldid=1&action=raw")), ("b", g(covered_url)),
                   ("c", g("https://d1htnxwo4o0jhw.cloudfront.net/cert/1/x.jpg")),
                   ("d", g("https://swccg.com/snapshots/pc/x.html"))]
        self.assertEqual(["c", "d", "a"], [k for k, _ in adapter._outside_first(ordered)])
        self.assertEqual(1, adapter.promotion_skipped_item_copy)

    def test_snapshot_with_item_copy_is_still_promoted(self):
        from types import SimpleNamespace
        from preservation_owner import OwnerAdapter
        snap = "https://swccg.com/snapshots/forum/p1.html"
        worker = SimpleNamespace(own_wiki_url=W.own_wiki_url, item_copy_covered=W.item_copy_covered,
                                 ia_covered_keys=lambda: {"swccg-com-snapshots/forum/p1.html"})
        adapter = OwnerAdapter.__new__(OwnerAdapter)
        adapter.worker = worker
        ordered = [("s", {"entry": {"request": {"source": {"url": snap}}}, "objects": []})]
        self.assertEqual(["s"], [k for k, _ in adapter._outside_first(ordered)])
        self.assertEqual(0, adapter.promotion_skipped_item_copy)

    def test_promotion_order_without_worker_helpers_is_unchanged(self):
        from types import SimpleNamespace
        from preservation_owner import OwnerAdapter
        adapter = OwnerAdapter.__new__(OwnerAdapter)
        adapter.worker = SimpleNamespace()
        ordered = [("a", {}), ("b", {})]
        self.assertEqual(ordered, adapter._outside_first(ordered))

    def test_buffer_ignores_item_copy_files(self):
        import wayback_pace as pace
        urls = ["https://swccg.com/wiki/images/0/00/Has_copy.png", "https://a.com/1", "https://b.com/1"]
        skip = W.item_copy_covered({"swccg-wiki-images-0/00/Has_copy.png"})
        self.assertEqual(2, pace.untried_buffer(urls, {"https://b.com/1": {"status": "new"}}, skip=skip))
        self.assertEqual(3, pace.untried_buffer(urls, {}))
        self.assertFalse(W.item_copy_covered(None)(urls[0]))

    def test_request_ticket_reads_older_registrations(self):
        import preservation_policy as policy
        self.assertEqual(1310, policy.request_ticket({"approval_scope": {"ticket": "#1310"}, "owner": "x #412"}))
        self.assertEqual(412, policy.request_ticket({"approval_scope": {"story": 381, "follow_up": 412}}))
        self.assertEqual(381, policy.request_ticket({"approval_scope": {"story": 381}}))
        self.assertEqual(412, policy.request_ticket({"owner": "MemoryCoreChatGPT / swccg-guild/work#412"}))
        self.assertEqual(636, policy.request_ticket({"owner": "MemoryCoreChatGPT / Story636"}))
        self.assertIsNone(policy.request_ticket({"approval_scope": {"publication_ticket": 386}, "owner": "server"}))
        self.assertIsNone(policy.request_ticket({}))


if __name__ == "__main__":
    unittest.main()


class SettleInbox(unittest.TestCase):
    def test_settles_open_rows_and_keeps_a_receipt(self):
        import json as _json
        with tempfile.TemporaryDirectory() as d:
            inbox = Path(d) / P.SETTLE_INBOX
            inbox.mkdir()
            dead = "http://www.angelfire.com/scifi2/x"
            line = "https://forum.starwarsccg.org/viewtopic.php?p=1"
            ok = "https://a.com/ok"
            done = {dead: {"status": "failed", "error": "Cannot resolve host", "last": OLD},
                    ok: {"status": "verified"}}
            (inbox / "b1.json").write_text(_json.dumps({"schema": 1, "ticket": 1518, "updates": {
                dead: {"reason": "site gone; no capture anywhere", "evidence": "CDX empty 2026-12-07"},
                line: {"reason": "not cited on the wiki"}, ok: {"reason": "x"}, "https://zz.com/": {"reason": "y"}}}))
            changed = {}
            with contextlib.redirect_stdout(io.StringIO()):
                n = P.apply_settle_inbox(d, [line], done, changed, now_t=NOW)
            self.assertEqual(2, n)
            self.assertEqual(("settled", 1518, "failed"),
                             (done[dead]["status"], done[dead]["settled"]["ticket"], done[dead]["settled"]["was"]))
            self.assertEqual("new", done[line]["settled"]["was"])
            self.assertEqual("verified", done[ok]["status"])
            self.assertFalse(list(inbox.glob("*.json")))
            rep = _json.loads((Path(d) / P.SETTLE_DONE / "b1.json").read_text())["report"]
            self.assertEqual("left alone (verified)", rep[ok])
            self.assertEqual("not in the ledger or queue", rep["https://zz.com/"])

    def test_rejects_a_file_without_ticket(self):
        import json as _json
        with tempfile.TemporaryDirectory() as d:
            inbox = Path(d) / P.SETTLE_INBOX
            inbox.mkdir()
            (inbox / "b.json").write_text(_json.dumps({"schema": 1, "updates": {"https://a.com/": {"reason": "x"}}}))
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(0, P.apply_settle_inbox(d, [], {"https://a.com/": {"status": "failed"}}, {}))
            self.assertIn("$file", _json.loads((Path(d) / P.SETTLE_DONE / "b.json").read_text())["report"])


class RetryAction(unittest.TestCase):
    def test_retry_resets_bad_capture_rows_only(self):
        import json as _json
        with tempfile.TemporaryDirectory() as d:
            inbox = Path(d) / P.SETTLE_INBOX
            inbox.mkdir()
            bad = "https://www.decktech.net/starwarsccg/deck/1/"
            ok = "https://a.com/ok"
            pend = "https://a.com/p"
            done = {bad: {"status": "unverified", "capture": "https://web.archive.org/web/1/" + bad, "verify_tries": 3,
                          "verify": {"reason": "capture HTTP 404"}, "tries": 1, "last": OLD},
                    ok: {"status": "verified"}, pend: {"status": "pending", "job_id": "x", "last": OLD}}
            (inbox / "r.json").write_text(_json.dumps({"schema": 1, "ticket": 1518, "updates": {
                bad: {"action": "retry", "reason": "alive; bad capture"}, ok: {"action": "retry", "reason": "x"},
                pend: {"action": "retry", "reason": "x"}}}))
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(1, P.apply_settle_inbox(d, [], done, {}, now_t=NOW))
            self.assertEqual(("retry", 0, ""), (done[bad]["status"], done[bad]["tries"], done[bad]["capture"]))
            self.assertNotIn("verify", done[bad])
            self.assertEqual("https://web.archive.org/web/1/" + bad, done[bad]["reset"]["old_capture"])
            self.assertEqual("pending", done[pend]["status"])
            self.assertIn(bad, P.retry_walk([], done, worker=W, now_t=datetime(2026, 12, 8, tzinfo=timezone.utc)))


class Reopen(unittest.TestCase):
    def test_hand_settled_row_reopens_for_retry_but_auto_settled_does_not(self):
        import json as _json
        with tempfile.TemporaryDirectory() as d:
            inbox = Path(d) / P.SETTLE_INBOX
            inbox.mkdir()
            hand = "https://www.decktech.net/starwarsccg/deck/2/"
            auto = "https://stevetotheizz0.github.io/decktech_archives/2/"
            done = {hand: {"status": "settled", "capture": "https://web.archive.org/web/1/" + hand, "last": OLD,
                           "settled": {"by": "settle-inbox", "was": "unverified", "reason": "x"}},
                    auto: {"status": "settled", "last": OLD, "settled": {"was": "pending", "reason": "alias"}}}
            (inbox / "r.json").write_text(_json.dumps({"schema": 1, "ticket": 1518, "updates": {
                hand: {"action": "retry", "reason": "reopen"}, auto: {"action": "retry", "reason": "reopen"}}}))
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(1, P.apply_settle_inbox(d, [], done, {}, now_t=NOW))
            self.assertEqual("retry", done[hand]["status"])
            self.assertNotIn("settled", done[hand])
            self.assertEqual("unverified", done[hand]["reset"]["was"])
            self.assertEqual("settled", done[auto]["status"])


class PolicyWindow(unittest.TestCase):
    def test_window_skips_item_copy_files_so_outside_sources_fit(self):
        import preservation_policy as policy
        from unittest.mock import patch
        approved = {"a" * 64: {"job_id": "payload:" + "1" * 64, "source": {"url": "https://swccg.com/wiki/images/0/00/A.png"}},
                    "b" * 64: {"job_id": "payload:" + "2" * 64, "source": {"url": "https://swccg.com/snapshots/x/1.html"}}}
        with patch.object(policy, "_latest", return_value={"source": {}}), \
                patch.object(policy, "decide", return_value=("approve", 1518)), \
                patch.object(policy, "load_event", return_value=None):
            skip = lambda url: "/wiki/images/" in url
            self.assertEqual({"b" * 64}, policy.window(Path("/nonexistent"), approved, set(), cap=1, skip=skip))
            self.assertEqual({"a" * 64}, policy.window(Path("/nonexistent"), approved, set(), cap=1))

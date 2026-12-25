"""Archive Droid stall of 15-24 Dec 2026 (swccg-guild/work#1359): one URL
(x.com/Khalman) opened the provider-wide circuit on nearly every healthy run.
Run: python3 ops/tests/run_offline.py"""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import offline_guard  # noqa: F401  hermetic: fixture keys, loopback-only sockets
import copy
import json
import os
import sys
import tempfile
import time
import unittest
import urllib.error
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "ops"), str(ROOT / "tests")]
import wayback_worker as W  # noqa: E402
import wayback_health_alert as A  # noqa: E402
import wayback_link as L  # noqa: E402
import preservation_policy as policy  # noqa: E402
from wayback_control import Control, Paused  # noqa: E402

KHALMAN = "https://x.com/Khalman"


class Clock:
    def __init__(self, t=1_800_000_000.0):
        self.t = t

    def __call__(self):
        return self.t


class Loop(unittest.TestCase):
    """run() end to end with archive.org and git stubbed out (as RunLoop)."""

    def setUp(self):
        self.saved = {k: getattr(W, k) for k in ("reset_to_origin", "commit_and_push", "spn2_submit", "spn2_status",
                                                  "capture_ok", "fetch", "AUTH", "GAP_S", "MAX_SUBMITS_PER_RUN",
                                                  "wiki_snapshot_wayback_paths", "control_directory")}
        W.wiki_snapshot_wayback_paths = lambda: set()
        self.sleep = W.time.sleep
        W.time.sleep = lambda s: None
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        self.cdir = self.repo / ".test-control"
        W.control_directory = lambda repo: self.cdir
        (self.repo / "ops/wayback").mkdir(parents=True)
        W.reset_to_origin = lambda repo: None
        W.commit_and_push = lambda repo, paths, msg, redo: bool(redo())
        W.AUTH = "LOW test:test"
        W.GAP_S = 0
        W.MAX_SUBMITS_PER_RUN = 0
        W.capture_ok = lambda cap: True
        W.spn2_status = lambda job: {"status": "error", "message": "fixture"}
        spacing = patch.object(W.Control, "may_submit",
                               lambda control, url: control.state["mode"] in {"healthy", "half_open"})
        spacing.start()
        self.addCleanup(spacing.stop)
        lookup = patch.object(W.recovery, "lookup", return_value=None)  # no availability API in tests
        lookup.start()
        self.addCleanup(lookup.stop)

    def tearDown(self):
        for k, v in self.saved.items():
            setattr(W, k, v)
        W.time.sleep = self.sleep
        self.tmp.cleanup()

    def queue(self, urls, done=None, allowance=4):
        import wayback_pace as pace
        (self.repo / W.QUEUE).write_text("".join(u + "\n" for u in urls))
        (self.repo / W.DONE).write_text(json.dumps(done or {}))
        self.cdir.mkdir(parents=True, exist_ok=True)
        (self.cdir / "pace-state.json").write_text(json.dumps({"schema_version": pace.SCHEMA_VERSION,
                                                               "allowance": allowance, "gap_s": 15.0}))

    def state(self):
        return json.loads((self.cdir / "control.json").read_text())

    def done(self):
        return json.loads((self.repo / W.DONE).read_text())

    def run_quiet(self):
        with patch.dict(os.environ, {"WAYBACK_PACE_MIN": "1"}), patch("builtins.print"):
            W.run(self.repo, minutes=5)


class PerUrlLimit(Loop):
    """#1359 B."""

    def limit_for(self, bad, payload=None):
        calls = []
        def submit(url):
            calls.append(url)
            if url == bad:
                j = payload or {"status": "error", "message": "You have reached the limit for this URL."}
                raise W.Throttled(W.reliability.classify(j) + W.limit_code(j), event=W.reliability.classify(j))
            return {"job_id": "spn2-" + url[-1]}
        W.spn2_submit = submit
        return calls

    def test_unknown_limit_with_free_capacity_holds_only_that_url(self):
        urls = [KHALMAN] + [f"https://res.starwarsccg.org/r{i}" for i in range(3)]
        self.queue(urls)
        calls = self.limit_for(KHALMAN)
        self.run_quiet()
        self.assertEqual(urls, calls)  # the other URLs still went
        s = self.state()
        self.assertEqual("healthy", s["mode"])
        self.assertEqual(0, s["failure_count"])
        self.assertFalse(s.get("circuit_openings"))
        row = self.done()[KHALMAN]
        self.assertEqual((1, "retry"), (row["tries"], row["status"]))
        self.assertIn("archive.org pushback (unknown_limit)", row["error"])
        with Control(self.cdir, W.AUTH) as c:
            self.assertFalse(c.source_allowed(KHALMAN))
            self.assertTrue(c.source_allowed(urls[1]))

    def test_second_unknown_limit_in_one_run_is_provider_wide(self):
        a, b = "https://one.example/a", "https://two.example/b"
        self.queue([a, b])
        def submit(url):
            raise W.Throttled("unknown_limit", event="unknown_limit")
        W.spn2_submit = submit
        self.run_quiet()
        s = self.state()
        self.assertEqual("open", s["mode"])
        self.assertEqual(b, s["circuit_openings"][-1]["url"])
        self.assertEqual("retry", self.done()[b]["status"])  # the attempt is still recorded

    def test_repeat_offender_5xx_backs_off_instead_of_reopening(self):
        other = "https://res.starwarsccg.org/ok"
        self.queue([KHALMAN, other])
        def submit(url):
            if url == KHALMAN:
                raise W.Throttled("HTTP 503", 503)
            return {"job_id": "spn2-ok"}
        W.spn2_submit = submit
        self.run_quiet()
        self.assertEqual("open", self.state()["mode"])  # first time: provider-wide
        # Cooldown over, circuit healthy again, the URL due again.
        s = self.state()
        s.update(mode="healthy", next_attempt=0, failure_count=0, next_submission_at=0)
        (self.cdir / "control.json").write_text(json.dumps(s))
        done = self.done()
        done[KHALMAN]["last"] = "2026-01-01T00:00:00Z"
        (self.repo / W.DONE).write_text(json.dumps(done))
        s["source_limits"] = {}
        (self.cdir / "control.json").write_text(json.dumps(s))
        self.run_quiet()
        s = self.state()
        self.assertEqual("healthy", s["mode"])
        self.assertEqual(1, len(s["circuit_openings"]))
        with Control(self.cdir, W.AUTH) as c:
            self.assertEqual(2, c.url_pushbacks(KHALMAN))
            self.assertFalse(c.source_allowed(KHALMAN))
            key = c._url_key(KHALMAN)
            self.assertGreaterEqual(c.state["source_limits"][key] - time.time(), 2 * 86400 - 60)

    def test_http_429_stays_provider_wide(self):
        self.queue([KHALMAN])
        def submit(url):
            raise W.Throttled("HTTP 429", 429)
        W.spn2_submit = submit
        self.run_quiet()
        self.assertEqual("open", self.state()["mode"])

    def http_submit(self, answers):
        """The real spn2_submit over a stubbed urlopen: answers(url) is a job dict or an HTTP status."""
        import io
        import urllib.parse
        W.spn2_submit = self.saved["spn2_submit"]
        calls = []
        def urlopen(req, timeout=None):
            if req.get_method() != "POST" or not req.full_url.endswith("/save"):
                raise AssertionError("only the submit is expected: " + req.full_url)
            url = urllib.parse.parse_qs(req.data.decode())["url"][0]
            calls.append(url)
            answer = answers(url)
            if isinstance(answer, int):
                raise urllib.error.HTTPError(req.full_url, answer, "fixture", {}, io.BytesIO(b""))
            response = io.BytesIO(json.dumps(answer).encode())
            response.status, response.headers = 200, {}
            return response
        for p in (patch.object(W.urllib.request, "urlopen", urlopen),
                  patch.object(W, "ensure_capacity", lambda control: None)):
            p.start()
            self.addCleanup(p.stop)
        return calls

    def reopen(self, url):
        """Cooldown over, circuit healthy, and the URL due again."""
        s = self.state()
        s.update(mode="healthy", next_attempt=0, failure_count=0, next_submission_at=0)
        (self.cdir / "control.json").write_text(json.dumps(s))
        done = self.done()
        done[url]["last"] = "2026-01-01T00:00:00Z"
        (self.repo / W.DONE).write_text(json.dumps(done))

    def test_real_http_503_on_submit_is_recorded_and_opens_the_circuit_once(self):
        # 24 Dec 2026: archive_response() raised Paused inside _json, so the row was
        # never written and the same URL opened the circuit again on the next run.
        bad, other = "https://youtu.be/fAovLhw4U5g", "https://res.starwarsccg.org/ok"
        self.queue([bad, other])
        calls = self.http_submit(lambda url: 503 if url == bad else {"job_id": "spn2-ok"})
        self.run_quiet()
        s = self.state()
        self.assertEqual(("open", 1, [bad]), (s["mode"], s["failure_count"], calls))
        self.assertEqual(503, s["http_status"])
        row = self.done()[bad]
        self.assertEqual(("retry", 1), (row["status"], row["tries"]))
        self.reopen(bad)
        self.run_quiet()
        s = self.state()
        self.assertEqual([bad, other, bad], calls)
        self.assertEqual("healthy", s["mode"])
        self.assertEqual(1, len(s["circuit_openings"]))
        with Control(self.cdir, W.AUTH) as c:
            self.assertFalse(c.source_allowed(bad))

    def test_real_http_429_on_submit_stays_provider_wide_every_time(self):
        self.queue([KHALMAN])
        self.http_submit(lambda url: 429)
        self.run_quiet()
        s = self.state()
        s.update(mode="healthy", next_attempt=0, failure_count=0, next_submission_at=0)
        (self.cdir / "control.json").write_text(json.dumps(s))
        self.run_quiet()
        s = self.state()
        self.assertEqual("open", s["mode"])
        self.assertEqual(2, len(s["circuit_openings"]))

    def test_5xx_on_a_status_read_still_opens_the_circuit_directly(self):
        control = SimpleNamespace(provider_failed=MagicMock(side_effect=Paused("x")))
        req = W.urllib.request.Request("https://web.archive.org/save/status/user")
        def urlopen(req, timeout=None):
            raise urllib.error.HTTPError(req.full_url, 503, "fixture", {}, None)
        with patch.object(W, "ACTIVE_CONTROL", control), patch.object(W.urllib.request, "urlopen", urlopen):
            with self.assertRaises(Paused):
                W._json(req)
        control.provider_failed.assert_called_once()

    def test_khalman_stale_failed_row_is_no_longer_stale_after_the_attempt(self):
        old = {"capture": "", "error": "HTTP Error 401: UNAUTHORIZED", "last": "2026-11-13T22:49:51Z",
               "status": "failed", "tries": 6}
        self.assertTrue(W.stale(old))
        self.queue(["https://res.starwarsccg.org/r0"], done={KHALMAN: old})
        self.limit_for(KHALMAN)
        self.run_quiet()
        row = self.done()[KHALMAN]
        self.assertFalse(W.stale(row))
        self.assertEqual(1, row["tries"])  # stale reset to 0, then this attempt
        self.assertNotEqual(old["last"], row["last"])

    def test_limit_code_is_sanitized(self):
        self.assertEqual(" [error:some-new-limit]", W.limit_code({"status_ext": "error:some-new-limit"}))
        self.assertEqual("", W.limit_code({"status_ext": "https://x.com/Khalman has a limit"}))
        self.assertEqual("", W.limit_code({"message": "limit"}))


class PaceAfterPerUrlLimit(Loop):
    """#1359: one per-URL limit a run kept the pace at its floor for 9 days."""

    def test_per_url_limit_neither_uses_the_allowance_nor_blocks_a_raise(self):
        urls = [KHALMAN] + [f"https://res.starwarsccg.org/r{i}" for i in range(4)]
        self.queue(urls, allowance=4)
        def submit(url):
            if url == KHALMAN:
                raise W.ScopedLimit("url_daily_limit")
            return {"job_id": "spn2-" + url[-1]}
        W.spn2_submit = submit
        self.run_quiet()
        pace = json.loads((self.cdir / "pace-state.json").read_text())
        self.assertEqual(4, pace["last_run"]["accepted"])
        self.assertGreater(pace["allowance"], 4)

    def test_decide_still_holds_when_the_allowance_was_not_used(self):
        import wayback_pace as P
        new, reason, _ = P.decide(4, submits=4, signals=[], refusals=0, outcome="completed", scoped=1, accepted=3)
        self.assertEqual(4, new)
        self.assertIn("neutral", reason)
        new, _, _ = P.decide(4, submits=5, signals=[], refusals=0, outcome="completed", scoped=1, accepted=4)
        self.assertGreater(new, 4)
        new, _, _ = P.decide(4, submits=4, signals=[{"kind": "capacity", "reason": "account_sessions"}],
                             refusals=0, outcome="completed", scoped=1, accepted=4)
        self.assertEqual(4, new)  # capacity holds are unchanged


class Canary(unittest.TestCase):
    """#1359 C."""

    def test_rank_prefers_pages_and_snapshots_over_raw_files(self):
        urls = ["https://swccg.com/wiki/images/a/ab/X.jpg",
                "https://raw.githubusercontent.com/billbisco/swccg-wiki/main/x.txt",
                "https://www.decktech.net/x",
                "https://swccg.com/snapshots/pc/x.html",
                "https://swccg.com/wiki/File:X.jpg"]
        ordered = sorted(urls, key=W.canary_rank)
        self.assertEqual({"https://swccg.com/snapshots/pc/x.html", "https://swccg.com/wiki/File:X.jpg"}, set(ordered[:2]))
        self.assertEqual("https://www.decktech.net/x", ordered[2])
        self.assertEqual(2, W.canary_rank(urls[0]))

    def control(self, tmp, clock):
        c = Control(Path(tmp), "LOW a:b", clock=clock)
        c.__enter__()
        self.addCleanup(c.__exit__, None, None, None)
        return c

    def test_inconclusive_canary_tries_another_soon_then_backs_off(self):
        clock = Clock()
        with tempfile.TemporaryDirectory() as tmp:
            c = self.control(tmp, clock)
            waits = []
            for i in range(5):
                url = f"https://swccg.com/wiki/images/{i}.jpg"
                c.state.update(mode="half_open", probe_url=url, probe_accepted=True, next_attempt=0)
                c.reconcile({url: {"status": "retry", "capture": ""}}, set())
                waits.append(c.state["next_attempt"] - clock.t)
                self.assertIsNone(c.state["probe_url"])
            self.assertEqual([Control.INCONCLUSIVE_PAUSE] * 3 + [Control.MIN_PAUSE] * 2, waits)
            # A verified canary closes the circuit and resets the count.
            c.state.update(mode="half_open", probe_url="https://swccg.com/wiki/File:A.jpg", probe_accepted=True)
            c.reconcile({"https://swccg.com/wiki/File:A.jpg": {"status": "verified", "capture": "https://web.archive.org/web/1/x"}}, set())
            self.assertEqual(("healthy", 0), (c.state["mode"], c.state["inconclusive_canaries"]))

    def test_failed_canary_keeps_the_full_pause(self):
        clock = Clock()
        with tempfile.TemporaryDirectory() as tmp:
            c = self.control(tmp, clock)
            c.state.update(mode="half_open", probe_url="https://a.example/x", probe_accepted=True, next_attempt=0)
            c.reconcile({"https://a.example/x": {"status": "failed"}}, set())
            self.assertEqual(Control.MIN_PAUSE, c.state["next_attempt"] - clock.t)

    def test_url_backoff_doubles_and_is_capped(self):
        with tempfile.TemporaryDirectory() as tmp:
            c = self.control(tmp, Clock())
            self.assertEqual([86400, 172800, 345600, 604800, 604800], [c.url_backoff(n) for n in range(5)])


class Priority(unittest.TestCase):
    """#1359 D: policy priority lane."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.registry = Path(tmp.name) / "registry"
        from test_preservation_registration import fixture
        from preservation_registry import register
        self.fixture, self.register = fixture, register

    def add(self, title, ticket):
        request = self.fixture(title=title, ready=True)
        request["approval_scope"]["ticket"] = ticket
        return self.register(self.registry, request)["object_id"], request

    def approve_all(self, ages):
        new, _ = policy.scan(self.registry, set(), {})
        now = time.time()
        for rec in new:
            days = ages.get(rec["ticket"], 0)
            rec["at"] = datetime.fromtimestamp(now - days * 86400, timezone.utc).isoformat(timespec="seconds")
        policy._append(self.registry / policy.LOG_NAME, new)
        return policy.load_log(self.registry), now

    def test_launch_critical_first_then_starved_then_nothing_fresh(self):
        fresh, _ = self.add("File:fresh.png", 382)
        old, _ = self.add("File:old.png", 597)
        urgent, _ = self.add("File:urgent.png", 410)
        approved, now = self.approve_all({382: 1, 597: 20, 410: 0})
        lane = policy.priority(self.registry, approved, set(), cap=10, tickets={410}, now=now,
                               older_than_s=7 * 86400)
        self.assertEqual([urgent, old], lane)

    def test_objects_with_an_owner_job_stay_in_the_ordinary_window(self):
        oid, request = self.add("File:queued.png", 410)
        approved, now = self.approve_all({})
        from preservation_owner_receipts import store_event
        from preservation_contracts import registration_job_id
        from preservation_registry import SERVER_OWNER
        store_event(self.registry, {"schema_version": 1, "job_id": registration_job_id(request["source"]),
                                    "source_sha256": request["source"]["sha256"],
                                    "source_bytes": request["source"]["bytes"], "approved_object_ids": [oid],
                                    "state": "queued", "reason": "fixture", "owner": SERVER_OWNER})
        self.assertEqual([], policy.priority(self.registry, approved, set(), cap=10, tickets={410},
                                             now=now, older_than_s=0))

    def add_payload(self, name, ticket):
        """Like add(), but with its own payload, so each object has its own owner job."""
        import hashlib
        request = self.fixture(title=f"File:{name}.png", ready=True)
        payload = name.encode()
        sha, size = hashlib.sha256(payload).hexdigest(), len(payload)
        receipt = request["backup_receipt"]
        for subject in (request["subject"], receipt["subject"]):
            subject.update(content_sha256=sha, bytes=size)
        request["source"].update(sha256=sha, bytes=size)
        receipt["storage"]["path"] = "preservation/objects/" + sha + ".bin"
        receipt["verification"].update(restored_sha256=sha, restored_bytes=size)
        request["approval_scope"]["ticket"] = ticket
        return self.register(self.registry, request)["object_id"], request

    def attention(self, request, oid, hours_ago):
        from preservation_owner_receipts import store_event
        from preservation_contracts import registration_job_id
        from preservation_registry import SERVER_OWNER
        source = request["source"]
        store_event(self.registry, {"schema_version": 1, "job_id": registration_job_id(source),
                                    "source_sha256": source["sha256"], "source_bytes": source["bytes"],
                                    "approved_object_ids": [oid], "state": "needs_attention",
                                    "reason": "HTTPError: HTTP Error 404: Not Found", "owner": SERVER_OWNER})
        at = time.time() - hours_ago * 3600
        os.utime(self.registry / "owner-jobs" / (source["sha256"] + ".json"), (at, at))

    def test_failed_launch_critical_object_is_retried_daily_one_per_run(self):
        rows = {}
        for name, ticket, hours in (("a", 410, 30), ("b", 410, 50), ("recent", 410, 2), ("other", 382, 50)):
            oid, request = self.add_payload(name, ticket)
            rows[name] = oid
            self.attention(request, oid, hours)
        fresh, _ = self.add_payload("fresh", 410)
        approved, now = self.approve_all({})
        def lane():
            return policy.priority(self.registry, approved, set(), cap=10, tickets={410},
                                   now=now, older_than_s=7 * 86400)
        self.assertEqual([rows["b"], fresh], lane())  # least recently attempted leads; never a recent failure
        sha = approved[rows["b"]]["job_id"].split(":", 1)[1]
        os.utime(self.registry / "owner-jobs" / (sha + ".json"))  # attempted again just now
        self.assertEqual([rows["a"], fresh], lane())

    def test_apply_reserves_room_for_the_lane_inside_the_budget(self):
        ids = [self.add(f"File:a{i}.png", 382)[0] for i in range(4)]
        urgent, _ = self.add("File:launch.png", 1565)
        self.approve_all({})
        (self.registry / policy.PRIORITY_NAME).write_text(json.dumps({"schema_version": 1, "tickets": [1565]}))
        with patch.object(policy, "MAX_ALLOWED", 3):
            result = policy.apply(self.registry, set(), seconds_left=0)
        self.assertEqual([urgent], result["priority"])
        self.assertIn(urgent, result["window"])
        self.assertEqual(3, len(result["window"]))  # never past the adapter budget
        self.assertEqual([1565], result["priority_tickets"])

    def test_bad_priority_file_means_no_tickets(self):
        self.registry.mkdir(parents=True, exist_ok=True)
        (self.registry / policy.PRIORITY_NAME).write_text("{not json")
        self.assertEqual(set(), policy.priority_tickets(self.registry))


class LinkerBudget(unittest.TestCase):
    """#1359 E."""

    def test_plan_reads_the_denylist_once(self):
        verified = {f"k{i}": {"item": "swccg-wiki-images-0", "name": f"0{i % 10}/F{i}.jpg", "sha1": "ab" * 20}
                    for i in range(300)}
        with patch.object(L.IA, "load_denylist", return_value=(set(), {"F3.jpg"})) as deny:
            jobs = L.plan_ia_jobs(verified)
        self.assertEqual(1, deny.call_count)
        self.assertNotIn("File:F3.jpg", {j["title"] for j in jobs})
        self.assertEqual(299, len(jobs))


class HealthAlarm(unittest.TestCase):
    """#1359 G."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.sent = []

    def send(self, subject, body):
        self.sent.append(subject)
        return True

    def test_cooldown_share_and_repeat_url_raise_once_then_clear(self):
        now = 1_800_000_000.0
        done = {f"u{i}": {"status": "verified", "last": datetime.fromtimestamp(now - 60, timezone.utc).isoformat()}
                for i in range(50)}
        openings = {"circuit_openings": [{"at": now - 600 * i, "url": KHALMAN, "event": "unknown_limit"} for i in range(4)]}
        for i in range(12):
            A.check(self.dir, done, openings, outcome="paused", now=now - 1200 + 100 * i, send=self.send)
        self.assertEqual(["Archive Droid: cooldown share", "Archive Droid: repeat url"], sorted(set(self.sent)))
        self.assertEqual(2, len(self.sent))  # once each, not every run
        for i in range(40):
            A.check(self.dir, done, {}, outcome="completed", now=now + 100 * (i + 1), send=self.send)
        self.assertIn("Archive Droid: repeat url cleared", self.sent)
        self.assertIn("Archive Droid: cooldown share cleared", self.sent)

    def test_cooldown_share_is_time_not_run_count(self):
        now = 1_800_000_000.0
        def active(cycle):
            data, t, runs = {"runs": []}, now - 6 * 3600, []
            while t < now:
                for minutes, outcome in cycle:
                    t += minutes * 60
                    if t <= now:
                        runs.append({"at": t, "outcome": outcome})
            data["runs"] = runs
            return "cooldown_share" in A.evaluate(data, {}, {}, now=now, work_waiting=False)
        pause = [(1.2, "paused")] * 13
        # 24 Dec evening: 4 working runs of 12 min, then a 15 min cooldown: 76% of runs, 25% of time.
        self.assertFalse(active([(12, "completed")] * 4 + pause))
        # 15-24 Dec: a 5 min canary run, then the next run reopened the circuit.
        self.assertTrue(active([(5, "completed"), (2, "paused")] + pause))

    def test_verified_low_only_while_work_waits(self):
        now = 1_800_000_000.0
        out = A.check(self.dir, {}, {}, outcome="completed", now=now, send=self.send, work_waiting=False)
        self.assertEqual([], out["active"])
        out = A.check(self.dir, {}, {}, outcome="completed", now=now + 1, send=self.send, work_waiting=True)
        self.assertEqual(["verified_low"], out["active"])

    def test_promotion_stuck(self):
        now = 1_800_000_000.0
        A.check(self.dir, {}, {}, outcome="completed", now=now, send=self.send, work_waiting=False,
                promotion={"promoted": 0, "priority_waiting": 3})
        out = A.check(self.dir, {}, {}, outcome="completed", now=now + 25 * 3600, send=self.send,
                      work_waiting=False, promotion={"promoted": 0, "priority_waiting": 3})
        self.assertEqual(["promotion_stuck"], out["active"])

    def test_never_raises(self):
        out = A.check(self.dir / "missing" / "deeper", {}, {}, outcome="completed", send=self.send)
        self.assertIn("error", out)

    def test_worker_run_never_calls_the_real_notifier_in_tests(self):
        self.assertTrue(os.environ["WAYBACK_ALERT_NOTIFY"].startswith("/nonexistent"))
        self.assertFalse(A.notify("x", "y"))


if __name__ == "__main__":
    unittest.main()

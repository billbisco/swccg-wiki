import contextlib
import io
import json
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import ia_item_backup as B


class Fixture(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(); self.addCleanup(self.t.cleanup)
        self.root = Path(self.t.name) / "files"; (self.root / "a").mkdir(parents=True)
        for i in range(30):
            (self.root / "a" / f"f{i}.txt").write_text(str(i))
        (self.root / "thumb").mkdir(); (self.root / "thumb" / "skip.png").write_text("x")
        self.state = Path(self.t.name) / "state"
        self.p = [patch.object(B, "STATE", self.state), patch.object(B, "held_items", return_value=set()),
                  patch.object(B, "items_for", return_value={"it": (self.root, "T", "D")}),
                  patch.object(B, "keys", return_value="LOW a:b"),
                  patch.object(B, "item_owner_ok", return_value=True),
                  patch.object(B, "over_limit", return_value=False),
                  patch.object(B, "GAP_S", 0), patch.object(B, "DELETE_RETRY_S", 0),
                  patch.object(B, "DENYLIST", Path(self.t.name) / "deny.tsv")]
        (Path(self.t.name) / "deny.tsv").write_text("# removal list\n")
        for x in self.p: x.start(); self.addCleanup(x.stop)

    group = "snapshots"

    def run_main(self, *args):
        with patch.object(sys, "argv", ["x", "--group", self.group, *args]):
            B.main()
        return json.loads((self.state / "ledger.json").read_text())


class BackupTests(Fixture):
    def test_parallel_upload_all_once_and_skip_thumbs(self):
        calls, first = [], []
        lock = threading.Lock()
        def put(auth, item, name, path, md5, meta, f):
            with lock:
                calls.append(name); first.append(f)
        with patch.object(B, "put", side_effect=put):
            led = self.run_main("--workers", "4")
            self.assertEqual(30, len(calls)); self.assertEqual(30, len(set(calls)))
            self.assertEqual(1, sum(first)); self.assertNotIn("thumb/skip.png", calls)
            self.assertEqual(30, len(led))
            calls.clear(); self.run_main()
            self.assertEqual([], calls)  # unchanged files are not sent again

    def test_badcontent_is_recorded_once_and_retried_only_when_the_file_changes(self):
        # #1359: 5 malformed PDFs were sent again on every run (51 times a week).
        calls = []
        lock = threading.Lock()
        def put(auth, item, name, path, md5, meta, f):
            with lock:
                calls.append(name)
            if name == "a/f7.txt":
                raise RuntimeError("HTTP 400: <Error><Code>BadContent</Code><Message>Uploaded content is unacceptable")
        with patch.object(B, "put", side_effect=put):
            led = self.run_main("--workers", "2")
            self.assertNotIn("it/a/f7.txt", led)
            rej = json.loads((self.state / "rejected.json").read_text())
            self.assertEqual(["it/a/f7.txt"], list(rej))
            calls.clear(); self.run_main()
            self.assertEqual([], calls)  # not sent again
            (self.root / "a" / "f7.txt").write_text("fixed upload")
            calls.clear(); self.run_main()
            self.assertEqual(["a/f7.txt"], calls)  # a changed file is tried again

    def test_other_http_errors_are_still_retried(self):
        calls = []
        def put(auth, item, name, path, md5, meta, f):
            calls.append(name)
            if name == "a/f3.txt":
                raise RuntimeError("HTTP 503: SlowDown")
        with patch.object(B, "put", side_effect=put):
            self.run_main("--workers", "1")
            calls.clear(); self.run_main()
        self.assertEqual(["a/f3.txt"], calls)

    def test_stop_halts_run(self):
        n = [0]
        def put(*a):
            n[0] += 1
            if n[0] >= 3: raise B.Stop("429")
        with patch.object(B, "put", side_effect=put):
            led = self.run_main("--workers", "2")
        self.assertLess(len(led), 10)

    def test_verify_marks_matching_sha1(self):
        led = {"it/a/f1.txt": {"item": "it", "name": "a/f1.txt", "sha1": "s1"},
               "it/a/f2.txt": {"item": "it", "name": "a/f2.txt", "sha1": "s2"}}
        class R:
            def __enter__(s): return s
            def __exit__(s, *a): pass
            def read(s): return json.dumps({"result": [{"name": "a/f1.txt", "sha1": "s1"}, {"name": "a/f2.txt", "sha1": "zz"}]}).encode()
        with patch.object(B, "request", return_value=R()), patch.object(B.time, "sleep"):
            st = B.verify(led, ["it"])
        self.assertEqual({"verified": 1, "sha1_differs": 1}, st); self.assertIn("verified", led["it/a/f1.txt"])


class UploadBeforeDeleteTests(Fixture):
    """#1359, 25 Dec 2026: refused deletions kept every new file on our server only."""
    group = "images"

    def setUp(self):
        super().setUp()
        base = Path(self.t.name)
        self.images, self.deny = base / "images", base / "deny.tsv"
        for d in ("a", "b", "archive"):
            (self.images / d / "00").mkdir(parents=True)
        self.items = {"swccg-wiki-images-a": (self.images / "a", "T", "D"), "swccg-wiki-images-b": (self.images / "b", "T", "D"),
                      "swccg-wiki-images-archive": (self.images / "archive", "T", "D")}
        self.log = []
        self.alerts = []
        import wayback_health_alert
        for x in (patch.object(B, "IMAGES", self.images), patch.object(B, "items_for", return_value=self.items),
                  patch.object(B, "put", side_effect=self.put),
                  patch.object(B, "request", side_effect=AssertionError("network")),
                  patch.object(wayback_health_alert, "notify", side_effect=lambda *x: self.alerts.append(x) or True)):
            x.start(); self.addCleanup(x.stop)

    def put(self, auth, item, name, path, md5, meta, first):
        self.log.append(("put", item[-1:] + "/" + name))

    def file(self, item, name, text, mtime=None):
        p = self.items["swccg-wiki-images-" + item][0] / "00" / name
        p.write_text(text)
        if mtime:
            os.utime(p, (mtime, mtime))
        return p

    def ledger(self, **rows):
        """name -> (item, text): copies archive.org already has."""
        led = {}
        for name, (item, text) in rows.items():
            name = name.replace("__", ".")
            it = "swccg-wiki-images-" + item
            led[f"{it}/00/{name}"] = {"item": it, "name": "00/" + name, "size": len(text), "mtime": 5,
                                      "sha1": B.hashlib.sha1(text.encode()).hexdigest(), "put": "x"}
        self.state.mkdir(exist_ok=True)
        (self.state / "ledger.json").write_text(json.dumps(led))

    def deletes(self, answer=None):
        def run(auth, item, name):
            self.log.append(("delete", item[-1:] + "/" + name))
            if answer:
                raise answer
            return True
        return patch.object(B, "delete", side_effect=run)

    def status(self):
        return json.loads((self.state / "status-images.json").read_text())

    def waits(self, **change):
        state = json.loads((self.state / "deletes.json").read_text())
        return state

    def test_refused_deletion_does_not_stop_uploads_and_waits_its_turn(self):
        self.ledger(gone__png=("a", "gone"), kept__png=("b", "kept"))
        self.file("a", "new.png", "new file"); self.file("b", "kept.png", "kept", 5)
        with self.deletes(B.DeleteRefused("HTTP 503: SlowDown")):
            led = self.run_main("--prune-missing")
            self.assertEqual([("put", "a/00/new.png"), ("delete", "a/00/gone.png")], self.log)
            self.assertIn("swccg-wiki-images-a/00/new.png", led)
            self.assertIn("swccg-wiki-images-a/00/gone.png", led)  # still ours to delete later
            self.assertEqual((0, 1), (self.status()["left_new"], self.status()["waiting_missing"]))
            self.log.clear(); self.run_main("--prune-missing")
            self.assertEqual([], self.log)  # inside the waiting period archive.org is not asked again
        with self.deletes(), patch.object(B.time, "time", return_value=B.time.time() + 1900):
            led = self.run_main("--prune-missing")
        self.assertEqual([("delete", "a/00/gone.png")], self.log)
        self.assertNotIn("swccg-wiki-images-a/00/gone.png", led)
        self.assertEqual({}, self.waits()["waits"])

    def test_waiting_period_doubles_up_to_its_limit(self):
        self.ledger(gone__png=("a", "gone"))
        now = B.time.time()
        pauses = []
        with self.deletes(B.DeleteRefused("HTTP 503")):
            for _ in range(6):
                with patch.object(B.time, "time", return_value=now):
                    self.run_main("--prune-missing")
                until = self.waits()["waits"]["missing"]["until"]
                pauses.append(round((until - now) / 60)); now = until + 1
        self.assertEqual([30, 60, 120, 240, 360, 360], pauses)

    def test_removals_come_before_other_deletions(self):
        self.ledger(gone__png=("a", "gone"), secret__png=("b", "secret"))
        self.file("b", "secret.png", "secret", 5)
        self.deny.write_text("\tsecret.png\n")
        with self.deletes():
            self.run_main("--prune-missing")
        self.assertEqual([("delete", "b/00/secret.png"), ("delete", "a/00/gone.png")], self.log)

    def test_file_on_the_removal_list_is_never_uploaded_by_name_hash_or_earlier_version(self):
        self.file("a", "By_name.png", "one"); self.file("a", "other.png", "listed bytes")
        self.file("archive", "20260101000000!By_name.png", "old"); self.file("a", "fine.png", "fine")
        self.deny.write_text(B.hashlib.sha1(b"listed bytes").hexdigest() + "\t\n\tBy name.png\n")
        with self.deletes():
            self.run_main()
        self.assertEqual([("put", "a/00/fine.png")], self.log)

    def test_file_listed_during_the_run_is_not_sent(self):
        for n in range(6):
            self.file("a", f"f{n}.png", f"text {n}", 100 + n)
        def put(auth, item, name, *rest):
            self.put(auth, item, name, *rest)
            self.deny.write_text("\tf4.png\n" + B.hashlib.sha1(b"text 5").hexdigest() + "\t\n")
        with self.deletes(), patch.object(B, "put", side_effect=put):
            self.run_main("--workers", "1")
        sent = [name for _, name in self.log]
        self.assertNotIn("a/00/f4.png", sent); self.assertNotIn("a/00/f5.png", sent); self.assertIn("a/00/f0.png", sent)

    def test_without_a_removal_list_nothing_is_sent_or_deleted(self):
        self.ledger(gone__png=("a", "gone")); self.file("a", "new.png", "new")
        self.deny.unlink()
        with self.deletes(), patch.object(sys, "argv", ["x", "--group", "images", "--prune-missing"]):
            self.assertEqual(1, B.main())
        self.assertEqual([], self.log)

    def test_removal_list_lost_during_the_run_stops_uploads(self):
        for n in range(20):
            self.file("a", f"f{n:02}.png", f"text {n}", 100 + n)
        def put(*args):
            self.put(*args)
            if self.deny.exists(): self.deny.unlink()
        with self.deletes(), patch.object(B, "put", side_effect=put):
            self.run_main("--workers", "1")
        self.assertEqual(1, len(self.log))

    def test_files_without_any_copy_go_first_and_earlier_versions_last(self):
        # every item has a file there already: the first one of an item is sent beside the queue, in no fixed order
        self.ledger(changed__png=("a", "before"), other__png=("b", "b"), another__png=("archive", "c"))
        self.file("a", "changed.png", "after it", 50); self.file("archive", "20260101000000!x.png", "old", 10)
        self.file("b", "new2.png", "new two", 300); self.file("b", "new1.png", "new one", 200)
        with self.deletes():
            self.run_main("--workers", "1")
        self.assertEqual(["b/00/new1.png", "b/00/new2.png", "a/00/changed.png", "e/00/20260101000000!x.png"],
                         [name for _, name in self.log])

    def test_old_name_is_kept_until_the_renamed_file_is_there(self):
        self.ledger(old__png=("a", "same picture"))
        self.file("b", "renamed.png", "same picture")
        with self.deletes():
            with patch.object(B, "put", side_effect=RuntimeError("HTTP 400: no")):
                self.run_main("--prune-missing")
            self.assertEqual([], self.log)
            self.run_main("--prune-missing")
        self.assertEqual([("put", "b/00/renamed.png"), ("delete", "a/00/old.png")], self.log)

    def test_full_queue_of_one_item_still_lets_another_item_upload(self):
        self.file("a", "one.png", "1", 100); self.file("b", "two.png", "22", 200)
        with self.deletes(), patch.object(B, "over_limit", side_effect=lambda auth, item: item.endswith("-a")):
            self.run_main()
        self.assertEqual([("put", "b/00/two.png")], self.log)

    def test_stopped_uploads_leave_only_removals_to_try(self):
        self.ledger(gone__png=("a", "gone"), secret__png=("b", "secret"))
        self.deny.write_text("\tsecret.png\n"); self.file("a", "new.png", "new file")
        with self.deletes(), patch.object(B, "put", side_effect=B.Stop("429")):
            self.run_main("--prune-missing")
        self.assertEqual([("delete", "b/00/secret.png")], self.log)

    def test_unanswered_limit_question_ends_uploads_without_an_error(self):
        self.file("a", "one.png", "1")
        self.file("b", "two.png", "22")
        with self.deletes(), patch.object(B, "over_limit", side_effect=OSError("down")):
            self.run_main()
        self.assertEqual([], self.log); self.assertEqual(2, self.status()["left_new"])

    def test_removal_refused_for_a_day_is_reported_once_a_day(self):
        self.ledger(secret__png=("b", "secret")); self.deny.write_text("\tsecret.png\n")
        now = B.time.time()
        with self.deletes(B.DeleteRefused("HTTP 503")):
            for hours in (0, 20, 25, 30, 50):
                with patch.object(B.time, "time", return_value=now + hours * 3600):
                    self.run_main()
        self.assertEqual(2, len(self.alerts))
        self.assertNotIn("secret", " ".join(self.alerts[0]))

    def test_dry_run_changes_nothing(self):
        self.ledger(gone__png=("a", "gone")); self.file("a", "new.png", "new")
        before = {p.name: p.read_bytes() for p in self.state.iterdir()}
        with self.deletes():
            self.run_main("--dry-run", "--prune-missing")
        self.assertEqual([], self.log); self.assertEqual(before, {p.name: p.read_bytes() for p in self.state.iterdir()})

    # -- a deletion counts only when archive.org no longer lists the file ------------------
    SECRET = "swccg-wiki-images-b/00/secret.png"

    def remove_secret(self):
        """One run in which archive.org takes the deletion of a removed picture."""
        self.ledger(secret__png=("b", "secret")); self.deny.write_text("\tsecret.png\n")
        with self.deletes():
            led = self.run_main("--prune-missing")
        self.assertNotIn(self.SECRET, led)
        self.log.clear()

    def next_run(self, listed, *, idle=False, gone=True, hours=0.1):
        there = {"00/" + name: B.hashlib.sha1(text.encode()).hexdigest() for name, text in listed.items()}
        with self.deletes(), patch.object(B, "item_state", side_effect=lambda item: (there, idle)), \
                patch.object(B, "download_gone", side_effect=lambda *x: gone), \
                patch.object(B.time, "time", return_value=B.time.time() + hours * 3600):
            self.run_main("--prune-missing")
        return self.status()

    def test_accepted_deletion_is_only_waiting(self):
        self.remove_secret()
        status = self.status()
        self.assertEqual((1, 1), (status["asked_denylist"], status["waiting_denylist"]))
        self.assertNotIn("deleted_denylist", status)

    def test_deletion_counts_when_the_file_is_no_longer_listed(self):
        self.remove_secret()
        status = self.next_run({})
        self.assertEqual(1, status["deleted_denylist"]); self.assertNotIn("waiting_denylist", status)
        self.assertEqual({}, json.loads((self.state / "deletions.json").read_text()))
        self.assertEqual([], self.log)

    def test_held_back_deletion_waits_without_a_second_request(self):
        self.remove_secret()
        status = self.next_run({"secret.png": "secret"}, idle=False, hours=5)
        self.assertEqual(1, status["waiting_denylist"]); self.assertGreaterEqual(status["waiting_denylist_hours"], 4.9)
        self.assertEqual([], self.log)

    def test_lost_deletion_is_asked_for_again(self):
        self.remove_secret()
        for idle, hours in ((True, 2), (False, 60)):
            with self.subTest(idle=idle):
                self.log.clear()
                status = self.next_run({"secret.png": "secret"}, idle=idle, hours=hours)
                self.assertEqual([("delete", "b/00/secret.png")], self.log)
                self.assertEqual(1, status["waiting_denylist"])
                self.assertGreaterEqual(status["waiting_denylist_hours"], hours - 0.1)  # counted from the first request

    def test_removed_file_that_still_downloads_is_not_done(self):
        self.remove_secret()
        self.assertEqual(1, self.next_run({}, gone=False)["waiting_denylist"])

    def test_new_picture_under_the_same_name_counts_as_done(self):
        self.remove_secret()
        self.assertEqual(1, self.next_run({"secret.png": "blurred version"})["deleted_denylist"])

    def test_file_that_is_back_on_the_wiki_is_not_deleted_again(self):
        self.ledger(gone__png=("a", "gone"))
        with self.deletes():
            self.run_main("--prune-missing")
        self.file("a", "gone.png", "gone"); self.log.clear()
        self.next_run({"gone.png": "gone"}, idle=True, hours=60)
        self.assertEqual([("put", "a/00/gone.png")], self.log)

    def test_unreachable_item_leaves_the_deletion_open(self):
        self.remove_secret()
        with self.deletes(), patch.object(B, "item_state", side_effect=OSError("down")):
            self.run_main("--prune-missing")
        self.assertEqual(1, self.status()["waiting_denylist"]); self.assertEqual([], self.log)

    def test_unreadable_record_of_open_deletions_is_an_error(self):
        self.remove_secret()
        (self.state / "deletions.json").write_text("{"); self.file("a", "new.png", "new")
        with self.deletes(), self.assertRaises(ValueError):
            self.run_main("--prune-missing")
        self.assertEqual([("put", "a/00/new.png")], self.log)  # after the uploads


    def test_items_held_back_by_archive_org_go_last_in_their_tier(self):
        self.ledger(changed__png=("b", "before"))
        self.file("a", "old.png", "1", 100); self.file("a", "older.png", "22", 50)
        self.file("b", "new.png", "333", 300); self.file("b", "changed.png", "after it", 10)
        with self.deletes(), patch.object(B, "held_items", return_value={"swccg-wiki-images-a"}):
            self.run_main("--workers", "1")
        self.assertEqual(["b/00/new.png", "a/00/older.png", "a/00/old.png", "b/00/changed.png"],
                         [name for _, name in self.log])


class HeldItemsTests(unittest.TestCase):
    def test_failed_or_paused_tasks_mean_held_and_no_answer_does_not(self):
        answers = {"ok": [{"status": "queued"}, {"status": "running"}], "red": [{"status": "error"}],
                   "paused": [{"status": "paused"}], "empty": None}
        def request(_method, url, **_):
            item = url.split("/")[-2]
            if item == "down":
                raise OSError("reset")
            return io.BytesIO(json.dumps({"result": answers[item]} if answers[item] else {}).encode())
        with patch.object(B, "request", side_effect=request), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual({"red", "paused"}, B.held_items({**answers, "down": None}))
        self.assertIn("IA-HELD 2 of 5 items", out.getvalue())


class ItemStateTests(unittest.TestCase):
    def answer(self, value):
        class R(io.BytesIO):
            pass
        return patch.object(B, "request", return_value=R(json.dumps(value).encode()))

    def test_waiting_tasks_mean_not_idle_and_an_empty_answer_is_an_error(self):
        files = [{"name": "00/a.png", "sha1": "AB"}]
        with self.answer({"files": files}):
            self.assertEqual(({"00/a.png": "ab"}, True), B.item_state("it"))
        for tasks in ({"tasks": [{"status": "paused"}]}, {"pending_tasks": True}):
            with self.answer({"files": files, **tasks}):
                self.assertFalse(B.item_state("it")[1])
        with self.answer({}), self.assertRaises(ValueError):
            B.item_state("it")

    def test_download_gone(self):
        for code, gone in ((404, True), (403, True), (503, False)):
            with patch.object(B, "request", side_effect=B.urllib.error.HTTPError("u", code, "x", {}, io.BytesIO())):
                self.assertEqual(gone, B.download_gone("it", "a"))
        with patch.object(B, "request", return_value=io.BytesIO()):
            self.assertFalse(B.download_gone("it", "a"))


class DeleteRequestTests(unittest.TestCase):
    def ask(self, *answers):
        calls = []
        def request(method, url, *a, **k):
            calls.append(method); answer = answers[len(calls) - 1]
            if isinstance(answer, int):
                raise B.urllib.error.HTTPError(url, answer, "x", {}, io.BytesIO(b"<Code>SlowDown</Code>" if answer == 503 else b"no"))
            raise answer
        with patch.object(B, "request", side_effect=request), patch.object(B, "DELETE_RETRY_S", 0):
            try:
                return B.delete("LOW a:b", "it", "x"), len(calls)
            except (B.DeleteRefused, RuntimeError) as error:
                return type(error).__name__, len(calls)

    def test_answers(self):
        self.assertEqual((True, 1), self.ask(404))
        self.assertEqual(("DeleteRefused", 2), self.ask(503, 503))
        self.assertEqual((True, 2), self.ask(503, 404))
        self.assertEqual(("DeleteRefused", 1), self.ask(429))
        self.assertEqual(("DeleteRefused", 2), self.ask(OSError("reset"), OSError("reset")))
        self.assertEqual(("RuntimeError", 1), self.ask(403))

    def test_limit_detail_is_logged_without_the_key(self):
        class R:
            def __enter__(s): return s
            def __exit__(s, *a): pass
            def read(s): return b'{"over_limit":1,"detail":{"accesskey":"KEYKEY","limit_reason":"bucket"}}'
        out = io.StringIO()
        with patch.object(B, "request", return_value=R()), contextlib.redirect_stdout(out):
            self.assertFalse(B.room("LOW KEYKEY:SEC", "it"))
        self.assertIn("bucket", out.getvalue()); self.assertNotIn("KEYKEY", out.getvalue()); self.assertNotIn("SEC", out.getvalue())


if __name__ == "__main__":
    unittest.main()

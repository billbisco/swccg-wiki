"""Batched nightly backup against real Git repositories, offline (work#625)."""
import hashlib
import json
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

import offline_guard  # noqa: F401
sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parents[2] / "tools")]
import gitsync
from backup_batch import BatchProducer, GitReadback, health
from backup_privacy import Withheld
from backup_spool import Spool
from preservation_contracts import validate_backup_receipt
from source_inventory import safe_open
from test_backup_versions import ChunkOnly, revision

STAMP = "2026-12-25T00:00:00Z"


def run_git(repo, *args):
    return subprocess.check_output(["git", *args], cwd=repo, stderr=subprocess.STDOUT, text=True)


class Wiki:
    """A small wiki API: pages {title: [(revid, text or None if hidden)]}, files {title: [bytes]}."""

    def __init__(self, pages=None, files=None):
        self.pages, self.files, self.calls = pages or {}, files or {}, []

    def info(self, title, index, raw):
        name = title.split(":", 1)[1]
        return {"url": "https://wiki.swccg.com/images/" + ("" if not index else "archive/") + f"a/a{index}/" + name,
                "timestamp": f"2026-12-{25 - index:02d}T00:00:00Z", "sha1": hashlib.sha1(raw).hexdigest(),
                "size": len(raw), "mime": "image/png"}

    def fetch(self, url):
        for title, versions in self.files.items():
            for index, raw in enumerate(versions):
                if self.info(title, index, raw)["url"] == url:
                    return ChunkOnly(raw)
        raise AssertionError(url)

    def __call__(self, query):
        self.calls.append(query)
        if query.get("list") == "recentchanges":
            return {"query": {"recentchanges": []}}
        if query.get("meta") == "siteinfo":
            return {"query": {"namespaces": {"0": {"id": 0}}}}
        if query.get("list"):
            return {"query": {query["list"]: []}}
        def page(title, wanted=None):
            rows = []
            for revid, text in self.pages[title]:
                if wanted is None or revid in wanted:
                    rows.append({"revid": revid, "timestamp": STAMP, "texthidden": True, "slots": {"main": {}}}
                                if text is None else revision(revid, text))
            return {"title": title, "pageid": 1, "ns": 0, "lastrevid": self.pages[title][0][0], "revisions": rows}
        if query["prop"].startswith("revisions"):
            if "titles" in query:
                return {"query": {"pages": [page(query["titles"])]}}
            wanted = {int(value) for value in query["revids"].split("|")}
            known = {revid for rows in self.pages.values() for revid, _ in rows}
            found = [page(title, wanted) for title, rows in self.pages.items() if wanted & {r for r, _ in rows}]
            result = {"pages": found}
            if wanted - known:
                result["badrevids"] = {str(value): {"revid": value} for value in wanted - known}
            return {"query": result}
        title = query["titles"]
        if query["prop"] == "imageinfo":
            return {"query": {"pages": [{"title": title, "imageinfo": [
                self.info(title, index, raw) for index, raw in enumerate(self.files[title])]}]}}
        return {"query": {"pages": [{"title": title, "fileusage": [{"title": "Alpha"}, {"title": "Held player"}]}]}}


class BatchTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.origin, self.clone = {}, {}
        for name, prefix in (("swccg-wiki", "pages"), ("swccg-wiki-files", "files")):
            origin, seed, clone = self.root / (name + ".git"), self.root / ("seed-" + name), self.root / name
            run_git(self.root, "init", "-q", "--bare", "--initial-branch=main", str(origin))
            run_git(origin, "config", "uploadpack.allowFilter", "true")
            run_git(origin, "config", "uploadpack.allowAnySHA1InWant", "true")
            run_git(self.root, "init", "-q", "--initial-branch=main", str(seed))
            (seed / prefix).mkdir()
            (seed / prefix / "INDEX.tsv").write_text(f"Zulu\t{prefix}/Zulu.wiki\n" if prefix == "pages" else "Z.png\tZ.png\timage/png\t1\n")
            (seed / prefix / "Zulu.wiki").write_text("zulu")
            run_git(seed, "add", ".")
            run_git(seed, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-qm", "seed")
            run_git(seed, "push", "-q", str(origin), "main")
            # The same kind of clone the server uses: shallow, no contents, index only.
            run_git(self.root, "clone", "-q", "--depth=1", "--filter=blob:none", "--sparse", "file://" + str(origin), str(clone))
            run_git(clone, "sparse-checkout", "set", "--no-cone", f"/{prefix}/INDEX.tsv", "/files/USAGE.tsv")
            self.origin[name], self.clone[name] = origin, clone

    def producer(self, wiki, *, hold=(), sha1s=(), rewritten="", **kwargs):
        self.commits = []
        def commit(repo, paths, message, redo):
            self.commits.append(repo.name)
            return gitsync.commit_and_push(repo, paths, message, redo)
        kwargs.setdefault("commit", commit)
        readback = GitReadback(self.root / "readback",
                               remote=lambda repository: "file://" + str(self.origin[repository.rsplit("/", 1)[-1]]))
        return BatchProducer(wiki, self.clone["swccg-wiki"], self.clone["swccg-wiki-files"], self.root / "work",
                             self.root / "registry", withheld=Withheld(sha1s, hold, rewritten), git_readback=readback,
                             spool=Spool(self.root / "spool", disk_reserve=0, fetch=wiki.fetch), **kwargs)

    def show(self, name, path):
        return subprocess.check_output(["git", "show", "main:" + path], cwd=self.origin[name])

    def tree(self, name):
        return run_git(self.origin[name], "ls-tree", "-r", "--name-only", "main").split("\n")

    def add_edits(self, producer, wiki):
        for title, rows in wiki.pages.items():
            for revid, _ in rows:
                producer.inbox.add({"kind": "revision", "title": title, "revision_id": revid})

    def test_many_edits_share_one_commit_and_each_gets_its_own_receipt(self):
        wiki = Wiki({f"Page {n}": [(100 + n, f"text {n}")] for n in range(60)})
        producer = self.producer(wiki)
        self.add_edits(producer, wiki)
        status = producer.run(seconds=120)
        self.assertEqual((60, [], []), (status["completed_tasks"], status["failed_tasks"], status["problems"]))
        self.assertEqual(0, status["pending_task_count"])
        self.assertEqual(["swccg-wiki"], self.commits)
        self.assertEqual(2, sum("revids" in call for call in wiki.calls))
        receipts = [json.loads(path.read_text()) for path in (self.root / "spool/receipts").glob("*.json")]
        self.assertEqual(60, len(receipts))
        for receipt in receipts:
            self.assertEqual([], validate_backup_receipt(receipt, receipt["subject"]))
            content = self.show("swccg-wiki", receipt["storage"]["path"])
            self.assertEqual(receipt["subject"]["content_sha256"], hashlib.sha256(content).hexdigest())
        self.assertEqual(b"text 7", self.show("swccg-wiki", "pages/Page_7.wiki"))
        index = self.show("swccg-wiki", "pages/INDEX.tsv").decode()
        self.assertIn("Page 7\tpages/Page_7.wiki", index)
        self.assertIn("Zulu\tpages/Zulu.wiki", index)
        self.assertEqual(0, producer.spool.used_bytes())

    def test_two_edits_of_one_page_keep_the_newest_flat_copy_and_both_versions(self):
        wiki = Wiki({"Alpha": [(12, "new"), (11, "old")]})
        producer = self.producer(wiki)
        self.add_edits(producer, wiki)
        status = producer.run(seconds=120)
        self.assertEqual(2, status["completed_tasks"])
        self.assertEqual(b"new", self.show("swccg-wiki", "pages/Alpha.wiki"))
        self.assertEqual(2, sum(path.startswith("preservation/versions/") for path in self.tree("swccg-wiki")))
        self.assertEqual(1, status["source_inventory_required"])

    def test_uploads_with_an_earlier_version_reach_the_files_repository(self):
        wiki = Wiki(files={"File:A.png": [b"new bytes", b"old bytes"], "File:B.png": [b"other"]})
        producer = self.producer(wiki, registrations=1)
        for number, title in enumerate(wiki.files):
            producer.inbox.add({"kind": "file_history", "title": title, "upload_log_id": number, "observed_at": STAMP})
        status = producer.run(seconds=120)
        self.assertEqual([], status["problems"])
        self.assertEqual(0, status["pending_task_count"])
        self.assertEqual(b"new bytes", self.show("swccg-wiki-files", "files/A.png"))
        self.assertEqual(3, sum(path.startswith("preservation/versions/") for path in self.tree("swccg-wiki-files")))
        self.assertIn("A.png\tAlpha", self.show("swccg-wiki-files", "files/USAGE.tsv").decode())
        self.assertEqual(2, status["registrations_waiting"])
        again = self.producer(wiki).run(seconds=60)
        self.assertEqual(0, again["registrations_waiting"])

    def test_one_hidden_revision_does_not_block_its_neighbours(self):
        wiki = Wiki({"Alpha": [(13, "c"), (12, None), (11, "a")]})
        producer = self.producer(wiki)
        producer.inbox.add({"kind": "page_history", "title": "Alpha"})
        status = producer.run(seconds=120)
        self.assertEqual((1, 2, 1, []), (status["completed_tasks"], status["versions_saved"],
                                         status["versions_not_public"], status["problems"]))

    def test_withheld_titles_and_files_never_leave_the_server_or_enter_a_record(self):
        secret, blurred = b"original photograph", b"obscured photograph"
        wiki = Wiki({"Held player": [(20, "private text")], "Talk:Held player": [(21, "about")], "Alpha": [(22, "ok")]},
                    {"File:Held group.png": [b"group"], "File:C.png": [blurred, secret]})
        producer = self.producer(wiki, hold=["Held_player", "File:Held_group.png"], sha1s=[hashlib.sha1(secret).hexdigest()])
        self.add_edits(producer, wiki)
        for number, title in enumerate(wiki.files):
            producer.inbox.add({"kind": "file_history", "title": title, "upload_log_id": number, "observed_at": STAMP})
        status = producer.run(seconds=120)
        self.assertEqual((3, []), (status["tasks_withheld_this_run"], status["problems"]))
        self.assertEqual(3, status["pending_task_count"])
        self.assertEqual(1, status["versions_not_public"])
        for name in self.origin:
            for path in filter(None, self.tree(name)):
                self.assertNotIn("Held", path)
                content = self.show(name, path)
                for word in (b"Held", secret, b"private text", b"group"):
                    self.assertNotIn(word, content, path)
        self.assertNotIn("Held", json.dumps(status))
        for path in (self.root / "work/inbox/issues").glob("*.json"):
            self.assertNotIn("Held", path.read_text())
        self.assertFalse(any("Held" in json.dumps(call) for call in wiki.calls))

    def test_text_a_privacy_rewrite_took_out_is_not_written_back(self):
        original = "caption with a removed name"
        sha = hashlib.sha256(original.encode()).hexdigest()
        path = f"preservation/objects/{sha[:2]}/{sha}.bin"
        seed = self.root / "seed-swccg-wiki"
        (seed / path).parent.mkdir(parents=True)
        (seed / path).write_text("caption with a [removed]")
        run_git(seed, "add", ".")
        run_git(seed, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-qm", "rewritten")
        run_git(seed, "push", "-q", str(self.origin["swccg-wiki"]), "main")
        wiki = Wiki({"Alpha": [(12, original)], "Beta": [(13, "fine")]})
        producer = self.producer(wiki)
        self.add_edits(producer, wiki)
        status = producer.run(seconds=60)
        self.assertEqual((2, 1, 1, []), (status["completed_tasks"], status["versions_saved"],
                                         status["versions_not_public"], status["problems"]))
        self.assertEqual(b"caption with a [removed]", self.show("swccg-wiki", path))
        self.assertNotIn("pages/Alpha.wiki", self.tree("swccg-wiki"))
        self.assertEqual(0, producer.spool.used_bytes())

    def test_replaced_versions_from_before_the_last_rewrite_stay_private(self):
        wiki = Wiki({"Alpha": [(12, "current"), (11, "replaced")]}, {"File:A.png": [b"current", b"replaced"]})
        producer = self.producer(wiki, rewritten="2026-12-26T00:00:00Z")
        producer.inbox.add({"kind": "page_history", "title": "Alpha"})
        producer.inbox.add({"kind": "file_history", "title": "File:A.png"})
        status = producer.run(seconds=60)
        self.assertEqual((2, 2), (status["versions_saved"], status["versions_not_public"]))
        for name in self.origin:
            for path in filter(None, self.tree(name)):
                self.assertNotIn(b"replaced", self.show(name, path))

    def listed_when(self, call):
        """A producer with real list files; a title and a file hash are added at the given moment."""
        deny, hold, when = (self.root / name for name in ("deny", "hold", "when"))
        deny.write_text(""), hold.write_text(""), when.write_text("2026-12-01T00:00:00Z")
        wiki = Wiki({"Late page": [(20, "late text")], "Alpha": [(21, "fine")]}, {"File:Late.png": [b"late picture"]})
        producer = self.producer(wiki)
        producer.withheld = Withheld.load(deny, hold, when)
        self.add_edits(producer, wiki)
        producer.inbox.add({"kind": "file_history", "title": "File:Late.png", "upload_log_id": 1, "observed_at": STAMP})
        original = getattr(producer, call)
        def then(*args):
            hold.write_text("Late page\n")
            deny.write_text(hashlib.sha1(b"late picture").hexdigest() + "\tLate.png\n")
            return original(*args)
        setattr(producer, call, then)
        status = producer.run(seconds=60)
        self.assertEqual(([], 1), (status["problems"], status["versions_saved"]))
        for name in self.origin:
            for path in filter(None, self.tree(name)):
                self.assertNotIn(b"late", self.show(name, path).lower(), path)

    def test_title_listed_after_the_run_began_is_withheld(self):
        self.listed_when("_next_batch")

    def test_title_listed_while_its_batch_was_prepared_is_withheld(self):
        self.listed_when("_commit")

    def test_page_moved_to_a_withheld_title_is_stopped_after_the_query(self):
        wiki = Wiki({"Held player": [(20, "private text")]})
        producer = self.producer(wiki, hold=["Held player"])
        producer.inbox.add({"kind": "revision", "title": "Old name", "revision_id": 20})
        self.assertEqual(1, producer.run(seconds=60)["tasks_withheld_this_run"])
        self.assertEqual([], self.commits)

    def test_deleted_revision_is_counted_but_is_no_failure(self):
        wiki = Wiki({"Alpha": [(12, "x")]})
        producer = self.producer(wiki)
        self.add_edits(producer, wiki)
        producer.inbox.add({"kind": "revision", "title": "Gone", "revision_id": 999})
        status = producer.run(seconds=60)
        self.assertEqual((1, 1, []), (status["completed_tasks"], status["tasks_gone_from_wiki"], status["problems"]))

    def test_used_up_time_is_no_failure_and_costs_no_waiting_period(self):
        wiki = Wiki({f"Page {n}": [(n + 1, "x")] for n in range(5)})
        producer = self.producer(wiki)
        self.add_edits(producer, wiki)
        original = producer._prefetch
        def slow(tasks):
            original(tasks)
            producer.deadline = time.monotonic() - 1
        producer._prefetch = slow
        status = producer.run(seconds=60)
        self.assertEqual((0, 5, []), (status["completed_tasks"], status["pending_task_count"], status["problems"]))
        self.assertEqual(0, status["failed_pending_task_count"])

    def test_failed_push_completes_nothing_and_is_a_problem(self):
        wiki = Wiki({"Alpha": [(12, "x")]})
        def commit(*_):
            raise RuntimeError("push rejected")
        producer = self.producer(wiki, commit=commit)
        self.add_edits(producer, wiki)
        status = producer.run(seconds=60)
        self.assertEqual((0, 1), (status["completed_tasks"], status["pending_task_count"]))
        self.assertTrue(status["problems"])
        self.assertEqual([], list((self.root / "spool/receipts").glob("*.json")))
        self.assertEqual(1, self.producer(wiki).run(seconds=60)["completed_tasks"])

    def test_readback_that_differs_gives_no_receipt(self):
        wiki = Wiki({"Alpha": [(12, "x")]})
        producer = self.producer(wiki)
        self.add_edits(producer, wiki)
        real = producer.remote_head
        producer.remote_head = lambda repo: run_git(self.root / "seed-swccg-wiki", "rev-parse", "HEAD").strip()
        status = producer.run(seconds=60)
        self.assertEqual((0, 1), (status["completed_tasks"], status["pending_task_count"]))
        self.assertTrue(status["problems"])
        producer.remote_head = real

    def test_other_writer_between_reset_and_push_keeps_both(self):
        wiki = Wiki({"Alpha": [(12, "x")]})
        producer = self.producer(wiki)
        self.add_edits(producer, wiki)
        seed, real, raced = self.root / "seed-swccg-wiki", gitsync.git, []
        def git(repo, *args, **kwargs):
            if args[:1] == ("push",) and not raced:
                raced.append(1)
                (seed / "peer.txt").write_text("peer")
                run_git(seed, "add", ".")
                run_git(seed, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-qm", "peer")
                run_git(seed, "push", "-q", str(self.origin["swccg-wiki"]), "main")
            return real(repo, *args, **kwargs)
        gitsync.git = git
        self.addCleanup(setattr, gitsync, "git", real)
        status = producer.run(seconds=60)
        self.assertEqual((1, []), (status["completed_tasks"], status["problems"]))
        self.assertEqual((b"peer", b"x"), (self.show("swccg-wiki", "peer.txt"), self.show("swccg-wiki", "pages/Alpha.wiki")))


class ListTests(unittest.TestCase):
    def test_missing_list_stops_the_run(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(OSError):
                Withheld.load(Path(directory) / "deny", Path(directory) / "hold")

    def test_lists_match_titles_talk_subpages_and_hashes(self):
        with tempfile.TemporaryDirectory() as directory:
            deny, hold = Path(directory) / "deny", Path(directory) / "hold"
            deny.write_text("# note\n" + "0" * 39 + "a\tSome_photo.png\n")
            hold.write_text("# note\nsome Player\nUser:Someone\n")
            (Path(directory) / "when").write_text("2026-12-21T19:20:51Z\n")
            lists = Withheld.load(deny, hold, Path(directory) / "when")
            (Path(directory) / "when").write_text("")
            with self.assertRaises(ValueError):
                Withheld.load(deny, hold, Path(directory) / "when")
        for title in ("File:Some photo.png", "Image:some_photo.png", "File talk:Some photo.png", "Some Player",
                      "Talk:Some Player", "Some Player/Decks", "User talk:Someone"):
            self.assertTrue(lists.title(title), title)
        for title in ("Some Player 2", "Some photo.png", "File:Some photo.jpg"):
            self.assertFalse(lists.title(title), title)
        self.assertTrue(lists.sha1("0" * 39 + "A"))
        self.assertFalse(lists.sha1("0" * 39 + "b"))
        self.assertFalse(lists.sha1(None))


class HealthTests(unittest.TestCase):
    base = {"discovery_failures": [], "failed_batches": [], "failed_tasks": [], "failed_task_count": 0,
            "discovery_complete": True, "pending_task_count": 1000}

    def test_waiting_work_alone_is_healthy(self):
        self.assertEqual([], health(self.base, {})["problems"])

    def test_first_failures_are_tolerated_and_persistent_ones_are_not(self):
        row = {"task": "a", "reason": "ValueError", "attempts": 1}
        self.assertEqual([], health({**self.base, "failed_tasks": [row], "failed_task_count": 1}, {})["problems"])
        self.assertTrue(health({**self.base, "failed_tasks": [{**row, "attempts": 3}], "failed_task_count": 1}, {})["problems"])
        self.assertTrue(health({**self.base, "failed_task_count": 26}, {})["problems"])

    def test_a_queue_that_keeps_growing_is_a_problem(self):
        state = {"discovery_complete": True, "pending_task_count": 0}
        for count in (1000, 2000, 3000):
            now = {**self.base, "pending_task_count": count}
            now.update(health(now, state))
            state = now
        self.assertTrue(state["problems"])


class RelocationTests(unittest.TestCase):
    def test_only_the_path_history_of_our_backup_repositories_is_allowed(self):
        for url in ("https://api.github.com/repos/other/repo/commits?path=x", "https://api.github.com/user",
                    "https://api.github.com/repos/billbisco/swccg-wiki/issues"):
            with self.assertRaisesRegex(ValueError, "allowlist"):
                safe_open(url, time.monotonic() + 5)
        with self.assertRaises(TimeoutError):
            safe_open("https://api.github.com/repos/billbisco/swccg-wiki/commits?path=x", time.monotonic() - 1)


if __name__ == "__main__":
    unittest.main()

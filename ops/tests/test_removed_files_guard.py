"""The daily check for removed files in the public backups; made-up files and repositories only."""
import ast, hashlib, io, os, stat, subprocess, sys, tempfile, unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent)); sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import removed_files_guard as guard  # noqa: E402

ALERT = guard.alert      # setUp puts a stand-in there
SECRET, OTHER = b"made-up picture one" * 90, b"made-up picture two" * 90
GIT = {**os.environ, "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.org",
       "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.org"}


def sha1(data): return hashlib.sha1(data).hexdigest()


class RemovedFiles(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name); self.images = self.root / "images"; self.state = self.root / "state"
        self.deny = self.root / "deny.tsv"; self.repos = {}
        for name in ("one", "two"):
            repo = self.root / name; repo.mkdir(); self.git(repo, "init", "-q", "-b", "main")
            self.git(repo, "config", "uploadpack.allowFilter", "true"); self.git(repo, "config", "uploadpack.allowAnySHA1InWant", "true")
            self.repos[name] = repo
            self.publish(name, {f"files/Plain_{n}.txt": f"{name} {n}".encode() for n in range(60)})
        for n in range(10):
            self.image(f"a/aa/Kept_{n}.jpg", b"kept %d" % n)
        self.listed((sha1(b"some other file"), "Never_there.jpg"))
        self.sent = []
        env = mock.patch.dict(os.environ, GIT_ALLOW_PROTOCOL="file"); env.start(); self.addCleanup(env.stop)   # Git fetches single contents over https only
        for target, value in (("REPOSITORIES", {n: r.as_uri() for n, r in self.repos.items()}), ("LEAST_FILES", 10),
                              ("alert", lambda *count: self.sent.append(count))):
            p = mock.patch.object(guard, target, value); p.start(); self.addCleanup(p.stop)

    def git(self, repo, *a): return subprocess.run(["git", "-C", str(repo), *a], check=True, capture_output=True, env=GIT).stdout

    def publish(self, name, files, remove=()):
        for path, data in files.items():
            target = self.repos[name] / path; target.parent.mkdir(parents=True, exist_ok=True); target.write_bytes(data)
        for path in remove: (self.repos[name] / path).unlink()
        self.git(self.repos[name], "add", "-A"); self.git(self.repos[name], "commit", "-qm", "x")

    def image(self, path, data):
        target = self.images / path; target.parent.mkdir(parents=True, exist_ok=True); target.write_bytes(data)

    def listed(self, *rows): self.deny.write_text("# list\n" + "".join("\t".join(r) + "\n" for r in rows))

    def run_it(self, *more):
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(out):
            code = guard.main(["--state", str(self.state), "--work", str(self.root), "--images", str(self.images),
                               "--denylist", str(self.deny), *more])
        return code, out.getvalue()

    def found(self): return [line.split("\t") for line in (self.state / "found.tsv").read_text().splitlines()]

    def test_nothing_there_nothing_sent(self):
        code, out = self.run_it()
        self.assertEqual((0, []), (code, self.sent)); self.assertIn("none is public", out); self.assertEqual([], self.found())

    def test_a_copy_made_before_the_file_was_listed_is_found_after_the_wiki_lost_it(self):
        self.image("b/bb/Someone.jpg", SECRET)
        self.publish("two", {"files/Someone.jpg": SECRET, "preservation/x/objects/77.bin": SECRET, "sources/Quite_different.jpg": SECRET})
        self.assertEqual(0, self.run_it()[0]); self.assertEqual([], self.sent)      # not on the list yet
        (self.images / "b/bb/Someone.jpg").unlink()                                 # taken off the wiki
        self.listed((sha1(b"some other file"), "Never_there.jpg"), (sha1(SECRET), ""))                                             # listed by checksum only
        self.run_it()
        self.assertEqual([(3, 0)], self.sent)
        self.assertEqual({"files/Someone.jpg", "preservation/x/objects/77.bin", "sources/Quite_different.jpg"}, {r[1] for r in self.found()})
        self.publish("two", {}, remove=["files/Someone.jpg", "preservation/x/objects/77.bin", "sources/Quite_different.jpg"])
        self.run_it()                                                               # old commits are not this check's work
        self.assertEqual([(3, 0)], self.sent); self.assertEqual([], self.found())

    def test_a_copy_is_reported_every_day_and_a_mere_name_when_there_are_more(self):
        self.listed((sha1(SECRET), "Someone.jpg")); self.publish("one", {"pages/File_Someone.jpg.wiki": b"text"}); self.publish("two", {"files/Someone.jpg": b"later version"})
        self.run_it(); self.run_it()
        self.assertEqual([(0, 2)], self.sent); self.assertEqual(2, len(self.found()))
        self.publish("one", {}, remove=["pages/File_Someone.jpg.wiki"]); self.run_it(); self.publish("one", {"q/Someone.jpg": b"new"}); self.run_it()
        self.assertEqual([(0, 2)] * 2, self.sent)
        self.image("d/dd/Someone.jpg", SECRET); self.publish("two", {"x/1": SECRET}); self.run_it(); self.run_it()
        self.assertEqual([(1, 2)] * 2, self.sent[2:])

    def test_names_as_the_backup_writes_them(self):
        self.listed(("", "Tom_&_Ann:_a/b?.jpg"), (sha1(OTHER), "someone_Else.jpg"))
        marker = hashlib.sha256("File:Tom & Ann: a/b?.jpg".encode()).hexdigest()
        paths = ["pages/File_Tom_&_Ann__a_b.jpg.wiki", "files/Tom_&_Ann__a_b.jpg.0123456789ab", "files/Someone_Else.jpg",
                 "archive/20260101000000!Someone_Else.jpg", "copies/Someone%20Else.jpg", f"preservation/projections/{marker}.json"]
        self.publish("one", {**{p: b"%d" % n for n, p in enumerate(paths)}, "files/Someone_Else_2.jpg": b"x", "files/Not_Someone_Else.jpg": b"y"})
        self.run_it()
        self.assertEqual(set(paths), {r[1] for r in self.found()})

    def test_the_backups_lists_of_names(self):
        self.listed((sha1(SECRET), "Some_One.jpg"))
        self.publish("one", {"pages/INDEX.tsv": b"File:Some One.jpg\tpages/by-id/7.wiki\nFile:Some One 2.jpg\tpages/by-id/8.wiki\n"})
        self.publish("two", {"files/DUPLICATES.tsv": b"abc\tA.jpg|Some One.jpg\nabd\tB.jpg|C.jpg\n", "files/INDEX.tsv": b"A.jpg\tA.jpg\timage/jpeg\t5\n"})
        code, out = self.run_it(); self.assertEqual(0, code, out)
        self.assertEqual([("one", "row"), ("two", "row")], [(r[0], r[2]) for r in self.found()])
        self.assertIn("by-id/7", self.found()[0][1]); self.assertEqual([(0, 2)], self.sent)

    def test_names_are_made_safe_as_in_the_backup(self):
        source = (Path(guard.__file__).parent / "backup_projection.py").read_text(encoding="utf-8")
        node = next(n for n in ast.parse(source).body if isinstance(n, ast.FunctionDef) and n.name == "safe_name")
        there = {}; exec(compile(ast.Module([node], []), "x", "exec"), there)
        for title in ("A b:c/d?.jpg", 'x*"<>|y.png', "Plain.txt"): self.assertEqual(there["safe_name"](title), guard.safe_name(title))

    def test_a_file_stored_with_lfs(self):
        pointer = f"version https://git-lfs.github.com/spec/v1\noid sha256:{hashlib.sha256(SECRET).hexdigest()}\nsize {len(SECRET)}\n"
        self.image("c/cc/Big.pdf", SECRET); self.listed((sha1(SECRET), "Big.pdf")); self.publish("one", {"sources/lfs/7": pointer.encode()})
        self.run_it()
        self.assertEqual([["one", "sources/lfs/7", "content", sha1(SECRET)]], self.found())

    def test_learning_old_files_from_a_folder_and_from_git(self):
        old = self.root / "kept-privately"; old.mkdir(); (old / "1.jpg").write_bytes(SECRET); (old / "2.jpg").write_bytes(b"not listed")
        mirror = self.root / "mirror"; mirror.mkdir(); self.repos["mirror"] = mirror; self.git(mirror, "init", "-q")
        self.publish("mirror", {"x": OTHER}); self.publish("mirror", {}, remove=["x"])
        self.listed((sha1(SECRET), "A.jpg"), (sha1(OTHER), "B.jpg")); self.publish("one", {"q/1": SECRET, "q/2": OTHER})
        self.assertIn("1 of 2", self.run_it("--learn", str(old))[1]); self.assertIn("2 of 2", self.run_it("--learn", str(mirror))[1])
        self.assertEqual([], self.sent)
        self.run_it(); self.assertEqual([(2, 0)], self.sent)

    def test_what_cannot_be_checked_is_never_clean(self):
        self.assertEqual(0, self.run_it()[0])
        whole = self.deny.read_text()
        for text in ("", "# nothing\n"):
            self.deny.write_text(text); code, out = self.run_it(); self.assertEqual(1, code); self.assertIn("NOT CHECKED", out)
        self.listed(*((sha1(b"%d" % n), f"{n}.jpg") for n in range(9))); self.assertEqual(0, self.run_it()[0])
        self.deny.write_text(whole); self.assertIn("far shorter", self.run_it()[1]); (self.state / "counts.json").unlink()
        self.deny.unlink(); self.assertEqual(1, self.run_it()[0]); self.deny.write_text(whole)
        for n in range(5): (self.images / f"a/aa/Kept_{n}.jpg").unlink()
        self.assertEqual(1, self.run_it()[0])
        for n in range(5): self.image(f"a/aa/Kept_{n}.jpg", b"kept %d" % n)
        self.assertEqual(0, self.run_it()[0])
        self.publish("two", {}, remove=[f"files/Plain_{n}.txt" for n in range(40)])
        code, out = self.run_it(); self.assertEqual(1, code); self.assertIn("far fewer", out); self.assertNotIn("none is public", out)
        with mock.patch.object(guard, "REPOSITORIES", {"one": "file:///nowhere"}):
            self.assertEqual(1, self.run_it()[0])
        self.assertEqual([], self.sent)

    def test_no_name_leaves_the_private_folder(self):
        self.image("b/bb/Jane_Secret.jpg", SECRET); self.listed((sha1(SECRET), "Jane_Secret.jpg")); self.publish("one", {"files/Jane_Secret.jpg": SECRET})
        _, out = self.run_it()
        with mock.patch.object(guard, "public_files", side_effect=ValueError("Jane_Secret.jpg")):
            code, broken = self.run_it()
        self.assertEqual(1, code)
        for word in ("Jane", sha1(SECRET), sha1(SECRET)[:7]): self.assertNotIn(word, out + broken)
        self.assertEqual(0o700, stat.S_IMODE(self.state.stat().st_mode))
        for path in self.state.iterdir(): self.assertEqual(0o600, stat.S_IMODE(path.stat().st_mode), path.name)

    def test_the_alert_has_a_count_and_nothing_else(self):
        with mock.patch.object(guard.subprocess, "run", return_value=mock.Mock(returncode=0)) as run:
            ALERT(20, 3)
        self.assertEqual([guard.NOTIFY, "Removed files still public"], run.call_args.args[0])
        self.assertEqual(b"Public backup: 20 copies of removed files, 3 places with only the name of one. Details on the server, for root only.", run.call_args.kwargs["input"])

    def test_only_new_files_of_the_wiki_are_read(self):
        self.assertIn("10 new files", self.run_it()[1]); self.image("a/aa/New.jpg", b"new")
        self.assertIn("1 new files", self.run_it()[1])


if __name__ == "__main__":
    unittest.main()

"""ops/server/small_clone.sh with a local origin and a stand-in for systemctl; no network."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import gitsync  # noqa: E402

SCRIPT = Path(__file__).resolve().parents[1] / "server/small_clone.sh"
PROGRAMS = ("ops/wayback_worker.py", "ops/nightly_backup.py", "ops/ia_item_backup.py", "ops/wiki-config/check_drift.py")
SYSTEMCTL = """#!/bin/bash
cd "$(dirname "$0")"
case "$1" in
  show) for unit; do :; done; cat "state/$unit" 2>/dev/null || echo inactive;;
  *) verb=$1; shift; for unit; do echo "$verb $unit" >> log; [ $verb = start ] && echo active > "state/$unit" || echo inactive > "state/$unit"; done;;
esac
"""


@unittest.skipIf(os.name == "nt", "a server script")
class SmallClone(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.origin, self.repo = self.root / "origin.git", self.root / "repos/swccg-wiki"
        self.git(self.root, "init", "-q", "--bare", "-b", "main", str(self.origin))
        self.git(self.origin, "config", "uploadpack.allowFilter", "true")
        self.git(self.origin, "config", "uploadpack.allowAnySHA1InWant", "true")
        self.git(self.root, "clone", "-q", self.origin.as_uri(), str(self.repo))
        for name in PROGRAMS:
            self.write(name, "print('fine')\n")
        self.write("ops/wayback/done.json", "{}")
        self.write("pages/A.wiki", "a page")
        self.write("preservation/objects/x.bin", "x")
        self.write("README.md", "read")
        self.commit()
        (self.root / "state").mkdir()
        self.systemctl = self.root / "systemctl"
        self.systemctl.write_text(SYSTEMCTL)
        self.systemctl.chmod(0o755)
        for timer in ("swccg-wayback", "swccg-ia-backup", "swccg-backup"):
            self.state(timer + ".timer", "active")

    def git(self, folder, *arguments):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *arguments], cwd=folder,
                              check=True, text=True, capture_output=True).stdout.strip()

    def write(self, name, text):
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def commit(self):
        self.git(self.repo, "add", "-A")
        self.git(self.repo, "commit", "-qm", "c")
        self.git(self.repo, "push", "-q", "origin", "HEAD:main")

    def state(self, unit, value):
        (self.root / "state" / unit).write_text(value + "\n")

    def run_script(self, step, ok=True):
        done = subprocess.run(["bash", str(SCRIPT), step], text=True, capture_output=True, env={
            **os.environ, "SMALL_CLONE_REPO": str(self.repo), "SMALL_CLONE_SOURCE": self.origin.as_uri(),
            "SMALL_CLONE_SYSTEMCTL": str(self.systemctl), "SMALL_CLONE_WAIT": "0"})
        self.assertEqual(ok, done.returncode == 0, done.stdout + done.stderr)
        for timer in ("swccg-wayback", "swccg-ia-backup", "swccg-backup"):
            self.assertEqual("active", (self.root / "state" / (timer + ".timer")).read_text().strip(), "timers run again")
        return done.stdout + done.stderr

    def full(self):
        return (self.repo / "pages/A.wiki").exists()

    def test_the_small_clone_takes_the_place_and_can_go_back(self):
        self.write("ops/note.bak", "not in Git")
        self.run_script("prepare")
        self.assertTrue(self.full())
        self.run_script("switch")
        self.assertFalse(self.full())
        self.assertFalse((self.repo / "preservation").exists())
        self.assertTrue((self.repo / "README.md").exists())
        self.assertEqual(self.origin.as_uri(), self.git(self.repo, "remote", "get-url", "origin"))

        # the jobs' own way to save works in it, also when somebody else was faster, and keeps what it does not hold
        other = self.root / "other"
        self.git(self.root, "clone", "-q", self.origin.as_uri(), str(other))
        (other / "pages/B.wiki").write_text("b")
        self.git(other, "add", "-A"); self.git(other, "commit", "-qm", "backup"); self.git(other, "push", "-q")
        def redo():
            self.write("ops/wayback/done.json", '{"a": 1}')
            return ["ops/wayback/done.json"]
        self.assertTrue(gitsync.commit_and_push(self.repo, [], "wayback", redo))
        self.assertEqual('{"a": 1}', self.git(self.origin, "show", "main:ops/wayback/done.json"))
        self.assertEqual(["pages/A.wiki", "pages/B.wiki"], self.git(self.origin, "ls-tree", "--name-only", "main", "pages/").split())

        self.run_script("back")
        self.assertTrue((self.repo / "pages/B.wiki").exists())
        self.assertEqual('{"a": 1}', (self.repo / "ops/wayback/done.json").read_text())

        self.run_script("prepare", ok=True)
        self.run_script("switch")
        self.run_script("delete-old")
        self.assertFalse(Path(str(self.repo) + ".full").exists())
        self.assertIn("ops/note.bak", subprocess.check_output(["tar", "-tzf", str(self.repo) + ".untracked.tgz"], text=True))

    def test_nothing_is_switched_while_a_job_or_the_extra_backup_runs_goes(self):
        self.run_script("prepare")
        for unit, value in (("claude-625-chain", "active"), ("swccg-backup", "activating"), ("swccg-wayback", "activating")):
            self.state(unit, value)
            self.assertIn("still runs" if unit != "swccg-backup" else "is going", self.run_script("switch", ok=False))
            self.assertTrue(self.full())
            self.state(unit, "inactive")
        self.assertNotIn("stop swccg-wayback\n", (self.root / "log").read_text())

    def test_unsaved_work_stops_the_switch(self):
        self.run_script("prepare")
        self.write("pages/A.wiki", "changed")
        self.assertIn("changed files", self.run_script("switch", ok=False))
        self.git(self.repo, "commit", "-qam", "only here")
        self.assertIn("not on GitHub", self.run_script("switch", ok=False))
        self.assertTrue(self.full())

    def test_a_small_clone_that_fails_a_check_goes_out_again(self):
        self.write("ops/nightly_backup.py", "raise SystemExit(1)\n")
        self.commit()
        self.run_script("prepare")
        self.assertIn("old one is in place again", self.run_script("switch", ok=False))
        self.assertTrue(self.full())


if __name__ == "__main__":
    unittest.main()

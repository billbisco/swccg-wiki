"""swccg-image-cleanup and swccg-compress-rotated (swccg-guild/work#1855); no Docker needed."""
import fcntl, gzip, importlib.util, io, json, os, sys, tempfile, time, unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

SERVER = Path(__file__).resolve().parents[1] / "server"


def load(name):
    spec = importlib.util.spec_from_file_location(name, SERVER / f"{name}.py")
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


ic, cr = load("image_cleanup"), load("compress_rotated")
OLD, NEW = "2026-01-01T00:00:00.123456789Z", time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


class FakeDocker:
    """images: id -> dict(parent, tags, created). rmi takes one step only, the worst case."""
    def __init__(self, images, containers=(), refuse=()):
        self.images, self.containers, self.refuse, self.calls = images, list(containers), set(refuse), []

    def __call__(self, *a):
        self.calls.append(a); out, rc, err = "", 0, ""
        if a[0] == "ps":
            cs = [c for c in self.containers if "status=created" not in a or c["State"]["Status"] == "created"]
            out = "\n".join(c["Id"] for c in cs)
        elif a[0] == "images":
            parents = {i["parent"] for i in self.images.values()}
            out = "\n".join(k for k, i in self.images.items() if not i["tags"] and k not in parents)
        elif a[:2] == ("image", "inspect"):
            out = json.dumps([{"Id": k, "RepoTags": self.images[k]["tags"], "Created": self.images[k]["created"]}
                              for k in a[2:] if k in self.images])
        elif a[:2] == ("container", "inspect"):
            out = json.dumps([c for c in self.containers if c["Id"] in a[2:]])
        elif a[0] == "rm":
            self.containers = [c for c in self.containers if c["Id"] != a[1]]
        elif a[0] == "rmi":
            if a[1] in self.refuse: rc, err = 1, "conflict"
            else: del self.images[a[1]]
        elif a[0] == "buildx":
            rc = 1
        return SimpleNamespace(stdout=out, stderr=err, returncode=rc)


def iid(n): return "sha256:" + f"{n:064x}"
def image(parent=None, tags=(), created=OLD): return {"parent": parent and iid(parent), "tags": list(tags), "created": created}
def container(name, img, status="exited", started=OLD, created=OLD):
    return {"Id": name, "Name": "/" + name, "Image": iid(img), "Created": created, "State": {"Status": status, "StartedAt": started}}


class ImageCleanup(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.lock = os.path.join(self.tmp.name, "lock")
        for name, value in (("LOG", os.path.join(self.tmp.name, "log")), ("LOCKS", [self.lock]),
                            ("building", lambda: False)):
            p = mock.patch.object(ic, name, value); p.start(); self.addCleanup(p.stop)

    def run_it(self, fake, *args):
        with mock.patch.object(ic, "docker", fake), mock.patch.object(sys, "argv", ["x", *args]), \
                redirect_stdout(io.StringIO()) as out:
            self.assertEqual(ic.main(), 0)
        return out.getvalue()

    def images(self):
        return {iid(1): image(), iid(2): image(1), iid(3): image(2),                      # a replaced build
                iid(4): image(), iid(5): image(4, ["app:live"]),                           # named, with its step
                iid(6): image(4),                                                          # shares that step
                iid(7): image(), iid(8): image(created=NEW)}                               # used; too young

    def test_repeats_until_only_needed_images_are_left(self):
        d = FakeDocker(self.images(), [container("old-site", 7)])
        out = self.run_it(d, "--apply")
        self.assertEqual(set(d.images), {iid(4), iid(5), iid(7), iid(8)})
        self.assertIn("pass 3", out); self.assertIn("4 images deleted", out)
        self.assertEqual(Path(ic.LOG).read_text(), out)
        self.assertFalse([c for c in d.calls if "-f" in c or "--force" in c])

    def test_without_apply_nothing_is_deleted(self):
        d = FakeDocker(self.images(), [container("leftover", 3, "created", "0001-01-01T00:00:00Z")])
        self.run_it(d)
        self.assertEqual((len(d.images), len(d.containers)), (8, 1))
        self.assertFalse([c for c in d.calls if c[0] in ("rm", "rmi")])

    def test_only_containers_that_never_started_go(self):
        never = "0001-01-01T00:00:00Z"
        d = FakeDocker(self.images(), [container("failed-build", 3, "created", never), container("ran", 6),
                                       container("named", 5, "created", never),
                                       container("young", 7, "created", never, created=NEW)])
        self.run_it(d, "--apply")
        self.assertEqual({c["Id"] for c in d.containers}, {"ran", "named", "young"})
        self.assertEqual(set(d.images), {iid(4), iid(5), iid(6), iid(7), iid(8)})

    def test_a_refused_image_is_tried_once(self):
        d = FakeDocker(self.images(), refuse=[iid(3)])
        self.assertIn("kept image", self.run_it(d, "--apply"))
        self.assertEqual(sum(c == ("rmi", iid(3)) for c in d.calls), 1)

    def test_nothing_during_a_deploy_or_a_build(self):
        d = FakeDocker(self.images())
        with open(self.lock, "a") as f, mock.patch.object(ic, "WAIT_S", 0.1):
            fcntl.flock(f, fcntl.LOCK_EX)
            self.assertIn("nothing was done", self.run_it(d, "--apply"))
        with mock.patch.object(ic, "building", lambda: True):
            self.assertIn("nothing was done", self.run_it(d, "--apply"))
        self.assertEqual(d.calls, [])


class BuildDetection(unittest.TestCase):
    def test_commands(self):
        for line, want in (("docker build -q -t x .", True), ("/usr/bin/docker --context a buildx build .", True),
                           ("docker logs build-1", False), ("docker run --rm img build x", False),
                           ("docker compose -f a.yml build web", True), ("docker ps", False), ("python3 build.py docker", False),
                           ("dockerd --data-root /build", False)):
            with mock.patch.object(ic.subprocess, "run", return_value=SimpleNamespace(stdout=line + "\n")):
                self.assertEqual(ic.building(), want, line)


class CompressRotated(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.path = os.path.join(self.tmp.name, "access.log.1")
        self.data = b"GET /wiki/\n" * 5000
        Path(self.path).write_bytes(self.data); os.chmod(self.path, 0o640)
        t = time.time() - 9000; os.utime(self.path, (t, t))
        p = mock.patch.object(cr, "logrotate_running", lambda: False); p.start(); self.addCleanup(p.stop)

    def go(self, apply=True):
        with redirect_stdout(io.StringIO()) as out:
            cr.compress(self.path, apply)
        return out.getvalue()

    def test_compresses_and_keeps_mode_and_time(self):
        before = os.stat(self.path); self.go()
        self.assertEqual(os.listdir(self.tmp.name), ["access.log.1.gz"])
        after = os.stat(self.path + ".gz")
        self.assertEqual((after.st_mode, after.st_mtime_ns), (before.st_mode, before.st_mtime_ns))
        self.assertEqual(gzip.open(self.path + ".gz").read(), self.data)

    def test_left_alone(self):
        self.go(apply=False); self.assertEqual(os.listdir(self.tmp.name), ["access.log.1"])
        with open(self.path): self.assertIn("open", self.go())
        with mock.patch.object(cr, "logrotate_running", lambda: True): self.assertIn("running", self.go())
        Path(self.path + ".gz").write_bytes(b"x"); self.assertIn("exists", self.go())
        self.assertEqual(Path(self.path + ".gz").read_bytes(), b"x"); os.unlink(self.path + ".gz")
        os.utime(self.path); self.assertIn("two hours", self.go())
        self.assertEqual(os.listdir(self.tmp.name), ["access.log.1"])


if __name__ == "__main__":
    unittest.main()

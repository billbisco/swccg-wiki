#!/usr/bin/env python3
"""Delete Docker images that have no name and that nothing uses (swccg-guild/work#1855).

Without the buildx plug-in Docker uses its old builder, which stores every build step as an image. When a rebuild
takes over the name, the old image and its steps stay: on 26 Dec 2026, 344 unnamed images held 12.5 GB on gemp that
no named image and no container needed. Deleting an image normally takes its steps along; a step that two images
share comes free only when the last of them has gone. So the pass is repeated until Docker finds nothing more.

  swccg-image-cleanup            show what the first pass would delete
  swccg-image-cleanup --apply    delete (what the weekly timer runs)

It never uses force. Images with a name, and images any container uses (running or stopped), stay; Docker itself
refuses those too. It holds the locks of both deploy programs while it works, so no build can run beside it, and it
does nothing when a build is going outside of them. Volumes and named images are not its business: that stays with
the monthly swccg-docker-prune.
"""
from __future__ import annotations
import argparse, contextlib, fcntl, json, os, re, subprocess, sys, time
from datetime import datetime, timezone

LOCKS = os.environ.get("IMAGE_CLEANUP_LOCKS",
                       "/run/lock/swccg-cardmaker-deploy.lock:/run/lock/swccg-gemp-deploy.lock").split(":")
LOG = os.environ.get("IMAGE_CLEANUP_LOG", "/var/log/swccg-image-cleanup.log")
WAIT_S = 45 * 60          # for a deploy that is going
MIN_AGE_S = 2 * 3600      # a younger image may belong to somebody's build
STALE_CONTAINER_S = 86400
MAX_PASSES = 100
CACHE_LIMIT = "3gb"
OPTIONS = r"(\s+-\S+(\s+(?!(build|bake|buildx|builder|image|compose)\s)[^-\s]\S*)?)*"
BUILD = re.compile(r"(\S*/)?docker(-buildx|-compose)?" + OPTIONS + r"(\s+(buildx|builder|image|compose)" + OPTIONS
                   + r")?\s+(build|bake)(\s|$)")


def say(*words) -> None:
    line = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ ") + " ".join(map(str, words))
    print(line, flush=True)
    with contextlib.suppress(OSError), open(LOG, "a") as f:
        f.write(line + "\n")


def docker(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["docker", *args], capture_output=True, text=True)


def lines(*args: str) -> list[str]:
    r = docker(*args)
    if r.returncode:
        raise SystemExit(f"docker {args[0]} failed: {r.stderr.strip()[:200]}")
    return r.stdout.split()


def inspect(kind: str, ids: list[str]) -> list[dict]:
    r = docker(kind, "inspect", *ids) if ids else None
    try:
        return json.loads(r.stdout or "[]") if r else []   # an id that has just gone is left out
    except ValueError:
        return []


def age(created: str) -> float:
    """Seconds since Docker's time stamp; 0 (= too young) when it cannot be read."""
    m = re.match(r"(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)(?:\.\d+)?(Z|[+-]\d\d:\d\d)$", created or "")
    if not m:
        return 0
    return time.time() - datetime.fromisoformat(m[1] + m[2].replace("Z", "+00:00")).timestamp()


def building() -> bool:
    """A build outside of the deploy programs (they are held off by their locks)."""
    out = subprocess.run(["ps", "-eo", "args"], capture_output=True, text=True).stdout
    return any(BUILD.match(a) for a in out.splitlines())


@contextlib.contextmanager
def deploys_held_off(wait: float):
    held, end = [], time.monotonic() + wait
    try:
        for path in filter(None, LOCKS):
            f = open(path, "a"); held.append(f)
            while True:
                try:
                    fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB); break
                except OSError:
                    if time.monotonic() >= end:
                        raise TimeoutError(path) from None
                    time.sleep(min(10, max(0.05, wait / 20)))
        yield
    finally:
        for f in held:
            f.close()


def free_bytes() -> int:
    s = os.statvfs("/")
    return s.f_bavail * s.f_frsize


def stale_build_containers() -> list[dict]:
    """Never started, a day old, from an image without a name: what a failed build leaves behind.
    They hold their image back. Any container that ever ran is left alone."""
    out = []
    for c in inspect("container", lines("ps", "-aq", "--no-trunc", "--filter", "status=created")):
        image = (inspect("image", [c["Image"]]) or [{}])[0]
        if (c["State"].get("Status") == "created" and str(c["State"].get("StartedAt", "")).startswith("0001")
                and image and not image.get("RepoTags") and age(c["Created"]) >= STALE_CONTAINER_S):
            out.append(c)
    return out


def candidates(skip: set) -> list[dict]:
    used = {c["Image"] for c in inspect("container", lines("ps", "-aq", "--no-trunc"))}
    ids = [i for i in dict.fromkeys(lines("images", "-q", "--no-trunc", "--filter", "dangling=true"))
           if i not in used and i not in skip]
    return [i for i in inspect("image", ids) if not i.get("RepoTags") and age(i.get("Created", "")) >= MIN_AGE_S]


def clean(apply: bool) -> int:
    for c in stale_build_containers():
        if not apply:
            say("would delete container", c["Name"].lstrip("/"), "(never started, from a failed build)"); continue
        r = docker("rm", c["Id"])
        say("deleted container" if not r.returncode else "kept container", c["Name"].lstrip("/"), r.stderr.strip()[:160])
    refused: set = set(); deleted = 0
    for number in range(1, MAX_PASSES + 1):
        if building():
            say("a build has started; stopping here"); break
        found = candidates(refused)
        if not found:
            break
        if not apply:
            for i in found:
                say("would delete image", i["Id"][7:19], "built", i["Created"][:16])
            say(len(found), "images in the first pass, with the build steps only they use"); return 0
        for i in found:
            r = docker("rmi", i["Id"])
            if r.returncode:
                refused.add(i["Id"]); say("kept image", i["Id"][7:19], r.stderr.strip()[:160])
            else:
                deleted += 1; say("deleted image", i["Id"][7:19], "built", i["Created"][:16], "pass", number)
    else:
        say("stopped after", MAX_PASSES, "passes; the next run goes on")
    if apply and docker("buildx", "version").returncode == 0:
        r = docker("buildx", "prune", "-f", "--max-used-space", CACHE_LIMIT)
        say("build cache limited to", CACHE_LIMIT + ":", (r.stdout.strip().splitlines() or [r.stderr.strip()])[-1][:160])
    return deleted


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args()
    try:
        with deploys_held_off(WAIT_S if a.apply else 0):
            if building():
                say("a build is going; nothing was done"); return 0
            before = free_bytes()
            n = clean(a.apply)
            if a.apply:
                say(f"done: {n} images deleted, {(free_bytes() - before) / 1e9:.1f} GB more free, "
                    f"{free_bytes() / 1e9:.1f} GB free now")
    except TimeoutError as e:
        say("a deploy holds", e, "- nothing was done")
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Compress the newest rotated nginx logs a few hours after the rotation (swccg-guild/work#1855).

logrotate leaves the newest old log (NAME.1) uncompressed for a day (`delaycompress`), because flood-alert and
swccg-flooddrop-add finish reading it after the rotation, and the operations export reads two of them all day.
Removing `delaycompress` would break those. This program compresses only the two large files that nothing needs any
more some hours later, access.log.1 and error.log.1. logrotate moves NAME.1.gz on to NAME.2.gz like any other.

  swccg-compress-rotated            show what it would do
  swccg-compress-rotated --apply    compress (what the daily timer runs)

A file is left alone when it changed less than two hours ago, when logrotate runs, when any program has it open, or
when NAME.1.gz exists already. The original goes only after the compressed copy was read back and has the same
SHA-256; owner, mode and time are kept.
"""
from __future__ import annotations
import argparse, contextlib, glob, gzip, hashlib, os, shutil, subprocess, sys, time

FILES = os.environ.get("COMPRESS_ROTATED_FILES",
                       "/var/log/nginx/access.log.1:/var/log/nginx/error.log.1").split(":")
MIN_AGE_S = 2 * 3600


def logrotate_running() -> bool:
    return subprocess.run(["pgrep", "-x", "logrotate"], capture_output=True).returncode == 0


def is_open(path: str) -> bool:
    want = os.stat(path)
    for fd in glob.iglob("/proc/[0-9]*/fd/*"):
        with contextlib.suppress(OSError):
            st = os.stat(fd)
            if (st.st_dev, st.st_ino) == (want.st_dev, want.st_ino):
                return True
    return False


def digest(f) -> str:
    h = hashlib.sha256()
    while block := f.read(1 << 20):
        h.update(block)
    return h.hexdigest()


def reason_to_wait(path: str) -> str:
    if os.path.lexists(path + ".gz"):
        return path + ".gz exists already"
    if time.time() - os.stat(path).st_mtime < MIN_AGE_S:
        return "changed less than two hours ago"
    if logrotate_running():
        return "logrotate is running"
    if is_open(path):
        return "a program has it open"
    return ""


def compress(path: str, apply: bool) -> bool:
    if not os.path.isfile(path) or os.path.islink(path):
        print(path, "is not there; nothing to do"); return True
    if why := reason_to_wait(path):
        print("left alone:", path, "-", why); return True
    st = os.stat(path)
    if shutil.disk_usage(os.path.dirname(path)).free < st.st_size // 2:
        print("left alone:", path, "- not enough free space for the copy"); return False
    if not apply:
        print(f"would compress {path} ({st.st_size / 1e6:.0f} MB)"); return True
    tmp = path + ".compressing"        # logrotate does not match this name
    try:
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with open(path, "rb") as src, os.fdopen(fd, "wb") as raw:
            with gzip.GzipFile(filename="", fileobj=raw, mode="wb", compresslevel=6, mtime=0) as gz:
                shutil.copyfileobj(src, gz, 1 << 20)
            raw.flush(); os.fsync(raw.fileno())
        with open(path, "rb") as src, gzip.open(tmp, "rb") as back:
            same = digest(src) == digest(back)
        now = os.stat(path)
        if not same or (now.st_ino, now.st_size, now.st_mtime_ns) != (st.st_ino, st.st_size, st.st_mtime_ns):
            print("left alone:", path, "- it changed while it was compressed"); return False
        if why := reason_to_wait(path):
            print("left alone:", path, "-", why); return True
        size = os.stat(tmp).st_size
        os.chown(tmp, st.st_uid, st.st_gid); os.chmod(tmp, st.st_mode & 0o7777)
        os.utime(tmp, ns=(st.st_atime_ns, st.st_mtime_ns))
        os.link(tmp, path + ".gz")     # fails rather than replacing a file that has just appeared
        os.unlink(path)
        print(f"compressed {path}: {st.st_size / 1e6:.0f} MB to {size / 1e6:.0f} MB"); return True
    finally:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(tmp)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args()
    results = [compress(p, a.apply) for p in filter(None, FILES)]
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())

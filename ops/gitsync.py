"""Git helpers for the unattended VPS jobs (wayback worker, nightly backup).

The VPS clones are job-only working copies: they never hold work of their own, so each run
starts from origin/main and a rejected push is retried by re-applying the job's change on top
of the new origin/main. Auth is a per-repo GitHub deploy key (GIT_SSH_COMMAND), set by the
systemd unit — never a personal token.
"""
from __future__ import annotations

import os
import contextlib
import errno
import random
import subprocess
import sys
import time
from pathlib import Path
from typing import Callable


BIG_PACK = "1g"


def git(repo: Path, *args: str, check: bool = True, capture: bool = False) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", *args], cwd=str(repo), check=check, text=True,
        stdout=subprocess.PIPE if capture else None, stderr=subprocess.STDOUT if capture else None,
        env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
    )


class RepositoryBusy(RuntimeError):
    """Another existing job owns the shared checkout; no checkpoint may advance."""


@contextlib.contextmanager
def repository_write_lock(repo: Path, timeout: float = 120):
    """Coordinate all tracked writes in the shared job checkout, across processes.

    This short lock is independent of the archive submission owner. Never hold
    it during archive-service waits. It also covers worktrees sharing Git data.
    """
    common = git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir", capture=True).stdout.strip()
    path = Path(common) / "swccg-repository-write.lock"
    with path.open("a+b") as stream:
        if stream.tell() == 0:
            stream.write(b"0")
            stream.flush()
        deadline = time.monotonic() + timeout
        while True:
            stream.seek(0)
            try:
                if os.name == "nt":
                    import msvcrt
                    msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError as error:
                if error.errno not in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                    raise
                if time.monotonic() >= deadline:
                    raise RepositoryBusy("shared repository writer is busy; retry without advancing state") from None
                time.sleep(min(0.1, max(0, deadline - time.monotonic())))
        try:
            yield
        finally:
            stream.seek(0)
            if os.name == "nt":
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(stream, fcntl.LOCK_UN)


def keep_big_pack(repo: Path) -> None:
    """Let Git's automatic clean-up leave the one large pack alone.

    The server clone holds a pack of about 4 GB on the root disk. A clean-up that Git
    starts by itself rewrites every pack into a new one and needs that space again until
    it is done, more than the disk has free (swccg-guild/work#625). With this setting it
    only joins the small packs. From version 2.54 Git cleans up in another way by default,
    which does not look at that setting, so the way is set too. A value that somebody set
    on purpose is kept.
    """
    for key, value in (("gc.bigPackThreshold", BIG_PACK), ("maintenance.strategy", "gc")):
        if git(repo, "config", "--get", key, check=False, capture=True).returncode:
            git(repo, "config", key, value)


def _reset_to_origin_locked(repo: Path) -> None:
    keep_big_pack(repo)
    git(repo, "fetch", "-q", "origin", "main")
    # On 28 Dec 2026 an empty commit reached main; resetting to it removed every
    # script used by the VPS jobs. Refuse before changing the working tree.
    target = git(repo, "ls-tree", "--name-only", "origin/main", capture=True).stdout
    if not target.strip():
        raise RuntimeError(f"refusing to reset {repo}: origin/main is empty; keeping the current checkout")
    if Path(repo).resolve() == Path("/opt/swccg-ops/repos/swccg-wiki"):
        required = ("ops/gitsync.py", "ops/nightly_backup.py", "ops/ia_item_backup.py", "ops/wayback_worker.py")
        present = set(git(repo, "ls-tree", "--name-only", "origin/main", "--", *required, capture=True).stdout.splitlines())
        missing = [name for name in required if name not in present]
        if missing:
            raise RuntimeError(f"refusing to reset {repo}: origin/main lacks {', '.join(missing)}; keeping the current checkout")
    # In a sparse clone Git leaves the files of the last commit on disk and says so
    # once per file. That is expected here, and it would bury a real message.
    result = git(repo, "reset", "-q", "--hard", "origin/main", check=False, capture=True)
    lines = [line for line in (result.stdout or "").splitlines()
             if not line.endswith("not uptodate; will not remove from working tree.")]
    if lines:
        print("\n".join(lines), file=sys.stderr)
    if result.returncode:
        raise subprocess.CalledProcessError(result.returncode, result.args, result.stdout)


def reset_to_origin(repo: Path) -> None:
    with repository_write_lock(repo):
        _reset_to_origin_locked(repo)


def commit_and_push(repo: Path, paths: list[str], message: str, redo: Callable[[], list[str]], tries: int = 10) -> bool:
    """Reset, write, commit and push within one shared-checkout transaction.

    ``paths`` remains for caller compatibility, but ``redo`` supplies the actual
    write set on EVERY attempt. Callers must not write tracked files beforehand.
    Accepted archive-job journals and registration inboxes stay outside Git.
    """
    with repository_write_lock(repo):
        for attempt in range(tries):
            _reset_to_origin_locked(repo)
            paths = redo()
            if not paths:
                return False
            git(repo, "add", "--sparse", "--", *paths)
            if git(repo, "diff", "--cached", "--quiet", check=False).returncode == 0:
                return False
            git(repo, "-c", "user.name=swccg-ops (VPS)", "-c", "user.email=swccg-ops@wiki.swccg.com",
                "commit", "-q", "-m", message)
            if git(repo, "push", "-q", "origin", "HEAD:main", check=False).returncode == 0:
                return True
            # Somebody else was faster. On 26 Dec 2026 that happened four times in a row and ended a backup run.
            time.sleep(random.uniform(0, min(attempt, 5)))
    raise RuntimeError(f"push to {repo} rejected {tries} times")

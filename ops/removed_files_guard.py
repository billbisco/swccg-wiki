#!/usr/bin/env python3
"""Daily check that no removed file is left in the two public backup repositories (REMOVED-FILES-GUARD.md).

Read only for the repositories, the wiki and the removal list. It writes to one folder that only root can
read: a table of file numbers and, when something is found, the list of it. Its output, which goes to the
journal, and the phone alert have counts only, never a name, a title or a checksum.

    removed_files_guard.py                    the daily run
    removed_files_guard.py --no-alert         the same without the phone alert
    removed_files_guard.py --learn FOLDER     learn the numbers of files on the removal list that lie in FOLDER
                                              (a folder of files, or a Git repository that has the contents)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import unquote

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ia_item_backup import DENYLIST, IMAGES, read_denylist  # noqa: E402

REPOSITORIES = {name: f"https://github.com/billbisco/{name}.git" for name in ("swccg-wiki", "swccg-wiki-files")}
STATE = Path("/var/lib/swccg-ops/removed-files-guard")
WORK = Path("/mnt/HC_Volume_107153504/work")
NOTIFY = "/usr/local/sbin/swccg-ntfy-send"
SKIP = {"thumb", "temp", "lockdir", "transcoded"}
INDEXES = {"files/INDEX.tsv", "files/USAGE.tsv", "files/DUPLICATES.tsv", "pages/INDEX.tsv"}
LEAST_FILES = 50_000       # in each repository, before there is a count to compare with
LEAST_PART = 0.9           # of the last count; fewer files means that the listing is not complete
CHUNK = 1 << 20


class Trouble(Exception):
    """The check could not be made. The text goes to the journal, so it names no file."""


def numbers(chunks, size: int) -> tuple[str, str, str]:
    """(SHA-1 as the wiki has it, number in Git, number in Git when the file is stored with LFS)"""
    plain, blob, large = hashlib.sha1(), hashlib.sha1(b"blob %d\0" % size), hashlib.sha256()
    for part in chunks:
        plain.update(part); blob.update(part); large.update(part)
    pointer = f"version https://git-lfs.github.com/spec/v1\noid sha256:{large.hexdigest()}\nsize {size}\n".encode()
    return plain.hexdigest(), blob.hexdigest(), hashlib.sha1(b"blob %d\0" % len(pointer) + pointer).hexdigest()


def pieces(stream, size: int):
    while size:
        part = stream.read(min(size, CHUNK))
        if not part:
            raise EOFError
        size -= len(part)
        yield part


def names_of(path: str) -> set[str]:
    """The file names that a path in a repository can stand for: "pages/File_A b.jpg.wiki" is "A_b.jpg"."""
    found = set()
    for base in {path.rsplit("/", 1)[-1], unquote(path).rsplit("/", 1)[-1]}:
        # A title that shares its file name with another one has 12 digits added (backup_projection.py)
        for name in (base, re.sub(r"(?:\.wiki)?(?:\.[0-9a-f]{12})?$", "", base)):
            name = re.sub(r"^(?:File|Image)[_: ]", "", name)
            found |= {key(name), key(name.split("!", 1)[-1])}
    return found


def markers(names: set[str]) -> set[str]:
    """The backup's records of a title are named after the title's SHA-256, and have the title inside."""
    return {hashlib.sha256(("File:" + name.replace("_", " ")).encode()).hexdigest() for name in names if key(name)}


def safe_name(title: str) -> str:
    """The same as in backup_projection.py, whose other parts this check does not need. A test compares them."""
    name = title.replace(" ", "_").replace(":", "_").replace("/", "_")
    return "".join(character for character in name if character not in '?*"<>|')


def key(name: str) -> str:
    name = safe_name(name.strip()).replace(" ", "_")
    return name[:1].upper() + name[1:]


class Table:
    """What is known about files: SHA-1 and Git numbers. A row stays when its file is gone; that is what it is for."""

    def __init__(self, folder: Path):
        folder.mkdir(parents=True, exist_ok=True)
        os.chmod(folder, 0o700)
        self.db = sqlite3.connect(folder / "numbers.sqlite")
        os.chmod(folder / "numbers.sqlite", 0o600)
        self.db.execute("create table if not exists number (sha1 text primary key, blob text, pointer text)")
        self.db.execute("create table if not exists read (path text primary key, mark text)")

    def add(self, row: tuple[str, str, str]) -> None:
        self.db.execute("insert or replace into number values (?,?,?)", row)

    def learn_folder(self, root: Path, only: set[str] | None = None, least: int = 0) -> tuple[int, int]:
        """Reads files that are new or changed since the last run. (files there, files read)"""
        seen = dict(self.db.execute("select path, mark from read")) if only is None else {}
        there = fresh = 0
        for folder, folders, files in os.walk(root, onerror=self._unreadable):
            if Path(folder) == root:
                folders[:] = [name for name in folders if name not in SKIP]
            for name in files:
                path = os.path.join(folder, name)
                try:
                    with open(path, "rb") as stream:
                        stat = os.fstat(stream.fileno())
                        there += 1
                        mark = f"{stat.st_size} {stat.st_mtime_ns} {stat.st_ino}"
                        if seen.get(path) == mark:
                            continue
                        row = numbers(pieces(stream, stat.st_size), stat.st_size)
                except (FileNotFoundError, EOFError):
                    continue        # deleted or changed while it was read; the next run sees it
                fresh += 1
                if only is None or row[0] in only:
                    self.add(row)
                if only is None:
                    self.db.execute("insert or replace into read values (?,?)", (path, mark))
                if fresh % 2000 == 0:
                    self.db.commit()
        if there < least:
            raise Trouble("the wiki's folder of images has far fewer files than before")
        self.db.commit()
        return there, fresh

    @staticmethod
    def _unreadable(error: OSError):
        raise Trouble("a folder of files cannot be read") from None

    def learn_repository(self, root: Path, only: set[str]) -> tuple[int, int]:
        """Every file that the Git repository holds, old commits too. Only rows of the removal list are kept."""
        there = 0
        with subprocess.Popen(["git", "-c", "safe.directory=*", "-C", str(root), "cat-file", "--batch-all-objects",
                               "--unordered", "--batch"], stdout=subprocess.PIPE, env=quiet_git()) as run:
            while head := run.stdout.readline():
                _, kind, size = head.split()
                if kind == b"blob":
                    there += 1
                    row = numbers(pieces(run.stdout, int(size)), int(size))
                    if row[0] in only:
                        self.add(row)
                else:
                    for _ in pieces(run.stdout, int(size)):
                        pass
                run.stdout.read(1)
        if run.returncode:
            raise Trouble("the repository to learn from cannot be read")
        self.db.commit()
        return there, there

    def of(self, sha1s: set[str]) -> dict[str, str]:
        """Git number -> SHA-1, for the files on the removal list that are known."""
        found = {}
        for sha1, blob, pointer in self.db.execute("select sha1, blob, pointer from number"):
            if sha1 in sha1s:
                found[blob] = found[pointer] = sha1
        return found


def quiet_git() -> dict[str, str]:
    return {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_NO_LAZY_FETCH": "1", "GIT_CONFIG_GLOBAL": "/dev/null"}


def public_files(address: str, work: Path):
    """(Git number, path, "") of each file that anybody can see now, then ("", index and row, cell) for each name in
    the lists of names that the backup keeps. Only the contents of those lists are fetched."""
    with tempfile.TemporaryDirectory(prefix="removed-files-guard-", dir=work) as folder:
        clone = ["git", "clone", "-q", "--bare", "--depth", "1", "--single-branch", "--branch", "main", "--no-tags",
                 "--filter=blob:none", address, folder + "/r.git"]
        if subprocess.run(clone, env=quiet_git(), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=1800).returncode:
            raise Trouble("a public repository could not be fetched")
        with subprocess.Popen(["git", "-C", folder + "/r.git", "ls-tree", "-r", "-z", "HEAD"], stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, env=quiet_git()) as run:
            rest, lists = b"", []
            while part := run.stdout.read(CHUNK):
                *lines, rest = (rest + part).split(b"\0")
                for line in lines:
                    facts, path = line.split(b"\t", 1)
                    path = path.decode("utf-8", "replace")
                    if path in INDEXES:
                        lists.append(path)
                    yield facts.split()[2].decode(), path, ""
        if run.returncode or rest:
            raise Trouble("the list of a public repository is not complete")
        for path in lists:
            shown = subprocess.run(["git", "-C", folder + "/r.git", "show", "HEAD:" + path], stdout=subprocess.PIPE,
                                   stderr=subprocess.DEVNULL, env={**quiet_git(), "GIT_NO_LAZY_FETCH": "0"}, timeout=600)
            if shown.returncode:
                raise Trouble("a list of names in a public repository cannot be read")
            for number, row in enumerate(shown.stdout.decode("utf-8", "replace").splitlines(), 1):
                for cell in re.split(r"[\t|]", row):
                    yield "", f"{path} row {number}: {row}", cell


def write_private(path: Path, text: str) -> None:
    new = path.with_suffix(".new")
    new.unlink(missing_ok=True)
    with os.fdopen(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as stream:
        stream.write(text)
    os.replace(new, path)


def removal_list(path: Path) -> tuple[set[str], set[str]]:
    try:
        sha1s, names = read_denylist(path)
    except (OSError, UnicodeDecodeError):
        raise Trouble("the removal list cannot be read") from None
    if not sha1s:
        raise Trouble("the removal list is empty")
    return sha1s, names


def check(options, table: Table) -> tuple[int, int, bool]:
    """How many public files are on the removal list: copies, places that only name one, and
    whether that is worth an alert. Every run compares all files with the whole list, so a new
    entry also finds a copy that was made long before it."""
    counts_file = options.state / "counts.json"
    last = json.loads(counts_file.read_text()) if counts_file.exists() else {}
    there, fresh = table.learn_folder(options.images, least=int(last.get("images", options.least) * LEAST_PART))
    sha1s, names = removal_list(options.denylist)      # after the folder, so that the newest entries count
    if len(sha1s) + len(names) < last.get("list", 0) * LEAST_PART:
        raise Trouble("the removal list is far shorter than before")
    listed = len(sha1s) + len(names)
    known, records, names = table.of(sha1s), markers(names), {key(name) for name in names}
    counts, found = {}, []
    for repository, address in options.repositories.items():
        files = 0
        rows = set()
        for blob, path, cell in public_files(address, options.work):
            if cell:
                if path not in rows and names & names_of(cell):
                    rows.add(path)
                    found.append((repository, path.replace("\t", " "), "row", ""))
                continue
            files += bool(blob)
            why = [word for word, hit in (("content", blob in known), ("name", bool(names & names_of(path))),
                                          ("record", path.rsplit("/", 1)[-1].split(".")[0] in records)) if hit]
            if blob and why:
                found.append((repository, path, "+".join(why), known.get(blob, "")))
        if files < last.get(repository, options.least) * LEAST_PART:
            raise Trouble("a public repository lists far fewer files than before")
        counts[repository] = files
    write_private(options.state / "found.tsv", "".join("\t".join(row).replace("\n", " ") + "\n" for row in found))
    unknown = len(sha1s - set(known.values()))
    print(f"compared {sum(counts.values())} public files with {len(sha1s)} removed files and {len(names)} names; "
          f"{fresh} new files of the wiki learned; {unknown} removed files can be found by name only")
    copies = sum("content" in row[2] for row in found)
    print(f"STILL PUBLIC: {copies} copies of removed files, {len(found) - copies} places with only the name of one"
          if found else "none is public")
    write_private(counts_file, json.dumps({**counts, "images": there, "list": listed, "named": len(found) - copies}))
    # A copy is reported every day until it is gone; places that only name a file when there are more than before.
    return copies, len(found) - copies, bool(copies or len(found) - copies > last.get("named", 0))


def alert(copies: int, mentions: int) -> None:
    text = (f"Public backup: {copies} copies of removed files, {mentions} places with only the name of one. "
            "Details on the server, for root only.")
    if subprocess.run([NOTIFY, "Removed files still public"], input=text.encode(), stdout=subprocess.DEVNULL,
                      stderr=subprocess.DEVNULL, timeout=60).returncode:
        raise Trouble("the phone alert could not be sent")


def main(arguments=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--state", type=Path, default=STATE)
    ap.add_argument("--work", type=Path, default=WORK)
    ap.add_argument("--images", type=Path, default=IMAGES)
    ap.add_argument("--denylist", type=Path, default=DENYLIST)
    ap.add_argument("--no-alert", action="store_true")
    ap.add_argument("--learn", type=Path, metavar="FOLDER")
    options = ap.parse_args(arguments)
    options.repositories, options.least = REPOSITORIES, LEAST_FILES
    os.umask(0o077)
    started = time.monotonic()
    table = None
    try:
        table = Table(options.state)
        if options.learn:
            sha1s, _ = removal_list(options.denylist)
            git = options.learn / ".git" if (options.learn / ".git").exists() else options.learn
            learn = table.learn_repository if (git / "objects").is_dir() else table.learn_folder
            there, _ = learn(options.learn, sha1s)
            print(f"{there} files read; {len(set(table.of(sha1s).values()))} of {len(sha1s)} removed files are known now")
            return 0
        *count, worth = check(options, table)
        if worth and not options.no_alert:
            alert(*count)
        return 0
    except Trouble as trouble:
        print(f"NOT CHECKED: {trouble}")
        return 1
    except Exception as error:      # a traceback could show a name
        print(f"NOT CHECKED: {type(error).__name__} at line {error.__traceback__.tb_lineno}")
        return 1
    finally:
        if table:
            table.db.close()
        print(f"{time.monotonic() - started:.0f} s")


if __name__ == "__main__":
    raise SystemExit(main())

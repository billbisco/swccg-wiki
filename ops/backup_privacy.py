"""What the public backup must never receive (swccg-guild/work#625).

Both backup repositories are public. Two root-only lists on the server decide:

* the removal list shared with the archive.org job (``sha1<TAB>file name``): files
  that were taken off the wiki, or the originals behind an obscured photograph;
* the hold list (one page title per line): pages and files of a removal that is
  still being worked on. Their tasks stay in the queue until the line is removed.

A third file holds the time of the last history rewrite of the two repositories. A
version that was already replaced and is older than that may hold text or a picture
the rewrite took out, so it is not published again. The nightly encrypted database
backup keeps every version.

A listed title or file never appears in a log, an issue record or the health
summary: only the number of withheld tasks does. A list that should exist and
cannot be read stops the run, because an empty list would publish everything.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

DENYLIST = Path(os.environ.get("IA_DENYLIST", "/etc/swccg-ops/ia-removal-denylist.tsv"))
HOLDLIST = Path(os.environ.get("BACKUP_HOLDLIST", "/etc/swccg-ops/backup-hold-titles.txt"))
REWRITTEN = Path(os.environ.get("BACKUP_LAST_REWRITE", "/opt/swccg-ops/history-rewrite/LAST_REWRITE_UTC"))


def normal(title: str) -> str:
    title = " ".join(title.replace("_", " ").split())
    space, colon, name = title.partition(":")
    if colon and space.lower() in {"file", "image"}:
        name = name.strip()
        return "File:" + name[:1].upper() + name[1:]
    return title[:1].upper() + title[1:]


class Withheld:
    files = None

    def __init__(self, sha1s=(), titles=(), rewritten_at=""):
        self.sha1s = frozenset(value.lower() for value in sha1s)
        self.rewritten_at = rewritten_at
        self.titles = frozenset(normal(title) for title in titles)

    @classmethod
    def load(cls, denylist: Path = DENYLIST, holdlist: Path = HOLDLIST, rewritten: Path = REWRITTEN) -> "Withheld":
        sha1s, titles = set(), set()
        for line in Path(denylist).read_text(encoding="utf-8").splitlines():
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            columns = line.split("\t")
            if re.fullmatch(r"[0-9a-fA-F]{40}", columns[0].strip()):
                sha1s.add(columns[0].strip())
            if len(columns) > 1 and columns[1].strip():
                titles.add("File:" + columns[1].strip())
        for line in Path(holdlist).read_text(encoding="utf-8").splitlines():
            if line.strip() and not line.lstrip().startswith("#"):
                titles.add(line.strip())
        moment = Path(rewritten).read_text(encoding="utf-8").strip()
        if not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", moment):
            raise ValueError("the time of the last history rewrite is unreadable")
        lists = cls(sha1s, titles, moment)
        lists.files = (denylist, holdlist, rewritten)
        return lists

    def again(self) -> "Withheld":
        """The lists as they are now. A run lasts 90 minutes; a removal must not wait for the next one."""
        return self.load(*self.files) if self.files else self

    def replaced_before_rewrite(self, timestamp: str | None, latest: bool) -> bool:
        return not latest and (timestamp or "") <= self.rewritten_at

    def title(self, title: str) -> bool:
        title = normal(title)
        if title in self.titles:
            return True
        # A page about a listed page (its talk page or a subpage) is withheld too.
        space, colon, rest = title.partition(":")
        subject = title
        if colon and space.lower() == "talk":
            subject = normal(rest)
        elif colon and space.lower().endswith(" talk"):
            subject = normal(space[:-5] + ":" + rest)
        return subject in self.titles or any(
            subject[:index] in self.titles for index, letter in enumerate(subject) if letter == "/")

    def sha1(self, value: str | None) -> bool:
        if not isinstance(value, str) or not self.sha1s:
            return False
        try:
            number = int(value, 16) if len(value) == 40 else int(value, 36)
        except ValueError:
            return False
        return f"{number:040x}" in self.sha1s

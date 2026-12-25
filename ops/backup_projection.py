"""Compatible latest-live flat mirrors, guarded against peer/history overwrite."""
from __future__ import annotations

import contextlib
import hashlib
import json
import os
import shutil
import tempfile
from pathlib import Path

from gitsync import repository_write_lock
from preservation_backups import payload_hashes, payload_reader
from preservation_contracts import canonical_bytes

MAX_TABLE_BYTES = 16 * 1024 * 1024
MAX_TABLE_ROWS = 250000


def table_lines(path):
    if not path.exists():
        return []
    with path.open("rb") as stream:
        raw = stream.read(MAX_TABLE_BYTES + 1)
    if len(raw) > MAX_TABLE_BYTES:
        raise ValueError("flat metadata table exceeds its explicit 16 MiB input budget")
    lines = raw.decode("utf-8").splitlines()
    if len(lines) > MAX_TABLE_ROWS:
        raise ValueError("flat metadata table exceeds its explicit row budget")
    return lines


def table_bytes(lines):
    checked = []
    for line in lines:
        if len(checked) == MAX_TABLE_ROWS:
            raise ValueError("updated flat metadata table exceeds its explicit row budget")
        checked.append(line)
    raw = ("\n".join(checked) + "\n").encode()
    if len(raw) > MAX_TABLE_BYTES:
        raise ValueError("updated flat metadata table exceeds its explicit byte budget")
    return raw


def safe_name(title):
    name = title.replace(" ", "_").replace(":", "_").replace("/", "_")
    return "".join(character for character in name if character not in '?*"<>|')


def fingerprint(path):
    return payload_hashes(path)["sha256"] if path.is_file() else None


def write_payload(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=".projection-", dir=path.parent)
    temporary = Path(name)
    try:
        with os.fdopen(fd, "wb") as output, payload_reader(payload) as source:
            shutil.copyfileobj(source, output, length=128 * 1024)
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


class Projection:
    def __init__(self, repository: Path, kind: str, *, guard=repository_write_lock):
        self.repository, self.kind, self.guard = repository, kind, guard
        self.prefix = "pages" if kind == "page" else "files"
        self.deferred_reason = None
        self._table = None  # rows of INDEX.tsv while a batch is open
        self._usage = None

    @contextlib.contextmanager
    def batch(self, *, save: bool):
        """Read the flat tables once for many titles; with save, write them once.

        Without a batch every title re-reads, re-sorts and rewrites the whole index.
        The caller holds the repository lock and only commits ``batch_paths``.
        """
        if self._table is not None:
            raise RuntimeError("projection batch is already open")
        self.batch_paths = []
        self._table = {}
        for row in self._read_index():
            self._table.setdefault(row[0], []).append(row)
        self._owners = {}
        for key, rows in self._table.items():
            for row in rows:
                self._owners.setdefault(self._relative(row[1]), []).append(key)
        self._usage, self._changed = None, False
        try:
            yield self
            if save and self._changed:
                write_payload(self.repository / self.prefix / "INDEX.tsv", self._index_bytes())
                self.batch_paths.append(self.prefix + "/INDEX.tsv")
            if save and self._usage is not None:
                write_payload(self.repository / "files/USAGE.tsv", table_bytes(sorted(self._usage)))
                self.batch_paths.append("files/USAGE.tsv")
        finally:
            self._table = self._usage = self._owners = None

    def _index_bytes(self):
        return table_bytes("\t".join(row) for row in sorted(row for rows in self._table.values() for row in rows))

    def _title_rows(self, key):
        if self._table is not None:
            return list(self._table.get(key, []))
        return [row for row in self._read_index() if row[0] == key]

    def _path_owners(self, relative):
        if self._table is not None:
            return list(self._owners.get(relative, []))
        return [row[0] for row in self._read_index() if self._relative(row[1]) == relative]

    def _relative(self, path):
        path = path.replace("\\", "/")
        return path if path.startswith(self.prefix + "/") else self.prefix + "/" + path

    def _read_index(self):
        path = self.repository / self.prefix / "INDEX.tsv"
        return [line.split("\t") for line in table_lines(path) if "\t" in line]

    def observe(self, title):
        """Capture a baseline before querying live text; no network under lock."""
        with self.guard(self.repository):
            key = title if self.kind == "page" else title.split(":", 1)[1]
            rows = self._title_rows(key)
            if rows:
                relative = self._relative(rows[0][1])
            else:
                relative = self.prefix + "/" + safe_name(key) + (".wiki" if self.kind == "page" else "")
                if (self.repository / relative).exists() or self._path_owners(relative):
                    # A sanitized-name collision must not overwrite another title.
                    relative += "." + hashlib.sha256(title.encode()).hexdigest()[:12]
            target = self.repository / relative
            if not target.resolve().is_relative_to(self.repository.resolve()) or ".." in Path(relative).parts:
                raise ValueError("flat index path escapes its backup repository")
            return {"title": title, "key": key, "relative": relative, "baseline": fingerprint(target),
                    "title_rows": rows, "path_owners": self._path_owners(relative)}

    def write(self, artifact, observed):
        """Call only in the existing Git callback and only for latest-live data."""
        self.deferred_reason = None
        target = self.repository / observed["relative"]
        if (self._title_rows(observed["key"]) != observed["title_rows"] or
                self._path_owners(observed["relative"]) != observed["path_owners"]):
            self.deferred_reason = "peer advanced the title index mapping or destination ownership during the Wiki query"
            return []
        if fingerprint(target) != observed["baseline"]:
            self.deferred_reason = "peer advanced the flat payload during the Wiki query"
            return []  # peer advanced during the public Wiki query; reconcile next run
        marker = self.repository / "preservation/projections" / (hashlib.sha256(observed["title"].encode()).hexdigest() + ".json")
        previous = json.loads(marker.read_text(encoding="utf-8")) if marker.exists() else {}
        subject = artifact.subject
        if previous.get("revision_id", 0) > subject.get("revision_id", 0):
            self.deferred_reason = "flat projection already records a newer revision"
            return []
        if previous.get("upload_timestamp", "") > subject.get("upload_timestamp", ""):
            self.deferred_reason = "flat projection already records a newer upload version"
            return []
        if self.kind == "page":
            new_row = [observed["key"], observed["relative"]]
        else:
            new_row = [observed["key"], observed["relative"].removeprefix("files/"),
                       artifact.provenance.get("mime", ""), str(subject["bytes"])]
        marker_bytes = canonical_bytes({**subject, "flat_path": observed["relative"]}) + b"\n"
        if self._table is not None:
            # The batch writes the shared table once, after its last title.
            write_payload(target, artifact.payload)
            write_payload(marker, marker_bytes)
            for row in observed["title_rows"]:
                self._owners[self._relative(row[1])].remove(observed["key"])
            self._table[observed["key"]] = [new_row]
            self._owners.setdefault(observed["relative"], []).append(observed["key"])
            self._changed = True
            return [observed["relative"], marker.relative_to(self.repository).as_posix()]
        rows = [row for row in self._read_index() if row[0] != observed["key"]] + [new_row]
        index = self.repository / self.prefix / "INDEX.tsv"
        # Preflight every bounded metadata result before replacing any payload.
        # An output-cap failure must leave both old and new targets untouched.
        index_bytes = table_bytes("\t".join(row) for row in sorted(rows))
        write_payload(target, artifact.payload)
        write_payload(index, index_bytes)
        write_payload(marker, marker_bytes)
        return [observed["relative"], self.prefix + "/INDEX.tsv", marker.relative_to(self.repository).as_posix()]

    def usage(self, title, rows):
        """Append public usage mappings as the compatible old dumper did."""
        path = self.repository / "files/USAGE.tsv"
        key = title.split(":", 1)[1]
        if self._table is not None:
            if self._usage is None:
                self._usage = set(table_lines(path))
            self._usage.update(key + "\t" + row["title"] for row in rows)
            return []
        existing = set(table_lines(path))
        existing.update(key + "\t" + row["title"] for row in rows)
        write_payload(path, table_bytes(sorted(existing)))
        return ["files/USAGE.tsv"]

"""Batched nightly backup: many exact versions per commit, push and readback (work#625).

The first version of the job made one commit, one push and two downloads for every
page or file version, about eight seconds each. It could not save more than about a
hundred tasks a night. Here a batch shares one commit, one push and one independent
readback; everything that is promised per version stays per version: the exact bytes,
its own receipt, its own durable task that ends only after the receipt.
"""
from __future__ import annotations

import contextlib
import hashlib
import io
import json
import shutil
import subprocess
import time
import urllib.parse
from dataclasses import dataclass, field
from pathlib import Path

from backup_privacy import Withheld
from backup_spool import BackupDeferred, DISK_RESERVE
from backup_versions import Producer, discover_changes, reconcile_inventory, utcnow
from gitsync import RepositoryBusy, git
from preservation_backups import (HIDDEN_FIELDS, UnavailablePublicVersion, _backup_url, independent_receipt,
                                  revision_artifact)
from preservation_contracts import object_id, validate_backup_receipt
from preservation_registry import atomic_json

API_REVISIONS = 50           # the API's limit of ids in one query
BATCH_VERSIONS = 2000        # versions in one commit
BATCH_BYTES = 128 * 1024 * 1024
PERSISTENT_ATTEMPTS = 3      # a task that failed this often is a real problem
FAILURES_TOLERATED = 25      # first-time failures in one run that are still ordinary


class NoTime(BackupDeferred):
    """The run used up its time or bytes. The task was not at fault."""


class TitleWithheld(BackupDeferred):
    """On the removal or hold list; stays queued, never named in public or in logs."""


class PublicVersionGone(BackupDeferred):
    """Deleted or hidden on the wiki since it was queued."""


class GitReadback:
    """Read committed files back from GitHub into a separate, empty repository.

    Nothing is shared with the clone that pushed: the content is what GitHub serves
    to anybody. One fetch brings the files of a whole batch.
    """

    def __init__(self, directory: Path, *, remote=lambda repository: repository + ".git"):
        self.directory, self.remote = Path(directory), remote
        shutil.rmtree(self.directory, ignore_errors=True)
        self.directory.mkdir(parents=True)

    def _git(self, repo: Path, *args, data: bytes | None = None) -> bytes:
        done = subprocess.run(["git", "-C", str(repo), *args], input=data, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, timeout=900)
        if done.returncode:
            raise OSError("readback git " + args[0] + " failed: " + done.stderr.decode("utf-8", "replace")[-300:])
        return done.stdout

    def _repo(self, repository: str) -> Path:
        repo = self.directory / (repository.rsplit("/", 1)[-1] + ".git")
        if not repo.exists():
            subprocess.run(["git", "init", "-q", "--bare", str(repo)], check=True)
            self._git(repo, "remote", "add", "origin", self.remote(repository))
            for name, value in (("remote.origin.promisor", "true"), ("remote.origin.partialclonefilter", "blob:none"),
                                ("gc.auto", "0"), ("maintenance.auto", "false")):
                self._git(repo, "config", name, value)
        return repo

    @contextlib.contextmanager
    def open(self, repository: str, commit: str, paths: list[str]):
        """Yield fetch(url) for exactly these paths at exactly this commit."""
        repo = self._repo(repository)
        self._git(repo, "fetch", "-q", "--depth=1", "--no-tags", "--filter=blob:none", "origin", commit)
        listing, wanted = {}, set(paths)
        for index in range(0, len(paths), 1000):
            for entry in self._git(repo, "ls-tree", "-z", commit, "--", *paths[index:index + 1000]).split(b"\0"):
                if entry:
                    meta, name = entry.split(b"\t", 1)
                    if name.decode() in wanted:
                        listing[name.decode()] = meta.split()[2].decode()
        oids = sorted(set(listing.values()))
        if oids:
            self._git(repo, "-c", "fetch.negotiationAlgorithm=noop", "fetch", "-q", "--no-tags",
                      "--no-write-fetch-head", "--recurse-submodules=no", "--filter=blob:none", "--stdin", "origin",
                      data=("\n".join(oids) + "\n").encode())
        reader = subprocess.Popen(["git", "-C", str(repo), "cat-file", "--batch"],
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        prefix = _backup_url({"kind": "git", "repository": repository, "commit": commit, "path": "x"})[:-1]

        def fetch(url: str):
            path = urllib.parse.unquote(url.removeprefix(prefix))
            if not url.startswith(prefix) or path not in listing:
                raise ValueError("committed backup file is absent from the remote repository")
            reader.stdin.write(listing[path].encode() + b"\n")
            reader.stdin.flush()
            header = reader.stdout.readline().split()
            if len(header) != 3 or header[1] != b"blob":
                raise ValueError("remote backup object is unreadable")
            content = reader.stdout.read(int(header[2]))
            reader.stdout.read(1)
            return io.BytesIO(content)

        try:
            yield fetch
        finally:
            reader.stdin.close()
            reader.wait(timeout=60)
            reader.stdout.close()


@dataclass
class Save:
    artifact: object
    observed: dict | None = None      # flat mirror position, for the latest version only
    latest: bool = False
    receipt: dict | None = None
    known: bool = False
    deferred: str | None = None
    altered: bool = False             # the public copy was changed on purpose; leave it


@dataclass
class Prepared:
    key: str
    task: dict
    saves: list = field(default_factory=list)
    usage: list | None = None         # [(file title, rows)]
    carry_on: dict | None = None      # API continuation of a long history
    skipped: int = 0                  # hidden or withheld versions inside this task


class BatchProducer(Producer):
    def __init__(self, *args, withheld: Withheld, git_readback=None, batch=500, registrations=30, **kwargs):
        super().__init__(*args, **kwargs)
        self.withheld = withheld
        self.batch = batch
        self.registrations = registrations
        self.git_readback = git_readback or GitReadback(self.inbox.directory.parent / "readback")
        self.later = self.inbox.directory / "registration-later"
        self.later.mkdir(parents=True, exist_ok=True)
        self._cached = {}

    # -- reading -----------------------------------------------------------------
    def _guard_title(self, title: str) -> None:
        if self.withheld.title(title):
            raise TitleWithheld("withheld from the public backup")

    def _prefetch(self, tasks) -> None:
        """Fifty exact revisions per wiki request instead of one."""
        self._cached = {}
        ids = sorted({task["revision_id"] for _, task in tasks if task["kind"] == "revision"})
        for index in range(0, len(ids), API_REVISIONS):
            if time.monotonic() >= self.deadline:
                return
            try:
                data = self.api({"action": "query", "prop": "revisions|info", "rvslots": "main",
                                 "rvprop": "ids|timestamp|sha1|content|contentmodel",
                                 "revids": "|".join(map(str, ids[index:index + API_REVISIONS]))})
            except Exception:  # noqa: BLE001 - each task then asks alone and reports its own error
                continue
            for bad in data.get("query", {}).get("badrevids", {}):
                self._cached[int(bad)] = {"query": {"badrevids": {str(bad): {}}}}
            for page in data.get("query", {}).get("pages", []):
                for revision in page.get("revisions", []):
                    self._cached[revision["revid"]] = {"query": {"pages": [{**page, "revisions": [revision]}]}}

    def _prepare_pages(self, item: Prepared, observed) -> dict | None:
        task = item.task
        query = {"action": "query", "prop": "revisions|info", "rvslots": "main",
                 "rvprop": "ids|timestamp|sha1|content|contentmodel"}
        if task["kind"] == "revision":
            data = self._cached.get(task["revision_id"]) or self.api({**query, "revids": str(task["revision_id"])})
        else:
            data = self.api({**query, "rvlimit": 10, "titles": task["title"], **task.get("continue", {})})
        if data.get("query", {}).get("badrevids"):
            raise PublicVersionGone("exact revision is no longer publicly available")
        pages = data.get("query", {}).get("pages", [])
        if (task["kind"] == "page_history" and len(pages) == 1
                and pages[0].get("missing") is True and not pages[0].get("invalid")):
            return self._unavailable_title(item.key, task, pages[0], data)
        for page in pages:
            if page.get("missing") or page.get("invalid"):
                raise PublicVersionGone("public title is missing; historical backups retained")
            self._guard_title(page["title"])  # it may have been moved since it was queued
            for revision in page.get("revisions", []):
                latest = page.get("lastrevid") == revision["revid"]
                if self.withheld.replaced_before_rewrite(revision.get("timestamp"), latest):
                    item.skipped += 1
                    continue
                try:
                    artifact = revision_artifact(page, revision)
                except UnavailablePublicVersion:
                    item.skipped += 1  # one hidden revision must not block its neighbours
                    continue
                item.saves.append(Save(artifact, observed if latest and observed and page["title"] == observed["title"]
                                       else None, latest))
        if not item.saves and not item.skipped:
            raise BackupDeferred("no eligible public revision returned")
        item.carry_on = data.get("continue")
        return None

    def _prepare_file(self, item: Prepared, observed) -> None:
        task = item.task
        data = self.api({"action": "query", "titles": task["title"], "prop": "imageinfo",
                         "iiprop": "timestamp|url|size|mime|sha1|user", "iilimit": 5, **task.get("continue", {})})
        for page in data.get("query", {}).get("pages", []):
            self._guard_title(page["title"])
            if not page.get("imageinfo"):
                raise PublicVersionGone("public original/version metadata is unavailable")
            for index, info in enumerate(page["imageinfo"]):
                latest = index == 0 and not task.get("continue", {}).get("iicontinue")
                if (HIDDEN_FIELDS.intersection(info) or not info.get("url") or self.withheld.sha1(info.get("sha1"))
                        or self.withheld.replaced_before_rewrite(info.get("timestamp"), latest)):
                    item.skipped += 1
                    continue
                self._check_time()
                if type(info.get("size")) is int and self.processed_bytes + info["size"] > self.max_run_bytes:
                    raise NoTime("byte budget of this run is used up")
                projection = observed if latest and observed and page["title"] == observed["title"] else None
                artifact = self.spool.file(page["title"], info, require_payload=projection is not None,
                                           deadline=self.deadline)
                self.processed_bytes += info["size"]
                item.saves.append(Save(artifact, projection, latest))
        item.carry_on = data.get("continue")

    def _prepare_usage(self, item: Prepared) -> None:
        data = self.api({"action": "query", "titles": item.task["title"], "prop": "fileusage",
                         "fulimit": 50, **item.task.get("continue", {})})
        item.usage = []
        for page in data.get("query", {}).get("pages", []):
            if page.get("missing"):
                raise PublicVersionGone("file usage title is no longer public")
            item.usage.append((page["title"], [row for row in page.get("fileusage", [])
                                               if not self.withheld.title(row["title"])]))
        item.carry_on = data.get("continue")

    def _check_time(self):
        if time.monotonic() >= self.deadline:
            raise NoTime("time of this run is used up")

    def _prepare(self, key, task, observed) -> Prepared | None:
        self._check_time()
        self._guard_title(task["title"])
        item = Prepared(key, task)
        if task["kind"] in ("revision", "page_history"):
            if self._prepare_pages(item, observed) is not None:
                return None  # retired: the title is gone and that was recorded
        elif task["kind"] == "file_history":
            self._prepare_file(item, observed)
        elif task["kind"] == "file_usage":
            self._prepare_usage(item)
        else:
            raise ValueError("unknown backup task kind")
        for save in item.saves:
            receipt = self.spool.receipt(save.artifact.subject)
            if receipt is not None and not validate_backup_receipt(receipt, save.artifact.subject):
                save.receipt, save.known = receipt, True
            if save.observed or not save.known:
                save.artifact = self.spool.save_artifact(save.artifact)
        return item

    # -- writing -----------------------------------------------------------------
    def _commit(self, repository: Path, items: list) -> None:
        projector = self.projections.get(repository)
        saves = [save for item in items for save in item.saves if save.observed or not save.known]
        usages = [row for item in items for row in item.usage or []]
        if not saves and not usages:
            return
        need = sum(save.artifact.subject["bytes"] for save in saves) * 2 + DISK_RESERVE
        if shutil.disk_usage(repository).free < need:
            raise OSError("Git backup volume reserve reached")

        def write():
            paths = []
            self._mark_altered(repository, saves)
            self.withheld = self.withheld.again()
            for save in saves:  # listed while this batch was being prepared
                save.altered |= (self.withheld.title(save.artifact.subject["title"])
                                 or self.withheld.sha1(save.artifact.provenance.get("sha1")))
            with projector.batch(save=True) if projector else contextlib.nullcontext():
                for save in saves:
                    if save.altered:
                        continue
                    paths += save.artifact.write(repository)
                    if save.observed:
                        paths += projector.write(save.artifact, save.observed)
                        save.deferred = projector.deferred_reason
                for title, rows in usages:
                    if not self.withheld.title(title):
                        projector.usage(title, [row for row in rows if not self.withheld.title(row["title"])])
            return paths + (projector.batch_paths if projector else [])

        for attempt in range(3):
            try:
                self.commit(repository, [], f"nightly backup: {len(saves)} exact public versions", write)
                break
            except RepositoryBusy:
                if attempt == 2:
                    raise
                time.sleep(1)
        fresh = [save for save in saves if not save.known and not save.altered]
        if not fresh:
            return
        commit = self.remote_head(repository)
        name = "https://github.com/billbisco/" + ("swccg-wiki" if repository == self.pages_repo else "swccg-wiki-files")
        paths = sorted({path for save in fresh for path in (save.artifact.payload_path, save.artifact.metadata_path)})
        with self.git_readback.open(name, commit, paths) as fetch:
            for save in fresh:
                metadata = save.artifact.metadata_bytes()
                storage = {"kind": "git", "repository": name, "commit": commit, "path": save.artifact.payload_path,
                           "metadata_path": save.artifact.metadata_path, "metadata_bytes": len(metadata),
                           "metadata_sha256": hashlib.sha256(metadata).hexdigest()}
                save.receipt = independent_receipt(save.artifact.subject, storage, fetch=fetch)
                self.spool.record_receipt(save.receipt)
        last = fresh[-1]
        atomic_json(self.spool.directory / "backup-progress.json",
                    {"last_actual_verified_backup_at": last.receipt["verification"]["verified_at"],
                     "subject": last.artifact.subject, "storage": last.receipt["storage"]})

    @staticmethod
    def _mark_altered(repository: Path, saves: list) -> None:
        """This clone holds no old contents, so ask Git before writing.

        A privacy rewrite changes a stored copy but keeps its name. Writing the original
        again would publish what was taken out.
        """
        wanted = {}
        for save in saves:
            save.altered = False
            for path, content in ((save.artifact.payload_path, save.artifact.payload),
                                  (save.artifact.metadata_path, save.artifact.metadata_bytes())):
                raw = content.read_bytes() if isinstance(content, Path) else content
                oid = hashlib.sha1(b"blob %d\0" % len(raw) + raw).hexdigest()
                wanted.setdefault(path, []).append((oid, save))
        paths = sorted(wanted)
        for index in range(0, len(paths), 1000):
            listing = git(repository, "ls-tree", "-z", "HEAD", "--", *paths[index:index + 1000], capture=True).stdout
            for entry in filter(None, listing.split("\0")):
                meta, path = entry.split("\t", 1)
                for oid, save in wanted[path]:
                    save.altered |= meta.split()[2] != oid

    def _registration(self, save: Save):
        """The archive queue keeps its nightly pace; the rest waits its turn on disk."""
        if self.registry is None:
            return None
        if self.registrations > 0:
            self.registrations -= 1
            return self._register_file(save.artifact, save.receipt)
        atomic_json(self.later / (object_id(save.artifact.subject) + ".json"),
                    {"subject": save.artifact.subject, "provenance": save.artifact.provenance})
        return {"state": "registration_later"}

    def _register_later(self) -> int:
        from preservation_backups import Artifact
        for path in sorted(self.later.glob("*.json"), key=lambda entry: entry.stat().st_mtime):
            if self.registrations <= 0 or time.monotonic() >= self.deadline:
                break
            row = json.loads(path.read_text(encoding="utf-8"))
            if self.withheld.title(row["subject"]["title"]) or self.withheld.sha1(row["provenance"].get("sha1")):
                continue
            self.registrations -= 1
            with contextlib.suppress(BackupDeferred):
                self._register_file(Artifact(row["subject"], b"", row["provenance"]),
                                    self.spool.receipt(row["subject"]))
            path.unlink()
        return sum(1 for _ in self.later.glob("*.json"))

    def _finish(self, item: Prepared) -> None:
        versions = []
        for save in item.saves:
            if save.altered:
                item.skipped += 1
                if isinstance(save.artifact.payload, Path):
                    save.artifact.payload.unlink(missing_ok=True)
                continue
            row = {"subject": save.artifact.subject, "storage": save.receipt["storage"]}
            if save.artifact.subject["kind"] == "wiki_file_version":
                row["registration"] = self._registration(save)
            elif save.latest:
                # The sources a page cites today; an edit that was replaced has none of its own to follow.
                self._mark_source_inventory(save.artifact, save.receipt)
            versions.append(row)
            if isinstance(save.artifact.payload, Path):
                self.spool.release(save.artifact)
            if save.deferred:
                kind = "file_history" if row["subject"]["kind"] == "wiki_file_version" else "page_history"
                key = self.inbox.add({"kind": kind, "title": row["subject"]["title"], "projection_retry": time.time_ns()})
                self.inbox.issue(key, save.deferred)
        if item.task["kind"] == "file_history" and not item.task.get("continue"):
            self.inbox.add({**item.task, "kind": "file_usage"})
        if item.carry_on:
            self.inbox.add({**item.task, "continue": item.carry_on})
        evidence = {"state": "independently_backed_up", "versions": versions, "completed_at": utcnow()}
        if item.skipped:
            evidence["versions_not_public"] = item.skipped
            if not versions:
                evidence["state"] = "public_version_unavailable"
        self.inbox.complete(item.key, evidence)

    # -- one run -----------------------------------------------------------------
    def _next_batch(self, source, held: list) -> list:
        """Different titles only: two versions of one title would fight over its flat copy."""
        chosen, titles, waiting = [], set(), []
        def take(entry):
            if entry[1]["title"] in titles:
                waiting.append(entry)
            else:
                titles.add(entry[1]["title"])
                chosen.append(entry)
        for entry in held:
            take(entry) if len(chosen) < self.batch else waiting.append(entry)
        while len(chosen) < self.batch and len(waiting) < 20 * self.batch:
            entry = next(source, None)
            if entry is None:
                break
            take(entry)
        held[:] = waiting
        return chosen

    def newest_first(self):
        """Files first (few other copies), then edits from the newest, then old histories."""
        seen = set()
        for key, task in self.inbox.newest_events("file_history", limit=10**6):
            seen.add(key)
            yield key, task
        edits = iter(self.inbox.newest_events("revision", limit=10**6))
        rest = {kind: iter(self.inbox.pending(kind, due_only=True)) for kind in ("file_usage", "file_history", "page_history")}
        while edits or rest:
            for _ in range(8):
                entry = next(edits, None) if edits else None
                if entry is None:
                    edits = None
                    break
                yield entry
            for kind in list(rest):
                entry = next(rest[kind], None)
                if entry is None:
                    del rest[kind]
                elif entry[0] not in seen:
                    yield entry

    def _run_batch(self, chosen, tally) -> None:
        ready = {}
        with contextlib.ExitStack() as stack:
            observed = {}
            for repository, projector in self.projections.items():
                stack.enter_context(projector.batch(save=False))
                kinds = ("revision", "page_history") if repository == self.pages_repo else ("file_history",)
                with projector.guard(repository):
                    quiet, projector.guard = projector.guard, lambda _repo: contextlib.nullcontext()
                    try:
                        for key, task in chosen:
                            if task["kind"] in kinds and not self.withheld.title(task["title"]):
                                observed[key] = projector.observe(task["title"])
                    finally:
                        projector.guard = quiet
            self._prefetch([entry for entry in chosen if not self.withheld.title(entry[1]["title"])])
            versions, size = 0, 0
            for key, task in chosen:
                if versions >= BATCH_VERSIONS or size >= BATCH_BYTES:
                    tally["again"].append((key, task))
                    continue
                try:
                    item = self._prepare(key, task, observed.get(key))
                    if item is None:
                        tally["completed"] += 1
                        tally["titles_gone"] += 1
                        continue
                    versions += len(item.saves)
                    size += sum(save.artifact.subject["bytes"] for save in item.saves)
                    repository = self.pages_repo if task["kind"] in ("revision", "page_history") else self.files_repo
                    ready.setdefault(repository, []).append(item)
                except Exception as error:  # noqa: BLE001 - one bad item never stops the others
                    self._failed(key, error, tally)
        for repository, items in ready.items():
            try:
                self._commit(repository, items)
            except Exception as error:  # noqa: BLE001 - nothing is completed; every task stays queued
                tally["batches_failed"].append(type(error).__name__ + ": " + str(error)[:200])
                continue
            for item in items:
                try:
                    self._finish(item)
                    tally["completed"] += 1
                    tally["versions"] += sum(not save.altered for save in item.saves)
                    tally["versions_not_public"] += item.skipped
                except Exception as error:  # noqa: BLE001
                    self._failed(item.key, error, tally)

    def _failed(self, key, error, tally) -> None:
        if isinstance(error, NoTime) or (isinstance(error, BackupDeferred) and time.monotonic() >= self.deadline):
            return  # not the task's fault: no failure and no waiting period
        if isinstance(error, TitleWithheld):
            self.inbox.issue(key, "withheld")
            tally["withheld"] += 1
            return
        self.inbox.issue(key, type(error).__name__ + ": " + str(error))
        if isinstance(error, (PublicVersionGone, UnavailablePublicVersion)):
            tally["gone"] += 1
            return
        attempts = json.loads((self.inbox.directory / "issues" / (key + ".json")).read_text())["attempts"]
        tally["failed"].append({"task": key, "reason": type(error).__name__, "attempts": attempts})

    def run(self, *, since=None, task_limit=100000, seconds=5400, discovery_seconds=1200, previous=None) -> dict:
        started = time.monotonic()
        self.deadline = started + seconds
        discovery_failures, scan = [], {}
        for name, discover in (
                ("recentchanges", lambda: discover_changes(self.api, self.inbox, since=since, max_pages=1000,
                                                           deadline=started + min(discovery_seconds, seconds / 2))),
                ("inventory", lambda: reconcile_inventory(self.api, self.inbox))):
            try:
                state = discover()
                if name == "recentchanges":
                    scan = state
            except Exception as error:  # noqa: BLE001
                discovery_failures.append({"source": name, "reason": type(error).__name__})
                atomic_json(self.inbox.directory / (name + "-failure.json"),
                            {"state": "needs_reconciliation", "reason": type(error).__name__ + ": " + str(error),
                             "observed_at": utcnow(), "continuation": "retry on the next run; cursors were not advanced"})
        tally = {"completed": 0, "titles_gone": 0, "versions": 0, "versions_not_public": 0, "withheld": 0, "gone": 0,
                 "failed": [], "batches_failed": [], "again": []}
        source, held, offered, at_restart = self.newest_first(), [], 0, 0
        while time.monotonic() < self.deadline and offered < task_limit and self.processed_bytes < self.max_run_bytes:
            held[:0], tally["again"] = tally["again"], []
            chosen = self._next_batch(source, held)
            if not chosen:
                if tally["completed"] == at_restart:
                    break
                # Finished tasks can leave follow-ups: file usage, the rest of a long history.
                source, at_restart = self.newest_first(), tally["completed"]
                continue
            before = tally["completed"]
            self.withheld = self.withheld.again()  # unreadable now: the run ends here, nothing more is sent
            self._run_batch(chosen, tally)
            offered += len(chosen) - len(tally["again"])
            if len(tally["batches_failed"]) >= 3 and tally["completed"] == before:
                break  # GitHub or the disk is the problem; do not hammer it
        later = self._register_later()
        # The citation list has its own small time slot; it used to get none on a full night.
        source_status = self.source_consumer.run() if self.source_consumer else {}
        counts = self.inbox.health_counts(scan_limit=2_000_000, seconds=120)
        last = self.spool.directory / "backup-progress.json"
        status = {"completed_tasks": tally["completed"], "versions_saved": tally["versions"],
                  "unavailable_public_title_tasks": tally["titles_gone"],
                  "versions_not_public": tally["versions_not_public"], "tasks_gone_from_wiki": tally["gone"],
                  "tasks_withheld_this_run": tally["withheld"], "failed_tasks": tally["failed"][:50],
                  "failed_task_count": len(tally["failed"]), "failed_batches": tally["batches_failed"][:5],
                  "discovery_failures": discovery_failures, "discovery_complete": bool(scan) and not scan.get("scan"),
                  "registrations_waiting": later, "bytes_processed": self.processed_bytes,
                  "seconds": int(time.monotonic() - started),
                  **self.pending_source_inventory(), **counts, **source_status,
                  "last_actual_verified_backup_at":
                      json.loads(last.read_text(encoding="utf-8"))["last_actual_verified_backup_at"] if last.exists() else None,
                  "pending": counts["pending_task_count"] > 0 or counts["task_count_partial"],
                  "archive_submitted": False, "observed_at": utcnow()}
        status.update(health(status, previous or {}))
        atomic_json(self.inbox.directory / "health.json", status)
        return status


def health(status: dict, previous: dict) -> dict:
    """Name real problems only. Waiting work, hidden revisions and a used-up night are not failures."""
    grows = 0
    if status["discovery_complete"] and previous.get("discovery_complete"):
        if status["pending_task_count"] > previous.get("pending_task_count", 0) + 500:
            grows = previous.get("nights_growing", 0) + 1
    problems = []
    if status["discovery_failures"]:
        problems.append("the list of wiki changes could not be read")
    if status["failed_batches"]:
        problems.append("a batch could not be committed, pushed or read back")
    persistent = sum(row["attempts"] >= PERSISTENT_ATTEMPTS for row in status["failed_tasks"])
    if persistent:
        problems.append(f"{persistent} tasks failed {PERSISTENT_ATTEMPTS} times or more")
    if status["failed_task_count"] > FAILURES_TOLERATED:
        problems.append(f"{status['failed_task_count']} tasks failed in one run")
    if grows >= 3:
        problems.append("the queue has grown three runs in a row")
    return {"problems": problems, "nights_growing": grows}

"""Bounded registry adapter called inside the existing Wayback owner.

No capture submission endpoint or executable entry point lives here. The worker
keeps its one Control lock, accepted-job journal, provider circuit and timer.
"""
from __future__ import annotations

import hashlib
import http.client
import json
import os
import shutil
import time
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path

from preservation_backups import independent_receipt, payload_hashes
from preservation_contracts import (canonical_bytes, registration_object_id, registration_job_id,
                                    validate_backup_receipt)
from preservation_registry import (SERVER_OWNER, advance_readiness, atomic_json,
                                   iter_records, object_state, source_receipt)
from preservation_owner_receipts import load_event, store_event
from wayback_control import Paused
from preservation_suppression import suppressed_source, suppressed_url
from preservation_native import NATIVE_REPRESENTATION, validate_native_mirror, validate_native_payload
import preservation_github
from preservation_github import GITHUB_REPRESENTATION

PUBLIC_STAGE_BUDGET = 32 * 1024 * 1024
STAGE_SCAN_LIMIT = 50000
DISK_RESERVE = 2 * 1024 * 1024 * 1024
DEFAULT_WORK = Path("/mnt/HC_Volume_107153504/work/swccg-preservation-owner")
# archive.org observations (replay id_ + CDX in strict_check + id_ fetch) per
# run, prepare and finish together (#1375 review). WAYBACK_OWNER_OBSERVE_MAX.
DEFAULT_OBSERVE_MAX = 10
DEFAULT_OBSERVE_GAP_S = 4.0   # used when the worker has no VERIFY_GAP_S
OBSERVE_STATUSES = {"verified", "ok", "unverified", "failed", "retry"}
# One site under two spellings: wiki.swccg.com redirects to swccg.com/wiki, so
# Save Page Now files a wiki.swccg.com target under its swccg.com/wiki URL (#1359).
SAME_SITE = (("https://wiki.swccg.com/", "https://swccg.com/wiki/"),)
ADOPT_MAX = 2000  # worker proofs adopted per run (local reads only, no archive.org request)


def _sha256_file(path):
    h, size = hashlib.sha256(), 0
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
            size += len(chunk)
    return h.hexdigest(), size


def same_site_url(url):
    for alias, canonical in SAME_SITE:
        if url.startswith(alias):
            return canonical + url[len(alias):]
    return url


def same_capture_target(original, url):
    return original == url or same_site_url(original) == same_site_url(url)


def _env_observe_max() -> int:
    try:
        value = int(os.environ.get("WAYBACK_OWNER_OBSERVE_MAX") or DEFAULT_OBSERVE_MAX)
    except ValueError:
        return DEFAULT_OBSERVE_MAX
    return value if value >= 0 else DEFAULT_OBSERVE_MAX


def load_allowed_objects(registry: Path) -> set[str]:
    """Read an explicitly installed owner approval, never the global inbox."""
    path = registry / "approved-objects.json"
    if not path.exists():
        return set()
    with path.open("rb") as stream:
        raw = stream.read(1024 * 1024 + 1)
    if len(raw) > 1024 * 1024:
        raise ValueError("owner cohort approval exceeds its metadata budget")
    document = json.loads(raw)
    if document.get("schema_version") != 1 or document.get("owner") != SERVER_OWNER or not document.get("approval_scope"):
        raise ValueError("exact owner cohort approval is required")
    objects = document.get("object_ids")
    if not isinstance(objects, list) or len(objects) > 5000 or any(not isinstance(item, str) or len(item) != 64 or any(c not in "0123456789abcdef" for c in item) for item in objects):
        raise ValueError("approved cohort must list exact object identities")
    return set(objects)


class OwnerAdapter:
    def __init__(self, worker, repository: Path, control, allowed_objects: set[str], *,
                 work=DEFAULT_WORK,
                 stage_budget=PUBLIC_STAGE_BUDGET, limit=2, readback=independent_receipt,
                 finish_limit=None, prepare_seconds=None, observe_max=None,
                 priority=None, priority_limit=0):
        # limit: promotion attempts per prepare() (the worker sizes it from the
        # queue buffer, #1375). finish_limit: verification checks per finish();
        # it defaults to limit so a bare adapter keeps its historic behavior.
        # prepare_seconds: optional time budget for the promotion loop.
        # observe_max: archive.org observations per run (prepare + finish),
        # spaced by the worker's VERIFY_GAP_S; jobs needing one beyond it are
        # skipped without using the promotion cap (#1375 review).
        self.worker, self.repository, self.control = worker, repository, control
        if getattr(worker, "ACTIVE_CONTROL", None) is not control or not getattr(control, "lock", None) or control.lock.closed:
            raise PermissionError("adapter requires the existing active Control owner; no client-local owner claim")
        self.registry = control.directory / "registry"
        self.allowed = frozenset(allowed_objects)
        if len(self.allowed) > 5000:
            raise ValueError("approved cohort exceeds its explicit mapping budget")
        self.work, self.stage_budget, self.limit = Path(work), stage_budget, limit
        self.finish_limit = limit if finish_limit is None else finish_limit
        self.prepare_seconds = prepare_seconds
        # Batched queue appends (#1375): one commit_and_push per prepare().
        self._queued_urls = []
        self._queued_events = []
        self._queued_deltas = {}
        self._queued_units = 0
        self.readback = readback
        self.observations = []
        self.last_capture_observation = None
        self.last_stage_bytes = 0
        self.replay_deferred = False
        self.canary_only = False
        self._queue_cache = None
        self.finish_adopted = 0
        self.prepare_adopted = 0
        self.observe_left = _env_observe_max() if observe_max is None else max(0, int(observe_max))
        self.observe_gap = float(getattr(worker, "VERIFY_GAP_S", DEFAULT_OBSERVE_GAP_S))
        self.observations_made = 0
        self.observe_skipped = 0
        self.finish_checked = 0
        self._last_observe_at = None
        # #1359 D: priority lane. Objects listed in `priority` (in lane order) may
        # use up to priority_limit promotion attempts per run on top of `limit`,
        # so launch-critical and starved approvals are staged and queued even
        # while the queue buffer holds ordinary promotion at 0.
        self.priority = [oid for oid in (priority or []) if oid in self.allowed]
        self.priority_limit = max(0, int(priority_limit or 0))
        self.priority_attempted = 0
        self.staged_count = 0

    def healthy(self):
        return self.control.state.get("mode") == "healthy"

    def canary_window(self):
        """Half-open, cooldown over, no canary in flight: the worker needs one
        fresh URL to probe with. Without it, an empty queue keeps the circuit
        half-open forever, because only a verified canary closes it and only
        promotion refills the queue (deadlock of 5-7 Dec 2026, #1359)."""
        state = self.control.state
        return (state.get("mode") == "half_open" and not state.get("probe_url") and
                not self._cooling_down())

    def _may_prepare(self):
        return self.healthy() or self.canary_window()

    def _cooling_down(self):
        state = self.control.state
        clock = getattr(self.control, "clock", time.time)
        try:
            return float(state.get("next_attempt", 0) or 0) > clock()
        except (TypeError, ValueError):
            return True

    def _observe_available(self):
        """May this run still ask archive.org about an existing capture?"""
        return (self.observe_left > 0 and not self.replay_deferred and self.healthy() and
                not self._cooling_down())

    @staticmethod
    def _needs_observe(legacy):
        return bool(legacy.get("capture")) and bool(
            (legacy.get("job_id") and legacy.get("status") == "pending") or
            legacy.get("status") in OBSERVE_STATUSES)

    def _observe_slot(self):
        """Spend one observation and keep VERIFY_GAP_S since the previous one."""
        if self._last_observe_at is not None:
            wait = self._last_observe_at + self.observe_gap - time.monotonic()
            if wait > 0:
                time.sleep(wait)
        self.observe_left -= 1
        self.observations_made += 1
        self._last_observe_at = time.monotonic()

    @staticmethod
    def _throttled(error):
        """Replay/CDX HTTP 429 seen through strict_check (VerifyRetry message)."""
        return "HTTP 429" in str(error)

    def _archive_pushback(self, error=None, status=None):
        """archive.org refused or throttled an observation: no further
        archive.org call from this adapter this run, and the worker's shared
        cooldown is recorded (raises Paused, #1375 review)."""
        self.replay_deferred = True
        if status == 429 or (error is not None and self._throttled(error)):
            wait = getattr(self.control, "capacity_wait", None)
            if wait is not None:
                wait("replay_throttled")
            return
        hook = getattr(self.worker, "provider_refused", None)
        if hook is not None and error is not None:
            hook(self.control, error)

    def _replay_unavailable(self, error):
        """Transient archive.org replay/index trouble, not a finding about the source."""
        retry = getattr(self.worker, "VerifyRetry", None)
        return (isinstance(error, (OSError, http.client.HTTPException)) or
                (retry is not None and isinstance(error, retry)))

    def _eligible(self, entry):
        request = entry["request"]
        key = registration_object_id(request["subject"], request["source"])
        if suppressed_source(self.registry, request["source"]):
            return False
        # Registration owner names the client's continuation owner. Capture
        # authority is the active Control lock plus the exact approved cohort.
        adopted = load_event(self.registry, request["source"], object_id=key,
                             request_id=entry["request_id"], subject=request["subject"])
        if adopted and adopted.get("adoption") and adopted.get("state") == "verified":
            return False
        return (key in self.allowed and
                object_state(request) in {"ready", "awaiting_stage"})

    def _outside_first(self, ordered):
        """#1515: promote outside sources before our own wiki,
        and leave out our own files whose archive.org item copy is verified
        (that copy is their archive.org backup, #1375 D2; archiving.md: do not
        queue wiki uploads for Wayback). The cursor rotation holds within a group."""
        own = getattr(self.worker, "own_wiki_url", None)
        covered_for = getattr(self.worker, "item_copy_covered", None)
        keys_for = getattr(self.worker, "ia_covered_keys", None)
        if own is None:
            return ordered
        try:
            covered = covered_for(keys_for()) if covered_for and keys_for else (lambda url: False)
        except Exception:  # noqa: BLE001 - a bad ledger never stops promotion
            covered = lambda url: False  # noqa: E731
        outside, mine, skipped = [], [], 0
        for key, group in ordered:
            url = group["entry"]["request"]["source"].get("url") or ""
            if own(url) and covered(url):
                # Our own wiki file: the item copy is its backup. A swccg.com
                # snapshot is outside content and still needs its Wayback capture
                # for citations (its item copy is a backup only), so it is promoted.
                skipped += 1
            elif own(url):
                mine.append((key, group))
            else:
                outside.append((key, group))
        self.promotion_skipped_item_copy = skipped
        return outside + mine

    def _groups(self):
        groups = {}
        for entry in iter_records(self.registry, object_ids=self.allowed):
            if self._eligible(entry):
                request = entry["request"]
                key = registration_job_id(request["source"])
                group = groups.setdefault(key, {"entry": entry, "objects": []})
                group["objects"].append(registration_object_id(request["subject"], request["source"]))
        return groups

    def protected_snapshot_urls(self):
        """Approved managed targets await their separate strict cleanup seam."""
        protected = set()
        for entry in iter_records(self.registry, object_ids=self.allowed):
            request = entry["request"]
            key = registration_object_id(request["subject"], request["source"])
            url = request["source"]["url"]
            if key in self.allowed and self.worker.snapshot_file(url) is not None:
                protected.add(url)
        return protected

    def _event(self, entries, state, reason, *, approved_object_ids=None, **details):
        request = entries[0]["request"]
        return {"schema_version": 1, "job_id": registration_job_id(request["source"]),
                "source_sha256": request["source"]["sha256"], "source_bytes": request["source"]["bytes"],
                "approved_object_ids": approved_object_ids or [registration_object_id(row["request"]["subject"], row["request"]["source"]) for row in entries],
                "state": state, "reason": reason, "owner": SERVER_OWNER, **details}

    def _stage_inventory(self, *, details=False):
        total, count = 0, 0
        rows = []
        root = self.worker.snapshot_root()
        if not root.exists():
            return {"files": 0, "bytes": 0, "records": []}
        for parent, directories, files in os.walk(root, followlinks=False):
            directories[:] = [name for name in directories if not (Path(parent) / name).is_symlink()]
            for name in files:
                count += 1
                if count > STAGE_SCAN_LIMIT:
                    raise ValueError("public staging inventory exceeds its bounded scan budget")
                path = Path(parent) / name
                info = path.stat()
                total += info.st_size
                if details:
                    rows.append({"path": path.relative_to(root).as_posix(), "bytes": info.st_size,
                                 "mtime_ns": info.st_mtime_ns, "inode": info.st_ino})
        return {"files": count, "bytes": total, "records": sorted(rows, key=lambda row: row["path"])}

    def _stage_usage(self):
        return self._stage_inventory()["bytes"]

    def _native_target_path(self, source):
        errors = validate_native_mirror(source)
        if errors:
            raise ValueError("; ".join(errors))
        relative = urllib.parse.urlsplit(source["url"]).path.removeprefix("/snapshots/")
        namespace = self.worker.snapshot_root() / "native"
        raw_target = self.worker.snapshot_root() / relative
        if namespace.is_symlink() or raw_target.is_symlink():
            raise ValueError("native public target cannot be a symlink")
        target = self.worker.snapshot_file(source["url"])
        if target is None:
            raise ValueError("native target is outside the approved snapshot root")
        return target

    def _stage(self, entry, deadline, *, native_maintenance=False, advance=True,
               native_stage_limit=None, batch_staged_bytes=0):
        self.last_stage_bytes = 0
        request = entry["request"]
        source = request["source"]
        if suppressed_source(self.registry, source):
            return False
        native = source.get("representation") == NATIVE_REPRESENTATION
        if native_maintenance and not native:
            raise ValueError("provider-paused maintenance is limited to checked native mirrors")
        if native_stage_limit is not None and not (native and native_maintenance):
            raise ValueError("one-shot stage allowance is limited to native maintenance")
        if native:
            native_target = self._native_target_path(source)
        if source.get("representation") not in {"checked_self_contained_snapshot", NATIVE_REPRESENTATION}:
            representation = source.get("representation", "original")
            if representation not in {"original", GITHUB_REPRESENTATION} or not self._check_public(source):
                return False
            reason = ("owner checked the bound GitHub git object of the public page"
                      if representation == GITHUB_REPRESENTATION else
                      "owner checked the already-public exact original payload")
            advanced = advance_readiness(self.registry, entry,
                                         {"ready": True, "reason": reason, "stage_bytes": 0},
                                         owner=SERVER_OWNER)
            return advanced["state"] == "ready"
        target = native_target if native else self.worker.snapshot_file(source["url"])
        if target is None:
            raise ValueError("capture target is not an approved snapshot path")
        if target.exists():
            if native:
                validate_native_payload(source, target)
                self.last_native_restore = {"method": "existing exact checked public target"}
            else:
                hashes = payload_hashes(target)
                if hashes["sha256"] != source["sha256"] or hashes["bytes"] != source["bytes"]:
                    raise ValueError("existing public target has different bytes; do not overwrite peer staging")
        else:
            if self.work == DEFAULT_WORK and not os.path.ismount(DEFAULT_WORK.parents[1]):
                raise ValueError("approved persistent owner volume is not mounted; refusing root-disk fallback")
            budget = self.stage_budget if native_stage_limit is None else native_stage_limit
            if batch_staged_bytes + source["bytes"] > budget:
                return False
            if time.monotonic() > deadline - 90:
                return False
            self.work.mkdir(parents=True, exist_ok=True)
            reserve = 50 * 1024 ** 3 if native else DISK_RESERVE
            if shutil.disk_usage(self.work).free < source["bytes"] + reserve:
                return False
            private = self.work / (source["sha256"] + ".restored")
            backup = source_receipt(request)
            # The original subject may be a page; this is the separately
            # validated source-payload receipt, never the wikitext receipt.
            temporary = None
            try:
                restored = self.readback(backup["subject"], backup["storage"], restore_to=private)
                if native:
                    if (validate_backup_receipt(restored, backup["subject"]) or
                            restored["storage"] != backup["storage"]):
                        raise ValueError("native mirror needs a genuine exact independent restore receipt")
                    self.last_native_restore = {"method": "independent immutable backup restore", "receipt": restored}
                    validate_native_payload(source, private)
                else:
                    hashes = payload_hashes(private)
                    if hashes["sha256"] != source["sha256"] or hashes["bytes"] != source["bytes"]:
                        raise ValueError("restored source differs from its approved capture payload")
                if (not native_maintenance and not self.healthy()) or time.monotonic() > deadline - 60:
                    return False
                target.parent.mkdir(parents=True, exist_ok=True)
                # Publish a fully fsynced sibling across volumes without
                # overwriting peer staging. Cleanup also covers late restores.
                temporary = target.with_name("." + target.name + "." + source["sha256"] + ".part")
                temporary.unlink(missing_ok=True)
                with private.open("rb") as original, temporary.open("xb") as output:
                    shutil.copyfileobj(original, output, 128 * 1024)
                    output.flush()
                    os.fsync(output.fileno())
                os.chmod(temporary, 0o644)
                os.link(temporary, target)
                self.last_stage_bytes = source["bytes"]
            finally:
                if temporary is not None:
                    temporary.unlink(missing_ok=True)
                private.unlink(missing_ok=True)
        if not advance:
            return True
        readiness = {"ready": True, "reason": "owner restored the independently backed exact approved snapshot",
                     "stage_bytes": source["bytes"]}
        advanced = advance_readiness(self.registry, entry, readiness, owner=SERVER_OWNER)
        return advanced["state"] == "ready"

    def _native_public_receipt(self, source):
        """Only the approved native URL; no redirect or archive-provider request."""
        errors = validate_native_mirror(source)
        if errors:
            raise ValueError("; ".join(errors))
        status, headers, raw = self.worker._raw_get(source["url"], limit=source["bytes"] + 1)
        headers = {key.lower(): value for key, value in headers.items()}
        content_type = headers.get("content-type", "").split(";", 1)[0].strip().lower()
        kind = source["provenance_equivalence"]["native_kind"]
        allowed = {"application/octet-stream", "text/plain", "application/xml", "text/xml"} if kind == "gemp_deck_xml" else {"application/octet-stream", "application/msword"}
        receipt = {"url": source["url"], "status": status, "content_type": content_type,
                   "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw),
                   "redirects_followed": False}
        receipt["matches"] = (status == 200 and len(raw) == source["bytes"] and
                              receipt["sha256"] == source["sha256"] and content_type in allowed)
        return receipt

    def stage_native_only(self, deadline, *, maintenance_allowance=None):
        """Maintenance under the existing owner lock: stage/check, never enqueue/save.

        Provider cooldowns remain unchanged. Only independently backed checked
        native mirrors are eligible; ordinary paused prepare behavior is intact.
        """
        before = canonical_bytes(self.control.state)
        entries = list(iter_records(self.registry, object_ids=self.allowed))
        if any(entry["request"]["source"].get("representation") != NATIVE_REPRESENTATION for entry in entries):
            raise ValueError("native-only maintenance cohort contains another representation")
        for entry in entries:
            self._native_target_path(entry["request"]["source"])
        inventory_before = self._stage_inventory(details=True)
        stage_limit = None
        if maintenance_allowance is not None:
            if not isinstance(maintenance_allowance, dict):
                raise ValueError("one-shot native allowance must be an exact manifest")
            a = maintenance_allowance
            expected = {registration_object_id(entry["request"]["subject"], entry["request"]["source"]):
                        {"sha256": entry["request"]["source"]["sha256"], "bytes": entry["request"]["source"]["bytes"],
                         "url": entry["request"]["source"]["url"]} for entry in entries}
            limit = a.get("new_bytes_limit")
            if (a.get("schema_version") != 1 or not a.get("approval_scope") or
                    a.get("objects") != expected or set(expected) != self.allowed or
                    type(limit) is not int or not 0 < limit <= PUBLIC_STAGE_BUDGET or
                    limit != sum(row["bytes"] for row in expected.values()) or
                    a.get("legacy_baseline") != {key: inventory_before[key] for key in ("files", "bytes")}):
                raise ValueError("one-shot native allowance differs from its exact frozen cohort/baseline/cap")
            stage_limit = limit
        results = []
        batch_staged_bytes = 0
        for entry in entries:
            if len(results) >= self.limit or time.monotonic() > deadline - 90:
                break
            source = entry["request"]["source"]
            if not self._eligible(entry):
                results.append({"url": source["url"], "staged": False, "reason": "ineligible or withdrawn exact object"})
                continue
            if not self._stage(entry, deadline, native_maintenance=True, advance=False,
                               native_stage_limit=stage_limit,
                               batch_staged_bytes=batch_staged_bytes):
                results.append({"url": source["url"], "staged": False, "reason": "existing stage budget, volume or deadline prevents staging"})
                continue
            batch_staged_bytes += self.last_stage_bytes
            public = self._native_public_receipt(source)
            if not public["matches"]:
                results.append({"url": source["url"], "staged": False, "public_readback": public})
                continue
            if object_state(entry["request"]) == "ready":
                ready = {"state": "ready", "request_id": entry["request_id"]}
            else:
                ready = advance_readiness(self.registry, entry,
                    {"ready": True, "reason": "owner restored/inertly checked the exact native mirror and full public HTTP payload", "stage_bytes": source["bytes"]},
                    owner=SERVER_OWNER)
            results.append({"url": source["url"], "staged": True,
                            "public_readback": public, "readiness_receipt": ready,
                            "independent_restore": self.last_native_restore})
        if canonical_bytes(self.control.state) != before:
            raise ValueError("stage-only maintenance changed provider state")
        inventory_after = self._stage_inventory(details=True)
        prior = {row["path"]: row for row in inventory_before["records"]}
        after = {row["path"]: row for row in inventory_after["records"]}
        allowed_paths = {urllib.parse.urlsplit(entry["request"]["source"]["url"]).path.removeprefix("/snapshots/") for entry in entries}
        additions = set(after) - set(prior)
        if (not set(prior).issubset(after) or any(prior[path] != after[path] for path in prior) or
                not additions.issubset(allowed_paths)):
            raise ValueError("native maintenance changed unrelated pre-existing staging")
        new_bytes = sum(after[path]["bytes"] for path in additions)
        if maintenance_allowance is not None and new_bytes > maintenance_allowance["new_bytes_limit"]:
            raise ValueError("native maintenance exceeded its exact new-byte allowance")
        return {"staged": sum(row["staged"] for row in results), "results": results,
                "capture_submissions": 0, "queue_appends": 0, "provider_state_unchanged": True,
                "stage_inventory_before": inventory_before, "stage_inventory_after": inventory_after,
                "new_stage_bytes": new_bytes, "new_stage_paths": sorted(additions),
                "preexisting_staging_metadata_unchanged": True, "global_stage_budget": self.stage_budget}

    def _check_public(self, source):
        if suppressed_source(self.registry, source):
            return False
        if source.get("representation") == NATIVE_REPRESENTATION:
            return self._native_public_receipt(source)["matches"]
        if source.get("representation") == GITHUB_REPRESENTATION:
            # Dynamic GitHub HTML never repeats its bytes (#1377): check the
            # bound commit SHA / raw blob file instead of the page bytes.
            return preservation_github.check_public(self.worker.fetch, source)["matches"]
        actual = self.worker.fetch(source["url"])
        return (actual.get("status") == 200 and actual.get("sha256") == source["sha256"] and
                actual.get("size") == source["bytes"])

    def _enqueue(self, url, event=None, delta=None):
        """Buffer one queue append; _flush_queue() writes the batch in one push.

        The queued event and any retry delta are released only after the batch
        is durably in queue.txt, so a failed push leaves no queued receipt.
        """
        if suppressed_url(self.registry, url):
            raise PermissionError("exact withdrawn source cannot be queued")
        if url not in self._queued_urls:
            self._queued_urls.append(url)
        self._queued_units += 1  # one prepared job, reported only after the push
        if event is not None:
            self._queued_events.append(event)
        if delta:
            self._queued_deltas[url] = delta

    def _queue_present(self):
        if self._queue_cache is None:
            path = self.repository / self.worker.QUEUE
            text = path.read_text(encoding="utf-8") if path.exists() else ""
            self._queue_cache = {line.strip() for line in text.splitlines()}
        return self._queue_cache

    def _flush_queue(self):
        """One commit_and_push for every buffered URL; returns (events, deltas).

        Appends to the back in first-buffered order, idempotently, and never
        reorders existing lines. Raises (and releases nothing) if the push fails.
        """
        urls, events, deltas = self._queued_urls, self._queued_events, self._queued_deltas
        self._queued_urls, self._queued_events, self._queued_deltas = [], [], {}
        if not urls:
            return events, deltas
        def write():
            path = self.repository / self.worker.QUEUE
            text = path.read_text(encoding="utf-8") if path.exists() else ""
            present = {line.strip() for line in text.splitlines()}
            new = [url for url in urls if url not in present]
            if new:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text + ("\n" if text and not text.endswith("\n") else "") +
                                "".join(url + "\n" for url in new), encoding="utf-8")
            return [self.worker.QUEUE]
        message = ("register approved exact-payload capture target" if len(urls) == 1 else
                   f"register {len(urls)} approved exact-payload capture targets")
        # False means nothing to commit: every URL is already durably queued.
        self.worker.commit_and_push(self.repository, [], message, write)
        return events, deltas

    @staticmethod
    def _retry_delta(source, previous):
        return {"status": "retry", "tries": 0, "last": "1970-01-01T00:00:00Z",
                "registered_payload_sha256": source["sha256"],
                "registry_job_id": registration_job_id(source),
                "previous_capture": previous["capture"], "recapture": True}

    @staticmethod
    def _epoch_applied(source, legacy):
        return (legacy.get("registered_payload_sha256") == source["sha256"] and
                legacy.get("registry_job_id") == registration_job_id(source))

    def _queued_epoch_delta(self, event, source, legacy):
        previous = event.get("superseded_worker_receipt")
        if (not previous or not legacy or self._epoch_applied(source, legacy) or
                legacy.get("status") == "pending" and legacy.get("job_id") or
                legacy.get("capture") != previous.get("capture")):
            return {}
        proof = event.get("superseded_capture_raw", {})
        if (not proof.get("strict_index") or proof.get("capture") != previous.get("capture") or
                (proof.get("raw_sha256") == source["sha256"] and proof.get("raw_bytes") == source["bytes"])):
            raise ValueError("queued version epoch lacks retained strict old-payload evidence")
        return self._retry_delta(source, previous)

    def _attention(self, entry, object_ids, job, error):
        if isinstance(error, Paused):
            raise error
        reason = type(error).__name__ + ": " + str(error)
        self.observations.append({"job_id": job, "state": "needs_attention", "reason": reason})
        store_event(self.registry, self._event([entry], "needs_attention", reason,
            approved_object_ids=object_ids,
            continuation="existing owner resolves this exact source/backup/staging finding while independent jobs continue"))

    def prepare(self, deadline):
        """Stage/promote only the supplied cohort; never submit or reset jobs."""
        if not self._may_prepare() or not self.allowed:
            return {"prepared": 0, "reason": "provider paused or no exact approved cohort supplied", "ledger_updates": {}}
        if not self.healthy():
            # Canary window: one never-submitted job only, no archive.org observation.
            self.limit = min(self.limit, 1)
            self.canary_only = True
            self.priority_limit = 0  # the canary stays one fresh job
        cursor_path = self.registry / "owner-prepare-cursor.json"
        cursor = json.loads(cursor_path.read_text(encoding="utf-8")).get("after", "") if cursor_path.exists() else ""
        stop_at = deadline - 60
        if self.prepare_seconds is not None:
            stop_at = min(stop_at, time.monotonic() + self.prepare_seconds)
        self._queued_urls, self._queued_events, self._queued_deltas = [], [], {}
        self._queued_units = 0
        try:
            result = self._prepare(deadline, stop_at, cursor_path, cursor)
        except Paused:
            # Early exit: keep what was already checked, still in one push.
            try:
                self._release(*self._flush_queue())
            except Exception as error:
                self._flush_failed(cursor_path, cursor, error)
            raise
        except BaseException:
            self._queued_urls, self._queued_events, self._queued_deltas = [], [], {}
            raise
        units = self._queued_units
        try:
            events, deltas = self._flush_queue()
        except Exception as error:
            self._flush_failed(cursor_path, cursor, error)
            raise
        self._release(events, deltas)
        result["ledger_updates"].update(deltas)
        result["prepared"] = units
        return result

    def _release(self, events, deltas):
        for event in events:
            store_event(self.registry, event)

    def _flush_failed(self, cursor_path, cursor, error):
        # Nothing was stored as queued; rewind the cursor so the same jobs are
        # retried first next run instead of after a full round-robin cycle.
        print(f"REGISTRY-QUEUE-PUSH-ERR {type(error).__name__}; no queued receipts stored", flush=True)
        atomic_json(cursor_path, {"after": cursor})

    def _prepare(self, deadline, stop_at, cursor_path, cursor):
        batch_staged_bytes = 0
        attempted, ledger_updates = 0, {}
        groups = self._groups()
        ordered = [(key, value) for key, value in groups.items() if key > cursor] + [(key, value) for key, value in groups.items() if key <= cursor]
        ordered = self._outside_first(ordered)
        rank = {oid: i for i, oid in enumerate(self.priority)}
        if rank and self.priority_limit:
            # Priority groups first, in lane order; the rest keep their order.
            urgent = sorted((g for g in ordered if rank.keys() & set(g[1]["objects"])),
                            key=lambda g: min(rank[o] for o in g[1]["objects"] if o in rank))
            seen = {id(g) for g in urgent}
            ordered = urgent + [g for g in ordered if id(g) not in seen]
        for job, group in ordered:
            if time.monotonic() > stop_at or not self._may_prepare():
                break
            lane = bool(rank) and self.priority_attempted < self.priority_limit and \
                bool(rank.keys() & set(group["objects"]))
            if not lane and attempted >= self.limit:
                break
            before = attempted
            try:
                entry, object_ids = group["entry"], group["objects"]
                request = entry["request"]
                source, job = request["source"], registration_job_id(request["source"])
                try:
                    existing = load_event(self.registry, source)
                except Exception as error:
                    attempted += 1
                    atomic_json(cursor_path, {"after": job})
                    self._attention(entry, object_ids, job, error)
                    continue
                if self.canary_only and (existing or self.control.done.get(source["url"])):
                    continue  # a canary is a fresh job; leave everything else to healthy runs
                if existing and existing["state"] in {"queued", "submitted", "verified"}:
                    if existing["approved_object_ids"] != object_ids:
                        store_event(self.registry, dict(existing, approved_object_ids=object_ids))
                    if (existing["state"] == "queued" and source["url"] not in self.control.done and
                            source["url"] not in self._queue_present()):
                        # Queued receipt whose URL is in neither queue.txt nor the ledger
                        # (184 such on 7 Dec): nothing would ever submit it (#1359).
                        attempted += 1
                        atomic_json(cursor_path, {"after": job})
                        try:
                            if not self._check_public(source):
                                raise ValueError("queued source no longer matches its exact payload")
                            self._enqueue(source["url"])
                        except Exception as error:
                            self._attention(entry, object_ids, job, error)
                        continue
                    if existing["state"] == "queued":
                        try:
                            delta = self._queued_epoch_delta(existing, source, self.control.done.get(source["url"], {}))
                            if delta:
                                attempted += 1
                                atomic_json(cursor_path, {"after": job})
                                if not self._check_public(source):
                                    raise ValueError("queued epoch source no longer matches its exact payload")
                                self._enqueue(source["url"], delta=delta)
                        except Exception as error:
                            self._attention(entry, object_ids, job, error)
                    continue
                legacy = self.control.done.get(source["url"], {})
                if (legacy and self.prepare_adopted < ADOPT_MAX and object_state(request) == "ready" and
                        self._adopt_worker_proof([entry], legacy, object_ids)):
                    self.prepare_adopted += 1  # already preserved: no queue slot, no archive.org request
                    continue
                observe = self._needs_observe(legacy)
                if observe and not self._observe_available():
                    # Needs archive.org beyond this run's observation budget (or
                    # during a cooldown): skip it without using the promotion cap,
                    # so fresh never-captured jobs still fill it (#1375 review).
                    self.observe_skipped += 1
                    continue
                if not observe:
                    attempted += 1
                atomic_json(cursor_path, {"after": job})
                try:
                    if object_state(request) == "awaiting_stage":
                        if not self._stage(entry, deadline, batch_staged_bytes=batch_staged_bytes):
                            continue
                        batch_staged_bytes += self.last_stage_bytes
                        self.staged_count += 1
                    if not self._check_public(source):
                        raise ValueError("public capture target does not match its registered exact payload")
                    # An existing accepted legacy job remains owned by the worker;
                    # do not reset or duplicate it just to manufacture registry progress.
                    if legacy.get("job_id") and legacy.get("status") == "pending":
                        self._observe([entry], legacy, deadline, object_ids)
                        continue
                    if legacy.get("capture") and legacy.get("status") in {"verified", "ok", "unverified", "failed", "retry"}:
                        outcome = self._observe([entry], legacy, deadline, object_ids)
                        if outcome == "different_payload":
                            if self._epoch_applied(source, legacy):
                                store_event(self.registry, self._event([entry], "needs_attention",
                                    "applied version epoch still has different capture bytes; preserve retries for owned repair",
                                    approved_object_ids=object_ids, superseded_worker_receipt=legacy,
                                    accepted_job_id=legacy.get("job_id"),
                                    continuation="review the existing epoch/provider result; do not reset this payload's retry budget"))
                                continue
                            # Preserve the complete prior URL receipt durably before
                            # asking the worker to retry this new exact payload.
                            event = self._event([entry], "queued", "different historical payload retained; current exact version queued for an owned retry",
                                               approved_object_ids=object_ids,
                                               superseded_worker_receipt=legacy,
                                               superseded_capture_raw=self.last_capture_observation,
                                               queue_receipt={"queued": True, "url": source["url"], "job_id": job})
                            self._enqueue(source["url"], event=event, delta=self._retry_delta(source, legacy))
                        elif outcome != "verified":
                            store_event(self.registry, self._event([entry], "capture_check_pending",
                                        "existing capture cannot yet establish this exact version; preserve its receipt and retry verification", approved_object_ids=object_ids))
                        continue
                    if legacy.get("status") == "failed":
                        store_event(self.registry, self._event([entry], "needs_attention",
                                    "existing URL exhausted its retries without a usable exact-version capture; preserve receipt and request owned repair",
                                    approved_object_ids=object_ids, superseded_worker_receipt=legacy,
                                    continuation="existing owner reviews the terminal URL receipt; do not silently reset retries for the same payload"))
                        continue
                    event = self._event([entry], "queued", "exact public payload registered with the existing ordered URL queue",
                                        approved_object_ids=object_ids,
                                        queue_receipt={"queued": True, "url": source["url"], "job_id": job})
                    self._enqueue(source["url"], event=event)
                except Exception as error:
                    self._attention(entry, object_ids, job, error)
            finally:
                if lane:
                    # Lane attempts never use the ordinary (buffer-sized) cap.
                    self.priority_attempted += attempted - before
                    attempted = before
        return {"prepared": 0, "attempted": attempted, "observations": self.observations,
                "archive_observations": self.observations_made, "observe_skipped": self.observe_skipped,
                "ledger_updates": ledger_updates}

    def _observe(self, entries, legacy, deadline, object_ids=None):
        source = entries[0]["request"]["source"]
        self.last_capture_observation = None
        if legacy.get("job_id") and legacy.get("status") == "pending":
            store_event(self.registry, self._event(entries, "submitted", "existing owner has an accepted capture job",
                        approved_object_ids=object_ids,
                        accepted_job_id=legacy["job_id"], worker_entry_sha256=hashlib.sha256(canonical_bytes(legacy)).hexdigest()))
        capture = legacy.get("capture")
        if (not capture or not self._observe_available() or
                time.monotonic() > deadline - 30):
            return "pending"
        _, original = self.worker.capture_parts(capture)
        if not same_capture_target(original, source["url"]):
            return "identity_mismatch"
        self._observe_slot()
        try:
            good, why = self.worker.strict_check(capture)
            if not good or why != "ok":
                return "pending"
            actual = self.worker.fetch(self.worker.id_url(capture))
        except Paused:
            raise
        except Exception as error:
            if not self._replay_unavailable(error):
                raise
            # archive.org refused, reset, throttled or timed out (#1375): this
            # capture stays pending, no further archive.org request is made by
            # this adapter, and a refusal or 429 sets the worker's shared
            # cooldown (raises Paused there).
            self._archive_pushback(error)
            return "pending"
        if actual.get("status") == 429:
            self._archive_pushback(status=429)
            return "pending"
        if actual.get("status") != 200:
            return "pending"
        self.last_capture_observation = {"capture": capture, "capture_original_url": original,
                                         "strict_index": True, "raw_sha256": actual.get("sha256"), "raw_bytes": actual.get("size")}
        if source.get("representation") == GITHUB_REPRESENTATION:
            # The replayed page is dynamic HTML (#1377): it must name the bound
            # full commit SHA; its bytes are never compared with the page backup.
            commit = source["github_object"]["commit"]
            if not preservation_github.names_commit(actual.get("body"), commit):
                return "different_payload"
            store_event(self.registry, self._event(entries, "verified",
                        "strict indexed replay of the GitHub page names the exact bound commit",
                        approved_object_ids=object_ids,
                        capture=capture, capture_original_url=original,
                        verified_at=datetime.now(timezone.utc).isoformat(),
                        verification={"strict_index": True, "method": "github_commit_oid", "commit": commit,
                                      "raw_sha256": actual["sha256"], "raw_bytes": actual["size"]}))
            return "verified"
        if actual.get("sha256") != source["sha256"] or actual.get("size") != source["bytes"]:
            return "different_payload"
        store_event(self.registry, self._event(entries, "verified", "strict indexed replay matches the exact registered original bytes",
                    approved_object_ids=object_ids,
                    capture=capture, capture_original_url=original,
                    verified_at=datetime.now(timezone.utc).isoformat(),
                    verification={"strict_index": True, "raw_sha256": actual["sha256"], "raw_bytes": actual["size"]}))
        return "verified"

    def _adopt_worker_proof(self, entries, legacy, object_ids):
        """Record "verified" from the worker's own exact-payload proof, without
        another archive.org request (#1359).

        The worker already proved this capture holds the registered bytes:
        - method sha256: the replayed capture's SHA-256 and size equal the
          registered payload's;
        - method cdx-sha1 (own files): the capture's CDX SHA-1 digest equals our
          local file, and that local file's SHA-256 and size equal the
          registered payload's (checked here, locally).
        Re-observing each of these at 6 per run left about 1,600 worker-verified
        objects "queued" in the policy window, which then blocked promotion of
        every later approval. GitHub pages keep their commit check."""
        source = entries[0]["request"]["source"]
        proof = legacy.get("verify") or {}
        capture = legacy.get("capture")
        if (legacy.get("status") != "verified" or not capture or
                source.get("representation") == GITHUB_REPRESENTATION or
                proof.get("capture_id") != self.worker.id_url(capture)):
            return False
        try:
            _, original = self.worker.capture_parts(capture)
        except ValueError:
            return False
        if not same_capture_target(original, source["url"]):
            return False
        method = proof.get("method")
        if method == "sha256":
            if proof.get("sha256") != source["sha256"] or proof.get("bytes", source["bytes"]) != source["bytes"]:
                return False
            verification = {"method": "worker-sha256", "raw_sha256": proof["sha256"], "raw_bytes": source["bytes"]}
        elif method == "cdx-sha1":
            local = getattr(self.worker, "batch_local_file", lambda url: None)(source["url"])
            if local is None:
                return False
            digest, size = _sha256_file(local)
            if (digest != source["sha256"] or size != source["bytes"] or
                    self.worker.batch_sha1_b32(local) != proof.get("sha1_b32")):
                return False
            verification = {"method": "worker-cdx-sha1", "cdx_sha1_b32": proof["sha1_b32"],
                            "local_sha256": digest, "local_bytes": size}
        else:
            return False
        verification.update(worker_verified_at=proof.get("at"), index=proof.get("index"),
                            lane=proof.get("lane") or "worker")
        store_event(self.registry, self._event(entries, "verified",
                    "worker proof matches the exact registered original bytes",
                    approved_object_ids=object_ids, capture=capture, capture_original_url=original,
                    verified_at=datetime.now(timezone.utc).isoformat(), verification=verification))
        return True

    def finish(self, deadline):
        """Record real accepted jobs even while paused; verify only when healthy.

        Verification shares the run's observation budget with prepare(); once
        it is spent (or archive.org pushed back) the pass stops and the cursor
        stays, so the next run resumes there."""
        try:
            return self._finish(deadline)
        except Paused:
            # The cooldown is already recorded; finish never adds another stop.
            return self.finish_checked

    def _finish(self, deadline):
        checked = self.finish_checked = 0
        adopted = self.finish_adopted = 0
        cursor_path = self.registry / "owner-finish-cursor.json"
        cursor = json.loads(cursor_path.read_text(encoding="utf-8")).get("after", "") if cursor_path.exists() else ""
        groups = self._groups()
        for wrap in (False, True):
            for job, group in groups.items():
                if time.monotonic() >= deadline or (checked >= self.finish_limit and adopted >= ADOPT_MAX):
                    return checked
                if (job <= cursor) != wrap:
                    continue
                entry = group["entry"]
                request = entry["request"]
                event = load_event(self.registry, request["source"])
                if event and event["state"] == "verified":
                    continue
                legacy = self.control.done.get(request["source"]["url"])
                if legacy and adopted < ADOPT_MAX and self._adopt_worker_proof([entry], legacy, group["objects"]):
                    adopted += 1
                    self.finish_adopted = adopted
                    continue
                if legacy:
                    if checked >= self.finish_limit:
                        continue  # observation budget spent; keep adopting local proofs
                    if legacy.get("capture") and not self._observe_available():
                        if adopted < ADOPT_MAX:
                            continue  # keep adopting local proofs; observations wait for a healthy run
                        return checked
                    outcome = self._observe([entry], legacy, deadline, group["objects"])
                    if outcome == "different_payload" and self._epoch_applied(request["source"], legacy):
                        store_event(self.registry, self._event([entry], "needs_attention",
                            "applied version epoch returned different raw capture bytes",
                            approved_object_ids=group["objects"], superseded_worker_receipt=legacy,
                            accepted_job_id=legacy.get("job_id"),
                            continuation="review the provider result without resetting accepted jobs or retry budgets"))
                    elif outcome == "different_payload":
                        store_event(self.registry, self._event([entry], "capture_check_pending",
                            "queued URL resolved to another payload; next prepare establishes a checked version epoch",
                            approved_object_ids=group["objects"], superseded_worker_receipt=legacy))
                    checked += 1
                    self.finish_checked = checked
                    atomic_json(cursor_path, {"after": job})
        return checked

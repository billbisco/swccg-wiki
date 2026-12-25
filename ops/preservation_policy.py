"""Ticket auto-approval policy read by the existing Wayback owner run.

(swccg-guild/work#1359 Q1): "Have the worker auto-approve every
registered item that has a ticket number." A registered object is approved by
this policy when its latest observation is ``ready`` (valid backup receipts,
source proof and readiness), it carries a work ticket number in
``approval_scope.ticket``, it is not withdrawn or suppressed and it does not
carry the 14 Nov 2026 hold. Held, not-ready and ticketless objects stay out;
ticketless ready objects are flagged.

An ``awaiting_stage`` object is approved on the same terms when only the
owner's own staging step is missing: its backup and source-backup receipts and
its source representation already validate (``object_state`` checks those
before readiness), its checked source evidence is present, and its
representation is one the owner stages itself in ``OwnerAdapter._stage``
(checked snapshot: restore from the independent backup and compare the exact
bytes; original / GitHub git object: fresh public check). Before this, nothing
could ever approve such an object, and the owner stages only approved objects,
so it stayed ``awaiting_stage`` forever. Native mirrors keep their separate
maintenance allowance and are not covered.

Approvals are recorded append-only in ``registry/policy-approvals.jsonl``
(first record per object wins). ``approved-objects.json`` is not rewritten: it
keeps its 5,000-ID / 1 MiB guard for operator approvals. Each run the owner gets
the explicit approvals plus a bounded first-approved-first window of policy
objects that are still ready and not yet verified, so the adapter's existing
5,000-object budget is unchanged. How many jobs are promoted per run is the
worker's adaptive queue-buffer cap (#1375), not this policy.

No capture submission, queue write or network call lives here.
"""
from __future__ import annotations

import fcntl
import json
import os
import re
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from preservation_contracts import is_sha256, registration_job_id, registration_object_id
from preservation_registry import atomic_json, object_state
from preservation_owner_receipts import load_event
from preservation_suppression import suppressed_source, suppressed_url

POLICY = "ticket-auto-approval-v1"
POLICY_REASON = ("(swccg-guild/work#1359 Q1): auto-approve every registered "
                 "item that is ready (or awaiting only the owner's own stage), has a backup "
                 "receipt and a work ticket number.")
HOLD_MARK = "all-agent Archive.org hold 2026-11-14"
LOG_NAME = "policy-approvals.jsonl"
STATE_NAME = "policy-state.json"
FLAGGED_NAME = "policy-unapproved.json"
MAX_ALLOWED = 5000              # same budget as load_allowed_objects / OwnerAdapter
SCAN_INTERVAL_S = 3600          # full registry scan at most hourly
MIN_SCAN_SECONDS_LEFT = 540     # never spend the end of a run scanning
_ISSUE = re.compile(r"^https://github\.com/swccg-guild/work/issues/(\d{1,6})/?$")
_NUMBER = re.compile(r"^#?(\d{1,6})$")
# Priority lane (#1359 D, 24 Dec 2026). The bounded first-approved-first window
# filled with 2,234 older jobs that were already queued, submitted or waiting
# for attention, so 47 approved #1565 snapshots never entered the owner's
# cohort. Up to PRIORITY_RESERVE approved objects that nothing has promoted yet
# get their own room: launch-critical tickets first (registry
# priority-tickets.json), then approvals older than PRIORITY_AGE_DAYS.
PRIORITY_NAME = "priority-tickets.json"
PRIORITY_RESERVE = 200
PRIORITY_AGE_DAYS = 7.0
# A launch-critical object whose last attempt failed (needs_attention) is tried
# again once this old, one per run. Without this one failure put it back in the
# ordinary window, which a full buffer holds at cap 0: three #1565 snapshots
# failed minutes before the fix for their backup receipts and never came back.
PRIORITY_RETRY_S = 24 * 3600
_OID = re.compile(r"^[0-9a-f]{64}$")
# Representations whose missing stage the existing owner performs and checks
# itself (OwnerAdapter._stage); see the module docstring.
OWNER_STAGED = frozenset({"checked_self_contained_snapshot", "original", "checked_github_git_object"})


def ticket_number(value) -> int | None:
    """A positive work ticket: 123, "123", "#123" or a swccg-guild/work issue URL."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int):
        return value if 0 < value < 1_000_000 else None
    text = str(value).strip()
    m = _NUMBER.match(text) or _ISSUE.match(text)
    if not m:
        return None
    n = int(m.group(1))
    return n if n > 0 else None


_OWNER_TICKET = re.compile(r"(?:work#|#|\bStory\s*|\bstory\s*|\btask\s*)(\d{1,6})\b")


def request_ticket(request: dict) -> int | None:
    """The work ticket a registration carries (#1515).

    approval_scope.ticket first. Older registrations (14 Nov 2026, #381/#412,
    Story636) carry it as approval_scope.follow_up / story, or only in owner
    ("MemoryCoreChatGPT / swccg-guild/work#412", "... / Story636"); before
    #1515 those 289 ready outside sources were flagged ticketless and never
    approved."""
    scope = request.get("approval_scope") or {}
    if not isinstance(scope, dict):
        scope = {}
    for field in ("ticket", "follow_up", "story"):
        n = ticket_number(scope.get(field))
        if n is not None:
            return n
    m = _OWNER_TICKET.search(str(request.get("owner") or ""))
    if m:
        n = int(m.group(1))
        return n if n > 0 else None
    return None


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _latest(directory: Path):
    best = None
    try:
        names = os.listdir(directory)
    except OSError:
        return None
    for name in names:
        if not name.endswith(".json"):
            continue
        try:
            with open(directory / name, encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            continue
        if not isinstance(data, dict):
            continue
        try:
            generation = int(data.get("generation", 0) or 0)
        except (TypeError, ValueError):
            continue
        if best is None or generation >= best[0]:
            best = (generation, data)
    return best[1] if best else None


def decide(registry: Path, object_id: str, request: dict) -> tuple[str, int | None]:
    """('approve', ticket) or a reason it stays out."""
    try:
        source, subject = request["source"], request["subject"]
        if registration_object_id(subject, source) != object_id:
            return "identity-mismatch", None
        state = object_state(request)
    except Exception:
        return "invalid", None
    reason = str((request.get("readiness") or {}).get("reason") or "")
    if HOLD_MARK in reason:
        return "held", None
    if state != "ready" and not (state == "awaiting_stage" and owner_stageable(source)):
        return "not-ready", None
    try:
        if suppressed_source(registry, source) or suppressed_url(registry, source["url"]):
            return "suppressed", None
    except Exception:
        return "invalid", None
    ticket = request_ticket(request)
    if ticket is None:
        # Only ready objects go on the flagged no-ticket list (status page).
        return ("no-ticket" if state == "ready" else "stage-no-ticket"), None
    return "approve", ticket


def owner_stageable(source: dict) -> bool:
    """An awaiting_stage source that only lacks the owner's own staging step.

    object_state() has already validated both backup receipts and the source
    representation before it reports awaiting_stage; the checked evidence it
    checks only for ready objects is required here too.
    """
    evidence = source.get("checked_evidence")
    return (source.get("representation", "original") in OWNER_STAGED and isinstance(evidence, dict) and
            bool(evidence.get("path")) and is_sha256(evidence.get("sha256")))


def load_log(registry: Path) -> dict[str, dict]:
    """object_id -> first approval record (order preserved)."""
    out: dict[str, dict] = {}
    path = Path(registry) / LOG_NAME
    try:
        fh = open(path, encoding="utf-8")
    except OSError:
        return out
    with fh:
        for line in fh:
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            oid = rec.get("object_id") if isinstance(rec, dict) else None
            if isinstance(oid, str) and _OID.match(oid) and oid not in out:
                out[oid] = rec
    return out


def _append(path: Path, records: list[dict]) -> None:
    if not records:
        return
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    with os.fdopen(fd, "a", encoding="utf-8") as fh:
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
        for rec in records:
            fh.write(json.dumps(rec, sort_keys=True, separators=(",", ":")) + "\n")
        fh.flush()
        os.fsync(fh.fileno())


def scan(registry: Path, explicit: set[str], approved: dict[str, dict], *, at: str | None = None):
    """Walk the registry once; return (new approval records, flagged summary)."""
    registry = Path(registry)
    at = at or _now_iso()
    new, reasons, flagged_ids = [], Counter(), {"no-ticket": []}
    requests = registry / "requests"
    try:
        jobs = sorted(os.listdir(requests))
    except OSError:
        jobs = []
    for job in jobs:
        jdir = requests / job
        try:
            objects = sorted(os.listdir(jdir))
        except OSError:
            continue
        for oid in objects:
            if not _OID.match(oid) or oid in explicit or oid in approved:
                continue
            request = _latest(jdir / oid)
            if request is None:
                continue
            verdict, ticket = decide(registry, oid, request)
            reasons[verdict] += 1
            if verdict == "approve":
                source = request["source"]
                new.append({"schema_version": 1, "kind": "auto-approval", "policy": POLICY,
                            "object_id": oid, "job_id": registration_job_id(source), "ticket": ticket,
                            "state": object_state(request),
                            "at": at, "source": {"url": source["url"], "sha256": source["sha256"],
                                                 "bytes": source["bytes"]}})
            elif verdict == "no-ticket":
                flagged_ids["no-ticket"].append(oid)
    flagged = {"schema_version": 1, "policy": POLICY, "checked_at": at,
               "counts": dict(reasons), "no_ticket": len(flagged_ids["no-ticket"]),
               "no_ticket_object_ids": flagged_ids["no-ticket"]}
    return new, flagged


def window(registry: Path, approved: dict[str, dict], explicit: set[str], *, cap: int, skip=None) -> set[str]:
    """First-approved-first policy objects still ready and not yet owner-verified.

    skip(url) -> True leaves an object out of the window (#1518: our own files with a
    verified archive.org item copy are never promoted, so they must not fill the
    bounded window and keep newer outside sources out of it)."""
    registry = Path(registry)
    out: set[str] = set()
    if cap <= 0:
        return out
    for oid, rec in approved.items():
        if len(out) >= cap:
            break
        if oid in explicit:
            continue
        job = str(rec.get("job_id") or "")
        sha = job.split(":", 1)[1] if job.startswith("payload:") else ""
        if not re.fullmatch(r"[0-9a-f]{64}", sha):
            continue
        url = str((rec.get("source") or {}).get("url") or "")
        if skip is not None and url and skip(url):
            continue
        request = _latest(registry / "requests" / sha / oid)
        if request is None or decide(registry, oid, request)[0] != "approve":
            # Re-check every run: held, withdrawn or no-longer-ready objects drop out.
            continue
        try:
            event = load_event(registry, request["source"])
        except Exception:
            event = None
        if event and event.get("state") == "verified":
            continue
        out.add(oid)
    return out


def priority_tickets(registry: Path) -> set[int]:
    """Launch-critical work tickets: registry/priority-tickets.json
    {"schema_version": 1, "tickets": [1565, ...]}. Missing or invalid: none."""
    try:
        data = json.loads((Path(registry) / PRIORITY_NAME).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return set()
    if not isinstance(data, dict) or data.get("schema_version") != 1 or not isinstance(data.get("tickets"), list):
        return set()
    return {n for n in (ticket_number(t) for t in data["tickets"][:200]) if n is not None}


def _approved_epoch(rec: dict) -> float | None:
    try:
        return datetime.fromisoformat(str(rec.get("at")).replace("Z", "+00:00")).timestamp()
    except (TypeError, ValueError):
        return None


def _attention_due(registry: Path, sha: str, now: float) -> bool:
    """The payload's owner job is needs_attention and was last attempted PRIORITY_RETRY_S ago."""
    pointer = registry / "owner-jobs" / (sha + ".json")
    try:
        if now - pointer.stat().st_mtime < PRIORITY_RETRY_S:
            return False
        digest = json.loads(pointer.read_text(encoding="utf-8"))["event_sha256"]
        if not _OID.match(digest):
            return False
        event = json.loads((registry / "owner-events" / sha / (digest + ".json")).read_text(encoding="utf-8"))
        return event.get("state") == "needs_attention"
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return False


def priority(registry: Path, approved: dict[str, dict], explicit: set[str], *, cap: int,
             tickets: set[int], now: float, older_than_s: float, skip=None) -> list[str]:
    """Approved objects with no owner job yet, in lane order (#1359 D).

    Launch-critical tickets first, then approvals older than older_than_s
    (oldest first). An object with any owner event (queued, submitted,
    needs_attention, verified ...) already has an owner continuation and stays
    in the ordinary window, except that one launch-critical needs_attention
    object per run leads the lane once PRIORITY_RETRY_S has passed since its
    last attempt. Each candidate is re-checked with decide()."""
    registry = Path(registry)
    if cap <= 0:
        return []
    first, aged, due = [], [], []
    for oid, rec in approved.items():
        if oid in explicit:
            continue
        job = str(rec.get("job_id") or "")
        sha = job.split(":", 1)[1] if job.startswith("payload:") else ""
        if not re.fullmatch(r"[0-9a-f]{64}", sha):
            continue
        urgent = ticket_number(rec.get("ticket")) in tickets
        if not urgent and len(aged) >= cap:
            continue
        if (registry / "owner-jobs" / (sha + ".json")).exists():
            url = str((rec.get("source") or {}).get("url") or "")
            if urgent and not (skip is not None and url and skip(url)) and _attention_due(registry, sha, now):
                due.append((oid, sha))
            continue
        if not urgent:
            at = _approved_epoch(rec)
            if at is None or now - at < older_than_s:
                continue
        url = str((rec.get("source") or {}).get("url") or "")
        if skip is not None and url and skip(url):
            continue
        if not urgent or len(first) < cap:
            (first if urgent else aged).append((oid, sha))
    out = []
    # Least recently attempted first, so one that keeps failing cannot hold the slot.
    due.sort(key=lambda row: (registry / "owner-jobs" / (row[1] + ".json")).stat().st_mtime)
    for oid, sha in due:
        request = _latest(registry / "requests" / sha / oid)
        if request is not None and decide(registry, oid, request)[0] == "approve":
            out.append(oid)
            break
    for oid, sha in first + aged:
        if len(out) >= cap:
            break
        request = _latest(registry / "requests" / sha / oid)
        if request is not None and decide(registry, oid, request)[0] == "approve":
            out.append(oid)
    return out


def apply(registry: Path, explicit: set[str], *, seconds_left: float, now: float | None = None,
          force_scan: bool = False, skip=None) -> dict:
    """Record new policy approvals (hourly scan) and return this run's bounded window."""
    registry = Path(registry)
    now = time.time() if now is None else now
    state_path = registry / STATE_NAME
    try:
        state = json.loads(state_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        state = {}
    approved = load_log(registry)
    new: list[dict] = []
    scanned = False
    last = state.get("last_scan_epoch")
    due = force_scan or last is None or now - float(last) >= SCAN_INTERVAL_S
    if due and seconds_left >= MIN_SCAN_SECONDS_LEFT:
        started = time.monotonic()
        new, flagged = scan(registry, set(explicit), approved)
        _append(registry / LOG_NAME, new)
        for rec in new:
            approved.setdefault(rec["object_id"], rec)
        atomic_json(registry / FLAGGED_NAME, flagged)
        state = {"schema_version": 1, "policy": POLICY, "last_scan_epoch": now,
                 "last_scan_at": datetime.fromtimestamp(now, timezone.utc).isoformat(timespec="seconds"),
                 "scan_seconds": round(time.monotonic() - started, 1),
                 "approved_total": len(approved), "new_last_scan": len(new),
                 "no_ticket": flagged["no_ticket"]}
        atomic_json(state_path, state)
        scanned = True
    tickets = priority_tickets(registry)
    try:
        age_days = float(os.environ.get("WAYBACK_PRIORITY_AGE_DAYS") or PRIORITY_AGE_DAYS)
    except ValueError:
        age_days = PRIORITY_AGE_DAYS
    room = MAX_ALLOWED - len(set(explicit))
    lane = priority(registry, approved, set(explicit), cap=min(PRIORITY_RESERVE, max(0, room)),
                    tickets=tickets, now=now, older_than_s=age_days * 86400, skip=skip)
    cap = room - len(lane)
    win = window(registry, approved, set(explicit) | set(lane), cap=cap, skip=skip) | set(lane)
    return {"window": win, "new": len(new), "new_by_ticket": dict(Counter(r["ticket"] for r in new)),
            "approved_total": len(approved), "no_ticket": state.get("no_ticket"),
            "scanned": scanned, "cap": cap, "priority": lane, "priority_tickets": sorted(tickets)}

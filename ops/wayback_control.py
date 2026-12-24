"""Persistent circuit and exclusive owner for the existing Wayback queue.

Control files live outside Git. All clients enqueue to this server owner; this
filesystem lock deliberately does not claim to coordinate other hosts.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import time
from urllib.parse import urlsplit
from collections import Counter
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path


def env_positive_int(name: str, default: int) -> int:
    raw = os.environ.get(name, "")
    try:
        value = int(raw) if raw else default
    except ValueError:
        value = default
    return value if value > 0 else default


class Paused(Exception):
    """The durable control record explains when or how work can resume."""


class Busy(Exception):
    """Another process owns the same control directory."""


def timestamp(epoch: float | None) -> str | None:
    return datetime.fromtimestamp(epoch, timezone.utc).isoformat() if epoch else None


def retry_seconds(value: str | None, clock: float) -> float:
    """Retry-After can be delay-seconds or an HTTP date; never shorten it."""
    if not value:
        return 0
    try:
        return max(0, float(int(value)))
    except ValueError:
        try:
            date = parsedate_to_datetime(value)
            if date.tzinfo is None:
                return 0
            return max(0, date.timestamp() - clock)
        except (ValueError, TypeError, OverflowError):
            return 0


def atomic_json(path: Path, data: dict) -> None:
    temp = path.with_name(path.name + f".{os.getpid()}.part")
    try:
        with temp.open("w", encoding="utf-8") as stream:
            json.dump(data, stream, indent=2, sort_keys=True, allow_nan=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
    finally:
        if temp.exists():
            temp.unlink()


class Control:
    MIN_PAUSE = 15 * 60
    # Busy SPN2 session slots free up within a minute or two, so an
    # account_sessions wait is short. Retry-After still wins when longer.
    SESSION_PAUSE = env_positive_int("WAYBACK_SESSION_PAUSE_S", 120)
    MAX_PAUSE = 24 * 60 * 60
    # Tests keep the historic 10s default. Since #1375 the worker replaces this
    # per run with the self-tuned gap (wayback_pace); WAYBACK_GAP_S only seeds it.
    SUBMISSION_GAP = env_positive_int("WAYBACK_GAP_S", 10)
    PROBE_DEADLINE = 24 * 60 * 60
    # #1359 (24 Dec 2026): a canary whose own capture comes back retry/unverified
    # says nothing about archive.org as a whole. Try another source soon, up to
    # INCONCLUSIVE_MAX times in a row, before the ordinary MIN_PAUSE wait.
    INCONCLUSIVE_PAUSE = env_positive_int("WAYBACK_INCONCLUSIVE_PAUSE_S", 120)
    INCONCLUSIVE_MAX = 3
    # Per-URL pushback memory (#1359): one URL may open the provider-wide circuit
    # at most once per PUSHBACK_WINDOW; after that its own row backs off instead.
    PUSHBACK_WINDOW = 7 * 24 * 60 * 60
    URL_BACKOFF_MAX = 7 * 24 * 60 * 60
    OPENINGS_KEEP = 24 * 60 * 60

    def __init__(self, directory: Path, credential: str | None, clock=time.time):
        self.directory = Path(directory)
        self.clock = clock
        # Never emit this digest in health, logs, repository records or evidence.
        self.credential = hashlib.sha256(credential.encode()).hexdigest() if credential else None
        self.state: dict = {}
        self.lock = None
        # Runtime ledger snapshots support crash recovery; not control.json data.
        self.done: dict = {}
        self.initial_done: dict = {}
        # Provider pushback seen this run, read by wayback_pace (#1375). Only
        # observes the existing pauses below; never changes their behavior.
        self.pace_signals: list[dict] = []
        # The URL whose submission is in flight; circuit openings record it (#1359 G).
        self.current_url: str | None = None

    def __enter__(self):
        self.directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.lock = (self.directory / "owner.lock").open("a+b")
        self.lock.seek(0, os.SEEK_END)
        if self.lock.tell() == 0:
            self.lock.write(b"0")
            self.lock.flush()
        self.lock.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(self.lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            self.lock.close()
            self.lock = None
            raise Busy("existing Wayback owner is active") from error
        path = self.directory / "control.json"
        try:
            self.state = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {
                "schema": 1, "mode": "healthy", "failure_count": 0,
                "next_attempt": 0, "probe_url": None,
            }
            self._validate()
        except Exception:
            self.__exit__(None, None, None)
            raise
        return self

    def __exit__(self, *args):
        if self.lock:
            try:
                self.lock.seek(0)
                if os.name == "nt":
                    import msvcrt
                    msvcrt.locking(self.lock.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(self.lock, fcntl.LOCK_UN)
            finally:
                self.lock.close()
                self.lock = None

    def _validate(self):
        s = self.state
        if (s.get("schema") != 1 or s.get("mode") not in
                {"healthy", "open", "auth_blocked", "half_open", "probe_blocked"} or
                not isinstance(s.get("failure_count"), int) or s["failure_count"] < 0 or
                not isinstance(s.get("next_attempt"), (int, float)) or
                not math.isfinite(s["next_attempt"]) or s["next_attempt"] < 0 or
                not isinstance(s.get("next_submission_at", 0), (int, float)) or
                not math.isfinite(s.get("next_submission_at", 0)) or
                s.get("next_submission_at", 0) < 0 or
                not isinstance(s.get("probe_started_at", 0), (int, float)) or
                not math.isfinite(s.get("probe_started_at", 0)) or
                s.get("probe_started_at", 0) < 0 or
                not (s.get("probe_url") is None or isinstance(s["probe_url"], str))):
            raise ValueError("Invalid Wayback control state; refusing network work")

    def save(self):
        self.state["updated_at"] = timestamp(self.clock())
        atomic_json(self.directory / "control.json", self.state)

    def restore_updates(self, done: dict) -> dict:
        """Recover acknowledged jobs that had not reached the Git ledger yet."""
        path = self.directory / "pending-updates.json"
        if not path.exists():
            return {}
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("schema") != 1 or not isinstance(data.get("updates"), dict):
            raise ValueError("Invalid pending-job journal; refusing network work")
        restored = {}
        for url, entry in data["updates"].items():
            current = done.get(url)
            if current != data["base"].get(url) and current != entry:
                raise ValueError("Pending-job journal conflicts with newer ledger; preserve both and reconcile")
            if current != entry:
                done[url] = entry
                restored[url] = entry
        return restored

    def checkpoint(self, done: dict, baseline: dict):
        updates = {u:e for u,e in done.items() if e != baseline.get(u)}
        if updates:
            atomic_json(self.directory / "pending-updates.json", {
                "schema": 1, "base": {u:baseline.get(u) for u in updates}, "updates": updates,
            })

    def ledger_saved(self):
        path = self.directory / "pending-updates.json"
        if path.exists():
            path.unlink()

    def begin(self):
        s = self.state
        if s["mode"] == "probe_blocked":
            if self.done.get(s.get("probe_url"), {}).get("status") == "verified" and self.accepted_probe():
                self.reconcile(self.done, set())
                if s['mode']=='probe_blocked':raise Paused('accepted recovery canary still unresolved')
            else:
                raise Paused("accepted recovery canary needs reconciliation; no request made")
        if s["mode"] == "auth_blocked":
            if not self.credential or self.credential == s.get("rejected_credential"):
                raise Paused("authentication repair required; no request made")
            s.update(mode="half_open", next_attempt=0,
                     reason="changed credential requires verified canary")
        if s["next_attempt"] > self.clock():
            raise Paused("shared cooldown is still active; no request made")
        if s.get("next_submission_at", 0) > self.clock():
            raise Paused("shared submission pacing is still active; no request made")
        if s["mode"] == "open":
            s.update(mode="half_open",
                     reason="provider recovery requires verified canary")
        self.save()

    def may_submit(self, url: str) -> bool:
        return (self.state["mode"] in {"healthy", "half_open"} and
                self.state.get("next_submission_at", 0) <= self.clock() and
                not (self.state["mode"] == "half_open" and self.state.get("probe_url")))

    def submitting(self, url: str):
        if not self.may_submit(url):
            raise Paused("one recovery canary is awaiting verification")
        if self.state["mode"] == "half_open":
            self.state["probe_url"] = url
            self.state["probe_started_at"] = self.clock()
            self.state["probe_accepted"] = False
            self.state["probe_previous_capture"] = self.done.get(url,{}).get('capture') or None
        self.current_url = url
        self.state["last_submission_attempt_at"] = timestamp(self.clock())
        self.state["next_submission_at"] = self.clock() + self.SUBMISSION_GAP
        self.save()

    def accepted_submission(self):
        if self.state.get('mode')=='half_open':
            self.state['probe_accepted']=True
            self.save()

    def capacity_wait(self, reason, retry_after=None):
        # Busy slots or a failed status read: ask again soon (no submit meanwhile).
        self.pace_signals.append({"kind": "capacity", "reason": reason, "retry_after": bool(retry_after)})
        floor = self.SESSION_PAUSE if reason in ('account_sessions', 'capacity_unknown') else self.MIN_PAUSE
        self.state.update(reason='account capacity unavailable', provider_event=reason,
                          next_attempt=max(self.state.get('next_attempt',0),self.clock()+max(floor,retry_seconds(retry_after,self.clock()))))
        if self.state.get('mode')=='half_open' and not self.accepted_probe():self.state['probe_url']=None
        self.save(); raise Paused('account capacity unavailable; bounded wait')

    def source_allowed(self,url):
        limits=self.state.get('source_limits',{})
        keys=[hashlib.sha256(x.encode()).hexdigest() for x in (url, urlsplit(url).hostname or '')]
        return not any(limits.get(k,0)>self.clock() for k in keys)

    def defer_source(self,url,event,retry_after=None,delay=None):
        scope=(urlsplit(url).hostname or '') if event=='target_host_limit' else url
        key=hashlib.sha256(scope.encode()).hexdigest()
        limits={k:v for k,v in self.state.get('source_limits',{}).items() if v>self.clock()}
        if delay is None:
            delay=86400 if event in {'url_daily_limit','target_redirects','url_limit'} else self.MIN_PAUSE
        limits[key]=max(limits.get(key,0),self.clock()+max(delay,retry_seconds(retry_after,self.clock())))
        self.state.update(source_limits=limits,provider_event=event)
        if self.state.get('mode')=='half_open':
            # A limit on the canary's own source is inconclusive about the provider (#1359 C).
            self._inconclusive_canary('canary source limited')
            self.state.update(probe_accepted=False)
        self.save()

    def _inconclusive_canary(self, reason):
        n = self.state.get('inconclusive_canaries', 0) + 1
        short = n <= self.INCONCLUSIVE_MAX
        self.state.update(probe_url=None, inconclusive_canaries=n,
                          next_attempt=self.clock() + (self.INCONCLUSIVE_PAUSE if short else self.MIN_PAUSE),
                          reason=(reason + '; trying another source') if short else
                                 'canary unverified; next bounded probe deferred')

    @staticmethod
    def _url_key(url):
        return hashlib.sha256((url or '').encode()).hexdigest()

    def url_pushbacks(self, url):
        """Pushbacks this exact URL met within PUSHBACK_WINDOW (#1359 B)."""
        row = (self.state.get('url_pushbacks') or {}).get(self._url_key(url)) or {}
        if self.clock() - row.get('at', 0) > self.PUSHBACK_WINDOW:
            return 0
        return int(row.get('n', 0))

    def note_url_pushback(self, url, event):
        rows = {k: v for k, v in (self.state.get('url_pushbacks') or {}).items()
                if self.clock() - v.get('at', 0) <= self.PUSHBACK_WINDOW}
        key = self._url_key(url)
        n = self.url_pushbacks(url) + 1
        rows[key] = {'n': n, 'at': self.clock(), 'event': event}
        if len(rows) > 500:
            rows = dict(sorted(rows.items(), key=lambda kv: kv[1]['at'])[-500:])
        self.state['url_pushbacks'] = rows
        self.save()
        return n

    def url_backoff(self, earlier):
        """1, 2, 4 ... days for a URL that keeps meeting pushback, at most URL_BACKOFF_MAX."""
        return min(self.URL_BACKOFF_MAX, 86400 * 2 ** max(0, min(int(earlier), 6)))

    AUTH_RECHECK_S = 6 * 60 * 60

    def auth_recheck_due(self) -> bool:
        """auth_blocked may make one authenticated status check per 6 hours.

        The last check time is persisted, so timer runs cannot multiply it. A
        shared cooldown (provider hold, Retry-After carried into next_attempt)
        and a longer Retry-After from an earlier recheck both hold it back.
        """
        s = self.state
        if s["mode"] != "auth_blocked" or not self.credential:
            return False
        now = self.clock()
        if s.get("next_attempt", 0) > now:
            return False
        last = s.get("auth_recheck_at", 0)
        if not isinstance(last, (int, float)) or not math.isfinite(last):
            last = 0
        not_before = s.get("auth_recheck_not_before", 0)
        if not isinstance(not_before, (int, float)) or not math.isfinite(not_before):
            not_before = 0
        return now >= max(last + self.AUTH_RECHECK_S, not_before)

    def auth_recheck_started(self) -> None:
        self.state["auth_recheck_at"] = self.clock()
        self.save()

    def auth_recheck_accepted(self) -> None:
        """Status check returned 200: allow the existing one-canary recovery."""
        self.state.update(mode="half_open", next_attempt=0,
                          reason="authenticated status recheck accepted; one verified canary required")
        self.state.pop("auth_recheck_not_before", None)
        self.save()

    def auth_recheck_rejected(self, status, retry_after=None) -> None:
        """Still rejected or no answer: stay auth_blocked; record status and Retry-After."""
        self.state["auth_recheck_status"] = status
        wait = retry_seconds(retry_after, self.clock())
        if wait > 0:
            self.state["auth_recheck_not_before"] = self.clock() + wait
        self.save()

    def authentication_failed(self):
        self.pace_signals.append({"kind": "auth", "event": "http_auth", "status": 401})
        accepted = self.accepted_probe()
        self.state.update(mode="auth_blocked", reason="authentication rejected",
                          http_status=401, rejected_credential=self.credential,
                          next_attempt=0, probe_url=accepted)
        self.state['provider_event']='http_auth'
        self.save()
        self._pause_with_repair("authentication rejected; authorized account repair required",
                               "authentication rejected; no anonymous fallback")

    def provider_failed(self, status: int | None = None, retry_after: str | None = None, event=None):
        self.pace_signals.append({"kind": "provider", "status": status, "event": event or
                                  ("http_throttled" if status == 429 else "http_unavailable"),
                                  "retry_after": bool(retry_after)})
        count = self.state["failure_count"] + 1
        # #1359 G: keep a day of circuit openings with the URL that met them.
        openings = [o for o in self.state.get("circuit_openings", [])
                    if isinstance(o, dict) and self.clock() - o.get("at", 0) <= self.OPENINGS_KEEP][-199:]
        openings.append({"at": self.clock(), "url": self.current_url,
                         "event": event or ("http_throttled" if status == 429 else "http_unavailable")})
        self.state["circuit_openings"] = openings
        delay = min(self.MAX_PAUSE, self.MIN_PAUSE * 2 ** min(count - 1, 7))
        delay = max(delay, retry_seconds(retry_after, self.clock()))
        self.state.update(mode="open", failure_count=count,
                          reason="provider throttled" if status == 429 else "provider unavailable",
                          http_status=status, next_attempt=self.clock() + delay, probe_url=self.accepted_probe())
        self.state['provider_event']=event or ('http_throttled' if status==429 else 'http_unavailable')
        self.save()
        self._pause_with_repair(self.state["reason"], "provider circuit opened; shared cooldown persisted")

    def accepted_probe(self):
        probe = self.state.get("probe_url")
        entry = self.done.get(probe, {})
        accepted=self.state.get('probe_accepted')
        return probe if accepted is not False and (entry.get("job_id") or entry.get("capture")) else None

    def probe_needs_repair(self, reason: str):
        # Keep probe_url and its accepted job/capture in the ledger and journal.
        self.state.update(mode="probe_blocked", reason=reason, next_attempt=0)
        self.save()
        self._pause_with_repair(reason, "accepted recovery canary requires owned reconciliation")

    def _pause_with_repair(self, reason: str, message: str):
        try:
            self._repair(reason)
        except (OSError, ValueError, KeyError, TypeError) as error:
            self.state["repair_record_error"] = type(error).__name__
            self.save()
        raise Paused(message)

    def _repair(self, reason: str):
        path = self.directory / "repair.json"
        old = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        identity = hashlib.sha256(reason.encode()).hexdigest()[:16]
        same = old.get("incident_id") == identity and old.get("status") == "open"
        atomic_json(path, {
            "schema": 1, "incident_id": identity, "status": "open", "reason": reason,
            "owner": "MemoryCoreChatGPT", "repair_issue": 407,
            "first_seen_at": old["first_seen_at"] if same else timestamp(self.clock()),
            "last_seen_at": timestamp(self.clock()),
            "occurrences": old.get("occurrences", 0) + 1 if same else 1,
            "next_eligible_attempt_at": timestamp(self.state["next_attempt"]),
        })

    def mark_recovered(self, reason: str):
        """Authorized operator recovery after a verified canary with the current keys."""
        self.state.update(
            mode="healthy",
            failure_count=0,
            next_attempt=0,
            next_submission_at=0,
            probe_url=None,
            reason=reason,
            http_status=200,
        )
        self.save()
        repair = self.directory / "repair.json"
        if repair.exists():
            data = json.loads(repair.read_text(encoding="utf-8"))
            data.update(status="recovered", recovered_at=timestamp(self.clock()), reason=reason)
            atomic_json(repair, data)

    def reconcile(self, done: dict, previously_verified: set[str]):
        newly_verified = [u for u, e in done.items() if e.get("status") == "verified"
                          and u not in previously_verified]
        if newly_verified:
            self.state["last_verified_progress_at"] = timestamp(self.clock())
        probe = self.state.get("probe_url")
        if self.state["mode"] in {"half_open", "probe_blocked"} and probe:
            entry = done.get(probe, {})
            if (entry.get("status") == "verified" and entry.get('capture') and self.state.get('probe_accepted') is not False
                    and (not self.state.get('probe_previous_capture') or entry.get('capture')!=self.state.get('probe_previous_capture'))):
                self.state.update(mode="healthy", failure_count=0, next_attempt=0,
                                  probe_url=None, reason="verified recovery canary", inconclusive_canaries=0)
                repair = self.directory / "repair.json"
                if repair.exists():
                    data = json.loads(repair.read_text(encoding="utf-8"))
                    data.update(status="recovered", recovered_at=timestamp(self.clock()))
                    atomic_json(repair, data)
            elif self.state["mode"] == "half_open" and entry.get("status") in {"retry", "unverified"}:
                # #1359 C: this source's own capture did not confirm. That is
                # inconclusive about archive.org; probe with another source soon.
                self._inconclusive_canary("canary inconclusive")
            elif self.state["mode"] == "half_open" and entry.get("status") in {"failed", "verified"}:
                # A source-specific rejection does not certify provider recovery.
                self.state.update(probe_url=None, next_attempt=self.clock() + self.MIN_PAUSE,
                                  reason="canary unverified; next bounded probe deferred")
        self.save()

    def health(self, done: dict, outcome: str, recovery_counts=None, stale_counts=None):
        counts = Counter(e.get("status", "unknown") for e in done.values())
        pending = [e.get("last") for e in done.values()
                   if e.get("status") in {"pending", "retry"} and e.get("last")]
        awaiting = bool(self.state["mode"] == "half_open" and self.accepted_probe())
        health = {
            "schema": 1, "checked_at": timestamp(self.clock()), "owner": "server-wayback-queue",
            "outcome": outcome, "mode": self.state["mode"],
            "reason": self.state.get("reason"), "http_status": self.state.get("http_status"),
            "next_eligible_attempt_at": None if self.state["mode"] in {"auth_blocked", "probe_blocked"} or awaiting else
                timestamp(max(self.state["next_attempt"], self.state.get("next_submission_at", 0))),
            "awaiting_canary_verification": awaiting,
            "last_submission_attempt_at": self.state.get("last_submission_attempt_at"),
            "last_verified_progress_at": self.state.get("last_verified_progress_at"),
            "ledger_status_counts": dict(counts),
            "oldest_pending_activity_at": min(pending) if pending else None,
            "repair_issue": 407 if self.state["mode"] != "healthy" else None,
            "process_success_is_capture_success": False,
        }
        if recovery_counts is not None:
            health['failed_recovery_counts'] = recovery_counts
        if stale_counts is not None:health['stale_job_counts']=stale_counts
        health['provider_event']=self.state.get('provider_event')
        health['provider_failure_count']=self.state['failure_count']
        health['account_capacity']=self.state.get('account_capacity')
        health['capacity_checked_at']=timestamp(self.state.get('capacity_checked_at'))
        health['source_limits_active']=sum(v>self.clock() for v in self.state.get('source_limits',{}).values())
        health['circuit_openings_24h']=sum(1 for o in self.state.get('circuit_openings',[])
                                           if isinstance(o,dict) and self.clock()-o.get('at',0)<=self.OPENINGS_KEEP)
        health['inconclusive_canaries']=self.state.get('inconclusive_canaries',0)
        atomic_json(self.directory / "health.json", health)
        return health

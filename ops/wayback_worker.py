#!/usr/bin/env python3
"""Wayback Machine save queue, run on the VPS by a systemd timer.

Anyone (Claude, Grok) adds URLs to ops/wayback/queue.txt in billbisco/swccg-wiki and
pushes. Each run this worker submits queued URLs to archive.org's authenticated Save Page Now 2
API (SPN2) ONE AT A TIME, paced at about 6 saves/min, polls each job by job_id, checks the
capture really loads, and records results in ops/wayback/done.json:

    {"<url>": {"capture": "https://web.archive.org/web/<ts>/<url>", "status": "ok",
               "tries": 1, "last": "2026-10-10T16:00:00Z", "job_id": "spn2-..."}}

status: pending (submitted, not yet confirmed) | verified (capture fetched as id_ and matches
the live source: sha256 for files, page text for HTML; this is "opened and checked") |
unverified (capture loads but does not match, or the source could not be fetched; look at it)
| ok (capture loads, not verified yet; the worker verifies these each run, newest first) |
retry (save or check failed; retried later, up to MAX_TRIES) | failed (gave up after MAX_TRIES).

Each run confirms only the newest PENDING_CONFIRM_CAP pending jobs whose last
activity is within PENDING_CONFIRM_MAX_AGE (default 40 jobs / 2 hours). Older
pending rows are not polled; after STALE_PENDING_AGE they are resubmitted (SPN2
answers with the recent capture if the dead job did finish). Entries that failed on a
transient archive.org error are retried after FAILED_RETRY_AGE. Two verify lanes:
the VPS worker tries to open the capture (lane 1); a connection refused / timeout
there is a confirm miss, not a save pause — this PC (manpc) retries (lane 2) via
`ops/wayback_verify_manpc.py` dropping receipts in verify-inbox. HTTP 401/429/5xx
on the Save Page Now API still opens the provider circuit. Stalled jobs are poked
with ?copy=2, not by polling a dead job_id forever. A refusal that reaches the
registry owner's capture check, or escapes a step (#1375), sets the shared
"network_refused" cooldown, saves done.json and ends the run with exit 0. URLs
go on the wire IRI-safe (wire_url); the ledger keeps them exactly as queued.

Verified https://swccg.com/snapshots/… URLs: after verify, delete the staging file under
/opt/swccg-res/snapshots/ only when a wiki article or File page already cites a Wayback
URL of that exact snapshot path (cite-before-delete; 2026-10-13 prune rule).
The cite index is the wiki DB externallinks table (ns0 and ns6, Wayback host, snapshot path;
File pages count since swccg-guild/work#1530: a snapshot cited only there was never
re-checked, so a capture that later vanished from the Wayback Machine stayed "verified"). Do
not use truncated exturlusage of all web.archive.org/web/ links — that list fills with
DeckTech/YouTube and misses snapshot cites. Wiki File: pages and archive.org items stay.
Uncited verified files stay on disk. KEEP-UNCITED logs only when the staging file still exists.

Bots: push the URL to queue.txt, then read done.json. Cite the capture once status is "verified".
No Wayback access from the bot's own machine is needed.

Auth: archive.org S3-style keys, IA_S3_ACCESS / IA_S3_SECRET, read from the environment or
from KEYS_FILE (root-only, chmod 600, outside any git repo). They are never logged or committed.
Without keys the worker uses anonymous GET /save/<url>. A rejected credential
never falls back to anonymous submissions: it pauses until an authorized key
change, followed by one verified recovery canary. All producers use this owner.

Never queue live forum.starwarsccg.org / www.starwarsccg.org URLs: the worker skips them.

Usage: wayback_worker.py REPO_DIR [--minutes 10]
"""
from __future__ import annotations

import argparse
import collections
import contextlib
import functools
import hashlib
import html
import http.client
import json
import math
import re
import signal
import socket
import subprocess
import threading
import zlib
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gitsync import commit_and_push, reset_to_origin  # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from wayback_cdx_settle import batch_checked  # noqa: E402
from wayback_cdx_settle import local_file as batch_local_file, sha1_b32 as batch_sha1_b32  # noqa: E402,F401
from preservation_owner import OwnerAdapter, load_allowed_objects  # noqa: E402
import preservation_policy  # noqa: E402
from preservation_suppression import suppressed_source, suppressed_url  # noqa: E402
from preservation_native import is_native_capture_url, NATIVE_REPRESENTATION, validate_native_mirror
from preservation_registry import iter_records, object_state
from preservation_contracts import registration_object_id  # noqa: E402
from wayback_control import Busy, Control, Paused, atomic_json  # noqa: E402
import failed_capture_recovery as recovery  # noqa: E402
import wayback_reliability as reliability  # noqa: E402
import wayback_pace as pace  # noqa: E402
import wayback_problems as problems  # noqa: E402
import wayback_health_alert as health_alert  # noqa: E402

UA = "swccg-wiki-preservation/1.0 (https://github.com/billbisco/swccg-wiki; wayback queue)"
QUEUE = "ops/wayback/queue.txt"
DONE = "ops/wayback/done.json"
KEYS_FILE = Path(os.environ.get("IA_KEYS_FILE", "/etc/swccg-ops/archive-org-s3.env"))
MAX_TRIES = 6
GAP_S = Control.SUBMISSION_GAP  # initial gap floor before pace-state.json exists (#1375)
# Initial submit allowance before pace-state.json exists; afterwards
# wayback_pace tunes it per run (#1375). 0 = wayback_pace.DEFAULT_INITIAL.
MAX_SUBMITS_PER_RUN = int(os.environ.get("WAYBACK_MAX_SUBMITS") or "0")
RETRY_AFTER = timedelta(minutes=30)
CHECK_AFTER = timedelta(minutes=10)   # anonymous captures only
PENDING_CONFIRM_MAX_AGE = timedelta(hours=2)  # skip stalled pending job_ids
PENDING_CONFIRM_CAP = 40                      # max status polls per run (newest first)
STALE_PENDING_AGE = timedelta(hours=24)       # a pending job this old is dead: resubmit it
FAILED_RETRY_AGE = timedelta(days=7)          # failed on a transient error, retried once a week
# 401: the 14 Nov credential outage (fixed; a new 401 still sets auth_blocked before
# any save). Host limit and "same snapshot" are per-day archive.org answers. (#1340)
TRANSIENT_ERRORS = ("stalled spn2", "connection refused", "errno 111", "timed out", "429", "503", "502",
                    "http error 401", "host has been already captured", "same snapshot had been made",
                    "archive.org pushback", "per-url limit")
BANNED_HOSTS = {"forum.starwarsccg.org", "www.starwarsccg.org", "starwarsccg.org"}
SNAPSHOT_HOSTS = {"swccg.com", "www.swccg.com"}
WIKI_API = "https://wiki.swccg.com/api.php"
WIKI_DB_CONTAINER = os.environ.get("SWCCG_WIKI_DB_CONTAINER", "swccg_wiki_db")
WB_SNAPSHOT = re.compile(
    r"^https?://web\.archive\.org/web/\d{14}[a-z_]*/(?:https?://)?(?:www\.)?swccg\.com/snapshots/(.+)$",
    re.I,
)
# MediaWiki 1.43 externallinks.el_to_path for a Wayback snapshot cite:
# /web/20261011191428/https://swccg.com/snapshots/pc/foo.html
WB_SNAPSHOT_IN_PATH = re.compile(
    r"(?:https?://)?(?:www\.)?swccg\.com/snapshots/(.+)$",
    re.I,
)
WIKI_CITE_SQL = """
SELECT DISTINCT el_to_path
FROM externallinks e
JOIN page p ON p.page_id = e.el_from
WHERE p.page_namespace IN (0, 6)
  AND e.el_to_domain_index LIKE '%archive.web%'
  AND e.el_to_path LIKE '%swccg.com/snapshots/%'
"""


def snapshot_root() -> Path:
    return Path(os.environ.get("SWCCG_SNAPSHOT_ROOT", "/opt/swccg-res/snapshots"))


def snapshot_log() -> Path:
    return Path(os.environ.get("SWCCG_SNAPSHOT_LOG", str(snapshot_root() / "DELETED-after-wayback.log")))


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):  # keep the 302 so we can read Location
        return None


OPENER = urllib.request.build_opener(NoRedirect)


class Throttled(Exception):
    def __init__(self, message, status=None, retry_after=None, event=None):
        super().__init__(message)
        self.status, self.retry_after = status, retry_after
        self.event=event


class ScopedLimit(Exception):
    def __init__(self,event,retry_after=None):self.event,self.retry_after=event,retry_after


ACTIVE_CONTROL = None


def control_directory(repo: Path) -> Path:
    """Shared by every checkout run as the same server account, outside Git resets."""
    return Path(os.environ.get("WAYBACK_CONTROL_DIR", str(Path.home() / ".local/state/swccg-wayback")))


def save_api_url(url: str) -> bool:
    try:
        parts = urllib.parse.urlsplit(url)
    except ValueError:
        return False
    host = (parts.hostname or "").lower()
    path = parts.path or ""
    return host in {"web.archive.org", "archive.org"} and (path == "/save" or path.startswith("/save/"))


def availability_api_url(url: str) -> bool:
    try:
        parts = urllib.parse.urlsplit(url)
    except ValueError:
        return False
    host = (parts.hostname or "").lower()
    path = parts.path or ""
    return host == "archive.org" and path.startswith("/wayback/available")


def archive_response(url: str, status: int, headers=None):
    """Pause new saves on Save Page Now / availability HTTP throttle or auth failure.

    Opening a replay page (web.archive.org/web/...) is lane-1 confirm. HTTP there
    does not pause submissions; manpc is lane 2.
    """
    if not ACTIVE_CONTROL:
        return
    if status == 401 and save_api_url(url):
        ACTIVE_CONTROL.authentication_failed()
        return
    if status in {403, 429} or status >= 500:
        if save_api_url(url) or availability_api_url(url):
            ACTIVE_CONTROL.provider_failed(status, (headers or {}).get("Retry-After"))


def archive_transport_failed(url: str):
    """TCP/DNS miss reaching Wayback. Lane 1 skips confirm/verify; lane 2 retries.

    Does not pause new Save Page Now submits.
    """
    return


_URI_SAFE = "!#$%&'()*+,/:;=?@[]~"
_NEEDS_QUOTE = re.compile(r"[^\x21-\x7e]")


def wire_url(url: str) -> str:
    """IRI -> URI for the request line only (#1375).

    http.client encodes the request line as ASCII, so a queued URL with a
    non-ASCII character (a wiki file name with "ø") raised UnicodeEncodeError
    and crashed the run. Non-ASCII, spaces and control characters in the path,
    query and fragment become UTF-8 %XX; existing %XX escapes and reserved
    characters are kept as they are, and a non-ASCII host becomes IDNA.
    done.json and queue.txt keep the URL exactly as queued; only the wire
    form changes.
    """
    if not _NEEDS_QUOTE.search(url):
        return url
    quote = lambda v: urllib.parse.quote(v, safe=_URI_SAFE)  # noqa: E731
    try:
        parts = urllib.parse.urlsplit(url)
        netloc = parts.netloc
        if _NEEDS_QUOTE.search(netloc):
            userinfo, at, hostport = netloc.rpartition("@")
            host, colon, port = hostport.partition(":")
            try:
                host = host.encode("idna").decode("ascii")
            except UnicodeError:
                host = quote(host)
            netloc = (quote(userinfo) + at if at else "") + host + colon + port
        return urllib.parse.urlunsplit((parts.scheme, netloc, quote(parts.path),
                                        quote(parts.query), quote(parts.fragment)))
    except ValueError:
        return quote(url)


def refused(ex: BaseException | None) -> bool:
    """True when ex, or an exception it was raised from, is a refused/reset connection."""
    for _ in range(8):
        if ex is None:
            return False
        if _refused(ex):
            return True
        ex = ex.__cause__ or ex.__context__
    return False


def provider_refused(control, error: BaseException | None = None, *, pause: bool = True) -> None:
    """web.archive.org refused our connection: back off through the existing
    capacity cooldown (provider_event "network_refused", next_attempt at least
    Control.MIN_PAUSE ahead), the same one a refused account-status read sets.

    Raises Paused (the normal "save state, stop this run, exit 0" path) unless
    pause=False. Never retries: a refusal means back off (#1375 D5). Errors
    that are not refusals (timeouts, replay 429/5xx) record nothing here."""
    if error is not None and not refused(error):
        return
    if control is None or not hasattr(control, "capacity_wait"):
        return
    try:
        control.capacity_wait("network_refused")
    except Paused:
        if pause:
            raise


def now() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def iso(t: datetime) -> str:
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def parse(s: str) -> datetime:
    """Read aware persisted ISO 8601 timestamps without losing their precision."""
    value = datetime.fromisoformat(s)
    if value.tzinfo is None:
        raise ValueError("ledger timestamp requires an explicit UTC offset")
    return value.astimezone(timezone.utc)


def load_keys() -> str | None:
    acc, sec = os.environ.get("IA_S3_ACCESS"), os.environ.get("IA_S3_SECRET")
    if not (acc and sec) and KEYS_FILE.exists():
        vals = {}
        for line in KEYS_FILE.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if "=" in line and not line.startswith("#"):
                k, v = line.split("=", 1)
                vals[k.strip().removeprefix("export ").strip()] = v.strip().strip("'\"")
        acc, sec = vals.get("IA_S3_ACCESS"), vals.get("IA_S3_SECRET")
    return f"LOW {acc}:{sec}" if acc and sec else None


AUTH = load_keys()


def banned(url: str) -> bool:
    try:
        host = (urllib.parse.urlsplit(url).hostname or "").lower()
    except ValueError:
        return False
    return host in BANNED_HOSTS


def submit_request(req: urllib.request.Request) -> bool:
    """The Save Page Now submit itself (POST /save), not a job or account status read."""
    return req.get_method() == "POST" and urllib.parse.urlsplit(req.full_url).path == "/save"


def _json(req: urllib.request.Request) -> dict:
    try:
        with urllib.request.urlopen(req, timeout=90) as resp:
            archive_response(req.full_url, resp.status, resp.headers)
            payload=json.loads(resp.read().decode("utf-8", "replace") or "{}")
            if isinstance(payload,dict) and resp.headers.get('Retry-After'):
                payload['_response_retry_after']=resp.headers.get('Retry-After')
            return payload
    except urllib.error.HTTPError as e:
        if not (e.code >= 500 and submit_request(req)):
            archive_response(req.full_url, e.code, e.headers)
        # For a 5xx on the submit, the save loop's Throttled handler records the attempt on the
        # row and then opens the circuit, or holds a repeat offender alone. Opening it
        # here raised Paused first and skipped both: youtu.be/fAovLhw4U5g opened the
        # circuit twice within 25 min on 24 Dec 2026 (#1359).
        if e.code == 429 or e.code >= 500:
            raise Throttled(f"HTTP {e.code}", e.code, (e.headers or {}).get("Retry-After")) from e
        raise
    except (urllib.error.URLError, TimeoutError, ConnectionError):
        archive_transport_failed(req.full_url)
        raise


_CODE = re.compile(r"^[a-z0-9:._-]{1,60}$")


def limit_code(payload) -> str:
    """' [status_ext]' when SPN2 gave a short machine code; never message text or URLs."""
    code = payload.get("status_ext") if isinstance(payload, dict) else None
    code = code.strip().lower() if isinstance(code, str) else ""
    return f" [{code}]" if _CODE.match(code) else ""


# #1359 B: pushback that can be one URL's own problem rather than archive.org's.
URL_SCOPED_EVENTS = frozenset({"unknown_limit", "http_unavailable"})
# A per-URL limit does not use up one of the run's submits, up to this many
# a run (the extra Save Page Now requests stay bounded).
SCOPED_EXTRA_PER_RUN = 3
CAPACITY_FRESH_S = 600


def capacity_free(control) -> bool:
    """The account check made just before this submit still showed free sessions and captures."""
    cap = control.state.get("account_capacity") or {}
    try:
        fresh = 0 <= control.clock() - float(control.state.get("capacity_checked_at") or 0) <= CAPACITY_FRESH_S
    except (TypeError, ValueError):
        return False
    if not fresh or not isinstance(cap.get("available"), int) or cap["available"] <= 0:
        return False
    if isinstance(cap.get("daily_captures"), int) and isinstance(cap.get("daily_captures_limit"), int):
        return cap["daily_captures"] < cap["daily_captures_limit"]
    return True


def url_scoped(control, url: str, ex: "Throttled", run_unknown: int) -> tuple[str | None, int]:
    """(reason, earlier pushbacks) when this pushback is held against url alone (#1359 B).

    * An unknown "limit" answer to one submit while the account still has free
      sessions and captures is that URL's limit, not the provider's; a second
      one in the same run on another URL does open the circuit.
    * A URL that already met provider pushback within Control.PUSHBACK_WINDOW
      (unknown limit or HTTP 5xx) backs off on its own row instead of opening
      the circuit again. One bad URL can open the circuit at most once a week.
    HTTP 429 and account session/daily limits always stay provider-wide.
    """
    event = ex.event or ("http_throttled" if ex.status == 429 else "http_unavailable")
    if event not in URL_SCOPED_EVENTS:
        return None, 0
    earlier = control.url_pushbacks(url)
    control.note_url_pushback(url, event)
    if earlier:
        return f"{event}: this URL met {earlier} earlier pushback(s) within 7 days", earlier
    if event == "unknown_limit" and run_unknown == 0 and capacity_free(control):
        return "unknown_limit while the account showed free sessions and captures", 0
    return None, earlier


def attempt_entry(e: dict | None, tries: int, error: str) -> dict:
    """The row after a refused attempt: tries and last always move on (#1359 B)."""
    return {"capture": (e or {}).get("capture", ""), "status": "retry" if tries < MAX_TRIES else "failed",
            "tries": tries, "last": iso(now()), "error": error[:120]}


def canary_rank(url: str) -> int:
    """Half-open canary preference (#1359 C): swccg.com pages and snapshots confirm
    reliably; raw upload and raw GitHub files fail to confirm about half the time."""
    try:
        parts = urllib.parse.urlsplit(url)
    except ValueError:
        return 3
    host, path = (parts.hostname or "").lower(), parts.path
    raw = path.startswith("/wiki/images/") or host == "raw.githubusercontent.com"
    if host in SNAPSHOT_HOSTS and not raw:
        return 0
    return 2 if raw else 1


def spn2_submit(url: str, force: bool = False) -> dict:
    data = urllib.parse.urlencode({"url": url, "if_not_archived_within": "1m" if force else "30d"}).encode()
    req = urllib.request.Request("https://web.archive.org/save", data=data, method="POST", headers={
        "User-Agent": UA, "Accept": "application/json", "Authorization": AUTH,
        "Content-Type": "application/x-www-form-urlencoded"})
    j = _json(req)
    if not j.get("job_id") and "same snapshot had been made" in str(j.get("message", "")):
        j["recent"] = latest_capture(url)
        if j["recent"]:
            return j
    if not j.get("job_id"):
        event=reliability.classify(j)
        retry_after=j.get('_response_retry_after')
        if event in {'url_daily_limit','target_host_limit','target_redirects'}:raise ScopedLimit(event,retry_after)
        if event:
            # #1359: keep only the provider's short status code, so the next
            # unknown message can be identified in the journal.
            raise Throttled(event+limit_code(j),retry_after=retry_after,event=event)
        recent='same snapshot had been made' in str(j.get('message','')).lower()
        raise RuntimeError('no job_id: already archived' if recent else 'no job_id: unclassified response')
    return j


def spn2_user_status():
    req=urllib.request.Request('https://web.archive.org/save/status/user?_t='+str(int(time.time())),headers={'User-Agent':UA,'Accept':'application/json','Authorization':AUTH})
    payload=_json(req); cap=reliability.capacity(payload)
    if cap is None: print('CAPACITY-ERR unreadable status keys',sorted(payload)[:12] if isinstance(payload,dict) else type(payload).__name__,flush=True)
    return cap


CAPACITY_RECHECK_S = 90


def _refused(ex):
    import errno
    r=getattr(ex,'reason',ex)
    return isinstance(r,(ConnectionRefusedError,ConnectionResetError)) or getattr(r,'errno',None) in (errno.ECONNREFUSED,errno.ECONNRESET)


def ensure_capacity(control):
    """One fresh account check per bounded submission window; never guess capacity."""
    if not AUTH:return
    checked=control.state.get('capacity_checked_at',0)
    cached=control.state.get('account_capacity')
    age=control.clock()-checked
    # Local slots used up: ask the account again once the last check is a
    # minute and a half old, since finished jobs free their slots.
    spent=cached and control.state.get('capacity_remaining',cached.get('available',0))<=0
    if not cached or not 0<=age<(CAPACITY_RECHECK_S if spent else 300):
        try: cached=spn2_user_status()
        except Paused:raise
        except (OSError,ValueError,TypeError) as ex:
            cached=None; print('CAPACITY-ERR',type(ex).__name__,str(ex)[:120],flush=True)
            # web.archive.org refusing or resetting our connections is its own
            # cooldown signal: keep the long wait rather than knocking again soon.
            if _refused(ex):control.capacity_wait('network_refused')
        control.state.update(capacity_checked_at=control.clock(),account_capacity=cached,capacity_remaining=cached['available'] if cached else None)
        control.save()
    if cached is None:control.capacity_wait('capacity_unknown')
    if 'daily_captures_limit' in cached and 'daily_captures' in cached and cached['daily_captures']>=cached['daily_captures_limit']:control.capacity_wait('account_daily_limit','86400')
    if control.state.get('capacity_remaining',cached['available'])<=0:control.capacity_wait('account_sessions')


def consume_capacity(control):
    if AUTH and control.state.get('account_capacity'):
        control.state['capacity_remaining']=max(0,control.state.get('capacity_remaining',control.state['account_capacity']['available'])-1)
        control.save()


def latest_capture(url: str) -> str:
    """Newest existing capture of url (used when SPN2 skips a URL archived within 30d)."""
    q = "https://archive.org/wayback/available?url=" + urllib.parse.quote(url, safe="")
    try:
        with urllib.request.urlopen(urllib.request.Request(q, headers={"User-Agent": UA}), timeout=60) as r:
            archive_response(q, r.status, r.headers)
            snap = json.loads(r.read().decode()).get("archived_snapshots", {}).get("closest") or {}
    except Paused:
        raise
    except urllib.error.HTTPError as error:
        archive_response(q, error.code, error.headers)
        return ""
    except (urllib.error.URLError, TimeoutError, ConnectionError):
        archive_transport_failed(q)
        return ""
    except Exception:  # noqa: BLE001
        return ""
    cap = snap.get("url", "")
    return cap.replace("http://web.archive.org", "https://web.archive.org") if snap.get("available") else ""


def spn2_status(job_id: str) -> dict:
    req = urllib.request.Request("https://web.archive.org/save/status/" + job_id,
                                 headers={"User-Agent": UA, "Accept": "application/json", "Authorization": AUTH})
    return _json(req)


def save_anon(url: str) -> str:
    req = urllib.request.Request(wire_url("https://web.archive.org/save/" + url), headers={"User-Agent": UA})
    try:
        resp = OPENER.open(req, timeout=90)
        archive_response(req.full_url, resp.status, resp.headers)
        loc = resp.headers.get("Location") or resp.geturl()
    except urllib.error.HTTPError as e:
        archive_response(req.full_url, e.code, e.headers)
        if e.code in (301, 302, 303, 307, 308) and e.headers.get("Location"):
            loc = e.headers["Location"]
        elif e.code == 429 or e.code >= 500:
            raise Throttled(f"HTTP {e.code}", e.code, (e.headers or {}).get("Retry-After")) from e
        else:
            raise
    if "/web/" not in loc:
        raise RuntimeError(f"no capture in redirect: {loc[:120]}")
    if loc.startswith("/"):
        loc = "https://web.archive.org" + loc
    return loc


def submit_capture(url: str, entry: dict | None, session: dict) -> dict:
    """Rejected authentication requires repair, never a new anonymous retry lane."""
    if ACTIVE_CONTROL and suppressed_url(ACTIVE_CONTROL.directory / "registry", url):
        raise PermissionError("exact withdrawn source cannot be submitted")
    if session["authenticated"]:
        try:
            return spn2_submit(url, force=True) if (entry or {}).get("recapture") else spn2_submit(url)
        except urllib.error.HTTPError as ex:
            if ex.code != 401:
                raise
            if ACTIVE_CONTROL:
                ACTIVE_CONTROL.authentication_failed()
            raise
    return {"anonymous_capture": save_anon(url)}


class VerifyRetry(Exception):
    """Transient: try verifying again on a later run. side="capture" means archive.org itself failed
    (connection refused, 429, 5xx); that does not count against the entry's VERIFY_TRIES and stops
    the backlog pass for the run. Anything else (source unreachable, capture 403/404) counts."""

    def __init__(self, msg: str, side: str = "source"):
        super().__init__(msg)
        self.side = side


class CheckTimeout(VerifyRetry):
    """One check used up its whole time. Says nothing about the capture, so it costs no try."""

    def __init__(self, msg: str):
        super().__init__(msg, side="capture")


# A socket timeout limits one wait, not the check: an answer that trickles in can hold a check for
# as long as it likes. On 25 Dec 2026 that kept 18 runs busy until systemd killed them, 12 of them on
# the same page again and again (swccg-guild/work#1359).
CHECK_SECONDS = float(os.environ.get("WAYBACK_CHECK_SECONDS") or 150)
CHECK_MIN_SECONDS = 15.0
CHECK_UNTIL: float | None = None  # monotonic; _run sets it shortly after its own deadline
_CHECK_RUNNING = False


@contextlib.contextmanager
def check_limit(what: str):
    """Stop the block after CHECK_SECONDS of wall time, or sooner near the end of the run.

    A check inside a check shares the outer limit. Without SIGALRM (Windows) or outside the
    main thread there is no limit, as before."""
    global _CHECK_RUNNING
    if (_CHECK_RUNNING or not hasattr(signal, "setitimer")
            or threading.current_thread() is not threading.main_thread()):
        yield
        return
    seconds = CHECK_SECONDS
    if CHECK_UNTIL is not None:
        seconds = min(seconds, max(CHECK_MIN_SECONDS, CHECK_UNTIL - time.monotonic()))

    def ring(*_):
        if _CHECK_RUNNING:
            raise CheckTimeout(f"no complete answer in {seconds:.0f} s: {what[:80]}")

    previous = signal.signal(signal.SIGALRM, ring)
    _CHECK_RUNNING = True
    # Rings again: a broad "except" on the way may swallow the first one.
    signal.setitimer(signal.ITIMER_REAL, seconds, 5)
    try:
        yield
    finally:
        _CHECK_RUNNING = False
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)


def limited(check):
    """The whole call, with all its requests and reads, counts as one check."""
    @functools.wraps(check)
    def run_check(what, *args, **kwargs):
        with check_limit(str(what)):
            return check(what, *args, **kwargs)
    return run_check


@limited
def capture_ok(capture: str) -> bool:
    req = urllib.request.Request(wire_url(capture), headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=90) as resp:
            archive_response(capture, resp.status, resp.headers)
            return resp.status == 200
    except urllib.error.HTTPError as error:
        archive_response(capture, error.code, error.headers)
        return False
    except (CheckTimeout, urllib.error.URLError, TimeoutError, OSError, http.client.HTTPException, ValueError):
        archive_transport_failed(capture)
        return False


# ---------------------------------------------------------------------------------------------
# Verification: after a capture loads, fetch the capture's id_ URL (the bytes
# Wayback stored, without its toolbar) and compare it with the live source: sha256 for files
# (PDF, images, ...), visible page text for HTML. A match sets status "verified", which counts as
# "opened and checked" for citations, so bots only push queue.txt and read done.json.
#
#   verified    capture matches the source (verify: {"method": "sha256"|"text", ...})
#   unverified  capture loads but does not match (Cloudflare page, different file, text differs),
#               or the source could not be fetched VERIFY_TRIES times; a human or bot must look
#   ok          capture loads, verification not done yet (older entries; the worker works through
#               them each run, newest first)
# ---------------------------------------------------------------------------------------------
VERIFY_TRIES = 3
TEXT_MATCH = 0.85            # share of words the capture and the live page have in common
MAX_BODY = 20 * 1024 * 1024  # bytes kept in memory for HTML comparison (files are hashed streaming)
MAX_FETCH = 300 * 1024 * 1024
BACKLOG_SECONDS = 150        # time per run spent verifying older "ok" entries
VERIFY_GAP_S = 4             # pause between backlog verifications (archive.org refuses bursts)
STATUS_POLL_GAP_S = 3        # pause between SPN2 status polls of this run's jobs (#1375 review)
# Strict capture check (2026-10-26 false-verify fix). A capture counts only when (a) its id_ URL
# answers a real HTTP 200 at the SAME 14-digit timestamp (redirects followed only inside
# web.archive.org for the same original URL), (b) the body is not a Wayback error page, and
# (c) the CDX index lists that exact timestamp with statuscode 2xx (or a warc/revisit).
# Right after Save Page Now, replay can serve a capture from a temporary cache that never reaches
# the index; it 404s days later (seen on captures from 2026-10-20..22). Exact-URL CDX queries
# list new captures within minutes (prefix/matchType queries can miss recent rows). So:
#   ("ok")           replay 200 at the exact timestamp AND CDX lists it 2xx: durable
#   ("replay-only")  replay 200 at the exact timestamp, CDX has no row yet: may be cited
#                    (verify.index = "pending"), re-checked by the worker, never deleted on
#   False            anything else (404, error page, other capture, CDX 4xx/5xx)
# A snapshot file is deleted only on "ok", re-checked at delete time, capture >= DELETE_MIN_AGE.
CDX_API = "https://web.archive.org/cdx/search/cdx"
RECHECK_AFTER = timedelta(hours=24)    # re-check verified "replay-only" captures this often
RECHECKS_PER_RUN = 10
DELETE_MIN_AGE = timedelta(days=7)     # capture age before its staging file may be deleted
DELETE_CHECKS_PER_RUN = 25             # strict re-checks before deletes, per run
WAYBACK_ERROR_RX = re.compile(
    rb"Hrm\.|Wayback Machine doesn(?:'|&#39;|&#x27;|\xe2\x80\x99)t have that page|"
    rb"has not archived that URL|This URL has been excluded from the Wayback Machine|"
    rb"Got an HTTP \d{3} response at crawl time|<title>\s*Wayback Machine\s*</title>", re.I)


def capture_parts(capture: str) -> tuple[str, str]:
    m = re.match(r"https?://web\.archive\.org/web/(\d{14})(?:[a-z]{2}_)?/(.+)$", (capture or "").split("#")[0])
    if not m:
        raise ValueError(f"not a Wayback capture URL: {capture[:100]}")
    return m.group(1), m.group(2)


def _norm_original(u: str) -> str:
    u = urllib.parse.unquote(u.strip())
    u = re.sub(r"^(?:https?:)?//", "", u if re.match(r"^(?:https?:)?//", u) else "//" + u, flags=re.I)
    host, _, rest = u.partition("/")
    host = host.lower().removeprefix("www.").split(":")[0]
    return host + "/" + rest.rstrip("/")


def same_original(a: str, b: str) -> bool:
    return _norm_original(a) == _norm_original(b)


def capture_age(capture: str, now_t: datetime | None = None) -> timedelta | None:
    try:
        ts, _ = capture_parts(capture)
        t = datetime.strptime(ts, "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc)
    except ValueError:
        return None
    return (now_t or now()) - t


def _raw_get(url: str, limit: int = 1 << 16) -> tuple[int, dict, bytes]:
    """One GET without following redirects; returns (status, headers, first `limit` bytes)."""
    req = urllib.request.Request(wire_url(url), headers={"User-Agent": UA, "Accept": "*/*", "Accept-Encoding": "identity"})
    try:
        resp = OPENER.open(req, timeout=120)
    except urllib.error.HTTPError as e:
        archive_response(url, e.code, e.headers)
        body = b""
        try:
            body = e.read(limit) or b""
        except Exception:  # noqa: BLE001
            pass
        return e.code, dict(e.headers or {}), body
    except (urllib.error.URLError, TimeoutError, ConnectionError, OSError, http.client.HTTPException) as e:
        archive_transport_failed(url)
        raise VerifyRetry(f"{type(e).__name__}: {str(e)[:80]}", side="capture") from e
    with resp:
        archive_response(url, resp.status, resp.headers)
        try:
            return resp.status, dict(resp.headers), resp.read(limit)
        except (OSError, http.client.HTTPException) as e:
            raise VerifyRetry(f"{type(e).__name__}: {str(e)[:80]}", side="capture") from e


def cdx_rows(original: str, ts: str) -> list[list[str]]:
    q = CDX_API + "?" + urllib.parse.urlencode({"url": original, "from": ts, "to": ts, "output": "json",
                                                "fl": "timestamp,statuscode,mimetype", "limit": "20"})
    status, _, body = _raw_get(q, limit=1 << 20)
    if status == 429 or status >= 500:
        raise VerifyRetry(f"CDX HTTP {status}", side="capture")
    if status != 200:
        raise VerifyRetry(f"CDX HTTP {status}", side="capture")
    try:
        rows = json.loads(body.decode("utf-8", "replace") or "[]")
    except ValueError as ex:
        raise VerifyRetry("CDX answer is not JSON", side="capture") from ex
    return rows[1:] if rows and rows[0] and rows[0][0] == "timestamp" else rows


@limited
def strict_check(capture: str, get=None, cdx=None) -> tuple[bool, str]:
    """(True, "ok") only for a capture that really exists; else (False, reason).
    Raises VerifyRetry(side="capture") when archive.org throttles or is down (try later)."""
    get, cdx = get or _raw_get, cdx or cdx_rows
    ts, original = capture_parts(capture)
    url = f"https://web.archive.org/web/{ts}id_/{original}"
    for _hop in range(6):
        status, headers, body = get(url)
        if status == 429 or status >= 500:
            raise VerifyRetry(f"capture HTTP {status}", side="capture")
        if status in (301, 302, 303, 307, 308):
            loc = urllib.parse.urljoin(url, headers.get("Location") or headers.get("location") or "")
            m = re.match(r"https://web\.archive\.org/web/(\d{14})(?:[a-z]{2}_)?/(.+)$", loc)
            if not m or not same_original(m.group(2), original):
                return False, f"redirects off the capture: {loc[:100]}"
            if m.group(1) != ts:
                return False, f"redirects to another capture {m.group(1)} (no capture at {ts})"
            url = loc
            continue
        if status != 200:
            return False, f"capture HTTP {status}"
        if WAYBACK_ERROR_RX.search(body[:1 << 16]):
            return False, "capture is a Wayback error page"
        break
    else:
        return False, "too many redirects"
    rows = [r for r in cdx(original, ts) if r and r[0] == ts]
    if not rows:
        return True, f"replay-only: timestamp {ts} not in the CDX index yet"
    for r in rows:
        code = r[1] if len(r) > 1 else ""
        if code.startswith("2") or (code == "-" and len(r) > 2 and "revisit" in r[2]):
            return True, "ok"
    return False, f"CDX statuscode {rows[0][1] if len(rows[0]) > 1 else '?'} at {ts}"
CLOUDFLARE_RX = re.compile(r"<title>\s*(?:Just a moment\.\.\.|Attention Required! \| Cloudflare)|cf-chl-|challenge-platform", re.I)


class StatusRetry(Exception):
    """Transient: web.archive.org refused or timed out during pending confirm. Stop polling
    pending jobs for this run so new submits still get a turn."""


def archive_unreachable(ex: BaseException) -> bool:
    """True when archive.org itself is down, refusing, or throttling this client."""
    if isinstance(ex, (Throttled, StatusRetry)):
        return True
    if isinstance(ex, urllib.error.HTTPError):
        return ex.code == 429 or ex.code >= 500
    if isinstance(ex, urllib.error.URLError):
        return True
    if isinstance(ex, (TimeoutError, ConnectionError)):
        return True
    msg = str(ex).lower()
    return any(
        n in msg
        for n in (
            "111",
            "connection refused",
            "timed out",
            "timeout",
            "temporarily unavailable",
            "network is unreachable",
            "name or service not known",
            "failed to resolve",
        )
    )


def pending_age(e: dict, now_t: datetime | None = None) -> timedelta | None:
    last = e.get("last")
    if not last:
        return None
    try:
        return (now_t or now()) - parse(last)
    except (TypeError, ValueError):
        return None


def stale(e: dict, now_t: datetime | None = None) -> bool:
    """A pending job older than STALE_PENDING_AGE is never polled again (see
    pending_confirm_urls), so resubmit it; a failed entry whose error was transient
    (archive.org stalled or refused) gets a fresh round of tries after FAILED_RETRY_AGE."""
    age = pending_age(e, now_t)
    if age is None:
        return False
    if e.get("status") == "pending":
        return age > STALE_PENDING_AGE
    if e.get("status") == "failed":
        err = str(e.get("error") or "").lower()
        return age > FAILED_RETRY_AGE and any(s in err for s in TRANSIENT_ERRORS)
    return False


def pending_confirm_urls(
    done: dict,
    *,
    now_t: datetime | None = None,
    max_age: timedelta | None = None,
    cap: int | None = None,
) -> list[str]:
    """Newest pending jobs still young enough to be live SPN2 work."""
    max_age = PENDING_CONFIRM_MAX_AGE if max_age is None else max_age
    cap = PENDING_CONFIRM_CAP if cap is None else cap
    now_t = now_t or now()
    rows: list[tuple[datetime, str]] = []
    for url, e in done.items():
        if not isinstance(e, dict) or e.get("status") != "pending":
            continue
        age = pending_age(e, now_t)
        if age is None or age > max_age:
            continue
        rows.append((now_t - age, url))
    rows.sort(reverse=True)
    return [u for _, u in rows[:cap]]


def id_url(capture: str) -> str:
    """https://web.archive.org/web/<ts>/<url> -> https://web.archive.org/web/<ts>id_/<url>"""
    return re.sub(r"(/web/\d{14})(?:[a-z]{2}_)?/", r"\1id_/", capture, count=1)


def _decoder(encoding: str):
    """Wayback replays id_ captures with the Content-Encoding the site sent (usually gzip)."""
    enc = (encoding or "identity").strip().lower()
    if enc in ("", "identity"):
        return None
    if enc in ("gzip", "x-gzip"):
        return zlib.decompressobj(16 + zlib.MAX_WBITS)
    if enc == "deflate":
        return zlib.decompressobj()
    if enc == "br":
        try:
            import brotli  # type: ignore
        except ImportError as ex:
            raise VerifyRetry("brotli-encoded body and no brotli module") from ex
        return brotli.Decompressor()
    raise VerifyRetry(f"unsupported Content-Encoding {enc}")


@limited
def fetch(url: str) -> dict:
    """GET url; return status, content type, sha256 and size of the whole (decoded) body, and its
    first MAX_BODY bytes."""
    req = urllib.request.Request(wire_url(url), headers={"User-Agent": UA, "Accept": "*/*", "Accept-Encoding": "identity"})
    h, size, head = hashlib.sha256(), 0, bytearray()
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            archive_response(url, resp.status, resp.headers)
            status, ctype = resp.status, resp.headers.get("Content-Type", "")
            dec = _decoder(resp.headers.get("Content-Encoding", ""))
            while True:
                raw = resp.read(1 << 16)
                if not raw:
                    chunk = dec.flush() if dec is not None and hasattr(dec, "flush") else b""
                    if not chunk:
                        break
                else:
                    chunk = (dec.decompress(raw) if hasattr(dec, "decompress") else dec.process(raw)) if dec is not None else raw
                h.update(chunk)
                size += len(chunk)
                if len(head) < MAX_BODY:
                    head += chunk[:MAX_BODY - len(head)]
                if size > MAX_FETCH:
                    raise VerifyRetry(f"larger than {MAX_FETCH} bytes: {url[:80]}")
    except urllib.error.HTTPError as e:
        archive_response(url, e.code, e.headers)
        return {"status": e.code, "ctype": e.headers.get("Content-Type", "") if e.headers else "", "sha256": "",
                "size": 0, "body": b""}
    except (urllib.error.URLError, TimeoutError, ConnectionError, OSError, zlib.error,
            http.client.HTTPException) as e:
        archive_transport_failed(url)
        raise VerifyRetry(f"{type(e).__name__}: {str(e)[:80]}") from e
    return {"status": status, "ctype": ctype, "sha256": h.hexdigest(), "size": size, "body": bytes(head)}


def is_html(r: dict) -> bool:
    if "html" in r["ctype"].lower() or "xml" in r["ctype"].lower():
        return True
    start = r["body"][:512].lstrip().lower()
    return start.startswith((b"<!doctype html", b"<html", b"<?xml")) or b"<html" in start


def page_words(body: bytes, ctype: str = "") -> collections.Counter:
    m = re.search(r"charset=([\w-]+)", ctype or "", re.I) or re.search(rb"<meta[^>]+charset=[\"']?([\w-]+)", body[:4096], re.I)
    enc = (m.group(1).decode() if isinstance(m.group(1), bytes) else m.group(1)) if m else "utf-8"
    try:
        t = body.decode(enc, "replace")
    except LookupError:
        t = body.decode("utf-8", "replace")
    t = re.sub(r"<!--.*?-->", " ", t, flags=re.S)
    t = re.sub(r"<(script|style|noscript|template)\b.*?</\1\s*>", " ", t, flags=re.S | re.I)
    t = html.unescape(re.sub(r"<[^>]+>", " ", t))
    return collections.Counter(w.lower() for w in re.findall(r"\w+", t))


def text_match(a: collections.Counter, b: collections.Counter) -> float:
    total = max(sum(a.values()), sum(b.values()))
    return sum((a & b).values()) / total if total else 1.0


@limited
def verify(url: str, capture: str, get=None) -> tuple[str, dict]:
    """Compare a capture with its live source. Returns ("verified" | "unverified", details).
    Raises VerifyRetry when either side could not be fetched (try again later)."""
    get = get or fetch
    good, why = strict_check(capture)
    if not good:
        return "unverified", {"at": iso(now()), "capture_id": id_url(capture), "method": "strict",
                              "reason": why}
    try:
        cap = get(id_url(capture))
    except CheckTimeout:
        raise
    except VerifyRetry as ex:
        raise VerifyRetry(f"capture: {ex}", side="capture") from ex
    if cap["status"] != 200:  # 429/5xx = archive.org throttling or outage; 403/404 = this capture's problem
        side = "capture" if cap["status"] == 429 or cap["status"] >= 500 else "source"
        raise VerifyRetry(f"capture HTTP {cap['status']}", side=side)
    src = get(url)
    if src["status"] != 200:
        raise VerifyRetry(f"source HTTP {src['status']}")
    info = {"at": iso(now()), "capture_id": id_url(capture), "index": "cdx" if why == "ok" else "pending"}
    native = is_native_capture_url(url)
    if cap["sha256"] == src["sha256"] and (not native or cap["size"] == src["size"]):
        return "verified", {**info, "method": "sha256", "sha256": src["sha256"], "bytes": src["size"]}
    if native or not (is_html(src) and is_html(cap)):
        return "unverified", {**info, "method": "sha256", "reason": "file differs from the source",
                              "sha256": src["sha256"], "capture_sha256": cap["sha256"]}
    cap_text = cap["body"].decode("utf-8", "replace")
    if CLOUDFLARE_RX.search(cap_text) and not CLOUDFLARE_RX.search(src["body"].decode("utf-8", "replace")):
        return "unverified", {**info, "method": "text", "reason": "capture is a Cloudflare challenge page"}
    ratio = text_match(page_words(src["body"], src["ctype"]), page_words(cap["body"], cap["ctype"]))
    status = "verified" if ratio >= TEXT_MATCH else "unverified"
    out = {**info, "method": "text", "text_match": round(ratio, 3)}
    if status == "unverified":
        out["reason"] = f"page text matches {ratio:.0%} (< {TEXT_MATCH:.0%})"
    return status, out


OTHER_CAPTURE_RX = re.compile(r"redirects to another capture (\d{14})")


def other_capture(e: dict, info: dict) -> str:
    """The capture Wayback replays instead of e["capture"], when strict_check failed only because
    the requested timestamp redirects to another capture of the same URL; else "".

    Save Page Now can answer "success" with a timestamp that never reaches the Wayback index.
    That happens when a page that is already archived is saved again (stephenskilton.com and
    decktech.net retries, 24-25 Dec 2026, swccg-guild/work#1340): replay of the new timestamp
    redirects to the older capture. Rows meant to replace a capture (recapture, previous_capture,
    registered payloads) never adopt another one."""
    if e.get("recapture") or e.get("previous_capture") or e.get("registered_payload_sha256"):
        return ""
    if info.get("method") != "strict":
        return ""
    m = OTHER_CAPTURE_RX.match(str(info.get("reason") or ""))
    if not m:
        return ""
    try:
        ts, original = capture_parts(e.get("capture") or "")
    except ValueError:
        return ""
    alt = f"https://web.archive.org/web/{m.group(1)}/{original}"
    if m.group(1) == ts or alt == e.get("dead_capture"):
        return ""
    return alt


def adopt_other_capture(url: str, e: dict, status: str, info: dict, get=None) -> tuple[str, dict]:
    """When the capture redirects to another capture of the URL, verify that one against the live
    source. A match is adopted (e["capture"] changes, status "verified"); otherwise the original
    result is kept, with the attempt noted. VerifyRetry(side="capture") is raised to the caller."""
    alt = other_capture(e, info) if status == "unverified" else ""
    if not alt:
        return status, info
    time.sleep(VERIFY_GAP_S)
    try:
        alt_status, alt_info = verify(url, alt, get)
    except VerifyRetry as ex:
        if ex.side == "capture":
            raise
        alt_status, alt_info = "unverified", {"error": str(ex)[:120]}
    except (ValueError, http.client.HTTPException) as ex:
        alt_status, alt_info = "unverified", {"error": f"{type(ex).__name__}: {ex}"[:120]}
    if alt_status == "verified":
        alt_info = {**alt_info, "adopted_from": e["capture"],
                    "adopted_reason": "the newer save never reached the Wayback index; "
                                      "this capture matches the live source"}
        print("ADOPTED", url, alt, flush=True)
        e["capture"] = alt
        return alt_status, alt_info
    info = {**info, "adopt": {"capture": alt, "at": iso(now()),
                              "result": alt_info.get("reason") or alt_info.get("error") or alt_status}}
    return status, info


# archive.org refuses our address after a handful of page requests, and a refusal ends the run. While
# the checks of older rows came first, 11 of 31 runs ended without a single save (25 Dec 2026, 18:00
# to 26 Dec, 01:46 UTC). So saves go first and the checks keep this much time at the end (#1359).
CHECK_RESERVE_S = 180
ADOPT_SECONDS = 60           # per run: unverified rows that may adopt another capture (#1340)


ADOPT_WAIT = timedelta(hours=6)  # a page that gave no answer lets the others go first


def adoption_candidates(done: dict) -> list[str]:
    """Unverified rows whose capture only redirected to another capture and that were not tried yet."""
    def waiting(e):
        since = (e.get("verify") or {}).get("adopt_wait")
        return bool(since) and now() - parse(since) < ADOPT_WAIT
    rows = [u for u, e in done.items() if isinstance(e, dict) and e.get("status") == "unverified"
            and e.get("capture") and not batch_checked(u)
            and not (e.get("verify") or {}).get("adopt") and not waiting(e)
            and other_capture(e, e.get("verify") or {})]
    return sorted(rows, key=lambda u: done[u].get("last", ""), reverse=True)


def adopt_slot(control, done: dict, changed: dict, deadline: float) -> None:
    """Step 4a: one adoption try per row, for ADOPT_SECONDS. Every row is saved before the next one,
    and a row without an answer waits ADOPT_WAIT, so the same page can't take every run."""
    stop = min(deadline - 45, time.monotonic() + ADOPT_SECONDS)
    for url in adoption_candidates(done):
        if time.monotonic() > stop:
            break
        go_on = True
        try:
            verify_entry(url, done[url])
        except VerifyRetry as ex:
            print("ADOPT-DEFER", url, str(ex)[:80], flush=True)
            done[url]["verify"] = {**(done[url].get("verify") or {}), "adopt_wait": iso(now())}
            go_on = isinstance(ex, CheckTimeout)  # a refusal is about archive.org, not this page
        except Paused:
            raise
        except Exception as ex:  # noqa: BLE001 - one bad row never ends the run (#1375)
            print("ADOPT-ERR", url, f"{type(ex).__name__}: {ex}"[:80], flush=True)
            info = dict(done[url].get("verify") or {})
            info["adopt"] = {"at": iso(now()), "result": f"{type(ex).__name__}"}
            done[url]["verify"] = info
        changed[url] = done[url]
        control.checkpoint(done, control.initial_done)
        if not go_on:
            break
        time.sleep(VERIFY_GAP_S)


def verify_entry(url: str, e: dict, get=None) -> bool:
    """Verify a loaded capture in place (status ok -> verified/unverified). Returns True if e changed."""
    if not e.get("capture"):
        return False
    try:
        status, info = verify(url, e["capture"], get)
        status, info = adopt_other_capture(url, e, status, info, get)
    except (VerifyRetry, ValueError, http.client.HTTPException) as ex:
        # ValueError: a malformed capture or a URL urllib cannot send. That row
        # counts against its own VERIFY_TRIES; it never ends the run (#1375).
        why = str(ex) if isinstance(ex, VerifyRetry) else f"{type(ex).__name__}: {ex}"
        print("VERIFY-ERR", url, why[:80], flush=True)
        if isinstance(ex, VerifyRetry) and ex.side == "capture":  # archive.org trouble: try next run
            raise
        n = e.get("verify_tries", 0) + 1
        e["verify_tries"] = n
        e["verify"] = {"at": iso(now()), "error": why[:120]}
        if n >= VERIFY_TRIES:
            e["status"] = "unverified"
            e["verify"]["reason"] = f"could not fetch after {n} tries"
        return True
    e["status"], e["verify"] = status, info
    e.pop("verify_tries", None)
    print("VERIFY", status, url, info.get("text_match", info.get("method")), flush=True)
    return True


def presubmit_verified(url: str, e: dict | None, get=None) -> bool:
    """Before a retry/failed/stale row is saved again, check the capture it already holds.

    Old retry rows often carry a good capture (e.g. a capture loaded, then the verify fetch was
    refused). Saving such a page again spends Save Page Now capacity and, for pages that are
    already archived, SPN2 can report success for a capture that never reaches the index
    (swccg-guild/work#1340, 25 Dec 2026). If the held capture (or the capture its replay redirects
    to) matches the live source, e becomes "verified" in place and True is returned. Any error,
    or archive.org trouble, returns False and the row is saved as before."""
    if not e or not e.get("capture") or e.get("status") not in ("retry", "failed", "pending"):
        return False
    if e.get("recapture") or e.get("previous_capture") or e.get("registered_payload_sha256"):
        return False
    if e.get("capture") == e.get("dead_capture") or batch_checked(url):
        return False
    probe = dict(e)
    try:
        verify_entry(url, probe, get)
    except Paused:
        raise
    except Exception as ex:  # noqa: BLE001 - a failed check only means "save it as before"
        print("PRESUBMIT-SKIP", url, f"{type(ex).__name__}: {ex}"[:80], flush=True)
        return False
    if probe.get("status") != "verified":
        return False
    probe["last"] = iso(now())
    probe["note"] = "held capture verified before a new save; not saved again"
    for key in ("error", "job_id", "verify_tries"):
        probe.pop(key, None)
    e.clear()
    e.update(probe)
    print("PRESUBMIT-VERIFIED", url, e["capture"], flush=True)
    return True


def mark_verify_deferred(e: dict, reason: str) -> None:
    """Lane 1 could not open Wayback; leave the capture for manpc (lane 2)."""
    info = dict(e.get("verify") or {})
    info.update(at=iso(now()), defer="manpc", error=reason[:120])
    e["verify"] = info


def item_error(url: str, e: dict, ex: BaseException, tag: str) -> None:
    """Record an unexpected per-row error and move on (#1375).

    The status stays as it was, so the existing rules decide what happens next:
    an "ok" row counts the miss against VERIFY_TRIES (and becomes "unverified"
    at the limit) and waits RETRY_AFTER; a pending row ages out of the confirm
    window and is resubmitted after STALE_PENDING_AGE."""
    why = f"{type(ex).__name__}: {ex}"[:120]
    print(tag, url, why, flush=True)
    if e.get("status") == "ok":
        n = e.get("verify_tries", 0) + 1
        e["verify_tries"] = n
        e["verify"] = {"at": iso(now()), "error": why}
        if n >= VERIFY_TRIES:
            e["status"] = "unverified"
            e["verify"]["reason"] = f"could not check after {n} tries"
    else:
        e["error"] = why


def canary_url(url: str) -> bool:
    """The half-open recovery canary is verified at once: the bulk CDX check
    does not run while the circuit is half-open, so deferring it there would
    leave the canary unresolved until it turns into probe_blocked (#1359)."""
    control = ACTIVE_CONTROL
    return bool(control is not None and control.state.get("mode") == "half_open"
                and control.state.get("probe_url") == url)


def try_verify(url: str, e: dict) -> None:
    """Verify right after a capture loads; replay misses leave it ok for lane 2.

    Our own files are left "ok" for the daily bulk CDX check
    (ops/wayback_cdx_settle.py), which costs one request per folder instead of
    several replay requests per file (swccg-guild/work#1340)."""
    if batch_checked(url) and not canary_url(url):
        info = dict(e.get("verify") or {})
        info.update(at=iso(now()), defer="cdx-batch")
        e["verify"] = info
        return
    try:
        verify_entry(url, e)
    except VerifyRetry as error:
        if error.side == "capture":
            mark_verify_deferred(e, str(error))
            print("VERIFY-DEFER", url, str(error)[:80], flush=True)


def verify_inbox_dir(control: Control) -> Path:
    path = control.directory / "verify-inbox"
    path.mkdir(parents=True, exist_ok=True)
    return path


def verify_candidates(done: dict, *, limit: int = 40) -> list[dict]:
    """URLs lane 2 should try: pending/ok/unverified with a capture or job_id.

    Prefer manpc-deferred rows, then live swccg.com / res.starwarsccg.org saves,
    then other https captures. Dead http://decipher.com sources go last.
    (Verification order only: res.starwarsccg.org is not ours, #1515, but its
    captures are quick to check, so it keeps its place here.)
    """
    ours = ("swccg.com", "res.starwarsccg.org", "wiki.swccg.com")
    rows = []
    for url, entry in done.items():
        if entry.get("status") not in {"ok", "pending", "unverified"}:
            continue
        if not (entry.get("capture") or entry.get("job_id")):
            continue
        rows.append({
            "url": url,
            "status": entry.get("status"),
            "capture": entry.get("capture") or "",
            "job_id": entry.get("job_id") or "",
            "defer": (entry.get("verify") or {}).get("defer") or "",
        })

    def rank(row: dict) -> tuple:
        url = row["url"]
        defer = 0 if row["defer"] == "manpc" else 1
        our = 0 if any(host in url for host in ours) else 1
        has_capture = 0 if row["capture"] else 1
        dead = 1 if url.startswith("http://decipher.com") else 0
        return (defer, dead, our, has_capture, url)

    rows.sort(key=rank)
    return rows[:limit]


def lane_of(data) -> str:
    try:
        return str(data.get("lane") or "manpc")
    except AttributeError:
        return ""


def apply_verify_inbox(control: Control, done: dict, changed: dict, *, allowed_urls=None) -> int:
    """Consume schema-1 receipts without losing unresolved or malformed evidence."""
    import base64
    applied = 0
    for path in sorted(verify_inbox_dir(control).glob("*.json")):
        if allowed_urls is not None and path.stat().st_size > 8 * 1024 * 1024:
            continue  # A scoped run does not consume unrelated/oversize evidence.
        if path.stat().st_size > 8 * 1024 * 1024:
            report_dir = control.directory / "verify-receipts" / ("oversize-" + hashlib.sha256(path.name.encode("utf-8")).hexdigest())
            report_dir.mkdir(parents=True, exist_ok=True)
            atomic_json(report_dir / "disposition.json", {"inbox_name":path.name,
                        "bytes":path.stat().st_size, "reason":"over metadata budget; original retained in inbox"})
            print("VERIFY-INBOX-ERR", path.name, "over metadata budget; retained", flush=True)
            continue
        with path.open("rb") as stream:
            raw = stream.read(8 * 1024 * 1024 + 1)
        if len(raw) > 8 * 1024 * 1024:
            print("VERIFY-INBOX-ERR", path.name, "grew over metadata budget; retained", flush=True)
            continue
        if allowed_urls is not None:
            try:
                peek = json.loads(raw)
                if not isinstance(peek, dict) or not isinstance(peek.get("updates"), dict) or not (set(peek["updates"]) & allowed_urls):
                    continue
            except (ValueError, TypeError):
                continue
        original_done = json.loads(json.dumps(done))
        digest = hashlib.sha256(raw).hexdigest()
        retained = control.directory / "verify-receipts" / digest
        retained.mkdir(parents=True, exist_ok=True)
        # Exact original bytes remain retrievable even after a fully consumed
        # inbox file is removed. Unresolved inputs also stay in the inbox.
        atomic_json(retained / "original.json", {
            "sha256":digest, "bytes":len(raw),
            "original_base64":base64.b64encode(raw).decode("ascii"),
        })
        dispositions, pending, updates = {}, {}, {}
        data = None
        try:
            data = json.loads(raw)
            if data.get("schema") != 1 or not isinstance(data.get("updates"), dict):
                raise ValueError("unsupported receipt schema")
            updates = data["updates"]
            lane = data.get("lane") or "manpc"
            for url, receipt in updates.items():
                if allowed_urls is not None and url not in allowed_urls:
                    dispositions[url] = "outside_native_cohort"
                    continue
                if not isinstance(receipt, dict) or receipt.get("status") != "verified":
                    dispositions[url] = "unsupported_receipt"
                    continue
                cap, cur = receipt.get("capture"), done.get(url)
                if not cur or not cap:
                    dispositions[url] = "missing_prior_done_or_capture"
                    continue
                if cur.get("capture") and cur["capture"] != cap and not (
                        lane == "source-gone" and receipt.get("replaces_capture") == cur["capture"]):
                    # #1518: a source-gone receipt may replace the recorded capture
                    # only when it names that exact capture.
                    dispositions[url] = "capture_conflict"
                    continue
                if cur.get("status") == "verified":
                    dispositions[url] = "already_verified"
                    continue
                cohort = getattr(control, 'failed_recovery', None)
                if cohort and url in cohort['rows']:
                    if (not recovery.eligible(sys.modules[__name__], control.directory, url)
                            or not recovery.matches_capture(sys.modules[__name__], url, cap)
                            or not recovery.proof_matches(cohort['rows'][url]['original'], receipt.get('verify') or {})):
                        dispositions[url] = 'recovery_proof_conflict'
                        continue
                stale_cohort=getattr(control,'stale_jobs',None)
                if isinstance(stale_cohort,dict) and url in stale_cohort['rows']:
                    if (not recovery.eligible(sys.modules[__name__],control.directory,url)
                        or not recovery.matches_capture(sys.modules[__name__],url,cap)
                        or not recovery.proof_matches(stale_cohort['rows'][url]['original'],receipt.get('verify') or {})):
                        dispositions[url]='stale_job_proof_conflict'; continue
                entry = dict(cur)
                info = dict(receipt.get("verify") or {})
                info["lane"] = lane
                entry.update(capture=cap, status="verified", verify=info, last=iso(now()))
                pending[url] = entry
                dispositions[url] = "applied"
        except (ValueError, TypeError, AttributeError):
            dispositions = {"$receipt":"malformed_or_unsupported"}
            pending = {}
        report = {"original_sha256":digest, "dispositions":dispositions}
        report_hash = hashlib.sha256(json.dumps(report, sort_keys=True).encode("utf-8")).hexdigest()
        atomic_json(retained / (report_hash + ".json"), report)
        done.update(pending)
        changed.update(pending)
        complete = bool(dispositions) and all(v in {"applied", "already_verified"}
                                             for v in dispositions.values())
        if lane_of(data) == "source-gone" and "$receipt" not in dispositions:
            # #1518: a one-off checked batch. Rows it could not apply are reported
            # in verify-receipts; the next batch is built fresh, so never retain it.
            complete = bool(dispositions)
        if complete:
            control.checkpoint(done, getattr(control, "initial_done", original_done))
            path.unlink()
        applied += len(pending)
        print("VERIFY-INBOX", path.name, len(pending), "applied", "complete" if complete else "retained", flush=True)
    return applied


def load(repo: Path) -> tuple[list[str], dict]:
    q = repo / QUEUE
    urls = []
    seen = set()
    if q.exists():
        for line in q.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and line not in seen:
                urls.append(line)
                seen.add(line)
    d = repo / DONE
    done = json.loads(d.read_text(encoding="utf-8")) if d.exists() else {}
    return urls, done


# Hosts that only forward to another queued host: save the target once (#1340).
ALIASES = {
    "https://stevetotheizz0.github.io/decktech_archives/": "https://www.stephenskilton.com/decktech_archives/",
}


def alias_target(url: str) -> str | None:
    for src, dst in ALIASES.items():
        if url.startswith(src):
            return dst + url[len(src):]
    return None


def ia_covered_keys() -> set[str] | None:
    """Ledger keys of own files with a SHA-1-verified archive.org item copy (#1375 D3).
    None when the ia_item_backup ledger is missing or unreadable."""
    try:
        import ia_item_backup
        rows = ia_item_backup.load_verified()
    except Exception as ex:  # never let the backup ledger stop saves
        print("IA-LEDGER unreadable", type(ex).__name__, flush=True)
        return None
    return set(rows) if rows is not None else None


# Our own wiki (pages, raw revisions, uploads). swccg.com/snapshots/ is not here:
# a snapshot is our copy of an outside page (route C), so it is outside content.
# res.starwarsccg.org is the Players Committee's site, not ours (#1515).
OWN_WIKI_HOSTS = {"swccg.com", "www.swccg.com", "wiki.swccg.com"}
# Our own GitHub repositories: GitHub and local PC clones already hold them.
OWN_GITHUB_OWNERS = {"billbisco", "swccg-guild"}
_GITHUB_HOSTS = {"github.com", "raw.githubusercontent.com", "api.github.com"}


def own_wiki_url(url: str) -> bool:
    """True for our own content (wiki pages, revisions, uploads, our GitHub repos);
    False for outside sources and our swccg.com snapshots of outside pages."""
    try:
        parts = urllib.parse.urlsplit(url)
    except ValueError:
        return False
    host = (parts.hostname or "").lower()
    if host in _GITHUB_HOSTS:
        bits = [b for b in parts.path.split("/") if b]
        if host == "api.github.com" and bits[:1] == ["repos"]:
            bits = bits[1:]
        return bool(bits) and bits[0].lower() in OWN_GITHUB_OWNERS
    if host not in OWN_WIKI_HOSTS:
        return False
    return not (host in SNAPSHOT_HOSTS and parts.path.startswith("/snapshots/"))


def item_copy_covered(ia_covered: set[str] | None):
    """url -> True when it is one of our own files with a SHA-1-verified archive.org
    item copy (that copy is its archive.org backup, #1375 D2). Always False when
    the item ledger is missing or empty."""
    if not ia_covered:
        return lambda url: False
    from ia_item_backup import ledger_key_for_url

    def covered(url: str) -> bool:
        try:
            return ledger_key_for_url(url) in ia_covered
        except Exception:  # noqa: BLE001
            return False
    return covered


def snapshot_page(url: str) -> bool:
    """An HTML page among our snapshots. archive.org shows the copy in our item as plain text, so
    only a Wayback capture can serve as its Preserved copy (swccg-guild/work#1565)."""
    parts = urllib.parse.urlsplit(url)
    return ((parts.hostname or "").lower() in SNAPSHOT_HOSTS and parts.path.startswith("/snapshots/")
            and parts.path.lower().endswith((".html", ".htm")))


def order_queue(urls: list[str], done: dict, ia_covered: set[str] | None = None) -> list[str]:
    """Walk order for saves (swccg-guild/work#1340, #1375 D3, #1515).

    1. Outside sources first (other sites, and our swccg.com snapshots of
       outside pages), then our own content (wiki, our GitHub repos), then
       anything that already has a verified archive.org item copy
       (ia_covered, ledger keys), except HTML snapshots. (#1515): back up outside
       sites before our own wiki. Within each group, never-saved URLs come
       before retries. A row demoted for a dead cited capture (recapture)
       goes before everything else (#1530): the wiki links a dead capture now.
    2. Round-robin across target hosts, so one site cannot use up its
       per-host daily allowance at archive.org and stall the rest.
    3. Skip a forwarding alias when its target is queued or saved.
    4. Hosts the worker never submits (BANNED_HOSTS) go last.
    Order within one host stays the queue.txt order.
    """
    queued = set(urls)
    tiers: dict[int, dict[str, list[str]]] = {}
    key_for = None
    if ia_covered:
        from ia_item_backup import ledger_key_for_url as key_for
    for url in urls:
        target = alias_target(url)
        if target and (target in queued or target in done):
            continue
        host = (urllib.parse.urlsplit(url).hostname or "").lower()
        rank = 1 if own_wiki_url(url) else 0
        if key_for and key_for(url) in ia_covered and not snapshot_page(url):
            rank = 2
        tier = 9 if banned(url) else rank * 2 + (0 if url not in done else 1)
        if tier != 9 and (done.get(url) or {}).get("recapture"):
            tier = -1  # #1530: the wiki cites a dead capture of this URL; replace it first
        tiers.setdefault(tier, {}).setdefault(host, []).append(url)
    out = []
    for tier in sorted(tiers):
        lanes = list(tiers[tier].values())
        i = 0
        while lanes:
            lane = lanes[i % len(lanes)]
            out.append(lane.pop(0))
            if not lane:
                lanes.remove(lane)
            else:
                i += 1
    return out


def write_done(repo: Path, done: dict) -> None:
    p = repo / DONE
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(done, indent=1, sort_keys=True) + "\n", encoding="utf-8")


def snapshot_relpath(url: str) -> str | None:
    """Relative path under /opt/swccg-res/snapshots for a swccg.com snapshot URL, or None."""
    try:
        p = urllib.parse.urlsplit(url.strip())
    except ValueError:
        return None
    if (p.hostname or "").lower() not in SNAPSHOT_HOSTS:
        return None
    parts = [x for x in p.path.split("/") if x]
    if len(parts) < 2 or parts[0] != "snapshots" or ".." in parts:
        return None
    rel = "/".join(parts[1:])
    return rel or None


def snapshot_file(url: str, root: Path | None = None) -> Path | None:
    rel = snapshot_relpath(url)
    if not rel:
        return None
    base = (root or snapshot_root()).resolve()
    dest = (base / rel).resolve()
    try:
        dest.relative_to(base)
    except ValueError:
        return None
    if dest == base:
        return None
    return dest


def capture_timestamp(capture: str) -> str:
    m = re.search(r"/web/(\d{14})", capture or "")
    return m.group(1) if m else ""


def wiki_api(params: dict) -> dict:
    req = urllib.request.Request(
        WIKI_API + "?" + urllib.parse.urlencode(params),
        headers={"User-Agent": UA},
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


def snapshot_rel_from_el_to_path(path: str) -> str | None:
    """Parse snapshot rel from externallinks.el_to_path or a full Wayback URL."""
    m = WB_SNAPSHOT.match(path or "")
    if m:
        rel = urllib.parse.unquote(m.group(1).split("#")[0].split("?")[0])
        return rel or None
    m = WB_SNAPSHOT_IN_PATH.search(path or "")
    if not m:
        return None
    rel = urllib.parse.unquote(m.group(1).split("#")[0].split("?")[0])
    if not rel or ".." in rel.split("/"):
        return None
    return rel


def wiki_snapshot_wayback_paths_from_db() -> set[str] | None:
    """All ns0 Wayback snapshot paths from MediaWiki externallinks (no 20k API cap)."""
    try:
        proc = subprocess.run(
            [
                "docker", "exec", "-i", WIKI_DB_CONTAINER,
                "sh", "-c",
                'export MYSQL_PWD="$MYSQL_PASSWORD"; mysql -N -u"$MYSQL_USER" "$MYSQL_DATABASE"',
            ],
            input=WIKI_CITE_SQL.encode("utf-8"),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=120,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as ex:
        print("WIKI-CITE-DB-ERR", type(ex).__name__, str(ex)[:80], flush=True)
        return None
    if proc.returncode != 0:
        err = (proc.stderr or b"").decode("utf-8", "replace").strip().splitlines()
        tail = err[-1][:120] if err else f"rc={proc.returncode}"
        print("WIKI-CITE-DB-ERR", tail, flush=True)
        return None
    out: set[str] = set()
    for line in proc.stdout.decode("utf-8", "replace").splitlines():
        rel = snapshot_rel_from_el_to_path(line.strip())
        if rel:
            out.add(rel)
    return out


def wiki_snapshot_wayback_paths_from_api(get_json) -> set[str]:
    """exturlusage of web.archive.org/web/ — truncated (~20k rows). Fallback only."""
    out: set[str] = set()
    cont: dict = {}
    pages = 0
    while True:
        q = {
            "action": "query", "list": "exturlusage",
            "euquery": "web.archive.org/web/",
            "euprotocol": "https",
            "eulimit": "500",
            "euprop": "title|url",
            "eunamespace": "0|6",
            "format": "json", "formatversion": "2",
        }
        q.update(cont)
        d = get_json(q)
        for e in d.get("query", {}).get("exturlusage", []):
            rel = snapshot_rel_from_el_to_path(e.get("url") or "")
            if rel:
                out.add(rel)
        pages += 1
        if "continue" not in d or pages >= 40:
            break
        cont = d["continue"]
    return out


def wiki_snapshot_wayback_paths(get_json=None) -> set[str]:
    """Relative snapshot paths that an article or File page cites via a Wayback URL."""
    if get_json is None:
        db = wiki_snapshot_wayback_paths_from_db()
        if db is not None:
            print("wiki wayback snapshot cites", len(db), "via db", flush=True)
            return db
        print("wiki wayback snapshot cites db-miss, falling back to exturlusage", flush=True)
        get_json = wiki_api
    out = wiki_snapshot_wayback_paths_from_api(get_json)
    print("wiki wayback snapshot cites", len(out), "via api", flush=True)
    return out


class DeleteBudget:
    """Strict re-checks allowed before deletes in one run (archive.org refuses bursts)."""
    left = DELETE_CHECKS_PER_RUN


def delete_check(url: str, e: dict) -> tuple[bool, str]:
    """Re-check a verified capture right before its staging file is deleted (2026-10-26)."""
    cap = e.get("capture") or ""
    age = capture_age(cap)
    if age is None or age < DELETE_MIN_AGE:
        return False, "capture younger than DELETE_MIN_AGE"
    if DeleteBudget.left <= 0:
        return False, "delete re-check budget used up this run"
    DeleteBudget.left -= 1
    try:
        ok, why = strict_check(cap)
    except VerifyRetry as ex:
        return False, f"retry: {ex}"
    except (ValueError, http.client.HTTPException) as ex:
        return False, f"retry: {type(ex).__name__}: {str(ex)[:80]}"
    finally:
        time.sleep(VERIFY_GAP_S)
    if ok and why != "ok":
        return False, "retry: " + why  # replay works but not indexed yet: keep the file
    return ok, why


def delete_verified_snapshot(url: str, e: dict, root: Path | None = None,
                             log_path: Path | None = None,
                             cited_paths: set[str] | None = None) -> bool:
    """Delete the staging file when verified AND a wiki article or File page cites a Wayback URL of that path
    AND the capture passes strict_check again now (never on the stored 'verified' alone)."""
    if e.get("status") != "verified":
        return False
    rel = snapshot_relpath(url)
    if not rel:
        return False
    fp = snapshot_file(url, root)
    if fp is None or not fp.is_file() or fp.name == "DELETED-after-wayback.log":
        return False
    if not cited_paths or rel not in cited_paths:
        print("KEEP-UNCITED", rel, flush=True)
        return False
    good, why = delete_check(url, e)
    if not good:
        print("KEEP-UNCHECKED", rel, why, flush=True)
        if not why.startswith(("retry:", "capture younger", "delete re-check budget")):
            # the stored "verified" was wrong: demote so the URL is looked at / recaptured
            demote(url, e, why, root)
            DEMOTED[url] = e
        return False
    method = (e.get("verify") or {}).get("method") or "checked"
    ts = capture_timestamp(e.get("capture") or "")
    size = fp.stat().st_size
    fp.unlink()
    line = f"{iso(now())}\tdelete\t{rel}\t{ts}\tverified ({method}) cited-on-wiki by wayback_worker\n"
    log = log_path or snapshot_log()
    try:
        log.parent.mkdir(parents=True, exist_ok=True)
        with log.open("a", encoding="utf-8") as fh:
            fh.write(line)
    except OSError as ex:
        print("DELETE-LOG-ERR", rel, ex, flush=True)
    print("DELETED", rel, size, ts, flush=True)
    return True


DEMOTED: dict[str, dict] = {}


def demote(url: str, e: dict, why: str, root: Path | None = None) -> None:
    """A stored 'verified' capture failed strict_check. swccg.com snapshots whose staging file still
    exists, and ordinary live URLs (not PC/forum hosts), are re-saved (status retry, fresh tries);
    a snapshot whose file is gone, or a banned host, becomes unverified."""
    e["dead_capture"] = e.get("capture", "")
    e["verify"] = {"at": iso(now()), "method": "strict", "reason": why[:120]}
    e["last"] = iso(now())
    fp = snapshot_file(url, root)
    live_ok = fp is None and not banned(url)  # an ordinary live URL (never PC/forum): re-save it
    if (fp is not None and fp.is_file()) or live_ok:
        e.update(status="retry", tries=0, recapture=True)
        e["last"] = iso(now() - RETRY_AFTER)
    else:
        e["status"] = "unverified"  # staging file gone or banned host: needs a person/bot
    print("DEMOTED", e["status"], url, why[:80], flush=True)


BATCH_WAIT = timedelta(hours=24)  # time the daily CDX check gets for a capture of our own files


def backlog_rows(done: dict, scope=None) -> list[str]:
    """Loaded captures that step 4 may verify now: our own overdue files first, then the rest, each
    newest first. A refusal ends the step, so a newer page of another site that is due again every
    RETRY_AFTER would otherwise keep our files waiting for ever.

    Our own files are left to the daily CDX check, but only for BATCH_WAIT. That check can only
    confirm a capture it finds. Save Page Now sometimes reports a capture that never existed, and
    such rows stayed "ok" for weeks (37 on 26 Dec 2026, swccg-guild/work#1565)."""
    def due(url, e):
        v = e.get("verify") or {}
        if batch_checked(url) and v.get("defer") == "cdx-batch":
            return now() - parse(e["last"]) >= BATCH_WAIT
        # transient verify errors wait RETRY_AFTER before the next try
        return not (v.get("error") and v.get("at") and now() - parse(v["at"]) < RETRY_AFTER)
    rows = sorted((u for u, e in done.items() if (scope is None or u in scope) and e.get("status") == "ok"
                   and e.get("capture") and due(u, e)), key=lambda u: done[u].get("last", ""), reverse=True)
    return sorted(rows, key=lambda u: not batch_checked(u))  # stable: keeps newest first in both groups


def verify_backlog_row(url: str, e: dict) -> bool:
    """verify_entry; one of our own files whose capture is missing or outdated is saved again."""
    if not verify_entry(url, e):
        return False
    if e["status"] == "unverified" and batch_checked(url):
        demote(url, e, str((e.get("verify") or {}).get("reason") or "capture does not match"))
    return True


def recheck_replay_only(done: dict, changed: dict, deadline: float) -> None:
    """Re-check verified captures that were not in CDX yet (index pending) once a day."""
    rows = []
    for url, e in done.items():
        if not isinstance(e, dict):
            continue
        v = e.get("verify") or {}
        if e.get("status") == "verified" and v.get("index") == "pending":
            last = v.get("rechecked") or v.get("at")
            try:
                if last and now() - parse(last) < RECHECK_AFTER:
                    continue
            except ValueError:
                pass
            rows.append(url)
    for url in rows[:RECHECKS_PER_RUN]:
        if time.monotonic() > deadline:
            break
        e = done[url]
        try:
            ok, why = strict_check(e["capture"])
        except CheckTimeout as ex:
            print("RECHECK-DEFER", url, str(ex)[:80], flush=True)
            e["verify"]["rechecked"] = iso(now())  # asked again after RECHECK_AFTER; the others go on
            changed[url] = e
            continue
        except VerifyRetry:
            print("archive.org not answering; replay-only recheck stops", flush=True)
            break
        except (ValueError, http.client.HTTPException) as ex:
            print("RECHECK-ERR", url, type(ex).__name__, str(ex)[:80], flush=True)
            continue
        if ok:
            e["verify"]["rechecked"] = iso(now())
            if why == "ok":
                e["verify"]["index"] = "cdx"
        else:
            demote(url, e, why)
        changed[url] = e
        time.sleep(VERIFY_GAP_S)


def prune_verified_snapshots(done: dict, root: Path | None = None,
                             log_path: Path | None = None,
                             cited_paths: set[str] | None = None) -> int:
    if cited_paths is None:
        try:
            cited_paths = wiki_snapshot_wayback_paths()
        except Exception as ex:  # noqa: BLE001
            print("WIKI-CITE-ERR skip deletes", ex, flush=True)
            return 0
    n = 0
    for url, e in done.items():
        if isinstance(e, dict) and delete_verified_snapshot(
            url, e, root, log_path, cited_paths=cited_paths
        ):
            n += 1
    if n:
        print("pruned", n, "verified snapshots", flush=True)
    return n


def confirm(url: str, e: dict) -> bool:
    """Resolve a pending entry. Returns True if it changed.

    Raises StatusRetry when web.archive.org is unreachable so the caller can
    stop the pending walk for this run.
    """
    if e.get("job_id") and AUTH:
        try:
            st = spn2_status(e["job_id"])
        except (StatusRetry, Paused):
            raise
        except Exception as ex:  # noqa: BLE001
            print("STATUS-ERR", url, str(ex)[:80], flush=True)
            if archive_unreachable(ex):
                raise StatusRetry(str(ex)[:80]) from ex
            return False
        s = st.get("status")
        if s == "pending":
            return False
        if s == "success" and st.get("timestamp"):
            e["capture"] = f"https://web.archive.org/web/{st['timestamp']}/{st.get('original_url') or url}"
            # SPN2 reported success with a timestamp; for our own files the bulk
            # CDX check confirms it later, so skip the extra replay request now.
            e["status"] = "ok" if batch_checked(url) or capture_ok(e["capture"]) else "pending"
            if e["status"] == "pending":
                e.pop("job_id", None)  # fall back to plain capture check next run
            else:
                try_verify(url, e)
        else:
            e["status"] = "retry" if e.get("tries", 1) < MAX_TRIES else "failed"
            e["error"] = str(st.get("status_ext") or st.get("message") or s)[:120]
        e["last"] = iso(now())
        print("CONFIRM", e["status"], url, e.get("capture", ""), flush=True)
        return True
    if now() - parse(e["last"]) < CHECK_AFTER:
        return False
    e["status"] = "ok" if capture_ok(e["capture"]) else ("retry" if e.get("tries", 1) < MAX_TRIES else "failed")
    e["last"] = iso(now())
    if e["status"] == "ok":
        try_verify(url, e)
    return True


def reconcile_recovery_probe(control: Control, done: dict, changed: dict, deadline: float) -> None:
    """One accepted canary bypasses the ordinary pending-job age window.

    Never resubmit an acknowledged probe merely because it was offline. Poll or
    verify it once per run; an unresolved24h outcome becomes an explicit repair.
    """
    probe = control.state.get("probe_url")
    if control.state["mode"] != "half_open" or not probe:
        return
    entry = done.get(probe)
    if not entry or not (entry.get("job_id") or entry.get("capture")):
        control.probe_needs_repair("accepted canary receipt is missing")
    if time.monotonic() > deadline - 60:
        return
    if control.state.get("probe_started_at") is None:
        try:
            value = control.state.get("last_submission_attempt_at") or entry["last"]
            date = datetime.fromisoformat(value.replace("Z", "+00:00"))
            if date.tzinfo is None:
                raise ValueError("canary time has no timezone")
            started = date.timestamp()
        except (KeyError, ValueError):
            control.probe_needs_repair("accepted canary age cannot be established")
        control.state["probe_started_at"] = started
        control.save()
    try:
        if (entry.get('status')=='pending' and control.state.get('probe_accepted')
                and entry.get('capture') and entry['capture']!=control.state.get('probe_previous_capture')):
            # The provider already returned a new timestamp. A VPS replay
            # outage must not turn that acknowledged capture into a new save.
            try:
                status,proof=verify(probe,entry['capture'])
                if status=='verified' and recovery.proof_matches(entry,proof):
                    entry.update(status='verified',verify=proof,last=iso(now()))
                else:entry.update(status='unverified',verify=proof,last=iso(now()))
            except VerifyRetry as error:
                mark_verify_deferred(entry,'accepted canary replay unavailable')
            changed[probe]=entry
        elif entry.get("status") == "pending":
            if confirm(probe, entry):
                changed[probe] = entry
        elif entry.get("status") == "ok":
            try_verify(probe, entry)
            changed[probe] = entry
    except StatusRetry as ex:
        print("CONFIRM-DEFER", probe, str(ex)[:80], flush=True)
    control.checkpoint(done, control.initial_done)
    if (entry.get("status") != "verified" and
            control.clock() - control.state["probe_started_at"] >= Control.PROBE_DEADLINE):
        control.probe_needs_repair("accepted canary unresolved after24hours")


def registry_repair(control: Control, phase: str, error: Exception) -> None:
    """Persist only metadata; exception messages can contain private URLs/keys."""
    repair = {"schema": 1, "status": "open", "repair_issue": 410,
              "owner": "server-wayback-owner", "updated_at": iso(now()),
              "continuation": "existing owner retries this phase on its next eligible run",
              "phase": phase, "error_type": type(error).__name__}
    atomic_json(control.directory / "registry-repair.json", repair)


def registry_recovered(control: Control, phase: str) -> None:
    path = control.directory / "registry-repair.json"
    if path.exists():
        repair = json.loads(path.read_text(encoding="utf-8"))
        if repair.get("phase") == phase and repair.get("status") == "open":
            repair.update(status="resolved", updated_at=iso(now()))
            atomic_json(path, repair)


def prune_legacy_snapshots(control: Control, done: dict) -> None:
    if getattr(control, "registry_prepare_failed", False):
        return
    try:
        protected = {snapshot_file(url) for url in control.registry_adapter.protected_snapshot_urls()}
        protected.discard(None)
        candidates = {url: entry for url, entry in done.items()
                      if snapshot_file(url) not in protected}
    except Exception as error:
        # An incomplete inventory must never authorize even legacy deletions.
        registry_repair(control, "prune-inventory", error)
        return
    registry_recovered(control, "prune-inventory")
    prune_verified_snapshots(candidates)


def native_capture_scope(control: Control, object_ids) -> set[str] | None:
    """Resolve a bounded installed approval without changing the owner or provider."""
    if object_ids is None:
        return None
    if isinstance(object_ids, (str, bytes)):
        raise ValueError("native cohort must list exact object identities")
    keys = set(object_ids)
    if not 1 <= len(keys) <= 6 or any(not isinstance(k, str) or not re.fullmatch(r"[0-9a-f]{64}", k) for k in keys):
        raise ValueError("native capture requires one to six exact object identities")
    registry = control.directory / "registry"
    if not keys <= load_allowed_objects(registry):
        raise PermissionError("native cohort lacks installed owner approval")
    found, urls = set(), set()
    for entry in iter_records(registry, object_ids=keys):
        request = entry["request"]
        source = request["source"]
        key = registration_object_id(request["subject"], source)
        if (source.get("representation") != NATIVE_REPRESENTATION or
                validate_native_mirror(source) or object_state(request) != "ready" or
                suppressed_source(registry, source) or suppressed_url(registry, source["url"])):
            raise PermissionError("native cohort requires checked, ready, non-withdrawn originals")
        found.add(key)
        urls.add(source["url"])
    if found != keys or len(urls) != len(keys):
        raise ValueError("native cohort has missing or duplicate capture identities")
    if control.state.get("probe_url") and control.state["probe_url"] not in urls:
        raise Paused("existing recovery probe is outside the bounded native cohort")
    return urls


def ticket_policy_window(control: Control, explicit: set[str], deadline: float) -> set[str]:
    """(#1359 Q1): ready registrations with a ticket are auto-approved.

    The policy only widens the approved cohort; how many of its jobs are promoted
    per run is the adaptive queue-buffer cap in _run (#1375). Errors fall back
    to the explicit operator approvals only.
    """
    try:
        covered = item_copy_covered(ia_covered_keys())
        result = preservation_policy.apply(control.directory / "registry", explicit,
                                           seconds_left=deadline - time.monotonic(),
                                           skip=lambda url: own_wiki_url(url) and covered(url))
    except Exception as error:
        print(f"policy-approval error: {type(error).__name__}", flush=True)
        return set()
    tickets = ",".join(f"#{t}:{n}" for t, n in sorted(result["new_by_ticket"].items())) or "-"
    priority = list(result.get("priority") or [])
    control.priority_objects = priority
    print(f"policy-approval: scanned={result['scanned']} new={result['new']} tickets={tickets} "
          f"approved_total={result['approved_total']} no_ticket={result['no_ticket']} "
          f"window={len(result['window'])} cap={result['cap']} priority={len(priority)} "
          f"priority_tickets={','.join(map(str, sorted(result.get('priority_tickets') or []))) or '-'}", flush=True)
    return set(result["window"])


def _run(repo: Path, minutes: float, control: Control, *, native_object_ids=None) -> None:
    scope = native_capture_scope(control, native_object_ids)
    gap = max(GAP_S, 60) if scope is not None else GAP_S
    submit_limit = min(MAX_SUBMITS_PER_RUN or 6, 6) if scope is not None else MAX_SUBMITS_PER_RUN
    stats = None
    if scope is None:
        # Self-tuning pace (#1375): the allowance comes from pace-state.json.
        nominal = max(60.0, minutes * 60 - pace.SUBMIT_RESERVE_S)
        plan = pace.load(control.directory, initial=MAX_SUBMITS_PER_RUN, initial_gap_s=GAP_S, usable_s=nominal)
        submit_limit, gap = plan["allowance"], plan["gap_s"]
        stats = control.pace_run = {"plan": plan, "allowance": submit_limit, "gap_s": gap, "submits": 0,
                                    "refusals": 0, "pushback": 0, "scoped": 0, "accepted": 0,
                                    "usable_s": nominal, "started": time.time()}
    reset_to_origin(repo)
    urls, done = load(repo)
    control.done = done
    control.initial_done = json.loads(json.dumps(done))
    restored = control.restore_updates(done)
    deadline = time.monotonic() + minutes * 60
    global CHECK_UNTIL
    CHECK_UNTIL = deadline + 30
    changed: dict[str, dict] = dict(restored)
    apply_verify_inbox(control, done, changed, allowed_urls=scope)
    errors_in_row = 0
    print("auth:", "SPN2 authenticated" if AUTH else "anonymous", flush=True)
    print(
        f"pace: gap={gap}s max_submits={submit_limit or 'uncapped'}",
        flush=True,
    )
    submission_session = {"authenticated": bool(AUTH)}

    # Recovery is not stranded behind the ordinary2h pending-confirm cutoff.
    reconcile_recovery_probe(control, done, changed, deadline)
    control.registry_deadline = deadline
    control.registry_prepare_failed = False
    try:
        allowed = load_allowed_objects(control.directory / "registry") if scope is None else set(native_object_ids)
        if scope is None:
            allowed = allowed | ticket_policy_window(control, allowed, deadline)
            # Adaptive promotion (#1375): top queue.txt up to ~6 h of untried work.
            covered_now = item_copy_covered(ia_covered_keys())
            # #1359 D: count only URLs this run's walk may submit (not banned,
            # withdrawn or held by a per-URL limit).
            def unreachable(url, covered_now=covered_now):
                return ((own_wiki_url(url) and covered_now(url)) or banned(url) or
                        (isinstance(control, Control) and not control.source_allowed(url)))
            buffer = pace.untried_buffer(urls, done, skip=unreachable)
            target = pace.target_buffer(submit_limit, stats["plan"])
            cap = pace.promotion_cap(buffer, target)
            seconds = min(pace.promote_seconds(), max(0.0, deadline - 60 - time.monotonic()))
            promotion = control.pace_promotion = {"target_buffer": target, "buffer_before": buffer,
                                                  "promoted": 0, "cap": cap, "seconds": 0.0}
            print(f"promotion: buffer={buffer} target={target} cap={cap} budget_s={seconds:.0f}", flush=True)
            priority = [oid for oid in getattr(control, "priority_objects", []) if oid in allowed]
            promotion["priority_waiting"] = len(priority)
            adapter = OwnerAdapter(sys.modules[__name__], repo, control, allowed, limit=cap,
                                   finish_limit=pace.finish_checks(), prepare_seconds=seconds,
                                   observe_max=pace.owner_observe_max(),
                                   priority=priority, priority_limit=pace.priority_per_run())
        else:
            adapter = OwnerAdapter(sys.modules[__name__], repo, control, allowed, limit=len(allowed))
        control.registry_adapter = adapter
        started = time.monotonic()
        try:
            prepared = adapter.prepare(deadline)
        finally:
            if scope is None:
                promotion["seconds"] = round(time.monotonic() - started, 1)
        if scope is None:
            promotion["promoted"] = prepared.get("prepared", 0)
            promotion["adopted"] = getattr(adapter, "prepare_adopted", 0)
            promotion["skipped_item_copy"] = getattr(adapter, "promotion_skipped_item_copy", 0)
            promotion["priority_promoted"] = getattr(adapter, "priority_attempted", 0)
            promotion["staged"] = getattr(adapter, "staged_count", 0)
            print(f"promotion: promoted={promotion['promoted']} adopted={promotion['adopted']} "
                  f"skipped_item_copy={promotion['skipped_item_copy']} "
                  f"priority={promotion['priority_promoted']}/{promotion['priority_waiting']} "
                  f"staged={promotion['staged']}", flush=True)
        done.update(prepared["ledger_updates"])
        changed.update(prepared["ledger_updates"])
        registry_recovered(control, "prepare")
    except Paused:
        raise
    except Exception as error:
        control.registry_prepare_failed = True
        registry_repair(control, "prepare", error)
    control.checkpoint(done, control.initial_done)
    # Queue appends may reset the shared checkout; keep our journal-backed ledger.
    urls = load(repo)[0]
    if scope is not None:
        urls = [url for url in urls if url in scope]
    elif isinstance(getattr(control, 'failed_recovery', None), dict):
        recovery.reconcile_one(sys.modules[__name__], control, control.failed_recovery, done, changed, urls, deadline)
    if scope is None and isinstance(getattr(control,'stale_jobs',None),dict):
        reliability.reconcile_stale(sys.modules[__name__],control,control.stale_jobs,done,changed,urls,deadline)
    ia_covered = ia_covered_keys() if scope is None else None
    if scope is None:
        # #1515: settle problems that are already resolved; never let this stop saves.
        try:
            settled = problems.settle(urls, done, changed, worker=sys.modules[__name__], ia_covered=ia_covered)
            settled += problems.apply_settle_inbox(control.directory, urls, done, changed)
            if settled:
                control.checkpoint(done, control.initial_done)
        except Exception as error:  # noqa: BLE001
            print(f"SETTLE-ERR {type(error).__name__}: {str(error)[:120]}", flush=True)

    # 1. confirm earlier captures (recent pending only; stop if Wayback is down)
    confirm_done = done if scope is None else {u: e for u, e in done.items() if u in scope}
    confirm_urls = [url for url in pending_confirm_urls(confirm_done) if url != control.state.get("probe_url")]
    print(
        f"pending-confirm {len(confirm_urls)} cap={PENDING_CONFIRM_CAP} "
        f"max_age_s={int(PENDING_CONFIRM_MAX_AGE.total_seconds())}",
        flush=True,
    )
    for url in confirm_urls:
        if time.monotonic() > deadline - 60:
            break
        try:
            if confirm(url, done[url]):
                changed[url] = done[url]
                control.checkpoint(done, control.initial_done)
                time.sleep(1)
        except StatusRetry as ex:
            print("CONFIRM-DEFER pending walk", str(ex)[:80], flush=True)
            break
        except Paused:
            raise
        except Exception as ex:  # noqa: BLE001 - one bad row never ends the run (#1375)
            item_error(url, done[url], ex, "CONFIRM-ERR")
            changed[url] = done[url]
            control.checkpoint(done, control.initial_done)

    # Older rows are checked in steps 4 and 4a, after the saves; leave them their time.
    checks_wait = scope is None and bool(backlog_rows(done) or adoption_candidates(done))
    save_end = deadline - (min(CHECK_RESERVE_S, minutes * 60 / 3) if checks_wait else 0)

    # 2. save what is new or due a retry
    submitted: list[str] = []
    save_attempts = 0
    run_unknown = 0  # unknown "limit" answers this run (#1359 B)
    scoped_extra = 0  # per-URL limits that did not use up the allowance (#1359)
    if stats is not None:
        # Spread the allowance over the time actually left for submits. This is
        # only our own spacing; provider cooldowns raise Paused before a submit.
        gap = pace.plan_gap(submit_limit, save_end - pace.SUBMIT_RESERVE_S - time.monotonic(),
                            stats["plan"]["bounds"]["gap_min_s"],
                            GAP_S if stats["plan"].get("fresh") else 0.0)
        stats["gap_s"] = gap
        if isinstance(control, Control):
            # Never longer than the sleep below, or may_submit would stop the loop.
            control.SUBMISSION_GAP = max(1, math.floor(gap))
        print(f"pace: allowance={submit_limit} gap={gap}s (self-tuned)", flush=True)
    # A half-open probe should prefer an already requested, uncomplicated source
    # with no previous failed or pending receipt, not an arbitrary historic retry.
    if isinstance(control,Control) and control.state.get('mode')=='half_open':
        urls=sorted(urls,key=lambda u:(u in done,canary_rank(u)))
    elif scope is None:
        # #1515: transient failures that left queue.txt get their retry round too.
        try:
            extra = problems.retry_walk(urls, done, worker=sys.modules[__name__])
        except Exception as error:  # noqa: BLE001
            print(f"RETRY-WALK-ERR {type(error).__name__}: {str(error)[:120]}", flush=True)
            extra = []
        if extra:
            print("retry-walk", len(extra), "open rows outside queue.txt", flush=True)
        urls=order_queue(urls + extra,done,ia_covered)
    for url in urls:
        if time.monotonic() > save_end - 90 or errors_in_row >= 5:
            break
        if suppressed_url(control.directory / "registry", url):
            continue
        if banned(url):
            continue
        if isinstance(control,Control) and not control.source_allowed(url):continue
        if submit_limit and save_attempts >= submit_limit:
            print("PACE-CAP", submit_limit, "Save Page Now attempts this run", flush=True)
            break
        if not control.may_submit(url):
            break
        e = done.get(url)
        is_stale = bool(e) and stale(e)
        if e and e.get('status')=='pending' and is_stale:
            # An acknowledged historical job must first be reconciled, not resubmitted.
            continue
        if e and not is_stale and (e["status"] in ("ok", "verified", "unverified", "pending", "failed", problems.SETTLED)
                                   or now() - parse(e["last"]) < RETRY_AFTER):
            continue
        if presubmit_verified(url, e):
            # The row already holds a capture that matches the live page: no new save (#1340).
            done[url] = changed[url] = e
            control.checkpoint(done, control.initial_done)
            time.sleep(VERIFY_GAP_S)
            continue
        if is_stale:
            print("STALE", e["status"], url, flush=True)
            if e["status"] == "failed":
                e = dict(e, tries=0)
        registry_epoch = {field: e[field] for field in
                          ("registered_payload_sha256", "registry_job_id", "previous_capture", "recapture")
                          if e and field in e}
        tries = (e or {}).get("tries", 0) + 1
        try:
            if isinstance(control,Control):ensure_capacity(control)
            control.submitting(url)
            save_attempts += 1
            if stats is not None:
                stats["submits"] = save_attempts
            j = submit_capture(url, e, submission_session)
            if isinstance(control,Control):
                consume_capacity(control)
            if stats is not None and (j.get("job_id") or j.get("anonymous_capture")):
                stats["accepted"] += 1
            if "anonymous_capture" not in j:
                if j.get("recent"):
                    e = {"capture": j["recent"], "status": "ok", "tries": tries, "last": iso(now()),
                         "note": "already archived within 30d"}
                    e.update(registry_epoch)
                    print("RECENT", url, j["recent"], flush=True)
                    try_verify(url, e)
                    done[url] = e
                    changed[url] = e
                    control.checkpoint(done, control.initial_done)
                    errors_in_row = 0
                    time.sleep(gap)
                    continue
                e = {"capture": (e or {}).get("capture", ""), "status": "pending", "tries": tries,
                     "last": iso(now()), "job_id": j["job_id"]}
                submitted.append(url)
                print("SUBMITTED", url, j["job_id"], flush=True)
            else:
                cap = j["anonymous_capture"]
                e = {"capture": cap, "status": "pending", "tries": tries, "last": iso(now())}
                print("SAVED", url, cap, flush=True)
            errors_in_row = 0
        except Paused:
            raise
        except ScopedLimit as ex:
            if stats is not None:
                stats["scoped"] += 1  # neutral for pace: holds, never raises (#1375 review)
            # #1359 B: the attempt is recorded on the row, so it is not "stale" again next run.
            e = attempt_entry(e, tries, f"per-url limit ({ex.event})")
            e.update(registry_epoch)
            done[url] = changed[url] = e
            control.checkpoint(done, control.initial_done)
            control.defer_source(url,ex.event,ex.retry_after)
            if scoped_extra < SCOPED_EXTRA_PER_RUN:
                save_attempts -= 1; scoped_extra += 1  # one URL's limit does not use the run's allowance
            if control.state.get('mode')=='half_open':break
            time.sleep(gap); continue
        except Throttled as ex:
            if ex.event=='account_sessions':
                control.capacity_wait(ex.event,ex.retry_after)
                control.provider_failed(ex.status, ex.retry_after, ex.event)
            # #1359 B: record the attempt before any pause. Before this the
            # exception skipped the ledger, the row stayed "stale" and the same
            # URL opened the provider circuit on every healthy run (x.com/Khalman).
            e = attempt_entry(e, tries, f"archive.org pushback ({ex.event or ex.status}): {str(ex)[:80]}")
            e.update(registry_epoch)
            done[url] = changed[url] = e
            control.checkpoint(done, control.initial_done)
            reason, earlier = url_scoped(control, url, ex, run_unknown) if isinstance(control, Control) else (None, 0)
            if not reason:
                control.provider_failed(ex.status, ex.retry_after, ex.event)  # raises Paused
            else:
                run_unknown += ex.event == "unknown_limit"
                if stats is not None:
                    stats["scoped"] += 1  # neutral for pace, like ScopedLimit
                delay = control.url_backoff(earlier)
                print("PER-URL-LIMIT", url, "|", reason, f"| next try in {delay // 3600} h", flush=True)
                control.defer_source(url, "url_limit", ex.retry_after, delay=delay)
                if scoped_extra < SCOPED_EXTRA_PER_RUN:
                    save_attempts -= 1; scoped_extra += 1
                if control.state.get('mode')=='half_open':break
                errors_in_row = 0
                time.sleep(gap); continue
        except Exception as ex:  # noqa: BLE001
            print("ERROR", url, str(ex)[:120], flush=True)
            is_refused = refused(ex) or "connection refused" in str(ex).lower()
            if stats is not None and is_refused:
                stats["refusals"] += 1
            elif stats is not None and submit_pushback(ex):
                stats["pushback"] += 1
            if is_refused:
                # web.archive.org refused the submit: record the shared cooldown
                # and stop submitting (raises Paused; #1375 review). Nothing was
                # accepted, so the entry keeps its previous receipt and tries.
                provider_refused(control, ex if refused(ex) else None)
            e = {"capture": (e or {}).get("capture", ""), "status": "retry" if tries < MAX_TRIES else "failed",
                 "tries": tries, "last": iso(now()), "error": str(ex)[:120]}
            errors_in_row += 1
        e.update(registry_epoch)
        done[url] = e
        changed[url] = e
        control.checkpoint(done, control.initial_done)
        if isinstance(control,Control) and e.get('status')=='pending' and ('job_id' in e or e.get('capture')):
            control.accepted_submission()
        time.sleep(gap)

    # 3. poll this run's jobs until done or out of time
    while submitted and time.monotonic() < save_end:
        for url in list(submitted):
            try:
                if confirm(url, done[url]):
                    changed[url] = done[url]
                    control.checkpoint(done, control.initial_done)
            except StatusRetry as ex:
                print("CONFIRM-DEFER", url, str(ex)[:80], flush=True)
                submitted.clear()
                if stats is not None:
                    stats["pushback"] += 1  # status refused / timed out: blocks a raise
                # A refused status poll sets the shared cooldown (raises Paused).
                provider_refused(control, ex)
                break
            except Paused:
                raise
            except Exception as ex:  # noqa: BLE001 - one bad row never ends the run (#1375)
                item_error(url, done[url], ex, "CONFIRM-ERR")
                changed[url] = done[url]
                submitted.remove(url)
                continue
            if done[url]["status"] != "pending" or "job_id" not in done[url]:
                submitted.remove(url)
            # Paced per poll, not per allowance: 40 jobs take >= 2 min a round.
            time.sleep(STATUS_POLL_GAP_S)
        if submitted:
            time.sleep(15)

    # 4. verify older loaded captures ("ok"), newest first, in the time left
    stop = min(deadline - 60, time.monotonic() + BACKLOG_SECONDS)
    backlog = backlog_rows(done, scope)
    refused_now = False
    for url in backlog:
        if time.monotonic() > stop:
            break
        try:
            if verify_backlog_row(url, done[url]):
                changed[url] = done[url]
        except VerifyRetry as ex:
            if ex.side == "capture":
                mark_verify_deferred(done[url], str(ex))
                changed[url] = done[url]
                control.checkpoint(done, control.initial_done)
            print("VERIFY-DEFER backlog", url, str(ex)[:80], flush=True)
            if isinstance(ex, CheckTimeout):
                continue  # only this page; it waits RETRY_AFTER
            refused_now = True
            break
        except Paused:
            raise
        except Exception as ex:  # noqa: BLE001 - one bad row never ends the run (#1375)
            item_error(url, done[url], ex, "VERIFY-ERR")
            changed[url] = done[url]
        control.checkpoint(done, control.initial_done)
        time.sleep(VERIFY_GAP_S)

    # 4a. #1340: unverified rows whose capture only redirected to another capture of the URL get one
    #     adoption try, in a short slot of their own
    if scope is None and not refused_now and getattr(control, "state", {}).get("mode", "healthy") == "healthy":
        adopt_slot(control, done, changed, deadline)

    # 4b. re-check verified captures that CDX did not list yet
    selected_done = done if scope is None else {u: e for u, e in done.items() if u in scope}
    recheck_replay_only(selected_done, changed, min(deadline - 45, time.monotonic() + 60))

    # 5. drop staging files whose Wayback capture already matched, after a
    #    fresh strict check; entries that fail it are demoted to unverified and pushed
    DEMOTED.clear()
    DeleteBudget.left = DELETE_CHECKS_PER_RUN
    if scope is None:
        prune_legacy_snapshots(control, done)
        changed.update(DEMOTED)

    control.checkpoint(done, control.initial_done)
    persist_changes(repo, done, changed, control.initial_done)
    control.ledger_saved()


def persist_changes(repo: Path, done: dict, changed: dict, baseline: dict) -> None:
    if not changed:
        print("nothing to do")
        return

    callback_ran = False

    def redo() -> list[str]:
        nonlocal callback_ran
        _, fresh = load(repo)
        for url, entry in changed.items():
            if fresh.get(url) != baseline.get(url) and fresh.get(url) != entry:
                raise RuntimeError("Ledger receipt advanced; preserve journal and reconcile before overwrite")
        fresh.update(changed)
        write_done(repo, fresh)
        done.clear()
        done.update(fresh)
        callback_ran = True
        return [DONE]

    # gitsync invokes redo under its short repository lock, including attempt1.
    # Do not write tracked files before that lock or hold it during capture waits.
    ver = sum(1 for e in changed.values() if e["status"] == "verified")
    ok = sum(1 for e in changed.values() if e["status"] in ("ok", "pending"))
    bad = len(changed) - ver - ok
    commit_and_push(repo, [DONE], f"wayback: {ver} verified, {ok} saved/confirmed, {bad} unverified or to retry", redo)
    if not callback_ran:
        raise RuntimeError("Compatible locked-redo Git helper required; pending-job journal retained")
    print("pushed", len(changed), "updates")



# archive.org (or our own source) refusing, resetting or timing out. These end
# the step that hit them; they never fail the systemd run (#1375).
TRANSIENT_RUN_ERRORS = (VerifyRetry, StatusRetry, urllib.error.URLError, TimeoutError,
                        ConnectionError, http.client.HTTPException)


def save_partial(repo: Path, control: Control) -> None:
    """Checkpoint and push what this run changed before it stops early."""
    changed = {u: e for u, e in control.done.items() if e != control.initial_done.get(u)}
    control.checkpoint(control.done, control.initial_done)
    persist_changes(repo, control.done, changed, control.initial_done)
    control.ledger_saved()


def submit_pushback(ex: BaseException) -> bool:
    """A submit that timed out or got an unclassified answer: pushback for pace."""
    msg = str(ex).lower()
    if "unclassified response" in msg:
        return True
    for _ in range(8):
        if ex is None:
            return False
        reason = getattr(ex, "reason", None)
        if isinstance(ex, (TimeoutError, socket.timeout)) or isinstance(reason, (TimeoutError, socket.timeout)):
            return True
        ex = ex.__cause__ or ex.__context__
    return "timed out" in msg


def auth_status_recheck(control) -> None:
    """While auth_blocked, ask the authenticated user-status endpoint at most
    once per 6 hours. HTTP 200 moves to half_open (one verified canary, then
    healthy). 401/403 or any other answer stays blocked. Never submits and
    never falls back to anonymous saves. Bypasses archive_response so a 401
    here does not re-open the repair incident."""
    if not AUTH or not control.auth_recheck_due():
        return
    control.auth_recheck_started()
    req = urllib.request.Request(
        "https://web.archive.org/save/status/user?_t=" + str(int(time.time())),
        headers={"User-Agent": UA, "Accept": "application/json", "Authorization": AUTH})
    status, retry_after = None, None
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            status = resp.status
            retry_after = resp.headers.get("Retry-After")
    except urllib.error.HTTPError as error:
        status = error.code
        retry_after = (error.headers or {}).get("Retry-After")
    except Exception as error:  # transport failure: stay blocked, never fail the run
        status = "error:" + type(error).__name__
    if status == 200:
        control.auth_recheck_accepted()
        print("AUTH-RECHECK user-status HTTP 200; auth_blocked -> half_open; one verified canary required", flush=True)
    else:
        control.auth_recheck_rejected(status, retry_after)
        print(f"AUTH-RECHECK user-status {status}; stays auth_blocked; next check in at least 6 h", flush=True)


def cdx_hold_cooldown(control) -> None:
    """A refusal seen by the exact-URL CDX pass (wayback_cdx_settle) is the same
    web.archive.org refusing this IP: carry its hold into the shared cooldown so
    the worker makes no request either until it passes (#1375 review)."""
    try:
        hold = json.loads((control.directory / "cdx-settle-hold.json").read_text(encoding="utf-8"))
        until = float(hold.get("until", 0))
    except (OSError, ValueError, TypeError, AttributeError):
        return
    if not hold.get("refused") or not math.isfinite(until) or until <= control.clock():
        return
    if until > control.state.get("next_attempt", 0):
        control.state.update(next_attempt=until, provider_event="cdx_network_refused",
                             reason="exact-URL CDX pass was refused; shared cooldown")
        control.save()
        try:
            when = datetime.fromtimestamp(until, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        except (OverflowError, OSError, ValueError):
            when = str(until)
        print("CDX-HOLD refused connection seen by the CDX pass; shared cooldown until", when, flush=True)


def finish_pace(control, outcome: str) -> None:
    """AIMD step after an ordinary run (#1375). Never raises into the owner."""
    try:
        stats = getattr(control, "pace_run", None)
        signals = list(getattr(control, "pace_signals", []) or [])
        if not stats:
            # Paused before any work (e.g. shared cooldown still active): the cut,
            # if any, was recorded by the run that met the pushback.
            print(f"PACE held: no submit window this run ({outcome}); pace-state unchanged", flush=True)
            return
        allowance = stats["allowance"]
        accepted = stats.get("accepted", stats["submits"])
        new, reason, rate_limited = pace.decide(allowance, submits=stats["submits"], signals=signals,
                                                refusals=stats["refusals"], outcome=outcome,
                                                pushback=stats.get("pushback", 0),
                                                scoped=stats.get("scoped", 0), accepted=accepted,
                                                ceiling=pace.active_ceiling(stats["plan"]))
        last_run = {"submits": stats["submits"], "accepted": accepted, "refusals": stats["refusals"] + sum(
                        1 for s in signals if s.get("kind") == "capacity" and s.get("reason") == "network_refused"),
                    "pushback": stats.get("pushback", 0), "scoped": stats.get("scoped", 0),
                    "rate_limited": rate_limited, "used_full_allowance": accepted >= allowance,
                    "ended": pace.iso()}
        cut = pace.classify(signals, stats["refusals"], stats.get("pushback", 0),
                            stats.get("scoped", 0))[0] == "cut"
        saved = pace.record(control.directory, stats["plan"], new_allowance=new, reason=reason,
                            last_run=last_run, gap_used_s=stats["gap_s"], usable_s=stats["usable_s"],
                            promotion=getattr(control, "pace_promotion", None), at=last_run["ended"],
                            run_started=stats.get("started"),
                            ceiling=pace.next_ceiling(stats["plan"], allowance, cut, last_run["ended"]))
        print(pace.journal_line(allowance, new, stats["gap_s"], saved["gap_s"], last_run, reason), flush=True)
    except Exception as error:  # noqa: BLE001
        print(f"PACE-ERR {type(error).__name__}: {str(error)[:120]}", flush=True)


def run(repo: Path, minutes: float, *, native_object_ids=None) -> None:
    """One exclusive owner; provider/auth pauses survive Git resets and restarts."""
    global ACTIVE_CONTROL, CHECK_UNTIL
    try:
        with Control(control_directory(repo), AUTH) as control:
            if native_object_ids is not None:
                if not AUTH:
                    raise PermissionError("bounded native capture requires existing authenticated owner credentials")
                native_object_ids = frozenset(native_object_ids)
                try:
                    native_capture_scope(control, native_object_ids)
                except Paused as error:
                    # An unrelated recovery probe remains exclusively owned by
                    # its existing workflow. Do not begin, reconcile or clear it.
                    print("WAYBACK-PAUSED", str(error), flush=True)
                    return
                control.SUBMISSION_GAP = max(control.SUBMISSION_GAP, 60)
            outcome = "completed"
            control.done = load(repo)[1]
            control.initial_done = json.loads(json.dumps(control.done))
            control.restore_updates(control.done)
            if native_object_ids is None:
                control.failed_recovery = recovery.initialize(control.directory, control.done, control.clock())
                control.stale_jobs = reliability.initialize_stale(sys.modules[__name__],control.directory,control.done,control.clock())
            try:
                cdx_hold_cooldown(control)
                auth_status_recheck(control)
                control.begin()
                ACTIVE_CONTROL = control
                if native_object_ids is None:
                    _run(repo, minutes, control)
                else:
                    _run(repo, minutes, control, native_object_ids=native_object_ids)
            except Paused as error:
                outcome = "paused"
                save_partial(repo, control)
                print("WAYBACK-PAUSED", str(error), flush=True)
            except TRANSIENT_RUN_ERRORS as error:
                # Backstop (#1375): archive.org refusing or timing out on a path
                # that did not defer by itself ends this run like a pause: a
                # refusal sets the shared cooldown, the ledger is saved, exit 0.
                outcome = "paused"
                provider_refused(control, error, pause=False)
                save_partial(repo, control)
                print("WAYBACK-DEFER", type(error).__name__, str(error)[:120], flush=True)
            except BaseException:
                outcome = "failed"
                control.checkpoint(control.done, control.initial_done)
                # Keep the journal even if Git or this process is unavailable.
                raise
            finally:
                finish_error = None
                adapter = getattr(control, "registry_adapter", None)
                if adapter is not None:
                    try:
                        adapter.finish(control.registry_deadline)
                        print(f"REGISTRY-FINISH adopted={getattr(adapter, 'finish_adopted', 0)} "
                              f"checked={getattr(adapter, 'finish_checked', 0)}", flush=True)
                        registry_recovered(control, "finish")
                    except TRANSIENT_RUN_ERRORS as error:
                        # archive.org refused/timed out while the owner checked a
                        # capture: defer, back off on a refusal, never fail the run.
                        finish_error = Paused(f"owner finish deferred: {type(error).__name__}")
                        print("REGISTRY-FINISH-DEFER", type(error).__name__, str(error)[:100], flush=True)
                        provider_refused(control, error, pause=False)
                        try:
                            control.checkpoint(control.done, control.initial_done)
                        except Exception as journal_error:
                            print("REGISTRY-JOURNAL-ERR", type(journal_error).__name__, flush=True)
                    except Exception as error:
                        finish_error = error
                        # Recreate/preserve acknowledged-job recovery even if Git saved.
                        try:
                            control.checkpoint(control.done, control.initial_done)
                        except Exception as journal_error:
                            print("REGISTRY-JOURNAL-ERR", type(journal_error).__name__, flush=True)
                        try:
                            registry_repair(control, "finish", error)
                        except Exception as repair_error:
                            # Keep the primary pause/failure even if storage is broken.
                            print("REGISTRY-REPAIR-ERR", type(repair_error).__name__, flush=True)
                ACTIVE_CONTROL = None
                CHECK_UNTIL = None
                previously_verified = {u for u,e in control.initial_done.items()
                                       if e.get("status") == "verified"}
                control.reconcile(control.done, previously_verified)
                primary_completed = outcome == "completed"
                if finish_error is not None and primary_completed:
                    outcome = "paused" if isinstance(finish_error, Paused) else "failed"
                if native_object_ids is None:
                    finish_pace(control, outcome)
                health = control.health(control.done, outcome, recovery_counts=recovery.health(getattr(control, 'failed_recovery', None), control.done), stale_counts=reliability.stale_counts(getattr(control,'stale_jobs',None),control.done))
                print("WAYBACK-HEALTH", json.dumps(health, sort_keys=True), flush=True)
                if native_object_ids is None:
                    counts = health.get("ledger_status_counts") or {}
                    health_alert.check(control.directory, control.done, control.state, outcome=outcome,
                                       promotion=getattr(control, "pace_promotion", None),
                                       work_waiting=any(counts.get(k) for k in ("pending", "retry", "ok", "unverified")))
                if finish_error is not None and primary_completed and not isinstance(finish_error, Paused):
                    raise finish_error
    except Busy:
        print("WAYBACK-BUSY existing owner active; no network request made", flush=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("repo", type=Path)
    ap.add_argument("--minutes", type=float, default=10)
    ap.add_argument("--adopt-native-receipt", type=Path,
                    help="Offline owner-locked adoption of a checked native capture bundle")
    ap.add_argument("--approved-receipt-sha256", help="Explicit approval hash of the adoption manifest")
    ap.add_argument("--health", action="store_true", help="Read saved health; no Git or Archive.org request")
    ap.add_argument("--native-cohort-file", type=Path,
                    help="Only installed-approved ready native objects; preserves unrelated jobs and skips pruning")
    a = ap.parse_args()
    native_ids = None
    if a.native_cohort_file:
        if a.health or a.adopt_native_receipt:
            ap.error("native capture cannot be combined with health or adoption")
        with a.native_cohort_file.open("rb") as stream:
            raw = stream.read(65537)
        if len(raw) > 65536:
            ap.error("native cohort metadata exceeds its budget")
        document = json.loads(raw)
        if not isinstance(document, dict) or not isinstance(document.get("object_ids"), list):
            ap.error("native cohort must contain object_ids")
        native_ids = document["object_ids"]
    if a.adopt_native_receipt:
        if a.health or not a.approved_receipt_sha256:
            ap.error("adoption requires its approval hash and cannot be combined with health")
        from preservation_capture_adoption import adopt
        with Control(control_directory(a.repo.resolve()), AUTH) as control:
            print(json.dumps(adopt(sys.modules[__name__], a.repo.resolve(), control,
                                   a.adopt_native_receipt.absolute(), a.approved_receipt_sha256),
                             sort_keys=True))
        return 0
    if a.approved_receipt_sha256:
        ap.error("approval hash requires --adopt-native-receipt")
    if a.health:
        path = control_directory(a.repo) / "health.json"
        print(path.read_text(encoding="utf-8") if path.exists() else '{"outcome":"not_recorded"}')
        return 0
    linking = native_ids is None and os.environ.get("WAYBACK_LINK", "1") != "0"
    linked = linking and link_if_owed(a.repo.resolve())
    minutes = a.minutes if native_ids is not None else save_minutes(a.minutes, time.monotonic() - PROCESS_START)
    run(a.repo.resolve(), minutes, native_object_ids=native_ids)
    if linking and not linked:
        link_after_run(a.repo.resolve())
    return 0


def link_owed_file() -> Path:
    import wayback_link
    return wayback_link.STATE_FILE.parent / "linker-owed"


def link_if_owed(repo: Path) -> bool:
    """The last run left the wiki linker no time: it goes first now, before the saves (which then get
    what is left). Without this, long confirm phases starved it for as long as they lasted (#1785)."""
    import wayback_link
    owed = link_owed_file()
    if not owed.exists():
        return False
    seconds, ia_seconds = link_budget(0.0)
    print("WAYBACK-LINK first: the last run left it no time", flush=True)
    owed.unlink(missing_ok=True)
    wayback_link.run_safe(repo, seconds=seconds, ia_seconds=ia_seconds)
    return True


def link_after_run(repo: Path) -> None:
    """Story #1320: add verified captures to the wiki. Never raises; time-boxed."""
    import wayback_link
    budget = link_budget(time.monotonic() - PROCESS_START)
    if budget is not None:
        wayback_link.run_safe(repo, seconds=budget[0], ia_seconds=budget[1])
        return
    print("WAYBACK-LINK skipped: run used its time (unit start timeout); it goes first next run", flush=True)
    try:
        link_owed_file().parent.mkdir(parents=True, exist_ok=True)
        link_owed_file().touch()
    except OSError as ex:
        print("WAYBACK-LINK-ERR owed marker", type(ex).__name__, flush=True)


PROCESS_START = time.monotonic()
# systemd TimeoutStartSec=15min kills the oneshot run; the linker gets only what is left (#1375).
RUN_WALL_S = float(os.environ.get("WAYBACK_RUN_WALL_S", str(14 * 60)))


LINK_RESERVE_S = float(os.environ.get("WAYBACK_LINK_RESERVE_S", "180"))


def save_minutes(requested: float, elapsed: float, *, wall: float | None = None,
                 reserve: float | None = None) -> float:
    """Minutes the save run may use so the wiki linker keeps its reserve before the
    unit timeout (#1375: full 12-minute runs left the item-link phase no time)."""
    wall = RUN_WALL_S if wall is None else wall
    reserve = LINK_RESERVE_S if reserve is None else reserve
    if os.environ.get("WAYBACK_LINK", "1") == "0":
        reserve = 0.0
    return max(1.0, min(requested, (wall - reserve - elapsed - 60) / 60))


def link_budget(elapsed: float, *, wall: float | None = None,
                wayback_s: float | None = None, ia_s: float | None = None):
    """(Wayback-phase seconds, item-phase seconds) that fit before the unit timeout, or None.

    The Wayback phase keeps priority; the archive.org item phase gets the rest. A few
    seconds stay for the last edit, state save and exit."""
    wall = RUN_WALL_S if wall is None else wall
    wayback_s = float(os.environ.get("WAYBACK_LINK_SECONDS", "90")) if wayback_s is None else wayback_s
    ia_s = float(os.environ.get("SWCCG_LINK_IA_SECONDS", "90")) if ia_s is None else ia_s
    left = wall - elapsed - 20
    if left < 15:
        return None
    first = min(wayback_s, left)
    second = max(0.0, min(ia_s, left - first))
    return first, second


if __name__ == "__main__":
    raise SystemExit(main())

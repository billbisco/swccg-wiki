#!/usr/bin/env python3
"""Back up our own files as archive.org items (swccg-guild/work#1340, plan item 4).

Save Page Now handles one URL at a time and shares web.archive.org's per-IP
limits. Our own files (wiki images, swccg.com snapshots) are already on disk, so
they go to archive.org directly through its S3 upload API instead: one PUT per
file into a few large items, checked afterwards with one metadata request per
item (archive.org lists the SHA-1 of every file it stored).

Uses the same archive.org keys as the Wayback worker (IA_S3_ACCESS /
IA_S3_SECRET from /etc/swccg-ops/archive-org-s3.env); never prints them.
Honours SlowDown / 503 / 429 and the account's task-queue limit; stops rather
than pushing harder.

Uploads come first, deletions after them (swccg-guild/work#1359, 25 Dec 2026).
archive.org puts both in one task queue. When it refused deletions, the run used
to end before the first upload, and new files stayed only on our server.
- Order: files archive.org has never had, then changed files, then earlier versions.
- Deletions have their own time and their own waiting period (deletes.json). A
  refused one is tried again later and counted; it never ends the run.
- archive.org only queues a deletion and can hold it back for hours. It counts as done
  when the item no longer lists the file (deletions.json); until then it is waiting.
- A file on the removal list is never sent. The list is read again before every
  upload, and without a readable list nothing is sent at all.
- status-<group>.json and history.jsonl say how many files are still only on our server.

  python3 ops/ia_item_backup.py --group snapshots --minutes 50 [--limit N] [--dry-run]
  python3 ops/ia_item_backup.py --group images --minutes 50
  python3 ops/ia_item_backup.py --verify-only
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
import threading
from concurrent.futures import ThreadPoolExecutor

UA = "swccg-ia-item-backup/1.0 (+https://swccg.com; Refs swccg-guild/work#1340)"
S3 = "https://s3.us.archive.org"
META = "https://archive.org/metadata"
STATE = Path(os.environ.get("IA_BACKUP_STATE", "/root/.local/state/swccg-ia-items"))
KEYS_FILE = Path(os.environ.get("IA_KEYS_FILE", "/etc/swccg-ops/archive-org-s3.env"))
GAP_S = float(os.environ.get("IA_BACKUP_GAP_S", "1.0"))
IMAGES = Path("/mnt/HC_Volume_107153504/wiki_images")
SNAPSHOTS = Path("/opt/swccg-res/snapshots")
SKIP_DIRS = {"thumb", "temp", "lockdir", "deleted", "transcoded"}
SKIP_FILES = {"DELETED-after-wayback.log", ".htaccess", "README"}
# Removed / pre-blur originals that must never be (re)uploaded and must be deleted from our items
# (#1625 follow-up). Root-only, never committed: "sha1<TAB>name" per line (either column may be empty).
DENYLIST = Path(os.environ.get("IA_DENYLIST", "/etc/swccg-ops/ia-removal-denylist.tsv"))
PRUNE_MAX = int(os.environ.get("IA_PRUNE_MAX", "300"))
DELETE_RETRY_S = 30
# First and longest waiting period after archive.org refused a deletion. Removals go first
# and wait less; copies of files that are simply gone can wait longer.
DELETE_WAIT_S = {"denylist": (15 * 60, 60 * 60), "missing": (30 * 60, 6 * 3600)}
DELETE_ALERT_S = 24 * 3600
# An accepted deletion that is still listed is asked for again: after the first period when the
# item has no task left that could still do it, after the second one in any case.
DELETE_AGAIN_IDLE_S = 3600
DELETE_AGAIN_S = 48 * 3600


def load_denylist(path: Path | None = None) -> tuple[set, set]:
    """(sha1s, file names) that must not be on archive.org. Names are bare MediaWiki names
    (underscores); an images/archive/ copy "<ts>!Name" matches Name."""
    try:
        return read_denylist(path or DENYLIST)
    except OSError:
        return set(), set()


def read_denylist(path: Path) -> tuple[set, set]:
    sha, names = set(), set()
    for ln in path.read_text(encoding="utf-8").splitlines():
        if not ln.strip() or ln.lstrip().startswith("#"):
            continue
        cols = ln.split("\t")
        h = cols[0].strip().lower()
        if re.fullmatch(r"[0-9a-f]{40}", h):
            sha.add(h)
        if len(cols) > 1 and cols[1].strip():
            names.add(cols[1].strip().replace(" ", "_"))
    return sha, names


class RemovalList:
    """The removal list for uploads. Read again when it changes, so that a file listed
    during a run is not sent any more. Raises OSError when it cannot be read."""

    def __init__(self, path: Path | None = None):
        self.path, self.lock, self.seen = path or DENYLIST, threading.Lock(), None
        self.current()

    def current(self) -> tuple[set, set]:
        with self.lock:
            st = self.path.stat()
            mark = (st.st_mtime_ns, st.st_size, st.st_ino)
            if mark != self.seen:
                self.rows, self.seen = read_denylist(self.path), mark
            return self.rows


def bare_name(name: str) -> str:
    base = name.rsplit("/", 1)[-1]
    return base.split("!", 1)[1] if "!" in base else base


def denied(name: str, sha1hex: str | None, deny: tuple[set, set]) -> bool:
    return bool((sha1hex and sha1hex.lower() in deny[0]) or bare_name(name) in deny[1])


def local_path(item: str, name: str) -> Path | None:
    if item == "swccg-wiki-images-archive":
        return IMAGES / "archive" / name
    m = re.match(r"^swccg-wiki-images-([0-9a-f])$", item)
    return IMAGES / m.group(1) / name if m else None


def items_for(group: str) -> dict[str, tuple[Path, str, str]]:
    """item id -> (root folder, title, description)"""
    if group == "snapshots":
        return {"swccg-com-snapshots": (SNAPSHOTS, "swccg.com source snapshots",
                "Copies of web pages and documents cited on wiki.swccg.com (Star Wars CCG), as served at "
                "https://swccg.com/snapshots/. Paths in this item match the URL paths after /snapshots/.")}
    if group == "images":
        out = {}
        for d in "0123456789abcdef":
            out[f"swccg-wiki-images-{d}"] = (IMAGES / d, f"SWCCG Wiki files, folder {d}",
                "Original files uploaded to the SWCCG Wiki (https://wiki.swccg.com), hash folder " + d +
                ". Paths match https://swccg.com/wiki/images/" + d + "/…")
        out["swccg-wiki-images-archive"] = (IMAGES / "archive", "SWCCG Wiki files, earlier versions",
            "Earlier versions of files on the SWCCG Wiki (https://wiki.swccg.com/images/archive/…).")
        return out
    raise SystemExit("unknown group " + group)


# ---------------------------------------------------------------- URL <-> item mapping (#1375)
# Pure helpers shared with wayback_link.py (File-page lines) and wayback_worker.py (save order).

DOWNLOAD = "https://archive.org/download"
CURRENT_ITEM = re.compile(r"^swccg-wiki-images-([0-9a-f])$")
ARCHIVE_ITEM = "swccg-wiki-images-archive"
SNAPSHOT_ITEM = "swccg-com-snapshots"
_WIKI_IMAGES = re.compile(r"^https?://(?:(?:www\.)?swccg\.com/wiki|wiki\.swccg\.com)/images/(.+)$")
_SNAPSHOTS = re.compile(r"^https?://(?:www\.)?swccg\.com/snapshots/(.+)$")
_HASH = re.compile(r"^[0-9a-f]$")
_HASH2 = re.compile(r"^[0-9a-f]{2}$")


def ledger_key_for_url(url: str) -> str | None:
    """Ledger key "<item>/<name>" of one of our own file URLs, laid out as items_for() uploads them:
      .../wiki/images/0/00/X              -> swccg-wiki-images-0/00/X
      .../wiki/images/archive/0/00/<ts>!X -> swccg-wiki-images-archive/0/00/<ts>!X
      https://swccg.com/snapshots/<rel>   -> swccg-com-snapshots/<rel>
    The URL path is percent-decoded (names on disk are not). None for anything else."""
    u = (url or "").strip().split("#", 1)[0]
    if "?" in u:
        return None
    m = _WIKI_IMAGES.match(u)
    if m:
        # MediaWiki stores names with underscores, never spaces.
        parts = urllib.parse.unquote(m.group(1)).replace(" ", "_").split("/")
        archive = parts[0] == "archive"
        if archive:
            parts = parts[1:]
        if len(parts) != 3 or not _HASH.match(parts[0]) or not _HASH2.match(parts[1]) \
                or not parts[1].startswith(parts[0]) or not parts[2]:
            return None
        if archive:
            return ARCHIVE_ITEM + "/" + "/".join(parts)
        return "swccg-wiki-images-%s/%s/%s" % tuple(parts)
    m = _SNAPSHOTS.match(u)
    if m:
        rel = urllib.parse.unquote(m.group(1))
        parts = rel.split("/")
        if rel.endswith("/") or ".." in parts or "" in parts:
            return None
        return SNAPSHOT_ITEM + "/" + rel
    return None


def download_url(item: str, name: str) -> str:
    """Public archive.org download URL of one file in an item (safe inside a wiki [link])."""
    return "%s/%s/%s" % (DOWNLOAD, item, urllib.parse.quote(name, safe="/"))


def load_verified(path: Path | None = None) -> dict | None:
    """Ledger rows whose SHA-1 archive.org confirmed, keyed "<item>/<name>".
    None when the ledger is missing or unreadable (callers then behave as before #1375)."""
    f = path or STATE / "ledger.json"
    try:
        led = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(led, dict):
        return None
    return {k: r for k, r in led.items()
            if isinstance(r, dict) and r.get("verified") and r.get("item") and r.get("name") and r.get("sha1")}


def keys() -> str:
    acc, sec = os.environ.get("IA_S3_ACCESS"), os.environ.get("IA_S3_SECRET")
    if not (acc and sec) and KEYS_FILE.exists():
        vals = {}
        for line in KEYS_FILE.read_text().splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                vals[k.strip()] = v.strip().strip('"').strip("'")
        acc, sec = vals.get("IA_S3_ACCESS"), vals.get("IA_S3_SECRET")
    if not (acc and sec):
        raise SystemExit("archive.org keys not found")
    return f"LOW {acc}:{sec}"


def files_under(root: Path):
    for p in sorted(root.rglob("*")):
        if p.is_file() and p.name not in SKIP_FILES and not (set(p.relative_to(root).parts[:-1]) & SKIP_DIRS):
            yield p


def hashes(p: Path) -> tuple[str, str]:
    md5, sha1 = hashlib.md5(), hashlib.sha1()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            md5.update(chunk); sha1.update(chunk)
    return md5.hexdigest(), sha1.hexdigest()


def load_ledger() -> dict:
    f = STATE / "ledger.json"
    return json.loads(f.read_text()) if f.exists() else {}


def save_ledger(led: dict) -> None:
    STATE.mkdir(parents=True, exist_ok=True)
    tmp = STATE / "ledger.json.part"
    tmp.write_text(json.dumps(led, indent=0, sort_keys=True))
    tmp.replace(STATE / "ledger.json")


def load_rejected() -> dict:
    """Files archive.org refused for good (HTTP 400 BadContent, e.g. malformed PDFs).

    Kept apart from ledger.json, which lists only real item copies. A row is
    skipped while the file keeps the same size and mtime; a changed file is
    tried again (swccg-guild/work#1359)."""
    f = STATE / "rejected.json"
    return json.loads(f.read_text()) if f.exists() else {}


def save_rejected(rej: dict) -> None:
    STATE.mkdir(parents=True, exist_ok=True)
    tmp = STATE / "rejected.json.part"
    tmp.write_text(json.dumps(rej, indent=0, sort_keys=True))
    tmp.replace(STATE / "rejected.json")


def permanently_rejected(error: Exception) -> bool:
    text = str(error)
    return "HTTP 400" in text and "BadContent" in text


class Stop(Exception):
    pass


class DeleteRefused(Exception):
    """archive.org did not take a deletion now. Uploads are not affected."""


def request(method, url, auth=None, data=None, headers=None, timeout=600):
    h = {"User-Agent": UA, **(headers or {})}
    if auth:
        h["Authorization"] = auth
    req = urllib.request.Request(url, data=data, headers=h, method=method)
    return urllib.request.urlopen(req, timeout=timeout)


def over_limit(auth: str, item: str) -> bool:
    acc = auth.split()[1].split(":")[0]
    q = urllib.parse.urlencode({"check_limit": 1, "accesskey": acc, "bucket": item})
    with request("GET", f"{S3}/?{q}", timeout=60) as r:
        j = json.loads(r.read())
    if j.get("over_limit"):
        # "detail" explains which limit it is; it must never carry the key into the log.
        print("IA-LIMIT", item, json.dumps(j.get("detail"), sort_keys=True).replace(acc, "***")[:400], flush=True)
    return bool(j.get("over_limit"))


def room(auth: str, item: str) -> bool:
    """False when archive.org asks us to wait, or does not answer the question."""
    try:
        return not over_limit(auth, item)
    except (OSError, ValueError) as e:
        print("IA-LIMIT", item, "check failed:", type(e).__name__, flush=True)
        return False


def item_owner_ok(item: str, auth: str) -> bool:
    """A new item id only: an id that already exists (anyone's) is never reused
    unless our own ledger already holds files in it."""
    with request("GET", f"{META}/{item}", timeout=60) as r:
        j = json.loads(r.read() or b"{}")
    return not j


def put(auth: str, item: str, name: str, path: Path, md5hex: str, meta: dict, first: bool) -> None:
    url = f"{S3}/{item}/{urllib.parse.quote(name)}"
    h = {"Content-MD5": base64.b64encode(bytes.fromhex(md5hex)).decode(),
         "Content-Length": str(path.stat().st_size),
         "x-archive-queue-derive": "0", "x-archive-keep-old-version": "0"}
    if first:
        h["x-amz-auto-make-bucket"] = "1"
        h["x-archive-size-hint"] = str(10 * 1024 ** 3)
        for k, v in meta.items():
            h[f"x-archive-meta01-{k}" if k == "subject" else f"x-archive-meta-{k}"] = \
                urllib.parse.quote(v) if any(ord(c) > 127 for c in v) else v
    wait = 60
    for attempt in range(4):
        try:
            with path.open("rb") as f, request("PUT", url, auth, f, h) as r:
                r.read()
            return
        except urllib.error.HTTPError as e:
            body = e.read()[:300].decode("utf-8", "replace")
            if e.code == 429:
                raise Stop(f"429 from archive.org S3: {body[:120]}")
            if e.code in (503, 500) or "SlowDown" in body:
                ra = e.headers.get("Retry-After")
                time.sleep(max(wait, int(ra) if ra and ra.isdigit() else 0)); wait *= 2
                continue
            raise RuntimeError(f"HTTP {e.code}: {body[:160]}")
        except FileNotFoundError:
            raise RuntimeError("the file was removed or renamed during the run") from None
        except OSError:
            time.sleep(wait); wait *= 2
            continue
    raise Stop("archive.org S3 kept refusing; stopping this run")


def delete(auth: str, item: str, name: str) -> bool:
    """IA S3 DELETE of one file and its derivatives. True when gone (404 counts as gone)."""
    url = f"{S3}/{item}/{urllib.parse.quote(name)}"
    h = {"x-archive-cascade-delete": "1", "x-archive-keep-old-version": "0"}
    why = ""
    for attempt in range(2):
        if attempt:
            time.sleep(DELETE_RETRY_S)
        try:
            with request("DELETE", url, auth, None, h, timeout=120) as r:
                r.read()
            return True
        except urllib.error.HTTPError as e:
            body = e.read()[:300].decode("utf-8", "replace")
            if e.code == 404:
                return True
            why = f"HTTP {e.code}: {' '.join(body.split())[:120]}"
            if e.code == 429:
                break
            if e.code not in (500, 502, 503, 504) and "SlowDown" not in body:
                raise RuntimeError(f"HTTP {e.code}: {body[:160]}")
        except OSError as e:
            why = type(e).__name__
    raise DeleteRefused(why)


def load_deletes() -> dict:
    """Waiting periods and refused deletions; never the only record of what to delete.
    The list itself is worked out again from the ledger, the removal list and the disk."""
    try:
        data = json.loads((STATE / "deletes.json").read_text())
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_deletes(data: dict) -> None:
    STATE.mkdir(parents=True, exist_ok=True)
    tmp = STATE / "deletes.json.part"
    tmp.write_text(json.dumps(data, indent=0, sort_keys=True))
    tmp.replace(STATE / "deletes.json")


def load_accepted() -> dict:
    """"<item>/<name>" -> deletion archive.org accepted but has not shown to be done yet.
    An unreadable file is an error: forgetting these would report photographs as removed."""
    f = STATE / "deletions.json"
    return json.loads(f.read_text()) if f.exists() else {}


def save_accepted(accepted: dict) -> None:
    STATE.mkdir(parents=True, exist_ok=True)
    tmp = STATE / "deletions.json.part"
    tmp.write_text(json.dumps(accepted, indent=0, sort_keys=True))
    tmp.replace(STATE / "deletions.json")


def ask_delete(auth: str, accepted: dict, item: str, name: str, sha1hex: str | None, why: str) -> None:
    """Send one deletion and remember it until archive.org shows it done. Raises like delete()."""
    delete(auth, item, name)
    key = f"{item}/{name}"
    old = accepted.get(key, {})
    now = time.time()
    accepted[key] = {"item": item, "name": name, "sha1": sha1hex, "why": why, "sent": now,
                     "first": old.get("first", now), "times": old.get("times", 0) + 1}
    save_accepted(accepted)


def item_state(item: str) -> tuple[dict, bool]:
    """({file name: sha1} the item lists now, True when no task of it is waiting or running)."""
    with request("GET", f"{META}/{item}", timeout=120) as r:
        j = json.loads(r.read() or b"{}")
    if not isinstance(j.get("files"), list):
        raise ValueError("the item did not list its files")
    return {f.get("name"): (f.get("sha1") or "").lower() for f in j["files"]}, not (j.get("tasks") or j.get("pending_tasks"))


def download_gone(item: str, name: str) -> bool:
    """A removed file must not be downloadable either."""
    try:
        with request("HEAD", f"https://archive.org/download/{item}/{urllib.parse.quote(name)}", timeout=60):
            return False
    except urllib.error.HTTPError as e:
        return e.code in (403, 404, 410)


def confirm_deletes(led: dict, accepted: dict) -> tuple[dict, list]:
    """Look which accepted deletions are done. Returns (stats, keys to ask for again)."""
    st: dict = {}
    again: list = []
    for item in sorted({r["item"] for r in accepted.values()}):
        try:
            listed, idle = item_state(item)
        except (OSError, ValueError) as e:
            print("IA-DELETE-CHECK skip", item, type(e).__name__, flush=True); continue
        for key in [k for k, r in accepted.items() if r["item"] == item]:
            r = accepted[key]
            now_there, was = listed.get(r["name"]), (r.get("sha1") or "").lower()
            if now_there is not None and (not was or not now_there or now_there == was):
                lp = local_path(item, r["name"])
                if r["why"] == "missing" and (key in led or (lp is not None and lp.exists())):
                    del accepted[key]  # the file is on the wiki again: it stays
                    continue
                age = time.time() - r["sent"]
                if key not in led and (age >= DELETE_AGAIN_S or (idle and age >= DELETE_AGAIN_IDLE_S)):
                    again.append(key)
                continue
            try:
                if r["why"] == "denylist" and now_there is None and not download_gone(item, r["name"]):
                    continue
            except OSError as e:
                print("IA-DELETE-CHECK skip", item, type(e).__name__, flush=True); continue
            del accepted[key]
            st["deleted_" + r["why"]] = st.get("deleted_" + r["why"], 0) + 1
        time.sleep(GAP_S)
    save_accepted(accepted)
    return st, again


def plan_deletes(led: dict, deny: tuple[set, set], prune_missing: bool, unsent_sizes=frozenset()) -> dict:
    """{"denylist": [keys], "missing": [keys]}: (a) every ledger copy on the removal list and
    (b) with prune_missing, copies whose file is gone from disk (deleted or renamed on the wiki).
    A gone file of the same size as one still to be sent may be its old name: that copy stays
    until the new one is there."""
    todo: dict = {"denylist": [], "missing": []}
    missing = 0
    for key, r in list(led.items()):
        item, name = r.get("item", ""), r.get("name", "")
        if not item.startswith("swccg-wiki-images-"):
            continue
        if denied(name, r.get("sha1"), deny):
            todo["denylist"].append(key)
        elif prune_missing:
            lp = local_path(item, name)
            if lp is not None and not lp.exists():
                missing += 1
                if r.get("size") not in unsent_sizes:
                    todo["missing"].append(key)
    if missing and (not IMAGES.is_dir() or not any(IMAGES.iterdir()) or missing > PRUNE_MAX):
        print("IA-PRUNE refused", missing, "missing files (images volume unmounted or over IA_PRUNE_MAX",
              PRUNE_MAX, "); denylist deletes still run", flush=True)
        todo["missing"] = []
    return todo


def purge_ledger(auth: str, led: dict, deny: tuple[set, set], prune_missing: bool, dry_run: bool,
                 seconds: float = 240, unsent_sizes=frozenset(), removals_only: bool = False,
                 send=None) -> dict:
    """Delete from our image items what plan_deletes() lists, removals first. A refusal starts a
    waiting period for that kind of deletion and ends only this part. Never raises for a refusal.

    "asked_*" counts requests archive.org took, "deleted_*" files it no longer lists, and
    "waiting_*" everything in between, with the hours since we first wanted it gone."""
    todo, state, st = plan_deletes(led, deny, prune_missing, unsent_sizes), load_deletes(), {}
    if dry_run:
        return {"would_delete_" + why: len(keys_) for why, keys_ in todo.items() if keys_}
    deadline = time.monotonic() + seconds
    accepted = load_accepted()
    again: list = []
    if accepted:
        st, again = confirm_deletes(led, accepted)
        for key in again:
            todo[accepted[key]["why"]].append(key)
    since, waits = state.get("since", {}), state.get("waits", {})
    now = time.time()
    state["since"] = since = {k: since.get(k, now) for keys_ in todo.values() for k in keys_
                               if k not in accepted}
    done = 0
    try:
        for why in ("denylist", "missing"):
            if why == "missing" and removals_only:
                break
            wait = waits.get(why, {})
            if not todo[why] or time.time() < wait.get("until", 0):
                continue
            refused = None
            for number, key in enumerate(todo[why]):
                if time.monotonic() >= deadline:
                    break
                r = led.get(key) or accepted[key]
                try:
                    if number % 25 == 0 and not room(auth, r["item"]):
                        raise DeleteRefused("task queue over limit")
                    ask_delete(auth, accepted, r["item"], r["name"], r.get("sha1"), why)
                    accepted[key]["first"] = min(accepted[key]["first"], since.get(key, accepted[key]["first"]))
                except DeleteRefused as e:
                    refused = str(e); break
                except RuntimeError as e:
                    print("IA-DEL-ERR", why, str(e)[:120], flush=True)
                    st["delete_errors"] = st.get("delete_errors", 0) + 1; continue
                led.pop(key, None); since.pop(key, None); done += 1
                st["asked_" + why] = st.get("asked_" + why, 0) + 1
                if done % 25 == 0:
                    save_ledger(led)
                time.sleep(GAP_S)
            if refused is None:
                waits.pop(why, None)
            else:
                times = wait.get("refusals", 0) + 1
                first, longest = DELETE_WAIT_S[why]
                pause = min(longest, first * 2 ** (times - 1))
                waits[why] = {"refusals": times, "until": time.time() + pause, "reason": refused}
                print("IA-DELETE-REFUSED", why, refused, "| next try in", int(pause // 60), "min", flush=True)
                break  # one task queue: the other kind would be refused too
    finally:
        state["waits"] = waits
        if done:
            save_ledger(led)
        save_accepted(accepted)
        save_deletes(state)
    for why, keys_ in todo.items():
        left = [since[k] for k in keys_ if k in since]
        left += [r["first"] for r in accepted.values() if r["why"] == why]
        if left:
            st["waiting_" + why] = len(left)
            st["waiting_" + why + "_hours"] = round((time.time() - min(left)) / 3600, 1)
    late = st.get("waiting_denylist", 0) and st["waiting_denylist_hours"] * 3600 >= DELETE_ALERT_S
    if late and time.time() - state.get("alerted", 0) >= DELETE_ALERT_S:
        if send is None:
            from wayback_health_alert import notify as send
        body = (f"{st['waiting_denylist']} files on the removal list are not deleted at archive.org yet, the oldest "
                f"after {st['waiting_denylist_hours']:.0f} hours. The job keeps trying. journalctl -u swccg-ia-backup")
        if send("archive.org: removals are waiting", body):
            state["alerted"] = time.time(); save_deletes(state)
    return st


def purge_metadata(auth: str, deny: tuple[set, set], dry_run: bool) -> dict:
    """Full sweep: read every image item's public file list and delete each denylisted file,
    including copies the ledger does not know about."""
    st: dict = {}
    accepted = load_accepted()
    for item in items_for("images"):
        with request("GET", f"{META}/{item}/files", timeout=120) as r:
            files = json.loads(r.read() or b"{}").get("result") or []
        for f in files:
            name = f.get("name") or ""
            if f.get("source") != "original" or name.startswith(item + "_") or name.startswith("history/"):
                if not (f.get("sha1") or "").lower() in deny[0]:
                    continue
            if not denied(name, f.get("sha1"), deny):
                continue
            if dry_run:
                st["would_delete"] = st.get("would_delete", 0) + 1; continue
            ask_delete(auth, accepted, item, name, f.get("sha1"), "denylist")
            st["asked"] = st.get("asked", 0) + 1
            time.sleep(GAP_S)
        time.sleep(2)
    return st


def verify(led: dict, items: list[str]) -> dict:
    """One metadata request per item: mark files whose stored SHA-1 matches."""
    stats = {}
    for item in items:
        try:
            with request("GET", f"{META}/{item}/files", timeout=120) as r:
                files = json.loads(r.read() or b"{}").get("result") or []
        except (urllib.error.URLError, OSError, ValueError) as e:
            print("IA-VERIFY skip", item, str(e)[:80], flush=True); continue
        stored = {f.get("name"): f.get("sha1") for f in files}
        for key, row in led.items():
            if row.get("item") != item or row.get("verified"):
                continue
            if stored.get(row["name"]) == row["sha1"]:
                row["verified"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                stats["verified"] = stats.get("verified", 0) + 1
            elif row["name"] in stored:
                stats["sha1_differs"] = stats.get("sha1_differs", 0) + 1
            else:
                stats["not_listed_yet"] = stats.get("not_listed_yet", 0) + 1
        time.sleep(2)
    return stats


TIERS = ("new", "changed", "earlier")


def unsent(items: dict, led: dict, rej: dict, deny: tuple[set, set], group: str) -> list:
    """Every file that archive.org does not have in its present form, the most exposed first:
    (tier, mtime, item, name, size). Tier 0 has no copy there, 1 an older one, 2 is an earlier
    version of a wiki file. Cheap: sizes and times only."""
    out = []
    for item, (root, _, _) in items.items():
        for p in files_under(root):
            try:
                st = p.stat()
            except OSError:
                continue
            name = str(p.relative_to(root))
            key = f"{item}/{name}"
            same = [r and r.get("size") == st.st_size and r.get("mtime") == int(st.st_mtime)
                    for r in (led.get(key), rej.get(key))]
            if any(same) or (group == "images" and bare_name(name) in deny[1]):
                continue
            tier = 2 if item == ARCHIVE_ITEM else 1 if key in led else 0
            out.append((tier, st.st_mtime, item, name, st.st_size))
    return sorted(out)


def held_items(items: dict) -> set:
    """Items where archive.org holds the queue back behind a failed task. What we send there waits
    unprocessed and uses up our allowance of queued tasks, so the other items stop too
    (25 Dec 2026: the virus check failed on all 16 folder items). No answer means not held."""
    held = set()
    for item in items:
        try:
            with request("GET", f"{META}/{item}/tasks", timeout=60) as r:
                tasks = json.loads(r.read() or b"{}").get("result") or []
        except (OSError, ValueError, AttributeError) as e:
            print("IA-HELD check failed", item, type(e).__name__, flush=True); continue
        if any(isinstance(t, dict) and t.get("status") in ("error", "paused") for t in tasks):
            held.add(item)
    if held:
        print("IA-HELD", len(held), "of", len(items), "items wait behind a failed task at archive.org:",
              " ".join(sorted(held)), flush=True)
    return held


def report(group: str, left: list, stats: dict, dry_run: bool) -> None:
    """How many files are only on our server (or there only in an older form) after this run."""
    row = {"at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "group": group,
           "uploaded": stats.get("uploaded", 0), "bytes_left": sum(x[4] for x in left)}
    row.update({"left_" + t: sum(x[0] == i for x in left) for i, t in enumerate(TIERS)})
    row.update({k: v for k, v in stats.items() if k.startswith(("asked_", "deleted_", "waiting_"))})
    print("IA-LEFT", json.dumps(row, sort_keys=True), flush=True)
    if dry_run:
        return
    STATE.mkdir(parents=True, exist_ok=True)
    tmp = STATE / f"status-{group}.json.part"
    tmp.write_text(json.dumps(row, sort_keys=True))
    tmp.replace(STATE / f"status-{group}.json")
    history = STATE / "history.jsonl"
    lines = history.read_text().splitlines()[-4999:] if history.exists() else []
    history.write_text("\n".join(lines + [json.dumps(row, sort_keys=True)]) + "\n")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--group", choices=["snapshots", "images"])
    ap.add_argument("--minutes", type=float, default=50)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--workers", type=int, default=int(os.environ.get("IA_BACKUP_WORKERS", "4")),
                    help="parallel uploads (archive.org's SlowDown / task-queue limit still stop the run)")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--verify-only", action="store_true")
    ap.add_argument("--purge-denylist", action="store_true",
                    help="read every image item's metadata and delete denylisted files (full sweep)")
    ap.add_argument("--delete-minutes", type=float, default=4,
                    help="part of --minutes kept for deletions when some are due")
    ap.add_argument("--prune-missing", action="store_true",
                    help="with --group images: also delete copies of files deleted or renamed on the wiki")
    a = ap.parse_args()
    led = load_ledger()
    rej = load_rejected()
    if a.verify_only or (not a.group and not a.purge_denylist):
        items = sorted({r["item"] for r in led.values() if not r.get("verified")})
        st = verify(led, items); save_ledger(led)
        print("IA-VERIFY", json.dumps(st, sort_keys=True), flush=True)
        return 0
    auth = keys()
    try:
        removal = RemovalList()
    except OSError as e:
        print("IA-NO-REMOVAL-LIST", type(e).__name__, "nothing was sent or deleted", flush=True)
        return 1
    deny = removal.current()
    if a.purge_denylist:
        try:
            st = purge_metadata(auth, deny, a.dry_run)
        except DeleteRefused as e:
            print("IA-DELETE-REFUSED sweep", e, "| run it again later", flush=True)
            return 1
        pl = purge_ledger(auth, led, deny, False, a.dry_run, seconds=a.minutes * 60)
        print("IA-PURGE", json.dumps({**st, **pl}, sort_keys=True), "denylist", len(deny[0]), len(deny[1]), flush=True)
        return 0
    finish = time.monotonic() + a.minutes * 60
    due = a.group == "images" and (any(plan_deletes(led, deny, a.prune_missing).values())
                                    or (STATE / "deletions.json").exists())
    deadline = finish - (min(a.delete_minutes, a.minutes / 2) * 60 if due else 0)
    stop = threading.Event()
    lock = threading.Lock()
    stats: dict = {}
    sent = [0]

    def bump(k, n=1):
        with lock:
            stats[k] = stats.get(k, 0) + n

    def withheld(name, sha1hex):
        shas, names = removal.current()
        return (sha1hex or "") in shas or (a.group == "images" and bare_name(name) in names)

    def upload(item, name, key, p, st, md5hex, sha1hex, meta, first):
        if stop.is_set():
            return
        try:
            if withheld(name, sha1hex):  # listed since this file was queued
                bump("skipped_denylist"); return
        except OSError as e:
            print("IA-STOP the removal list cannot be read:", type(e).__name__, flush=True); stop.set(); return
        try:
            put(auth, item, name, p, md5hex, meta, first)
        except Stop as e:
            print("IA-STOP", str(e), flush=True); stop.set(); return
        except RuntimeError as e:
            if permanently_rejected(e):
                with lock:
                    rej[key] = {"item": item, "name": name, "size": st.st_size, "mtime": int(st.st_mtime),
                                "sha1": sha1hex, "error": "HTTP 400 BadContent",
                                "at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
                print("IA-REJECTED", key, "archive.org BadContent; not retried until the file changes", flush=True)
                bump("rejected"); return
            print("IA-ERR", key, str(e)[:120], flush=True); bump("errors"); return
        with lock:
            led[key] = {"item": item, "name": name, "size": st.st_size, "mtime": int(st.st_mtime),
                        "sha1": sha1hex, "put": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
            stats["uploaded"] = stats.get("uploaded", 0) + 1
            stats["bytes"] = stats.get("bytes", 0) + st.st_size
            if stats["uploaded"] % 25 == 0:
                save_ledger(led)
        time.sleep(GAP_S)

    items = {item: v for item, v in items_for(a.group).items() if v[0].is_dir()}
    queue = unsent(items, led, rej, deny, a.group)
    if queue and not a.dry_run:
        held = held_items({item: items[item] for item in sorted({row[2] for row in queue})})
        # Still sent, but last in their tier: a file in the queue there is better than none.
        queue.sort(key=lambda row: (row[0], row[2] in held))
    begun, parked, checks = set(), set(), {}
    with ThreadPoolExecutor(max_workers=a.workers) as pool:
        inflight = []
        for tier, _, item, name, _ in queue:
            if stop.is_set() or time.monotonic() > deadline or (a.limit and sent[0] >= a.limit):
                break
            if item in parked:
                continue
            root, title, desc = items[item]
            key, p = f"{item}/{name}", root / name
            try:
                st = p.stat()
                if withheld(name, None):
                    bump("skipped_denylist"); continue
                md5hex, sha1hex = hashes(p)
                if withheld(name, sha1hex):
                    bump("skipped_denylist"); continue
            except FileNotFoundError:
                if not removal.path.exists():
                    print("IA-STOP the removal list is gone", flush=True); stop.set(); break
                continue  # removed or renamed since the scan
            with lock:
                row = led.get(key)
                if row and row.get("sha1") == sha1hex:
                    row.update(size=st.st_size, mtime=int(st.st_mtime))
                    continue
                first = item not in begun and not any(r.get("item") == item for r in led.values())
            if first and not a.dry_run and not item_owner_ok(item, auth):
                print("IA-ITEM taken", item, flush=True); parked.add(item); continue
            begun.add(item)
            sent[0] += 1
            if a.dry_run:
                bump("would_upload"); bump("bytes", st.st_size); continue
            checks[item] = checks.get(item, 0) + 1
            if checks[item] % 50 == 1 and not room(auth, item):
                # The limit is asked per item. Try one other item before giving up for this run.
                parked.add(item)
                if len(parked) >= min(2, len(items)):
                    print("IA-PAUSE task queue over limit; stopping this run", flush=True)
                    stop.set(); break
                continue
            meta = {"mediatype": "data", "collection": "opensource_media",  # Community Data
                    "title": title, "description": desc, "creator": "swccg.com", "subject": "Star Wars CCG",
                    "source": "https://swccg.com/"}
            if first:  # the first PUT creates the item; let it finish alone
                upload(item, name, key, p, st, md5hex, sha1hex, meta, True)
                continue
            inflight.append(pool.submit(upload, item, name, key, p, st, md5hex, sha1hex, meta, False))
            if len(inflight) >= a.workers * 2:
                inflight.pop(0).result()
        for f in inflight:
            f.result()
    if not a.dry_run:
        save_ledger(led)
        save_rejected(rej)
    left = unsent(items, led, rej, removal.current() if removal.path.exists() else deny, a.group)
    if a.group == "images" and removal.path.exists():
        # When archive.org stopped the uploads, only removals are still worth asking for.
        pst = purge_ledger(auth, led, removal.current(), a.prune_missing, a.dry_run,
                           seconds=max(30, finish - time.monotonic()),
                           unsent_sizes={size for _, _, _, _, size in left}, removals_only=stop.is_set())
        if pst:
            print("IA-PURGE", json.dumps(pst, sort_keys=True), flush=True)
            stats.update(pst)
    report(a.group, left, stats, a.dry_run)
    total = {}
    for r in led.values():
        total[r["item"]] = total.get(r["item"], 0) + 1
    print("IA-BACKUP", json.dumps(stats, sort_keys=True), "items", json.dumps(total, sort_keys=True), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())

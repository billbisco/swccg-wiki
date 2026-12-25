"""Settle Archive Droid problems that are already resolved, and give transient
failures another round (swccg-guild/work#1515).

"look at the problems and see what's going on. See if some of
these are actually resolved". The ledger (done.json) kept ~480 failed/retry
rows. Many are not open work:

* a forwarding alias (stevetotheizz0.github.io -> stephenskilton.com) whose
  target is already verified;
* an old swccg.com snapshot ``<slug>-bf.html`` whose file is gone and whose
  ``<slug>.html`` twin is verified;
* one of our own files that has a SHA-1-verified archive.org item copy, which
  is its archive.org backup (#1375 D2);
* a web.archive.org/web/<timestamp>/ URL: it already is a Wayback capture;
* a file in one of our private GitHub repositories: archive.org can never save it;
* a live forum.starwarsccg.org / www.starwarsccg.org URL (the worker never
  submits those) whose route C swccg.com snapshot is verified.

settle() marks each of these ``status: "settled"`` with the reason and, where
there is one, the verified URL that covers it. Settled rows are terminal: the
worker never submits them, and the status page leaves them out of Problems.
Nothing here makes a network call; the evidence is the ledger itself, the IA
item ledger and the snapshot folder.

retry_walk() returns ledger rows that left queue.txt (the 14 Nov 2026 queue
reset) but failed only for a transient reason (per-host daily limit, our own
connection refused, a stalled job...). Before #1515 the worker only retried
rows still in queue.txt, so these stayed failed forever.
"""
from __future__ import annotations

import json
import os
import re
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path

SETTLED = "settled"
OPEN = {"failed", "retry"}
# Rows still waiting on archive.org. Only the "a verified URL already covers
# this" rules (alias target, superseded -bf twin, route C snapshot) settle them;
# 545 October stevetotheizz0 jobs whose stephenskilton target is verified sat
# in the 10-per-run stale-job reconciler (#1515).
WAITING = {"pending", "unverified", "ok"}
# Our own repositories that are private on GitHub: archive.org gets a 404.
PRIVATE_GITHUB_REPOS = {"billbisco/ai-team-skills", "billbisco/grok-skills", "swccg-guild/work"}
_WAYBACK_CAPTURE = re.compile(r"^https?://web\.archive\.org/web/\d{4,14}(?:[a-z]{2}_)?/", re.I)
_BF = re.compile(r"-bf\.html$")


def _iso(t: datetime | None = None) -> str:
    return (t or datetime.now(timezone.utc)).strftime("%Y-%m-%dT%H:%M:%SZ")


def _verified(done: dict, url: str | None) -> bool:
    return bool(url) and (done.get(url) or {}).get("status") == "verified"


def route_c_snapshot(url: str) -> str | None:
    """swccg.com snapshot URL that stands in for a live starwarsccg.org URL (route C), or None.

    www.starwarsccg.org/<slug>/           -> /snapshots/pc/<slug>.html
    forum.../viewtopic.php?p=N            -> /snapshots/forum/pN.html
    forum.../viewtopic.php?t=N[&start=S]  -> /snapshots/forum/tN[-startS].html
    """
    try:
        parts = urllib.parse.urlsplit(url)
    except ValueError:
        return None
    host = (parts.hostname or "").lower()
    if host in ("www.starwarsccg.org", "starwarsccg.org"):
        slug = parts.path.strip("/")
        if slug and "/" not in slug and not parts.query:
            return f"https://swccg.com/snapshots/pc/{slug}.html"
        return None
    if host == "forum.starwarsccg.org" and parts.path.endswith("/viewtopic.php"):
        q = urllib.parse.parse_qs(parts.query)
        if "p" in q and q["p"][0].isdigit():
            return f"https://swccg.com/snapshots/forum/p{q['p'][0]}.html"
        if "t" in q and q["t"][0].isdigit():
            start = q.get("start", ["0"])[0]
            suffix = f"-start{start}" if start.isdigit() and start != "0" else ""
            return f"https://swccg.com/snapshots/forum/t{q['t'][0]}{suffix}.html"
    return None


def private_repo(url: str) -> str | None:
    try:
        parts = urllib.parse.urlsplit(url)
    except ValueError:
        return None
    host = (parts.hostname or "").lower()
    bits = [b for b in parts.path.split("/") if b]
    if host in ("github.com", "raw.githubusercontent.com") and len(bits) >= 2:
        repo = f"{bits[0]}/{bits[1]}".lower()
        if repo in PRIVATE_GITHUB_REPOS:
            return repo
    if host == "api.github.com" and len(bits) >= 3 and bits[0] == "repos":
        repo = f"{bits[1]}/{bits[2]}".lower()
        if repo in PRIVATE_GITHUB_REPOS:
            return repo
    return None


def why_settled(url: str, entry: dict | None, done: dict, *, worker, ia_covered: set[str] | None,
                snapshot_exists) -> tuple[str, str | None] | None:
    """(reason, covered_by) when this open row or untried queue line is not open work, else None."""
    target = worker.alias_target(url)
    if target and _verified(done, target):
        return "forwarding alias; the target it forwards to is verified", target
    if worker.snapshot_relpath(url) and _BF.search(url):
        twin = _BF.sub(".html", url)
        if _verified(done, twin) and not snapshot_exists(url):
            return "superseded snapshot: file gone, the same page without -bf is verified", twin
    if (entry or {}).get("status") in WAITING:
        if worker.banned(url):
            snap = route_c_snapshot(url)
            if _verified(done, snap):
                return "live Cloudflare-blocked URL; its route C swccg.com snapshot is verified", snap
        return None
    # #1530 ("If it's an obvious issue where we need a fresh wayback copy. Just
    # proceed."): a row demoted because its cited Wayback capture vanished (recapture) needs a
    # fresh capture; the item copy does not replace the dead link the wiki cites.
    if ia_covered and not (entry or {}).get("recapture"):
        try:
            from ia_item_backup import ledger_key_for_url
            key = ledger_key_for_url(url)
        except Exception:  # noqa: BLE001 - a bad ledger never settles anything
            key = None
        if key and key in ia_covered:
            return "verified archive.org item copy (SHA-1 checked) is the archive.org backup (#1375 D2)", None
    if _WAYBACK_CAPTURE.match(url):
        return "already a Wayback Machine capture", url
    repo = private_repo(url)
    if repo:
        return f"private GitHub repository {repo}; archive.org cannot save it", None
    if worker.banned(url):
        snap = route_c_snapshot(url)
        if _verified(done, snap):
            return "live Cloudflare-blocked URL; its route C swccg.com snapshot is verified", snap
    return None


ITEM_COPY_REASON = "verified archive.org item copy"


def reopen_recaptures(done: dict, changed: dict, *, worker, now_t: datetime | None = None, log=print) -> int:
    """#1530: rows demoted for a dead Wayback capture (recapture) that were settled on their
    item copy go back to retry, due now, so the worker saves a fresh capture."""
    now_t = now_t or datetime.now(timezone.utc)
    n = 0
    for url, e in done.items():
        if not (isinstance(e, dict) and e.get("status") == SETTLED and e.get("recapture")):
            continue
        st = e.get("settled") or {}
        if st.get("by") or not str(st.get("reason", "")).startswith(ITEM_COPY_REASON):
            continue
        e.pop("settled", None)
        e.update(status="retry", tries=0, last=_iso(now_t - worker.RETRY_AFTER),
                 reopened={"at": _iso(now_t), "was": "settled", "reason": "dead capture needs a fresh one",
                           "ticket": 1530})
        changed[url] = e
        n += 1
        log("REOPENED", url, "| dead capture needs a fresh one (#1530)", flush=True)
    return n


def settle(urls: list[str], done: dict, changed: dict, *, worker, ia_covered: set[str] | None = None,
           now_t: datetime | None = None, log=print) -> int:
    """Mark resolved problems (and never-submittable queue lines) settled. Returns how many."""
    root = worker.snapshot_root()

    def snapshot_exists(url: str) -> bool:
        f = worker.snapshot_file(url, root)
        return bool(f) and f.exists()

    at = _iso(now_t)
    reopen_recaptures(done, changed, worker=worker, now_t=now_t, log=log)
    candidates = [u for u, e in done.items() if isinstance(e, dict) and e.get("status") in OPEN | WAITING]
    # Untried queue lines that can never be open work (a Wayback capture, a private
    # repo, a banned live URL). Never settles an untried line by item copy or alias:
    # order_queue already places or skips those.
    candidates += [u for u in dict.fromkeys(urls) if u not in done and (
        worker.banned(u) or _WAYBACK_CAPTURE.match(u) or private_repo(u))]
    count = 0
    for url in candidates:
        entry = done.get(url)
        found = why_settled(url, entry, done, worker=worker, ia_covered=ia_covered,
                            snapshot_exists=snapshot_exists)
        if not found:
            continue
        reason, by = found
        new = dict(entry or {"capture": "", "tries": 0})
        new.update(status=SETTLED, settled={"at": at, "reason": reason, **({"by": by} if by else {}),
                                            "was": (entry or {}).get("status", "new"), "ticket": 1515},
                   last=(entry or {}).get("last") or at)
        done[url] = new
        changed[url] = new
        count += 1
        log("SETTLED", url, "|", reason, "|", by or "-", flush=True)
    if count:
        log("SETTLE-PROBLEMS", count, "rows settled", flush=True)
    return count


def retry_walk(urls: list[str], done: dict, *, worker, now_t: datetime | None = None) -> list[str]:
    """Open ledger rows outside queue.txt that are due another try (transient failure)."""
    now_t = now_t or datetime.now(timezone.utc)
    queued = set(urls)
    out = []
    for url, e in done.items():
        if url in queued or not isinstance(e, dict) or e.get("status") not in OPEN:
            continue
        if worker.banned(url) or worker.own_wiki_url(url):
            continue
        if e["status"] == "failed" and not worker.stale(e, now_t):
            continue
        if e["status"] == "retry":
            try:
                last = worker.parse(e["last"])
            except Exception:  # noqa: BLE001
                continue
            if now_t - last < worker.RETRY_AFTER:
                continue
        out.append(url)
    return out


SETTLE_INBOX = "settle-inbox"
SETTLE_DONE = "settle-receipts"


def apply_settle_inbox(directory, urls: list[str], done: dict, changed: dict, *,
                       now_t: datetime | None = None, log=print) -> int:
    """Settle rows a person or AI checked by hand (#1518): unsavable sources (site
    gone and no usable capture anywhere) and URLs no wiki page cites any more.
    With "action": "retry" a row whose source is alive but whose recorded
    capture is bad goes back to retry (tries 0, capture cleared, old one kept).

    <control>/settle-inbox/*.json: {"schema": 1, "ticket": N, "updates":
    {url: {"reason": "...", "evidence": "...", "action": "settle" | "retry"}}}. A row settles only while it is
    still open (failed / retry / pending / unverified / ok) or an untried queue
    line; verified or already settled rows are left alone. Each file moves to
    settle-receipts/ with what happened to every row, so nothing is lost.
    """
    inbox = Path(directory) / SETTLE_INBOX
    if not inbox.is_dir():
        return 0
    queued = set(urls)
    at = _iso(now_t)
    count = 0
    for path in sorted(inbox.glob("*.json")):
        report = {}
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            ticket = int(data.get("ticket") or 0)
            if data.get("schema") != 1 or ticket <= 0 or not isinstance(data.get("updates"), dict):
                raise ValueError("needs schema 1, a ticket number and updates")
            for url, row in data["updates"].items():
                reason = str((row or {}).get("reason") or "").strip()
                evidence = str((row or {}).get("evidence") or "").strip()
                entry = done.get(url)
                status = (entry or {}).get("status") if entry else ("new" if url in queued else None)
                if (row or {}).get("action") == "retry" and status == SETTLED and \
                        ((entry or {}).get("settled") or {}).get("by") == "settle-inbox":
                    # A row settled by hand can be reopened for another save.
                    was = entry["settled"].get("was")
                    status = was if was in {"unverified", "failed", "retry"} else "retry"
                    entry = {k: v for k, v in entry.items() if k != "settled"}
                    entry["status"] = status
                if not reason:
                    report[url] = "no reason"
                elif status is None:
                    report[url] = "not in the ledger or queue"
                elif status not in OPEN | WAITING | {"new"}:
                    report[url] = f"left alone ({status})"
                elif (row or {}).get("action") == "retry":
                    # The source is alive but the recorded capture is bad (it does
                    # not exist, or redirects to another time): save it again.
                    if status not in {"unverified", "failed", "retry"}:
                        report[url] = f"retry only for unverified/failed/retry ({status})"
                        continue
                    new = dict(entry)
                    new.update(status="retry", tries=0, last=at,
                               reset={"at": at, "reason": reason, "was": status, "ticket": ticket,
                                      "old_capture": entry.get("capture") or "", "by": "settle-inbox"})
                    new["capture"] = ""
                    for k in ("job_id", "verify", "verify_tries"):
                        new.pop(k, None)
                    done[url] = changed[url] = new
                    report[url] = "retry"
                    count += 1
                    log("RESET-RETRY", url, "|", reason[:100], flush=True)
                else:
                    new = dict(entry or {"capture": "", "tries": 0})
                    new.update(status=SETTLED, last=(entry or {}).get("last") or at,
                               settled={"at": at, "reason": reason, "was": status, "ticket": ticket,
                                        **({"evidence": evidence} if evidence else {}), "by": "settle-inbox"})
                    done[url] = changed[url] = new
                    report[url] = "settled"
                    count += 1
                    log("SETTLED", url, "|", reason[:100], flush=True)
        except (OSError, ValueError, TypeError, AttributeError) as error:
            report = {"$file": f"rejected: {type(error).__name__}: {str(error)[:120]}"}
        out = Path(directory) / SETTLE_DONE
        out.mkdir(parents=True, exist_ok=True)
        (out / path.name).write_text(json.dumps({"at": at, "report": report,
                                                 "original": path.read_text(encoding="utf-8")[:1 << 20]},
                                                indent=1), encoding="utf-8")
        os.unlink(path)
        log("SETTLE-INBOX", path.name, sum(1 for v in report.values() if v == "settled"), "settled",
            sum(1 for v in report.values() if v == "retry"), "retry", flush=True)
    return count

#!/usr/bin/env python3
"""Captures of outside sources we can no longer compare with the live page (swccg-guild/work#1518).

The worker verifies a capture by comparing it with the live source. When the
source site is gone (DNS gone, connection refused, HTTP 404/410) or refuses
automated fetches (401/403/429/5xx), that comparison can never pass, and the
row stays unverified or failed for ever. ("proceed in the way
you feel is best"): count a capture as verified in that case when archive.org's
CDX index lists it with HTTP 200 for that exact URL and the capture itself
opens as a real page (raw ``id_`` fetch: HTTP 200 with Wayback capture headers,
enough bytes, a real title for HTML, no challenge / consent / not-archived page).
The receipt says how it was verified (``method: cdx-200-capture-check``) and
what the source answered, so these stay distinguishable from byte/text matches.

The archive.org reads are CDX and replay reads only (never a save), one every
ARCHIVE_GAP_S, and a pass stops at the first refusal or 429/5xx:

  # rows to check (JSON on stdout)
  python3 ops/wayback_source_gone.py candidates > rows.json
  # probe sources, read CDX, open captures; resumable. Time-boxed for manpc
  # (--seconds 55), or --loop on gemp as a one-off unit: it waits out a refusal
  # (--cooldown, default 15 min) and stops after --max-hours.
  python3 ops/wayback_source_gone.py check rows.json --state state.json --seconds 55
  # write the verify-inbox receipt for the worker (lane "source-gone")
  python3 ops/wayback_source_gone.py receipt rows.json state.json > source-gone-<date>.json

The worker applies the receipt through apply_verify_inbox (the only writer of
done.json). A receipt may replace a row's recorded capture only when it names
that capture in ``replaces_capture``.

Not covered: our own content (we hold the source), Cloudflare-banned live hosts
(route C snapshots instead), and YouTube (videos get archive.org movie items;
YouTube captures are mostly consent pages).
"""
from __future__ import annotations

import argparse
import gzip
import html
import json
import os
import re
import socket
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

METHOD = "cdx-200-capture-check"
LANE = "source-gone"
UA = "swccg-wiki-preservation/1.0 (https://github.com/billbisco/swccg-wiki; source-gone check)"
SKIP_HOSTS = {"www.youtube.com", "youtube.com", "youtu.be", "m.youtube.com"}
CANDIDATE_STATUSES = {"unverified", "failed", "retry"}
MIN_BYTES = 1500
ARCHIVE_GAP_S = 4.0
PROBE_TIMEOUT_S = 12
BAD_TITLE = re.compile(r"just a moment|attention required|before you continue|consent|"
                       r"\b404\b|not found|page not found|access denied|forbidden|"
                       r"wayback machine|internet archive: digital library|\bhrm\b|"
                       r"sign in|log in to|captcha|domain (?:is )?for sale|parked", re.I)
BAD_BODY = re.compile(r"cf-browser-verification|challenge-platform|Wayback Machine has not archived|"
                      r"consent\.youtube\.com|This page is not available", re.I)
# A recorded capture that does not exist or points at another time.
BAD_CAPTURE = re.compile(r"capture HTTP 404|redirects to another capture|strict check|not archived", re.I)
WB = re.compile(r"^https?://web\.archive\.org/web/(\d{14})(?:[a-z]{2}_)?/(.+)$")


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# --------------------------------------------------------------------------- gemp side
def candidates(done: dict, worker) -> list[dict]:
    rows = []
    for url, e in done.items():
        if not isinstance(e, dict) or e.get("status") not in CANDIDATE_STATUSES:
            continue
        host = (urllib.parse.urlsplit(url).hostname or "").lower()
        if host in SKIP_HOSTS or worker.own_wiki_url(url) or worker.banned(url):
            continue
        if worker.alias_target(url):
            continue  # settled through its target instead
        rows.append({"url": url, "status": e["status"], "capture": e.get("capture") or "",
                     "reason": str((e.get("verify") or {}).get("reason") or e.get("error") or "")[:120]})
    return rows


# --------------------------------------------------------------------------- manpc side
class Refused(Exception):
    """archive.org refused or throttled us: stop this pass."""


def _open(url: str, timeout: int, follow: bool = True):
    opener = urllib.request.build_opener() if follow else urllib.request.build_opener(_NoRedirect)
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        resp = opener.open(req, timeout=timeout)
        return resp.status, {k.lower(): v for k, v in resp.headers.items()}, resp.read(4 << 20)
    except urllib.error.HTTPError as e:
        return e.code, {k.lower(): v for k, v in (e.headers or {}).items()}, (e.read(1 << 16) if e.fp else b"")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def probe_source(url: str, hosts: dict | None = None) -> dict:
    """What the live source answers: gone | blocked | alive (never archive.org).

    hosts caches a whole-host answer (no DNS, refused, timed out) so a dead
    site with hundreds of rows is probed once."""
    host = (urllib.parse.urlsplit(url).hostname or "").lower()
    if hosts is not None and host in hosts:
        return dict(hosts[host])
    out = _probe(url)
    if hosts is not None and out["state"] == "gone" and not out["detail"].startswith("HTTP"):
        hosts[host] = out
    return out


def _probe(url: str) -> dict:
    try:
        code, _h, _b = _open(url, PROBE_TIMEOUT_S)
    except urllib.error.URLError as e:
        reason = e.reason
        if isinstance(reason, socket.gaierror):
            return {"state": "gone", "detail": "host does not resolve"}
        if isinstance(reason, ConnectionRefusedError):
            return {"state": "gone", "detail": "connection refused"}
        if isinstance(reason, (socket.timeout, TimeoutError)):
            return {"state": "gone", "detail": "connection timed out"}
        return {"state": "blocked", "detail": f"unreachable ({type(reason).__name__})"}
    except (socket.timeout, TimeoutError):
        return {"state": "gone", "detail": "timed out"}
    except Exception as e:  # noqa: BLE001
        return {"state": "blocked", "detail": f"unreachable ({type(e).__name__})"}
    if code in (404, 410):
        return {"state": "gone", "detail": f"HTTP {code}"}
    if code == 200:
        return {"state": "alive", "detail": "HTTP 200"}
    return {"state": "blocked", "detail": f"HTTP {code}"}


def _archive(url: str, timeout: int = 40, follow: bool = False):
    try:
        code, hdr, body = _open(url, timeout, follow=follow)
    except urllib.error.URLError as e:
        if isinstance(e.reason, ConnectionRefusedError) or "refused" in str(e.reason).lower():
            raise Refused(str(e.reason)) from e
        raise
    if code == 429 or code >= 500:
        raise Refused(f"HTTP {code}")
    return code, hdr, body


def cdx_200(url: str) -> list[list[str]]:
    q = "https://web.archive.org/cdx/search/cdx?" + urllib.parse.urlencode(
        {"url": url, "output": "json", "fl": "timestamp,original,statuscode,mimetype,length",
         "filter": "statuscode:200", "limit": "-8"})
    code, _h, body = _archive(q, follow=True)
    if code != 200:
        return []
    rows = json.loads(body or b"[]")
    return [r for r in rows[1:] if len(r) >= 5][::-1]  # newest first


def title_of(body: bytes) -> str:
    m = re.search(rb"<title[^>]*>(.*?)</title>", body, re.I | re.S) or \
        re.search(rb'<meta[^>]+property="og:title"[^>]+content="([^"]*)"', body, re.I)
    return html.unescape(m.group(1).decode("utf-8", "replace")).strip()[:160] if m else ""


def judge_capture(ts: str, original: str, mimetype: str) -> tuple[bool, str, dict]:
    raw = f"https://web.archive.org/web/{ts}id_/{original}"
    code, hdr, body = _archive(raw)
    if hdr.get("content-encoding", "") == "gzip" or body[:2] == b"\x1f\x8b":
        try:
            body = gzip.decompress(body)
        except OSError:
            pass
    why = []
    if code != 200:
        why.append(f"HTTP {code}")
    if not any(k.startswith("x-archive-orig-") or k == "memento-datetime" for k in hdr):
        why.append("no Wayback capture headers")
    if len(body) < MIN_BYTES:
        why.append(f"only {len(body)} bytes")
    title = ""
    if "html" in (mimetype or "") or body.lstrip()[:15].lower().startswith((b"<!doctype", b"<html")):
        title = title_of(body)
        if not title:
            why.append("no <title>")
        elif BAD_TITLE.search(title):
            why.append("error-like title")
        if BAD_BODY.search(body[:200000].decode("utf-8", "replace")):
            why.append("challenge/consent/not-archived page")
    return (not why), "; ".join(why) or "ok", {"title": title, "bytes": len(body), "mimetype": mimetype}


def check(rows: list[dict], state: dict, seconds: float, log=print) -> str:
    """Resumable pass. Returns 'done', 'more' or 'refused'."""
    t0 = time.monotonic()
    results = state.setdefault("results", {})
    hosts = state.setdefault("hosts", {})
    for row in rows:
        url = row["url"]
        if url in results:
            continue
        if time.monotonic() - t0 > seconds:
            return "more"
        source = probe_source(url, hosts)
        res = {"at": now_iso(), "source": source}
        if source["state"] == "alive":
            if BAD_CAPTURE.search(row.get("reason") or ""):
                res["outcome"] = "retry"  # live source, recorded capture is bad: save again
            else:
                res["outcome"] = "source alive; the worker's normal comparison applies"
            results[url] = res
            continue
        try:
            found = None
            tried = []
            existing = WB.match(row.get("capture") or "")
            options = []
            if existing:
                options.append((existing.group(1), existing.group(2), "text/html"))
            time.sleep(ARCHIVE_GAP_S)
            for r in cdx_200(url):
                options.append((r[0], r[1], r[3]))
            for ts, original, mime in options[:4]:
                if (ts, original) in tried:
                    continue
                tried.append((ts, original))
                time.sleep(ARCHIVE_GAP_S)
                ok, why, info = judge_capture(ts, original, mime)
                if ok:
                    found = {"capture": f"https://web.archive.org/web/{ts}/{original}", **info}
                    break
            res["capture"] = found
            res["outcome"] = "capture checked" if found else "no CDX 200 capture opened as a real page"
        except Refused as e:
            log("REFUSED", url, str(e)[:80], flush=True)
            return "refused"
        except Exception as e:  # noqa: BLE001
            res["outcome"] = f"check error {type(e).__name__}: {str(e)[:80]}"
        results[url] = res
        log("CHECKED", url, "|", source["detail"], "|", res["outcome"], flush=True)
    return "done"


def receipt(rows: list[dict], state: dict) -> dict:
    by_url = {r["url"]: r for r in rows}
    updates = {}
    for url, res in (state.get("results") or {}).items():
        cap = (res.get("capture") or {}).get("capture")
        if not cap or url not in by_url:
            continue
        old = by_url[url].get("capture") or ""
        entry = {"capture": cap, "status": "verified",
                 "verify": {"at": res["at"], "method": METHOD, "source": res["source"],
                            "capture_title": res["capture"].get("title"),
                            "capture_bytes": res["capture"].get("bytes"),
                            "note": "source cannot be compared (gone or refuses automated fetches); "
                                    "CDX lists this capture with HTTP 200 and it opens as a real page (#1518)"}}
        if old and old != cap:
            entry["replaces_capture"] = old
        updates[url] = entry
    return {"schema": 1, "lane": LANE, "updates": updates}


def retry_batch(state: dict, ticket: int) -> dict:
    """settle-inbox batch: live sources whose recorded capture is bad go back to retry."""
    updates = {url: {"action": "retry", "reason": "source is alive; the recorded capture does not exist "
                                                   "or redirects to another time, so save it again",
                     "evidence": f"{res['source']['detail']} at {res['at']}"}
               for url, res in (state.get("results") or {}).items() if res.get("outcome") == "retry"}
    return {"schema": 1, "ticket": ticket, "updates": updates}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("candidates")
    c.add_argument("--repo", default=str(Path(__file__).resolve().parents[1]))
    k = sub.add_parser("check")
    k.add_argument("rows")
    k.add_argument("--state", required=True)
    k.add_argument("--seconds", type=float, default=55)
    k.add_argument("--loop", action="store_true", help="repeat passes until done (one-off unit on gemp)")
    k.add_argument("--cooldown", type=float, default=900)
    k.add_argument("--max-hours", type=float, default=6)
    r = sub.add_parser("receipt")
    r.add_argument("rows")
    r.add_argument("state")
    t = sub.add_parser("retry-batch")
    t.add_argument("state")
    t.add_argument("--ticket", type=int, default=1518)
    a = ap.parse_args(argv)
    if a.cmd == "candidates":
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import wayback_worker as worker
        done = json.loads((Path(a.repo) / worker.DONE).read_text(encoding="utf-8"))
        json.dump(candidates(done, worker), sys.stdout)
        return 0
    if a.cmd == "retry-batch":
        json.dump(retry_batch(json.loads(Path(a.state).read_text(encoding="utf-8")), a.ticket), sys.stdout, indent=0)
        return 0
    rows = json.loads(Path(a.rows).read_text(encoding="utf-8"))
    if a.cmd == "check":
        path = Path(a.state)
        stop_at = time.monotonic() + a.max_hours * 3600
        while True:
            state = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
            try:
                verdict = check(rows, state, a.seconds)
            finally:
                tmp = path.with_suffix(".tmp")
                tmp.write_text(json.dumps(state, indent=0), encoding="utf-8")
                os.replace(tmp, path)
            n = len(state.get("results") or {})
            print(f"SOURCE-GONE {verdict.upper()} checked {n} of {len(rows)}", flush=True)
            if not a.loop or verdict == "done" or time.monotonic() > stop_at:
                return 0
            if verdict == "refused":
                time.sleep(a.cooldown)
    state = json.loads(Path(a.state).read_text(encoding="utf-8"))
    json.dump(receipt(rows, state), sys.stdout, indent=0)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

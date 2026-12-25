#!/usr/bin/env python3
"""Add verified Wayback captures to the wiki pages that need them (Story swccg-guild/work#1320).

Runs after each normal `wayback_worker.py` run (and by hand). Reads only `status: verified`
entries of ops/wayback/done.json and edits as the Archive Droid bot account:

  (a) original upload  https://swccg.com/wiki/images/x/xy/<Name>
      -> File:<Name>, a line under "== Preservation ==".
  (b) forum post/thread snapshot  https://swccg.com/snapshots/forum/p<N>.html  (or t<N>.html)
      -> every main or File page whose external links cite viewtopic.php?...p=<N>
         (t<N>: cites of t=<N> with no p=). " Preserved copy: [<capture> Internet Archive]"
         goes inside that <ref> (before </ref>), or right after the link outside a ref,
         or replaces a "(Thread snapshot not yet archived ...)" placeholder.
  (c) ops/wayback/link-extra.json: other posts/threads a snapshot also holds.
  (d) swccg-guild/work#1375 D2, its own phase after (a)-(c): every row of the
      ia_item_backup.py ledger whose SHA-1 archive.org verified, for a current file
      (item swccg-wiki-images-<hex>, name <hh>/<Name>) -> File:<Name>, an IA_LINE under
      "== Preservation ==", only while the wiki's current file has the same SHA-1.
      The backup job overwrites the item file when a new version is uploaded, so the line says
      "copy of this file" and stays true. Old versions (-archive) and snapshots are backups only. Budget SWCCG_LINK_IA_MAX
      edits / SWCCG_LINK_IA_SECONDS; summary for the staff page in ia-links.json next to
      linker.json.

  (e) File pages whose Wayback line is older than the current file version (the file was replaced after
      the capture), found with one database query: a .txt line is relabelled with the upload date of the
      version it is a copy of; on any other file it is removed, because a scan, photo or PDF may have
      been replaced to take something out.

Idempotent: a page that already carries a Wayback copy of the same original or snapshot is
skipped. Never raises into the worker: run_safe() catches everything.

Credentials: /root/.config/swccg-wayback/wiki-bot.env (WIKI_BOT_USER / WIKI_BOT_PASS),
root-only, never logged or committed.
"""
from __future__ import annotations

import argparse
import http.cookiejar
import json
import os
import re
import subprocess
import sys
import time
import traceback
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ia_item_backup as IA  # noqa: E402

API = os.environ.get("SWCCG_WIKI_API", "https://swccg.com/wiki/api.php")
ENV_FILE = Path(os.environ.get("SWCCG_LINK_ENV", "/root/.config/swccg-wayback/wiki-bot.env"))
STATE_FILE = Path(os.environ.get("SWCCG_LINK_STATE", "/root/.local/state/swccg-wayback/linker.json"))
DB_CONTAINER = os.environ.get("SWCCG_WIKI_DB_CONTAINER", "swccg_wiki_db")
DONE = "ops/wayback/done.json"
EXTRA = "ops/wayback/link-extra.json"
UA = "swccg-wayback-linker/1.0 (https://github.com/billbisco/swccg-wiki; Archive Droid)"
SUMMARY = "Add verified Wayback copy"
STALE_SUMMARY = "Preservation: this Wayback copy is of an earlier version of the file"
STALE_MAX = int(os.environ.get("SWCCG_LINK_STALE_MAX", "60"))
STALE_SECONDS = float(os.environ.get("SWCCG_LINK_STALE_SECONDS", "45"))
PACE = float(os.environ.get("SWCCG_LINK_PACE", "0.5"))
IA_SUMMARY = "Add verified archive.org item copy"
IA_MAX = int(os.environ.get("SWCCG_LINK_IA_MAX", "150"))
# 90 s keeps worker (12 min) + Wayback links (90 s) + item copies near the timer (#1375 review).
IA_SECONDS = float(os.environ.get("SWCCG_LINK_IA_SECONDS", "90"))
IA_MIN_PROGRESS = 3  # pages per run even when the budget is gone (#1359 E)
IA_LINE = ("archive.org copy of this file (SHA-1 checked by archive.org; updated there when a new version is uploaded): "
           "[%s Internet Archive item].")
IA_DONE = {"edited", "already"}

IMAGE = re.compile(r"^https?://(?:www\.)?swccg\.com/wiki/images/[0-9a-f]/[0-9a-f]{2}/([^/?#]+)$")
FORUM_SNAP = re.compile(r"^https?://(?:www\.)?swccg\.com/snapshots/forum/([pt])(\d+)\.html$")
PLACEHOLDER = re.compile(r"\(Thread snapshot not yet archived[^)]*\)")
PRESERVATION_PENDING = "A Wayback copy of this upload is pending the central wiki-original preservation queue."
# A capture never changes, so its line names the version it is a copy of: "this exact original" became
# false as soon as the file was replaced.
ORIGINAL_LINE = ("Wayback copy of the version %s (SHA-256 verified by the central preservation owner): "
                 "[%s Internet Archive].")
STALE_SQL = """
SELECT DISTINCT CONVERT(i.img_name USING utf8mb4), CONVERT(i.img_timestamp USING utf8mb4)
FROM externallinks e JOIN page p ON p.page_id = e.el_from JOIN image i ON i.img_name = p.page_title
WHERE p.page_namespace = 6
  AND e.el_to_domain_index LIKE '%org.archive.web.%'
  AND e.el_to_path LIKE '/web/%swccg.com%/images/%'
  AND e.el_to_path NOT LIKE '%/images/archive/%'
  AND SUBSTRING(e.el_to_path, 6, 14) < CONVERT(i.img_timestamp USING utf8mb4)
"""
FORUM_SQL = """
SELECT p.page_namespace, p.page_title, CONCAT(e.el_to_domain_index, e.el_to_path)
FROM externallinks e JOIN page p ON p.page_id = e.el_from
WHERE p.page_namespace IN (0, 6)
  AND e.el_to_domain_index LIKE '%starwarsccg.%'
  AND e.el_to_path LIKE '%viewtopic%'
"""


# ---------------------------------------------------------------- pure helpers (tested)

def file_title(original: str) -> str | None:
    m = IMAGE.match(original)
    if not m:
        return None
    return "File:" + urllib.parse.unquote(m.group(1)).replace("_", " ")


def forum_key(url: str) -> tuple[str, str] | None:
    """('p', '123') for a post link, ('t', '45') for a thread link with no p=; else None."""
    if "viewtopic" not in url:
        return None
    query = url.split("?", 1)[1] if "?" in url else ""
    q = urllib.parse.parse_qs(query.split("#", 1)[0])
    if q.get("p") and q["p"][0].isdigit():
        return ("p", q["p"][0])
    if q.get("t") and q["t"][0].isdigit():
        return ("t", q["t"][0])
    return None


def page_name(ns: int, title: str) -> str:
    t = title.replace("_", " ")
    return "File:" + t if int(ns) == 6 else t


def snapshot_keys(snap: str, extra: dict) -> list[tuple[str, str]]:
    m = FORUM_SNAP.match(snap)
    keys = [(m.group(1), m.group(2))] if m else []
    e = extra.get(snap) or {}
    keys += [("p", str(p)) for p in e.get("posts", [])]
    keys += [("t", str(t)) for t in e.get("topics", [])]
    return keys


def live_link_re(kind: str, num: str) -> re.Pattern:
    """A starwarsccg.org forum viewtopic URL citing post p=<num> (or thread t=<num>, no p=)."""
    base = r"https?://(?:forum\.|www\.)?starwarsccg\.org/(?:forum/)?viewtopic\.php\?[^\s\]|<}]*"
    if kind == "p":
        return re.compile(base + r"(?<![\w])p=" + num + r"(?!\d)[^\s\]|<}]*")
    return re.compile(r"https?://(?:forum\.|www\.)?starwarsccg\.org/(?:forum/)?viewtopic\.php\?"
                      r"(?:(?!p=)[^\s\]|<}])*(?<![\w])t=" + num + r"(?!\d)(?:(?!p=)[^\s\]|<}])*(?=[\s\]|<}]|$)")


# ---------------------------------------------------------------- stale preservation lines (#1625 follow-up)
# On a rename, blur or re-upload the File page keeps the old lines; they point at the old title or at
# earlier bytes, so they are replaced or relabelled instead of a second line being appended.
_IA_LINE_RE = re.compile(r"^.*archive\.org copy of this (?:exact original|file) .*$\n?", re.M)
_OLD_IA_WORDS = "archive.org copy of this exact original (SHA-1 checked by archive.org): "
_ORIG_LINE_RE = re.compile(r"^.*Wayback copy of (?:this exact original|the version (?:uploaded|captured) ).*$\n?", re.M)
_ORIG_WORDS_RE = re.compile(r"Wayback copy of this exact original\b")
_EMPTY_SECTION_RE = re.compile(r"\n== Preservation ==[ \t]*\n\s*(?=\[\[Category:|==|\Z)")
_MONTHS = ("January February March April May June July August September October November December").split()
_CAPTURE_RE = re.compile(r"web\.archive\.org/web/(\d{14})[a-z_]*/(\S+?)(?=[\s\]])")


def _norm_url(u: str) -> str:
    u = re.sub(r"^https?://(?:www\.)?", "", urllib.parse.unquote(u or "")).replace(" ", "_")
    return u.replace("wiki.swccg.com/images/", "swccg.com/wiki/images/")


def strip_stale_ia_lines(text: str, item: str, name: str) -> str:
    """Drop archive.org item lines that do not link this exact item file."""
    keep = {IA.download_url(item, name), "%s/%s/%s" % (IA.DOWNLOAD, item, name)}
    return _IA_LINE_RE.sub(lambda m: m.group(0) if any(k in m.group(0) for k in keep) else "", text)


def _day(ts: str) -> str:
    return "%d %s %s" % (int(ts[6:8]), _MONTHS[int(ts[4:6]) - 1], ts[:4])


def version_words(capture_ts: str, versions: list[str] | None) -> str:
    """"uploaded 9 October 2026": the newest version uploaded at or before the capture; without a
    known version, "captured <day>". versions: 14-digit UTC upload timestamps."""
    before = [v for v in versions or [] if v <= capture_ts]
    return "uploaded " + _day(max(before)) if before else "captured " + _day(capture_ts)


def original_line(capture: str, versions: list[str] | None = None) -> str:
    m = re.search(r"/web/(\d{14})", capture)
    return ORIGINAL_LINE % (version_words(m.group(1), versions), capture)


def strip_stale_original_lines(text: str, original: str, not_before: str | None = None,
                               versions: list[str] | None = None) -> str:
    """Wayback lines whose capture is of another URL (old title) are dropped. A capture older than the
    current file version (not_before = 14-digit UTC timestamp) is dropped too (e.g. a pre-blur photo),
    except on a .txt file, where the line stays and names the version it is a copy of."""
    want = _norm_url(original)
    is_text = want.lower().endswith(".txt")

    def keep(m):
        c = _CAPTURE_RE.search(m.group(0))
        if not c:
            return m.group(0)
        if "saved from the identical file" in m.group(0):
            return m.group(0)  # names the other file itself (same SHA-1): true as written
        if _norm_url(c.group(2)) != want:
            return ""
        if not_before and c.group(1) < not_before:
            if not is_text:
                return ""
            return _ORIG_WORDS_RE.sub("Wayback copy of the version " + version_words(c.group(1), versions), m.group(0))
        return m.group(0)
    return _ORIG_LINE_RE.sub(keep, text)


def denied_names() -> set:
    """Bare file names on the archive.org removal denylist; empty when unreadable."""
    try:
        return IA.load_denylist()[1]
    except Exception:  # noqa - no denylist readable: behave as before
        return set()


def denied_title(title: str, names: set | None = None) -> bool:
    """File title on the archive.org removal denylist (removed photos): never link it."""
    names = denied_names() if names is None else names
    return (title[5:] if title.startswith("File:") else title).replace(" ", "_") in names


def relabel_stale(text: str, original: str, versions: list[str]) -> str:
    """Correct every Wayback line of a replaced file; an emptied Preservation section goes too."""
    new = strip_stale_original_lines(text, original, max(versions), versions)
    return _EMPTY_SECTION_RE.sub("\n", new) if new != text else text


def has_capture_of(text: str, original: str, not_before: str | None = None) -> bool:
    """True if text already links a Wayback capture of this original URL (of the current version only,
    with not_before)."""
    tail = re.sub(r"^https?://(?:www\.)?", "", original)
    variants = {tail, urllib.parse.unquote(tail), urllib.parse.quote(urllib.parse.unquote(tail), safe="/:")}
    for v in variants:
        for m in re.finditer(r"web\.archive\.org/web/(\d{14})[a-z_]*/(?:https?://)?(?:www\.)?" + re.escape(v), text):
            if not not_before or m.group(1) >= not_before:
                return True
    return False


def add_original_line(text: str, capture: str, original: str, not_before: str | None = None,
                      versions: list[str] | None = None) -> str | None:
    """File page: add the Preservation line. None = already there. Stale lines (other title, or a
    capture older than the current version) are removed or relabelled; a pre-current capture is never added."""
    versions = versions or ([not_before] if not_before else None)
    clean = strip_stale_original_lines(text, original, not_before, versions)
    m = re.search(r"/web/(\d{14})", capture)
    if not_before and m and m.group(1) < not_before:
        return clean if clean != text else None
    if capture in clean or has_capture_of(clean, original, not_before):
        return clean if clean != text else None
    return _put_preservation_line(clean, original_line(capture, versions))


def ia_title(item: str, name: str) -> str | None:
    """File:<Name> for a current-file item row ("swccg-wiki-images-0", "00/Foo_bar.jpg"); None for
    old versions (-archive), snapshots or anything not laid out as <hh>/<file>."""
    m = IA.CURRENT_ITEM.match(item or "")
    parts = (name or "").split("/")
    if not m or len(parts) != 2 or len(parts[0]) != 2 or not parts[0].startswith(m.group(1)) or not parts[1]:
        return None
    return "File:" + parts[1].replace("_", " ")


def has_ia_copy(text: str, item: str, name: str) -> bool:
    """True if text already links this archive.org item file (encoded or not)."""
    return any(u in text for u in {IA.download_url(item, name), "%s/%s/%s" % (IA.DOWNLOAD, item, name)})


def add_ia_line(text: str, item: str, name: str) -> str | None:
    """File page: add the archive.org item line to == Preservation ==. None = already there.
    Lines linking another item file (old title / old version) are replaced, never kept beside it."""
    clean = strip_stale_ia_lines(text, item, name).replace(_OLD_IA_WORDS, IA_LINE.split("[")[0])
    if has_ia_copy(clean, item, name):
        return clean if clean != text else None
    return _put_preservation_line(clean, IA_LINE % IA.download_url(item, name))


def plan_ia_jobs(verified: dict) -> list[dict]:
    """One job per verified current-file ledger row (old versions and snapshots: backup only)."""
    jobs = []
    # #1359 E: read the denylist once. Re-reading it for each of 55,000 rows took
    # ~107 s, more than the phase's 90 s budget, so no run ever made an edit.
    names = denied_names()
    for _key, r in sorted(verified.items()):
        t = ia_title(r["item"], r["name"])
        if t and not denied_title(t, names):
            jobs.append({"title": t, "item": r["item"], "name": r["name"], "sha1": r["sha1"].lower(),
                         "key": "ia|%s|%s" % (t, r["sha1"].lower())})
    return jobs


def _put_preservation_line(text: str, line: str) -> str:
    """Same placement for Wayback and archive.org lines: replace the pending placeholder, else
    first line under == Preservation ==, else a new section before the categories (or at the end)."""
    if PRESERVATION_PENDING in text:
        return text.replace(PRESERVATION_PENDING, line, 1)
    if "== Preservation ==" in text:
        return text.replace("== Preservation ==", "== Preservation ==\n" + line, 1)
    m = re.search(r"\n(\[\[Category:)", text)
    if m:
        return text[:m.start()] + "\n== Preservation ==\n" + line + "\n" + text[m.start():]
    return text.rstrip() + "\n\n== Preservation ==\n" + line + "\n"


def _ref_span(text: str, pos: int) -> tuple[int, int] | None:
    """(start of ref content, index of </ref>) if pos sits inside <ref ...>...</ref>."""
    start = text.rfind("<ref", 0, pos)
    if start < 0:
        return None
    gt = text.find(">", start)
    if gt < 0 or gt > pos or text[gt - 1] == "/":
        return None
    close_before = text.rfind("</ref>", start, pos)
    if close_before >= 0:
        return None
    end = text.find("</ref>", pos)
    return (gt + 1, end) if end >= 0 else None


def _link_end(text: str, m: re.Match) -> int:
    """End of the external link containing the match: after ']' if bracketed, else after URL."""
    open_b = text.rfind("[", 0, m.start())
    if open_b >= 0 and open_b == m.start() - 1:
        close_b = text.find("]", m.end())
        nl = text.find("\n", m.end())
        if close_b >= 0 and (nl < 0 or close_b < nl):
            return close_b + 1
    return m.end()


def _sep(before: str) -> str:
    """House style: '... source. Preserved copy: [...]'."""
    return " " if before.endswith((".", "!", "?")) or not before else ". "


def add_preserved_copy(text: str, keys: list[tuple[str, str]], capture: str, snap: str) -> tuple[str, int]:
    """Add the capture next to every cite of the keys that has no Wayback copy yet.
    Returns (new_text, number_of_places_changed)."""
    if capture in text or has_capture_of(text, snap):
        return text, 0
    pc = "Preserved copy: [%s Internet Archive]" % capture
    edits: list[tuple[int, int, str]] = []
    seen_spans: set[tuple[int, int]] = set()
    for kind, num in keys:
        for m in live_link_re(kind, num).finditer(text):
            span = _ref_span(text, m.start())
            if span:
                if span in seen_spans:
                    continue
                seen_spans.add(span)
                seg = text[span[0]:span[1]]
                if "web.archive.org" in seg:
                    continue
                ph = PLACEHOLDER.search(seg)
                if ph:
                    edits.append((span[0] + ph.start(), span[0] + ph.end(), pc))
                else:
                    body = seg.rstrip()
                    body_end = span[0] + len(body)
                    edits.append((body_end, body_end, _sep(body) + pc))
            else:
                end = _link_end(text, m)
                nl = text.find("\n", end)
                eol = nl if nl >= 0 else len(text)
                bol = text.rfind("\n", 0, m.start()) + 1
                line = text[bol:eol]
                table = line.lstrip().startswith(("|", "!")) or "||" in line
                # Table cell: right after the link. Other lines: end of line (house style).
                rest = text[end:eol]
                if "web.archive.org" in (rest if table else line):
                    continue
                ph = PLACEHOLDER.search(rest)
                if ph:
                    edits.append((end + ph.start(), end + ph.end(), pc))
                elif table:
                    edits.append((end, end, " " + pc))
                else:
                    stop = bol + len(line.rstrip())
                    edits.append((stop, stop, _sep(line.rstrip()) + pc))
    if not edits:
        return text, 0
    out = text
    for a, b, s in sorted(set(edits), reverse=True):
        out = out[:a] + s + out[b:]
    return out, len(set(edits))


def plan_jobs(done: dict, cites: dict, extra: dict) -> list[dict]:
    """Jobs from verified done.json entries. cites: {(kind, num): set(page names)}."""
    jobs = []
    for url, e in done.items():
        if e.get("status") != "verified" or not e.get("capture"):
            continue
        cap = e["capture"]
        t = file_title(url)
        if t:
            jobs.append({"kind": "original", "title": t, "url": url, "capture": cap})
            continue
        keys = snapshot_keys(url, extra)
        if not keys:
            continue
        pages = set()
        for k in keys:
            pages |= cites.get(k, set())
        for p in sorted(pages):
            jobs.append({"kind": "snapshot", "title": p, "url": url, "capture": cap, "keys": keys})
    return jobs


# ---------------------------------------------------------------- I/O

def _db_lines(sql: str, what: str, run=subprocess.run) -> list[str]:
    proc = run(
        ["docker", "exec", "-i", DB_CONTAINER, "sh", "-c",
         'export MYSQL_PWD="$MYSQL_PASSWORD"; mysql -N -u"$MYSQL_USER" "$MYSQL_DATABASE"'],
        input=sql.encode(), stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120, check=False)
    if proc.returncode != 0:
        raise RuntimeError("%s query failed rc=%s" % (what, proc.returncode))
    return proc.stdout.decode("utf-8", "replace").splitlines()


def stale_files_from_db(run=subprocess.run) -> list[tuple[str, str]]:
    """[(File title, current version timestamp)] of files replaced after a Wayback capture they link."""
    rows = [ln.split("\t") for ln in _db_lines(STALE_SQL, "replaced file", run)]
    return sorted((page_name(6, r[0]), r[1]) for r in rows if len(r) == 2)


def forum_cites_from_db(run=subprocess.run) -> dict:
    cites: dict = {}
    for line in _db_lines(FORUM_SQL, "forum cite", run):
        parts = line.split("\t")
        if len(parts) != 3:
            continue
        k = forum_key(parts[2])
        if k:
            cites.setdefault(k, set()).add(page_name(int(parts[0]), parts[1]))
    return cites


class Wiki:
    def __init__(self, api: str = API):
        self.api = api
        self.op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        self.csrf = None

    def call(self, params: dict, post: bool = False) -> dict:
        params = dict(params, format="json", formatversion="2")
        data = urllib.parse.urlencode(params).encode()
        req = urllib.request.Request(self.api if post else self.api + "?" + data.decode(),
                                     data=data if post else None, headers={"User-Agent": UA})
        with self.op.open(req, timeout=60) as r:
            return json.load(r)

    def login(self, env_file: Path = ENV_FILE) -> str:
        env = {}
        for line in env_file.read_text().splitlines():
            k, _, v = line.strip().partition("=")
            env[k] = v
        tok = self.call({"action": "query", "meta": "tokens", "type": "login"})["query"]["tokens"]["logintoken"]
        r = self.call({"action": "login", "lgname": env["WIKI_BOT_USER"], "lgpassword": env["WIKI_BOT_PASS"],
                       "lgtoken": tok}, post=True)["login"]
        if r.get("result") != "Success":
            raise RuntimeError("wiki login: %s" % r.get("result"))
        self.csrf = self.call({"action": "query", "meta": "tokens"})["query"]["tokens"]["csrftoken"]
        return r.get("lgusername", "")

    def page(self, title: str):
        p = self.call({"action": "query", "titles": title, "prop": "revisions",
                       "rvprop": "content|timestamp", "rvslots": "main", "curtimestamp": 1})
        cur = p.get("curtimestamp")
        pg = p["query"]["pages"][0]
        if pg.get("missing") or "revisions" not in pg:
            return None, None, cur
        rev = pg["revisions"][0]
        return rev["slots"]["main"]["content"], rev["timestamp"], cur

    def file_timestamp(self, title: str) -> str | None:
        """14-digit UTC timestamp of the current file version, or None."""
        p = self.call({"action": "query", "titles": title, "prop": "imageinfo", "iiprop": "timestamp"})
        for pg in p.get("query", {}).get("pages", []):
            ii = pg.get("imageinfo") or []
            if ii and ii[0].get("timestamp"):
                return re.sub(r"\D", "", ii[0]["timestamp"])[:14]
        return None

    def file_versions(self, title: str) -> tuple[str | None, list[str]]:
        """(current file URL, 14-digit UTC upload timestamps of the versions, newest first)."""
        p = self.call({"action": "query", "titles": title, "prop": "imageinfo", "iiprop": "timestamp|url",
                       "iilimit": "50"})
        for pg in p.get("query", {}).get("pages", []):
            ii = pg.get("imageinfo") or []
            if ii:
                return ii[0].get("url"), [re.sub(r"\D", "", i["timestamp"])[:14] for i in ii if i.get("timestamp")]
        return None, []

    def sha1s(self, titles: list[str]) -> dict:
        """{title as asked: hex SHA-1 of the current file, or None if missing}; up to 50 titles."""
        p = self.call({"action": "query", "titles": "|".join(titles[:50]), "prop": "imageinfo",
                       "iiprop": "sha1"}, post=True)
        q = p.get("query", {})
        back = {n["to"]: n["from"] for n in q.get("normalized", [])}
        out = {t: None for t in titles[:50]}
        for pg in q.get("pages", []):
            ii = pg.get("imageinfo") or []
            sha = (ii[0].get("sha1") or "").lower() if ii else ""
            out[back.get(pg.get("title"), pg.get("title"))] = sha or None
        return out

    def edit(self, title: str, text: str, base: str, start: str, summary: str) -> str:
        r = self.call({"action": "edit", "title": title, "text": text, "summary": summary, "bot": 1,
                       "nocreate": 1, "basetimestamp": base, "starttimestamp": start,
                       "token": self.csrf}, post=True)
        if "error" in r:
            return "error:" + r["error"].get("code", "?")
        return "edited" if r.get("edit", {}).get("result") == "Success" else "error:" + json.dumps(r)[:80]


def load_state() -> dict:
    try:
        return json.loads(STATE_FILE.read_text())
    except (OSError, ValueError):
        return {}


def save_state(state: dict) -> None:
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATE_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, sort_keys=True))
    os.replace(tmp, STATE_FILE)


RETRY = {"error:editconflict", "error:ratelimited", "error:badtoken", "exception"}


def link(repo: Path, *, seconds: float = 90, limit: int = 200, dry_run: bool = False,
         only: set | None = None, wiki: Wiki | None = None, cites: dict | None = None,
         ia_seconds: float | None = None, ia_limit: int | None = None,
         stale: list[tuple[str, str]] | None = None) -> dict:
    """Wayback phase, replaced-file phase in what is left of its time, then (#1375 D2) the archive.org
    item phase with its own budget. Returns the Wayback counts, with the other phases' counts under "stale" and "ia".
    The replaced files come from the database unless given (none when cites are given, as in tests)."""
    holder = {"wiki": wiki}

    def get_wiki() -> Wiki:
        if holder["wiki"] is None:
            w = Wiki()
            if not dry_run:
                w.login()
            holder["wiki"] = w
        return holder["wiki"]

    state, t0 = load_state(), time.time()
    try:
        counts = _link_wayback(repo, state, get_wiki, seconds=seconds, limit=limit, dry_run=dry_run,
                               only=only, cites=cites)
    except Exception as ex:  # the item phase still runs
        print("WAYBACK-LINK-ERR wayback phase", type(ex).__name__, str(ex)[:160], flush=True)
        counts = {"error": 1}
    try:
        rows = stale if stale is not None else [] if cites is not None or seconds <= 0 else stale_files_from_db()
        counts["stale"] = fix_stale(state, get_wiki, rows, seconds=min(seconds - (time.time() - t0), STALE_SECONDS),
                                    limit=min(limit, STALE_MAX), dry_run=dry_run, only=only)
    except Exception as ex:  # the item phase still runs
        print("WAYBACK-LINK-ERR stale phase", type(ex).__name__, str(ex)[:160], flush=True)
        counts["stale"] = {"error": 1}
    try:
        counts["ia"] = link_ia(state, get_wiki, dry_run=dry_run, only=only,
                               seconds=IA_SECONDS if ia_seconds is None else ia_seconds,
                               limit=IA_MAX if ia_limit is None else ia_limit)
    except Exception as ex:
        print("WAYBACK-LINK-ERR ia phase", type(ex).__name__, str(ex)[:160], flush=True)
        counts["ia"] = {"error": 1}
    return counts


def fix_stale(state: dict, get_wiki, rows: list[tuple[str, str]], *, seconds: float, limit: int,
              dry_run: bool = False, only: set | None = None) -> dict:
    """Correct the Wayback lines of files replaced since the capture. One look per file version."""
    t0 = time.time()
    todo = [(t, ts) for t, ts in rows if (not only or t in only) and not denied_title(t)
            and state.get("stale|%s|%s" % (t, ts)) in (None, *RETRY)]
    counts = {"files": len(rows), "todo": len(todo), "edited": 0, "already": 0, "missing": 0, "error": 0, "dry": 0}
    edits = 0
    for t, ts in todo:
        if time.time() - t0 > seconds or edits >= limit:
            break
        try:
            wiki = get_wiki()
            url, versions = wiki.file_versions(t)
            text, base, start = wiki.page(t)
            if text is None or not versions:
                res = "missing"
            else:
                new = relabel_stale(text, url, versions)
                if new == text:
                    res = "already"
                elif dry_run:
                    res = "dry"
                    print("WAYBACK-LINK stale dry", t, flush=True)
                else:
                    res = wiki.edit(t, new, base, start, STALE_SUMMARY)
                    edits += 1
                    print("WAYBACK-LINK stale", res, t, flush=True)
                    time.sleep(PACE)
        except Exception as ex:  # one page never stops the run
            res = "exception"
            print("WAYBACK-LINK-ERR stale", t, type(ex).__name__, str(ex)[:120], flush=True)
        counts[res if res in counts else "error"] += 1
        if not dry_run:
            state["stale|%s|%s" % (t, ts)] = res
    if not dry_run and todo:
        save_state(state)
    print("WAYBACK-LINK stale done", json.dumps(counts, sort_keys=True), flush=True)
    return counts


def _link_wayback(repo: Path, state: dict, get_wiki, *, seconds: float, limit: int, dry_run: bool,
                  only: set | None, cites: dict | None) -> dict:
    t0 = time.time()
    done = json.loads((repo / DONE).read_text())
    extra_p = repo / EXTRA
    extra = json.loads(extra_p.read_text()) if extra_p.exists() else {}
    if cites is None:
        cites = forum_cites_from_db()
    jobs = plan_jobs(done, cites, extra)
    if only:
        jobs = [j for j in jobs if j["title"] in only]
    todo = [j for j in jobs if state.get(j["title"] + "|" + j["capture"]) in (None, *RETRY)]
    counts = {"jobs": len(jobs), "todo": len(todo), "edited": 0, "already": 0, "missing": 0,
              "no-anchor": 0, "error": 0, "dry": 0}
    print("WAYBACK-LINK plan", json.dumps({k: counts[k] for k in ("jobs", "todo")}), flush=True)
    if not todo:
        return counts
    wiki = get_wiki()
    edits = 0
    for j in todo:
        if time.time() - t0 > seconds or edits >= limit:
            break
        key = j["title"] + "|" + j["capture"]
        try:
            text, base, start = wiki.page(j["title"])
            if text is None:
                res = "missing"
            else:
                if j["kind"] == "original" and denied_title(j["title"]):
                    new = text  # removed photo: never link it (#1625 follow-up)
                elif j["kind"] == "original":
                    ft = getattr(wiki, "file_timestamp", None)
                    nb = ft(j["title"]) if ft and j["title"].startswith("File:") else None
                    new = add_original_line(text, j["capture"], j["url"], nb)
                    new = new if new is not None else text
                else:
                    new, _n = add_preserved_copy(text, j["keys"], j["capture"], j["url"])
                if new == text:
                    # Original: line already there. Snapshot: this capture is there, or every
                    # cite already carries some Wayback copy; no cite found = no-anchor.
                    found = j["kind"] == "original" or any(
                        live_link_re(k, n).search(text) for k, n in j["keys"])
                    res = "already" if found or has_capture_of(text, j["url"]) else "no-anchor"
                elif dry_run:
                    res = "dry"
                    print("WAYBACK-LINK dry", j["title"], j["capture"], flush=True)
                else:
                    res = wiki.edit(j["title"], new, base, start, SUMMARY)
                    edits += 1
                    print("WAYBACK-LINK", res, j["title"], flush=True)
                    time.sleep(PACE)
        except Exception as ex:  # one page never stops the run
            res = "exception"
            print("WAYBACK-LINK-ERR", j["title"], type(ex).__name__, str(ex)[:120], flush=True)
        counts[res if res in counts else "error"] += 1
        if not dry_run:
            state[key] = res
    if not dry_run:
        save_state(state)
    print("WAYBACK-LINK done", json.dumps(counts, sort_keys=True), flush=True)
    return counts


def ia_summary_file() -> Path:
    return STATE_FILE.parent / "ia-links.json"


def ia_summary(jobs: list[dict], state: dict, edits: int) -> dict:
    """Staff-page summary of the archive.org item phase (all verified current files)."""
    vals = [state.get(j["key"]) for j in jobs]
    return {"schema_version": 1,
            "updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "ia_verified_current": len(jobs),
            "linked": sum(v in IA_DONE for v in vals),
            "todo": sum(v is None or v in RETRY for v in vals),
            "skipped_sha_mismatch": sum(v == "sha-mismatch" for v in vals),
            "last_run_edits": edits}


def write_ia_summary(summary: dict) -> None:
    f = ia_summary_file()
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(summary, sort_keys=True) + "\n")
    os.replace(tmp, f)


def link_ia(state: dict, get_wiki, *, seconds: float, limit: int, dry_run: bool = False,
            only: set | None = None, verified: dict | None = None) -> dict:
    """#1375 D2: add each SHA-1-verified archive.org item copy of a current file to its File page,
    once the wiki's current file has that same SHA-1. Bounded by edits (limit) and seconds."""
    t0 = time.time()
    if verified is None:
        verified = IA.load_verified()
    if verified is None:
        print("WAYBACK-LINK ia skipped: no readable archive.org item ledger", flush=True)
        return {}
    all_jobs = plan_ia_jobs(verified)
    jobs = [j for j in all_jobs if j["title"] in only] if only else all_jobs
    todo = [j for j in jobs if state.get(j["key"]) in (None, *RETRY)]
    counts = {"jobs": len(jobs), "todo": len(todo), "edited": 0, "already": 0, "missing": 0,
              "sha-mismatch": 0, "error": 0, "dry": 0}
    print("WAYBACK-LINK ia plan", json.dumps({k: counts[k] for k in ("jobs", "todo")}), flush=True)
    edits = 0
    planned_s = time.time() - t0
    if planned_s > seconds / 2:
        print(f"WAYBACK-LINK-SLOW-PLAN ia plan took {planned_s:.0f}s of {seconds:.0f}s", flush=True)
    # #1359 E: every run makes some progress: at least IA_MIN_PROGRESS pages are
    # handled even when planning used the budget (each costs a few seconds).
    handled = 0

    def out_of_budget() -> bool:
        if edits >= limit:
            return True
        # No budget at all (the unit is out of time) still means no work.
        return time.time() - t0 > seconds and (seconds <= 0 or handled >= min(IA_MIN_PROGRESS, limit))

    for i in range(0, len(todo), 50):
        if out_of_budget():
            break
        batch = todo[i:i + 50]
        try:
            wiki = get_wiki()
            shas = wiki.sha1s([j["title"] for j in batch])
        except Exception as ex:  # no SHA-1s, no edits: stop this phase, retry next run
            print("WAYBACK-LINK-ERR ia sha1", type(ex).__name__, str(ex)[:120], flush=True)
            break
        for j in batch:
            if out_of_budget():
                break
            try:
                sha = shas.get(j["title"])
                if sha is None:
                    res = "missing"
                elif sha != j["sha1"]:
                    res = "sha-mismatch"  # re-uploaded; the backup job will put the new version
                else:
                    text, base, start = wiki.page(j["title"])
                    new = None if text is None else add_ia_line(text, j["item"], j["name"])
                    if text is None:
                        res = "missing"
                    elif new is None:
                        res = "already"
                    elif dry_run:
                        res = "dry"
                        print("WAYBACK-LINK ia dry", j["title"], flush=True)
                    else:
                        res = wiki.edit(j["title"], new, base, start, IA_SUMMARY)
                        edits += 1
                        print("WAYBACK-LINK ia", res, j["title"], flush=True)
                        time.sleep(PACE)
            except Exception as ex:  # one page never stops the run
                res = "exception"
                print("WAYBACK-LINK-ERR ia", j["title"], type(ex).__name__, str(ex)[:120], flush=True)
            counts[res if res in counts else "error"] += 1
            handled += 1
            if not dry_run:
                state[j["key"]] = res
    if not dry_run:
        save_state(state)
        write_ia_summary(ia_summary(all_jobs, state, edits))
    print("WAYBACK-LINK ia done", json.dumps(counts, sort_keys=True), flush=True)
    return counts


def run_safe(repo: Path, **kw) -> None:
    """Called by wayback_worker.main(); never raises."""
    if not ENV_FILE.exists():
        print("WAYBACK-LINK skipped: no bot credential file", flush=True)
        return
    try:
        import fcntl
        STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
        with open(STATE_FILE.with_suffix(".lock"), "w") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                print("WAYBACK-LINK skipped: another linker is running", flush=True)
                return
            link(repo, **kw)
    except Exception as ex:
        print("WAYBACK-LINK-ERR", type(ex).__name__, str(ex)[:160], flush=True)
        traceback.print_exc(limit=3)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("repo", type=Path)
    ap.add_argument("--dry-run", action="store_true", help="print what would change; no edits, no state")
    ap.add_argument("--limit", type=int, default=200, help="max edits this run")
    ap.add_argument("--seconds", type=float, default=90)
    ap.add_argument("--only", action="append", help="limit to this page title (repeatable)")
    ap.add_argument("--ia-limit", type=int, default=IA_MAX, help="max archive.org item edits this run")
    ap.add_argument("--ia-seconds", type=float, default=IA_SECONDS)
    a = ap.parse_args()
    link(a.repo.resolve(), seconds=a.seconds, limit=a.limit, dry_run=a.dry_run,
         only=set(a.only) if a.only else None, ia_seconds=a.ia_seconds, ia_limit=a.ia_limit)
    return 0


if __name__ == "__main__":
    sys.exit(main())

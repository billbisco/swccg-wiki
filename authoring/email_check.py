#!/usr/bin/env python3
"""email_check.py - shared email-address check for wiki.swccg.com page text (swccg-guild/work#1659).

Rule (Bill, 2026-12-15): no personal contact details on the wiki. An address may stay only when it is an
organizational/department address, defunct, and in quoted historical material, or it is the wiki's own contact
address. The addresses that pass are the exact allowlist below. Every other address is flagged, including a
named person's own company mailbox (for example at decipher.com) and any Players Committee role address that
may still be active.

A line may keep another address only with a marker that gives a reason: <!-- email-ok: reason -->.
A marker with no reason does not exempt the line and is itself flagged.

Detected forms: plain addresses, mailto: links, and obfuscations: [at] (at) {at} <at>, the word "at"
followed later by a dot word, [dot] (dot) {dot} "dot", and the HTML entities &#64; &#x40; &commat;.

Used by authoring/style_lint.py (EMAIL flag), authoring/wiki_lint.py (bot saves via wiki_api_apply and
apply_guarded), and the pre-push checks in tools/dump_public_current.py, tools/push_wiki_dump.py and
tools/sync_delta.py.
"""
from __future__ import annotations

import re
from pathlib import Path

# Exact addresses that may stay (compared case-insensitively).
ALLOWED_ADDRESSES = frozenset({
    "ceo@decipher.com",
    "dcustserve@decipher.com",
    "ccgcustomerservice@decipher.com",
    "djedimaster@decipher.com",
    "majordomo@decipher.com",
    "wars.radio@decipher.com",
    "alderaanhq@egroups.com",
    "swccg.contact@proton.me",
})

FILE_EXT = {"png", "jpg", "jpeg", "gif", "svg", "webp", "pdf", "txt", "htm", "html", "tif", "tiff", "bmp", "zip", "wiki"}

_LOCAL = r"[A-Za-z0-9][A-Za-z0-9._%+'\-]*"
_LABEL = r"[A-Za-z0-9\-]+"
_DOT = r"(?:\s*(?:\[dot\]|\(dot\)|\{dot\}|<dot>)\s*|\s+dot\s+|\.)"
_AT_BRACKET = r"(?:\[\s*at\s*\]|\(\s*at\s*\)|\{\s*at\s*\}|<\s*at\s*>)"

# plain: local@domain.tld, with at most one space on either side of the @
PLAIN_RX = re.compile(r"(?<![\w.%+'\-])(" + _LOCAL + r")@[ ]?(" + _LABEL + r"(?:\." + _LABEL + r")+)", re.I)
# bracketed at: name [at] domain.tld  or  name [at] domain [dot] tld
OBF_BRACKET_RX = re.compile(
    r"(?<![\w.%+'\-])(" + _LOCAL + r")\s*" + _AT_BRACKET + r"\s*(" + _LABEL + r"(?:" + _DOT + _LABEL + r")+)", re.I)
# word "at": name at domain dot tld (a dot word is required, so ordinary prose "look at x.com" is not an address)
OBF_WORD_RX = re.compile(
    r"(?<![\w.%+'\-])(" + _LOCAL + r")\s+at\s+(" + _LABEL + r"(?:(?:" + _DOT + r")" + _LABEL + r")*?"
    r"(?:\s*(?:\[dot\]|\(dot\)|\{dot\}|<dot>)\s*|\s+dot\s+)" + _LABEL + r")\b", re.I)
MAILTO_RX = re.compile(r"mailto:", re.I)
ENTITY_RX = re.compile(r"&#0*64;|&#x0*40;|&commat;", re.I)
MARKER_RX = re.compile(r"<!--\s*email-ok\b([^>]*?)-->", re.I)
OTHER_COMMENT_RX = re.compile(r"<!--(?!\s*email-ok).*?-->", re.S | re.I)
URL_RX = re.compile(r"https?://[^\s\[\]|<>\"]+", re.I)


def _marker_reason(m: re.Match) -> str:
    body = m.group(1).strip()
    if body.startswith(":"):
        body = body[1:]
    return body.strip(" \t-:")


def _norm_domain(d: str) -> str:
    d = re.sub(r"\s*(?:\[dot\]|\(dot\)|\{dot\}|<dot>)\s*|\s+dot\s+", ".", d, flags=re.I)
    return d.strip(".").lower()


def email_flags(text: str) -> list[str]:
    """-> list of 'EMAIL ...' messages; [] when the text has no address that must not be published."""
    out: list[str] = []
    text = OTHER_COMMENT_RX.sub(" ", text)
    for line in text.splitlines():
        markers = list(MARKER_RX.finditer(line))
        if markers:
            if all(_marker_reason(m) for m in markers):
                continue
            out.append("EMAIL    email-ok marker without a reason (write <!-- email-ok: reason -->)")
        scan = MARKER_RX.sub(" ", line)
        had_entity = bool(ENTITY_RX.search(scan))
        scan = ENTITY_RX.sub("@", scan)
        scan = URL_RX.sub(" ", scan)
        found: list[tuple[int, str, str]] = []  # (pos, address, form)
        for m in PLAIN_RX.finditer(scan):
            local, dom = m.group(1), m.group(2)
            tld = dom.rsplit(".", 1)[-1].lower()
            if tld in FILE_EXT:
                continue
            found.append((m.start(), f"{local}@{dom}".lower(), "entity" if had_entity else "plain"))
        for rx in (OBF_BRACKET_RX, OBF_WORD_RX):
            for m in rx.finditer(scan):
                dom = _norm_domain(m.group(2))
                if "." not in dom or dom.rsplit(".", 1)[-1] in FILE_EXT:
                    continue
                found.append((m.start(), f"{m.group(1)}@{dom}".lower(), "obfuscated"))
        flagged_here = False
        for _, addr, form in sorted(found):
            if addr in ALLOWED_ADDRESSES:
                continue
            flagged_here = True
            label = {"plain": "personal or possibly-live email address",
                     "entity": "email address written with an HTML entity",
                     "obfuscated": "obfuscated email address"}[form]
            out.append(f"EMAIL    {label} on the page: {addr}")
        if MAILTO_RX.search(scan) and not found:
            out.append("EMAIL    mailto: link whose address could not be read")
    return out


def scan_files(paths) -> list[tuple[str, str]]:
    """-> [(path, flag)] for every .wiki file among paths that has an EMAIL flag."""
    bad = []
    for p in paths:
        p = Path(p)
        if p.suffix != ".wiki" or not p.is_file():
            continue
        try:
            text = p.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for f in email_flags(text):
            bad.append((str(p), f))
    return bad


def scan_tree(root) -> list[tuple[str, str]]:
    """Scan the authoritative public-current payloads (pages/public-current/payloads/*.wiki), which hold the
    exact current revision of every public page. Older compatibility copies and draft folders under pages/
    are not current page text and are not scanned."""
    root = Path(root)
    base = root / "pages" / "public-current" / "payloads"
    if base.is_dir():
        return scan_files(sorted(base.glob("*.wiki")))
    pages = root / "pages"
    return scan_files(sorted(pages.rglob("*.wiki"))) if pages.is_dir() else []


def report(bad, where: str, limit: int = 50) -> bool:
    """Print a summary; -> True when clean."""
    if not bad:
        print(f"Email check ({where}): clean", flush=True)
        return True
    pages = sorted({p for p, _ in bad})
    print(f"Email check ({where}): {len(bad)} flag(s) on {len(pages)} file(s); refusing to continue", flush=True)
    for p, f in bad[:limit]:
        print(f"  {p}: {f}", flush=True)
    return False


if __name__ == "__main__":
    import sys
    args = sys.argv[1:]
    if args[:1] == ["--tree"]:
        bad = scan_tree(args[1])
    else:
        bad = scan_files(args)
    sys.exit(0 if report(bad, "cli") else 1)


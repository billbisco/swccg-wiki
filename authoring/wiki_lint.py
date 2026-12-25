#!/usr/bin/env python3
"""wiki_lint.py — catch the two wikitext mistakes behind swccg-guild/work #1469/#1470 before a bot saves a page,
and check pages after a run (#1484, #1468).

1. Named refs reused for different text: <ref name="st">A</ref> ... <ref name="st">B</ref> renders a Cite error.
2. A template argument set twice in one call: {{Card |hatnote=A |hatnote=B}} keeps only B and lands the page in
   Category:Pages using duplicate arguments in template calls.

Use before saving:   problems = lint(text)   -> [] when the page is fine; refuse to save otherwise.
CLI, local files:    wiki_lint.py page1.wiki page2.wiki ...          (exit 1 if any problem)
CLI, live pages:     wiki_lint.py --live --titles titles.txt         (after a run: parse API + tracking categories)
"""
import json, re, sys, urllib.parse, urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from email_check import email_flags  # noqa: E402  #1659: personal/possibly-live email addresses

REF_DEF = re.compile(r'<ref\s+name\s*=\s*(?:"([^"]+)"|\'([^\']+)\'|([^\s/>]+))\s*>(.*?)</ref\s*>', re.S | re.I)


def _norm(s):
    return re.sub(r"\s+", " ", s).strip()


def dup_refs(text):
    seen = {}
    for m in REF_DEF.finditer(text):
        name = m.group(1) or m.group(2) or m.group(3)
        seen.setdefault(name, set()).add(_norm(m.group(4)))
    return [f'ref name "{n}" is defined {len(v)} times with different text' for n, v in seen.items() if len(v) > 1]


def _templates(text):
    """yield (name, body) for every template call, at any depth; body excludes the outer braces"""
    stack = []
    i = 0
    while i < len(text) - 1:
        two = text[i:i + 2]
        if two == "{{" and text[i:i + 3] != "{{{":
            stack.append(i); i += 2; continue
        if two == "{{" :  # template parameter {{{x}}}: skip it whole
            j = text.find("}}}", i)
            i = j + 3 if j >= 0 else i + 3; continue
        if two == "}}" and stack:
            s = stack.pop(); body = text[s + 2:i]
            yield body.split("|", 1)[0].strip(), body
            i += 2; continue
        i += 1


def _top_args(body):
    """argument names set at the top level of one template body"""
    names, depth, k = [], 0, 0
    parts, start = [], 0
    while k < len(body):
        c2 = body[k:k + 2]
        if c2 in ("{{", "[["): depth += 1; k += 2; continue
        if c2 in ("}}", "]]"): depth -= 1; k += 2; continue
        if depth == 0 and body[k] == "|": parts.append(body[start:k]); start = k + 1
        k += 1
    parts.append(body[start:])
    for p in parts[1:]:
        m = re.match(r"\s*([^=|{}\[\]<>]+?)\s*=", p)
        if m: names.append(m.group(1))
    return names


def dup_args(text):
    out = []
    for name, body in _templates(text):
        args = _top_args(body)
        d = sorted({a for a in args if args.count(a) > 1})
        if d: out.append(f'{{{{{name}}}}} sets {", ".join(d)} more than once')
    return out


def lint(text):
    return dup_refs(text) + dup_args(text) + email_flags(text)


# ---------- after a run: ask the wiki ----------
API = "https://swccg.com/wiki/api.php"
TRACK = ("Category:Pages with reference errors", "Category:Pages using duplicate arguments in template calls",
         "Category:Pages with broken reference names")


def _api(**p):
    p.update(format="json", formatversion="2")
    req = urllib.request.Request(API + "?" + urllib.parse.urlencode(p), headers={"User-Agent": "swccg-wiki-lint (#1484)"})
    return json.load(urllib.request.urlopen(req, timeout=60))


def live(titles):
    """-> {title: [problems]} for pages that parse with a Cite error or sit in a tracking category"""
    bad = {}
    for t in titles:
        d = _api(action="parse", page=t, prop="text|categories")
        if "error" in d: bad[t] = [d["error"].get("info", "parse error")]; continue
        html = d["parse"]["text"]
        cats = {"Category:" + c["category"].replace("_", " ") for c in d["parse"].get("categories", [])}
        p = [c for c in TRACK if c in cats]
        if 'class="error mw-ext-cite-error"' in html or "Cite error" in html: p.append("Cite error in the rendered page")
        if p: bad[t] = sorted(set(p))
    return bad


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["--live"]:
        ts = [l.strip() for l in open(a[a.index("--titles") + 1], encoding="utf-8") if l.strip()] if "--titles" in a else a[1:]
        bad = live(ts)
        for t, p in bad.items(): print(f"{t}: {'; '.join(p)}")
        print(f"checked {len(ts)} pages, {len(bad)} with problems")
        sys.exit(1 if bad else 0)
    rc = 0
    for f in a:
        p = lint(open(f, encoding="utf-8").read())
        for x in p: print(f"{f}: {x}"); rc = 1
    sys.exit(rc)

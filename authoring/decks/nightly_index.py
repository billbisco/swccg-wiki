#!/usr/bin/env python3
"""The index of every wiki decklist, made each night on the server and put where GEMP reads it (swccg-guild/work#1779).

  python3 nightly_index.py --copies WORK/decks.json.gz --dir DIR --hold-local FILE [--install PATH ...] [--gap 1.0]

Runs after gemp_files.py and uses its copies of the deck pages, so the wiki is read once. Then the steps of refresh.sh that
the index needs (src/parse.py, joinfetch.py, build.py; format: SCHEMA.md). Reads the wiki, writes nothing to it.
DIR keeps its own copies: the card articles (only changed ones are read again), DIR/decks.jsonl.gz, DIR/problems.tsv.
--install: where the finished file goes, for example /opt/gemp-swccg/replays/wiki-decks/decks.jsonl.gz. It is checked first
and replaces the old one in one move. GEMP notices a new file by itself (docs/find-a-deck.md in swccg-gemp).

Pages on a hold list (see gemp_files.py) are in no output.
"""
import argparse, datetime, gzip, json, os, re, shutil, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import gemp_files as F

FIELDS = ("side", "type", "title", "versions", "language", "set", "released", "gemp_id", "card_uid")  # of {{Card}}, that src/ and common.py use
NEEDED = {"id": int, "page": str, "players": list, "side": (str, type(None)), "cards": list, "outside": list, "complete": bool, "year": (int, type(None))}


def card_fields(text):
    """The fields of the first {{Card}} on a page, as ../characteristics/dump.py reads them; None when there is none."""
    m0 = re.search(r"\{\{Card\s*\n", text)
    if not m0:
        return None
    d = {}
    for m in re.finditer(r"^\|(\w+)=(.*?)(?=^\|\w+=|^\}\})", text[m0.start():], re.M | re.S):
        if m[1] in FIELDS:
            d.setdefault(m[1], m[2].strip()[:3000])
    return d


def refresh_cards(path):
    """wiki_cards.jsonl: one line per card article. A page without a usable {{Card}} is kept with no_card, so that it isn't read each night."""
    old = {}
    if path.exists():
        for l in open(path, encoding="utf-8"):
            c = json.loads(l)
            old[c["page"]] = c
    seen = {}
    if (path.parent / "no_card.json").exists():
        seen = json.load(open(path.parent / "no_card.json"))
    now, cont = {}, {}
    while True:
        r = F.api(action="query", generator="embeddedin", geititle="Template:Card", geinamespace=0, geilimit=500, prop="info", **cont)
        now.update({p["title"]: p["lastrevid"] for p in r.get("query", {}).get("pages", [])})
        if "continue" not in r:
            break
        cont = r["continue"]
    if len(now) < 0.9 * len(old):
        raise SystemExit("only %d card articles, %d last time: stopped" % (len(now), len(old)))
    todo = sorted(t for t, v in now.items() if (old.get(t) or {}).get("revid", seen.get(t)) != v)
    out = {t: old[t] for t in now if t in old and t not in set(todo)}
    seen = {t: v for t, v in seen.items() if now.get(t) == v}
    for k in range(0, len(todo), 50):
        for p in F.api(action="query", titles="|".join(todo[k:k + 50]), prop="revisions", rvprop="content|ids", rvslots="main")["query"]["pages"]:
            if p.get("revisions"):
                v = p["revisions"][0]
                d = card_fields(v["slots"]["main"]["content"])
                if d is None:
                    seen[p["title"]] = v["revid"]
                else:
                    out[p["title"]] = dict(page=p["title"], revid=v["revid"], **d)
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        f.writelines(json.dumps(out[t], ensure_ascii=False) + "\n" for t in sorted(out))
    os.replace(tmp, path)
    json.dump(seen, open(path.parent / "no_card.json", "w"))
    return len(out), len(todo)


def check(path, before, held):
    """The number of decks; stops when the file is not one GEMP can read or has lost decks."""
    n = with_cards = 0
    ids, names = set(), set()
    for l in gzip.open(path, "rt", encoding="utf-8"):
        d = json.loads(l)
        for k, t in NEEDED.items():
            if k not in d or not isinstance(d[k], t):
                raise SystemExit("not installed: %s of %s is %r" % (k, d.get("page"), d.get(k)))
        for c in d["cards"] + d["outside"]:
            if len(c) != 4 or not isinstance(c[1], int) or not isinstance(c[0], (str, type(None))):
                raise SystemExit("not installed: a line of %s is %r" % (d["page"], c))
            names.add((d["side"], c[0] or "?" + str(c[3])))
        try:
            datetime.date.fromisoformat((d.get("date") or "2000") + "-01-01"[:10 - len(d.get("date") or "2000")])
        except ValueError:
            raise SystemExit("not installed: the date of %s is %r" % (d["page"], d["date"]))
        if d["id"] <= 0 or d["id"] in ids:
            raise SystemExit("not installed: page number %s of %s" % (d["id"], d["page"]))
        if held(str(d["id"]), d["page"]):
            raise SystemExit("not installed: a page on hold is in the index")
        ids.add(d["id"])
        n += 1
        with_cards += bool(d["cards"])
    if len(names) > 60000:  # GEMP numbers them with 16 bits
        raise SystemExit("not installed: %d different cards" % len(names))
    if with_cards < 0.95 * n or n < 0.95 * before or n < 1000:
        raise SystemExit("not installed: %d decks, %d with cards, %d last time" % (n, with_cards, before))
    return n


def prefer_made(path, folder):
    """Takes the name of the uploaded file out of the decks that have a file made each night: GEMP then opens that one."""
    made = {i for f in folder.glob("*.json") for i in json.load(open(f, encoding="utf-8"))}
    new = path.with_name("made.jsonl.gz")
    with gzip.open(path, "rt", encoding="utf-8") as f, gzip.open(new, "wt", encoding="utf-8") as o:
        for l in f:
            d = json.loads(l)
            if d["gemp"] and str(d["id"]) in made:
                d["gemp"] = None
                l = json.dumps(d, ensure_ascii=False, separators=(",", ":")) + "\n"
            o.write(l)
    os.replace(new, path)


def install(path, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    new = target.with_name("new")
    shutil.copyfile(path, new)
    os.chmod(new, 0o644)
    os.replace(new, target)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--copies", required=True, type=Path)
    ap.add_argument("--dir", required=True, type=Path)
    ap.add_argument("--hold-local", required=True, type=Path)
    ap.add_argument("--install", action="append", default=[], type=Path)
    ap.add_argument("--made", type=Path, help="folder of the deck files made each night: a page in its index/ is opened from there, not from its uploaded file")
    ap.add_argument("--gap", type=float, default=1.0)
    a = ap.parse_args()
    F.GAP = a.gap
    held = F.holds(a.hold_local)
    a.dir = a.dir.resolve()
    work, cards = a.dir / "work", a.dir / "cards"
    for d in (work, cards):
        d.mkdir(parents=True, exist_ok=True)
    decks = {i: v for i, v in F.load(a.copies).items() if not held(i, v[0])}
    if len(decks) < 1000:
        raise SystemExit("no copies of the deck pages in %s" % a.copies)
    with gzip.open(a.dir / "raw.jsonl.gz", "wt", encoding="utf-8", compresslevel=1) as f:
        for i, (t, v, x) in sorted(decks.items(), key=lambda z: z[1][0]):
            f.write(json.dumps({"page": t, "revid": v, "text": x}, ensure_ascii=False) + "\n")
    json.dump({v[0]: int(i) for i, v in decks.items()}, open(work / "ids.json", "w"), ensure_ascii=False)
    del decks
    print("card articles %d, read again %d" % refresh_cards(cards / "wiki_cards.jsonl"), flush=True)
    for n in ("redir", "events", "players"):  # read again, as fetch_delta.py does
        (work / (n + ".json")).unlink(missing_ok=True)
    done, before = a.dir / "decks.jsonl.gz", 0
    if done.exists():
        before = sum(1 for _ in gzip.open(done, "rt", encoding="utf-8"))
        os.replace(done, a.dir / "decks.before.jsonl.gz")
    env = dict(os.environ, DECKS_DIR=str(a.dir), CH_DATA=str(cards), PYTHONDONTWRITEBYTECODE="1")
    try:
        for s in ("parse", "joinfetch", "build"):
            with open(work / (s + ".log"), "w") as log:
                if subprocess.run([sys.executable, s + ".py"], cwd=HERE / "src", env=env, stdout=log, stderr=subprocess.STDOUT).returncode:
                    raise SystemExit("%s.py failed: %s" % (s, " / ".join(open(work / (s + ".log")).read().splitlines()[-3:])))
        if a.made:
            prefer_made(done, a.made / "index")
        n = check(done, before, held)
    except SystemExit:
        if before:  # the next run compares with the last good one
            os.replace(a.dir / "decks.before.jsonl.gz", done)
        raise
    for t in a.install:
        install(done, t)
    print("index: %d decks, %d last time, %.1f MB, put in %d places" % (n, before, done.stat().st_size / 1e6, len(a.install)))


if __name__ == "__main__":
    main()

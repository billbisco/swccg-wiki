#!/usr/bin/env python3
"""Keeps the "Decks" section of the card pages up to date (swccg-guild/work#1779). Runs on the server, after nightly_index.py. See CARD-DECKS.md.

  python3 publish_card_decks.py --dir DATA/index --state DATA/card-decks.json --gemp /opt/gemp-swccg [--start | --mode MODE] [--limit 300] [--dry]

What a run does:
  every night      the data pages that name a deck which was renamed, deleted or put on hold
  every 7 days     also the pages with a change that a reader would notice (worth() in src/card_decks.py)
  every 91 days    every page that differs
It stops before it writes anything when more than --limit pages would change, except on the 91-day run. Without the state file it does
nothing: --start makes it, with the first version of all pages. To stop the job, take the state file away.
Reads the wiki through its public API and saves with save_card_decks.php in the wiki's container. Ends with 1 when something went wrong.
"""
import argparse, datetime, gzip, json, os, subprocess, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import gemp_files as F

WEEKLY, ALL, BATCH = 7, 91, 25
USER = "Holocron Claude"
SUMMARY = "Decks section: numbers and decks from the deck pages"


class Stop(Exception):
    pass


def mode_for(state, today):
    """Dates, not weekdays: a night that failed is made up for on the next one."""
    age = lambda k: (today - datetime.date.fromisoformat(state[k])).days
    return "all" if age("all") >= ALL else "weekly" if age("weekly") >= WEEKLY else "nightly"


def choose(plan, mode, limit):
    """(mode, pages to write, warning). plan(mode) -> {number: (text, why)}. Too many pages for a weekly run: only the corrections of the night."""
    todo, warning = plan(mode), None
    if mode == "weekly" and len(todo) > limit:
        warning = "%d data pages would change, more than %d: the weekly update was not made. Look at why, then run it by hand with a higher --limit." % (len(todo), limit)
        mode, todo = "nightly", plan("nightly")
    if mode == "nightly" and len(todo) > limit:
        raise Stop("%d data pages name a deck that is gone, more than %d: nothing was written" % (len(todo), limit))
    return mode, todo, warning


def card_ids():
    ids, cont = {}, {}
    while True:
        r = F.api(action="query", generator="embeddedin", geititle="Template:Card", geinamespace=0, geilimit=500, prop="info", **cont)
        ids.update({p["title"]: p["pageid"] for p in r.get("query", {}).get("pages", [])})
        if "continue" not in r:
            return ids
        cont = r["continue"]


def read_pages(titles):
    """{title: (text, revision, reviewed revision)} of those that exist"""
    out = {}
    for k in range(0, len(titles), 50):
        for p in F.api(action="query", titles="|".join(titles[k:k + 50]), prop="revisions|flagged", rvprop="content|ids", rvslots="main")["query"]["pages"]:
            if p.get("revisions"):
                v = p["revisions"][0]
                out[p["title"]] = (v["slots"]["main"]["content"], v["revid"], (p.get("flagged") or {}).get("stable_revid"))
    return out


def docker(container, args, **k):
    r = subprocess.run(["docker", "exec", "-i", "-u", "www-data", container] + args, capture_output=True, text=True, timeout=900, **k)
    if r.returncode:
        raise Stop("in the container: %s" % (r.stderr or r.stdout).strip()[-400:])
    return r.stdout


def save(container, pages, now, pause=1.0, summary=SUMMARY):
    """Saves {title: text} and reads it back. The API purge is needed: the web server keeps its own memory of a template's newest version,
    which a save from the command line does not reach."""
    script = "/tmp/save_card_decks.php"
    docker(container, ["sh", "-c", "cat > " + script], input=(HERE / "save_card_decks.php").read_text())
    bad, titles = [], list(pages)
    for k in range(0, len(titles), BATCH):
        part = titles[k:k + BATCH]
        rows = "".join(json.dumps({"title": t, "text": pages[t], "base": now[t][1] if t in now else 0}) + "\n" for t in part)
        out = docker(container, ["php", "maintenance/run.php", script, "--user", USER, "--summary", summary], input=rows)
        got = {d["title"]: d["result"] for d in (json.loads(l) for l in out.splitlines() if l.startswith("{"))}
        F.api(action="purge", titles="|".join(part))
        there = read_pages(part)
        for t in part:
            if got.get(t) not in ("saved", "same"):
                bad.append("%s: %s" % (t, got.get(t, "no answer")))
            elif t not in there or there[t][0].strip() != pages[t].strip():
                bad.append("%s: reads differently after saving" % t)
            elif there[t][2] != there[t][1]:
                bad.append("%s: saved, but signed-out readers get an older version" % t)
        if len(bad) > 5:
            break
        time.sleep(pause)
    docker(container, ["rm", "-f", script])
    if bad:
        raise Stop("%d pages: %s" % (len(bad), "; ".join(bad[:6])))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", required=True, type=Path); ap.add_argument("--state", required=True, type=Path); ap.add_argument("--gemp", required=True)
    ap.add_argument("--start", action="store_true"); ap.add_argument("--mode", choices=("nightly", "weekly", "all"))
    ap.add_argument("--limit", type=int, default=300); ap.add_argument("--dry", action="store_true")
    ap.add_argument("--container", default="swccg_wiki"); ap.add_argument("--api", default=F.API)
    a = ap.parse_args()
    F.API = a.api
    if not a.state.exists() and not a.start:
        return print("Decks section: not started (%s is not there)" % a.state)
    state, today = json.loads(a.state.read_text()) if a.state.exists() else {}, datetime.date.today()
    index = a.dir / "decks.jsonl.gz"
    if time.time() - index.stat().st_mtime > 26 * 3600:
        raise Stop("the deck index is more than a day old")
    os.environ.update(DECKS_DIR=str(a.dir.resolve()), CH_DATA=str((a.dir / "cards").resolve()))
    sys.path.insert(0, str(HERE / "src"))
    import card_decks as K, gtitle
    known = {json.loads(l)["page"] for l in gzip.open(index, "rt", encoding="utf-8")}
    titles, ids = gtitle.titles(a.gemp), card_ids()
    if len(titles) < 6000 or len(ids) < 0.95 * state.get("cards", 14000):
        raise Stop("only %d GEMP titles, %d card pages" % (len(titles), len(ids)))
    want, lost = K.wanted(ids, titles)
    names = [K.TEMPLATE + str(k) for k in range(K.PAGES)]
    now = read_pages(names + ["Template:Card decks"])
    texts = {k: now[t][0] for k, t in enumerate(names) if t in now}
    plan = lambda mode: K.plan(want, texts, mode, known)
    if a.start:
        mode, todo, warning = "all", plan("all"), None
    else:
        if len(texts) < K.PAGES:
            raise Stop("only %d of the %d data pages are on the wiki" % (len(texts), K.PAGES))
        mode, todo, warning = choose(plan, a.mode or mode_for(state, today), a.limit)
    pages = {K.TEMPLATE + str(k): t for k, (t, _) in todo.items()}
    if a.start and (now.get("Template:Card decks") or [""])[0].strip() != K.CARD_DECKS.strip():
        pages = {"Template:Card decks": K.CARD_DECKS, **pages}
    print("Decks section, %s run: %d cards with decks (%d without a page number), %d of %d data pages %s" % (
        mode, len(K.block.ROWS), len(lost), len(todo), K.PAGES, "would change" if a.dry else "to write"), flush=True)
    if not a.dry:
        if pages:
            save(a.container, pages, now)
        state["cards"] = len(ids)
        for k in {"all": ("all", "weekly"), "weekly": ("weekly",)}.get(mode, ()):
            state[k] = today.isoformat()
        tmp = a.state.with_suffix(".tmp"); tmp.write_text(json.dumps(state)); os.replace(tmp, a.state)
    if warning:
        raise Stop(warning)


if __name__ == "__main__":
    try:
        main()
    except (Stop, subprocess.SubprocessError, OSError) as e:
        sys.exit("Decks section: %s" % e)

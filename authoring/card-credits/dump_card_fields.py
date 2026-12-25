#!/usr/bin/env python3
"""Dump the {{Card}} credit fields of every wiki card article to cards.jsonl (input of gen_card_credits.py).

    WIKI_BOT_USER=... WIKI_BOT_PASS=... python3 dump_card_fields.py cards.jsonl
Read-only. Signs in with authoring/swccg_signin.py, so it uses the bot's API limits.
"""
import json, os, re, sys, time, urllib.parse
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
API = "https://swccg.com/wiki/api.php"
KEEP = {"title", "set", "image", "side", "released", "concept_credit", "art_credit", "dedication"}
FIELD = re.compile(r"^\s*\|\s*([a-z_0-9]+)\s*=[ \t]*(.*)$", re.M)

def fields(text):
    f = {}
    for k, v in FIELD.findall(text):
        if k in KEEP: f.setdefault(k, v.strip())
    return f

def main(path):
    import swccg_signin
    op, cont, cards = swccg_signin.sign_in(), {}, {}
    while True:
        q = {"action": "query", "format": "json", "formatversion": 2, "generator": "embeddedin", "geititle": "Template:Card",
             "geinamespace": 0, "geilimit": 200, "prop": "revisions", "rvprop": "content", "rvslots": "main", **cont}
        d = json.load(op.open(API + "?" + urllib.parse.urlencode(q), timeout=120))
        for p in d["query"]["pages"]:
            if p.get("revisions"): cards[p["title"]] = fields(p["revisions"][0]["slots"]["main"]["content"])
        cont = d.get("continue")
        if not cont: break
        time.sleep(1)
    with open(path, "w", encoding="utf-8") as o:
        for t in sorted(cards): o.write(json.dumps({"t": t, "f": cards[t]}, ensure_ascii=False) + "\n")
    print(len(cards), "card articles")

if __name__ == "__main__": main(sys.argv[1])

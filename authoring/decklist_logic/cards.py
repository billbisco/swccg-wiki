"""Card data for the logic checker: infobox fields of the card pages a decklist links (read from the wiki)."""
import json, re, sys, time, urllib.parse, urllib.request

API = "https://swccg.com/wiki/api.php"
FIELDS = ["title", "display_title", "side", "type", "subtype", "set", "era", "publisher", "uniqueness", "icons",
          "game_text", "lore", "released", "underlying_card", "persona", "personas", "card_uid", "versions",
          "power", "ability", "deploy", "forfeit", "destiny", "armor", "maneuver", "hyperspeed", "landspeed",
          "characteristics", "version_label", "pc_alias", "gemp_id"]


def _q(params):
    params = dict(params, format="json", formatversion=2)
    for i in range(6):
        try:
            req = urllib.request.Request(API, data=urllib.parse.urlencode(params).encode(),
                                         headers={"User-Agent": "swccg-wiki-decklist-logic/1.0"})
            return json.load(urllib.request.urlopen(req, timeout=120))
        except Exception as e:  # noqa: BLE001
            print("retry", e, file=sys.stderr)
            time.sleep(4 * (i + 1))
    raise SystemExit("wiki API failed")


def infobox(text: str) -> dict:
    m = re.search(r"\{\{Card\s*\n(.*?)\n\}\}", text, re.S)
    if not m:
        return {}
    body = m.group(1)
    out = {}
    for f in re.finditer(r"^\|(\w+)=(.*?)(?=^\|\w+=|\Z)", body, re.M | re.S):
        if f.group(1) in FIELDS:
            v = re.sub(r"<ref[^>]*?/>|<ref[^>]*>.*?</ref>", "", f.group(2), flags=re.S).strip()
            out[f.group(1)] = v[:1500]
    return out


def fetch(titles, gap=0.4):
    """{requested title: {'page': resolved title, **infobox}} (None when missing)."""
    out = {}
    titles = list(titles)
    for i in range(0, len(titles), 50):
        chunk = titles[i:i + 50]
        r = _q(dict(action="query", prop="revisions", rvprop="content", rvslots="main", redirects=1,
                    titles="|".join(chunk)))["query"]
        alias = {}
        for k in ("normalized", "redirects"):
            for x in r.get(k, []):
                alias[x["from"]] = x["to"]
        pages = {p["title"]: p for p in r.get("pages", [])}
        for t in chunk:
            u = t
            for _ in range(3):
                u = alias.get(u, u)
            p = pages.get(u)
            if not p or "revisions" not in p:
                out[t] = None
                continue
            d = infobox(p["revisions"][0]["slots"]["main"]["content"])
            d["page"] = u
            out[t] = d
        time.sleep(gap)
    return out


if __name__ == "__main__":
    src, dst = sys.argv[1], sys.argv[2]
    data = fetch(json.load(open(src)))
    json.dump(data, open(dst, "w"))
    print(len(data), sum(1 for v in data.values() if v), file=sys.stderr)

#!/usr/bin/env python3
"""Card-type index for decklist tools (swccg-guild/work#1487).

Builds `decklist-card-index.json`: every wiki card article (title -> type) from the card-type categories,
its side from Category:Light / Category:Dark (work#1501: a deck links only its own side's pages),
plus printed title and image for each Defensive Shield page (used to relink shield lines that point
at a same-name non-shield page).  Redirect targets found later are cached in the same file.

  python decklist_card_index.py build            # read-only API calls, about 50 requests
  python decklist_card_index.py resolve TITLE..  # add redirects / unknown titles to the cache

The migration tool and the lint read the file offline; `CardIndex.resolve_online()` fills gaps.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
INDEX_PATH = HERE / "decklist-card-index.json"
SIDES = ("Light", "Dark")
TYPES = [
    "Defensive Shield", "Jedi Test", "Character", "Effect", "Interrupt", "Location", "Starship", "Vehicle",
    "Weapon", "Device", "Objective", "Mission", "Creature", "Epic Event", "Admiral's Order", "Podracer", "Game Aid",
]


def _api(params: dict) -> dict:
    sys.path.insert(0, str(HERE))
    import wiki_api_fetch as waf

    waf.API = "https://swccg.com/wiki/api.php"
    waf.MIN_INTERVAL = max(waf.MIN_INTERVAL, 1.0)
    params = dict(params, format="json", formatversion="2")
    return waf.api_get(params)


def _members(cat: str) -> list[str]:
    out, cont = [], {}
    while True:
        r = _api({"action": "query", "list": "categorymembers", "cmtitle": f"Category:{cat}",
                  "cmlimit": "500", "cmnamespace": "0", **cont})
        out += [m["title"] for m in r["query"]["categorymembers"]]
        if "continue" not in r:
            return out
        cont = {k: v for k, v in r["continue"].items()}


def _field(text: str, name: str) -> str:
    m = re.search(rf"^\|\s*{name}\s*=(.*)$", text, re.M)
    return m.group(1).strip() if m else ""


def build() -> dict:
    cards: dict[str, dict] = {}
    for t in TYPES:
        for title in _members(t):
            cards.setdefault(title, {"type": t})
    for side in SIDES:
        for title in _members(side):
            if title in cards:
                cards[title]["side"] = side
    shields = sorted(k for k, v in cards.items() if v["type"] == "Defensive Shield")
    for i in range(0, len(shields), 50):
        r = _api({"action": "query", "prop": "revisions", "rvprop": "content", "rvslots": "main",
                  "titles": "|".join(shields[i:i + 50])})
        for p in r["query"]["pages"]:
            if "revisions" not in p:
                continue
            txt = p["revisions"][0]["slots"]["main"]["content"]
            cards[p["title"]].update({
                "side": _field(txt, "side"), "printed": _field(txt, "title"),
                "image": _field(txt, "image"), "set": _field(txt, "set"),
            })
    return {"cards": dict(sorted(cards.items())), "redirects": {}}


class CardIndex:
    """title -> {type, side?, printed?, image?, set?}; redirects title -> target."""

    def __init__(self, data: dict | None = None, path: Path | None = None):
        self.path = path
        data = data or {"cards": {}, "redirects": {}}
        self.cards: dict[str, dict] = data.get("cards", {})
        self.redirects: dict[str, str | None] = data.get("redirects", {})
        self.dirty = False

    @classmethod
    def load(cls, path: Path = INDEX_PATH) -> "CardIndex":
        p = Path(path)
        return cls(json.loads(p.read_text(encoding="utf-8")) if p.exists() else None, p)

    def save(self) -> None:
        if self.path and self.dirty:
            blob = {"cards": dict(sorted(self.cards.items())), "redirects": dict(sorted(self.redirects.items()))}
            self.path.write_text(json.dumps(blob, ensure_ascii=False, indent=0) + "\n", encoding="utf-8")
            self.dirty = False

    def target(self, title: str) -> str:
        t = title.split("#", 1)[0].strip().replace("_", " ")
        if t and t[0].islower():
            t = t[0].upper() + t[1:]
        seen = 0
        while t in self.redirects and self.redirects[t] and seen < 5:
            t = self.redirects[t]
            seen += 1
        return t

    def info(self, title: str) -> dict | None:
        return self.cards.get(self.target(title))

    def type_of(self, title: str) -> str | None:
        i = self.info(title)
        return i["type"] if i else None

    def side_of(self, title: str) -> str | None:
        """'Light' / 'Dark' for a card page (after redirects), else None."""
        i = self.info(title)
        return (i or {}).get("side") or None

    def is_shield(self, title: str) -> bool:
        return self.type_of(title) == "Defensive Shield"

    def known(self, title: str) -> bool:
        t = title.split("#", 1)[0].strip().replace("_", " ")
        return t in self.cards or t in self.redirects

    def resolve_online(self, titles) -> None:
        """Follow redirects for titles not in the index (read-only API, 50 per request)."""
        todo = sorted({t.split("#", 1)[0].strip().replace("_", " ") for t in titles} - set(self.cards) - set(self.redirects))
        todo = [t for t in todo if t]
        for i in range(0, len(todo), 50):
            batch = todo[i:i + 50]
            r = _api({"action": "query", "titles": "|".join(batch), "redirects": "1", "prop": "categories",
                      "cllimit": "max"})
            q = r.get("query", {})
            norm = {n["from"]: n["to"] for n in q.get("normalized", [])}
            red = {n["from"]: n["to"] for n in q.get("redirects", [])}
            pages = {p["title"]: p for p in q.get("pages", [])}
            for t in batch:
                n = norm.get(t, t)
                tgt = red.get(n, n)
                if tgt != t:
                    self.redirects[t] = tgt
                p = pages.get(tgt)
                if p and "missing" not in p and tgt not in self.cards:
                    cats = [c["title"].split(":", 1)[1] for c in p.get("categories", [])]
                    ty = next((c for c in TYPES if c in cats), None)
                    if ty:
                        self.cards[tgt] = {"type": ty}
                        side = next((c for c in SIDES if c in cats), None)
                        if side:
                            self.cards[tgt]["side"] = side
                if tgt == t and (not p or "missing" in p):
                    self.redirects[t] = None
            self.dirty = True


def main(argv: list[str]) -> int:
    if argv[:1] == ["build"]:
        data = build()
        INDEX_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=0) + "\n", encoding="utf-8")
        print(len(data["cards"]), "cards", sum(v["type"] == "Defensive Shield" for v in data["cards"].values()), "shields")
        return 0
    if argv[:1] == ["resolve"]:
        idx = CardIndex.load()
        idx.resolve_online(argv[1:])
        idx.save()
        for t in argv[1:]:
            print(t, "->", idx.target(t), idx.info(t))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

"""python3 test_publish_card_decks.py : when publish_card_decks.py writes and when it stops. No wiki, no server."""
import datetime, json, os, re, sys, types
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE / "src")]
b = types.ModuleType("block"); c = types.ModuleType("cards"); c.CARD = {}; c.PG = {}; c.FM = {}; b.ROWS = {}
sys.modules["block"] = b; sys.modules["cards"] = c
import card_decks as K, publish_card_decks as P

# dates
day = datetime.date(2027, 4, 1); ago = lambda n: (day - datetime.timedelta(n)).isoformat()
assert P.mode_for({"weekly": ago(6), "all": ago(90)}, day) == "nightly"
assert P.mode_for({"weekly": ago(7), "all": ago(90)}, day) == "weekly"
assert P.mode_for({"weekly": ago(1), "all": ago(91)}, day) == "all"

# which pages: 5 names a deck that is gone, 6 has a noticeable change, 7 one that waits, 8 is the same
row = lambda n, deck: "{{Card decks|n=%d|from=1998|to=2026|1=[[%s|Y]], [[P]]|title=T|side=LIGHT}}" % (n, deck)
now = {k: K.page_text({}) for k in range(K.PAGES)}; want = {}
for k, old, new in ((5, row(100, "Old name"), row(100, "New name")), (6, row(100, "A"), row(150, "A")), (7, row(100, "A"), row(101, "A")), (8, row(9, "A"), row(9, "A"))):
    now[k], want[k] = K.page_text({k: old}), {k: new}
known = {"New name", "A"}; plan = lambda mode: K.plan(want, now, mode, known)
assert set(plan("nightly")) == {5} and set(plan("weekly")) == {5, 6} and set(plan("all")) == {5, 6, 7}
assert plan("nightly")[5][1] == {5: "deck gone"} and "New name" in plan("nightly")[5][0]
assert K.gone(row(3, "A"), known) is None and K.gone("{{Card decks|n=0|all=9}}", known) is None

# the limit
many = lambda weekly, nightly: lambda mode: dict.fromkeys(range({"weekly": weekly, "nightly": nightly, "all": 512}[mode]))
assert P.choose(many(300, 9), "weekly", 300)[0] == "weekly" and P.choose(many(300, 9), "weekly", 300)[2] is None
mode, todo, warning = P.choose(many(301, 9), "weekly", 300)
assert mode == "nightly" and len(todo) == 9 and "301" in warning
assert len(P.choose(many(1, 1), "all", 300)[1]) == 512
try:
    P.choose(many(500, 301), "nightly", 300); raise AssertionError("did not stop")
except P.Stop:
    pass

# saving: read back, purge, and a page that changed meanwhile
wiki, calls = {"T1": ["a", 1, 1], "T2": ["b", 2, 2], "T3": ["c", 3, 3]}, []
def docker(container, args, input=None):
    if "--user" not in args:
        return ""
    out = []
    for r in map(json.loads, input.splitlines()):
        v = wiki[r["title"]]
        if v[1] != r["base"]:
            out.append({"title": r["title"], "result": "changed meanwhile"}); continue
        v[0], v[1] = r["text"], v[1] + 10
        v[2] = v[1] if r["title"] != "T3" else v[2]
        out.append({"title": r["title"], "result": "saved"})
    return "noise\n" + "\n".join(map(json.dumps, out))
P.docker = docker; P.F.api = lambda **k: calls.append(k); P.read_pages = lambda titles: {t: tuple(wiki[t]) for t in titles}
P.save("x", {"T1": "new"}, {"T1": ("a", 1, 1)}, 0)
assert wiki["T1"] == ["new", 11, 11] and calls[-1]["action"] == "purge"
try:
    P.save("x", {"T2": "new", "T3": "new"}, {"T2": ("b", 1, 1), "T3": ("c", 3, 3)}, 0); raise AssertionError("did not report")
except P.Stop as e:
    assert "T2: changed meanwhile" in str(e) and "T3: saved, but signed-out" in str(e) and wiki["T2"][0] == "b"
print("ok")

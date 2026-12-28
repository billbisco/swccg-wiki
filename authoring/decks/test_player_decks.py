"""python3 test_player_decks.py : where a missing deck goes on a player's page, and what is left alone. No wiki."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import player_decks as D

def deck(page, event, stage, side, date="2010-01-09"):
    return {"page": page, "event": {"page": event}, "stage": stage, "side": side, "date": date, "strategy": "S", "players": [{"page": "A"}]}

HEAD = 'Text.\n\n{| class="wikitable"\n|-\n' + D.HEAD + "\n|-\n"
TAIL = "|}\n\n== See also ==\n"
row = lambda date, event, form, end, dark, light: "| %s || [[%s]] || [[%s]] || %s || %s || %s\n" % (date, event, form, end, dark, light)
def page(*rows): return HEAD + "|-\n".join(rows) + TAIL

ALL = [deck("E1 Day %d %s %s x" % (n, p, s), "E1", "Day %d" % n, {"DS": "Dark", "LS": "Light"}[s]) for n in (1, 2) for p in "AB" for s in ("DS", "LS")]
ALL += [deck("2012 E2 A DS x", "E2", None, "Dark", "2012-03-01"), deck("2012 E2 Top 8 A DS x", "E2", None, "Dark", "2012-03-01"), deck("2012 E2 B DS x", "E2", None, "Dark", "2012-03-01")]
b = page(row("March 2012", "E2", "Open", "", "[[2012 E2 B DS x|x]]", "—"),
         "| 9–10 January 2010 || [[E1]] (Day 2) || [[Old]] ||  || [[E1 Day 2 B DS x|x]] || [[E1 Day 2 B LS x|x]]\n",
         "| 9–10 January 2010 || [[E1]] (Day 1)<ref name=\"a\">x || y</ref> || [[Old]] ||  || [[E1 Day 1 B DS x|x]] || [[E1 Day 1 B LS x|x]]\n")
older, newer = row("2009", "E0", "Old", "1st", "", ""), row("5 May 2014", "E9", "Open", "2", "—", "—")
where = D.places(ALL)
def run(text, names):
    use = D.usual({"A": text, "B": b}, ALL)
    return D.add(text, [d for d in ALL if d["page"] in names], use, where, {"E1 Day 1 A DS x": "Hoth"})

# a round that is missing goes below the later one, with the words of the other pages; everything else stays
day2 = "| 9–10 January 2010 || [[E1]] (Day 2) || [[Old]] || 3rd || [[E1 Day 2 A DS x|x]] || [[E1 Day 2 A LS x|x]]\n"
new, left = run(page(newer, day2, older), {"E1 Day 1 A DS x", "E1 Day 1 A LS x"})
day1 = "| 9–10 January 2010 || [[E1]] (Day 1) || [[Old]] ||  || [[E1 Day 1 A DS x|Hoth]] || [[E1 Day 1 A LS x|S]]\n"
assert not left and new == page(newer, day2, day1, older), new

# an event that is missing goes in by date
new, left = run(page(newer, older), {"E1 Day 1 A DS x"})
assert not left and new == page(newer, day1.replace("[[E1 Day 1 A LS x|S]]", "—"), older), new

# one side is there: the other cell is filled; a second deck of the side goes below the first
half = day1.replace("[[E1 Day 1 A LS x|S]]", "—")
assert run(page(half, older), {"E1 Day 1 A LS x"})[0] == page(day1, older)

# a row without a round, with the decks of the Top 8, says so when the other round comes in
top = row("March 2012", "E2", "Open", "#2", "[[2012 E2 Top 8 A DS x|x]]", "—")
new, left = run(page(top, older), {"2012 E2 A DS x"})
assert not left and new == page(top.replace("[[E2]]", "[[E2]] (Top 8)"), row("March 2012", "E2", "Open", "", "[[2012 E2 A DS x|S]]", "—"), older), new

# left alone: a deck in the wrong column, a row with too many cells, a page without the usual table
for bad in (day2.replace("|| [[E1 Day 2 A DS x|x]] || [[E1 Day 2 A LS x|x]]", "|| lost || [[E1 Day 2 A DS x|x]]"), day2.replace("3rd", "3rd || 4")):
    new, left = run(page(bad, older), {"E1 Day 1 A DS x"})
    assert new == page(bad, older) and len(left) == 1
try:
    run("no table", {"E1 Day 1 A DS x"}); raise AssertionError("did not stop")
except ValueError:
    pass

# what is missing: not the held players, and a link counts whatever the case of its first letter
pages = {"A": "[[e1 Day 1 A DS x|x]]", "B": ""}
assert len(D.absent({"A": ""}, ALL, {})["A"]) == len(ALL)
assert len(D.absent(pages, ALL, {}, lambda t: t == "B")["A"]) == len(ALL) - 1 and not D.absent(pages, ALL, {}, lambda t: True)
print("ok")

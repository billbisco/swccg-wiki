"""python3 test_player_finishes.py : which places are taken from an event page, and which cells are filled. No wiki."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import player_decks as D, player_finishes as F

assert [F.place(c) for c in ("3", "2nd<ref>x</ref>", "5–8", "'''1st'''")] == ["3", "2nd", "5–8", "1st"]
assert not any(F.place(c) for c in ("4–2", "", "—", "Undefeated", "Top 8"))

deck = lambda page, stage, side: {"page": page, "event": {"page": "E"}, "stage": stage, "side": side}
where = D.places([deck("A1", "Day 1", "Dark"), deck("A2", "Top 8", "Dark"), deck("B1", "Day 1", "Dark")])
table = lambda head, *rows: "{| class=\"wikitable\"\n! " + head + "\n" + "".join("|-\n| " + r + "\n" for r in rows) + "|}\n"
top = "== Top 8 ==\n" + table("Finish !! Player !! Dark !! Light", "2 || [[A]] || [[A2|x]] || —")
day = "== Day 1 ==\n%s\n" + table("Day 1 !! Player !! Dark !! Light", "7 || [[A]] || [[A1|x]] || —", "9 || [[B]] || [[B1|x]] || —")
given = lambda words: F.stated({"E": top + day % words}, where)

# a "Day 1" column counts only when the page says that it gives the standings
assert set(given("The published lists.")) == {"A2"}
assert set(given("The Top 8 come first; these are not the Day 1 standings.")) == {"A2"}
assert given("The Day 1 column gives each player's place in the Day 1 standings.")["B1"][1] == "9"

page = lambda a, b: "x\n{|\n|-\n" + D.HEAD + "\n|-\n| May || [[E]] (Top 8) || O || %s || [[A2|x]] || —\n|-\n| May || [[E]] (Day 1) || O || %s || [[A1|x]] || —\n|}\ny" % (a, b)
stand = given("Day 1 standings in the order published.")
assert F.fill(page("", ""), stand, where) == (page("2", "7"), [])
assert F.fill(page("#3", "7th"), stand, where) == (page("#3", "7th"), [("E", "Top 8", "#3", "2")])

# one place for all rounds of a row: only the last round gets it
both = F.stated({"E": table("Finish !! Player !! Day 1 !! Day 2", "4 || [[A]] || [[A1|x]] || [[A2|x]]")}, where)
assert F.fill(page("", ""), both, where)[0] == page("4", "")

# one deck linked at two events: the place belongs to the event of the deck, so the row of the other event is neither filled nor named
twice = lambda a: "x\n{|\n|-\n" + D.HEAD + "\n|-\n| June || [[Z]] || O || %s || [[A1|x]] || —\n|-\n| May || [[E]] (Day 1) || O || || [[A1|x]] || —\n|}\ny" % a
for a in ("", "1"):
    text, differ = F.fill(twice(a), stand, where)
    assert differ == [] and "[[Z]] || O || %s ||" % a in text and "[[E]] (Day 1) || O || 7 ||" in text

# one sheet for two players: it gives nobody a place, the player's own deck does
shared = F.stated({"E": "== Day 1 ==\n" + table("Place !! Player !! Dark !! Light", "4 || [[A]] || [[A1|x]] || [[A2|x]]", "— || [[B]] || [[B1|x]] || [[A2|x]]")}, where)
assert set(shared) == {"A1"}
print("ok")

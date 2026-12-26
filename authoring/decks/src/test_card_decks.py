"""python3 test_card_decks.py : the parts of card_decks.py that need no index"""
import re, sys, types
b = types.ModuleType("block"); c = types.ModuleType("cards"); c.CARD = {}; c.PG = {}; c.FM = {}
sys.modules["block"] = b; sys.modules["cards"] = c
import card_decks as K, gtitle
A = "{{Card decks|n=100|from=1998|to=2026|all=110|1=[[X LS|Y]], [[P]], 1st at [[E]]|2=[[Z|Q]], [[R]]|title=T|side=LIGHT}}"
assert K.worth(A, A) is None and K.worth(None, A) == "new" and K.worth(A, None) == "gone"
assert K.worth(A, A.replace("n=100", "n=110")) is None and K.worth(A, A.replace("n=100", "n=111")) == "count"
assert K.worth(A, A.replace("[[X LS|Y]]", "[[X2 LS|Y]]")) == "decks"          # a renamed deck
assert K.worth(A, A.replace("to=2026", "to=2027")) == "years or link"
S = "{{Card decks|n=3|from=2003|1=[[X]]}}"; assert K.worth(S, S.replace("n=3", "n=4")) == "count"
assert K.read(K.page_text({5: A, 517: S})) == {5: A, 517: S}
T = {(gtitle.norm(t), s): t for t, s in (("Hidden Base", "Light"), ("Padme Naberrie", "Light"), ("R4-E1 (Arfour-Eeone)", "Light"), ("Hoth: Ice Plains (5th Marker)", "Dark"))}
g = gtitle.gemp_title
assert g("Hidden Base / Systems Will Slip Through Your Fingers (PC 2024 D-E1 card)", "Light", T) == "Hidden Base"
assert g("Padmé Naberrie (V)", "Light", T) == "Padme Naberrie" and g("R4-E1 (Arfour-Eeone) (Decipher Errata 1998)", "Light", T) == "R4-E1 (Arfour-Eeone)"
assert g("Hoth: Ice Plains (5th Marker) (V) (Virtual Block 6)", "Dark", T) == "Hoth: Ice Plains (5th Marker)" and g("No Such Card", "Dark", T) is None
T = {("hansolo", "Light"): "Han... Solo", ("=Han... Solo", "Light"): "Han... Solo", ("=Han Solo", "Light"): "Han Solo"}
assert g("Han Solo (V)", "Light", T) == "Han Solo" and g("Han... Solo", "Light", T) == "Han... Solo"
T = {("alter", "Dark"): "Alter", ("page", "Alter (Dark) (Coruscant)"): "Alter (Coruscant)"}                   # two cards with one title: the finder's name
assert g("Alter (Dark) (Coruscant)", "Dark", T) == "Alter (Coruscant)" and g("Alter (V)", "Dark", T) == "Alter"
import same_title as M
assert [M.gemp_id(x) for x in ("1_71o", "1_71*", "213_49o1", "203_31^", None, "x")] == ["1_71", "1_71", "213_49", "203_31", None, None]
c.CARD.update({"A": {"set": "Premiere Unlimited", "released": "1996"}, "B": {"set": "Premiere Limited", "released": "December 1995"}, "C": {"set": "First Anthology", "released": "May 1994"}, "D": {"set": "Virtual Set 16: Revenge Of The Sith", "released": "2007"}})
assert M.label(["A", "B", "C"]) == "Premiere" and M.label(["D"]) == "Virtual Set 16"
assert not re.search(r"\| *[^|{}]* \}\}", K.CARD_DECKS)                              # a parser function cuts a blank at the end of its text
print("ok")

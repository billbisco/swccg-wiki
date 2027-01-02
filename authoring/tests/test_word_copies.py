"""tools/word_copies.py: which copies of a card's words differ from the card page. Fixtures only; reads no wiki."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "tools"))
import word_copies as w

SET = """{| class="wikitable"
! Image !! Card !! Type !! Game text
|-
| [[File:A.png|200px|link=Alpha]] || [[Alpha]] || Effect || Add 1 to your 'total.' Immune to attrition &lt; 3.
|-
| [[File:B.png|200px|link=Beta]] || [[Beta (Revised)|Beta]] || Effect || Draw 2 cards, then stop.
|-
| [[File:C.png]] || [[Gamma]] || Location || '''Light Side:'''<br />'''Dark Side:''' Force drain +1 here.
|-
| [[File:D.png]] || [[One / Two]] || Objective || Deploy a site. While this side up, draw.
|-
| [[File:E.png]] || [[One / Two]] || Objective || {While} this side up, lose 1 Force.
|-
| [[File:F.png]] || [[Delta]] || Effect ||
|-
| [[File:G.png]] || [[Nobody]] || Effect || Words.
|}"""


def card(text, lore=""): return "{{Card\n|title=X\n|lore=%s\n|game_text=%s\n|versions=v\n}}" % (lore, text)


PAGES = {
    "Alpha": card("Add 1 to your ‘total.’ [[Immunity{{!}}Immune]] to attrition < 3.<ref>source</ref>"),
    "Beta (Revised)": card("Draw 3 cards, then stop."),
    "Gamma": card("'''Dark Side:''' Force drain +1 here."),
    "One / Two": card("'''0 side — One'''\n\n''Deploy a site.'' '''While''' this side up, draw.\n\n'''7 side — Two'''\n\n'''While''' this side up, lose 1 Force."),
    "Delta": card("Something."),
    "Omega": card("Use 1 Force.", "First words of a long lore."), "Omega (E)": card("Use 2 Force.", "First words of a long lore."),
    "Omega (E1)": card("Use 2 Force.", "First words of a long lore."),
}


def found(copies): return {(d.card, d.field): d.kind for d in w.compare("P", copies, PAGES) if d}


def test_set_page():
    assert found(w.set_rows(SET)) == {("Beta (Revised)", "game_text"): "WORDS", ("One / Two", "game_text"): "MARKS",
                                      ("Delta", "game_text"): "EMPTY", ("Nobody", "game_text"): "NOPAGE"}


def test_errata_table_dash_means_as_before():
    head = " !! ".join("{{Errata col|page=%s|label=x|ref=<ref>a || b</ref>}}" % p for p in ("Omega", "Omega (E)", "Omega (E1)"))
    t = "{| class=\"wikitable\"\n! !! %s\n|-\n! Game text\n| Use 1 Force. || Use {{Errata hl|1=2}} Force. || %s\n|-\n! Lore\n| First words… || — || First sword…\n|}"
    assert found(w.errata_columns(t % (head, "—"))) == {("Omega (E1)", "lore"): "WORDS"}
    assert found(w.errata_columns(t % (head, "Use 1 Force.")))[("Omega (E1)", "game_text")] == "WORDS"


def test_highlight_next_to_italics():
    assert w.plain("''Reveal one alien ''{{Errata hl|1=''from your deck.''}}'' Then stop.''") == "Reveal one alien from your deck. Then stop."


def test_order_of_the_two_sides():
    a, b = "'''Light Side:''' Draw.<br />'''Dark Side:''' Lose 1.", "'''Dark Side:''' Lose 1.\n\n'''Light Side:''' Draw."
    assert w.kind(a, b) is None and w.kind(a, b.replace("1", "2")) == "WORDS"
    assert w.kind("Dark Side: -", "") is None


def test_braces_in_a_highlight():
    assert w.plain("Gains {{Errata hl|1={leader}}} skill.") == "Gains {leader} skill."


def test_changes():
    assert w.changes("Draw 2 cards.", "Draw 3 cards, now.") == "2 cards. => 3 cards, now."


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"): f(); print("ok", n)

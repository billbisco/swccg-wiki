"""Tests for the transcribed-decklist logic checker (swccg-guild/work#1545). Run: python3 -m pytest -q"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check  # noqa: E402
import parse  # noqa: E402
import rules  # noqa: E402

PAGE = """'''X''' was played at [[2014 World Championship]].

== Deck info ==
* '''Format:''' [[Premiere - Virtual Block 9.1]]

== Decklist ==
{| class="wikitable" style="width:100%;"
|-
| style="width:50%; vertical-align:top;" |
'''Objective'''
* {{CardLink|Set Your Course For Alderaan / The Ultimate Power In The Universe|a.gif}}

'''Effect'''
* 2x {{CardLink|Open Fire!|b.gif}}

'''Location'''
* 2x {{CardLink|Corulag (Dark)|c.gif|label=Corulag}}

'''Character'''
* {{CardLink|Emperor Palpatine|d.gif}}
* [[Luke Skywalker With Lightsaber]]
|}

=== Outside the deck (not part of the 60) ===
'''Under the Starting Effect''' (2)
* {{CardLink|Battle Order (Defensive Shield)|e.gif|label=Battle Order}}
* {{CardLink|Battle Order (Defensive Shield)|e.gif|label=Battle Order}}

== Scan ==
[[File:2014 Worlds p20.png|800px]] <ref>Page 20 of [[:File:2014 Worlds.pdf]].</ref>

[[Category:Dark Side decks]]
[[Category:2014]]
"""

CARDS = {
    "Set Your Course For Alderaan / The Ultimate Power In The Universe": {
        "page": "Set Your Course For Alderaan / The Ultimate Power In The Universe", "title": "Set Your Course For Alderaan",
        "side": "Dark", "type": "Objective", "set": "A New Hope", "released": "1997"},
    "Open Fire!": {"page": "Open Fire!", "title": "Open Fire!", "side": "Dark", "type": "Effect", "set": "Theed Palace",
                   "uniqueness": "Unique", "released": "12 December 2001",
                   "game_text": "Deploy on your AAT. Once during your control phase may use 3 Force to fire your AAT "
                                "Laser Cannon on this AAT for free."},
    "Corulag (Dark)": {"page": "Corulag (Dark)", "title": "Corulag", "side": "Dark", "type": "Location",
                       "uniqueness": "Unique", "set": "Special Edition", "released": "1999"},
    "Emperor Palpatine": {"page": "Emperor Palpatine", "title": "Emperor Palpatine", "side": "Dark",
                          "type": "Character", "subtype": "Imperial", "set": "Death Star II", "released": "2000"},
    "Battle Order (Defensive Shield)": {"page": "Battle Order (Defensive Shield)", "title": "Battle Order",
                                        "side": "Dark", "type": "Defensive Shield", "set": "Reflections III",
                                        "released": "2001"},
}
UNIVERSE = [dict(v, versions=k) for k, v in CARDS.items()] + [
    {"page": "Luke With Lightsaber", "title": "Luke With Lightsaber", "side": "Light", "type": "Character",
     "set": "Reflections II", "released": "2000"},
    {"page": "AAT 1", "title": "AAT 1", "side": "Dark", "type": "Vehicle", "subtype": "Combat: AAT",
     "set": "Theed Palace", "released": "2001"},
]


def _flags(text=PAGE, cards=CARDS):
    d = parse.parse("2014 Worlds Day 2 Test DS You Can Run", text)
    u = check.Universe(UNIVERSE)
    freq = check.frequencies([d], cards)
    return check.check_deck(d, cards, u, {"2014 World Championship": {"date": "2014-08-21"}}, freq), d


def test_parse_lines_and_parts():
    d = parse.parse("2014 Worlds Day 2 Test DS You Can Run", PAGE)
    assert d.side == "Dark" and d.fmt == "Premiere - Virtual Block 9.1" and d.event == "2014 World Championship"
    deck = d.deck_lines()
    assert [l.qty for l in deck] == [1, 2, 2, 1, 1]
    assert deck[1].dest == "Open Fire!" and deck[2].shown == "Corulag"
    assert [l.part for l in d.lines].count("outside") == 2
    assert parse.is_transcribed(PAGE) and not parse.is_transcribed(PAGE.split("== Scan ==")[0])


def test_open_fire_needs_aat():
    flags, _ = _flags()
    req = [f for f in flags if f.rule == "REQ-DEPLOY"]
    assert len(req) == 1 and "Deploy on your AAT" in req[0].reason and req[0].lineno == 14


def test_open_fire_ok_with_aat():
    text = PAGE.replace("* {{CardLink|Emperor Palpatine|d.gif}}", "* {{CardLink|Emperor Palpatine|d.gif}}\n'''Vehicle'''\n* [[AAT 1]]")
    cards = dict(CARDS, **{"AAT 1": {"page": "AAT 1", "title": "AAT 1", "side": "Dark", "type": "Vehicle",
                                      "subtype": "Combat: AAT", "set": "Theed Palace", "released": "2001"}})
    flags, _ = _flags(text, cards)
    assert not [f for f in flags if f.rule == "REQ-DEPLOY"]


def test_unidentified_line_counts_as_possible_match():
    text = PAGE.replace("* [[Luke Skywalker With Lightsaber]]", "* AAT ''(unconfirmed)''")
    flags, _ = _flags(text)
    assert not [f for f in flags if f.rule == "REQ-DEPLOY"]


def test_counts_and_no_such_card():
    flags, _ = _flags()
    rules_hit = {f.rule for f in flags}
    assert "DUP-LOCATION" in rules_hit          # 2x unique Corulag
    assert "DUP-SHIELD" in rules_hit            # Battle Order twice outside
    nsc = [f for f in flags if f.rule == "NO-SUCH-CARD"]
    assert nsc and "Luke Skywalker With Lightsaber" in nsc[0].reason


def test_requirement_parsing():
    terms = list(rules.requirement_terms("Deploy on your X-wing, Y-wing or B-wing. Adds 1 to power."))
    assert terms[0][2] == ["X-wing", "Y-wing", "B-wing"]
    m = rules.alt_matcher("Imperial warrior", "Dark")
    assert m and m[0] == "both"
    assert rules.alt_matcher("a Death Star site", "Dark") is None
    assert rules.alt_matcher("table", "Dark") is None


def test_dates():
    assert rules.pdate("by 21 July 2012") == ("2012-07-21", True)
    assert rules.after("2014-09-24", "2014-08-21") and not rules.after("2014", "2014-08-21")
    assert rules.era("Virtual Set 0") == "D" and rules.era("Virtual Block 9") == "L"
    assert not rules.in_pool("Virtual Set 25", ("L", 9)) and rules.in_pool("Virtual Block 9", ("L", 9))


def test_systemic_pattern():
    d = parse.parse("2014 Worlds Day 2 Test DS You Can Run", PAGE)
    fs = [(d, rules.Flag("p%d" % i, 1, "CARD-AFTER-EVENT", "x", "Card X")) for i in range(4)]
    check.mark_systemic(fs)
    assert all(f.rule == "CARD-AFTER-EVENT-PATTERN" and not f.sharded for _, f in fs)


def test_other_side_card_deployed_by_objective():
    io = rules.CardData({"title": "Imperial Occupation (V)", "side": "Dark", "type": "Objective",
                         "game_text": "Deploy Hoth system, Ice Plains, and Main Power Generators (Light Side)."}, None)
    mpg = rules.CardData({"title": "Hoth: Main Power Generators (1st Marker)", "side": "Light", "type": "Location"}, None)
    d = parse.parse("2010 X DS Imperial Occupation", PAGE)
    l = d.lines[0]
    assert rules.deployed_by_deck(mpg, [(l, io), (l, mpg)]) == "Imperial Occupation (V)"
    assert not rules.rule_side(d, [(l, io), (l, mpg)])


def test_treated_as_satisfies_requirement():
    """Dual Laser Cannon (V) "Deploy on your T-47" in an AT-RT deck: AT-RT says '"T-47" on [Hoth] weapons may be
    treated as "AT-RT"' (8 Republic At War decks of 2014, work#1545)."""
    dlc = {"page": "Dual Laser Cannon (V)", "title": "Dual Laser Cannon (V)", "side": "Light", "type": "Weapon",
           "set": "Virtual Block 2", "released": "by 21 July 2012",
           "game_text": "Deploy on your T-47. May target a character or vehicle for free."}
    atrt = {"page": "AT-RT", "title": "AT-RT", "side": "Light", "type": "Vehicle", "subtype": "Combat: AT-RT",
            "set": "Virtual Block 9", "released": "by 10 January 2014",
            "game_text": "May add 1 pilot. “T-47” on [Hoth] weapons may be treated as “AT-RT”."}
    d = parse.parse("2014 Worlds Day 2 Test LS Republic At War", PAGE.replace("Dark Side decks", "Light Side decks"))
    line = d.lines[0]
    view_without = [(line, rules.CardData(dlc, None))]
    view_with = view_without + [(d.lines[1], rules.CardData(atrt, None))]
    d.side = "Light"
    assert rules.rule_requirements(d, view_without)
    assert not rules.rule_requirements(d, view_with)
    assert rules.treated_as_terms([rules.CardData(atrt, None)]) == {"t-47"}


def test_preview_card_in_earlier_pool():
    """V9.1 Preview Set cards (July 2013) at the 2013 World Championship (Premiere - Virtual Block 8.3 pool)."""
    pool = rules.pool_of("Premiere - Virtual Block 8.3")
    preview = {"set": "Virtual Block 9", "released": "by 9 August 2013"}
    later = {"set": "Virtual Block 9", "released": "by 10 January 2014"}
    assert not rules.in_pool("Virtual Block 9", pool)
    assert rules.dated_into_pool(preview, pool, "2013-08-09")
    assert not rules.dated_into_pool(later, pool, "2013-08-09")
    assert not rules.dated_into_pool({"set": "Virtual Set 25", "released": "2010"}, pool, "2013-08-09")


def test_lint_page_hook():
    """decklist_lint.py --logic: LOGIC-* warnings for a transcribed page, none for a page without a scan."""
    ctx = check.LintContext(CARDS, UNIVERSE, {"2014 World Championship": {"date": "2014-08-21"}})
    ws = check.lint_page("2014 Worlds Day 2 Test DS You Can Run", PAGE, ctx)
    assert any(w.startswith("LOGIC-REQ-DEPLOY  line 14:") for w in ws)
    assert any(w.startswith("LOGIC-DUP-LOCATION") for w in ws)
    assert not [w for w in ws if "VERSION-AFTER-EVENT" in w or "OTHER-SIDE" in w]
    assert check.lint_page("x", PAGE.split("== Scan ==")[0], ctx) == []
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    import decklist_lint
    decklist_lint.set_logic(ctx)
    try:
        ws2 = decklist_lint.lint_decklist(PAGE, "2014 Worlds Day 2 Test DS You Can Run", "2014-08-21")
    finally:
        decklist_lint.set_logic(None)
    assert any(w.startswith("LOGIC-REQ-DEPLOY") for w in ws2)
    assert not any(w.startswith("LOGIC-") for w in decklist_lint.lint_decklist(PAGE, "t", "2014-08-21"))


def test_deploy_named_by_other_card():
    dlc = rules.CardData({"title": "Dual Laser Cannon (V)", "side": "Light", "type": "Weapon",
                          "game_text": "Deploy on your T-47."}, None)
    atrt = rules.CardData({"title": "AT-RT", "side": "Light", "type": "Vehicle",
                           "game_text": "Dual Laser Cannnon may deploy aboard. When deployed, may ▼ "
                                        "[[Dual Laser Cannon (V){{!}}Dual Laser Cannon]] aboard."}, None)
    assert rules.deploy_named_by_other(dlc, [dlc, atrt])
    assert not rules.deploy_named_by_other(dlc, [dlc])


def test_bare_title_of_pc_original_card():
    """Black Leader is printed without (V); the wiki page is Black Leader (V) (a PC card with no Decipher original)."""
    u = check.Universe([{"page": "Black Leader (V)", "title": "Black Leader (V)", "side": "Dark", "type": "Starship",
                         "set": "Virtual Block 4"}])
    assert u.is_title("Black Leader", "Dark") and u.is_title("Black Leader (V)", "Dark")
    assert not u.is_title("Black Leaders Squadron", "Dark")

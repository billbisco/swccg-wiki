"""Tests for the decklist "Outside the deck" format (work#1487): decklist_outside, decklist_outside_migrate,
decklist_lint. Run: python3 -m unittest discover -s authoring/tests"""
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import decklist_outside as do  # noqa: E402
import decklist_outside_migrate as mg  # noqa: E402
from decklist_card_index import CardIndex  # noqa: E402
from decklist_lint import lint_decklist  # noqa: E402
import version_after_event  # noqa: E402

version_after_event.set_versions(False)   # synthetic pages: no VERSION-AFTER-EVENT against live card dates (work#1544)

IDX = CardIndex({"cards": {
    "Resistance (Defensive Shield)": {"type": "Defensive Shield", "side": "Dark", "printed": "Resistance",
                                      "image": "Ref3-D-resistance.gif", "set": "Reflections III"},
    "Battle Plan (Reflections III)": {"type": "Defensive Shield", "side": "Light", "printed": "Battle Plan",
                                      "image": "Ref3-L-battleplan.gif", "set": "Reflections III"},
    "Battle Plan (V) (Virtual Set: Defensive Shields)": {"type": "Defensive Shield", "side": "Light",
                                                         "printed": "Battle Plan (V)", "image": "x.gif", "set": "x"},
    "Do, Or Do Not (Reflections III)": {"type": "Defensive Shield", "side": "Light", "printed": "Do, Or Do Not",
                                        "image": "Ref3-L-doordonot.gif", "set": "Reflections III"},
    "Firepower (V)": {"type": "Defensive Shield", "side": "Dark", "printed": "Firepower (V)", "image": "f.gif"},
    "Battle Plan": {"type": "Effect"},
    "Do Or Do Not": {"type": "Effect"},
    "There'll Be Hell To Pay": {"type": "Effect"},
    "Something Special Planned For Them (V)": {"type": "Effect"},
    "Jabba's Prize": {"type": "Character"},
    "Kessel": {"type": "Location"},
    "Endor (Light)": {"type": "Location"},
    "Great Warrior": {"type": "Jedi Test"},
    "Imperial Pilot": {"type": "Character"},
    "The Mythrol / •The Mythrol": {"type": "Character"},
}, "redirects": {}})


def deck(cards, n=None):
    """Card lines totalling n (default: pad to 60 with Filler lines)."""
    lines = list(cards)
    have = sum(c.qty for l in lines if (c := mg.parse_card(0, l)))
    if n is None:
        n = 60
    if n - have > 0:
        lines.append(f"* {n - have}x [[Filler]]")
    return lines


def table_page(left, right, tail="\n== Scan ==\n\n<ref>Page 85 of [[:File:X.pdf]].</ref>\n\n[[Category:Decklists]]\n[[Category:2009]]"):
    return ("== Deck info ==\n* '''Side:''' [[Dark]]\n\n== Decklist ==\n\n{| class=\"wikitable\" style=\"width:100%;\"\n|-\n"
            "| style=\"width:50%; vertical-align:top;\" |\n" + "\n".join(left) +
            "\n| style=\"width:50%; vertical-align:top;\" |\n" + "\n".join(right) + "\n|}\n" + tail + "\n")


SCAN = {"shields": [{"n": 1, "card": "Something Special Planned For Them", "v": True},
                    {"n": 2, "card": "Resistance", "v": False},
                    {"n": 3, "card": "There'll Be Hell To Pay", "v": False},
                    {"n": 4, "card": "There'll Be Hell To Pay", "v": False}],
        "lines": [{"n": 1, "card": "Knowledge And Defense", "v": True}]}


def tom_like():
    left = ["'''Effect'''", "* [[Knowledge And Defense (V)]]", "* [[Something Special Planned For Them (V)]]",
            "* 2x [[There'll Be Hell To Pay]]", "", "'''Interrupt'''"] + deck(["* [[Knowledge And Defense (V)]]"], 59)[1:]
    right = ["'''Location'''", "* [[Kessel (Dark)|Kessel]]", "", "'''Defensive Shield'''",
             "* {{CardLink|Resistance (Defensive Shield)|Ref3-D-resistance.gif|label=Resistance}}",
             "* {{CardLink|Firepower (V)|f.gif}}"]
    return table_page(left, right)


class _Classic(unittest.TestCase):
    """These tests build classic-layout pages: pin the pre-rollout default (LAYOUT is "compact" since #1493)."""
    def setUp(self):
        self._layout = do.LAYOUT; do.LAYOUT = "classic"

    def tearDown(self):
        do.LAYOUT = self._layout


class TestClassify(unittest.TestCase):
    def ctx(self, date, names, source="sheet"):
        return do.DeckContext(date, "Dark", names, source)

    def test_shield_always_under_se(self):
        p = do.classify("Resistance", "Defensive Shield", True, self.ctx("2020-01-01", []), do.GROUP_SHIELDS)
        self.assertEqual((p.where, p.note), ("under_se", ""))

    def test_any_card_era_puts_nonshield_under_se_without_note(self):
        # no "listed in the sheet's Defensive Shields box" notes
        p = do.classify("There'll Be Hell To Pay", "Effect", False,
                        self.ctx("2009-05-01", ["Knowledge And Defense (V)"]), do.GROUP_SHIELDS)
        self.assertEqual((p.where, p.note), ("under_se", ""))

    def test_shields_only_se_makes_nonshield_unclear(self):
        p = do.classify("Evader", "Interrupt", False, self.ctx("2006-05-01", ["Drop! (V)"]), do.GROUP_SHIELDS)
        self.assertEqual((p.where, p.sublabel), ("other", ""))
        self.assertTrue(p.flags and p.flags[0].startswith("unclear"))

    def test_jabbas_prize_jedi_tests_systems(self):
        c = self.ctx("2013-05-01", ["Anger, Fear, Aggression (V)", "Strong Is Vader", "Hidden Base"])
        self.assertEqual(do.classify("Jabba's Prize", "Character", False, c, do.GROUP_SHIELDS).sublabel, "Jabba's Prize (V)")
        self.assertEqual(do.classify("Great Warrior", "Jedi Test", False, c, do.GROUP_SHIELDS).sublabel,
                         "Jedi Tests (Strong Is Vader)")
        self.assertEqual(do.classify("Kessel", "Location", False, c, do.GROUP_SHIELDS).sublabel, "Hidden Base systems")

    def test_modern_era_rules(self):
        c = self.ctx("2026-06-01", ["Knowledge And Defense (V)"], "gemp")
        self.assertEqual(do.classify("The Mythrol", "Character", False, c, do.GROUP_SHIELDS).where, "under_se")
        p = do.classify("Dreadnaught-Class Heavy Cruiser", "Starship", False, c, do.GROUP_OUTSIDE)
        self.assertEqual(p.sublabel, "Dreadnaught-Class Heavy Cruiser (outside the game)")
        self.assertEqual(p.note, "")
        self.assertEqual(do.classify("Luke Skywalker, The Emperor's Prize", "Character", False,
                                     self.ctx("2020-01-01", []), do.GROUP_OUTSIDE).where, "other")

    def test_se_written_without_v(self):
        self.assertEqual(self.ctx("2008-08-01", ["Anger, Fear, Aggression"]).se_mode, "any")
        self.assertIsNone(self.ctx("2000-08-01", ["Fear Is My Ally"]).se_mode)
        self.assertEqual(self.ctx("2017-01-01", ["Fear Is My Ally"]).se_mode, "shields")

    def test_group_kinds(self):
        for h, k in [("Defensive Shield", do.GROUP_SHIELDS), ("Defensive shield", do.GROUP_SHIELDS),
                     ("Outside deck (Defensive Shields)", do.GROUP_SHIELDS), ("Additional cards", do.GROUP_ADDITIONAL),
                     ("Outside deck (characters)", do.GROUP_OUTSIDE), ("Hidden Fortress", do.GROUP_FORTRESS),
                     ("Effect", None), ("Reserve Deck", None)]:
            self.assertEqual(do.group_kind(h), k, h)


class TestMigrate(_Classic):
    def run_m(self, text, title="2009 Match Play Championship Day 1 X DS Y", scan=None, iso="2009-05-02"):
        return mg.migrate(text, title, IDX, scan=scan, scan_iso=iso)

    def test_table_block_and_case4_with_scan(self):
        r = self.run_m(tom_like(), scan=SCAN)
        self.assertEqual((r.deck_before, r.deck_after), (63, 60))
        self.assertIn("=== Outside the deck ===\n" + do.OUTSIDE_INTRO + "\n\n" + do.UNDER_SE_LABEL, r.text)
        self.assertNotIn("'''Defensive Shield'''", r.text)
        block = r.text.split("=== Outside the deck ===")[1]
        # scan box order: SSPFT (1), Resistance (2), Hell To Pay (3-4), then unmatched Firepower (V)
        order = [l for l in block.split("\n") if l.startswith("*")]
        self.assertIn("Something Special", order[0])
        self.assertIn("Resistance", order[1])
        self.assertEqual("* 2x [[There'll Be Hell To Pay]]", order[2])
        self.assertTrue(r.text.index("|}") < r.text.index("=== Outside the deck ==="))
        self.assertTrue(r.text.endswith("[[Category:2009]]\n"))

    def test_case4_without_scan_is_flagged_not_moved(self):
        r = self.run_m(tom_like(), scan={}, iso="2009-05-02")
        self.assertTrue(any(f.startswith("needs scan check") for f in r.flags))
        self.assertIn("* 2x [[There'll Be Hell To Pay]]\n", r.text.split("|}")[0])

    def test_idempotent_and_deterministic(self):
        r1 = self.run_m(tom_like(), scan=SCAN)
        r2 = self.run_m(r1.text, scan=SCAN)
        self.assertEqual(r1.text, r2.text)
        self.assertFalse(r2.changed)
        self.assertEqual(self.run_m(tom_like(), scan=SCAN).text, r1.text)

    def test_untouched_lines_are_byte_identical(self):
        src = tom_like()
        r = self.run_m(src, scan=SCAN)
        kept = [l for l in src.split("\n") if l not in r.text.split("\n")]
        self.assertTrue(all("Defensive Shield'''" in l or "Hell To Pay" in l or "Something Special" in l
                            for l in kept), kept)

    def test_relink_same_name_nonshield(self):
        left = deck(["'''Effect'''", "* [[Anger, Fear, Aggression (V)]]"])
        right = ["'''Defensive Shield'''", "* [[Battle Plan]]", "* {{CardLink|Do Or Do Not|Dagobah-L-doordonot.gif}}",
                 "* [[Battle Plan (V)]]"]
        r = mg.migrate(table_page(left, right).replace("[[Dark]]", "[[Light]]"), "2013 X LS Y", IDX, scan={}, scan_iso="2013-05-01")
        self.assertIn("* [[Battle Plan (Reflections III)|Battle Plan]]\n", r.text)
        self.assertIn("* {{CardLink|Do, Or Do Not (Reflections III)|Ref3-L-doordonot.gif|label=Do, Or Do Not}}\n", r.text)
        self.assertIn("* [[Battle Plan (V)]]\n", r.text)          # (V): version depends on era, never relinked

    def test_decktech_section(self):
        src = ("== Decklist ==\n\n{| class=\"wikitable\"\n|-\n| x |\n" + "\n".join(deck(["'''Effect'''", "* 1x [[Fear Is My Ally]]"]))
               + "\n|}\n\n== Defensive Shields ==\n\nThese cards were posted as Defensive Shields outside the 60. They do not count toward the 60.\n\n"
               "* 1x {{CardLink|Resistance (Defensive Shield)|Ref3-D-resistance.gif|label=Resistance}}\n\nTen shields, as posted.\n\n"
               "== Original post ==\n\nDeckTech text\n")
        r = mg.migrate(src, "Someone DS", IDX, scan={}, scan_iso="2002-03-01")
        self.assertNotIn("== Defensive Shields ==", r.text)
        self.assertNotIn("These cards were posted", r.text)
        self.assertIn("'''Under the Starting Effect'''\n* 1x {{CardLink|Resistance", r.text)
        self.assertIn("\n\nTen shields, as posted.\n\n== Original post ==", r.text)

    def test_numbered_sheet_with_additional_and_jabbas_prize(self):
        reserve = ["=== Reserve Deck ===", "# [[Anger, Fear, Aggression (V)]]"] + ["# [[Filler]]"] * 59
        src = ("== Decklist ==\n\n" + "\n".join(reserve) + "\n\n=== Defensive Shields ===\n# [[Battle Plan]]\n"
               "# [[Jabba's Prize|Jabba's Prize (V)]]\n\n=== Additional cards ===\n# [[Do Or Do Not]]\n\n== Scan ==\n\n"
               "<ref>Page 3 of [[:File:Y.pdf]].</ref>\n")
        r = mg.migrate(src, "2013 Worlds A LS B", IDX, scan={}, scan_iso="2013-08-01")
        self.assertIn("# [[Do, Or Do Not (Reflections III)|Do, Or Do Not]]\n", r.text)
        self.assertIn("* '''Jabba's Prize (V)'''\n*# [[Jabba's Prize|Jabba's Prize (V)]]\n", r.text)
        self.assertNotIn("box)''", r.text)
        self.assertIn("\n\n== Scan ==", r.text)
        self.assertEqual(mg.migrate(r.text, "2013 Worlds A LS B", IDX, scan={}, scan_iso="2013-08-01").text, r.text)

    def test_gemp_outside_groups(self):
        left = deck(["'''Effect'''", "* 1x [[Knowledge And Defense (V)]]"])
        right = ["'''Outside deck (starships)'''", "* 1x [[Dreadnaught-Class Heavy Cruiser]]", "",
                 "'''Outside deck (characters)'''", "* 1x [[Imperial Pilot]]", "* 1x [[Jabba's Prize]]"]
        r = mg.migrate(table_page(left, right, tail="\n== See also ==\n"), "2026 Worlds X DS Y", IDX, scan={}, scan_iso="2026-08-01")
        self.assertIn("* '''Dreadnaught-Class Heavy Cruiser (outside the game)'''\n** 1x [[Dreadnaught-Class Heavy Cruiser]]", r.text)
        self.assertNotIn("listed in the sheet", r.text)

    def test_shields_in_the_60_left_alone(self):
        left = deck(["'''Effect'''", "* 1x [[Something]]"], 55)
        right = ["'''Defensive Shield'''", "* 5x [[Resistance (Defensive Shield)|Resistance]]"]
        r = mg.migrate(table_page(left, right), "2021 Sealed X DS", IDX, scan={}, scan_iso="2021-01-01")
        self.assertFalse(r.changed)
        self.assertTrue(any("shields may be in the 60" in f for f in r.flags))

    def test_no_outside_cards_no_change(self):
        src = table_page(deck(["'''Effect'''", "* [[Something]]"]), ["'''Location'''", "* [[Kessel]]"])
        self.assertFalse(mg.migrate(src, "1996 X LS", IDX, scan={}, scan_iso="1996-08-01").changed)

    def test_empty_column_is_recut(self):
        left = deck(["'''Character'''", "* [[A]]", "", "'''Effect'''", "* [[Fear Is My Ally]]"])
        right = ["'''Defensive Shield'''", "* [[Resistance (Defensive Shield)|Resistance]]"]
        r = mg.migrate(table_page(left, right), "2002 X DS", IDX, scan={}, scan_iso="2002-05-01")
        cells = r.text.split('| style="width:50%; vertical-align:top;" |')
        self.assertTrue(all("'''" in c for c in cells[1:]))

    def test_all_shields_hook(self):
        do.set_shield_pool_provider(lambda side, fmt, date: ["[[Resistance (Defensive Shield)|Resistance]]"])
        try:
            left = deck(["'''Effect'''", "* 1x [[Knowledge And Defense (V)]]"])
            r = mg.migrate(table_page(left, ["'''Defensive Shields'''", "* all shields"]), "2018 X DS", IDX,
                           scan={}, scan_iso="2018-05-01")
            self.assertIn("* [[Resistance (Defensive Shield)|Resistance]]", r.text)
        finally:
            do.set_shield_pool_provider(None)


class TestLint(unittest.TestCase):
    def test_lint_warnings(self):
        w = lint_decklist(tom_like())
        self.assertTrue(any(x.startswith("DECK-COUNT  Deck part totals 63") for x in w))
        self.assertTrue(any(x.startswith("UNDER-SE-IN-DECK") for x in w))
        self.assertTrue(any(x.startswith("LEGACY-OUTSIDE") for x in w))
        new = mg.migrate(tom_like(), "2009 X DS", IDX, scan=SCAN, scan_iso="2009-05-02").text
        self.assertEqual(lint_decklist(new), [])

    def test_outside_only_in_deck(self):
        src = table_page(deck(["'''Character'''", "* [[Jabba's Prize]]"]), ["'''Location'''", "* [[Kessel]]"])
        self.assertTrue(any(x.startswith("OUTSIDE-IN-DECK") for x in lint_decklist(src)))

    def test_shield_block_making_60_counts_in_deck(self):
        # work#1491, decision C: a table Defensive Shield block that makes the deck exactly 60 is in the 60
        left = deck(["'''Effect'''", "* [[Fear Is My Ally]]"], 59)
        src = table_page(left, ["'''Defensive Shield'''", "* [[Secret Plans]]"])
        w = lint_decklist(src)
        self.assertFalse(any(x.startswith(("DECK-COUNT", "LEGACY-OUTSIDE")) for x in w), w)
        # a block that does not make 60 is still an old outside group
        src2 = table_page(deck(["'''Effect'''", "* [[Fear Is My Ally]]"]),
                          ["'''Defensive Shield'''", "* [[Secret Plans]]"])
        w2 = lint_decklist(src2)
        self.assertTrue(any(x.startswith("LEGACY-OUTSIDE") for x in w2), w2)

    def test_decipher_jabbas_prize_counts_in_deck(self):
        # work#1491: the Reflections II Jabba's Prize is a Dark Side card that counts toward the deck
        line = "* {{CardLink|Jabba's Prize (Reflections II)|Ref2-D-jabbasprizefront.gif|label=Jabba's Prize / Jabba's Prize}}"
        src = table_page(deck(["'''Character'''", line]), ["'''Location'''", "* [[Kessel]]"])
        self.assertFalse(any(x.startswith("OUTSIDE-IN-DECK") for x in lint_decklist(src)))


class TestRender(_Classic):
    def test_exact_block(self):
        lines = do.render_outside_block([
            do.OutsideEntry("* 1x [[Resistance (Defensive Shield)|Resistance]]", "under_se"),
            do.OutsideEntry("* 1x [[Kessel]]", "other", "Hidden Base systems"),
        ])
        self.assertEqual("\n".join(lines), "=== Outside the deck ===\n''Cards outside the deck do not count toward the 60-card deck.''\n\n"
                         "'''Under the Starting Effect'''\n* 1x [[Resistance (Defensive Shield)|Resistance]]\n\n"
                         "'''Other cards outside the deck'''\n* '''Hidden Base systems'''\n** 1x [[Kessel]]")


COLS = do.COLUMNS_OPEN
COL = do.COLUMN_OPEN


N = "''(listed in the sheet's Defensive Shields box)''"


class TestCompact(_Classic):
    """#1493 (v2): balanced flex columns for the Starting Effect pile, labelled note lines that say
    why every other outside card is there."""

    def test_render_compact_notes(self):
        lines = do.render_outside_block([
            do.OutsideEntry("* 1x [[Resistance (Defensive Shield)|Resistance]]", "under_se"),
            do.OutsideEntry("* 2x [[Battle Plan (Reflections III)|Battle Plan]]", "under_se"),
            do.OutsideEntry("* 1x [[Sense]]", "other"),
            do.OutsideEntry("* 1x [[Lift Tube (Dark)|Lift Tube]]", "other", "Lift Tube (outside the game)"),
            do.OutsideEntry("* 1x [[Dewback]]", "other", "Dewback (outside the game)"),
        ], deck_names=["Rite Of Passage (V)", "Darth Vader"], layout="compact")
        self.assertEqual("\n".join(lines),
                         "=== Outside the deck (not part of the 60) ===\n"
                         f"'''Under the Starting Effect''' (3)\n{COLS}\n{COL}\n"
                         "* 1x [[Resistance (Defensive Shield)|Resistance]]\n* 2x [[Battle Plan (Reflections III)|Battle Plan]]\n"
                         "</div>\n</div>\n\n"
                         f"'''Used by Rite Of Passage (V)''' (1)\n{COLS}\n{COL}\n* 1x [[Lift Tube (Dark)|Lift Tube]]\n"
                         "</div>\n</div>\n\n"
                         # TD-4445 is not in the deck: the Dewback is not explained by any card, so it is a plain extra
                         f"'''Also in the player's list''' (2) ''(no card in the deck uses them)''\n{COLS}\n{COL}\n"
                         "* 1x [[Sense]]\n* 1x [[Dewback]]\n</div>\n</div>")

    def test_columns_are_balanced_and_numbered_lines_become_bullets(self):
        self.assertEqual(do.chunk_sizes(28), [10, 9, 9])
        self.assertEqual(do.chunk_sizes(11), [4, 4, 3])
        self.assertEqual(do.chunk_sizes(7), [4, 3])
        self.assertEqual(do.chunk_sizes(3), [3])
        lines = do.render_outside_block([do.OutsideEntry(f"# [[S{i}]]", "under_se") for i in range(11)], layout="compact")
        self.assertEqual(lines.count(COL), 3)
        self.assertFalse(any(l.startswith("#") for l in lines))

    def test_hidden_base_duplicates_one_line(self):
        es = [do.OutsideEntry(f"* 1x [[{n}]]", "other", "Hidden Base systems") for n in ("Kessel", "Endor (Light)")]
        deck = ["Hidden Base / Systems Will Slip Through Your Fingers", "Kessel", "Endor (Light)", "X-wing"]
        self.assertEqual(do.render_outside_block(es, deck_names=deck, layout="compact"),
                         ["=== Outside the deck (not part of the 60) ===",
                          "'''Used by Hidden Base''' (2) ''(one marks the Hidden Base planet; extra copies of 2 cards "
                          "in the deck)''", COLS, COL, "* 1x [[Kessel]]", "* 1x [[Endor (Light)]]", "</div>", "</div>"])

    def test_self_outside_card(self):
        lines = do.render_outside_block([do.OutsideEntry("# [[Jabba's Prize]] ''(listed in the sheet's Defensive "
                                                         "Shields box)''", "other", "Jabba's Prize (V)")], layout="compact")
        # the old source note is dropped when the line is read back
        back, _ = do.parse_outside_block(["'''Other'''", "# [[Jabba's Prize]] " + N])
        self.assertEqual(back[0].line, "# [[Jabba's Prize]]")
        self.assertEqual(lines[1:], ["'''Kept out of the deck by its own text''' (1)", COLS, COL,
                                     "* [[Jabba's Prize]]", "</div>", "</div>"])

    def test_parse_roundtrip_both_layouts(self):
        deck = ["Hidden Base", "Kessel"]
        es = [do.OutsideEntry("* 1x {{CardLink|Wipe Them Out, All Of Them (Defensive Shield)|w.gif|label=Wipe Them Out, All Of Them}}", "under_se"),
              do.OutsideEntry("# [[Jabba's Prize]]", "other", "Jabba's Prize (V)"),
              do.OutsideEntry("* 2x [[Kessel]]", "other", "Hidden Base systems"),
              do.OutsideEntry("* [[Sense]]", "other")]
        want = do.render_outside_block(es, ["Some prose."], deck, layout="compact")
        for lay in ("classic", "compact"):
            block = do.render_outside_block(es, ["Some prose."], deck, layout=lay)
            back, prose = do.parse_outside_block(block[1:])
            self.assertEqual(sorted((do.entry_key(e.line), do.entry_qty(e.line)) for e in back),
                             sorted((do.entry_key(e.line), do.entry_qty(e.line)) for e in es), lay)
            self.assertEqual(prose, ["Some prose."])
            self.assertEqual(do.render_outside_block(back, prose, deck, layout="compact"), want, lay)

    def test_v1_pilot_block_reads_back(self):
        v1 = ["'''Under the Starting Effect''' (1)", '<div class="decklist-outside" style="column-width:20em;">',
              "* [[Resistance (Defensive Shield)|Resistance]]", "</div>", "", "'''Other''' (1)",
              '<div class="decklist-outside" style="column-width:20em;">', "* 1x [[Sense]]", "</div>", "",
              "'''Lift Tube (outside the game)''': [[Lift Tube (Dark)|Lift Tube]]"]
        back, _ = do.parse_outside_block(v1)
        self.assertEqual([(e.where, e.sublabel) for e in back],
                         [("under_se", ""), ("other", ""), ("other", "Lift Tube (outside the game)")])
        out = do.render_outside_block(back, deck_names=["Rite Of Passage (V)"], layout="compact")
        self.assertIn("'''Used by Rite Of Passage (V)''' (1)", out)
        self.assertIn("* [[Lift Tube (Dark)|Lift Tube]]", out)
        self.assertIn("'''Also in the player's list''' (1) ''(no card in the deck uses them)''", out)

    def test_migrate_classic_page_to_compact_and_idempotent(self):
        classic = mg.migrate(tom_like(), "2009 X DS", IDX, scan=SCAN, scan_iso="2009-05-02").text
        r = mg.migrate(classic, "2009 X DS", IDX, scan=SCAN, scan_iso="2009-05-02", layout="compact")
        self.assertTrue(r.changed)
        self.assertIn("=== Outside the deck (not part of the 60) ===\n'''Under the Starting Effect''' (5)\n"
                      + COLS + "\n" + COL, r.text)
        self.assertNotIn(do.OUTSIDE_INTRO, r.text)
        self.assertEqual((r.deck_before, r.deck_after), (60, 60))
        self.assertEqual(lint_decklist(r.text), [])
        again = mg.migrate(r.text, "2009 X DS", IDX, scan=SCAN, scan_iso="2009-05-02", layout="compact")
        self.assertFalse(again.changed)
        # default (no layout given) keeps each block's layout: compact stays compact, classic stays classic
        self.assertFalse(mg.migrate(r.text, "2009 X DS", IDX, scan=SCAN, scan_iso="2009-05-02").changed)
        self.assertFalse(mg.migrate(classic, "2009 X DS", IDX, scan=SCAN, scan_iso="2009-05-02").changed)

    def test_migrate_numbered_sheet_compact(self):
        reserve = ["=== Reserve Deck ===", "# [[Anger, Fear, Aggression (V)]]", "# [[Kessel]]"] + ["# [[Filler]]"] * 58
        src = ("== Decklist ==\n\n" + "\n".join(reserve) + "\n\n=== Defensive Shields ===\n# [[Battle Plan]]\n"
               "# [[Jabba's Prize|Jabba's Prize (V)]]\n\n== Scan ==\n\n<ref>Page 3 of [[:File:Y.pdf]].</ref>\n")
        r = mg.migrate(src, "2013 Worlds A LS B", IDX, scan={}, scan_iso="2013-08-01", layout="compact")
        self.assertIn(f"'''Under the Starting Effect''' (1)\n{COLS}\n{COL}\n* [[Battle Plan (Reflections III)|Battle Plan]]\n"
                      "</div>\n</div>", r.text)
        self.assertIn(f"\n\n'''Kept out of the deck by its own text''' (1)\n{COLS}\n{COL}\n"
                      "* [[Jabba's Prize|Jabba's Prize (V)]]\n</div>\n</div>\n\n== Scan ==", r.text)
        self.assertEqual(lint_decklist(r.text), [])

    def test_lint_compact_shape(self):
        page = table_page(deck(["'''Effect'''", "* [[Knowledge And Defense (V)]]"]), ["'''Location'''", "* [[Kessel]]"],
                          tail="\n=== Outside the deck (not part of the 60) ===\n" + do.OUTSIDE_INTRO +
                          "\n'''Under the Starting Effect'''\n* [[Resistance (Defensive Shield)|Resistance]]\n\n== Scan ==\n")
        w = lint_decklist(page)
        self.assertTrue(any("drop the intro line" in x for x in w), w)
        self.assertTrue(any("outside a column div" in x for x in w), w)


class TestColumns(unittest.TestCase):
    """#1493: the deck table's type blocks keep their order; one cut makes the columns as even as possible."""

    def hayes_like(self):
        left = ["'''Character'''"] + [f"* 1x [[C{i}]]" for i in range(10)]
        right = (["'''Effect'''"] + [f"* 1x [[E{i}]]" for i in range(10)] + ["", "'''Interrupt'''"]
                 + [f"* 1x [[I{i}]]" for i in range(12)] + ["", "'''Location'''"] + [f"* 1x [[L{i}]]" for i in range(5)]
                 + ["", "'''Objective'''", "* 1x [[O]]", "", "'''Starship'''", "* 2x [[S]]", "", "'''Weapon'''",
                    "* 1x [[W1]]", "* 1x [[W2]]"])
        return table_page(left, right, tail="\n== See also ==\n")

    def test_best_cut(self):
        self.assertEqual(do.best_cut([11, 11, 13, 6, 2, 2, 3]), 2)       # 22 | 26
        self.assertEqual(do.best_cut([5, 5]), 1)
        self.assertEqual(do.best_cut([4, 2, 2]), 1)                       # tie 4|4: more blocks left -> k=1 is the only 4|4

    def test_lint_flags_and_rebalance_fixes(self):
        page = self.hayes_like()
        w = lint_decklist(page)
        self.assertTrue(any(x.startswith("COLUMN-BALANCE  deck table columns have 11 and 37 lines; one cut gives 22 and 26")
                            for x in w), w)
        r = mg.migrate(page, "2026 Worlds X DS Y", IDX, scan={}, scan_iso="2026-10-25", rebalance=True)
        self.assertTrue(r.changed)
        self.assertEqual(do.column_balance(r.text.split("\n"))["left"], 22)
        self.assertFalse(any(x.startswith("COLUMN-BALANCE") for x in lint_decklist(r.text)))
        cells = r.text.split('| style="width:50%; vertical-align:top;" |')
        self.assertIn("'''Effect'''", cells[1])
        self.assertTrue(cells[2].lstrip("\n").startswith("'''Interrupt'''"))
        self.assertFalse(mg.migrate(r.text, "2026 Worlds X DS Y", IDX, scan={}, scan_iso="2026-10-25", rebalance=True).changed)
        # same cards, same order
        strip = lambda t: [l for l in t.split("\n") if l.startswith(("*", "'''"))]
        self.assertEqual(strip(page), strip(r.text))

    def test_unfixable_imbalance_is_not_flagged(self):
        page = table_page(["'''Character'''"] + [f"* [[C{i}]]" for i in range(40)], ["'''Effect'''", "* [[E]]"])
        self.assertFalse(any(x.startswith("COLUMN-BALANCE") for x in lint_decklist(page)))

    def test_generator_helper_sorts_and_cuts(self):
        left, right = do.balance_columns("'''Starship'''\n* [[S]]\n\n'''Interrupt'''\n* [[I1]]\n* [[I2]]",
                                         "'''Character'''\n* [[C1]]\n* [[C2]]\n* [[C3]]\n\n'''Effect'''\n* [[E]]")
        # sizes 4, 2, 3, 2 in alphabetical order: 6 | 5 is the most even cut
        self.assertEqual(left, "'''Character'''\n* [[C1]]\n* [[C2]]\n* [[C3]]\n\n'''Effect'''\n* [[E]]")
        self.assertEqual(right, "'''Interrupt'''\n* [[I1]]\n* [[I2]]\n\n'''Starship'''\n* [[S]]")


if __name__ == "__main__":
    unittest.main()


# (work#1492): post-16-Nov-2016 PC web / forum lists have no shields box; a shield-titled card listed
# with the deck is the main-deck Effect. GEMP exports keep <cardOutsideDeck>.
IDX_1492 = CardIndex({"cards": {
    "Crossfire": {"type": "Effect"},
    "Crossfire (Defensive Shield)": {"type": "Defensive Shield", "side": "Dark", "printed": "Crossfire",
                                     "image": "Ref3-D-crossfire.jpg", "set": "Reflections III"},
    "Wipe Them Out, All Of Them": {"type": "Effect"},
    "Wipe Them Out, All Of Them (Defensive Shield)": {"type": "Defensive Shield", "side": "Dark",
                                                      "printed": "Wipe Them Out, All Of Them",
                                                      "image": "Ref3-D-wtoaot.jpg", "set": "Reflections III"},
}, "redirects": {}})
PC_SOURCES = ("\n== Sources ==\n* [https://www.starwarsccg.org/2020-worlds-day-1-x-ds-sc/ 2020 Worlds Day 1 X DS SC], "
              "starwarsccg.org. PC decklist.\n\n[[Category:Decklists]]\n[[Category:2020]]")
GEMP_SOURCES = ("\n== Sources ==\n* [https://forum.starwarsccg.org/viewtopic.php?t=1 Decklist Files], "
                "forum.starwarsccg.org (GEMP file: 26Worlds X DS.txt).\n\n[[Category:Decklists]]\n[[Category:2026]]")


def shield_block_page(sources, extra_left=()):
    """Deck part 59 + one Crossfire in a Defensive Shield block; a junk deck-title line (extra_left) makes it 60."""
    left = deck(["'''Character'''", "* [[Chokk]]", *extra_left], 60 if extra_left else 59)
    right = ["'''Defensive Shield'''", "* [[Crossfire]]"]
    return table_page(left, right, tail=sources)


class TestShieldsAreEffects1492(unittest.TestCase):
    def test_pc_list_after_nov_2016_is_effect(self):
        text = shield_block_page(PC_SOURCES)
        self.assertTrue(mg.shields_are_effects(text, "2020-07-01"))
        self.assertFalse(mg.shields_are_effects(text, "2016-07-01"))       # before the errata: shields box era
        self.assertFalse(mg.shields_are_effects(shield_block_page(GEMP_SOURCES), "2026-07-01"))
        sheet = shield_block_page(PC_SOURCES).replace("== Sources ==", "== Scan ==\n\n== Sources ==")
        self.assertFalse(mg.shields_are_effects(sheet, "2018-07-01"))      # PC sheet scans keep their boxes

    def test_migrate_keeps_post_2016_pc_shields_in_deck(self):
        # the Kingery case: a deck-title "card" made the Deck part 60, so the 60-guard did not fire
        text = shield_block_page(PC_SOURCES, ["", "'''Unknown'''", "* 1x [[X Y - Worlds Day 1 - DS Shadow Collective]]"])
        r = mg.migrate(text, "2020 Worlds X DS Shadow Collective", IDX_1492, scan={}, scan_iso="")
        self.assertNotIn("=== Outside the deck", r.text)      # in either layout
        self.assertNotIn("Crossfire (Defensive Shield)", r.text)
        self.assertIn("'''Defensive Shield'''\n* [[Crossfire]]", r.text)
        self.assertTrue(any("main-deck Effects" in f for f in r.flags))

    def test_migrate_still_moves_gemp_export_shields(self):
        text = shield_block_page(GEMP_SOURCES, ["", "'''Unknown'''", "* 1x [[Junk]]"])
        r = mg.migrate(text, "2026 Worlds X DS Y", IDX_1492, scan={}, scan_iso="")
        self.assertIn(do.OUTSIDE_HEADING_COMPACT, r.text)   # compact is the default layout (#1493)
        self.assertIn("Crossfire (Defensive Shield)", r.text.split(do.OUTSIDE_HEADING_COMPACT)[1])

    def test_migrate_moves_pre_2016_shield_block(self):
        text = shield_block_page(PC_SOURCES.replace("2020", "2014"), ["", "'''Unknown'''", "* 1x [[Junk]]"])
        r = mg.migrate(text, "2014 Worlds X DS Y", IDX_1492, scan={}, scan_iso="")
        self.assertIn(do.OUTSIDE_HEADING_COMPACT, r.text)   # compact is the default layout (#1493)

    def test_lint_shield_as_effect_and_count(self):
        import decklist_lint
        decklist_lint.set_index(IDX_1492)
        try:
            w = lint_decklist(shield_block_page(PC_SOURCES), "2020 Worlds X DS Y")
            self.assertTrue(any(x.startswith("SHIELD-AS-EFFECT") for x in w), w)
            self.assertFalse(any(x.startswith("LEGACY-OUTSIDE") for x in w), w)
            self.assertFalse(any(x.startswith("DECK-COUNT") for x in w), w)      # 59 + the Effect = 60
            linked = shield_block_page(PC_SOURCES).replace("'''Defensive Shield'''\n* [[Crossfire]]",
                                                           "'''Effect'''\n* [[Crossfire (Defensive Shield)|Crossfire]]")
            w2 = lint_decklist(linked, "2020 Worlds X DS Y")
            self.assertTrue(any(x.startswith("SHIELD-LINK") for x in w2), w2)
            gemp = lint_decklist(shield_block_page(GEMP_SOURCES), "2026 Worlds X DS Y")
            self.assertTrue(any(x.startswith("LEGACY-OUTSIDE") for x in gemp), gemp)
            self.assertFalse(any(x.startswith("SHIELD-") for x in gemp), gemp)
        finally:
            decklist_lint.set_index(None)

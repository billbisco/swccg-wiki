"""work#1527: each decklist card sits under the heading of its linked card page's |type=."""
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))

import decklist_lint  # noqa: E402
import decklist_type_heading as th  # noqa: E402
from decklist_card_index import CardIndex  # noqa: E402

IDX = CardIndex({"cards": {
    "Spice Mine Operations": {"type": "Mission", "side": "Dark"},
    "Revenge Of The Sith (Virtual Block 6) (PC Errata 2013 card)": {"type": "Effect", "side": "Dark"},
    "Revenge Of The Sith": {"type": "Epic Event", "side": "Dark"},
    "Knowledge And Defense (V) (Virtual Block 4)": {"type": "Effect", "side": "Dark"},
    "Protocol Failure": {"type": "Effect", "side": "Dark"},
    "Imperial Barrier": {"type": "Interrupt", "side": "Dark"},
    "Monnok": {"type": "Interrupt", "side": "Dark"},
    "Ghhhk": {"type": "Interrupt", "side": "Dark"},
    "Fighter Cover": {"type": "Admiral's Order", "side": "Dark"},
    "Kessel (Dark)": {"type": "Location", "side": "Dark"},
    "Victory": {"type": "Starship", "side": "Dark"},
    "Battle Order (Defensive Shield)": {"type": "Defensive Shield", "side": "Dark"},
    "General Grievous": {"type": "Character", "side": "Dark"},
}, "redirects": {"Ghhhk (A New Hope)": "Ghhhk"}})


def page(left, right, side="Dark"):
    return ("== Deck info ==\n* '''Side:''' [[" + side + "]]\n\n== Decklist ==\n\n"
            '{| class="wikitable" style="width:100%;"\n|-\n| style="width:50%; vertical-align:top;" |\n'
            + "\n".join(left) + '\n| style="width:50%; vertical-align:top;" |\n' + "\n".join(right)
            + "\n|}\n\n== See also ==\n\n[[Category:Decklists]]\n")


JEREMY = page(
    ["'''Objective'''", "* {{CardLink|Spice Mine Operations|VB7-D-spicemineoperations-pre.gif}}", "",
     "'''Admiral's Order'''", "* {{CardLink|Fighter Cover|DS2-D-fightercover.gif}}", "",
     "'''Effect'''", "* {{CardLink|Protocol Failure|VB6-D-protocolfailure-pre.gif}}", "",
     "'''Epic Event'''",
     "* {{CardLink|Revenge Of The Sith (Virtual Block 6) (PC Errata 2013 card)|VB6-D-revengeofthesith-pre.gif|"
     "label=Revenge Of The Sith}}"],
    ["'''Interrupt'''", "* {{CardLink|Imperial Barrier|Premiere-D-imperialbarrier.gif}}",
     "* {{CardLink|Monnok|ANH-D-monnok.gif}}",
     "* {{CardLink|Knowledge And Defense (V) (Virtual Block 4)|VB4-D-knowledgeanddefense-pre.gif|"
     "label=Knowledge And Defense (V)}}", "",
     "'''Location'''", "* {{CardLink|Kessel (Dark)|Premiere-D-kessel.gif|label=Kessel}}", "",
     "'''Starship'''", "* {{CardLink|Victory|VB7-D-victory-pre.gif}}"])


class TypeHeading(unittest.TestCase):
    def setUp(self):
        self.old = decklist_lint._INDEX
        decklist_lint.set_index(IDX)

    def tearDown(self):
        decklist_lint.set_index(self.old)

    def lint(self, text):
        return [w for w in decklist_lint.lint_decklist(text, "2013 MPC Day 1 Jeremy G DS Kessel")
                if w.startswith(("TYPE-HEADING", "VERSION-PAIR", "UNTYPED-GROUP"))]

    def test_bills_three_cards_are_flagged(self):
        w = self.lint(JEREMY)
        self.assertEqual(len(w), 3, w)
        self.assertTrue(any("Spice Mine Operations is a Mission" in x and "'Objective'" in x for x in w))
        self.assertTrue(any("Revenge Of The Sith (Virtual Block 6)" in x and "'Epic Event'" in x for x in w))
        self.assertTrue(any("Knowledge And Defense (V)" in x and "'Interrupt'" in x for x in w))

    def test_fix_regroups_and_keeps_links(self):
        new, changes, _ = th.fix(JEREMY, IDX)
        self.assertEqual(self.lint(new), [])
        self.assertIn("'''Mission'''\n* {{CardLink|Spice Mine Operations|", new)     # renamed in place
        self.assertNotIn("'''Objective'''", new)
        self.assertNotIn("'''Epic Event'''", new)                                     # emptied group dropped
        eff = new.split("'''Effect'''", 1)[1].split("'''", 1)[0]
        self.assertIn("Revenge Of The Sith (Virtual Block 6) (PC Errata 2013 card)", eff)
        self.assertIn("Knowledge And Defense (V) (Virtual Block 4)", eff)
        # every card line is kept byte for byte (links, labels, image)
        old_cards = sorted(l for l in JEREMY.split("\n") if l.startswith("* "))
        new_cards = sorted(l for l in new.split("\n") if l.startswith("* "))
        self.assertEqual(old_cards, new_cards)
        self.assertEqual(th.fix(new, IDX)[1], [])                                    # idempotent

    def test_redirect_and_new_group_in_alphabetical_place(self):
        text = page(["'''Character'''", "* [[General Grievous]]", "", "'''Creature'''", "* [[Ghhhk (A New Hope)|Ghhhk]]",
                     "* [[Imperial Barrier]]"],
                    ["'''Location'''", "* [[Kessel (Dark)|Kessel]]", "", "'''Starship'''", "* [[Victory]]"])
        new, ch, _ = th.fix(text, IDX)
        self.assertNotIn("'''Creature'''", new)
        heads = [l for l in new.split("\n") if l.startswith("'''")]
        self.assertEqual(heads, ["'''Character'''", "'''Interrupt'''", "'''Location'''", "'''Starship'''"])
        self.assertEqual(self.lint(new), [])

    def test_misspelt_heading(self):
        text = page(["'''Admiral'S Order'''", "* [[Fighter Cover]]"], ["'''Starship'''", "* [[Victory]]"])
        self.assertTrue(any("not spelled" in w for w in self.lint(text)))
        new, _, _ = th.fix(text, IDX)
        self.assertIn("'''Admiral's Order'''", new)
        self.assertEqual(self.lint(new), [])

    def test_untyped_group_stays(self):
        text = page(["'''Not identified'''", "* Mystery card ''(illegible)''", "* [[Victory]]"],
                    ["'''Location'''", "* [[Kessel (Dark)|Kessel]]"])
        new, _, _ = th.fix(text, IDX)
        self.assertIn("'''Not identified'''\n* Mystery card", new)
        self.assertIn("'''Starship'''", new)
        w = self.lint(new)
        self.assertEqual([x for x in w if x.startswith("TYPE-HEADING")], [])
        self.assertTrue(any(x.startswith("UNTYPED-GROUP") for x in w))

    def test_shield_effect_pair_is_left_for_the_version_owner(self):
        text = page(["'''Effect'''", "* [[Battle Order (Defensive Shield)|Battle Order]]", "* [[Protocol Failure]]"],
                    ["'''Starship'''", "* [[Victory]]"])
        new, ch, notes = th.fix(text, IDX)
        self.assertEqual(new, text)
        self.assertTrue(notes)
        self.assertTrue(any(x.startswith("VERSION-PAIR") for x in self.lint(text)))

    def test_regroup_bare_generator_table(self):
        table = ('{| class="wikitable" style="width:100%;"\n|-\n| style="width:50%; vertical-align:top;" |\n'
                 "'''Objective'''\n* [[Spice Mine Operations]]\n"
                 '| style="width:50%; vertical-align:top;" |\n'
                 "'''Starship'''\n* [[Victory]]\n|}\n")
        self.assertIn("'''Mission'''", th.regroup_table(table, IDX))

    def test_canon_heading(self):
        self.assertEqual(th.canon_heading("Characters"), "Character")
        self.assertEqual(th.canon_heading("Admiral'S Order"), "Admiral's Order")
        self.assertIsNone(th.canon_heading("Not identified"))
        self.assertEqual(th.canon_heading("Mission"), "Mission")


def heads(text):
    return [l.strip("'") for l in text.split("\n") if l.startswith("'''") and not l.startswith("''''")]


class HeadingOrder(unittest.TestCase):
    """work#1554: Objective first, then every other type A-Z (Mission included), non-types last."""

    def setUp(self):
        self.old = decklist_lint._INDEX
        decklist_lint.set_index(IDX)

    def tearDown(self):
        decklist_lint.set_index(self.old)

    def order_warnings(self, text):
        return [w for w in decklist_lint.lint_decklist(text, "2013 MPC Day 1 Jeremy G DS Kessel")
                if w.startswith("HEADING-ORDER")]

    def test_jeremy_mission_sorts_alphabetically(self):
        new, changes, _ = th.fix(JEREMY, IDX)
        self.assertEqual(heads(new), ["Admiral's Order", "Effect", "Interrupt", "Location", "Mission", "Starship"])
        self.assertEqual(self.order_warnings(new), [])
        self.assertEqual(th.fix(new, IDX)[1], [])

    def test_objective_first_then_alphabetical(self):
        text = page(["'''Character'''", "* [[General Grievous]]", "", "'''Objective'''", "* [[Obj]]", "",
                     "'''Starship'''", "* [[Victory]]"],
                    ["'''Unknown'''", "* Something", "", "'''Mission'''", "* [[Spice Mine Operations]]", "",
                     "'''Effect'''", "* [[Protocol Failure]]", "", "'''Admiral's Order'''", "* [[Fighter Cover]]"])
        self.assertEqual(len(self.order_warnings(text)), 1)
        new, status = th.order(text)
        self.assertEqual(status, "ordered")
        self.assertEqual(heads(new), ["Objective", "Admiral's Order", "Character", "Effect", "Mission", "Starship",
                                      "Unknown"])
        self.assertEqual(sorted(l for l in new.split("\n") if l.startswith("*")),
                         sorted(l for l in text.split("\n") if l.startswith("*")))
        self.assertEqual(self.order_warnings(new), [])
        self.assertEqual(th.order(new), (new, "ok"))

    def test_columns_recut_with_best_cut(self):
        text = page(["'''Starship'''"] + [f"* [[S{i}]]" for i in range(3)],
                    ["'''Character'''"] + [f"* [[C{i}]]" for i in range(10)] + ["", "'''Effect'''"]
                    + [f"* [[E{i}]]" for i in range(8)])
        new, _ = th.order(text)
        left, right = new.split('| style="width:50%; vertical-align:top;" |')[1:3]
        self.assertEqual(heads(left), ["Character"])            # 11 | 9 + 4 = 13: the most even single cut
        self.assertEqual(heads(right), ["Effect", "Starship"])

    def test_headerless_continuation_joins_its_type(self):
        idx = CardIndex({"cards": {"Victory": {"type": "Starship", "side": "Dark"},
                                   "Avenger": {"type": "Starship", "side": "Dark"},
                                   "Tempest 1": {"type": "Vehicle", "side": "Dark"}}, "redirects": {}})
        text = page(["'''Starship'''", "* [[Victory]]", "", "'''Vehicle'''", "* [[Tempest 1]]"],
                    ["* [[Avenger]]", "", "'''Effect'''", "* [[Protocol Failure]]"])
        self.assertEqual(th.order(text)[1], "skip-headerless")       # no index: left alone
        new, status = th.order(text, idx)
        self.assertEqual(status, "ordered")
        self.assertIn("'''Starship'''\n* [[Victory]]\n* [[Avenger]]", new)

    def test_known_cards_section(self):
        text = ("== Known cards ==\n\n" + page(["'''Effect'''", "* [[Protocol Failure]]"],
                                              ["'''Objective'''", "* [[Obj]]"]).split("== Decklist ==\n\n")[1])
        new, status = th.order(text)
        self.assertEqual(status, "ordered")
        self.assertEqual(heads(new), ["Objective", "Effect"])

    def test_generator_balance_columns_puts_objective_first(self):
        import decklist_outside as do
        left, right = do.balance_columns("'''Mission'''\n* [[M]]\n\n'''Character'''\n* [[C1]]\n* [[C2]]",
                                         "'''Objective'''\n* [[O]]\n\n'''Effect'''\n* [[E]]")
        self.assertEqual(heads(left + "\n" + right), ["Objective", "Character", "Effect", "Mission"])

    def test_order_key(self):
        import decklist_outside as do
        names = ["Weapon", "Not identified", "Mission", "Objectives", "Admiral's Order", "Character", "Unknown"]
        self.assertEqual(sorted(names, key=do.heading_order_key),
                         ["Objectives", "Admiral's Order", "Character", "Mission", "Weapon", "Not identified",
                          "Unknown"])


class Labels(unittest.TestCase):
    P = {"Mara Jade With Lightsaber": "Mara Jade With Lightsaber", "Tatooine (Light) (Coruscant)": "Tatooine",
         "Masterful Move & •Endor Occupation": "Masterful Move & •Endor Occupation",
         "Senator Padmé Amidala": "Senator Padmé Amidala", "Breached Defenses & •Molator": "Breached Defenses & •Molator",
         "Threepio With His Parts Showing": "Threepio With His Parts Showing"}
    I = CardIndex({"cards": {k: {"type": "Character", "side": "Light"} for k in P}, "redirects": {}})

    def test_fixes_case_qualifier_and_star_only(self):
        text = page(["'''Character'''", "* [[Mara Jade With Lightsaber|Mara Jade with Lightsaber]]",
                     "* {{CardLink|Tatooine (Light) (Coruscant)|Cor-L-tatooine.gif}}",
                     "* {{CardLink|Masterful Move & •Endor Occupation|x.gif|label=Masterful Move & *Endor Occupation}}",
                     "* [[Breached Defenses & •Molator|Breached Defenses & Molator]]",
                     "* [[Senator Padmé Amidala|Senator Padmé Amidala (V)]]",
                     "* [[Threepio With His Parts Showing|Threepio With His Parts Showing (AI)]]"], [], "Light")
        new, changes, listed = th.fix_labels(text, self.I, self.P)
        self.assertIn("* [[Mara Jade With Lightsaber]]", new)
        self.assertIn("{{CardLink|Tatooine (Light) (Coruscant)|Cor-L-tatooine.gif|label=Tatooine}}", new)
        self.assertIn("label=Masterful Move & Endor Occupation}}", new)
        self.assertIn("* [[Breached Defenses & •Molator|Breached Defenses & Molator]]", new)   # dots dropped: fine
        self.assertEqual(len(changes), 3)
        # (V) / (AI) shown for a page without it: the link may be the wrong version, so only listed
        self.assertEqual(sorted(k for k, *_ in listed), ["list-ai", "list-v"])
        self.assertEqual(th.fix_labels(new, self.I, self.P)[1], [])


if __name__ == "__main__":
    unittest.main()

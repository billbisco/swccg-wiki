"""work#1501: a decklist links only card pages of its own side."""
import sys
import types
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))

import decklist_lint  # noqa: E402
from decklist_card_index import CardIndex  # noqa: E402
from decklist_lint import deck_side, lint_decklist  # noqa: E402

IDX = CardIndex({"cards": {
    "Kiffex": {"type": "Location", "side": "Dark"},
    "Kiffex (Jabba's Palace)": {"type": "Location", "side": "Light"},
    "Corellia": {"type": "Location", "side": "Light"},
    "Hidden Base / Systems Will Slip Through Your Fingers": {"type": "Objective", "side": "Light"},
    "Jabba's Palace: Audience Chamber": {"type": "Location", "side": "Light"},
    "Jabba's Palace: Audience Chamber (Dark)": {"type": "Location", "side": "Dark"},
}, "redirects": {"Kiffex (A New Hope)": "Kiffex"}})


def page(lines, side="Light"):
    deck = "\n".join(lines)
    return (f"== Deck info ==\n* '''Side:''' [[{side}]]\n\n== Decklist ==\n"
            '{| class="wikitable" style="width:100%;"\n|-\n| style="width:50%; vertical-align:top;" |\n'
            f"'''Location'''\n{deck}\n|}}\n\n[[Category:{side} Side decks]]\n")


class WrongSide(unittest.TestCase):
    def setUp(self):
        self.old = decklist_lint._INDEX
        decklist_lint.set_index(IDX)

    def tearDown(self):
        decklist_lint.set_index(self.old)

    def warn(self, text, title):
        return [w for w in lint_decklist(text, title) if w.startswith("WRONG-SIDE")]

    def test_light_deck_dark_kiffex(self):
        w = self.warn(page(["* 2x [[Kiffex]]", "* [[Corellia]]"]), "2009 Worlds Day 2 X LS Hidden Base")
        self.assertEqual(len(w), 1)
        self.assertIn("Kiffex links Kiffex, a Dark Side card, on a Light Side deck", w[0])

    def test_cardlink_and_redirect(self):
        w = self.warn(page(["* {{CardLink|Kiffex (A New Hope)|ANH-D-kiffex.gif|label=Kiffex}}"]), "X LS Y")
        self.assertEqual(len(w), 1)

    def test_fixed_page_is_clean(self):
        fixed = page(["* 2x {{CardLink|Kiffex (Jabba's Palace)|JP-L-kiffex.gif|label=Kiffex}}", "* [[Corellia]]"])
        self.assertEqual(self.warn(fixed, "2009 Worlds Day 2 X LS Hidden Base"), [])

    def test_dark_deck(self):
        bad = page(["* [[Jabba's Palace: Audience Chamber]]"], "Dark")
        good = page(["* [[Jabba's Palace: Audience Chamber (Dark)|Jabba's Palace: Audience Chamber]]"], "Dark")
        self.assertEqual(len(self.warn(bad, "X DS Y")), 1)
        self.assertEqual(self.warn(good, "X DS Y"), [])

    def test_deck_side_needs_agreement(self):
        self.assertEqual(deck_side(page([]), "X LS Y"), "Light")
        self.assertIsNone(deck_side(page([]), "X DS Y"))  # Side line Light, title DS: unclear, no warning
        self.assertEqual(self.warn(page(["* [[Kiffex]]"]), "X DS Y"), [])

    def test_index_side_of(self):
        self.assertEqual(IDX.side_of("Kiffex (A New Hope)"), "Dark")
        self.assertIsNone(IDX.side_of("Not A Card"))


class EuroLookupDest(unittest.TestCase):
    """generate_2026_euro.lookup_dest (also used by the 2019-2024 generators) drops other-side pages."""

    def setUp(self):
        ug = types.ModuleType("update_gempc_start_fields")
        ug.strip_u = lambda d: d.replace("•", "")
        ug.dest_has_v = lambda d: "(V)" in d
        ug.dest_for_card = lambda bare, *a: bare if bare in ("Kiffex", "Jabba's Palace: Audience Chamber") else None
        sys.modules["update_gempc_start_fields"] = ug
        sys.modules.pop("generate_2026_euro", None)
        import generate_2026_euro as ge
        ge._SIDE_INDEX = IDX
        self.ge = ge

    def tearDown(self):
        sys.modules.pop("generate_2026_euro", None)
        sys.modules.pop("update_gempc_start_fields", None)

    def test_kiffex_light(self):
        dests = ["Kiffex", "Kiffex (Jabba's Palace)", "Corellia"]
        self.assertEqual(self.ge.lookup_dest("Kiffex", dests, {}, {}, "Light"), "Kiffex (Jabba's Palace)")
        self.assertEqual(self.ge.lookup_dest("Kiffex", dests, {}, {}, "Dark"), "Kiffex")

    def test_audience_chamber_dark(self):
        dests = ["Jabba's Palace: Audience Chamber", "Jabba's Palace: Audience Chamber (Dark)"]
        self.assertEqual(self.ge.lookup_dest("Jabba's Palace: Audience Chamber", dests, {}, {}, "Dark"),
                         "Jabba's Palace: Audience Chamber (Dark)")
        self.assertEqual(self.ge.lookup_dest("Jabba's Palace: Audience Chamber", dests, {}, {}, "Light"),
                         "Jabba's Palace: Audience Chamber")


if __name__ == "__main__":
    unittest.main()

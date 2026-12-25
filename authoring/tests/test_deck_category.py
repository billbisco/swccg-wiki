"""work#1474: a deck page is in Category:Decklists and not in Category:Tournaments."""
import re
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))

from decklist_lint import lint_decklist  # noqa: E402

DECK = ("== Decklist ==\n{| class=\"wikitable\" style=\"width:100%;\"\n|-\n| style=\"width:50%; vertical-align:top;\" |\n"
        "'''Location'''\n* 1x [[Endor]]\n|}\n\n[[Category:Decklists]]\n")


class DeckCategory(unittest.TestCase):
    def warn(self, text):
        return [w for w in lint_decklist(text, "2025 Test A B LS X") if w.startswith("DECK-CATEGORY")]

    def test_both_categories_warn(self):
        self.assertEqual(1, len(self.warn(DECK + "[[Category:Tournaments]]\n")))

    def test_decklists_only_is_fine(self):
        self.assertEqual([], self.warn(DECK))

    def test_no_generator_writes_both(self):
        both = []
        for f in sorted([*HERE.glob("*.py"), *HERE.glob("worlds-2026/*.py"), *HERE.glob("typed-0206/*.py")]):
            for block in re.findall(r"(?:\[\[Category:[^\]\n]*\]\]\n)+", f.read_text(encoding="utf-8")):
                if "Category:Decklists" in block and "Category:Tournaments" in block:
                    both.append(f.name)
        self.assertEqual([], both)


if __name__ == "__main__":
    unittest.main()

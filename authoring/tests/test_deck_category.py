"""work#1474: a deck page is in Category:Decklists only, an event page in Category:Tournaments only."""
import ast
import re
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))

from decklist_lint import lint_decklist  # noqa: E402

DECK = ("== Decklist ==\n{| class=\"wikitable\" style=\"width:100%;\"\n|-\n| style=\"width:50%; vertical-align:top;\" |\n"
        "'''Location'''\n* 1x [[Endor]]\n|}\n\n[[Category:Decklists]]\n")
EVENT = ("'''2002 Test Open''' was a constructed Star Wars CCG tournament.\n\n* '''Dates:''' May 2002\n\n"
         "== Published lists ==\n{| class=\"wikitable\"\n|}\n\n[[Category:Tournaments]]\n[[Category:2002]]\n")


def templates(source):
    """Every page text in a program: its string literals, with {...} for the fields of an f-string."""
    inside = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.JoinedStr):
            inside.update(id(v) for v in node.values)
            yield node.lineno, "".join(v.value if isinstance(v, ast.Constant) else "{}" for v in node.values)
        elif isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in inside:
            yield node.lineno, node.value


def kind(text):
    """deck: the page has a card list. event: it gives dates or published lists of an event, and no card list."""
    if re.search(r"^== *Decklist *==", text, re.M):
        return "deck"
    if re.search(r"^== *(Published lists|Decklists|Results|Standings)\b|^\* '''(Dates?|Winner):'''", text, re.M):
        return "event"
    return None


def wrong(text):
    k = kind(text)
    if k == "deck" and "[[Category:Tournaments" in text:
        return "a deck page is not in Category:Tournaments"
    if k == "event" and "[[Category:Decklists" in text:
        return "an event page is not in Category:Decklists"
    if k == "event" and "[[Category:20" in text and "[[Category:Tournaments" not in text:
        return "an event page is in Category:Tournaments"
    return None


class DeckCategory(unittest.TestCase):
    def warn(self, text):
        return [w for w in lint_decklist(text, "2025 Test A B LS X") if w.startswith("DECK-CATEGORY")]

    def test_both_categories_warn(self):
        self.assertEqual(1, len(self.warn(DECK + "[[Category:Tournaments]]\n")))

    def test_decklists_only_is_fine(self):
        self.assertEqual([], self.warn(DECK))

    def test_event_page_is_not_a_deck_for_the_lint(self):
        self.assertEqual([], self.warn(EVENT + "[[Category:Decklists]]\n"))

    def test_kinds(self):
        self.assertEqual(("deck", "event"), (kind(DECK), kind(EVENT)))
        self.assertIsNone(wrong(DECK))
        self.assertIsNone(wrong(EVENT))
        self.assertIsNotNone(wrong(DECK + "[[Category:Tournaments]]\n"))
        self.assertIsNotNone(wrong(EVENT + "[[Category:Decklists]]\n"))
        self.assertIsNotNone(wrong(EVENT.replace("[[Category:Tournaments]]\n", "")))

    def test_generators(self):
        bad, seen = [], {"deck": 0, "event": 0}
        for f in sorted([*HERE.glob("*.py"), *HERE.glob("worlds-2026/*.py"), *HERE.glob("typed-0206/*.py")]):
            for line, text in templates(f.read_text(encoding="utf-8")):
                if "[[Category:Decklists" not in text and "[[Category:Tournaments" not in text:
                    continue
                if kind(text):
                    seen[kind(text)] += 1
                if wrong(text):
                    bad.append(f"{f.name}:{line} {wrong(text)}")
        self.assertEqual([], bad)
        self.assertGreater(min(seen.values()), 10, seen)


if __name__ == "__main__":
    unittest.main()

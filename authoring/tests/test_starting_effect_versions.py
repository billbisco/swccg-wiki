"""swccg-guild/work#1526: starting-Effect version vs event date / cards under it."""
import os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import starting_effect_versions as sev
from decklist_lint import lint_decklist

KD = "Knowledge And Defense (V) (Virtual Block 4)"
KD15 = KD + " (PC Errata 2013 Master List slip)"


def page(link, n, year="2014"):
    under = "\n".join("* {{CardLink|Shield %d|x.gif}}" % i for i in range(n))
    return ("'''X''' was played at [[E]].\n\n== Deck info ==\n\n* '''Format:''' [[Premiere - Virtual Block 9.1]]\n\n"
            "== Decklist ==\n\n'''Effect'''\n* {{CardLink|%s|a.gif|label=Knowledge And Defense (V)}}\n\n"
            "=== Outside the deck (not part of the 60) ===\n'''Under the Starting Effect''' (%d)\n%s\n\n"
            "== Sources ==\n\n[[Category:%s]]\n" % (link, n, under, year))


class T(unittest.TestCase):
    def test_in_force(self):
        self.assertEqual(sev.in_force("Knowledge And Defense (V)", "2013-04-05")[0], KD)
        self.assertEqual(sev.in_force("Knowledge And Defense (V)", "2013-04-06")[0], KD15)   # work#1542
        self.assertEqual(sev.in_force("Knowledge And Defense (V)", "2013-04-27")[0], KD15)
        self.assertEqual(sev.in_force("Anger, Fear, Aggression (V)", "2014")[1], 15)
        self.assertIsNone(sev.in_force("Knowledge And Defense (V)", "2013"))      # year alone cannot decide
        self.assertIsNone(sev.in_force("Knowledge And Defense (V)", ""))

    def test_version_warning(self):
        w = sev.check(page(KD, 15), "2014-08-21")
        self.assertTrue(any(x.startswith("STARTING-EFFECT-VERSION") and KD15 in x for x in w))
        self.assertFalse(any(x.startswith("STARTING-EFFECT-COUNT") for x in w) and False)
        self.assertEqual(sev.check(page(KD15, 15), "2014-08-21"), [])
        self.assertEqual(sev.check(page(KD, 12, "2012"), "2012-06-08"), [])

    def test_count_warning(self):
        w = sev.check(page(KD, 13, "2012"), "2012-06-08")
        self.assertEqual([x.split()[0] for x in w], ["STARTING-EFFECT-COUNT"])
        w = sev.check(page(KD15, 16), "2014-01-24")
        self.assertEqual([x.split()[0] for x in w], ["STARTING-EFFECT-COUNT"])

    def test_lint_hook(self):
        w = lint_decklist(page(KD, 15), "2014 Worlds Day 2 X DS Y", "2014-08-21")
        self.assertTrue(any(x.startswith("STARTING-EFFECT-VERSION") for x in w))
        w = lint_decklist(page(KD, 15), "2014 Worlds Day 2 X DS Y")             # year fallback
        self.assertTrue(any(x.startswith("STARTING-EFFECT-VERSION") for x in w))


if __name__ == "__main__":
    unittest.main()

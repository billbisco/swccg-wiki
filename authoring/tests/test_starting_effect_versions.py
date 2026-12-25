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


class Modern1544(unittest.TestCase):
    """swccg-guild/work#1544: Virtual Modern K&D (V) / AFA (V): Set 0, 16 Nov 2016 errata, 31 Jul 2022 Remastered."""
    KD0, KD16, KDR = "Knowledge And Defense (V)", "Knowledge And Defense (V) (PC Errata 2016 errata post)", \
        "Knowledge And Defense (V) (Remastered)"

    def test_in_force(self):
        f = "Knowledge And Defense (V) (Modern)"
        self.assertEqual(sev.in_force(f, "2014-08-21")[0], self.KD0)   # Reset Beta, before Set 0's release
        self.assertEqual(sev.in_force(f, "2016-11-15")[0], self.KD0)
        self.assertEqual(sev.in_force(f, "2016-11-16")[0], self.KD16)
        self.assertEqual(sev.in_force(f, "2022-07-23")[0], self.KD16)
        self.assertEqual(sev.in_force(f, "2022-08-13")[0], self.KDR)
        self.assertIsNone(sev.in_force(f, "2016"))
        self.assertEqual(sev.in_force("Anger, Fear, Aggression (V) (Modern)", "2019")[0],
                         "Anger, Fear, Aggression (V) (PC Errata 2016 errata post)")

    def test_warnings(self):
        w = sev.check(page(self.KD0, 20, "2019"), "2019-08-02")
        self.assertEqual([x.split()[0] for x in w], ["STARTING-EFFECT-VERSION", "STARTING-EFFECT-COUNT"])
        self.assertIn(self.KD16, w[0])
        self.assertEqual(sev.check(page(self.KD16, 20, "2019"), "2019-08-02"), [])   # no count limit after 2016
        self.assertEqual(sev.check(page(self.KDR, 20, "2024"), "2024-04-01"), [])
        w = sev.check(page(self.KDR, 15, "2014"), "2014-09-12")                      # Reset Beta deck
        self.assertTrue(w and self.KD0 + " (up to 15" in w[0])

    def test_event_dates_file(self):
        import decklist_event_dates as ded
        d = ded.load()
        self.assertGreater(len(d), 12000)
        self.assertEqual(d.get("2014 Worlds Reset Beta Keith Brown DS No Money, No Parts, No Deal!"), "2014-08-21")
        self.assertEqual(ded.parse_range("30 May – 1 June 2015"), ("2015-05-30", "2015-06-01"))
        self.assertEqual(ded.parse_range("December 2, 2017"), ("2017-12-02", "2017-12-02"))


if __name__ == "__main__":
    unittest.main()

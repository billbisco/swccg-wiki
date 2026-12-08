"""Tests for version_after_event.py (swccg-guild/work#1544)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import version_after_event as V  # noqa: E402


def row(title, lo, hi=None, by=False, side="Dark", typ="Effect", fam="F", line="M"):
    return [title, side, typ, fam, lo, hi or lo, by, f"test {lo}", line, False]


VS = V.Versions({
    "X (V)": row("X (V)", "2014-09-24"),
    "X (V) (PC Errata 2017 slip)": row("X (V)", "2017-05-31"),
    "X (V) (PC Errata 2022 card)": row("X (V)", "2022-07-31"),
    "X (V) (PC Errata 2023 card)": row("X (V)", "2015-01-01", "2023-01-03", by=True),
    "X (V) (ALT)": row("X (V)", "2015-02-01"),
    "X (V) (Virtual Block 4)": row("X (V)", "2009-12-07", line="L"),
    "X (Defensive Shield)": row("X (V)", "2014-09-24", typ="Defensive Shield"),
    "Y": row("Y", "1998-11-01", "1998-11-30", line="D", fam="G"),
    "Y (PC 2022 D-E1 card)": row("Y!", "2022-12-23", line="D", fam="G"),
    "Z (Coruscant)": row("Z", "2001-08-08", line="D", fam="Z2"),
    "Z": row("Z", "1998-11-01", "1998-11-30", line="D", fam="Z1"),
})


class Interval(unittest.TestCase):
    def test_forms(self):
        self.assertEqual(V.interval("7–9 December 1996 (Swiss Saturday 7 December)"), ("1996-12-07", "1996-12-09"))
        self.assertEqual(V.interval("31 October – 3 November 2002"), ("2002-10-31", "2002-11-03"))
        self.assertEqual(V.interval("August 1997"), ("1997-08-01", "1997-08-31"))
        self.assertEqual(V.interval("2001 (before 16 April)"), ("2001-01-01", "2001-04-16"))
        self.assertEqual(V.interval("November 2021 – 26 January 2022"), ("2021-11-01", "2022-01-26"))
        self.assertEqual(V.interval("None", "2025"), ("2025-01-01", "2025-12-31"))
        self.assertEqual(V.interval("by 8 July 2018"), ("2018-07-08", "2018-07-08"))
        self.assertTrue(V.is_by("by 8 July 2018"))

    def test_title_year_and_line(self):
        self.assertEqual(V.title_year("A (PC Errata 2022-01 card)"), "2022")
        self.assertEqual(V.title_year("A (V) (Virtual Set 6: City In The Clouds) (Remastered 2006)"), "2006")
        self.assertIsNone(V.title_year("A (V) (Virtual Set 0, Original)"))
        self.assertEqual(V.line("Virtual Block 4"), "L")
        self.assertEqual(V.line("Virtual Set 6: City In The Clouds"), "O")
        self.assertEqual(V.line("Virtual Set 6"), "M")
        self.assertEqual(V.line("Special Edition"), "D")


class Check(unittest.TestCase):
    def test_in_force_is_ok(self):
        self.assertEqual(VS.check("X (V) (PC Errata 2017 slip)", ("2018-01-05", "2018-01-07"))[0], "ok")

    def test_move_to_latest_dated_by_event(self):
        r = VS.check("X (V) (PC Errata 2022 card)", ("2018-01-05", "2018-01-07"))
        self.assertEqual(r[:2], ("move", "X (V) (PC Errata 2017 slip)"))   # never ALT, the Shield or the Legacy card

    def test_by_date_after_event_is_not_provable(self):
        # 'by 3 January 2023' with a 2015 floor: may predate a 2016 event -> not flagged
        self.assertEqual(VS.check("X (V) (PC Errata 2023 card)", ("2016-01-05", "2016-01-07"))[0], "undecided")
        found, _ = V.deck_findings("== Deck info ==\n* [[X (V) (PC Errata 2023 card)]]\n", given="2016-01-05", vs=VS)
        self.assertEqual(found, [])

    def test_title_punctuation_same_family(self):
        self.assertEqual(VS.check("Y (PC 2022 D-E1 card)", ("2000-07-29", "2000-07-29"))[:2], ("move", "Y"))

    def test_other_family_only_card_of_that_title(self):
        self.assertEqual(VS.check("Z (Coruscant)", ("2000-07-29", "2000-07-29"))[:2], ("move-other-family", "Z"))

    def test_no_target(self):
        self.assertEqual(VS.check("X (V)", ("2014-08-21", "2014-08-24"))[0], "late-no-target")

    def test_event_overlap_undecided(self):
        self.assertEqual(VS.check("X (V) (PC Errata 2017 slip)", ("2017-05-30", "2017-06-01"))[0], "ok")
        self.assertEqual(VS.check("Y", ("1998-11-15", "1998-11-15"))[0], "undecided")


class Deck(unittest.TestCase):
    PAGE = ("== Deck info ==\n* '''Event:''' [[2018 Test Cup]]\n* '''Published:''' 3 March 2018\n\n== Decklist ==\n"
            "* {{CardLink|X (V) (PC Errata 2022 card)|x.gif|label=X (V)}}\n* [[Y]]\n\n== Notes ==\n[[X (V) (PC Errata 2022 card)]]\n")

    def test_interval_from_event_then_published(self):
        iv, how = V.deck_interval(self.PAGE, events={"2018 Test Cup": ["2018-01-05", "2018-01-07"]})
        self.assertEqual((iv, how), (("2018-01-05", "2018-01-07"), "event 2018 Test Cup"))
        iv, how = V.deck_interval(self.PAGE, events={})
        self.assertEqual(iv, ("2018-03-03", "2018-03-03"))
        self.assertEqual(V.deck_interval(self.PAGE, given="2018-02-01")[0], ("2018-02-01", "2018-02-01"))

    def test_lint_deck_part_only(self):
        old = V._VS
        V.set_versions(VS)
        try:
            w = V.lint(self.PAGE, given="2018-02-01")
        finally:
            V.set_versions(old)
        self.assertEqual(len(w), 1)
        self.assertIn("link X (V) (PC Errata 2017 slip)", w[0])


if __name__ == "__main__":
    unittest.main()

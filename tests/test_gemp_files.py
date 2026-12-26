"""authoring/decks/gemp_files.py: the parts that need no wiki and no GEMP."""
import sys, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "authoring"), str(ROOT / "authoring" / "decks")]
import gemp_files as F
import gemp_importable as gi
from gemp_backfill import arch_of, field

PAGE = """'''2010 Worlds Day 2 X''' was the Dark Side constructed list played by [[Nick Culpepper]] at [[2010 World Championship]] (Day 2).

== Deck info ==

* '''Starting Card:''' {{CardLink|Court Of The Vile Gangster / I Shall Enjoy Watching You Die|EJP.gif|label=Court}}
* '''Format:''' [[Premiere - Virtual Block 7.1]]
"""


class GempFiles(unittest.TestCase):
    def test_side_from_the_first_sentence_or_the_title(self):
        self.assertEqual(F.lead_side("2010 Worlds Day 2 X", PAGE), "Dark")
        self.assertEqual(F.lead_side("2010 Worlds Day 2 X LS Y", ""), "Light")
        self.assertIsNone(F.lead_side("2010 Worlds Day 2 X LS Y", PAGE))
        self.assertIsNone(F.lead_side("Decklists", "a catalog"))

    def test_deck_name(self):
        n = F.file_name("2010 Worlds Day 2 Nick Culpepper DS Court", PAGE, "Dark", gi, field, arch_of)
        self.assertEqual(n, "PVB7.1 Vile Culpepper DS 2010 Worlds")
        self.assertLessEqual(len(n), 40)
        for f, short in (("Premiere - Endor (from the card pool)", "PEndor"), ("Jawa Format", "Jawa"), ("Premiere - Original VS12", "POVS12")):
            page = PAGE.replace("Premiere - Virtual Block 7.1", f)
            self.assertEqual(F.file_name("2010 Worlds Day 2 Nick Culpepper DS Court", page, "Dark", gi, field, arch_of).split()[0], short)

    def test_an_uploaded_file_is_seen(self):
        self.assertTrue(F.UPLOADED.search("* '''GEMP Importable deck:''' [[Media:PANH X.txt |Download]]"))
        self.assertFalse(F.UPLOADED.search("* '''GEMP Importable deck:''' [[Media:|Download]]"))

    def test_originals_and_files_made_from_the_page(self):
        ours, plain = '<card blueprintId="1_1" horizontal="false" title="A"/>', '<card blueprintId="1_1" title="A"/>'
        old, new, later = "2026-10-01T00:00:00Z", "2026-12-20T00:00:00Z", "2027-02-01T00:00:00Z"
        kind = lambda text, *uploads: F.upload_kind(*self.noted(*uploads), text)
        self.assertEqual(kind(plain, (old, "GEMP import 2019-2021 tournament decks")), "original")
        self.assertEqual(kind(plain, (old, "GEMP import 2019-2021 tournament decks"), (new, "GEMP importable corrected: the id of the card")), "original")
        self.assertEqual(kind(plain, (old, "GEMP import 2025 Worlds"), (new, "Regenerate GEMP importable with blueprint 1_1")), "original")
        self.assertEqual(kind(ours, (old, "GEMP import from 2026 Retro Gempc Fixed.zip")), "original")
        self.assertEqual(kind(ours, (old, "GEMP import 2022-2024"), (new, "GEMP importable regenerated: errata"), (new, "One card corrected")), "made, original before")
        self.assertEqual(kind(ours, (old, "PC deck post"), (new, "regenerated"), (later, "Replace with the exact bytes of the official file")), "original")
        self.assertEqual(kind(ours, (old, "DeckTech batch 5")), "made")
        self.assertEqual(kind(ours, (later, "My deck")), "original")
        self.assertEqual(kind(ours, (later, "GEMP importable decklist (Holocron Claude)")), "made")

    def test_an_upload_with_shields_the_page_does_not_name_is_kept(self):
        card, shield = '<card blueprintId="%s"/>', '<cardOutsideDeck blueprintId="13_51"/>'
        self.assertTrue(F.more_cards(card % "1_1" + shield, card % "1_1"))
        self.assertTrue(F.more_cards(card % "1_1" * 2, card % "1_1"))
        self.assertFalse(F.more_cards(card % "1_1" + shield, card % "1_1o" + shield))

    @staticmethod
    def noted(*uploads):
        log = {"first": {}, "last": {}}
        for when, comment in uploads:
            F.note_upload(log, "X.txt", when, comment)
        return log["first"]["X.txt"], log["last"]["X.txt"]

    def test_hold_lists(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "hold.txt"
            f.write_text("12345   # one page\n^2001 Test Cup \n\n", "utf-8")
            ids, rx = F.read_hold(f, need=True)
            self.assertEqual(ids, {"12345"})
            self.assertTrue(rx[0].search("2001 Test Cup Someone DS X"))
            f.write_text("# nothing\n", "utf-8")
            self.assertRaises(SystemExit, F.read_hold, f, True)
            self.assertRaises(SystemExit, F.read_hold, Path(d) / "missing.txt", True)
        self.assertFalse(any(r.search("2010 Worlds Day 2 Nick Culpepper DS Court") for r in F.read_hold(ROOT / "authoring/decks/gemp_files_hold.txt")[1]))


if __name__ == "__main__":
    unittest.main()

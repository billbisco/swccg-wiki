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

    def test_uploaded_files_are_compared_and_exports_are_not(self):
        deck = lambda n: '<deck><card blueprintId="1_1" title="A"/>%s</deck>' % ('<card blueprintId="1_2" title="B"/>' * n)
        page = "* '''GEMP Importable deck:''' [[Media:%s |Download]]"
        with tempfile.TemporaryDirectory() as d:
            for n, xml in (("Same.txt", deck(1)), ("Old one.txt", deck(2)), ("Export.txt", deck(5)), ("Plain.txt", "1x Luke")):
                f, title = F.image_path(Path(d), n)
                self.assertEqual(title, n)
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_text(xml, "utf-8")
            decks = {str(i): ["Page %s" % n, 1, page % n] for i, n in enumerate(("Same.txt", "old_one.txt", "Export.txt", "Plain.txt", "Gone.txt"))}
            made, F.make = F.make, lambda *a: (deck(1), "x", "ok", {})
            try:
                rep, state = F.check_uploaded(decks, Path(d), {"Export.txt": "== Summary ==\n2025 Vegas/Morristown GEMP"}, None, {}, {}, None, None)
            finally:
                F.make = made
        self.assertEqual(state, {"same": 1, "differs": 1, "player's own export": 1, "not readable": 1, "no file": 1})
        self.assertEqual(sorted(r[3] for r in rep), ["uploaded: differs", "uploaded: no file", "uploaded: not readable"])
        self.assertIn("only in the file: 1x 1_2; only on the page: none", [r[6] for r in rep])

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

"""authoring/decks/gemp_files.py: the parts that need no wiki and no GEMP."""
import re, sys, tempfile, unittest
from pathlib import Path
from unittest import mock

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

    def test_an_original_gets_the_versions_of_its_page(self):
        import gemp_version as gv
        states = {"212_3": {"until": ""}, "212_3o": {"until": "2023-02-20"}}
        with mock.patch.object(gv, "class_of", lambda c: {"601_9": "200_47"}.get(c, c)), mock.patch.object(gv, "classes", lambda: states), \
                mock.patch.object(gv, "class_texts", lambda c, drop: words):
            words = ""
            self.assertEqual([F.printing(c) for c in ("200_47", "200_47o1", "200_47ai", "601_9", "2291_9", "12_BACK")],
                             ["200_47", "200_47", "200_47ai", "200_47", "1291_9", "12_BACK"])
            rows = [("Wokling (V)", "", "200_47o", "id", True), ("A", "", "1_1", "stand-in", False), ("Two texts", "", "3_7", "id", True), ("Two texts (old)", "", "3_7o", "id", True),
                    ("Not in GEMP", "", None, "", False), ("Another card", "", "5_5", "id", True)]
            v = F.page_versions(rows)
            self.assertEqual(v, {"200_47": "200_47o", "5_5": "5_5"})
            up = '<deck>\n<card blueprintId="200_47^" title="Wokling"/><card title="A" blueprintId="1_1o"/><card blueprintId="3_7"/><cardOutsideDeck blueprintId="200_47"/><cardOutsideDeck blueprintId="13_54"/></deck>'
            new = F.with_versions(up, v, "A -- deck")
            self.assertEqual(re.findall('blueprintId="(.*?)"', new), ["200_47o", "1_1o", "3_7", "200_47o", "13_54"])
            self.assertEqual(re.sub("<!--.*?-->|\\s", "", new), re.sub("\\s", "", up.replace("200_47^", "200_47o").replace("200_47\"", "200_47o\"")))
            self.assertIn("<!-- version: 200_47o for 200_47 -->", new)
            self.assertNotIn("--", re.sub("<!--|-->", "", new))
            self.assertIsNone(F.with_versions(new, v, "A -- deck"))   # nothing left to change
            self.assertIsNone(F.with_versions(up, {}, "A deck"))
            aurra = '<deck><card blueprintId="%s"/></deck>'
            self.assertIsNone(F.with_versions(aurra % "212_3", {"212_3": "212_3o"}, "2026 European Championship A"))
            self.assertIsNone(F.with_versions(aurra % "212_3", {"212_3": "212_3o"}, "2023 Worlds A"))
            self.assertIn('"212_3o"', F.with_versions(aurra % "212_3", {"212_3": "212_3o"}, "2022 Worlds A"))
            self.assertIn('"212_3"', F.with_versions(aurra % "212_3o", {"212_3": "212_3"}, "2026 European Championship A"))

    def test_the_day_an_older_text_was_replaced(self):
        import gemp_version as gv
        self.assertEqual(gv._until('TextState("x", LocalDate.of(2020, 3, 22), LocalDate.of(2023, 2, 20)));'), "2023-02-20")
        self.assertEqual(gv._until('TextState("x", LocalDate.of(2020, 3, 22), null));'), "")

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

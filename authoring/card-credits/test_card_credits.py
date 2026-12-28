"""python3 -m unittest authoring/card-credits/test_card_credits.py"""
import json, os, subprocess, sys, tempfile, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import dump_card_fields as dump, gen_card_credits as gen

IMG = "https://res.starwarsccg.org/cards/Virtual14-Dark/hires/x.png"
LABELS = {"cards": {"214_1": {"title": "•Darksaber", "image": IMG, "art_credit": "Image courtesy of New Name @ ArtStation"},
                    "214_2": {"title": "•Plain", "image": IMG}}}
CARDS = [{"t": "Darksaber", "f": {"set": "Virtual Set 14", "art_credit": "Image courtesy of [[Old Name]]<ref>x</ref>"}},
         {"t": "Darksaber (PC Errata 2022 card)", "f": {"set": "Virtual Set 14", "art_credit": "Image courtesy of New Name @ ArtStation"}},
         {"t": "Darksaber (Playtest)", "f": {"set": "Virtual Set 14", "art_credit": "Image approval pending"}}]
NAMES = {"lines": {"Image courtesy of New Name @ ArtStation": [["New Name", "Image"]], "Image courtesy of Old Name": [["Old Name", "Image"]]},
         "tools": {}, "see_also": {}, "person_page": {"New Name": "New Name"}}

class T(unittest.TestCase):
    def run_gen(self, names):
        d = tempfile.mkdtemp(); p = lambda n: os.path.join(d, n)
        for n, v in (("l", LABELS), ("n", names), ("p", {})): json.dump(v, open(p(n), "w"))
        open(p("c"), "w").write("".join(json.dumps(c) + "\n" for c in CARDS))
        r = subprocess.run([sys.executable, os.path.join(HERE, "gen_card_credits.py"), "--labels", p("l"), "--cards", p("c"), "--names", p("n"),
                            "--pages", p("p"), "--commit", "0" * 40, "--date", "2026-01-01", "-o", p("o")], capture_output=True, text=True)
        return r, open(p("o"), encoding="utf-8").read() if r.returncode == 0 else ""
    def test_rows_link_the_printing_that_carries_the_line(self):
        r, x = self.run_gen(NAMES); self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('* [[Darksaber (PC Errata 2022 card)|•Darksaber]] ([[Virtual Set 14]]) – Image: "Image courtesy of New Name @ ArtStation"', x)
        self.assertIn('* [[Darksaber|•Darksaber]] ([[Virtual Set 14]]) – Image: "Image courtesy of Old Name"', x)
        self.assertIn("Article: [[New Name]].", x); self.assertNotIn("pending", x)
        self.assertEqual(x, self.run_gen(NAMES)[1])
    def test_unknown_line_stops(self):
        n = {**NAMES, "lines": {k: v for k, v in NAMES["lines"].items() if "Old" not in k}}
        r, _ = self.run_gen(n); self.assertNotEqual(r.returncode, 0); self.assertIn("Old Name", r.stderr)
    def test_keys(self):
        self.assertEqual(gen.core("•Vaneé (ALT) (PC Errata 2022 card)"), gen.core("•Vanee (AI)"))
        self.assertTrue(gen.is_ai("Kit Fisto (Holo AI)")); self.assertFalse(gen.is_ai("Darksaber"))
        self.assertEqual(dump.fields("{{Card\n| set = Virtual Set 1\n| art_credit = \n}}"), {"set": "Virtual Set 1", "art_credit": ""})
if __name__ == "__main__": unittest.main()

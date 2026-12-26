"""authoring/decks/nightly_index.py: reading a card article, checking the finished index, putting it in place."""
import gzip, json, sys, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "authoring" / "decks")]
import nightly_index as N


def deck(i, **k):
    return dict({"id": i, "page": "Deck %d" % i, "players": [], "side": "Dark", "cards": [["Darth Vader", 1, "Character", None]], "outside": [], "complete": True, "year": 2001}, **k)


class NightlyIndex(unittest.TestCase):
    def write(self, d, decks):
        p = Path(d) / "decks.jsonl.gz"
        with gzip.open(p, "wt", encoding="utf-8") as f:
            f.writelines(json.dumps(x) + "\n" for x in decks)
        return p

    def test_card_fields(self):
        c = N.card_fields("{{Hatnote|x}}\n{{Card\n|title=•Vader\n|side=Dark\n|versions={{Card versions/Vader}}\n|lore=long\n}}\n")
        self.assertEqual(c, {"title": "•Vader", "side": "Dark", "versions": "{{Card versions/Vader}}"})
        self.assertIsNone(N.card_fields("no card here"))

    def test_a_good_index_passes(self):
        with tempfile.TemporaryDirectory() as d:
            decks = [deck(i, date=("2001", "2001-02", "2001-02-28", None)[i % 4]) for i in range(1, 1201)]
            self.assertEqual(N.check(self.write(d, decks), 1200, lambda i, t: False), 1200)

    def test_a_bad_index_is_not_installed(self):
        good = [deck(i) for i in range(1, 1201)]
        for decks, before, held in (
                (good[:1100], 1200, None),                            # lost decks
                (good[:500], 0, None),                                # far too few
                (good + [deck(5)], 1200, None),                       # a page number twice
                (good + [deck(9999, cards=[["X", "2", "Y", None]])], 1200, None),
                (good + [{"id": 9999, "page": "Half"}], 1200, None),
                (good + [deck(9999, date="2001-02-30")], 1200, None),
                (good + [deck(9999, date="2001-13")], 1200, None),
                ([deck(i, cards=[]) for i in range(1, 1201)], 1200, None),
                (good, 1200, "7")):                                   # a page on hold
            with tempfile.TemporaryDirectory() as d, self.assertRaises(SystemExit):
                N.check(self.write(d, decks), before, lambda i, t, h=held: i == h)

    def test_a_deck_with_a_nightly_file_is_opened_from_it(self):
        with tempfile.TemporaryDirectory() as d:
            p = self.write(d, [deck(1, gemp="Made.txt"), deck(2, gemp="Export é.txt"), deck(3, gemp=None)])
            f = Path(d) / "index"
            f.mkdir()
            (f / "1.json").write_text('{"1": ["Made", 1], "3": "Name"}', "utf-8")
            N.prefer_made(p, f)
            with gzip.open(p, "rt", encoding="utf-8") as g:
                self.assertEqual([json.loads(l)["gemp"] for l in g], [None, "Export é.txt", None])

    def test_install_replaces_in_one_move(self):
        with tempfile.TemporaryDirectory() as d:
            p, t = self.write(d, [deck(1)]), Path(d) / "gemp" / "wiki-decks" / "decks.jsonl.gz"
            N.install(p, t)
            N.install(p, t)
            self.assertEqual(p.read_bytes(), t.read_bytes())
            self.assertEqual([x.name for x in t.parent.iterdir()], ["decks.jsonl.gz"])


if __name__ == "__main__":
    unittest.main()

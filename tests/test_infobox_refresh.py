'''authoring/infobox_daily/refresh.py and the cards that are left out of the address check. No network, no server.'''
import json, os, sys, tempfile, unittest
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(REPO, 'authoring', d) for d in ('infobox_daily', 'card_links')]
import refresh as R, card_links as L
B = 'Template:Card group/data/D'
def bucket(cards): return '<includeonly>{{#switch:{{{page|}}}\n' + '\n'.join('|%s=x' % c for c in cards) + '\n|#default=\n}}</includeonly>'
def table(row, cls='card-group'): return '{| class="wikitable sortable %s"\n! Card\n|-\n| %s\n|}' % (cls, row)
class Refresh(unittest.TestCase):
    def test_only_what_differs(self):
        now = {B: (bucket('ab'), 1), 'Template:Card group/data/E': (bucket('e'), 2)}
        self.assertEqual(list(R.choose({B: bucket('abc'), 'Template:Card group/data/E': bucket('e') + '\n'}, now, 50)), [B])
    def test_a_new_page_is_written(self): self.assertEqual(list(R.choose({'Card:1_2': '#REDIRECT [[A]]'}, {}, 50)), ['Card:1_2'])
    def test_too_much_or_a_loss_stops_everything(self):
        with self.assertRaises(R.Stop): R.choose({B: bucket([str(i) for i in range(60)])}, {B: (bucket('a'), 1)}, 50)
        with self.assertRaises(R.Stop): R.choose({B: bucket('abcde')}, {B: (bucket('abcdefghi'), 1)}, 50)
        self.assertTrue(R.choose({B: bucket('abcdef')}, {B: (bucket('abcdefghi'), 1)}, 50))
    def test_only_the_table_of_an_article_changes(self):
        art = 'Words by a person.\n' + table('old') + '\nMore words.\n' + table('p', 'card-group-permanent')
        new = R.put_tables(art, {'card-group': table('new'), 'card-group-permanent': table('p', 'card-group-permanent')})
        self.assertEqual(new, art.replace('| old', '| new'))
        self.assertIsNone(R.put_tables('no table', {'card-group': table('new')})); self.assertIsNone(R.put_tables(art, {'card-group': table('new')}))
    def test_cards_that_are_not_open_yet(self):
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, 'src/gemp-swccg-server/src/main/resources/story'); ids = {'1_2', '599_1', '599_2', '501_3'}
            self.assertEqual(L.closed_ids(d, ids), set()); os.makedirs(f)
            def put(ready): json.dump({'ready': ready, 'x': [{'card': '599_2'}, {'card': '1_2'}]}, open(os.path.join(f, 'a.json'), 'w'))
            put(False); self.assertEqual(L.closed_ids(d, ids), {'599_1', '599_2'})
            put(True); self.assertEqual(L.closed_ids(d, ids), set())
if __name__ == '__main__': unittest.main()

import os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from era2 import pick_version, late
from planc import label
def card(page, rel=None, set_='Virtual Block 4', title='X (V)'):
    return {'page': page, 'released': rel, 'set': set_, 'title': title, 'side': 'Dark'}
class T(unittest.TestCase):
    def test_label(self):
        self.assertEqual(label('Luke Skywalker (V) (Virtual Block 1)'), 'Luke Skywalker (V)')
        self.assertEqual(label("Kiffex (Jabba's Palace)"), 'Kiffex')
        self.assertEqual(label('Simple Tricks And Nonsense (Virtual Shields)'), 'Simple Tricks And Nonsense (V)')
    def test_late(self):
        self.assertTrue(late(card('X (V) (Errata)')))
        self.assertTrue(late(card('X (V) (PC Errata 2013 card)')))
        self.assertFalse(late(card('X (V) (Virtual Block 4)')))
    def test_pick(self):
        b, e = card('X (V)', '7 December 2009'), card('X (V) (Errata)', '21 August 2012')
        self.assertIs(pick_version([b, e], '2013-01-24')[0], e)
        self.assertIs(pick_version([b, e], '2010-08-12')[0], b)
        u = card('X (V) (Errata 2)')
        self.assertIsNone(pick_version([b, e, u], '2013-01-24')[0])     # undated later version: never guess
if __name__ == '__main__':
    unittest.main()

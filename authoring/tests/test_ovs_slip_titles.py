"""The first slip of a few Virtual Original cards spells the title another way than GEMP does."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import gemp_outside as go  # noqa: E402


class SlipTitles(unittest.TestCase):
    def check(self, page, side, card_id):
        c = go.ovs_lookup(page, side)
        self.assertIsNotNone(c, page)
        self.assertEqual(c["cardId"], card_id, page)

    def test_first_slip_finds_the_card(self):
        self.check("IT-0 (V) (Virtual Set 3: Revolution) (Original)", "Dark", "1103_37")
        self.check("We're All Going To Be A Lot Thinner (V) (Virtual Set 2: Our Most Desperate Hour) (Original)", "Dark", "1102_50")
        self.check("Self Destruct Mechanism (V) (Virtual Set 4: Battle Of Hoth) (Original)", "Dark", "1104_46")

    def test_spelling_of_advance_preparation(self):
        for t in ("Advance Preparation", "Advanced Preparation"):
            self.check(t + " (V) (Virtual Set 3: Revolution) (Original)", "Light", "1103_2")

    def test_remastered_slip_is_unchanged(self):
        self.check("IT-O (Eyetee-Oh) (V) (Virtual Set 3: Revolution) (Remastered 2006)", "Dark", "1103_37")
        self.check("Self-Destruct Mechanism (V) (Virtual Set 4: Battle Of Hoth) (Remastered 2006)", "Dark", "1104_46")

    def test_only_in_its_own_set(self):
        self.assertIsNone(go.ovs_lookup("IT-0 (V) (Virtual Set 4: Battle Of Hoth) (Original)", "Dark"))


if __name__ == "__main__":
    unittest.main()

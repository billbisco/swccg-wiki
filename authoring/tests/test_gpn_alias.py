"""A posted name that is itself a card title stays that card (CZ-4 was read as CZ-3, a card of the other side)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import generate_gpn_decks as g  # noqa: E402


class OwnTitle(unittest.TestCase):
    def test_reported_cards(self):
        for posted, card in [("CZ-4", "CZ-4"), ("Leia, Rebel Princess", "Leia, Rebel Princess"),
                             ("Princess Organa", "Princess Organa"), ("Lord Maul", "Lord Maul"), ("Master Qui-Gon", "Master Qui-Gon"),
                             ("Off The Edge", "Off The Edge"), ("On The Edge", "On The Edge"), ("Tempest 1", "Tempest 1"),
                             ("Evacuate?", "Evacuate?"), ("Local Trouble", "Local Trouble"), ("collision", "Collision!"),
                             ("im on the leader", "I'm On The Leader"), ("Maul's Lightsaber", "Maul's Lightsaber"), ("Han (V)", "Han (V)")]:
            self.assertEqual(g.clean_name(posted).casefold(), card.casefold(), posted)

    def test_nicknames_still_work(self):
        for posted, card in [("Jabba", "Jabba The Hutt"), ("Dash", "Dash Rendar"), ("Veers", "General Veers"),
                             ("Its a trap", "It's A Trap!"), ("Vader w/ Saber", "Darth Vader With Lightsaber")]:
            self.assertEqual(g.clean_name(posted), card, posted)

    def test_no_alias_replaces_a_card_title(self):
        """Every alias key that is a card's own title resolves to a card of that title, on both sides."""
        bad = []
        for key in g.GPN_ALIAS:
            own = g.own_title(key)
            if own and g._title_key(g.clean_name(key)) not in (g._title_key(own), g._title_key(own.split(" / ")[0]), g._title_key(key)):
                bad.append((key, g.clean_name(key)))
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()

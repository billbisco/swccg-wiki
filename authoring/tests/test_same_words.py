"""A page that is a new picture with the words of an older text gets the id of that text.

"Rey (PC Errata 2022 card)" prints the words of 2016. The current text (204_9, 30 December 2024) comes within 0.96 of
them, so the importable carried the later text for a deck that linked the picture of 2022.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import gemp_map as gm  # noqa: E402
import gemp_version as gv  # noqa: E402
import regen_gemp_from_wiki as regen  # noqa: E402

pytestmark = pytest.mark.skipif(not gm.in_target("204_9o"), reason="set GEMP_FORK to a current swccg-gemp clone")

REST = ("Your total [[Battle destiny{{!}}battle destiny]] here is +1. Once per turn, may draw bottom card of your [[Force Pile]]. "
        "[[Immunity to attrition{{!}}Immune to attrition]] &lt; 3 (&lt; 6 if on Jakku).")
FIRST = "[Pilot] 3. When deployed, may take any card from [[Used Pile]] into hand; reshuffle. " + REST
CURRENT = "[Pilot] 3. Once per game, when deployed, may take any card into hand from [[Used Pile]]; reshuffle. " + REST
PAGE = """== Deck info ==
* '''Side:''' [[Light]]
* '''Format:''' [[Open]]

== Decklist ==
'''Characters'''
* 1x {{CardLink|Rey (PC Errata 2022 card)|x.png|label=Rey}}
"""


def rey(uid, text):
    f = {"title": "Rey", "side": "Light", "type": "Character", "set": "Virtual Set 4", "game_text": text}
    return f | ({"card_uid": uid} if uid else {})


@pytest.mark.parametrize("uid", ["204_9e1", "204_9", None])
def test_new_picture_with_the_first_words(uid):
    p = gv.pick("Rey (PC Errata 2022 card)", rey(uid, FIRST), "Light", "204_9")
    assert (p.card_id, p.own) == ("204_9o", True)


@pytest.mark.parametrize("uid", ["204_9", "204_9o", None])
def test_new_words_keep_the_current_id(uid):
    assert gv.pick("Rey (PC Errata 2024 E1 card)", rey(uid, CURRENT), "Light", "204_9").card_id == "204_9"


def test_words_of_no_state_keep_the_page_id():
    assert gv.pick("Rey", rey("204_9", CURRENT.replace("bottom card", "top card")), "Light", "204_9").card_id == "204_9"


def test_importable_carries_the_text_of_the_linked_picture():
    pages = {"Rey (PC Errata 2022 card)": ("Rey (PC Errata 2022 card)", rey("204_9e1", FIRST))}
    xml, omitted, err = regen.build(PAGE, regen.article_ids([], pages), pages)
    assert not err and not omitted
    assert re.findall(r'<card blueprintId="([^"]+)"', xml) == ["204_9o"]


def test_words_that_only_the_strict_reading_keeps():
    assert gv.norm("Take your card into hand.") == gv.norm("Take a card into hand.")
    assert gv.norm("Take your card into hand.", drop=False) != gv.norm("Take a card into hand.", drop=False)


def test_arrow_is_a_word():
    assert gv.norm("may ▼ Jabba", drop=False) == gv.norm("may [download] Jabba", drop=False)


def test_back_side_text_is_inherited():
    # Card204_032o1_BACK has no text of its own: it extends the back of the first printing
    front, both = sorted({len(t) for t in gv.class_texts("204_32o1")})
    assert both > front


def test_a_space_before_the_bracket_is_still_a_text():
    # Card209_043 writes setGameText ("..."): without it, the text of 2018 (2 Force) stood for the one of 2020 (1 Force)
    text = ("If Agents Of Black Sun on table, deploy on table. May use 1 Force to ▼ Imperial Square. Once per turn, if Emperor on Coruscant, may draw top card "
            "of [[Force Pile]] (if during your turn and you occupy three battlegrounds, opponent also loses 1 Force). [Immune to Alter]")
    f = {"title": "Shadows Of The Empire", "card_uid": "209_43e2", "side": "Dark", "type": "Effect", "set": "Virtual Set 9", "game_text": text}
    assert gv.pick("Shadows Of The Empire (PC Errata 2020 E card)", f, "Dark", None).card_id == "209_43"

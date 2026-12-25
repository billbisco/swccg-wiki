"""A text-state class without a "* Title:" header is still written by its own id.

Card203_013o (Planetary Defenses (V) as first published) names no title, so the class index lacks it. The importable
then carried 203_13, the current errata, for a deck page that links the first text.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import gemp_map as gm  # noqa: E402
import gemp_outside as go  # noqa: E402
import gemp_version as gv  # noqa: E402
import regen_gemp_from_wiki as regen  # noqa: E402

pytestmark = pytest.mark.skipif(not gm.in_target("203_13o"), reason="set GEMP_FORK to a current swccg-gemp clone")

FIRST = ("Plays on any site. This location may not be targeted by Proton Bombs. Unless Death Star: Docking Bay 327 on "
         "table, Commence Primary Ignition is canceled.")
CURRENT = FIRST.replace("Bombs. Unless", "Bombs. Cancels Program Trap here. Unless")
PAGE = """== Deck info ==
* '''Side:''' [[Light]]
* '''Format:''' [[Open]]

== Decklist ==
'''Interrupt'''
* 3x {{CardLink|Rebel Barrier|Premiere-L-rebelbarrier.gif}}

=== Outside the deck (not part of the 60) ===
'''Under the Starting Effect'''
* {{CardLink|Planetary Defenses (V)|VD-L-planetarydefenses-2018-07-08.gif}}
"""


def fields(uid, text):
    return {"title": "Planetary Defenses (V)", "card_uid": uid, "side": "Light", "type": "Defensive Shield",
            "set": "Virtual Set D", "game_text": text}


def outside_ids(uid, text):
    pages = {"Planetary Defenses (V)": ("Planetary Defenses (V)", fields(uid, text))}
    xml, omitted, err = regen.build(PAGE, regen.article_ids([], pages), pages)
    assert not err and not omitted
    return re.findall(r'<cardOutsideDeck blueprintId="([^"]+)"', xml)


def test_first_text_is_written():
    assert outside_ids("203_13o", FIRST) == ["203_13o"]


def test_current_text_keeps_the_bare_id():
    assert outside_ids("203_13", CURRENT) == ["203_13"]


def test_state_is_a_shield_with_the_bare_cards_title():
    c = go.card_by_id("203_13o", "Light", "x")
    assert c["cardId"] == "203_13o" and go.is_shield(c)
    assert c["title"] == go.card_by_id("203_13", "Light", "x")["title"]


def test_every_text_state_class_loads():
    ids = [i for i in gv.classes() if gm.is_text_state(i) and gm.in_target(i)]
    assert ids and [i for i in ids if not go.card_by_id(i, "Light", "x")] == []


def test_unknown_state_is_not_invented():
    assert go.card_by_id("203_13o9", "Light", "x") is None

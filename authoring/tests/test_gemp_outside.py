"""swccg-guild/work#1486: GEMP importables keep the 60 in <card> and everything outside the deck in <cardOutsideDeck>.

Covers the three page layouts (in-table Defensive Shield block, == Defensive Shields == section, #1415
=== Outside the deck === format), shields resolved to their Defensive Shield blueprint (not the same-title Effect),
non-shield cards under the Starting Effect, Hidden Base systems, and a shield played inside the 60 (decision C).
"""
from __future__ import annotations

import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import gemp_importable as gi  # noqa: E402
import gemp_map as gm  # noqa: E402
import gemp_outside as go  # noqa: E402
import regen_gemp_from_wiki as regen  # noqa: E402

# The card data must be a current swccg-gemp clone (GEMP_FORK): the authoring/gemp-data snapshot predates the shields.
pytestmark = pytest.mark.skipif(not gm.FORK.exists(), reason="set GEMP_FORK to a swccg-gemp clone")

OLD_BLOCK = """== Deck info ==
* '''Side:''' [[Dark Side|Dark]]
* '''Format:''' [[Open]]

== Decklist ==

{| class="wikitable"
|-
| style="width:50%;" |
'''Effect'''
* {{CardLink|Death Star Sentry|Premiere-D-deathstarsentry.gif}}

'''Interrupt'''
* 2x {{CardLink|Imperial Barrier|Premiere-D-imperialbarrier.gif}}
| style="width:50%;" |
'''Defensive Shield'''
* {{CardLink|Death Star Sentry (V)|Premiere-D-deathstarsentry.gif}}
* {{CardLink|Secret Plans|SE-D-secretplans.gif}}
* {{CardLink|Allegations Of Corruption|Cor-D-allegationsofcorruption.gif}}
|}

== Scan ==
* {{CardLink|Fanfare|Tat-D-fanfare.gif}}
"""

SECTION = """== Deck info ==
* '''Side:''' [[Dark]]

== Decklist ==
'''Interrupt'''
* 3x {{CardLink|Imperial Barrier|Premiere-D-imperialbarrier.gif}}

== Defensive Shields ==
* {{CardLink|Allegations Of Corruption|Cor-D-allegationsofcorruption.gif}}
* {{CardLink|Battle Order|Endor-D-battleorder.gif}}

== See also ==
* [[Imperial Barrier]]
"""

NEW_FORMAT = """== Deck info ==
* '''Side:''' [[Light Side|Light]]

== Decklist ==
{| class="wikitable"
|-
|
'''Objective'''
* {{CardLink|Hidden Base / Systems Will Slip Through Your Fingers|SE-L-hiddenbase.gif}}

'''Defensive Shield'''
* {{CardLink|Aim High|Ref3-L-aimhigh.gif}}
|}

=== Outside the deck ===
''Cards outside the deck do not count toward the 60-card deck.''

'''Under the Starting Effect'''
* {{CardLink|Wise Advice|Ref3-L-wiseadvice.gif}}
* 2x {{CardLink|Houjix|Ref2-L-houjix.gif}}

'''Other cards outside the deck'''

'''Hidden Base systems'''
* {{CardLink|Kiffex|JP-L-kiffex.gif}}
* {{CardLink|Kessel|Premiere-L-kessel.gif}}

== Scan ==
"""


def tags(xml: str) -> list[tuple[str, str]]:
    root = ET.fromstring(xml.encode("utf-8"))
    return [(e.tag, e.get("blueprintId")) for e in root]


def test_split_old_in_table_block():
    p = go.split_decklist(OLD_BLOCK)
    assert p.deck_qty == 3 and p.outside_qty == 3
    assert {r.group for r in p.outside} == {"shield"}
    assert "shield-block" in p.layout
    assert [r.title for r in p.deck] == ["Death Star Sentry", "Imperial Barrier"]  # Scan section ignored


def test_split_shield_section():
    p = go.split_decklist(SECTION)
    assert p.deck_qty == 3 and p.outside_qty == 2
    assert [r.title for r in p.outside] == ["Allegations Of Corruption", "Battle Order"]
    assert "shield-section" in p.layout


def test_split_new_format_groups_and_shield_in_60():
    p = go.split_decklist(NEW_FORMAT)
    assert [(r.title, r.group) for r in p.deck] == [
        ("Hidden Base / Systems Will Slip Through Your Fingers", "deck"),
        ("Aim High", "deck"),  # decision C: a shield the player put in the 60 stays there
    ]
    assert [(r.title, r.qty, r.group) for r in p.outside] == [
        ("Wise Advice", 1, "under"),
        ("Houjix", 2, "under"),
        ("Kiffex", 1, "other"),
        ("Kessel", 1, "other"),
    ]
    assert p.outside[2].label == "Hidden Base systems"


def test_shields_get_shield_blueprints_not_same_title_effects():
    xml, omitted, err = regen.build(OLD_BLOCK, {})
    assert not err and not omitted
    t = tags(xml)
    deck = [i for g, i in t if g == "card"]
    out = [i for g, i in t if g == "cardOutsideDeck"]
    assert deck.count("1_213") == 1  # the Premiere Effect in the deck part
    assert len(deck) == 3 and len(out) == 3
    assert "13_86" in out and "13_52" in out  # Secret Plans / Allegations Of Corruption, Reflections III shields
    assert "7_240" not in out and "12_128" not in out  # never the same-title Effects
    for c in out:
        assert go.is_shield(go.card_by_id(c, "Dark", ""))
    # tags are ordered: all <card> first, then <cardOutsideDeck>
    assert [g for g, _ in t] == ["card"] * 3 + ["cardOutsideDeck"] * 3


def test_article_gemp_id_wins_for_virtual_shield():
    if not gm.alias_target("1200_17"):
        pytest.skip("needs a swccg-gemp clone (GEMP_FORK) with blueprintMapping.txt")
    xml, _, _ = regen.build(OLD_BLOCK, {"Death Star Sentry (V)": "1200_17"})
    assert ("cardOutsideDeck", "1200_17") in tags(xml)


def test_section_layout_emits_outside():
    xml, omitted, err = regen.build(SECTION, {})
    t = tags(xml)
    assert [i for g, i in t if g == "card"] == ["1_105"] * 3 or len([1 for g, _ in t if g == "card"]) == 3
    assert sorted(i for g, i in t if g == "cardOutsideDeck") == sorted(["13_52", "13_54"])


def test_new_format_non_shields_and_systems_go_outside():
    xml, omitted, err = regen.build(NEW_FORMAT, {})
    assert not err, err
    t = tags(xml)
    deck = [i for g, i in t if g == "card"]
    out = [i for g, i in t if g == "cardOutsideDeck"]
    assert len(deck) == 2 and len(out) == 5
    aim = go.card_by_id(deck[1], "Light", "")
    assert go.is_shield(aim)  # Aim High in the 60 is the Reflections III shield 13_4
    titles = [gm.db_title(i) or go.card_by_id(i, "Light", "")["title"] for i in out]
    assert titles.count("Houjix") == 2  # a non-shield under the Starting Effect
    assert "Kiffex" in titles and "Kessel" in titles  # Hidden Base systems
    for i in out:
        assert (go.card_by_id(i, "Light", "")["side"] or "").upper() == "LIGHT"


def test_gemp_importable_xml_for_outside_rows():
    rows, outside = gi.split_rows(OLD_BLOCK)
    assert sum(q for q, _, _ in rows) == 3 and sum(q for q, _, _ in outside) == 3
    xml, notes = gi.xml_for(rows, "Dark", "open", outside)
    t = tags(xml)
    assert len([1 for g, _ in t if g == "card"]) == 3
    assert len([1 for g, _ in t if g == "cardOutsideDeck"]) == 3
    assert ("card", "13_86") not in t


def test_bare_list_without_decklist_heading_is_all_deck():
    rows, outside = gi.split_rows("* 2x Imperial Barrier\n* 1x Death Star Sentry\n")
    assert sum(q for q, _, _ in rows) == 3 and outside == []


def test_cardlink_image_picks_printing():
    solo = go.resolve_title("Solo", "Light")
    if not solo:
        pytest.skip("no Solo blueprint in this card data")
    picked = go.prefer_image_printing(solo, "V4-L-solo.gif", "Solo")
    assert gi.set_num(picked["cardId"]) in (204, gi.set_num(solo["cardId"]))


def test_text_state_article_id_writes_bare_id():
    if not gm.alias_target("1200_1"):
        pytest.skip("needs a swccg-gemp clone (GEMP_FORK) with blueprintMapping.txt")
    c = go.article_card("Firepower (V)", "Dark", {"Firepower (V)": "1200_1o"})
    assert c and c["cardId"] == "1200_1"


def test_xml_escapes_quotes():
    xml = go.xml_lines([{"cardId": "1_1", "title": 'Ardon "Vapor" Crell'}], [])
    assert "&quot;Vapor&quot;" in xml and re.search(r"<deck>\n    <card ", xml)


COMPACT = NEW_FORMAT.split("=== Outside the deck ===")[0] + """=== Outside the deck (not part of the 60) ===
'''Under the Starting Effect''' (3)
<div class="decklist-outside" style="column-width:20em; column-gap:2em;">
* {{CardLink|Wise Advice|Ref3-L-wiseadvice.gif}}
* 2x {{CardLink|Houjix|Ref2-L-houjix.gif}}
</div>

'''Other''' (1)
<div class="decklist-outside" style="column-width:20em; column-gap:2em;">
* {{CardLink|Jabba's Prize|VB6-L-jabbasprizefront-pre.gif}}
</div>

'''Hidden Base systems''' (extra copies of 3 cards in the deck): {{CardLink|Kiffex|JP-L-kiffex.gif}}, 2x [[Kessel]]

== Scan ==
"""


def test_split_compact_layout_reads_columns_and_inline_groups():
    """#1493 compact layout: column divs, Other label, one-line sub-labelled group with qty and wikilinks."""
    p = go.split_decklist(COMPACT)
    assert "outside-format" in p.layout
    assert [r.title for r in p.deck] == ["Hidden Base / Systems Will Slip Through Your Fingers", "Aim High"]
    assert [(r.title, r.qty, r.group, r.label) for r in p.outside] == [
        ("Wise Advice", 1, "under", "Under the Starting Effect"),
        ("Houjix", 2, "under", "Under the Starting Effect"),
        ("Jabba's Prize", 1, "other", "Other"),
        ("Kiffex", 1, "other", "Hidden Base systems"),
        ("Kessel", 2, "other", "Hidden Base systems"),
    ]
    assert p.outside[3].image == "JP-L-kiffex.gif"


def test_split_compact_single_inline_group_after_heading():
    text = COMPACT.split("=== Outside")[0] + (
        "=== Outside the deck (not part of the 60) ===\n'''Jabba's Prize (V)''': {{CardLink|Jabba's Prize|x.gif}}\n\n== See also ==\n")
    p = go.split_decklist(text)
    assert [(r.title, r.group, r.label) for r in p.outside] == [("Jabba's Prize", "other", "Jabba's Prize (V)")]


def test_split_classic_nested_sub_group_rows():
    """Classic layout nests sub-labelled groups (`* '''Hidden Base systems'''` / `** 1x card`): those rows count too."""
    text = COMPACT.split("=== Outside")[0] + (
        "=== Outside the deck ===\n''Cards outside the deck do not count toward the 60-card deck.''\n\n"
        "'''Other cards outside the deck'''\n* '''Hidden Base systems'''\n** 1x {{CardLink|Kessel|Premiere-L-kessel.gif}}\n"
        "*# [[Jabba's Prize]] ''(listed in the sheet's Defensive Shields box)''\n\n== Scan ==\n")
    p = go.split_decklist(text)
    assert [(r.title, r.qty, r.group) for r in p.outside] == [("Kessel", 1, "other"), ("Jabba's Prize", 1, "other")]


def test_split_compact_v2_flex_columns_and_note_lines():
    """#1493 v2: the Starting Effect pile in flex column divs, other outside cards on labelled note lines."""
    text = COMPACT.split("=== Outside")[0] + """=== Outside the deck (not part of the 60) ===
'''Under the Starting Effect''' (3)
<div class="decklist-outside" style="display:flex; flex-wrap:wrap; column-gap:2em;">
<div style="flex:1 1 18em;">
* {{CardLink|Wise Advice|Ref3-L-wiseadvice.gif}}
</div>
<div style="flex:1 1 18em;">
* 2x {{CardLink|Houjix|Ref2-L-houjix.gif}}
</div>
</div>

'''Used by Hidden Base''' (one marks the Hidden Base planet; extra copies of 2 cards in the deck): {{CardLink|Kiffex|JP-L-kiffex.gif}}, [[Kessel]]

'''Also in the player's list''' (no card in the deck uses them): 2x {{CardLink|Sense|Premiere-L-sense.gif}}

== Scan ==
"""
    p = go.split_decklist(text)
    assert [(r.title, r.qty, r.group) for r in p.outside] == [
        ("Wise Advice", 1, "under"), ("Houjix", 2, "under"), ("Kiffex", 1, "other"), ("Kessel", 1, "other"),
        ("Sense", 2, "other")]
    assert p.deck_qty == 2

"""swccg-guild/work#1486: an importable writes the GEMP card of the version the deck page links.

The coverage study (8 Dec 2026, gemp-coverage summary.md) found the generator read only |gemp_id=, did not see
swccg-gemp's text-state classes (Card1_019o ...), and resolved stripped titles to the current card. Fixture: the
infobox fields of the version pages named there (tests/fixtures/gemp_version_pages.json, wiki 8 Dec 2026).
"""
from __future__ import annotations

import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import gemp_map as gm  # noqa: E402
import gemp_outside as go  # noqa: E402
import gemp_version as gv  # noqa: E402
import regen_gemp_from_wiki as regen  # noqa: E402

pytestmark = pytest.mark.skipif(not (gm.FORK / "src").exists(), reason="set GEMP_FORK to a swccg-gemp clone")
PAGES = json.loads((Path(__file__).parent / "fixtures" / "gemp_version_pages.json").read_text(encoding="utf-8"))


def pages(*titles, links=None):
    out = {t: (t, PAGES[t]) for t in titles}
    for link, t in (links or {}).items():
        out[link] = (t, PAGES[t])
    return out


def deck(side, rows, outside=()):
    body = "\n".join(f"* {q}x [[{t}]]" for q, t in rows)
    out = "\n".join(f"* [[{t}]]" for t in outside)
    return (f"== Deck info ==\n* '''Side:''' [[{side}]]\n* '''Format:''' [[Open]]\n\n== Decklist ==\n'''Cards'''\n{body}\n"
            + (f"\n=== Outside the deck ===\n'''Under the Starting Effect'''\n{out}\n" if outside else "") + "\n== Sources ==\n")


def tags(xml):
    return re.findall(r'<(card|cardOutsideDeck) blueprintId="([^"]+)"', xml)


def comments(xml):
    return re.findall(r"<!-- (.*?) -->", xml)


def test_suffixed_text_state_classes_are_in_swccg_gemp():
    for cid in ("1_19o", "2_3o", "110_12o"):
        assert gm.in_target(cid), cid
    assert gm.is_text_state("110_12o") and gm.bare_id("110_12o") == "110_12" and not gm.is_text_state("110_12")
    assert gm.bare_id("15_2o2") == "15_2"
    # title resolution still picks a printing's bare id, never a text state
    assert gm.resolve("Luke Skywalker", "Light")[0]["cardId"] == "1_19"


def test_ids_gemp_id_then_card_uid():
    assert gv.ids_of({"gemp_id": "1_19o", "card_uid": "1_19"}) == ["1_19o"]
    assert gv.ids_of({"card_uid": "110_12o<ref>x 1_1</ref>"}) == ["110_12o"]
    assert gv.ids_of({"gemp_id": "", "card_uid": "1_19-DE"}) == []  # wiki-only ids are not blueprints


def test_text_state_versions_get_their_own_class():
    """Luke Skywalker (gemp_id 1_19o), Chewbacca (2_3o) and Zuckuss In Mist Hunter (card_uid only, 110_12o)."""
    xml, omitted, err = regen.build(deck("Light", [(1, "Luke Skywalker"), (1, "Chewbacca")]), {},
                                    pages("Luke Skywalker", "Chewbacca"))
    assert not err and not omitted
    assert tags(xml) == [("card", "1_19o"), ("card", "2_3o")]
    assert 'title="Luke Skywalker"' in xml and not comments(xml)
    xml, _, _ = regen.build(deck("Dark", [(1, "Zuckuss In Mist Hunter")]), {}, pages("Zuckuss In Mist Hunter"))
    assert tags(xml) == [("card", "110_12o")]


def test_card_uid_is_read_when_gemp_id_is_missing():
    """Death Star: Central Core (card_uid 1_283) went to 1271_22; Ounee Ta (Reflections III) (13_37) to 702_217043."""
    log = []
    xml, omitted, err = regen.build(deck("Dark", [(1, "Death Star: Central Core")]), {},
                                    pages("Death Star: Central Core"), log)
    assert tags(xml) == [("card", "1_283")] and not comments(xml)
    assert log[0][1:3] == ("Death Star: Central Core", "1_283")
    xml, omitted, err = regen.build(deck("Light", [(1, "Solo")], outside=["Ounee Ta (Reflections III)"]), {},
                                    pages("Solo", "Ounee Ta (Reflections III)"))
    assert ("cardOutsideDeck", "13_37") in tags(xml)
    assert not any(i.startswith("702_") for _, i in tags(xml))


def test_version_without_id_is_matched_by_text():
    """Solo (Virtual Set 4, no id, 1,651 decklists) is 204_11, not Reflections Gold 15_14."""
    xml, _, _ = regen.build(deck("Light", [(1, "Solo")]), {}, pages("Solo"))
    assert tags(xml) == [("card", "204_11")]


def test_original_virtual_versions_stay_on_their_line():
    """Original Virtual "Original"/"Remastered" slips were written as Remastered 11xx or unrelated 219_/221_ cards."""
    t1 = "ComScan Detection (V) (Virtual Set 13: Remote Outpost) (Original)"
    t2 = "Utinni! (V) (Light) (Virtual Set 2: Our Most Desperate Hour) (Remastered 2006)"
    xml, _, _ = regen.build(deck("Dark", [(1, t1)]), {}, pages(t1))
    assert tags(xml) == [("card", "1113_16")]
    xml, _, _ = regen.build(deck("Light", [(1, t2)]), {}, pages(t2))
    assert tags(xml) == [("card", "1102_24")]


def test_version_gemp_lacks_gets_stand_in_and_comment():
    """Houjix printed (card_uid 2_50o, no class) and Trample printed (gemp_id 3_138o): the printing's current card
    stands in and a comment line names the version played (these are the coding backlog)."""
    xml, omitted, err = regen.build(deck("Light", [(2, "Houjix")]), {}, pages("Houjix"))
    assert not omitted and tags(xml) == [("card", "2_50")] * 2
    c = comments(xml)
    assert len(c) == 1 and c[0].startswith("Houjix played: GEMP has no card with its text; 2_50 (Houjix) stands in")
    ET.fromstring(xml.split("\n", 1)[1])  # still well-formed XML
    xml, _, _ = regen.build(deck("Dark", [(1, "Trample")]), {}, pages("Trample"))
    assert tags(xml) == [("card", "3_138")] and "Trample played" in comments(xml)[0]


def test_redirect_link_uses_the_version_page():
    xml, _, _ = regen.build(deck("Light", [(1, "Solo (V)")]), {}, pages(links={"Solo (V)": "Solo"}))
    assert tags(xml) == [("card", "204_11")]


def test_xml_comment_never_breaks_the_comment():
    assert go.xml_comment("a -- b --") == "    <!-- a - b -->"


def test_no_page_data_still_gets_stand_in_and_comment():
    """Without version-page data a version GEMP lacks gets the current card of its title (never left out)."""
    t = "Imperial Decree (V) (Virtual Set 99: No Such Set) (Original)"
    text = deck("Dark", [(1, t), (1, "Death Star Sentry")]).replace("[[Open]]", "[[Premiere - Original VS16]]")
    xml, omitted, err = regen.build(text, {})
    assert not err and not omitted, (err, omitted)
    assert len(tags(xml)) == 2 and any(t + " played" in c for c in comments(xml))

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
    """No class has the version's text: the printing's current card stands in and a comment line names the version
    played (the coding backlog). The text is changed here, so the test holds when GEMP codes the printed version."""
    def lacking(t):
        p = pages(t)
        return {k: (n, {**f, "game_text": "A wording no swccg-gemp class has: test text only."}) for k, (n, f) in p.items()}
    xml, omitted, err = regen.build(deck("Light", [(2, "Houjix")]), {}, lacking("Houjix"))
    assert not omitted and len(set(tags(xml))) == 1 and len(tags(xml)) == 2
    assert tags(xml)[0][1] in ("2_50", "2_50o")
    c = comments(xml)
    assert len(c) == 1 and c[0].startswith("Houjix played: GEMP has no card with its text; 2_50")
    ET.fromstring(xml.split("\n", 1)[1])  # still well-formed XML
    xml, _, _ = regen.build(deck("Dark", [(1, "Trample")]), {}, lacking("Trample"))
    assert tags(xml)[0][1] in ("3_138", "3_138o") and "Trample played" in comments(xml)[0]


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


def test_type_heading_never_stands_in_for_a_card():
    """1996 list line "Tat: Cantina" under a Location heading: no card has that title, so it is named as left out. The
    heading itself used to resolve to Location, Location, Location (4_126) (work#1761)."""
    text = deck("Dark", [(1, "Death Star Sentry"), (1, "Tat: Cantina")]).replace("'''Cards'''", "'''Location'''")
    assert "'''Location'''" in text
    xml, omitted, err = regen.build(text, {})
    assert not err and omitted == ["Tat: Cantina"]
    assert len(tags(xml)) == 1 and not comments(xml)


def test_version_with_a_qualified_title_field_gets_a_stand_in():
    """The Virtual Set 0 page has |title=Civil Disorder (V) (Virtual Set 0) and no id: the card was left out of the
    importable although GEMP has the Virtual Block 2 card with the same text (work#1798)."""
    t = "Civil Disorder (V) (Virtual Set 0)"
    p = gv.pick(t, {"title": t, "side": "Light", "type": "Effect", "set": "Virtual Set 0", "era": "[[Virtual Modern]]",
                    "game_text": "Deploy on table. You may not play Rebel Barrier."}, "Light", None)
    assert p.card_id and gv.line_of(p.card_id) != "D" and p.note


def test_a_class_with_the_qualified_title_comes_first():
    """swccg-gemp's Imperial Domination class has "(Virtual Set 1)" in its title: it is not a stand-in for that version."""
    t = "Imperial Domination (V) (Virtual Set 1)"
    p = gv.pick(t, {"title": t, "side": "Dark", "type": "Effect", "set": "Virtual Set 1", "era": "[[Virtual Modern]]",
                    "game_text": gv.classes()["701_201030"]["gt"]}, "Dark", None)
    assert p.card_id == "701_201030" and p.own


# An Effect text GEMP has not coded (invented: the real Set 3 texts are cards since 25 Dec 2026). The newest class of the
# title is the Virtual Set 20 Defensive Shield, which must not land in the 60.
SET3_TEXT = "Deploy on table. Search opponent's hand. Lose 9 Force for each card found there with lore. [Immune to Alter]"


@pytest.mark.parametrize("title, side, shield", [("Drop!", "Dark", "220_2"), ("Thrown Back", "Light", "220_10")])
def test_deck_effect_never_stands_in_as_the_same_title_shield(title, side, shield):
    page = f"{title} (V) (Virtual Set 3)"
    fields = {"title": f"{title} (V)", "side": side, "type": "Effect", "set": "Virtual Set 3",
              "era": "[[Virtual Modern]]", "game_text": SET3_TEXT}
    assert gv.is_shield_class(shield)
    p = gv.pick(page, fields, side, shield)
    assert p.card_id and not p.own and not gv.is_shield_class(p.card_id)
    assert page in p.note
    xml, omitted, err = regen.build(deck(side, [(1, page)]), {}, {page: (page, fields)})
    assert not err and not omitted
    assert tags(xml) == [("card", p.card_id)] and len(comments(xml)) == 1


def test_shield_page_still_stands_in_as_a_shield():
    fields = {"title": "Drop! (V)", "side": "Dark", "type": "Defensive Shield", "era": "[[Virtual Modern]]",
              "game_text": "Plays on table. A text no class has."}
    assert gv.is_shield_class(gv.pick("Drop! (V)", fields, "Dark", "220_2").card_id)


def test_modern_virtual_set_0_page_is_not_an_original_slip():
    """"(Virtual Set 0) (PC Errata 2022 card)" is Virtual Modern: it finds its GEMP card and is not left out (#1790)."""
    t = "Obi-Wan In Radiant VII (Virtual Set 0) (PC Errata 2022 card)"
    f = {"title": "Obi-Wan In Radiant VII (Virtual Set 0) (Errata)", "side": "Light", "type": "Starship",
         "set": "Virtual Set 0", "era": "[[Virtual Modern]]", "game_text": gv.classes()["601_249"]["gt"]}
    xml, omitted, err = regen.build(deck("Light", [(1, t)]), {}, {t: (t, f)}, [])
    assert not err and not omitted and 'title="Obi-Wan In Radiant VII"' in xml


def test_a_version_that_was_read_and_judged_gets_its_card_without_a_note():
    """gemp-data/version-verdicts.tsv: the errata slip of Blizzard 1 plays as the current card, not as the printed one (#1574)."""
    page = "Blizzard 1 (PC Errata 2013 slip)"
    fields = {"title": "Blizzard 1", "side": "Dark", "type": "Vehicle", "game_text": "May add 2 pilots and 8 passengers."}
    p = gv.pick(page, fields, "Dark", "3_154o")
    assert (p.card_id, p.own, p.how) == ("3_154", True, "verdict") and not p.note


def test_every_judged_version_names_one_card_and_no_page_twice():
    rows = [r.split("\t") for r in Path(gv.VERDICTS).read_text("utf-8").splitlines() if r and not r.startswith(("#", "page\t"))]
    assert all(len(r) == 4 and r[1] in "LD" and re.fullmatch(r"\d+_\d+(ai)?(o\d?|d)?", r[2]) and r[3] for r in rows)
    assert len({(r[0], r[1]) for r in rows}) == len(rows)
    missing = {r[2] for r in rows if not gv.class_of(r[2])}
    assert len(missing) < 12, missing  # cards whose pull request in swccg-gemp is still open


def test_a_judged_card_that_swccg_gemp_lacks_is_ignored(monkeypatch):
    monkeypatch.setattr(gv, "verdicts", lambda: {("Blizzard 1", "D"): "3_154o9"})
    assert gv.pick("Blizzard 1", {"title": "Blizzard 1", "side": "Dark", "game_text": "x"}, "Dark", "3_154").how != "verdict"


def test_a_side_heading_on_the_line_of_its_text_takes_only_the_heading_away():
    """Objectives of the Original Virtual sets write "0 side – X<br />text": the whole side was dropped (#1574)."""
    assert gv.norm("'''0 side – Local Uprising (V)'''<br />''Deploy Hoth system.'' Flip this card.") == gv.norm("Deploy Hoth system. Flip this card.")


def test_a_game_text_set_with_a_space_before_the_bracket_is_read():
    assert "download" in " ".join(gv.class_texts("209_43", False)[0]) and "use 1" in " ".join(gv.class_texts("209_43", False)[0])


def test_other_sides_main_power_generators_stand_in_is_named():
    """Imperial Occupation (V) deploys the Light Side's Main Power Generators (#1547); a GEMP deck can't hold it (#1863)."""
    t = "Hoth: Main Power Generators (1st Marker)"
    light = {"title": t, "side": "Light", "set": "Hoth", "gemp_id": "3_61"}
    xml, omitted, err = regen.build(deck("Dark", [(1, t)]), {}, {t: (t, light)})
    assert not err and not omitted
    assert 'blueprintId="222_9"' in xml
    assert f"{t} (Light Side) played: GEMP has no card with its text; 222_9 (" in xml and "stands in" in xml
    xml, _, _ = regen.build(deck("Light", [(1, t)]), {}, {t: (t, light)})
    assert 'blueprintId="3_61"' in xml and "played:" not in xml


def test_a_wrong_link_to_the_other_side_gets_no_note():
    t = "Sense (Dark) (Premiere)"
    xml, _, _ = regen.build(deck("Light", [(1, t)]), {}, {t: (t, {"title": "Sense", "side": "Dark", "set": "Premiere", "gemp_id": "1_267"})})
    assert "played:" not in (xml or "")

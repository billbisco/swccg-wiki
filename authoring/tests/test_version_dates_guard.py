"""A rebuild of version-dates.json must not drop rows whose pages still exist (swccg-guild/work#1823)."""
import json
import pathlib
import sys

import pytest

HERE = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import build_version_dates as B

OLD = {"Dodge": [1], "Dodge (PC 2023 D-E1 card)": [2], "Old name": [3]}


def test_lost_row_of_a_live_page_stops_the_save(tmp_path):
    p = tmp_path / "version-dates.json"
    p.write_text(json.dumps(OLD), "utf-8")
    with pytest.raises(SystemExit) as e:
        B.guard_rows(p, {"Dodge": [1]}, exists=lambda t: [x for x in t if x != "Old name"])
    assert "lose 1 rows" in str(e.value) and "Dodge (PC 2023 D-E1 card)" in str(e.value)


def test_renamed_or_deleted_pages_may_go(tmp_path):
    p = tmp_path / "version-dates.json"
    p.write_text(json.dumps(OLD), "utf-8")
    B.guard_rows(p, {k: v for k, v in OLD.items() if k != "Old name"}, exists=lambda t: [])
    B.guard_rows(tmp_path / "new.json", {}, exists=lambda t: t)


def test_shipped_table_is_the_full_one():
    d = json.loads((HERE / "version-dates.json").read_text("utf-8"))
    assert len(d) >= 14700
    assert {len(r) for r in d.values()} == {11}      # the last column is the prerelease date


def test_a_by_date_never_turns_exact():
    assert B.by_floor("2009-10-03", None, "2009-12-07") == "0000-00-00"
    assert B.by_floor("2009-10-03", "2009-01-01", "2009-12-07") == "2009-01-01"
    assert B.by_floor("2004-01-12", None, "2003-12-31") == "2003-12-31"


def test_set_date_is_no_floor_when_a_card_was_known_before_it():
    assert B.set_floor("2009-12-07", "2009-10-03") is None      # Virtual Block 4: Eject! Eject! (V) "by 14 June 2013"
    assert B.set_floor("2003-12-31", "2004-01-12") == "2003-12-31"
    assert B.set_floor("2003-12-31", None) == "2003-12-31"


def test_weak_limit_when_no_other_is_left():
    assert B.weak_floor("L", "2009-10-03") == "2008-01-01"
    assert B.weak_floor("D", "2021-09-09") is None      # an old printing whose picture was archived late
    assert B.by_floor("2013-06-14", None, None, weak="2008-01-01") == "2008-01-01"
    assert B.by_floor("2009-10-03", "2009-01-01", weak="2008-01-01") == "2009-01-01"


def flagged(card, event):
    """Whether the deck check reports this card in a deck of that day, with the shipped table."""
    vs = B.V.Versions.load(HERE / "version-dates.json")
    deck = f"== Deck info ==\n* '''Published:''' {event}\n\n== Decklist ==\n* 1x [[{card}]]\n\n== Sources ==\n"
    found, info = B.V.deck_findings(deck, "Test deck", vs=vs)
    assert info[0], "the test deck has no date"
    return [lk["dest"] for lk, _ in found] == [card]


def test_known_by_date_later_than_the_event_passes():
    assert not flagged("Eject! Eject! (V)", "8 October 2009")      # Virtual Block 4 at the 2009 Worlds
    assert not flagged("Knowledge And Defense (V) (Virtual Block 4)", "12 September 2009")


@pytest.mark.parametrize("card", ["Yaddle", "A New Hope (Virtual Set 27)", "Welcome Home, Lord Tyranus", "A Jedi's Fury"])
def test_modern_card_in_a_2012_deck_is_flagged(card):
    assert flagged(card, "12 October 2012")


def test_every_virtual_card_keeps_a_lower_limit():
    vs = B.V.Versions.load(HERE / "version-dates.json")
    assert [p for p, r in vs.rows.items() if r[8] != "D" and r[4] == "0000-00-00"] == []


def test_virtual_set_6_was_out_before_its_final_text():
    """Released 21 November 2003 after a pre-release; the texts of 31 December and 12 January were revisions."""
    assert not flagged("Special Delivery (V) (Virtual Set 6: City In The Clouds) (Original)", "9 November 2003")
    assert flagged("Special Delivery (V) (Virtual Set 6: City In The Clouds) (Original)", "9 October 2003")


def test_a_set_is_no_younger_than_its_first_exactly_dated_card():
    """Virtual Set 10: cards of 17 July 2005, set page 29 August 2005."""
    card = "Darth Vader's Lightsaber (V) (Virtual Set 10: Fourth Anthology) (Original)"
    assert not flagged(card, "20 August 2005")
    assert flagged(card, "20 June 2005")

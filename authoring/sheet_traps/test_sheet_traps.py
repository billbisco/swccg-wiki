import json
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check as cli  # noqa: E402
import traps as T  # noqa: E402


def row(page, side, title=None, released="1998-01-01"):
    v = "(V)" in page
    return dict(page=page, title=title or page, side=side, type="", released="2009-01-01" if v else released, virtual=v)


CARDS = T.Cards([row(*x) for x in [
    ("All Wings Report In", "Light"), ("All Wings Report In & •Darklighter Spin", "Light"), ("Darklighter Spin", "Light"),
    ("Masterful Move", "Dark"), ("Masterful Move & •Endor Occupation", "Dark"), ("Endor Occupation", "Dark"),
    ("Mobilization Points", "Dark"), ("You Cannot Hide Forever & •Mobilization Points", "Dark"),
    ("Owen Lars & Beru Lars", "Light"),
    ("Darth Vader (V) (Virtual Block 1)", "Dark", "Darth Vader (V)"), ("Vader (V) (Virtual Block 1)", "Dark", "Vader (V)"),
    ("Darth Vader", "Dark"), ("Vader", "Dark"), ("Lord Vader", "Dark"),
    ("Motti (V)", "Dark"), ("Admiral Motti (V)", "Dark"),
    ("Boba Fett, Prepared Hunter", "Dark"), ("Cad Bane, Prepared Hunter", "Dark"),
    ("Beru Stew", "Light"), ("Beru Stew (V)", "Light"),
    ("Kir Kanos", "Dark"), ("Kir Kanos With Force Pike", "Dark")]])


def page(*lines):
    return "x\n== Decklist ==\n" + "\n".join("* " + x for x in lines) + "\n\n== Scan ==\n* [[File:x.pdf]]\n"


def rules(reading, text, side="Dark", **k):
    return [f[0] for f in T.compare(reading, text, side, CARDS, **k)]


def test_combo_in_both_directions():
    combo, one = page("1x [[Masterful Move & •Endor Occupation]]"), page("1x [[Masterful Move]]")
    assert rules([("Masterful Move", False)], combo) == ["COMBO"]
    assert rules([("Masterful Move & Endor Occupation", False)], one) == ["COMBO"]
    assert rules([("Masterful Move", False)], one) == [] == rules([("Masterful Move & Endor Occupation", False)], combo)


def test_combo_found_by_its_second_half():
    assert rules([("You Cannot Hide Forever & Mobilization Points", False)], page("1x [[Mobilization Points]]")) == ["COMBO"]


def test_short_label_on_a_combo_link():
    f = T.link_flags(page("2x {{CardLink|All Wings Report In & •Darklighter Spin|a.gif|label=All Wings Report In}}"),
                     "Light", CARDS)
    assert [x[0] for x in f] == ["COMBO"]
    assert T.link_flags(page("2x {{CardLink|All Wings Report In & •Darklighter Spin|a.gif"
                             "|label=All Wings Report In & Darklighter Spin}}"), "Light", CARDS) == []


def test_two_people_on_one_card_are_no_combo():
    assert ("Light", T.norm("Owen Lars & Beru Lars")) not in CARDS.combo


@pytest.mark.parametrize("name,wrong,right", [
    ("Vader", "Darth Vader (V) (Virtual Block 1)", "Vader (V) (Virtual Block 1)"), ("Motti", "Admiral Motti (V)", "Motti (V)")])
def test_short_name_that_is_a_card(name, wrong, right):
    alias = {"Vader": "Darth Vader", "Motti": "Admiral Motti"}      # the alias must not hide the card of that name
    assert rules([(name, True)], page("1x [[%s]]" % wrong), alias=alias) == ["OWN-NAME"]
    assert rules([(name, True)], page("1x [[%s]]" % right), alias=alias) == []


def test_card_released_after_the_event_does_not_count():
    cards = T.Cards([row("Kir Kanos (V)", "Dark"), row("Kir Kanos With Force Pike", "Dark")])
    f = T.compare([("Kir Kanos", True)], page("1x [[Kir Kanos With Force Pike]]"), "Dark", cards, "2008-10-12",
                  {"Kir Kanos": "Kir Kanos With Force Pike"})
    assert f == []


def test_name_shared_by_two_cards():
    text = page("1x [[Boba Fett, Prepared Hunter]]")
    a = {"Prepared Hunter": "Boba Fett, Prepared Hunter"}
    assert rules([("Prepared Hunter", False)], text, alias=a) == ["SHARED-NAME"]
    assert rules([("Boba Fett, Prepared Hunter", False)], text, alias=a) == []


def test_link_to_a_page_that_is_no_card():
    f = T.link_flags(page("1x [[Tatooine]]", "1x Gemperor"), "Dark", CARDS)
    assert [(x[0], x[2]) for x in f] == [("NOT-A-CARD", "Tatooine")]


def test_unticked_ditto_repeats_the_line_above():
    assert T.resolve_dittos([("Beru Stew", True, False), ("", False, True), ("", False, True)]) == [("Beru Stew", True)] * 3


def test_unticked_ditto_of_a_player_who_ticks_dittos():
    r = T.resolve_dittos([("A", True, False), ("", True, True), ("B", True, False), ("", True, True),
                          ("Beru Stew", True, False), ("", False, True)])
    assert r[-2:] == [("Beru Stew", True), ("Beru Stew", False)]


def test_dittos_against_the_page():
    text = page("1x [[Beru Stew (V)]]", "2x [[Beru Stew]]")
    lines = [["Beru Stew", True, False], ["", False, True], ["", False, True]]
    assert [f[0] for f in T.check("Event X LS Deck", lines, text, CARDS)] == ["V-COUNT"]
    assert T.check("Event X LS Deck", lines, page("3x [[Beru Stew (V)]]"), CARDS) == []


def test_second_copy_written_out_without_a_tick_is_the_other_card():
    lines = [["Beru Stew", True, False], ["Beru Stew", False, False]]
    assert T.check("Event X LS Deck", lines, page("1x [[Beru Stew (V)]]", "1x [[Beru Stew]]"), CARDS) == []


def test_combo_written_with_a_slash():
    text = page("1x [[Masterful Move & •Endor Occupation]]")
    assert rules([("Masterful Move / Endor Occupation", False)], text) == []
    assert rules([("Masterful Move / Endor Occ", False)], text) == []


def test_marker_droid_name_and_retitled_card():
    cards = T.Cards([row("2-1B (Too-Onebee)", "Light"), row("Hoth: Ice Plains (5th Marker)", "Light"),
                     row("Black Leader", "Light"), row("Juno Eclipse, Black Leader", "Light")])
    text = page("1x [[2-1B (Too-Onebee)]]", "1x [[Hoth: Ice Plains (5th Marker)]]", "1x [[Juno Eclipse, Black Leader]]")
    r = [("2-1B", False), ("Hoth: Ice Plains", False), ("Black Leader", False)]
    assert [f[0] for f in T.compare(r, text, "Light", cards)] == ["OWN-NAME"]
    assert T.compare(r, text, "Light", cards, retitled={"Black Leader": "Juno Eclipse, Black Leader"}) == []


def test_command_line(tmp_path, capsys):
    w = {"cards": [row("Masterful Move", "Dark"), row("Masterful Move & •Endor Occupation", "Dark")],
         "pages": {"E DS Deck": page("1x [[Masterful Move]]", "1x [[Nowhere]]")},
         "readings": {"E DS Deck": [["Masterful Move & Endor Occupation", False, False]]}}
    a = []
    for k, v in w.items():
        (tmp_path / k).write_text(json.dumps(v))
        a += ["--" + k, str(tmp_path / k)]
    assert cli.main(a) == 0
    assert [x.split("\t")[1] for x in capsys.readouterr().out.splitlines()] == ["NOT-A-CARD", "COMBO"]
    assert cli.main(a + ["--rule", "COMBO"]) == 0
    assert len(capsys.readouterr().out.splitlines()) == 1

"""gemp_event_drafts.py with a made-up league and a made-up wiki: no network."""
import argparse
import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "decks"))
import gemp_event_drafts as g  # noqa: E402

DAY = 86400000
JUNE = 1781524800000  # 15 June 2026, 12:00 UTC


def card(title, typ, side, image="x.gif", uid="", text="Some text."):
    return f"{{{{Card\n|title={title}\n|card_uid={uid}\n|image={image}\n|side={side}\n|type={typ}\n|game_text={text}\n}}}}\nMore."


PAGES = {
    "2026 Test League": "'''2026 Test League''' was a league.\n* [[2026 Test League Ann Example LS old list]]",
    "Open": "", "Ann Example": "[[File:A.jpg]]\n'''Ann Example''' (GEMP handle '''ann_e''')<ref>x</ref> plays.",
    "Roster": '{| class="wikitable"\n! Player !! GEMP handle !! Forum name\n|-\n| [[Ben Example|Ben]] || Bee || ann_e\n|-\n| [[Cy One]] || Cy ||\n|}',
    "Roster 2": '{| class="wikitable"\n! Player !! GEMP handle\n|-\n| [[Cy Two]] || Cy\n|}',
    "Ben Example": "'''Ben Example''' lost to ann_e (GEMP handle of a friend: '''Dee''').", "Cy One": "x", "Cy Two": "x",
    "Hunt / Gone": card("Hunt / Gone", "[[Objective]]", "Dark", uid="7_1"),
    "Hidden Base / Slip": card("Hidden Base / Slip", "Objective", "Light", uid="7_2"),
    "Vader (Premiere)": card("Vader", "Character", "Dark", "vader.png", "1_168"),
    "Luke": card("•Luke", "Character", "Light", "luke.png", "1_19"),
    "Alter (Decipher Errata 1998)": card("Alter", "Interrupt", "Light", uid="1_69", text="Cancel one Interrupt just played."),
    "Alter (PC 2022 D-E1 card)": card("Alter", "Interrupt", "Light", "alter-e.gif", text="Cancel one [[Interrupt]] just played."),
    "Alter (PC 2025 E2 card)": card("Alter", "Interrupt", "Light", "alter-e2.gif", text="Lose the whole game and shake hands with your opponent."),
    "Alter (Reflections Gold Remastered)": card("Alter", "Interrupt", "Light", uid="15_1", text="Cancel one Interrupt just played."),
    "Aim High": card("Aim High", "Defensive Shield", "Light", uid="13_3"), "Hoth": card("Hoth", "Location", "Light", uid="3_57"),
    "Too New (PC Errata 2026 card)": card("Too New", "Effect", "Light", uid="200_1"),
}
ADDRESS = {"7_1": "Hunt / Gone", "7_2": "Hidden Base / Slip", "1_168": "Vader (Premiere)", "1_19": "Luke", "1_69": "Alter (Decipher Errata 1998)", "13_3": "Aim High",
           "3_57": "Hoth", "200_1": "Too New (PC Errata 2026 card)"}


class FakeWiki(g.Wiki):
    def api(self, **k):
        self.asked += 1
        if k.get("list") == "search":
            h = k["srsearch"].split('"')[3].lower()
            return {"query": {"search": [{"title": t} for t, x in PAGES.items() if h in x.lower() and "gemp handle" in x.lower()]}}
        q = {"pages": [], "redirects": []}
        for t in k["titles"].split("|"):
            if t.startswith("Card:") and t[5:] in ADDRESS:
                q["redirects"].append({"from": t, "to": ADDRESS[t[5:]]})
                t = ADDRESS[t[5:]]
            p = {"title": t}
            if t not in PAGES:
                p["missing"] = True
            elif k["prop"] == "categories":
                p["categories"] = [{"title": "Category:Formats"}] * (t == "Open")
            else:
                p["revisions"] = [{"slots": {"main": {"content": PAGES[t]}}}]
            q["pages"].append(p)
        return {"query": q}


def row(title, typ, side, fam, day, line="D"):
    return [title, side, typ, fam, day, day, False, day, line, False, None]


VERSIONS = {"Alter (Decipher Errata 1998)": row("Alter", "Interrupt", "Light", "A", "1998-11-01"), "Alter (PC 2022 D-E1 card)": row("Alter", "Interrupt", "Light", "A", "2022-11-12"),
            "Alter (PC 2025 E2 card)": row("Alter", "Interrupt", "Light", "A", "2025-01-01"), "Alter (Reflections Gold Remastered)": row("Alter", "Interrupt", "Light", "A", "2023-01-01"),
            "Alter (PC Errata 2023 slip)": row("Alter", "Interrupt", "Light", "A", "2023-02-01"), "Too New (PC Errata 2026 card)": row("Too New", "Effect", "Light", "T", "2026-06-20")}


def league(tmp_path, decks, status="FINISHED"):
    d = tmp_path / "gemp"
    (d / "found").mkdir(parents=True)
    found = []
    for i, name, player, side, day, main, outside in decks:
        x = ET.Element("deck", name=name)
        for tag, cards in (("card", main), ("cardOutsideDeck", outside)):
            for c, n in cards.items():
                for _ in range(n):
                    ET.SubElement(x, tag, blueprintId=c, title="GEMP " + c)
        ET.ElementTree(x).write(d / "found" / (i + ".xml"))
        found.append(dict(id=i, kind="league", name=name, player=player, event="Test League", format="Open", time=JUNE + day * DAY, side=side, cards=sum(main.values())))
    (d / "find-0.json").write_text(json.dumps(dict(count=len(found), decks=found)))
    (d / "events-tournament.json").write_text('{"choices": []}')
    (d / "events-league.json").write_text('{"choices": [{"value": "lr7", "label": "Test League", "count": 1}]}')
    if status:
        (d / "lr-event.json").write_text(json.dumps(dict(status=status, standings=[dict(player="ann_e", wins=3, losses=1)])))
    return d


@pytest.fixture
def drafts(tmp_path, monkeypatch):
    monkeypatch.setattr(g, "Wiki", FakeWiki)
    monkeypatch.setattr(g.vae, "versions", lambda: g.vae.Versions(VERSIONS))
    n = iter(range(9))

    def go(decks, status="FINISHED", page="2026 Test League", **more):
        here = tmp_path / str(next(n))
        a = argparse.Namespace(event="lr7", page=page, prefix=None, players=None, gemp=None, cache=None, server=g.GEMP, source=str(league(here, decks, status)), out=str(here / "out"))
        vars(a).update(more)
        out = Path(a.out)
        return g.run(a), out, (out / "report.md").read_text(encoding="utf-8")
    return go


LIGHT = {"7_2": 1, "1_19": 57, "1_69": 2}
DARK = {"7_1": 1, "1_168*": 2, "1_168": 57}


def test_a_deck_becomes_a_page_that_reads_back_the_same(drafts):
    decks, out, report = drafts([("g1l", "my base", "ann_e", "LIGHT", 0, LIGHT, {"13_3": 1, "3_57": 5}), ("g2d", "x", "ann_e", "DARK", 1, DARK, {})])
    page = (out / "pages/2026_Test_League_Ann_Example_LS_Hidden_Base.wiki").read_text(encoding="utf-8")
    assert not any(d["bad"] for d in decks) and "2 of 2 have the cards" in report
    for line in ("* '''Player:''' [[Ann Example]]", "* '''Event:''' [[2026 Test League]]", "* '''Format:''' [[Open]]", "* '''Side:''' [[Light Side|Light]]",
                 "* '''Starting Card:''' {{CardLink|Hidden Base / Slip|x.gif|label=Hidden Base}}", "* 57x {{CardLink|Luke|luke.png}}", "* [[2026 Test League Ann Example DS Hunt]]",
                 "'''Under the Starting Effect''' (1)", "'''Used by Hidden Base''' (5) ''(one marks the Hidden Base planet)''", "[[Category:Light Side decks]]", "[[Category:2026]]"):
        assert line in page.split("\n"), line
    # test2: a D-E1 card of the same text is what was on the table; a slip, another text and another GEMP card are not
    assert "* 2x {{CardLink|Alter (PC 2022 D-E1 card)|alter-e.gif|label=Alter}}" in page
    assert "Alter (PC 2025 E2 card) was in force too, but its text is not the one GEMP plays" in report
    # test3: a foil is the same card
    assert "* 59x {{CardLink|Vader (Premiere)|vader.png|label=Vader}}" in decks[1]["text"]


def test_the_read_back_finds_a_wrong_page(drafts):
    decks, *_ = drafts([("g1l", "a", "ann_e", "LIGHT", 0, LIGHT, {"13_3": 1})])
    d, cards = decks[0], g.Cards(FakeWiki(), "2026-06-15")
    cards.load(set(d["main"]) | set(d["outside"]))
    assert g.back(d["text"], d, cards) == []
    for a, b in (("* 57x", "* 56x"), ("CardLink|Luke|", "CardLink|Leia|"), ("'''Character'''", "'''Effect'''"), ("* 1x {{CardLink|Aim High|x.gif}}\n", "")):
        assert a in d["text"]
        assert g.back(d["text"].replace(a, b), d, cards), a


def test_only_pages_without_a_question_are_in_the_batch(drafts):
    decks, out, report = drafts([
        ("g1l", "ok", "Bee", "LIGHT", 0, LIGHT, {}),
        ("g2l", "again", "Bee", "LIGHT", 1, LIGHT, {}),                                   # the same list: one page
        ("g3l", "other", "Bee", "LIGHT", 2, {"7_2": 1, "1_19": 59}, {}),
        ("g4l", "near", "ann_e", "LIGHT", 0, LIGHT, {}),                                   # the event page links a list of hers
        ("g5d", "Big [Bad] Deck", "Cy", "DARK", 0, {"1_168": 60}, {}),                    # two people, no Objective
        ("g6d", "x", "Dee", "DARK", 0, {"7_1": 1, "1_168": 57, "999_9": 1, "1_19": 1}, {}),    # nobody, a card without a page, a card of the other side
        ("g7l", "x", "Bee", "LIGHT", -300, {"7_2": 1, "1_19": 58, "200_1": 1}, {})])        # a version younger than the deck
    asks = {d["id"]: " ".join(d["ask"]) for d in decks}
    assert sorted(i for i, a in asks.items() if not a) == ["g1l", "g3l"] and "g2l is the same list as g1l" in report
    assert (out / "batch.tsv").read_text() == ("2026 Test League Ben Example LS Hidden Base (2)\tpages/2026_Test_League_Ben_Example_LS_Hidden_Base_(2).wiki\n"
                                               "2026 Test League Ben Example LS Hidden Base (3)\tpages/2026_Test_League_Ben_Example_LS_Hidden_Base_(3).wiki\n")
    assert set(json.loads((out / "base_revids.json").read_text()).values()) == {0}
    assert "2026 Test League Ann Example LS old list" in asks["g4l"]
    assert "Cy One and Cy Two" in asks["g5d"] and "no Objective" in asks["g5d"]
    assert "no page of the wiki says whose handle" in asks["g6d"] and "Card:999_9" in asks["g6d"] and "Luke (1_19) is a card of the other side" in asks["g6d"]
    assert "may be younger than the deck" in asks["g7l"]
    text = {d["id"]: d["text"] for d in decks}
    assert "* '''Player:''' Dee\n" in text["g6d"] and "'''Not identified'''\n* 1x GEMP 999_9" in text["g6d"]
    assert "2026 Test League Cy DS Big Bad Deck" in {d["title"] for d in decks}
    table = (out / "event-table.wiki").read_text(encoding="utf-8")
    assert "! Player !! Record !! Dark !! Light" in table and "| [[Ann Example]] || 3–1 || — || [[2026 Test League Ann Example LS Hidden Base|Hidden Base]]" in table
    assert "| [[Ben Example]] || — || — || [[2026 Test League Ben Example LS Hidden Base|Hidden Base]]<br/>[[2026 Test League Ben Example LS Hidden Base (2)|Hidden Base (2)]]<br/>" in table


def test_a_taken_title_and_a_missing_event_page_are_questions(drafts, monkeypatch):
    monkeypatch.setitem(PAGES, "2026 Test League Ben Example LS Hidden Base", "typed by hand")
    decks, out, _ = drafts([("g1l", "ok", "Bee", "LIGHT", 0, LIGHT, {})])
    assert decks[0]["ask"] == ["a page with this title exists already"] and (out / "batch.tsv").read_text() == ""
    decks, out, report = drafts([("g1l", "ok", "Bee", "LIGHT", 0, LIGHT, {})], page="2026 Nothing")
    assert 'no page "2026 Nothing"' in report and (out / "batch.tsv").read_text() == ""


def test_a_running_league_is_refused_and_an_unknown_state_is_said(drafts):
    one = [("g1l", "ok", "Bee", "LIGHT", 0, LIGHT, {})]
    with pytest.raises(g.Stop, match="not finished"):
        drafts(one, status="RUNNING")
    _, out, report = drafts(one, status=None)
    assert "did not say whether this league is finished" in report and (out / "batch.tsv").read_text() == ""


def test_players_given_by_hand(drafts, tmp_path):
    f = tmp_path / "players.tsv"
    f.write_text("Cy\tCy Two\nsomebody else\tNo Such Page\n")
    decks, _, report = drafts([("g5d", "x", "Cy", "DARK", 0, DARK, {})], players=str(f))
    assert decks[0]["title"] == "2026 Test League Cy Two DS Hunt" and not decks[0]["ask"] and "given with --players" in report
    f.write_text("Cy\tNo Such Page\n")
    with pytest.raises(g.Stop, match="No Such Page"):
        drafts([("g5d", "x", "Cy", "DARK", 0, DARK, {})], players=str(f))

"""Tests for version_too_new.py: a deck can't have a card from after its event."""
from __future__ import annotations

import gzip
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import version_after_event as V  # noqa: E402
import version_too_new as tn  # noqa: E402


def row(title, day, typ="Effect", fam="F", line="M", pre=None):
    return [title, "Dark", typ, fam, day, day, False, f"test {day}", line, False, pre]


VS = V.Versions({
    "Crossfire": row("Crossfire", "1999-06-30", line="D"),
    "Crossfire (Defensive Shield)": row("Crossfire", "2001-10-31", "Defensive Shield", line="D"),
    "Crossfire (V) (Virtual Block 3)": row("Crossfire (V)", "2009-10-02", line="L"),
    "Crossfire (V)": row("Crossfire (V)", "2021-09-03", "Defensive Shield"),
    "Kessel": row("Kessel", "1995-12-01", "Location", "K", "D"),
    "New (V)": row("New (V)", "2020-06-01", fam="N", pre="2020-05-01"),
    "Professor (V) (Set 9)": row("Professor (V)", "2006-12-04", fam="P", line="O"),
    "Professor (V)": row("Professor (V)", "2009-09-09", "Defensive Shield", "P", "L"),
    "Undated": row("Undated", None, fam="U"),
})


def deck(date, *cards, outside=(), event=None):
    return {"id": 1, "page": "A deck", "date": date, "format": {"page": "Open"}, "event": {"page": event}, "cards": [[c, 1, None, None] for c in cards],
            "outside": [[c, 1, tn.UNDER_START, None] for c in outside]}


def test_later_than_the_event():
    assert tn.findings(VS, deck("2015-08-06", "Crossfire (V)"), {}) == [("later", "Crossfire (V)", "2021-09-03", "Crossfire (V) (Virtual Block 3)")]
    assert tn.findings(VS, deck("2021-09-03", "Crossfire (V)"), {}) == []
    assert tn.findings(VS, deck("2021-09", "Crossfire (V)"), {}) == []   # the month allows it


def test_effect_among_the_shields():
    assert tn.findings(VS, deck("2015-08-06", outside=["Crossfire (V) (Virtual Block 3)"]), {}) == [
        ("not-a-shield", "Crossfire (V) (Virtual Block 3)", "2009-10-02", "Crossfire (Defensive Shield)")]
    assert tn.findings(VS, deck("2015-08-06", "Crossfire (V) (Virtual Block 3)", outside=["Crossfire (Defensive Shield)"]), {}) == []


def test_a_title_that_never_was_a_shield():
    assert tn.findings(VS, deck("2008-10-10", outside=["Kessel"]), {}) == []


def test_other_cards_under_the_old_starting_effects():
    assert tn.findings(VS, deck("2008-10-10", outside=["Professor (V) (Set 9)"]), {}) == []   # no shield of that title yet
    assert tn.findings(VS, deck("2012-10-12", outside=["Crossfire"]), {}) == []               # the sheet has no (V)
    assert [f[1] for f in tn.findings(VS, deck("2016-11-16", outside=["Crossfire", "Professor (V) (Set 9)"]), {})] == [
        "Crossfire", "Professor (V) (Set 9)"]


def test_starting_effects_that_took_shields_only():
    d = deck("2007-03-31", "Thrown Back (V) (Virtual Set 8: Jabba's Court) (Remastered 2006)", outside=["Crossfire"])
    assert [f[:2] for f in tn.findings(VS, d, {})] == [("not-a-shield", "Crossfire")]


def test_known_findings():
    rows = [line.split("\t") for line in tn.KNOWN.read_text("utf-8").splitlines() if line and not line.startswith("#")]
    assert rows and all(len(r) == 3 and all(r) for r in rows)
    assert len({tuple(r[:2]) for r in rows}) == len(rows)
    assert (rows[0][0], rows[0][1]) in tn.known()


def test_preview_and_unknown_dates():
    assert tn.findings(VS, deck("2020-05-02", "New (V)", "Undated", "Not a card"), {}) == []
    assert tn.findings(VS, deck(None, "New (V)"), {}) == []


def test_a_long_event():
    events = {"Cup": ["2020-01-01", "2020-06-30"]}
    assert tn.findings(VS, deck("2020-01", "New (V)", event="Cup"), events) == []
    assert tn.findings(VS, deck("2020-01", "New (V)"), events)[0][0] == "later"


def test_list(tmp_path, monkeypatch, capsys):
    with gzip.open(tmp_path / "d.gz", "wt", encoding="utf-8") as f:
        f.write(json.dumps(deck("2015-08-06", "Crossfire (V)")) + "\n")
    monkeypatch.setattr(V.Versions, "load", classmethod(lambda cls: VS))
    monkeypatch.setattr(sys, "argv", ["x", str(tmp_path / "d.gz")])
    assert tn.main() == 0
    assert capsys.readouterr().out.split("\t")[0] == "later"

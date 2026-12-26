"""Tests for version_outdated.py: only a version that prints something else makes a link out of date."""
from __future__ import annotations

import gzip
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import version_after_event as V  # noqa: E402
import version_outdated as vo  # noqa: E402


def row(title, lo, side="Dark", typ="Effect", fam="F", line="M"):
    return [title, side, typ, fam, lo, lo, False, f"test {lo}", line, False]


VS = V.Versions({
    "X (V)": row("X (V)", "2014-09-24"),
    "X (V) (PC Errata 2022 card)": row("X (V)", "2022-07-31"),
    "X (V) (PC Errata 2024 E1 card)": row("X (V)", "2024-12-30"),
    "Y": row("Y", "1998-11-01", line="D", fam="G"),
    "Y (Revised)": row("Y", "1999-12-01", line="D", fam="G"),
})


def card(text="Cancels [[Beggar]].", **kw):
    return {"game_text": text, "destiny": "3", "icons": "[[Pilot]] [[Warrior]]"} | kw


def cards(**second):
    return {"X (V)": card(), "X (V) (PC Errata 2022 card)": card(**second), "X (V) (PC Errata 2024 E1 card)": card("Cancels Beggar twice.")}


def in_force(second, day):
    r = vo.outdated(VS, cards(**second), "X (V)", day)
    return r and r[0]


def test_same_print_is_not_outdated():
    assert in_force({}, "2023-05-01") is None
    assert in_force({"text": "Cancels Beggar.", "icons": "[[Warrior]] [[Pilot]]"}, "2023-05-01") is None   # links and order of icons


@pytest.mark.parametrize("other", [{"text": "Cancels a Beggar."}, {"destiny": "4"}, {"icons": "[[Pilot]]"}])
def test_other_words_or_values_are_outdated(other):
    assert in_force(other, "2023-05-01") == "X (V) (PC Errata 2022 card)"


def test_later_text_counts_after_a_new_picture():
    assert in_force({}, "2025-05-01") == "X (V) (PC Errata 2024 E1 card)"


def test_before_the_successor():
    assert in_force({"text": "Other."}, "2022-07-01") is None


def test_same_words_as_a_slip_gives_the_card():
    vs = V.Versions(VS.rows | {"X (V) (PC Errata 2022 slip)": ["X (V)", "Dark", "Effect", "F", "2022-07-01", "2022-08-31", False, "t", "M", False]})
    c = cards(text="Other.") | {"X (V) (PC Errata 2022 slip)": card("Other.")}
    assert vo.outdated(vs, c, "X (V)", "2023-05-01")[0] == "X (V) (PC Errata 2022 card)"
    c["X (V) (PC Errata 2022 slip)"] = card("Later words.")
    assert vo.outdated(vs, c, "X (V)", "2023-05-01")[0] == "X (V) (PC Errata 2022 slip)"


def test_the_exact_day_is_younger_than_by_that_day():
    vs = V.Versions(VS.rows | {"X (V) (PC Errata 2022 E1 card)": ["X (V)", "Dark", "Effect", "F", "2022-01-01", "2022-07-31", True, "t", "M", False]})
    c = cards(text="Other.") | {"X (V) (PC Errata 2022 E1 card)": card("First words.")}
    assert vo.outdated(vs, c, "X (V)", "2023-05-01")[0] == "X (V) (PC Errata 2022 card)"


def test_announced_text_counts_from_its_day():
    c = cards(text="Other.", effective="15 August 2022<ref>post</ref>")
    assert vo.outdated(VS, c, "X (V)", "2022-08-10") is None
    assert vo.outdated(VS, c, "X (V)", "2022-08-15")[0] == "X (V) (PC Errata 2022 card)"


def test_white_border_reprint_is_no_successor():
    assert vo.outdated(VS, {}, "Y", "2005-01-01") is None


def test_version_without_a_text_is_listed():
    assert vo.outdated(VS, {}, "X (V)", "2023-05-01")[0] == "X (V) (PC Errata 2022 card)"
    assert in_force({"text": ""}, "2023-05-01") == "X (V) (PC Errata 2022 card)"


def test_list(tmp_path, monkeypatch, capsys):
    deck = {"id": 7, "page": "A deck", "date": "2025-05", "format": {"page": "Open"}, "cards": [["X (V)", 1]], "outside": []}
    with gzip.open(tmp_path / "d.gz", "wt", encoding="utf-8") as f:
        f.write(json.dumps(deck) + "\n" + json.dumps(deck | {"id": 8, "date": "2023-05"}) + "\n")
    (tmp_path / "c.jsonl").write_text("".join(json.dumps(c | {"page": p}) + "\n" for p, c in cards().items()), encoding="utf-8")
    monkeypatch.setattr(V.Versions, "load", classmethod(lambda cls: VS))
    monkeypatch.setattr(sys, "argv", ["x", str(tmp_path / "d.gz"), "--cards", str(tmp_path / "c.jsonl")])
    assert vo.main() == 0
    assert [ln.split("\t")[0] for ln in capsys.readouterr().out.splitlines()] == ["7"]

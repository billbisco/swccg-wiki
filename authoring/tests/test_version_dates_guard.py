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

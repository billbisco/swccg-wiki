"""Plain [[ ]] links to sites ("Coruscant: Imperial Square") are card links; files and categories are not."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import version_after_event as V


def titles(text):
    return [(m[1] or m[4]).strip() for m in V.LINK_RX.finditer(text)]


def test_site_with_a_colon_is_seen():
    assert titles("* 1x [[Coruscant: Imperial Square]]") == ["Coruscant: Imperial Square"]
    assert titles("* [[Tatooine: Cantina (Dark)|Tatooine: Cantina]]") == ["Tatooine: Cantina (Dark)"]


def test_files_and_categories_are_not_cards():
    assert titles("[[File:Sheet.png|800px]] [[:File:Sheet.pdf]] [[Category:2012]] [[file:x.png]]") == []


def test_card_link_template_still_works():
    assert titles("{{CardLink|Dodge|CC-L-dodge.gif}} [[Houjix]]") == ["Dodge", "Houjix"]

"""CardLink must not name an image file that does not exist (Virtual Set D shields came out as X-D-….gif)."""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import wiki_cardlink as cl  # noqa: E402


def test_virtual_set_d_shields_use_their_page_image():
    assert cl.wrap("Vote Of No Confidence", "Dark") == (
        "{{CardLink|Vote Of No Confidence|VD-D-voteofnoconfidence-2018-07-08.gif}}")
    assert cl.wrap("The Republic No Longer Functions", "Light") == (
        "{{CardLink|The Republic No Longer Functions|VD-L-therepublicnolongerfunctions-2018-07-08.gif}}")


def test_unknown_set_gives_no_image():
    card = {"side": "Dark", "set": "999", "front": {"title": "No Such Card", "imageUrl": "https://x/nosuchcard.gif"}}
    assert cl.wiki_file_name(card) is None
    assert cl.cardlink("No Such Card", cl.wiki_file_name(card)) == "[[No Such Card]]"


def test_no_scomp_card_gets_a_made_up_prefix():
    known = {c["image"] for c in json.loads((HERE.parent / "decklist-card-index.json").read_text(encoding="utf-8"))["cards"].values() if c.get("image")}
    for side in ("Light", "Dark"):
        for c in json.loads((HERE.parent / f"scomp-{side}.json").read_text(encoding="utf-8"))["cards"]:
            name = cl.wiki_file_name(c)
            assert not (name or "").startswith("X-"), c["front"]["title"]
            if str(c.get("set")) == "200d" and name:
                assert name in known, name


def test_known_sets_are_unchanged():
    assert cl.image_for("Alter", "Light") == "Premiere-L-alter.gif"

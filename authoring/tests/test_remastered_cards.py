import os, sys, pytest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools', 'remastered_cards'))
import remastered_cards as R

E = {'page': 'Elegant Lightsaber (V)', 'set': 'S', 'remaster': ['OVS17-05-Elegant Lightsaber-remaster.webp'],
     'published': [['VS17O-05-Elegant Lightsaber.png', 'Slip as published, 2009'], ['Holotable-v17.gif', 'Card image of its time']],
     'words': 'slip', 'card': '[[Inconsequential Barriers]]', 'paint': 'ok'}
PAGE = """{{Card
|versions={{Card versions/Elegant Lightsaber}}
|title=Elegant Lightsaber (V)
|image=Holotable-v17.gif
|image_note=<span class="swccg-card-image-marker" data-card-image-key="k">Original and Remastered images</span>
|image3=VS17O-05-Elegant_Lightsaber.png
|image2=OVS17-05-Elegant_Lightsaber-remaster.webp
|power=
|game_text=If total destiny > [[Defense value{{!}}defense value]], target hit.
|released=2009<ref name="a">{{x|image=not me}} [[File:a.png|20px]]</ref>
|has_refs=1
}}

[[Category:Virtual Original sets]]"""

def test_order_section_and_twice():
    t = R.apply(PAGE, E); p = R.params(t)
    assert [R.name(p[s]) for s in ('image', 'image2', 'image3')] == [R.name(E['remaster'][0]), R.name(E['published'][0][0]), 'Holotable-v17.gif']
    assert p['image_caption'] == R.CAPTION and p['remastered'] == R.INFO
    assert '|file1=VS17O-05-Elegant Lightsaber.png\n|label1=Slip as published, 2009' in p['extra_sections']
    assert '|words=' not in p['extra_sections']                              # the usual words are in the template
    assert R.apply(t, E) == t

def test_everything_else_stays():
    t = R.apply(PAGE, E); a, b = R.params(PAGE), R.params(t)
    for k in a:
        if k not in ('image', 'image2', 'image3'): assert a[k] == b[k]       # with the marker of the buttons
    assert t.endswith('}}\n\n[[Category:Virtual Original sets]]')

def test_changed_data_replaces_the_section_once():
    page = PAGE.replace('|has_refs=1', '|extra_sections=\n== Publication history ==\nText {{y|z}}.\n|has_refs=1')
    t = R.apply(R.apply(page, E), dict(E, added='the picture.'))
    assert t.count('{{Remastered card\n') == 1 and '|added=the picture.' in t and '== Publication history ==\nText {{y|z}}.' in t

def test_slip_page_gets_the_remaster():
    page = '{{Card\n|title=X\n|image=Slip_a.png\n|set=S\n}}'; e = {'remaster': ['New.png'], 'published': [['Slip a.png', 'Slip']], 'card': '[[X]]'}
    p = R.params(R.apply(page, e)); assert p['image'] == 'New.png' and p['image2'] == 'Slip_a.png'

def test_decipher_errata_card_moves_up_and_its_source_stays():
    note = "Decipher's errata as published: Glossary, p. 9"
    page = '{{Card\n|title=X\n|image=Gloss.png\n|image_caption=%s\n|play_image=Ours.png\n|play_image_label=Card made by us\n|play_image_mark=swccg.com 2026\n|lore=l\n}}' % note
    e = {'remaster': ['Ours.png'], 'published': [['Gloss.png', note]], 'words': 'errata', 'card': '[[X]]', 'mark': 'swccg.com 2026', 'caption_was': note, 'note': note}
    t = R.apply(page, e); p = R.params(t)
    assert (p['image'], p['image2'], p['image_note'], p['image_caption']) == ('Ours.png', 'Gloss.png', note, R.CAPTION)
    assert 'play_image' not in p and '|mark=swccg.com 2026' in t and R.apply(t, e) == t

def test_an_older_remaster_date_stays():
    page = PAGE.replace('|power=\n', '|remastered=by 24 October 2007\n'); t = R.apply(page, E)
    assert R.params(t)['remastered'] == 'by 24 October 2007<br />' + R.INFO and R.apply(t, E) == t

def test_unlisted_picture_stays_and_two_parameters_on_one_line():
    page = PAGE.replace('|power=\n', '|image4=Later slip.png|power=\n'); p = R.params(R.apply(page, E))
    assert p['image4'] == 'Later slip.png' and p['power'] == ''

@pytest.mark.parametrize('change', [
    lambda p, e: (p.replace('|image3=VS17O-05-Elegant_Lightsaber.png\n', ''), e),                # the slip is not there
    lambda p, e: (p.replace('|power=', '|image2_trim=20'), e),
    lambda p, e: (p.replace('|power=', '|image_caption=Another picture'), e),
    lambda p, e: (p.replace('|power=', '|play_image=Another card.png'), e),
    lambda p, e: (p, dict(e, differs='A comma.')),                                              # a difference without a source
    lambda p, e: ('#REDIRECT [[X]]', e)])
def test_refuses(change):
    with pytest.raises(R.Refuse): R.apply(*change(PAGE, E))

def test_the_image_is_the_slip_is_said_of_the_published_image():
    page = PAGE.replace('|power=\n', '|errata_history=Version 1. The image is the release-sheet slip ([[:File:a.png]]). The image may be older. The image is a CardMaker recreation.\n')
    t = R.apply(page, E); h = R.params(t)['errata_history']
    assert h == 'Version 1. The published image is the release-sheet slip ([[:File:a.png]]). The image may be older. The image is a CardMaker recreation.' and R.apply(t, E) == t

def test_a_gallery_or_a_reference_inside_a_parameter_stays_whole():
    g = '|errata_history=Text.<ref>a | b</ref><ref name="x" />\n<gallery>\nFile:a.png|Retained\nFile:b.png\nFile:c.png|image=x\n</gallery>\n'
    t = R.apply(PAGE.replace('|power=\n', g), E); assert g in t and R.apply(t, E) == t
    assert t.index('|extra_sections=') > t.index('</gallery>') and [k for k, a, b in R.card_call(t)[2]].count(None) == 0

def test_two_faces_side_by_side_are_named_below_the_pictures():
    page = '{{Card\n|title=X\n|image=F-remaster.webp\n|image2=B-remaster.webp\n|image2_layout=responsive\n}}'
    e = {'remaster': ['F-remaster.webp', 'B-remaster.webp'], 'published': [['F.png', 'Slip'], ['B.png', 'Slip, back']], 'add': ['F.png', 'B.png'], 'card': '[[X]]'}
    t = R.apply(page, e); p = R.params(t); assert p['image_note'] == 'First two pictures: ' + R.CAPTION and R.apply(t, e) == t
    assert [p[s] for s in R.SLOTS[:4]] == ['F-remaster.webp', 'B-remaster.webp', 'F.png', 'B.png']

def test_state():
    f = {R.name(E['remaster'][0])}
    assert R.state(E) == 'ready' and R.state(dict(E, paint=None)) == 'paint' and R.state(dict(E, paint=None), (), f) == 'ready' and R.state(dict(E, hand='x')) == 'hand'
    assert R.state(E, f) == 'paint' and R.state(E, f, f) == 'ready'
    w = dict(E, paint='wrong'); assert R.state(w) == 'paint' and R.state(w, (), f) == 'ready' and R.state(w, f, f) == 'ready'
    two = dict(w, remaster=E['remaster'] + ['Back.webp']); assert R.state(two, {'Back.webp'}, f) == 'paint' and R.state(two, {'Back.webp'}, {'Back.webp'}) == 'ready'
    assert R.state(dict(E, buttons=True)) == 'buttons' and R.state(dict(E, buttons=True), buttons=True) == 'ready'

def test_data():
    D = R.load(); assert len({e['page'] for e in D}) == len(D) > 1500
    for e in D:
        assert e['remaster'] and e['set'] and (e.get('hand') or e.get('card') or e.get('added')), e['page']
        assert not e.get('differs') or '<ref' in e['differs'], e['page']

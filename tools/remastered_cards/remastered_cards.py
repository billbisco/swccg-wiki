#!/usr/bin/env python3
"""Show our remastered card on the card's own wiki page, from cards.jsonl. See README.md.

The remastered card becomes the first picture, every published picture stays below it, the info box gets one line,
and the page gets the section "Remastered card" ({{Remastered card}}). All repeated words live in the templates.

  python3 remastered_cards.py list                         counts per set and state
  python3 remastered_cards.py check [filters]              read the live pages, save nothing, show what would change
  python3 remastered_cards.py save  [filters]              read each page again right before its save, then save
  python3 remastered_cards.py templates                    put templates/ on the wiki

Filters: --page TITLE (repeatable) --set NAME --limit N --state ready|paint|buttons|hand (default: ready) --seconds N (stop in time)
         --wrong FILE --done FILE   lists of picture names (one per line) with wrong paint, and compared and right (corrected ones too)
Saving needs wk.py and safe_save.py of the wiki core rules in PYTHONPATH.
"""
import argparse, collections, json, os, re, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
SLOTS = ['image'] + ['image%d' % n for n in range(2, 7)]
CAPTION, INFO = '{{Remastered card/caption}}', '{{Remastered card/info}}'
SUMMARY = 'Remastered card first, published picture below it, section "Remastered card"'
class Refuse(Exception): """the page is not what the entry was made for: nothing is changed"""

def name(v):
    v = re.sub(r'<!--.*?-->', '', v or '', flags=re.S).strip().replace('_', ' ')
    return v[:1].upper() + v[1:]

# a '|' in these never separates parameters
OPAQUE = re.compile(r'<!--.*?-->|<(ref|gallery|nowiki|pre|math|syntaxhighlight)\b[^<>]*(?<!/)>.*?</\1\s*>', re.S | re.I)

def card_call(text):
    """(start, end, [(parameter, start of its '|', end of its value)]) of the first {{Card}} call of the page"""
    m = re.search(r'\{\{\s*Card\s*(?=[|\n])', text)
    if not m: raise Refuse('no {{Card}} on the page')
    i, curly, square, bars = m.start() + 2, 1, 0, []
    while i < len(text):
        skip = OPAQUE.match(text, i)
        two = text[i:i + 2]
        if skip: i = skip.end(); continue
        if two == '{{': curly += 1; i += 2; continue
        if two == '}}':
            curly -= 1
            if not curly: break
            i += 2; continue
        if two == '[[': square += 1; i += 2; continue
        if two == ']]': square = max(0, square - 1); i += 2; continue
        if text[i] == '|' and curly == 1 and not square: bars.append(i)
        i += 1
    else: raise Refuse('{{Card}} is not closed')
    out = []
    for a, b in zip(bars, bars[1:] + [i]):
        k = re.match(r'\|\s*([A-Za-z_0-9]+)\s*=', text[a:b])
        out.append((k[1] if k else None, a, b))
    return m.start(), i, out

def params(text):
    _, _, ps = card_call(text); o = {}
    for k, a, b in ps:
        if k: o[k] = text[a:b].split('=', 1)[1].strip()       # the last one counts, as in MediaWiki
    return o

def put(text, key, value, after=None):
    """set one parameter of {{Card}}; value None takes it out; a blank or missing one is filled"""
    _, end, ps = card_call(text); mine = [(a, b) for k, a, b in ps if k == key]
    if len(mine) > 1:                                         # only the last counts: take the others out first
        a, b = mine[0]; return put(text[:a] + text[b:], key, value, after)
    if mine:
        a, b = mine[0]
        if value is None: return text[:a] + text[b:]
        tail = text[a:b][len(text[a:b].rstrip()):]
        return text[:a] + '|%s=%s' % (key, value) + (tail if '\n' in tail else '\n' + tail if text[b:b + 1] == '|' else tail) + text[b:]
    if value is None: return text
    at = next((b for k, a, b in ps if after and k == after), end)
    return text[:at] + ('' if text[:at].endswith('\n') else '\n') + '|%s=%s\n' % (key, value) + text[at:]

def section(e):
    """the call of Template:Remastered card for one entry"""
    L = ['{{Remastered card', '|remaster=' + e['remaster'][0]]
    if len(e['remaster']) > 1: L.append('|remaster2=' + e['remaster'][1])
    for n, (f, label) in enumerate(e.get('published', []), 1): L += ['|file%d=%s' % (n, f), '|label%d=%s' % (n, label)]
    for k in ('words', 'card', 'added', 'differs', 'bold', 'mark'):
        if e.get(k) and not (k == 'words' and e[k] == 'slip'): L.append('|%s=%s' % (k, e[k]))
    return '\n'.join(L) + '\n}}'

def without_section(v):
    """extra_sections without our call"""
    i = v.find('{{Remastered card\n')
    if i < 0: return v.strip()
    d, j = 0, i
    while j < len(v):
        if v[j:j + 2] == '{{': d += 1; j += 2; continue
        if v[j:j + 2] == '}}':
            d -= 1; j += 2
            if not d: break
            continue
        j += 1
    return (v[:i].rstrip() + '\n' + v[j:].lstrip()).strip()

def published_image(v):
    """'The image is the release-sheet slip' was written when the slip was the first picture of the page"""
    return re.sub(r'\bThe image (?=is the (?:[\w. -]{0,40}\b)?(?:slip|sheet)|\(the )', 'The published image ', v)

def apply(text, e):
    """the page text with the remastered card shown as entry e says; the same text again when it already is"""
    if e.get('differs') and '<ref' not in e['differs']: raise Refuse('a difference from the published card needs its source')
    was = text; p = params(text); rem = [name(x) for x in e['remaster']]
    if e.get('lead') == 'published':                          # a published picture of the whole card stays first: only the section
        x = p.get('extra_sections', ''); rest = without_section(x)
        return put(text, 'extra_sections', '\n' + (rest + '\n' if rest else '') + section(e))
    have = [name(p.get(s)) for s in SLOTS]; have = [x for x in have if x]
    odd = [k for k in p if p[k] and re.match(r'image\d?_(trim|crop|source|rotat)', k)]
    if odd: raise Refuse('cropped or turned picture: ' + ', '.join(odd))
    published = [name(f) for f, _ in e.get('published', [])]
    lost = [f for f in published if f not in have and f not in map(name, e.get('add', [])) and f != name(p.get('play_image'))]
    if lost: raise Refuse('published picture is not on the page: ' + ', '.join(lost))
    if name(p.get('play_image')) not in [''] + rem: raise Refuse('another card in play_image')
    raw = {name(p.get(s)): p[s] for s in SLOTS if p.get(s)}
    order = rem + [f for f in published if f not in rem]
    order += [f for f in have if f not in order]              # whatever else the page shows stays, after them
    if len(order) > len(SLOTS): raise Refuse('more than %d pictures' % len(SLOTS))
    given = {name(f): f for f in list(e['remaster']) + [f for f, _ in e.get('published', [])]}
    for n, s in enumerate(SLOTS):
        want = order[n] if n < len(order) else None
        if want != (name(p.get(s)) or None):
            # blank parameters stay blank: '|image2=' is harmless, and taking lines out makes the change harder to read
            text = put(text, s, raw.get(want) or given.get(want) if want else ('' if s in p else None), after=SLOTS[n - 1] if n else 'title')
    cap = p.get('image_caption', '')
    if cap != CAPTION:
        if cap and cap not in (e.get('caption_was'), e.get('note')): raise Refuse('the first picture has another caption: ' + cap[:80])
        text = put(text, 'image_caption', CAPTION, after='image')
    # with two pictures side by side {{Card}} shows no caption, but the note below them
    first = ('First two pictures: ' if len(rem) > 1 else 'First picture: ') + CAPTION if p.get('image2_layout') else ''
    note = p.get('image_note', '')
    for x in (first, e.get('note')):
        if x and x not in note: note = (note + '<br />' + x) if note else x
    if note != p.get('image_note', ''): text = put(text, 'image_note', note, after='image_caption')
    for k in ('play_image', 'play_image_label', 'play_image_mark'):
        if k in p: text = put(text, k, None)
    r = p.get('remastered', '')
    if INFO not in r: text = put(text, 'remastered', r + '<br />' + INFO if r else INFO)
    x = p.get('extra_sections', ''); rest = without_section(x)
    text = put(text, 'extra_sections', '\n' + (rest + '\n' if rest else '') + section(e))
    h = params(text).get('errata_history', '')
    if published and published_image(h) != h: text = text.replace(h, published_image(h), 1)
    q = params(text); now = [name(q.get(s)) for s in SLOTS]
    gone = [f for f in have + published + rem if f not in now]
    if gone: raise Refuse('a picture would be lost: ' + ', '.join(gone))      # never hide a published slip
    keep = lambda d: {k: v for k, v in d.items() if v and k not in SLOTS and k not in
                      ('image_caption', 'image_note', 'play_image', 'play_image_label', 'play_image_mark', 'remastered', 'extra_sections')}
    if published: p['errata_history'] = published_image(p.get('errata_history', ''))
    bare = lambda t: [t[a:b] for k, a, b in card_call(t)[2] if k is None]
    if keep(p) != keep(q) or bare(was) != bare(text): raise Refuse('something else on the page would change')
    return text

def load(path=os.path.join(HERE, 'cards.jsonl')):
    return [json.loads(l) for l in open(path, encoding='utf-8') if l.strip()]
def names(path):
    return {name(l) for l in open(path, encoding='utf-8') if l.strip() and l[0] != '#'} if path else set()
def state(e, wrong=(), done=(), buttons=False):
    """ready: may be saved | paint: waits for its picture | buttons: waits for the viewer that opens on the remaster | hand: someone has to look at the page first"""
    if e.get('hand'): return 'hand'
    f = {name(x) for x in e['remaster']}; bad = f & set(wrong)
    if e.get('paint') == 'wrong': bad = bad or f
    if not bad <= set(done) or not bad and e.get('paint') != 'ok' and not f <= set(done): return 'paint'
    return 'buttons' if e.get('buttons') and not buttons else 'ready'

def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('do', choices=('list', 'check', 'save', 'templates')); a.add_argument('--page', action='append')
    a.add_argument('--set'); a.add_argument('--limit', type=int); a.add_argument('--state', default='ready')
    a.add_argument('--seconds', type=float); a.add_argument('--wrong'); a.add_argument('--done'); a.add_argument('--log', default='saved.tsv')
    a.add_argument('--buttons', action='store_true', help='the new chrome/card-image-viewer.js is live: pages with buttons are ready too')
    a.add_argument('--again', action='store_true', help='also the pages that the log has'); o = a.parse_args(argv)
    wrong, done = names(o.wrong), names(o.done); E = load(); t0 = time.time()
    if o.do == 'list':
        C = collections.defaultdict(collections.Counter)
        for e in E: C[e['set']][state(e, wrong, done, o.buttons)] += 1; C['all'][state(e, wrong, done, o.buttons)] += 1
        for s in sorted(C, key=lambda s: (s == 'all', s)): print('%-45s %5d  ' % (s, sum(C[s].values())), dict(C[s]))
        return 0
    import wk, safe_save
    if o.do == 'templates':
        for f in sorted(os.listdir(os.path.join(HERE, 'templates'))):
            new = open(os.path.join(HERE, 'templates', f), encoding='utf-8').read().rstrip('\n')
            t = 'Template:' + {'Remastered_card_caption.wiki': 'Remastered card/caption', 'Remastered_card_info.wiki': 'Remastered card/info', 'Remastered_card_doc.wiki': 'Remastered card/doc'}.get(f, 'Remastered card')
            if wk.text(t) is None: r = safe_save.create(wk.call, wk.token, t, new, 'Section for our remastered cards', review=wk.review)
            else: r = safe_save.save(wk.call, wk.token, t, lambda old: new, 'Section for our remastered cards', review=wk.review)
            print(t, r.status, r.detail)
        return 0
    if o.page: E = [e for e in E if e['page'] in o.page]
    else: E = [e for e in E if state(e, wrong, done, o.buttons) == o.state and (not o.set or e['set'] == o.set)]
    had = {l.split('\t')[0] for l in open(o.log, encoding='utf-8')} if os.path.exists(o.log) and not o.again else set()
    E = [e for e in E if e['page'] not in had or o.page]; left = len(E); E = E[:o.limit] if o.limit else E; bad = n = 0
    if o.do == 'check':
        for i in range(0, len(E), 50):
            r = wk.call(action='query', prop='revisions', rvprop='ids|content', rvslots='main', titles='|'.join(e['page'] for e in E[i:i + 50]))
            live = {p['title']: p['revisions'][0]['slots']['main']['content'] for p in r['query']['pages'] if p.get('revisions')}
            for e in E[i:i + 50]:
                try: v = 'GONE' if e['page'] not in live else 'SAME' if apply(live[e['page']], e) == live[e['page']] else 'WOULD CHANGE'
                except Refuse as x: v = 'REFUSED ' + str(x)
                bad += v[:4] in ('GONE', 'REFU'); print(e['page'], '|', v)
        print('pages', len(E), 'not possible', bad); return 1 if bad else 0
    for e in E:
        if o.seconds and time.time() - t0 > o.seconds: break
        why = []
        def build(live):
            try: return apply(live, e)
            except Refuse as x: why.append(str(x)); return None
        r = safe_save.save(wk.call, wk.token, e['page'], build, SUMMARY, review=wk.review); n += 1
        if r.status in ('OK', 'MERGED', 'SAME'):
            with open(o.log, 'a', encoding='utf-8') as f: f.write('%s\t%s\t%s\n' % (e['page'], r.status, r.new or r.base))
        else: bad += 1
        print(r.status, e['page'], r.detail, *why, flush=True)
    print('done', n, 'left', left - n, 'problems', bad); return 1 if bad else 0
if __name__ == '__main__': sys.exit(main())

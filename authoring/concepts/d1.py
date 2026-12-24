"""Story #1755, link pass (d1): link game concept terms on card pages and in the wiki's own articles.
transform(title, text) -> text. Pure and idempotent; only link markup changes, never the rendered words.
Data: d1_terms.json (term regex -> concept page; edit or drop entries freely), d1_names.json (card names to protect),
d1_fixes.json (wrong link target in game text -> right target), d1_noarticles.json (articles left alone)."""
import json, os, re

_D = os.path.dirname(os.path.abspath(__file__))
def _load(n):
    with open(os.path.join(_D, n), encoding='utf-8') as f:
        return json.load(f)

_TERMS = _load('d1_terms.json')['terms']
_FIX = _load('d1_fixes.json')
_NAMES = _load('d1_names.json')
MAX = 8

PARAM = r'(\n\|%s=)(.*?)(?=\n\|[a-z_0-9]+=|\n\}\}\s*(?:\n|$))'
_P = {k: re.compile(PARAM % k, re.S) for k in ('game_text', 'rulings', 'notes', 'language')}
_CARD = re.compile(r'(?m)^\{\{Card\s*$')
_LINK = re.compile(r'\[\[([^\]|{#]+)(#[^\]|{]*)?((?:\{\{!\}\}|\|)[^\]]*)?\]\]')

L, R = r'(?<![\w-])', r'(?![\w-])'
for _t in _TERMS:
    rx = _t['re']
    _t['rx'] = re.compile(L + '(?:' + rx + ')' + R)
    _t['ci'] = re.compile(L + '(?:' + rx + ')' + R, re.I) if _t.get('cap') else None
    _t['art'] = re.compile(L + '(?:' + _t['article_re'] + ')' + R) if _t.get('article_re') else None
    _t['na'] = re.compile(_t['not_after']) if _t.get('not_after') else None
    _t['nb'] = re.compile('(?:' + _t['not_before'] + r')$') if _t.get('not_before') else None
    _t['ra'] = re.compile(_t['only_after']) if _t.get('only_after') else None
    _t['nr'] = re.compile(_t['near']) if _t.get('near') else None
    _t['rb'] = re.compile('(?:' + _t['only_before'] + r')$') if _t.get('only_before') else None

_NAMERX = re.compile(r'(?<![\w-])(?:' + '|'.join(
    re.escape(n).replace("'", "['’]") for n in sorted(_NAMES, key=len, reverse=True)) + r')(?![\w-])')
# text that is never searched: refs, comments, tags with their content, templates, links, icons in brackets,
# urls, bold text, double-quoted words (quotations and card names)
_MASK = [re.compile(p, re.S | re.I) for p in (
    r'<!--.*?-->', r'<ref\b[^>]*/>', r'<ref\b[^>]*>.*?</ref>',
    r'<(nowiki|code|pre|gallery|math|blockquote|poem|syntaxhighlight|q)\b[^>]*>.*?</\1>', r'<[^>]+>',
    r'\{\|.*?\n\|\}', r'\{\{(?:[^{}]|\{\{[^{}]*\}\})*\}\}', r'\[\[(?:[^\[\]]|\[\[[^\]]*\]\])*\]\]', r'\[[^\[\]]*\]',
    r'https?://\S+', r"'''.*?'''", r'"[^"\n]*"', r'“[^”\n]*”', r'(?m)^=+.*?=+\s*$')]
_START = re.compile(r'(?:^|[.:;?!)\n]\s*|\bOR\s+|/\s*|[*•▲▼]\s*|\band/or\s+)$')

def _mask(s):
    for m in _MASK:
        s = m.sub(lambda q: re.sub(r'[^\n]', '\x00', q.group(0)), s)
    return _NAMERX.sub(lambda q: '\x00' * len(q.group(0)), s)

def _find(t, masked, scope='game'):
    if scope == 'article' and t['art']: return t['art'].search(masked)
    rx = t['ci'] or t['rx']
    for m in rx.finditer(masked):
        b, a = masked[max(0, m.start() - 90):m.start()], masked[m.end():m.end() + 90]
        if t['ci'] and not t['rx'].fullmatch(m.group(0)) and not _START.search(b): continue
        if t['nb'] and t['nb'].search(b): continue
        if t['na'] and t['na'].match(a): continue
        if t['rb'] and not t['rb'].search(b): continue
        if t['ra'] and not t['ra'].match(a): continue
        if t['nr'] and not t['nr'].search(re.split(r'[.;]\s', b)[-1] + '␟' + re.split(r'[.;]\s', a)[0]): continue
        return m
    return None

_TARGETS = {t['to'] for t in _TERMS}
def _linked(s):
    out = set()
    for a, sec, _ in _LINK.findall(s):
        a = a.strip().replace('_', ' ')
        a = a[:1].upper() + a[1:]
        out.add(a + sec if a + sec in _TARGETS else a)
    return out & _TARGETS

def _wrap(to, shown, pipe):
    return '[[%s]]' % shown if shown == to else '[[%s%s%s]]' % (to, pipe, shown)

def link_terms(s, done, pipe, scope):
    """Link the first occurrence of each term in s whose page is not in done. Adds the new pages to done."""
    masked = _mask(s)
    room = MAX - len(_linked(s))
    hits = {}
    for t in _TERMS:
        if t['to'] in done or scope in t.get('skip', ()): continue
        m = _find(t, masked, scope)
        if m and (t['to'] not in hits or m.start() < hits[t['to']][0]):
            hits[t['to']] = (m.start(), m.end(), t.get('n', 0))
    got = sorted(hits.items(), key=lambda h: (h[1][2], h[1][0]))
    keep, spans = [], []
    # overlapping matches: the longer one wins
    for to, (a, b, n) in sorted(got, key=lambda h: h[1][0] - h[1][1]):
        if all(b <= x or a >= y for x, y in spans):
            spans.append((a, b)); keep.append((n, a, b, to))
    keep = sorted(keep)[:max(0, room)]
    for n, a, b, to in sorted(keep, key=lambda k: -k[1]):
        s = s[:a] + _wrap(to, s[a:b], pipe) + s[b:]
        done.add(to)
    return s

def _plain(s):
    return _LINK.sub(lambda q: re.sub(r'^(\{\{!\}\}|\|)', '', q.group(3)) if q.group(3) else q.group(1) + (q.group(2) or ''), s)

def fix_links(title, s):
    """Leaves text inside <nowiki> alone."""
    return ''.join(p if p.startswith('<nowiki>') else _fix(title, p)
                   for p in re.split(r'(<nowiki>.*?</nowiki>)', s, flags=re.S))

def _fix(title, s):
    """Correct links in game text that point at an unrelated card."""
    for f in _FIX:
        if f.get('page') and not re.search(f['page'], title): continue
        s = re.sub(f['re'], f['to'], s)
    return re.sub(r'\[\[([^\]|{]+)\{\{!\}\}\1\]\]', r'[[\1]]', s)

def _card(title, text):
    done = {title}
    m = {}
    for k in ('game_text', 'rulings', 'notes'):
        q = _P[k].search(text)
        if q: done |= _linked(q.group(2)) if k != 'game_text' else set()
    q = _P['game_text'].search(text)
    if q:
        s = fix_links(title, q.group(2))
        done |= _linked(s)
        s = link_terms(s, done, '{{!}}', 'game')
        text = text[:q.start(2)] + s + text[q.end(2):]
    for k in ('rulings', 'notes'):
        q = _P[k].search(text)
        if q:
            s = link_terms(q.group(2), done, '{{!}}', k)
            text = text[:q.start(2)] + s + text[q.end(2):]
    return text

_CATS = re.compile(r'\[\[Category:\s*(?:Personas|Species|Characteristics|Sets|Decipher sets|Current Virtual sets|Virtual Legacy sets|'
                   r'Virtual Original sets|Cancelled sets|Formats|History|Game|Collecting|Card production|Meta|Reflections Gold)\s*[\]|]')
_NOCATS = re.compile(r'\[\[Category:\s*[^\]|]*(?:[Dd]ecklists|[Tt]ournament|decks|Players|People|Squadron Members|Championship|Transcripts|'
                     r'employees|Interviews|League|Teams|Events|The Outer Rim|Strategy|Game concepts|Card types|Rules|Podcasts|Video|Magazines)')
_NOTITLE = _load('d1_noarticles.json')
_STOP = re.compile(r'(?m)^=+\s*(?:Original|Transcri|Full text|References|See also|Sources|Text of|Card list|Cards|External|Notes|Strategy)[^\n]*$')

def is_article(title, text):
    return bool(_CATS.search(text)) and not _NOCATS.search(text) and title not in _NOTITLE and not re.match(r'\s*#REDIRECT', text, re.I)

def _article(title, text):
    q = _STOP.search(text)
    n = q.start() if q else len(text)
    done = {title} | _linked(text)
    return link_terms(text[:n], done, '|', 'article') + text[n:]

def transform(title, text):
    if _CARD.search(text):
        return _card(title, text)
    if is_article(title, text):
        return _article(title, text)
    return text

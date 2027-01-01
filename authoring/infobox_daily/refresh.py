#!/usr/bin/env python3
"""Writes the generated infobox data of the card articles again, so that a new, renamed or corrected card page gets it by itself.

  python3 refresh.py --gemp /opt/gemp-swccg [--dry] [--limit 200] [--work FOLDER [--reuse]] [--container swccg_wiki]

Runs every night on the server, as the last part of ops/wiki-decks/run.sh, hours before infobox_daily.py checks the same data. It writes
  Template:Card characteristic/data/<letter>   species and characteristics (../characteristics/infobox.py)
  Template:Card capacity/data/<letter>         capacity and permanent pilots (../capacity/capacity.py)
  Template:Card group/data/<letter>            weapon, device, starship, vehicle and creature groups (../groups)
  the generated table in an article of a weapon or device group (Cannon, Laser cannon, ...); the rest of the article stays
  Card:<GEMP id>                               addresses that are missing, dead or wrong (../card_links)
and only what differs. What needs a person is left to the daily check: a species without a page, a lore text without a decision, a card
id that no article claims.

It stops before it writes anything when more than --limit lines would change or a data page would lose more than a tenth of its cards (and more than three): then
look at why first. It reads the wiki signed out and saves with ../decks/save_card_decks.php. Ends with 1 when something went wrong."""
import argparse, collections, json, os, re, shutil, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); AUTH = os.path.dirname(HERE)
sys.path[:0] = [HERE, os.path.join(AUTH, 'decks')]
SUMMARY = 'Infobox data made again from the card articles'
TABLE = re.compile(r'\{\| class="wikitable sortable (card-group(?:-permanent)?)"\n.*?\n\|\}', re.S)
ENTRY = re.compile(r'^\|(?!#default=)(.+)$', re.M)
class Stop(Exception): pass

def run(args, cwd, env):
    r = subprocess.run([sys.executable] + args, cwd=cwd, env=env, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=1500)
    if r.returncode or 'Traceback (most recent call last)' in r.stderr: raise Stop('%s: %s' % (args[0], (r.stderr or r.stdout).strip()[-300:]))
def buckets(folder, template):
    return {template + f[7:-5]: open(os.path.join(folder, f), encoding='utf-8').read() for f in sorted(os.listdir(folder)) if re.fullmatch(r'bucket_[A-Z0]\.wiki', f)}
def generate(work, data, gemp):
    """({page: new text}, {article: {class: table}})"""
    tools = os.path.join(work, 'tools'); shutil.rmtree(tools, ignore_errors=True)
    for d in ('characteristics', 'capacity', 'groups'): shutil.copytree(os.path.join(AUTH, d), os.path.join(tools, d))
    env = dict(os.environ, CH_DATA=data, GEMP=gemp, CH_TOOLS=os.path.join(tools, 'characteristics'), PYTHONDONTWRITEBYTECODE='1', PYTHONIOENCODING='utf-8')
    out = {k: os.path.join(work, 'out', k) for k in ('characteristic', 'capacity', 'group')}
    shutil.rmtree(os.path.join(work, 'out'), ignore_errors=True)
    for p in out.values(): os.makedirs(p)
    run(['infobox.py', out['characteristic']], os.path.join(tools, 'characteristics'), env)
    run(['capacity.py', out['capacity']], os.path.join(tools, 'capacity'), env)
    run(['gout.py', '../out'], os.path.join(tools, 'groups/ships/src'), env)
    run(['build.py'], os.path.join(tools, 'groups/weapons'), env); run(['merge_groups.py', out['group']], os.path.join(tools, 'groups/weapons'), env)
    pages = {}
    for k, p in out.items(): pages.update(buckets(p, 'Template:Card %s/data/' % k))
    arts = {}; folder = os.path.join(tools, 'groups/weapons/out/pages')
    for f in sorted(os.listdir(folder)):
        t = open(os.path.join(folder, f), encoding='utf-8').read(); arts[f[:-5]] = {m.group(1): m.group(0) for m in TABLE.finditer(t)}
    return pages, arts
def put_tables(live, tables):
    """the article with its generated tables replaced; None when the article and the generator don't have the same tables"""
    if sorted(m.group(1) for m in TABLE.finditer(live)) != sorted(tables): return None
    return TABLE.sub(lambda m: tables[m.group(1)], live)
def differing(a, b):
    x, y = collections.Counter(a.split('\n')), collections.Counter(b.split('\n'))
    return sum((x - y).values()) + sum((y - x).values())
def choose(want, now, limit):
    """{page: text} to write. want: {page: new text}, now: {page: (text, ...)}"""
    todo = {t: x for t, x in want.items() if t not in now or now[t][0].strip() != x.strip()}
    for t, x in todo.items():
        if '/data/' in t and t in now:
            a, b = len(ENTRY.findall(now[t][0])), len(ENTRY.findall(x))
            if b < a - max(3, a // 10): raise Stop('%s would go from %d cards to %d: nothing was written' % (t, a, b))
    n = sum(differing(now[t][0] if t in now else '', x) for t, x in todo.items())
    if n > limit: raise Stop('%d lines on %d pages would change, more than %d: nothing was written. Look at why, then run refresh.py by hand with a higher --limit' % (n, len(todo), limit))
    return todo
def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--gemp', required=True); ap.add_argument('--work'); ap.add_argument('--reuse', action='store_true')
    ap.add_argument('--dry', action='store_true'); ap.add_argument('--limit', type=int, default=200); ap.add_argument('--container', default='swccg_wiki'); a = ap.parse_args()
    import infobox_daily as D, publish_card_decks as P
    work = os.path.abspath(a.work or tempfile.mkdtemp(prefix='infobox-refresh-')); data = os.path.join(work, 'data'); os.makedirs(data, exist_ok=True)
    env = dict(os.environ, CH_DATA=data, PYTHONIOENCODING='utf-8', PYTHONDONTWRITEBYTECODE='1')
    try:
        bad = None if a.reuse else D.inputs(a.gemp, data, env)
        if bad: raise Stop(bad)
        want, arts = generate(work, data, a.gemp)
        report = os.path.join(work, 'links.json')
        rc, out = D.child([os.path.join(AUTH, 'card_links', 'card_links.py'), '--gemp', a.gemp, '--cards', os.path.join(data, 'wiki_cards.jsonl'), '--report', report], env, 1500)
        if rc not in (0, 1): raise Stop('card addresses: ' + out.strip()[-300:])
        want.update({'Card:' + i: '#REDIRECT [[%s]]' % p for i, kind, h, p in json.load(open(report, encoding='utf-8'))['problems'] if p and not kind.startswith('TARGET GONE')})
        now = P.read_pages(list(want) + list(arts)); notes = []
        for t, tables in arts.items():
            new = put_tables(now[t][0], tables) if t in now else None
            if new is None: notes.append('%s: its tables are not those of the generator' % t)
            else: want[t] = new
        todo = choose(want, now, a.limit)
        print('Infobox data: %d pages compared, %d %s%s' % (len(want), len(todo), 'would change' if a.dry else 'to write', ''.join('\n  ' + t for t in todo)), flush=True)
        if todo and not a.dry: P.save(a.container, todo, now, summary=SUMMARY)
        if notes: raise Stop('; '.join(notes))
    finally:
        if not a.work: shutil.rmtree(work, ignore_errors=True)
if __name__ == '__main__':
    try: main()
    except Exception as e: sys.exit('Infobox data: %s' % (e if str(e) else type(e).__name__))

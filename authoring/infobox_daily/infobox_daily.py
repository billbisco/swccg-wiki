'''Daily check of the generated infobox data and of the Card:<GEMP id> addresses. Reads only, signed out.

  python3 infobox_daily.py --gemp <swccg-gemp folder> [--work <folder>] [--report <file>]

1. builds the inputs in a work folder: every card article (../characteristics/dump_wk.py), version order and set pages
   (../characteristics/fetch.py), GEMP's species, the Players Committee card data;
2. runs every line of checks.txt (a new check = a new line, no change here);
3. prints a short report. Exit 0: all in order. 1: at least one check found drift. 2: a check could not run, so nothing is
   known about it; try again before acting on it.

The existing scripts import a signed-in helper called wkq. Here each one runs with a signed-out stand-in: it can only read,
sends at most one request a second to the wiki, and refuses to edit. --reuse keeps the work folder's inputs (for testing).'''
import sys, os, re, json, time, shutil, argparse, subprocess, tempfile, types
HERE = os.path.dirname(os.path.abspath(__file__))
CHAR = os.path.normpath(os.path.join(HERE, '..', 'characteristics'))
API = 'https://swccg.com/wiki/api.php'
UA = 'swccg-wiki-reader/1.0'
PC = 'https://raw.githubusercontent.com/swccgpc/swccg-card-json/main/%s.json'
LOWEST = 14000          # fewer card articles than this means the read was cut short, not that cards vanished

def stop(msg): print(msg, file=sys.stderr); sys.exit(3)

# ---- the stand-in used inside each child process -------------------------------------------------------------------------
def install_reader():
    import urllib.request, urllib.parse, urllib.error
    real, last = urllib.request.urlopen, [0.0]
    def paced(req, *a, **k):
        url = req.full_url if hasattr(req, 'full_url') else req
        if 'swccg.com' not in url.split('/')[2]: return real(req, *a, **k)
        for n in range(5):
            wait = last[0] + float(os.environ.get('WK_GAP', '1.0')) - time.time()
            if wait > 0: time.sleep(wait)
            last[0] = time.time()
            try: return real(req, *a, **k)
            except urllib.error.HTTPError as e:
                if e.code not in (429, 500, 502, 503, 504) or n == 4: raise
            except (urllib.error.URLError, ConnectionError, TimeoutError):
                if n == 4: raise
            time.sleep(10 * (n + 1))
    urllib.request.urlopen = paced
    def raw(url, data=None):
        r = urllib.request.Request(url, data=data, headers={'User-Agent': UA})
        with urllib.request.urlopen(r, timeout=120) as f: return f.read()
    def ask(k):
        if k.get('action') not in ('query', 'expandtemplates'): stop('read only: action=%s refused' % k.get('action'))
        r = json.loads(wk.raw(API, urllib.parse.urlencode({'format': 'json', 'maxlag': 5, **k}).encode()))
        for n in range(6):
            if (r.get('error') or {}).get('code') != 'maxlag': break
            time.sleep(10); r = json.loads(wk.raw(API, urllib.parse.urlencode({'format': 'json', 'maxlag': 5, **k}).encode()))
        if 'error' in r: stop('wiki answered with an error: ' + str(r['error'].get('code')))
        return r
    def no(*a, **k): stop('read only: no edits')
    wk = types.SimpleNamespace(API=API, raw=raw, token=no, review=no)
    wk.call = lambda post=False, **k: ask({'formatversion': 2, **k}) if not post else no()
    m = types.ModuleType('wkq'); m.wk = wk
    def q(**k): k.pop('format', None); return ask(k)
    m.q = q; sys.modules['wkq'] = m

if len(sys.argv) > 2 and sys.argv[1] == '--child':
    import runpy
    install_reader()
    sys.argv = sys.argv[2:]
    sys.path.insert(0, os.path.dirname(os.path.abspath(sys.argv[0])))
    runpy.run_path(sys.argv[0], run_name='__main__')
    sys.exit(0)

# ---- the daily run -------------------------------------------------------------------------------------------------------
def child(args, env, limit):
    '''(exit code, output). 1 is a finding only when the script finished; a crash (traceback, refusal) becomes 2.'''
    try:
        r = subprocess.run([sys.executable, os.path.abspath(__file__), '--child'] + args, env=env, text=True, timeout=limit,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    except subprocess.TimeoutExpired: return 2, 'took longer than %d seconds' % limit
    if r.returncode not in (0, 1) or 'Traceback (most recent call last)' in r.stderr: return 2, r.stdout + (r.stderr.strip().split('\n')[-1] or 'stopped with code %d' % r.returncode)
    return r.returncode, r.stdout
def gemp_species(gemp, data):
    names = dict(re.findall(r'^\s+([A-Z0-9_]+)\("([^"]+)"', open(os.path.join(gemp, 'src/gemp-swccg-common/src/main/java/com/gempukku/swccgo/common/Species.java'), encoding='utf-8').read(), re.M))
    src = os.path.join(gemp, 'src/gemp-swccg-cards/src/main/resources/card_blueprint_database.json')
    db = json.load(open(src, encoding='utf-8')); shutil.copyfile(src, os.path.join(data, 'card_blueprint_database.json'))    # characteristics/extra.py and groups/ read it there
    sp = {}
    for c in db:
        v = c.get('species')
        if v: sp[c['cardId']] = v if isinstance(v, list) else [v]
    if len(names) < 50 or len(sp) < 300: raise ValueError('GEMP species data looks incomplete')
    json.dump(names, open(os.path.join(data, 'species_names.json'), 'w')); json.dump(sp, open(os.path.join(data, 'gemp_species.json'), 'w'))
def inputs(gemp, data, env):
    import urllib.request
    cards = os.path.join(data, 'wiki_cards.jsonl')
    for f in (cards, cards + '.cont'):
        if os.path.exists(f): os.remove(f)
    for n in range(20):                     # dump_wk.py stops after 150 seconds and carries on where it was
        rc, out = child([os.path.join(CHAR, 'dump_wk.py'), cards], env, 400)
        if rc: return 'reading the card articles: ' + out.strip()[-300:]
        if 'DONE' in out: break
    else: return 'reading the card articles did not finish'
    seen = {}
    for l in open(cards, encoding='utf-8'): seen.setdefault(json.loads(l)['page'], l)      # a page edited meanwhile may come twice
    if len(seen) < LOWEST: return 'only %d card articles were read' % len(seen)
    open(cards, 'w', encoding='utf-8').writelines(seen.values())
    for f in ('Light', 'Dark'):
        b = urllib.request.urlopen(urllib.request.Request(PC % f, headers={'User-Agent': UA}), timeout=120).read()
        json.loads(b); open(os.path.join(data, f + '.json'), 'wb').write(b)
    gemp_species(gemp, data)
    rc, out = child([os.path.join(CHAR, 'fetch.py')], env, 900)
    if rc: return 'reading version order and set pages: ' + out.strip()[-300:]
def main():
    a = argparse.ArgumentParser(); a.add_argument('--gemp', required=True); a.add_argument('--work'); a.add_argument('--report')
    a.add_argument('--reuse', action='store_true'); a.add_argument('--lines', type=int, default=15); a = a.parse_args()
    work = a.work or tempfile.mkdtemp(prefix='infobox-daily-'); data = os.path.join(work, 'data'); os.makedirs(data, exist_ok=True)
    env = dict(os.environ, CH_DATA=data, PYTHONIOENCODING='utf-8', PYTHONDONTWRITEBYTECODE='1'); t0 = time.time(); out = []; worst = 0
    try:
        if not a.reuse:
            try: bad = inputs(a.gemp, data, env)
            except Exception as e: bad = 'inputs: %s: %s' % (type(e).__name__, e)
            if bad: print('Infobox data: COULD NOT CHECK\n' + bad); return 2
        fill = dict(authoring=os.path.dirname(HERE), cards=os.path.join(data, 'wiki_cards.jsonl'), gemp=a.gemp, data=data)
        for l in open(os.path.join(HERE, 'checks.txt'), encoding='utf-8'):
            if not l.strip() or l[0] == '#': continue
            name, cmd = [x.strip() for x in l.split('|', 1)]
            rc, o = child([x.format(**fill) for x in cmd.split()], env, 1500)
            rc = rc if rc in (0, 1) else 2; worst = max(worst, rc); ls = [x for x in o.strip().split('\n') if x.strip()]
            out.append('%s: %s' % (name, ('in order', 'DRIFT', 'COULD NOT CHECK')[rc]))
            if rc and len(ls) > a.lines: out += ['  ' + x[:300] for x in ls[:a.lines - 3]] + ['  ... %d more lines' % (len(ls) - a.lines)] + ['  ' + x[:300] for x in ls[-3:]]
            else: out += ['  ' + x[:300] for x in (ls if rc else ls[-1:])]
        out.append('%d card articles, %d seconds' % (sum(1 for _ in open(fill['cards'], encoding='utf-8')), time.time() - t0))
        print('\n'.join(out))
        if a.report: open(a.report, 'w', encoding='utf-8').write('\n'.join(out) + '\n')
        return worst
    finally:
        if not a.work: shutil.rmtree(work, ignore_errors=True)
if __name__ == '__main__': sys.exit(main())

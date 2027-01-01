'''Do the wiki's live settings still match the copies saved in this repository?

  python3 check_drift.py                 on the server: compare the live files with manifest.json. Reads only.
  python3 check_drift.py --write         in a checkout: rebuild manifest.json after changing a saved copy
  python3 check_drift.py --saved         in a checkout: is manifest.json up to date with the saved copies?

Prints file names and line counts, never contents. Exit 0: all match. 1: something differs. 2: a file could not be read.
Files are compared in a normal form: comments, blank lines and spacing do not count, and passwords, keys, server addresses
and the data volume's number are replaced by a fixed word on both sides. So a saved copy may shorten a comment and blank
a password and still match, while a changed setting is always caught.

A section of a live PHP file between "# >>> name" and "# <<< name" can be left out of the saved copy: a comment line
"# private section <hash>" stands in its place. --hash FILE prints the hashes of a live file's sections. A change in such a
section is caught like any other.

Options for tests: --root DIR reads /opt/swccg-wiki and /var/www/swccg.com under DIR; --no-container skips the files that
live inside the wiki container.'''
import sys, os, re, json, hashlib, argparse, subprocess
HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.normpath(os.path.join(HERE, '..', '..'))
MANIFEST = os.path.join(HERE, 'manifest.json')
W, C = '/opt/swccg-wiki/', 'ops/wiki-config/'
# live file, saved copy, form
FILES = [(W + 'extra-settings.php', 'authoring/extra-settings.php', 'php'), (W + 'SwccgChrome.php', 'wiki/SwccgChrome.php', 'php'),
         (W + 'swccg_signin.py', 'authoring/swccg_signin.py', 'exact'), (W + 'logo/swccg-wiki-logo.png', C + 'swccg-wiki-logo.png', 'exact'),
         ('/var/www/swccg.com/robots.txt', C + 'robots.txt', 'hash')]
FILES += [(W + f, C + f, 'php') for f in ('LocalSettings.php', 'caching-settings.php', 'flaggedrevs-settings.php', 'sso-settings.php')]
FILES += [(W + f, C + f, 'hash') for f in ('docker-compose.yml', 'docker-compose.localsettings.yml', 'apache-wiki-prefix.conf')]
FILES += [('container:swccg_wiki:/usr/local/etc/php/conf.d/' + f, C + 'php-ini/' + f, 'ini') for f in ('zz-caching.ini', 'zz-php2shell.ini')]
FOLDERS = [(W + 'chrome', 'chrome'), (W + 'extensions/SwccgSso', 'wiki/extensions/SwccgSso')]      # every file, compared exactly
NOT_LIVE = {'chrome/PILOT-443.md'}                                                                 # notes kept only here
LEFTOVER = re.compile(r'\.(bak|pre)[-.]|\.bak$|~$|__pycache__')

SECRET = re.compile(r'''(\$\w*(?:password|secret|upgradekey|token|salt|dsn|smtp|credential|apikey)\w*\s*=\s*|(?:password|secret|token|dsn|smtp_pass)\w*['"]\s*=>\s*)('(?:[^'\\]|\\.)*'|"(?:[^"\\]|\\.)*")''', re.I)
YSECRET = re.compile(r'^(\s*-?\s*\w*(?:PASSWORD|SECRET|TOKEN|SALT|DSN|SMTP)\w*\s*[:=]\s*)(?!\$\{\w+\}\s*$)(\S.*)$', re.I)
ADDR = re.compile(r'(?<![\d.])(?!127\.0\.0\.1(?!\d)|0\.0\.0\.0(?!\d))\d{1,3}(?:\.\d{1,3}){3}(?![\d.])')
def php_code(t):
    '''PHP source without comments; strings are left alone'''
    o, i, n = [], 0, len(t)
    while i < n:
        c = t[i]
        if c in '\'"':
            j = i + 1
            while j < n and t[j] != c: j += 2 if t[j] == '\\' else 1
            o.append(t[i:j + 1]); i = j + 1
        elif t.startswith('/*', i): j = t.find('*/', i + 2); i = n if j < 0 else j + 2; o.append(' ')
        elif t.startswith('//', i) or (c == '#' and not t.startswith('#[', i)):
            j = t.find('\n', i); i = n if j < 0 else j
        else: o.append(c); i += 1
    return ''.join(o)
SECTION = re.compile(r'(?ms)^# >>> ([\w-]+).*?^# <<< \1[^\n]*$')
PRIVATE = re.compile(r'(?m)^# private section ([0-9a-f]{64})\b.*$')
def section_hash(t): return hashlib.sha256('\n'.join(normal(t.encode(), 'php', ())).encode()).hexdigest()
def normal(b, form, private=()):
    '''list of lines that count. private: hashes of sections that the saved copy only names; the same section of a live file counts as its hash'''
    if form == 'exact': return None
    t = b.decode('utf-8', 'replace').replace('\r\n', '\n')
    if form == 'php':
        if private:
            t = SECTION.sub(lambda m: '<private %s>' % section_hash(m.group(0)) if section_hash(m.group(0)) in private else m.group(0), t)
            t = PRIVATE.sub(r'<private \1>', t)
        t = SECRET.sub(lambda m: m.group(1) + ('<empty>' if len(m.group(2)) == 2 else '<secret>' if len(m.group(2)) > 9 else m.group(2)), php_code(t))
    else:
        t = re.sub(r'(?m)(^|\s)%s.*$' % (';' if form == 'ini' else '#'), r'\1', t)
        t = '\n'.join(YSECRET.sub(r'\1<secret>', l) for l in t.split('\n'))
    t = ADDR.sub('<address>', t).replace('<docker-gateway-ip>', '<address>')
    t = re.sub(r'/mnt/HC_Volume_\d+', '/mnt/<volume>', t)
    lead = form == 'hash'                            # indentation matters in YAML
    ls = [(re.match(r'\s*', l).group() if lead else '') + ' '.join(l.split()) for l in t.split('\n')]
    return [l for l in ls if l.strip()]
def entry(b, form, private=()):
    ls = normal(b, form, private)
    if ls is None: return {'sha256': hashlib.sha256(b).hexdigest(), 'lines': b.count(b'\n')}
    return {'sha256': hashlib.sha256('\n'.join(ls).encode()).hexdigest(), 'lines': len(ls)}
def build():
    todo = list(FILES)
    for live, saved in FOLDERS:
        for d, ds, fs in os.walk(os.path.join(REPO, saved)):
            for f in fs:
                r = os.path.relpath(os.path.join(d, f), REPO).replace(os.sep, '/')
                if r not in NOT_LIVE and not LEFTOVER.search(r): todo.append((live + r[len(saved):], r, 'exact'))
    out = []
    for live, saved, form in sorted(todo):
        b = open(os.path.join(REPO, saved), 'rb').read(); private = PRIVATE.findall(b.decode('utf-8', 'replace')) if form == 'php' else []
        out.append(dict(live=live, saved=saved, form=form, **entry(b, form, private), **(dict(private=private) if private else {})))
    return dict(about='Made by check_drift.py --write. Do not edit by hand.', folders=[l for l, s in FOLDERS], files=out)
def read(live, root):
    if live.startswith('container:'):
        _, box, p = live.split(':', 2)
        r = subprocess.run(['docker', 'exec', box, 'cat', p], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=30)
        if r.returncode: raise OSError('container')
        return r.stdout
    return open(root + live, 'rb').read()
def compare(man, root, container):
    bad = unread = same = 0; known = {f['live'] for f in man['files']}
    for f in man['files']:
        if f['live'].startswith('container:') and not container: continue
        try: b = read(f['live'], root)
        except FileNotFoundError: print('MISSING on the server: %s' % f['live']); bad += 1; continue
        except (OSError, subprocess.SubprocessError): print('COULD NOT READ: %s' % f['live']); unread += 1; continue
        e = entry(b, f['form'], f.get('private', ()))
        if e['sha256'] == f['sha256']: same += 1
        else: bad += 1; print('DIFFERS: %s (saved copy %s: %d lines, live %d lines)' % (f['live'], f['saved'], f['lines'], e['lines']))
    for d in man['folders']:
        for p, ds, fs in os.walk(root + d):
            for x in fs:
                l = os.path.join(p, x)[len(root):]
                if l not in known and not LEFTOVER.search(l): bad += 1; print('NOT SAVED: %s' % l)
    print('Wiki settings: %d match, %d differ, %d could not be read' % (same, bad, unread))
    return 2 if unread else 1 if bad else 0
def main():
    a = argparse.ArgumentParser(); a.add_argument('--write', action='store_true'); a.add_argument('--saved', action='store_true')
    a.add_argument('--hash', metavar='FILE'); a.add_argument('--root', default=''); a.add_argument('--no-container', action='store_true'); a.add_argument('--manifest', default=MANIFEST); a = a.parse_args()
    if a.hash:
        for m in SECTION.finditer(open(a.hash, encoding='utf-8').read()): print(section_hash(m.group(0)), m.group(1))
        return 0
    if a.write:
        m = build(); open(a.manifest, 'w').write(json.dumps(m, indent=1) + '\n'); print('%d files written to manifest.json' % len(m['files'])); return 0
    man = json.load(open(a.manifest))
    if a.saved:
        old = {f['saved']: f for f in man['files']}; new = {f['saved']: f for f in build()['files']}
        ch = sorted(k for k in set(old) | set(new) if old.get(k) != new.get(k))
        for k in ch: print('manifest.json is out of date for', k)
        print('%d saved copies, %d out of date' % (len(new), len(ch))); return 1 if ch else 0
    return compare(man, a.root, not a.no_container)
if __name__ == '__main__': sys.exit(main())

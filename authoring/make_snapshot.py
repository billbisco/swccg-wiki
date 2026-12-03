#!/usr/bin/env python3
"""Turn a saved web page into ONE self-contained HTML file that displays anywhere
(static host -> Wayback Machine).

    python make_snapshot.py page.html --url https://forum.example.org/viewtopic.php?t=1 -o out.html
           [--fetcher direct|wayback|auto] [--cookie-file cookies.txt] [--user-agent UA]
           [--flaresolverr http://localhost:8191/v1 [--fs-session NAME] [--keep-fs-session]]

- CSS: <link rel=stylesheet> fetched and inlined; @import followed; url(...) -> data: URIs
- images (img, input[type=image], inline style url()) -> data: URIs; srcset / lazy attrs dropped
- <script>, <noscript>, <iframe>, on* handlers, preload/manifest/app links removed
- links absolute; phpBB sid= stripped
- visible provenance banner: live URL + capture time
Asset fetch order (auto): direct HTTP (with optional cookies/UA from FlareSolverr),
then the Wayback Machine raw capture (id_) of the exact URL, then without its query string.
Image slots (img / input[type=image] src) only take a response whose content type is image/* AND
whose leading bytes are a known image format; anything else (an HTML error or Wayback page, a 429
body) is rejected and the next source is tried. If none gives an image, the original URL is kept and
the asset is logged as MISSING. CSS url() assets never take an HTML page either.

FlareSolverr session: each run uses its own session (default snap-<pid>-<UTC timestamp>, or
--fs-session NAME) and destroys it when the run ends, even on errors, so parallel runs never share
or leak a browser. --keep-fs-session leaves a named session open for the caller to reuse.
"""
import argparse, base64, datetime, html as htmllib, mimetypes, os, re, sys, urllib.parse
import requests
from bs4 import BeautifulSoup

SID = re.compile(r'([?&])sid=[0-9a-f]+&?')

def clean(u):
    u = SID.sub(r'\1', u)
    return u[:-1] if u.endswith(('?', '&')) else u

def default_fs_session():
    """A per-run FlareSolverr session name, unique across processes and runs."""
    return 'snap-%d-%s' % (os.getpid(), datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S%f'))

class Fetcher:
    def __init__(self, mode, ua, cookie_file, flaresolverr=None, fs_session=None, keep_fs_session=False):
        self.mode, self.cache, self.log, self.rebase = mode, {}, [], {}
        self.fs = flaresolverr
        self.fs_session = fs_session or default_fs_session()
        self.keep_fs_session = keep_fs_session
        self._fs_used = False
        self.s = requests.Session()
        self.s.headers['User-Agent'] = ua
        if cookie_file:
            for line in open(cookie_file, encoding='utf-8'):
                if '=' in line and not line.startswith('#'):
                    k, v = line.strip().split('=', 1)
                    self.s.cookies.set(k, v)

    def _get(self, url):
        try:
            r = self.s.get(url, timeout=60)
            if r.ok and 'cf-mitigated' not in r.headers and b'Just a moment...' not in r.content[:3000]:
                return r.content, r.headers.get('content-type', '')
        except requests.RequestException:
            pass
        return None

    def close(self):
        """Destroy this run's FlareSolverr session (if one was opened). Never raises."""
        if not (self.fs and self._fs_used) or self.keep_fs_session:
            return
        self._fs_used = False
        try:
            requests.post(self.fs, json={'cmd': 'sessions.destroy', 'session': self.fs_session}, timeout=60)
        except requests.RequestException:
            pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False

    def _fs_css(self, url):
        """Cloudflare fingerprints plain HTTP clients even with cf_clearance, so fetch stylesheets
        through FlareSolverr (a real browser). Chrome shows text files inside <pre>; unwrap it."""
        self._fs_used = True  # FlareSolverr creates the session on first use
        try:
            r = requests.post(self.fs, json={'cmd': 'request.get', 'url': url, 'maxTimeout': 60000,
                                             'session': self.fs_session}, timeout=120).json()
            body = r.get('solution', {}).get('response', '')
            m = re.search(r'<pre[^>]*>(.*)</pre>', body, re.S)
            if m and 'Just a moment' not in body:
                return htmllib.unescape(m.group(1)).encode('utf-8'), 'text/css'
        except (requests.RequestException, ValueError):
            pass
        return None

    def get(self, url, accept=None):
        """Fetch url -> (body, content_type) or None. accept(body, ctype) -> bool vets each source's
        response; a rejected response counts as a failed fetch and the next source is tried."""
        key = (url, accept)
        if key in self.cache:
            return self.cache[key]
        got, how, rejected = None, None, []
        def _get(u, src):
            r = self._get(u)
            if r and accept and not accept(*r):
                rejected.append(f"{src}: {r[1].split(';')[0].strip() or 'no content type'}, {len(r[0])} bytes")
                return None
            return r
        if self.mode in ('direct', 'auto'):
            got, how = _get(url, 'direct'), 'direct'
            if not got and self.fs and url.split('?')[0].endswith('.css'):
                got, how = self._fs_css(url), 'flaresolverr'
        if not got and 'font-awesome' in url and url.split('?')[0].endswith('font-awesome.min.css'):
            # phpBB 3.x bundles Font Awesome 4.7; use the identical public copy if the site's is unreachable
            got = _get('https://cdnjs.cloudflare.com/ajax/libs/font-awesome/4.7.0/css/font-awesome.min.css', 'cdnjs')
            if got:
                how = 'cdnjs FA 4.7.0'; url_base = 'https://cdnjs.cloudflare.com/ajax/libs/font-awesome/4.7.0/css/'
                self.rebase[url] = url_base
        m = re.search(r'/fontawesome/5\.15\.4/webfonts/([^/?#]+)', url)
        if not got and m:  # Font Awesome 5.15.4 ships with Beaver Builder; use the identical public copy
            got = _get('https://cdnjs.cloudflare.com/ajax/libs/font-awesome/5.15.4/webfonts/' + m.group(1), 'cdnjs')
            how = 'cdnjs FA 5.15.4'
        if not got and self.mode in ('wayback', 'auto'):
            for cand in (url, url.split('?')[0]):
                got = _get('https://web.archive.org/web/2026id_/' + cand, 'wayback' + ('' if cand == url else ' (no query)'))
                if got:
                    how = 'wayback' + ('' if cand == url else ' (no query)')
                    break
        line = f"{'OK ' + how if got else 'MISSING'}  {url}"
        if rejected and not got:
            line += '  (rejected: ' + '; '.join(rejected) + ')'
        self.log.append(line)
        self.cache[key] = got
        return got

# Leading bytes of the raster formats browsers show in <img>; SVG is checked as text below.
IMAGE_MAGIC = (
    (b'\x89PNG\r\n\x1a\n', 'image/png'), (b'\xff\xd8\xff', 'image/jpeg'),
    (b'GIF87a', 'image/gif'), (b'GIF89a', 'image/gif'), (b'BM', 'image/bmp'),
    (b'\x00\x00\x01\x00', 'image/x-icon'), (b'\x00\x00\x02\x00', 'image/x-icon'),
    (b'II*\x00', 'image/tiff'), (b'MM\x00*', 'image/tiff'),
)
SVG_RE = re.compile(rb'^\s*(<\?xml[^>]*>\s*)?(<!--.*?-->\s*|<!DOCTYPE\s+svg[^>]*>\s*)*<svg[\s>]', re.S | re.I)
HTML_RE = re.compile(rb'^\s*(<\?xml[^>]*>\s*)?(<!--.*?-->\s*)*<(!DOCTYPE\s+html|html|head|body|meta|title)[\s>]', re.S | re.I)

def sniff_image(body):
    """The image type body's leading bytes show, or None if it is not a recognised image."""
    head = body[:32]
    for magic, t in IMAGE_MAGIC:
        if head.startswith(magic):
            return t
    if head[:4] == b'RIFF' and head[8:12] == b'WEBP':
        return 'image/webp'
    if head[4:8] == b'ftyp' and head[8:12] in (b'avif', b'avis'):
        return 'image/avif'
    if SVG_RE.match(body.lstrip(b'\xef\xbb\xbf')[:4096]):
        return 'image/svg+xml'
    return None

def is_image(body, ctype):
    """Image-slot gate: the declared content type is image/* AND the bytes are an image."""
    return (ctype.split(';')[0].strip().lower().startswith('image/') and bool(body)
            and sniff_image(body) is not None)

def is_not_html(body, ctype):
    """CSS url() gate (fonts, backgrounds): never embed an HTML page."""
    t = ctype.split(';')[0].strip().lower()
    return bool(body) and t not in ('text/html', 'application/xhtml+xml') and not HTML_RE.match(body.lstrip(b'\xef\xbb\xbf')[:4096])

FONT_MAGIC = (b'wOFF', b'wOF2', b'\x00\x01\x00\x00', b'OTTO', b'true', b'typ1')

def is_font(body, ctype):
    """Font gate for .woff/.woff2/.ttf/.otf/.eot url()s: the bytes must be a font (EOT: 'LP' at 34)."""
    return body[:4] in FONT_MAGIC or body[34:36] == b'LP'

FONT_EXT = re.compile(r'\.(woff2?|ttf|eot|otf)(\?|#|$)', re.I)
IMAGE_EXT = re.compile(r'\.(png|jpe?g|gif|webp|avif|bmp|ico|svg|tiff?)(\?|#|$)', re.I)

def data_uri(fetch, url, image=False):
    """url -> data: URI, or url unchanged (and logged MISSING) if no acceptable body was fetched.
    image=True (an image slot): only image/* bodies whose bytes are an image are accepted."""
    if url.startswith('data:'):
        return url
    if not image and IMAGE_EXT.search(url):
        image = True  # a CSS background image is an image slot too
    got = fetch.get(url, is_image if image else is_font if FONT_EXT.search(url) else is_not_html)
    if not got:
        return url
    body, ctype = got
    if image:
        return f'data:{sniff_image(body)};base64,' + base64.b64encode(body).decode()
    ctype = (ctype.split(';')[0].strip() or mimetypes.guess_type(url.split('?')[0])[0]
             or 'application/octet-stream')
    if ctype in ('text/html', 'text/plain') and re.search(r'\.(woff2?|ttf|eot|otf)(\?|$)', url):
        ctype = mimetypes.guess_type(url.split('?')[0])[0] or 'font/woff'
    return f'data:{ctype};base64,' + base64.b64encode(body).decode()

URL_RE = re.compile(r'url\(\s*([\'"]?)([^\'")]+)\1\s*\)')
IMPORT_RE = re.compile(r'@import\s+(?:url\()?\s*[\'"]?([^\'")\s;]+)[\'"]?\s*\)?[^;]*;')

def inline_css(fetch, css, base, depth=0):
    def imp(m):
        if depth > 3:
            return ''
        u = urllib.parse.urljoin(base, m.group(1))
        got = fetch.get(u, is_not_html)
        return inline_css(fetch, got[0].decode('utf-8', 'replace'), u, depth + 1) if got else ''
    css = IMPORT_RE.sub(imp, css)
    def rep(m):
        u = m.group(2).strip()
        if u.startswith(('data:', '#')):
            return m.group(0)
        return f'url("{data_uri(fetch, urllib.parse.urljoin(base, u))}")'
    return URL_RE.sub(rep, css)

def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('html'); ap.add_argument('--url', required=True); ap.add_argument('-o', required=True)
    ap.add_argument('--fetcher', default='auto', choices=['direct', 'wayback', 'auto'])
    ap.add_argument('--cookie-file'); ap.add_argument('--user-agent', default='Mozilla/5.0 (swccg-wiki snapshot)')
    ap.add_argument('--flaresolverr', help='FlareSolverr endpoint, e.g. http://localhost:8191/v1: used to fetch stylesheets Cloudflare blocks for plain HTTP clients')
    ap.add_argument('--fs-session', help='FlareSolverr session name (default: unique per run, snap-<pid>-<timestamp>)')
    ap.add_argument('--keep-fs-session', action='store_true', help='do not destroy the FlareSolverr session at the end')
    ap.add_argument('--captured', help='ISO time the page was captured (default now)')
    a = ap.parse_args(argv)
    fetch = Fetcher(a.fetcher, a.user_agent, a.cookie_file, a.flaresolverr,
                    fs_session=a.fs_session, keep_fs_session=a.keep_fs_session)
    try:
        build(a, fetch)
    finally:
        fetch.close()

def build(a, fetch):
    live = clean(a.url)
    soup = BeautifulSoup(open(a.html, encoding='utf-8', errors='replace').read(), 'html.parser')

    for t in soup(['script', 'noscript', 'iframe', 'object', 'embed', 'template', 'base']):
        t.decompose()
    for m in soup.find_all('meta'):
        if m.get('http-equiv', '').lower() == 'refresh' or m.get('name') == 'apple-itunes-app' or m.get('charset'):
            m.decompose()
    # cookie-consent / GDPR popups and app banners are page chrome, not content
    for t in soup.select('.cc-window, .cc-banner, .cc-revoke, #cookieConsent, .cookie-notice, #cookie-notice, .smartbanner'):
        t.decompose()
    for t in soup.find_all(True):
        for k in [k for k in t.attrs if k.lower().startswith('on')]:
            del t[k]
    for l in soup.find_all('link'):
        rel = [r.lower() for r in (l.get('rel') or [])]
        if 'stylesheet' not in rel:
            l.decompose(); continue
        href = urllib.parse.urljoin(a.url, l.get('href', ''))
        got = fetch.get(href, is_not_html)
        st = soup.new_tag('style')
        if l.get('media'):
            st['media'] = l['media']
        st.string = f'/* inlined from {href} */\n' + (inline_css(fetch, got[0].decode('utf-8', 'replace'), fetch.rebase.get(href, href)) if got else '')
        l.replace_with(st)
    for st in soup.find_all('style'):
        if st.string and not st.string.startswith('/* inlined'):
            st.string = inline_css(fetch, st.string, a.url)
    for t in soup.find_all(style=re.compile('url\\(')):
        t['style'] = inline_css(fetch, t['style'], a.url)
    for im in soup.find_all(['img', 'input']):
        if im.name == 'input' and im.get('type') != 'image':
            continue
        src = im.get('data-src') or im.get('src')
        if src:
            im['src'] = data_uri(fetch, urllib.parse.urljoin(a.url, src), image=True)
        for k in ('srcset', 'data-src', 'data-srcset', 'loading', 'sizes'):
            im.attrs.pop(k, None)
    for s in soup.find_all('source'):
        s.decompose()
    for x in soup.find_all(['a', 'area'], href=True):
        h = x['href']
        if h.lower().startswith('javascript:'):
            del x['href']
        elif not h.startswith(('#', 'mailto:', 'tel:')):
            x['href'] = clean(urllib.parse.urljoin(a.url, h))
    for f in soup.find_all('form'):
        f['action'] = clean(urllib.parse.urljoin(a.url, f.get('action', '')))

    head = soup.head or soup.new_tag('head')
    if not soup.head:
        soup.html.insert(0, head)
    head.insert(0, soup.new_tag('meta', charset='utf-8'))
    when = a.captured or datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    banner = BeautifulSoup(
        '<div style="all:initial;display:block;box-sizing:border-box;width:100%;padding:8px 12px;'
        'background:#fff8d6;border-bottom:2px solid #c9a400;font:14px/1.4 Arial,sans-serif;color:#222">'
        f'<b>Preserved snapshot</b> of <a style="color:#0645ad" href="{live}">{live}</a>, captured {when} '
        'for <a style="color:#0645ad" href="https://wiki.swccg.com/">wiki.swccg.com</a>. '
        'Scripts removed; styles and images embedded.</div>', 'html.parser')
    soup.body.insert(0, banner)
    out = f'<!DOCTYPE html>\n<!-- snapshot-of: {live} captured: {when} -->\n' + str(soup)
    open(a.o, 'w', encoding='utf-8').write(out)
    print('\n'.join(fetch.log), file=sys.stderr)
    print(f'wrote {a.o} ({len(out.encode()):,} bytes); missing assets: '
          f'{sum(1 for l in fetch.log if l.startswith("MISSING"))}', file=sys.stderr)

if __name__ == '__main__':
    main()

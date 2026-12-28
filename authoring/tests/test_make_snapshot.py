"""Tests for authoring/make_snapshot.py FlareSolverr session handling (FlareSolverr and HTTP are mocked).
Run: python3 -m unittest discover -s authoring/tests"""
import contextlib
import io
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import make_snapshot as M  # noqa: E402

FS = 'http://localhost:8191/v1'
PAGE = ('<html><head><link rel="stylesheet" href="/style.css"></head>'
        '<body><p>hello</p></body></html>')


class Resp:
    def __init__(self, ok=False, content=b'', headers=None, js=None):
        self.ok, self.content, self.headers, self._js = ok, content, headers or {}, js

    def json(self):
        return self._js


def fake_post(calls):
    def post(url, json=None, timeout=None):
        calls.append(json)
        if json['cmd'] == 'request.get':
            return Resp(js={'solution': {'response': '<html><body><pre>p{color:red}</pre></body></html>'}})
        return Resp(js={'status': 'ok'})
    return post


def blocked_get(self, url, timeout=None):  # Cloudflare blocks every plain HTTP fetch
    return Resp(ok=False, headers={'cf-mitigated': 'challenge'})


@mock.patch.object(M.requests.Session, 'get', blocked_get)
class SessionTests(unittest.TestCase):
    def run_main(self, *extra, fail=False):
        calls = []
        with tempfile.TemporaryDirectory() as d:
            src, out = os.path.join(d, 'p.html'), os.path.join(d, 'o.html')
            Path(src).write_text(PAGE, encoding='utf-8')
            args = [src, '--url', 'https://forum.example.org/viewtopic.php?t=1', '-o', out, '--flaresolverr', FS, *extra]
            with mock.patch.object(M.requests, 'post', fake_post(calls)), \
                 mock.patch('sys.stderr', new_callable=lambda: open(os.devnull, 'w')):
                if fail:
                    with mock.patch.object(M, 'inline_css', side_effect=RuntimeError('boom')):
                        with self.assertRaises(RuntimeError):
                            M.main(args)
                else:
                    M.main(args)
                    self.assertIn('p{color:red}', Path(out).read_text(encoding='utf-8'))
        return calls

    def test_default_session_is_unique_per_run_and_destroyed(self):
        calls = self.run_main()
        gets = [c for c in calls if c['cmd'] == 'request.get']
        self.assertEqual(len(gets), 1)
        name = gets[0]['session']
        self.assertRegex(name, r'^snap-%d-\d{8}T\d{12}$' % os.getpid())
        self.assertNotEqual(name, 'snap')
        self.assertEqual(calls[-1], {'cmd': 'sessions.destroy', 'session': name})
        self.assertNotEqual(name, M.default_fs_session())

    def test_destroy_runs_on_error(self):
        calls = self.run_main(fail=True)
        name = calls[0]['session']
        self.assertEqual(calls[-1], {'cmd': 'sessions.destroy', 'session': name})

    def test_named_session_flag(self):
        calls = self.run_main('--fs-session', 'mine')
        self.assertEqual([c['session'] for c in calls], ['mine', 'mine'])
        self.assertEqual(calls[-1]['cmd'], 'sessions.destroy')

    def test_keep_session_flag(self):
        calls = self.run_main('--fs-session', 'mine', '--keep-fs-session')
        self.assertEqual([c['cmd'] for c in calls], ['request.get'])

    def test_backward_compatible_fetcher_and_no_destroy_when_unused(self):
        calls = []
        with mock.patch.object(M.requests, 'post', fake_post(calls)):
            f = M.Fetcher('auto', 'UA', None, FS)  # old positional signature
            self.assertTrue(f.fs_session.startswith('snap-'))
            f.close()  # FlareSolverr never used -> nothing to destroy
            self.assertEqual(calls, [])
            with M.Fetcher('auto', 'UA', None, FS) as g:
                self.assertIsNotNone(g.get('https://forum.example.org/a.css'))
            self.assertEqual(calls[-1], {'cmd': 'sessions.destroy', 'session': g.fs_session})
            M.Fetcher('auto', 'UA', None).close()  # no FlareSolverr at all


PNG = b'\x89PNG\r\n\x1a\n' + b'\x00' * 40
GIF = b'GIF89a' + b'\x00' * 20
JPEG = b'\xff\xd8\xff\xe0' + b'\x00' * 20
WAYBACK_HTML = (b'<!DOCTYPE html>\n<html><head><title>Wayback Machine</title></head>'
                b'<body>Hrm. The Wayback Machine has not archived that URL.</body></html>')
IMGUR = 'https://i.imgur.com/abc123.png'
WB = 'https://web.archive.org/web/2026id_/'


def router(routes, seen=None):
    """requests.Session.get stand-in: routes maps URL -> (status_ok, body, content_type)."""
    def get(self, url, timeout=None):
        if seen is not None:
            seen.append(url)
        ok, body, ctype = routes.get(url, (False, b'Not Found', 'text/html'))
        return Resp(ok=ok, content=body, headers={'content-type': ctype})
    return get


def snapshot(page, routes, url='https://forum.example.org/viewtopic.php?p=1'):
    """Run build() on page with mocked HTTP; return (output html, fetch log)."""
    with tempfile.TemporaryDirectory() as d:
        src, out = os.path.join(d, 'p.html'), os.path.join(d, 'o.html')
        Path(src).write_text(page, encoding='utf-8')
        with mock.patch.object(M.requests.Session, 'get', router(routes)), \
             contextlib.redirect_stderr(io.StringIO()):
            f = M.Fetcher('auto', 'UA', None)
            M.build(M.argparse.Namespace(html=src, url=url, o=out, captured='2026-12-03T00:00:00Z'), f)
            return Path(out).read_text(encoding='utf-8'), f.log


def img_srcs(html):
    return re.findall(r'<img[^>]*\ssrc="([^"]*)"', html)


class ImageSlotTests(unittest.TestCase):
    """Issue 597 / p1443014: imgur answered 429 and the Wayback fallback returned an HTML page that
    was embedded as data:text/html inside <img src>."""

    def test_wayback_html_page_is_not_embedded_as_image(self):
        routes = {IMGUR: (False, b'Too Many Requests', 'text/html'),
                  WB + IMGUR: (True, WAYBACK_HTML, 'text/html; charset=utf-8')}
        html, log = snapshot(f'<html><head></head><body><img src="{IMGUR}"></body></html>', routes)
        self.assertEqual(img_srcs(html), [IMGUR])            # original URL kept
        self.assertNotIn('data:text/html', html)
        missing = [l for l in log if l.startswith('MISSING')]
        self.assertEqual(len(missing), 1)
        self.assertIn(IMGUR, missing[0])
        self.assertIn('rejected: wayback: text/html', missing[0])

    def test_html_body_with_image_content_type_is_rejected(self):
        # content type alone is not enough: the bytes must be an image too
        routes = {IMGUR: (True, WAYBACK_HTML, 'image/png')}
        html, log = snapshot(f'<html><body><img src="{IMGUR}"></body></html>', routes)
        self.assertEqual(img_srcs(html), [IMGUR])
        self.assertTrue(any(l.startswith('MISSING') for l in log))

    def test_image_bytes_with_html_content_type_are_rejected(self):
        # magic bytes alone are not enough either: the declared type must be image/*
        routes = {IMGUR: (True, PNG, 'text/html')}
        html, _ = snapshot(f'<html><body><img src="{IMGUR}"></body></html>', routes)
        self.assertEqual(img_srcs(html), [IMGUR])

    def test_falls_through_to_next_source_when_one_is_rejected(self):
        url = IMGUR + '?v=2'
        routes = {url: (False, b'Too Many Requests', 'text/html')}
        routes[WB + url] = (True, WAYBACK_HTML, 'text/html')   # exact capture is an HTML page
        routes[WB + IMGUR] = (True, PNG, 'image/png')           # capture without query is the image
        html, log = snapshot(f'<html><body><img src="{url}"></body></html>', routes)
        [src] = img_srcs(html)
        self.assertTrue(src.startswith('data:image/png;base64,'))
        self.assertIn('OK wayback (no query)  ' + url, log)

    def test_real_images_are_embedded_with_sniffed_type(self):
        a, b = 'https://forum.example.org/a.png', 'https://forum.example.org/b'
        routes = {a: (True, PNG, 'image/png'), b: (True, JPEG, 'image/png')}  # mislabelled JPEG
        html, log = snapshot(f'<html><body><img src="{a}"><input type="image" src="{b}"></body></html>', routes)
        self.assertTrue(img_srcs(html)[0].startswith('data:image/png;base64,'))
        self.assertIn('src="data:image/jpeg;base64,', html)
        self.assertFalse(any(l.startswith('MISSING') for l in log))

    def test_data_src_and_svg(self):
        svg = b'<?xml version="1.0"?>\n<svg xmlns="http://www.w3.org/2000/svg"></svg>'
        u = 'https://forum.example.org/i.svg'
        html, _ = snapshot(f'<html><body><img data-src="{u}" src="data:image/gif;base64,R0lGOD"></body></html>',
                           {u: (True, svg, 'image/svg+xml')})
        self.assertTrue(img_srcs(html)[0].startswith('data:image/svg+xml;base64,'))

    def test_existing_data_uri_is_left_alone(self):
        d = 'data:image/gif;base64,R0lGODlhAQABAAAAACw='
        seen = []
        with mock.patch.object(M.requests.Session, 'get', router({}, seen)):
            self.assertEqual(M.data_uri(M.Fetcher('auto', 'UA', None), d, image=True), d)
        self.assertEqual(seen, [])

    def test_css_background_image_and_font_gates(self):
        bg, font, ok_font = ('https://forum.example.org/bg.gif', 'https://forum.example.org/f.woff',
                             'https://forum.example.org/g.woff2')
        css = (f'body{{background:url({bg})}} @font-face{{src:url("{font}")}} '
               f'@font-face{{src:url("{ok_font}")}}')
        routes = {bg: (False, b'', ''), WB + bg: (True, WAYBACK_HTML, 'text/html'),
                  font: (True, b'Too Many Requests', 'text/plain'),
                  ok_font: (True, b'wOF2' + b'\x00' * 20, 'text/html')}   # Wayback-style mislabel
        html, log = snapshot(f'<html><head><style>{css}</style></head><body></body></html>', routes)
        self.assertNotIn('data:text/html', html)
        self.assertNotIn('data:text/plain', html)
        self.assertIn(f'url("{bg}")', html)
        self.assertIn(f'url("{font}")', html)
        self.assertIn('url("data:font/woff2;base64,', html)
        self.assertEqual(sum(l.startswith('MISSING') for l in log), 2)

    def test_html_page_is_not_inlined_as_stylesheet(self):
        css = 'https://forum.example.org/s.css'
        html, log = snapshot(f'<html><head><link rel="stylesheet" href="{css}"></head><body></body></html>',
                             {css: (True, WAYBACK_HTML, 'text/html')})
        self.assertNotIn('Wayback Machine has not archived', html)
        self.assertTrue(any(l.startswith('MISSING') and css in l for l in log))

    def test_sniff_image(self):
        self.assertEqual(M.sniff_image(GIF), 'image/gif')
        self.assertEqual(M.sniff_image(b'RIFF\x00\x00\x00\x00WEBPVP8 '), 'image/webp')
        self.assertEqual(M.sniff_image(b'\x00\x00\x00\x1cftypavif'), 'image/avif')
        self.assertIsNone(M.sniff_image(WAYBACK_HTML))
        self.assertIsNone(M.sniff_image(b''))
        self.assertIsNone(M.sniff_image(b'<html><body><svg></svg></body></html>'))


if __name__ == '__main__':
    unittest.main()

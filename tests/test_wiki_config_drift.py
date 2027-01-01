'''ops/wiki-config/check_drift.py against a made-up server folder built from the saved copies. No network, no server.'''
import json, os, shutil, subprocess, sys, tempfile, unittest
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(REPO, 'ops', 'wiki-config', 'check_drift.py')
LIVE = '/opt/swccg-wiki/'

class Drift(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, self.root)
        for f in json.loads(self.text(os.path.join(REPO, 'ops', 'wiki-config', 'manifest.json')))['files']:
            if f['live'].startswith('container:'): continue
            p = self.root + f['live']; os.makedirs(os.path.dirname(p), exist_ok=True); shutil.copy(os.path.join(REPO, f['saved']), p)
    def run_tool(self, *a):
        r = subprocess.run([sys.executable, '-B', TOOL] + list(a or ('--root', self.root, '--no-container')), capture_output=True, text=True)
        return r.returncode, r.stdout + r.stderr
    def text(self, p, new=None):
        with open(p, 'r' if new is None else 'w', encoding='utf-8') as f: return f.read() if new is None else f.write(new)
    def change(self, name, old, new):
        p = self.root + LIVE + name; s = self.text(p); self.assertIn(old, s); self.text(p, s.replace(old, new, 1))
    def test_manifest_is_current(self): self.assertEqual(self.run_tool('--saved')[0], 0)
    def test_same(self): self.assertEqual(self.run_tool()[0], 0)
    def test_one_changed_line(self):
        self.change('extra-settings.php', '"512M"', '"256M"'); rc, o = self.run_tool()
        self.assertEqual(rc, 1); self.assertIn('DIFFERS: /opt/swccg-wiki/extra-settings.php', o); self.assertNotIn('256M', o); self.assertIn('1 differ', o)
    def test_comment_secret_and_address_do_not_count(self):
        self.change('extra-settings.php', '<?php', '<?php\n# a private note'); self.change('extra-settings.php', '<docker-gateway-ip>', '10.1.2.3')
        self.change('LocalSettings.php', "$wgDBpassword = 'SET-ON-THE-SERVER'", "$wgDBpassword = 'made-up-test-value'")
        rc, o = self.run_tool(); self.assertEqual(rc, 0, o); self.assertNotIn('made-up', o)
    def test_hash_sign_inside_a_string_is_code(self):
        self.change('extra-settings.php', "'steam://'", "'steam://#x'"); self.assertEqual(self.run_tool()[0], 1)
    def test_emptied_secret_counts(self):
        self.change('sso-settings.php', "'SET-ON-THE-SERVER'", "''"); self.assertEqual(self.run_tool()[0], 1)
    def test_port_opened_to_everyone_counts(self):
        self.change('docker-compose.yml', '127.0.0.1:17003', '0.0.0.0:17003'); self.assertEqual(self.run_tool()[0], 1)
    def test_a_private_section_is_known_by_its_hash_only(self):
        sys.path.insert(0, os.path.dirname(TOOL)); import check_drift as C
        live = "<?php\n$a = 1;\n# >>> made-up\n$b = 2;  # a remark\n# <<< made-up\n"; h = C.section_hash(live[live.index('# >>>'):].rstrip('\n'))
        saved = '<?php\n$a = 1;\n# private section %s\n' % h; want = C.entry(saved.encode(), 'php', [h])
        self.assertEqual(C.entry(live.encode(), 'php', [h]), want)
        self.assertEqual(C.entry(live.replace('a remark', 'another').encode(), 'php', [h]), want)
        self.assertNotEqual(C.entry(live.replace('$b = 2', '$b = 3').encode(), 'php', [h]), want)      # a change in the section
        self.assertNotEqual(C.entry(b'<?php\n$a = 1;\n', 'php', [h]), want)                             # the section is gone
        self.assertNotEqual(C.entry(live.encode(), 'php'), want)
    def test_missing_and_unsaved(self):
        os.remove(self.root + LIVE + 'caching-settings.php'); self.text(self.root + LIVE + 'chrome/new.js', 'x'); self.text(self.root + LIVE + 'chrome/old.js.bak-1', 'x')
        rc, o = self.run_tool(); self.assertEqual(rc, 1); self.assertIn('MISSING', o); self.assertIn('NOT SAVED: /opt/swccg-wiki/chrome/new.js', o); self.assertNotIn('bak', o)

if __name__ == '__main__': unittest.main()

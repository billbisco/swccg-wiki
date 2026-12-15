"""Tests for the shared email check (swccg-guild/work#1659).
Run: python3 -m unittest discover -s authoring/tests -p test_email_check.py"""
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import email_check as E  # noqa: E402
import style_lint as L  # noqa: E402
import wiki_lint as W  # noqa: E402

KEPT = [
    "ceo@decipher.com", "DCustServe@decipher.com", "CCGCustomerService@decipher.com",
    "DJediMaster@decipher.com", "majordomo@decipher.com", "wars.radio@decipher.com",
    "AlderaanHQ@egroups.com", "swccg.contact@proton.me",
]


class KeptAddresses(unittest.TestCase):
    def test_allowlist_is_exactly_the_approved_set(self):
        self.assertEqual(E.ALLOWED_ADDRESSES, {a.lower() for a in KEPT})

    def test_kept_addresses_pass(self):
        for a in KEPT:
            with self.subTest(a=a):
                self.assertEqual(E.email_flags(f"Contact: {a} for details."), [])
                self.assertEqual(E.email_flags(f"email [mailto:{a} {a}]."), [])

    def test_kept_addresses_in_quoted_context_pass(self):
        self.assertEqual(E.email_flags("'''DJediMaster@decipher.com'''<!-- email-ok: defunct Decipher rules address -->"), [])


class RemovedAddressesFail(unittest.TestCase):
    def test_personal_and_possibly_live_addresses_fail(self):
        for a in ["briank@decipher.com", "joea@decipher.com", "jediknight@decipher.com",
                  "tournaments@swccgpc.com", "rules@starwarsccg.org", "someone123@aol.com"]:
            with self.subTest(a=a):
                self.assertTrue(E.email_flags(f"By [mailto:{a} Name]"), a)
                self.assertTrue(L.email_flags(f"Contact {a}"), a)
                self.assertTrue(W.lint(f"Contact {a}"), a)

    def test_case_insensitive(self):
        self.assertTrue(E.email_flags("BrianK@Decipher.COM"))
        self.assertEqual(E.email_flags("CEO@DECIPHER.COM"), [])


class Obfuscations(unittest.TestCase):
    def test_obfuscated_forms_fail(self):
        for t in ["bob [at] example.com", "bob (at) example.com", "bob {at} example.com",
                  "bob (at) example (dot) com", "bob [at] example [dot] com", "bob at example dot com",
                  "bob&#64;example.com", "bob&#x40;example.com", "bob&commat;example.com",
                  "bob&#064;example.com", "[mailto:bob&#64;example.com Bob]", "bob@ example.com"]:
            with self.subTest(t=t):
                self.assertTrue(E.email_flags(t), t)

    def test_social_handles_and_art_credits_are_not_addresses(self):
        for t in ["Image courtesy of Connor B @ArtStation.com", "Image courtesy of @evvil.kiing & @ighateschazzy",
                  "Mikhail Davydov @ flickr.com and Imrielcosplay @ Instagram.com", "Join the community @ www.swccgpc.com",
                  "flickr.com/photos/28182354@N06/2627540345/"]:
            with self.subTest(t=t):
                self.assertEqual(E.email_flags(t), [], t)

    def test_obfuscated_kept_address_passes(self):
        self.assertEqual(E.email_flags("ceo&#64;decipher.com"), [])

    def test_not_addresses(self):
        for t in ["[[File:Logo@2x.png]]", "https://medium.com/@user/post", "[[A_B@c.wiki]]",
                  "Look at the example.com site.", "What is at stake here.", "@evvil.kiing"]:
            with self.subTest(t=t):
                self.assertEqual(E.email_flags(t), [], t)


class Marker(unittest.TestCase):
    def test_marker_with_reason_exempts_line(self):
        self.assertEqual(E.email_flags("Kept: old@isp.net <!-- email-ok: defunct club address -->"), [])

    def test_marker_without_reason_does_not_exempt(self):
        for t in ["Kept: old@isp.net <!-- email-ok -->", "Kept: old@isp.net <!-- email-ok: -->",
                  "Kept: old@isp.net <!-- email-ok:    -->"]:
            with self.subTest(t=t):
                flags = E.email_flags(t)
                self.assertTrue(any("without a reason" in f for f in flags), flags)
                self.assertTrue(any("old@isp.net" in f for f in flags), flags)

    def test_marker_without_reason_is_flagged_even_alone(self):
        self.assertTrue(E.email_flags("Nothing here <!-- email-ok -->"))


class FileScan(unittest.TestCase):
    def test_scan_tree_reports_bad_files_only(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "pages").mkdir()
            (root / "pages" / "good.wiki").write_text("Write to ceo@decipher.com.\n", encoding="utf-8")
            (root / "pages" / "bad.wiki").write_text("Mail briank@decipher.com\n", encoding="utf-8")
            bad = E.scan_tree(root)
            self.assertEqual([Path(p).name for p, _ in bad], ["bad.wiki"])
            self.assertFalse(E.report(bad, "test"))
            self.assertTrue(E.report([], "test"))


class PublicationGate(unittest.TestCase):
    def setUp(self):
        sys.path.insert(0, str(HERE.parent))
        from publication_gate import publication_report
        self.publication_report = publication_report

    def _eligible(self, text):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            manifest = {"schema_version": 1, "approval_scope": {"story": 409}, "pages": []}
            data = json.dumps(manifest).encode()
            path = root / "manifest.json"
            path.write_bytes(data)
            flags = L.email_flags(text)
            res = self.publication_report(text, "Example", flags, set(), path, hashlib.sha256(data).hexdigest())
            return res, flags

    def test_personal_decipher_mailbox_blocks_publication(self):
        res, flags = self._eligible("By [mailto:briank@decipher.com Brian Kallenbach]")
        self.assertTrue(flags)
        self.assertFalse(res["publication_eligible"])

    def test_kept_address_does_not_raise_email_flag(self):
        _, flags = self._eligible("Contact: DCustServe@decipher.com")
        self.assertEqual(flags, [])


if __name__ == "__main__":
    unittest.main()


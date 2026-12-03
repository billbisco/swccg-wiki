"""swccg-guild/work#1411 item 12: errata-table generator (tools/errgen/errgen.py) after the r638-vdecipher merge.

- Quote/dash rule of 2 Dec 2026: straight and curly forms of a mark are one character (never highlighted);
  single vs double marks and hyphen vs dash are printed changes (highlighted).
- <nowiki>'</nowiki> in a cell becomes &#39; so a highlight never lands inside a <nowiki> tag, and it
  compares as an apostrophe.
- Italic/bold added or removed on a word is a change and is highlighted (about 30 Decipher tables do this
  by design); the marks themselves stay outside the highlight.
- Compare mode (--compare) and --scope-pages are accepted on the command line.
"""
import importlib.util
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ERRGEN = HERE.parents[1] / "tools" / "errgen" / "errgen.py"
_spec = importlib.util.spec_from_file_location("errgen1411", ERRGEN)
E = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(E)


class QuoteDashRule(unittest.TestCase):
    def test_straight_curly_fold(self):
        w, n, dl = E.diff_hl("Cancel opponent's 'hit' and \"Bo\".", "Cancel opponent’s ‘hit’ and “Bo”.")
        self.assertEqual(n, 0)
        self.assertFalse(dl)
        self.assertEqual(w, "Cancel opponent’s ‘hit’ and “Bo”.")

    def test_single_vs_double_is_a_change(self):
        w, n, _ = E.diff_hl("is treated as 'battle'.", "is treated as “battle”.")
        self.assertEqual(n, 1)
        self.assertEqual(w, "is treated as {{Errata hl|1=“battle”}}.")

    def test_hyphen_vs_dash_is_a_change(self):
        w, n, _ = E.diff_hl("Lost - opponent's turn", "Lost — opponent's turn")
        self.assertEqual(n, 1)
        self.assertEqual(w, "Lost {{Errata hl|1=—}} opponent's turn")
        self.assertNotEqual(E.plain("a-b"), E.plain("a–b"))

    def test_plain_still_folds_quote_style(self):
        self.assertEqual(E.plain("Lars’ “x”"), E.plain("Lars' \"x\""))

    def test_qk(self):
        self.assertEqual(E._qk("&#39;cause"), "'cause")
        self.assertEqual(E._qk("“"), '"')
        self.assertEqual(E._qk("‘"), "'")


class NowikiCells(unittest.TestCase):
    def test_cell_replaces_nowiki_mark(self):
        self.assertEqual(E.cell("<nowiki>'</nowiki>Fraid so.<nowiki>'</nowiki>"), "&#39;Fraid so.&#39;")

    def test_highlight_not_inside_nowiki(self):
        w, n, _ = E.diff_hl(E.cell("He said <nowiki>'</nowiki>no<nowiki>'</nowiki> twice"),
                            E.cell("He said <nowiki>'</nowiki>yes<nowiki>'</nowiki> twice"))
        self.assertEqual(n, 1)
        self.assertNotIn("nowiki", w)
        self.assertEqual(w, "He said {{Errata hl|1=&#39;yes&#39;}} twice")

    def test_nowiki_mark_equals_curly_mark(self):
        w, n, _ = E.diff_hl(E.cell("x <nowiki>'</nowiki>no<nowiki>'</nowiki> y"), E.cell("x ‘no’ y"))
        self.assertEqual(n, 0)
        self.assertEqual(w, "x ‘no’ y")


class FormattingChanges(unittest.TestCase):
    def test_italic_added_is_highlighted(self):
        w, n, _ = E.diff_hl("Deploy on Executor.", "Deploy on ''Executor''.")
        self.assertEqual(n, 1)
        self.assertEqual(w, "Deploy on ''{{Errata hl|1=Executor}}''.")

    def test_bold_removed_is_highlighted(self):
        w, n, _ = E.diff_hl("'''Leader'''. Spy.", "Leader. Spy.")
        self.assertEqual(n, 1)
        self.assertEqual(w, "{{Errata hl|1=Leader}}. Spy.")

    def test_bold_run_is_one_highlight(self):
        w, n, _ = E.diff_hl("Imperial Star Destroyer here.", "'''Imperial Star Destroyer''' here.")
        self.assertEqual(n, 1)
        self.assertEqual(w, "'''{{Errata hl|1=Imperial Star Destroyer}}''' here.")

    def test_html_tags_count(self):
        w, n, _ = E.diff_hl("a <b>big</b> one", "a big one")
        self.assertEqual(n, 1)
        self.assertIn("{{Errata hl|1=big}}", w)

    def test_same_formatting_not_highlighted(self):
        w, n, _ = E.diff_hl("Deploy on ''Executor''.", "Deploy on ''Executor''.")
        self.assertEqual(n, 0)
        w, n, _ = E.diff_hl("Deploy on ''Executor''.", "Deploy on ''Executor’s'' bay.")
        self.assertEqual(w, "Deploy on ''{{Errata hl|1=Executor’s}}'' {{Errata hl|1=bay}}.")

    def test_newline_resets_formatting(self):
        self.assertEqual(E.fmt_sig("''a\nb''"), E.fmt_sig("''a''\n''b''"))

    def test_fmt_only(self):
        self.assertTrue(E.fmt_only("x ''y''", "x y"))
        self.assertFalse(E.fmt_only("x y", "x y"))
        self.assertFalse(E.fmt_only("x ''y''", "x ''z''"))
        self.assertFalse(E.fmt_only("x ''y''", "x ''y’s''".replace("’s", "")))


class CommandLine(unittest.TestCase):
    def test_compare_and_scope_flags(self):
        out = subprocess.run([sys.executable, str(ERRGEN), "--help"], capture_output=True, text=True, check=True).stdout
        self.assertIn("--compare", out)
        self.assertIn("--scope-pages", out)
        self.assertIn("--keep-stamp-only", out)


class CardListNotation(unittest.TestCase):
    def test_source_handles_card_list_notation(self):
        src = ERRGEN.read_text(encoding="utf-8")
        # card lists write icons out ([Immune to X] = "Immune to X"); a version whose prose says only the
        # notation changed is folded into the previous column
        self.assertIn("def _alts(x)", src)
        self.assertIn("notation_only", src)


if __name__ == "__main__":
    unittest.main()

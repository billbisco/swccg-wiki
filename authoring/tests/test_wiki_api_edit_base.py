"""Wiki.edit always names the revision a text was built from, or refuses to touch an existing page."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from wiki_api_apply import Wiki


class FakeWiki(Wiki):
    """One page, "A", at revision 7. Records what is posted."""
    def __init__(self):
        self.csrf, self.sent, self.live = "t", [], 7

    def _open(self, req, tries=5):
        self.asked = req
        page = {"title": "A", "revisions": [{"revid": self.live, "slots": {"main": {"content": "x"}}}]}
        return {"query": {"normalized": [{"from": "a", "to": "A"}], "pages": [page, {"title": "New", "missing": True}]}}

    def post(self, **p):
        self.sent.append(p)
        if p.get("createonly") and p["title"] != "New":
            return {"error": {"code": "articleexists"}}
        if p.get("baserevid") == "5":
            return {"error": {"code": "editconflict", "info": "Edit conflict."}}
        old, self.live = self.live, self.live + 1
        return {"edit": {"result": "Success", "oldrevid": old, "newrevid": self.live}}

    def review(self, title):
        return ""


class EditBaseTests(unittest.TestCase):
    def setUp(self):
        self.w = FakeWiki()

    def read(self):
        return self.w.get(action="query", prop="revisions", rvprop="content", titles="a|New")

    def test_existing_page_without_a_base_is_refused(self):
        self.assertTrue(self.w.edit("A", "y", "s").startswith("ERROR missingbase"))

    def test_base_is_the_revision_that_was_read(self):
        self.read()
        self.assertIn("ids", self.w.asked)
        self.assertEqual(self.w.edit("a", "y", "s"), "edited")
        self.assertEqual((self.w.sent[0]["baserevid"], self.w.sent[0]["nocreate"]), ("7", "1"))
        self.assertNotIn("basetimestamp", self.w.sent[0])

    def test_second_edit_builds_on_the_first(self):
        self.read()
        self.w.edit("A", "y", "s"); self.w.edit("A", "z", "s")
        self.assertEqual(self.w.sent[1]["baserevid"], "8")

    def test_new_page(self):
        self.read()
        self.assertEqual(self.w.edit("New", "y", "s"), "edited")
        self.assertEqual(self.w.sent[0]["createonly"], "1")

    def test_given_base_and_conflict(self):
        self.assertTrue(self.w.edit("A", "y", "s", 5).startswith("ERROR editconflict"))

    def test_merge_is_reported(self):
        self.assertIn("MERGED with revision 7", self.w.edit("A", "y", "s", 6))


if __name__ == "__main__":
    unittest.main()

"""Tests for medcode_eval.codeinfo on an invented fixture.

Every fixture is invented: codes U90-U96 with made-up titles and notes,
taken from tests.test_checker and written to a temporary directory that
the tests remove. No network.
"""

import io
import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from medcode_eval import checker, codeinfo
from tests.test_checker import PATHS, U94_KIDS, FixtureCase

KEYS = ["given", "normalised", "in_code_set", "code", "billable", "title",
        "longest_stored_prefix", "seventh_character", "children", "scope"]
U90_CHARACTERS = [{"char": "A", "text": "initial"}, {"char": "D", "text": "subsequent"},
                  {"char": "S", "text": "sequela"}]


class InfoCase(FixtureCase):
    def info(self, code, titles=False):
        return codeinfo.info(code, data=self.data, titles=titles)

    def ids(self, entry):
        return [e["id"] for e in entry["scope"]]


class TestStoredCode(InfoCase):
    def test_billable_code(self):
        e = self.info("u91.0")
        self.assertEqual(e["given"], "u91.0")
        self.assertEqual(e["normalised"], "U910")
        self.assertIs(e["in_code_set"], True)
        self.assertEqual(e["code"], "U91.0")
        self.assertIs(e["billable"], True)
        self.assertEqual(e["title"], "Invented code with excludes1 notes")
        self.assertIsNone(e["longest_stored_prefix"])
        self.assertIsNone(e["seventh_character"])
        self.assertEqual(e["children"], [])

    def test_keys_and_their_order(self):
        for code in ("U91.0", "U99", "U90.012A", "U91"):
            self.assertEqual(list(self.info(code)), KEYS, code)

    def test_scope_levels(self):
        e = self.info("U91.0")
        self.assertEqual([x["type"] for x in e["scope"]],
                         ["diag", "diag", "section", "chapter"])
        self.assertEqual(self.ids(e), ["U91.0", "U91", "U90-U94", "1"])
        self.assertEqual([x["title"] for x in e["scope"]],
                         ["Invented code with excludes1 notes", "Invented category two",
                          None, None])
        for x in e["scope"]:
            self.assertEqual(list(x), ["type", "id", "title", "notes"])

    def test_section_and_chapter_titles_when_asked(self):
        e = self.info("U91.0", titles=True)
        self.assertEqual([x["title"] for x in e["scope"]],
                         ["Invented code with excludes1 notes", "Invented category two",
                          "Invented section (U90-U94)", "Invented chapter (U90-U96)"])
        self.assertEqual([x["title"] for x in self.info("U95", titles=True)["scope"][1:]],
                         ["Invented section two (U95-U96)", "Invented chapter (U90-U96)"])

    def test_titles_change_nothing_else(self):
        for code in ("U91.0", "U95", "U90.012A", "U9109", "U99"):
            plain, full = self.info(code), self.info(code, titles=True)
            for x, y in zip(plain["scope"], full["scope"]):
                if x["type"] != "diag":
                    self.assertIsNone(x["title"])
                    self.assertTrue(y["title"])
                    x["title"] = y["title"]
            self.assertEqual(plain, full, code)

    def test_notes_in_full_and_in_file_order(self):
        e = self.info("U91.0")
        self.assertEqual(e["scope"][0]["notes"], {"excludes1": [
            "invented other (U92.1)",
            "invented qualified (U93.-) except with seventh character 5",
            "invented free text see U96",
            "invented own category (U91.-)"]})
        self.assertEqual(e["scope"][1]["notes"], {})

    def test_notes_on_an_ancestor_two_kinds(self):
        notes = self.info("U93.0")["scope"][1]["notes"]
        self.assertEqual(list(notes), ["excludes1", "codeFirst"])
        self.assertEqual(notes["excludes1"], ["invented sibling (U93.-)"])
        self.assertEqual(notes["codeFirst"], ["invented range (U95-U96)",
                                              "invented underlying U92.1"])

    def test_section_notes(self):
        e = self.info("U95")
        self.assertEqual([x["type"] for x in e["scope"]], ["diag", "section", "chapter"])
        self.assertEqual(self.ids(e), ["U95", "U95-U96", "1"])
        self.assertEqual(e["scope"][1]["notes"],
                         {"excludes1": ["invented section range (U92.0-U92.1)"]})
        self.assertEqual(e["scope"][2]["notes"], {})

    def test_header_children(self):
        e = self.info("U91")
        self.assertIs(e["billable"], False)
        self.assertEqual(e["children"], [
            {"code": "U91.0", "title": "Invented code with excludes1 notes", "billable": True},
            {"code": "U91.1",
             "title": "Invented manifestation in diseases classified elsewhere",
             "billable": True}])

    def test_children_are_not_capped(self):
        e = self.info("U94")
        self.assertEqual([c["code"] for c in e["children"]], U94_KIDS)
        self.assertEqual(len(e["children"]), 11)


class TestSeventhCharacter(InfoCase):
    def test_seven_character_code(self):
        e = self.info("U90.012A")
        self.assertEqual(e["code"], "U90.012A")
        self.assertIs(e["billable"], True)
        self.assertEqual(e["title"], "Invented six-character leaf, initial")
        self.assertEqual(e["seventh_character"],
                         {"defined_at": "U90", "characters": U90_CHARACTERS,
                          "this_code": {"char": "A", "text": "initial"}})
        self.assertEqual(e["children"], [])
        self.assertEqual(self.ids(e), ["U90.012", "U90.01", "U90.0", "U90", "U90-U94", "1"])

    def test_x_padded_code(self):
        e = self.info("u901xxd")
        self.assertEqual(e["code"], "U90.1XXD")
        self.assertEqual(e["seventh_character"]["this_code"],
                         {"char": "D", "text": "subsequent"})
        self.assertEqual(self.ids(e), ["U90.1", "U90", "U90-U94", "1"])

    def test_header_under_a_definition(self):
        e = self.info("U90.012")
        self.assertIs(e["billable"], False)
        self.assertEqual(e["seventh_character"],
                         {"defined_at": "U90", "characters": U90_CHARACTERS,
                          "this_code": None})
        self.assertEqual(e["children"], [])

    def test_category_with_the_definition(self):
        e = self.info("U90")
        self.assertEqual(e["seventh_character"]["defined_at"], "U90")
        self.assertIsNone(e["seventh_character"]["this_code"])
        self.assertEqual(e["children"], [
            {"code": "U90.0", "title": "Invented subcategory", "billable": False},
            {"code": "U90.1", "title": "Invented short leaf needing X padding",
             "billable": False}])


class TestNotStored(InfoCase):
    def assert_empty(self, e):
        self.assertIs(e["in_code_set"], False)
        for key in ("code", "billable", "title", "seventh_character"):
            self.assertIsNone(e[key], key)
        self.assertEqual(e["children"], [])
        self.assertEqual(e["scope"], [])

    def test_no_stored_prefix(self):
        e = self.info("U99")
        self.assert_empty(e)
        self.assertIsNone(e["longest_stored_prefix"])

    def test_longest_stored_prefix_and_no_notes(self):
        # U91.0 has notes, but U9109 is not a code: none of them is shown
        e = self.info("U9109")
        self.assert_empty(e)
        self.assertEqual(e["longest_stored_prefix"],
                         {"code": "U91.0", "billable": True,
                          "title": "Invented code with excludes1 notes"})

    def test_prefix_that_is_a_header(self):
        e = self.info("U900Z")
        self.assert_empty(e)
        self.assertEqual(e["longest_stored_prefix"],
                         {"code": "U90.0", "billable": False, "title": "Invented subcategory"})

    def test_misplaced_dot_is_kept_and_not_a_code(self):
        e = self.info("U9.10")
        self.assertEqual(e["normalised"], "U9.10")
        self.assert_empty(e)
        self.assertIsNone(e["longest_stored_prefix"])

    def test_empty_code_is_a_usage_error(self):
        for s in ("", "   "):
            with self.assertRaises(checker.UsageError):
                self.info(s)


class TestReport(FixtureCase):
    def test_shape(self):
        doc = codeinfo.report(["U95", "u99"], data=self.data)
        self.assertEqual(list(doc), ["code_set", "tabular_version", "codes"])
        self.assertEqual(doc["code_set"], checker.CODE_SET)
        self.assertEqual(doc["tabular_version"], "2099")
        self.assertEqual([e["given"] for e in doc["codes"]], ["U95", "u99"])
        self.assertEqual(doc["codes"][0], codeinfo.info("U95", data=self.data))

    def test_titles_off_by_default(self):
        doc = codeinfo.report(["U95"], data=self.data)
        self.assertEqual([x["title"] for x in doc["codes"][0]["scope"][1:]], [None, None])
        doc = codeinfo.report(["U95"], data=self.data, titles=True)
        self.assertEqual(doc["codes"][0], codeinfo.info("U95", data=self.data, titles=True))

    def test_index_holds_every_note_once(self):
        index = self.data.notes_by_owner
        self.assertEqual(sum(len(v) for v in index.values()), len(self.data.tree.notes))
        self.assertEqual([n.text for n in index[("diag", "U93")]],
                         ["invented sibling (U93.-)", "invented range (U95-U96)",
                          "invented underlying U92.1"])
        self.assertEqual(len(index[("introduction", "notes")]), 2)


class TestCli(FixtureCase):
    def run_main(self, argv, **kw):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = codeinfo.main(argv, **kw)
        return code, out.getvalue(), err.getvalue()

    def test_json_and_exit_zero(self):
        code, out, err = self.run_main(["u91.0", "U99"], data=self.data)
        self.assertEqual(code, 0)
        self.assertEqual(err, "")
        self.assertEqual(out, json.dumps(codeinfo.report(["u91.0", "U99"], data=self.data,
                                                         titles=True), indent=2) + "\n")
        self.assertIn('"title": "Invented chapter (U90-U96)"', out)

    def test_exit_zero_for_a_code_not_stored(self):
        self.assertEqual(self.run_main(["U99"], data=self.data)[0], 0)

    def test_exit_two_no_codes(self):
        self.assertEqual(self.run_main([], data=self.data)[0], 2)

    def test_exit_two_empty_code(self):
        code, out, err = self.run_main(["U95", " "], data=self.data)
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertTrue(err.startswith("error:"), err)

    def test_exit_two_missing_refdata(self):
        with tempfile.TemporaryDirectory() as empty:
            code, out, err = self.run_main(["U95"], root=Path(empty), paths=PATHS)
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertTrue(err.startswith("error:"), err)

    def test_module_entry_usage(self):
        p = subprocess.run([sys.executable, "-m", "medcode_eval.codeinfo"],
                           cwd=checker.REPO_ROOT, capture_output=True, text=True,
                           stdin=subprocess.DEVNULL)
        self.assertEqual(p.returncode, 2)
        self.assertEqual(p.stdout, "")


if __name__ == "__main__":
    unittest.main()

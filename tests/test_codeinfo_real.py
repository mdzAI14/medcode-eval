"""medcode_eval.codeinfo against the real refdata files of
ICD-10-CM FY2027 (October 1, 2026 release). Every expected value was read
from those files by task P13.4.0 on 2026-12-02. No network.
"""

import io
import json
import unittest
from contextlib import redirect_stdout

from medcode_eval import checker, codeinfo
from tests.test_mcp import Server


def kinds(element):
    return {k: len(v) for k, v in element["notes"].items()}


class TestRealCodeInfo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = checker.default_data()

    def info(self, code):
        return codeinfo.info(code, data=self.data)

    def test_billable_code_and_its_scope(self):
        e = self.info("e119")
        self.assertEqual((e["code"], e["in_code_set"], e["billable"]), ("E11.9", True, True))
        self.assertEqual(e["title"], "Type 2 diabetes mellitus without complications")
        self.assertIsNone(e["seventh_character"])
        self.assertEqual(e["children"], [])
        self.assertEqual([(x["type"], x["id"]) for x in e["scope"]],
                         [("diag", "E11.9"), ("diag", "E11"), ("section", "E08-E13"),
                          ("chapter", "4")])
        self.assertEqual(e["scope"][0]["notes"], {"excludes1": [
            "type 2 diabetes mellitus, without complications in remission (E11.A)"]})
        self.assertEqual(e["scope"][1]["title"], "Type 2 diabetes mellitus")
        self.assertEqual(list(e["scope"][1]["notes"]),
                         ["includes", "useAdditionalCode", "excludes1"])
        self.assertEqual(kinds(e["scope"][1]),
                         {"includes": 3, "useAdditionalCode": 5, "excludes1": 8})
        self.assertEqual(e["scope"][2]["notes"], {})
        self.assertEqual(kinds(e["scope"][3]), {"notes": 1, "excludes1": 1})

    def test_section_and_chapter_titles(self):
        e = codeinfo.info("I11.0", data=self.data, titles=True)
        self.assertEqual([(x["type"], x["id"], x["title"]) for x in e["scope"][2:]],
                         [("section", "I10-I1A", "Hypertensive diseases (I10-I1A)"),
                          ("chapter", "9", "Diseases of the circulatory system (I00-I99)")])
        e = codeinfo.info("E11.9", data=self.data, titles=True)
        self.assertEqual([x["title"] for x in e["scope"][2:]],
                         ["Diabetes mellitus (E08-E13)",
                          "Endocrine, nutritional and metabolic diseases (E00-E89)"])
        self.assertEqual([x["title"] for x in self.info("I11.0")["scope"][2:]], [None, None])

    def test_every_section_and_chapter_has_a_title(self):
        titles = self.data.tree.titles
        self.assertEqual(sum(k[0] == "chapter" for k in titles), 22)
        self.assertEqual(sum(k[0] == "section" for k in titles), 297)
        self.assertEqual(len(titles), 319)
        self.assertTrue(all(titles.values()))
        for (kind, owner), title in titles.items():
            if kind == "section":
                self.assertTrue(title.endswith(f"({owner})"), owner)

    def test_header_and_its_children(self):
        e = self.info("E11")
        self.assertIs(e["billable"], False)
        self.assertEqual(e["title"], "Type 2 diabetes mellitus")
        self.assertIsNone(e["seventh_character"])
        self.assertGreater(len(e["children"]), 1)
        self.assertEqual(e["children"][0]["code"], "E11.0")
        for c in e["children"]:
            self.assertEqual(list(c), ["code", "title", "billable"])

    def test_code_first_notes_in_full(self):
        e = self.info("K31.84")
        self.assertEqual(e["title"], "Gastroparesis")
        self.assertEqual([x["id"] for x in e["scope"]],
                         ["K31.84", "K31.8", "K31", "K20-K31", "11"])
        self.assertEqual(e["scope"][0]["notes"], {
            "inclusionTerm": ["Gastroparalysis"],
            "codeFirst": ["underlying disease, if known, such as:",
                          "anorexia nervosa (F50.0-)",
                          "diabetes mellitus (E08.43, E09.43, E10.43, E11.43, E13.43)",
                          "scleroderma (M34.-)"]})
        self.assertEqual(kinds(e["scope"][2]), {"includes": 1, "excludes2": 2})

    def test_seventh_character_from_the_category(self):
        e = self.info("S82.251E")
        self.assertIs(e["billable"], True)
        self.assertEqual(e["title"], "Displaced comminuted fracture of shaft of right tibia, "
                         "subsequent encounter for open fracture type I or II with routine "
                         "healing")
        s = e["seventh_character"]
        self.assertEqual(s["defined_at"], "S82")
        self.assertEqual([c["char"] for c in s["characters"]], list("ABCDEFGHJKMNPQRS"))
        self.assertEqual(s["this_code"], {
            "char": "E",
            "text": "subsequent encounter for open fracture type I or II with routine healing"})
        self.assertEqual([x["id"] for x in e["scope"]],
                         ["S82.251", "S82.25", "S82.2", "S82", "S80-S89", "19"])
        self.assertEqual(kinds(e["scope"][3]),
                         {"notes": 3, "includes": 1, "excludes1": 1, "excludes2": 3,
                          "sevenChrNote": 1, "sevenChrDef": 1})
        self.assertEqual(e["scope"][3]["notes"]["sevenChrDef"],
                         ["initial encounter for open fracture NOS"])

    def test_seventh_character_from_a_subcategory(self):
        s = self.info("H40.1130")["seventh_character"]
        self.assertEqual(s, {"defined_at": "H40.11", "characters": [
            {"char": "0", "text": "stage unspecified"}, {"char": "1", "text": "mild stage"},
            {"char": "2", "text": "moderate stage"}, {"char": "3", "text": "severe stage"},
            {"char": "4", "text": "indeterminate stage"}],
            "this_code": {"char": "0", "text": "stage unspecified"}})

    def test_header_that_needs_a_seventh_character(self):
        e = self.info("S82.251")
        self.assertIs(e["billable"], False)
        self.assertEqual(e["seventh_character"]["defined_at"], "S82")
        self.assertIsNone(e["seventh_character"]["this_code"])

    def test_not_in_the_code_set(self):
        e = self.info("Z99.999")
        self.assertIs(e["in_code_set"], False)
        self.assertEqual(e["scope"], [])
        self.assertTrue(e["longest_stored_prefix"]["code"].startswith("Z99"))
        e = self.info("U95")
        self.assertIs(e["in_code_set"], False)
        self.assertIsNone(e["longest_stored_prefix"])

    def test_every_billable_code_has_notes_above_it(self):
        counts, chars = [], []
        for rec in self.data.records.values():
            if not rec.billable:
                continue
            e = codeinfo.info(rec.code, data=self.data)
            texts = [t for x in e["scope"] for v in x["notes"].values() for t in v]
            counts.append(len(texts))
            chars.append(sum(len(t) for t in texts))
        self.assertEqual(len(counts), 74879)
        self.assertEqual((min(counts), max(counts)), (2, 57))
        self.assertEqual((min(chars), max(chars)), (96, 3844))

    def test_cli_and_server_agree(self):
        codes = ["E11.9", "S82.251E", "Z99.999"]
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(codeinfo.main(codes), 0)
        self.assertEqual(out.getvalue(),
                         json.dumps(codeinfo.report(codes, data=self.data, titles=True),
                                    indent=2) + "\n")
        server = Server([])
        self.addCleanup(server.kill)
        res = server.call(codes, name="code_info")["result"]
        self.assertIs(res["isError"], False)
        self.assertEqual(res["content"][0]["text"] + "\n", out.getvalue())
        code, _, err = server.finish()
        self.assertEqual(code, 0, err)


if __name__ == "__main__":
    unittest.main()

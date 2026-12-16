"""Tests for the code_info tool of medcode_eval.mcp on an invented fixture.

The fixture is invented: codes U90-U96 with made-up titles and notes,
taken from tests.test_checker and written to a temporary directory that
the tests remove. The server runs as a local subprocess on stdin and
stdout. No network.
"""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from medcode_eval import checker, codeinfo
from tests.test_checker import FIXTURE_XML, ORDER_ROWS, PATHS, order_text
from tests.test_mcp import FIXTURE_ARGS, Server

TEN = ["U90", "U91", "U91.0", "U91.1", "U92", "U92.0", "U92.1", "U93", "U95", "U96"]


def setUpModule():
    global _TMP, ROOT, DATA
    _TMP = tempfile.TemporaryDirectory()
    ROOT = Path(_TMP.name)
    (ROOT / "ref").mkdir()
    (ROOT / PATHS["order"]).write_text(order_text(ORDER_ROWS), encoding="ascii")
    (ROOT / PATHS["tabular"]).write_text(FIXTURE_XML, encoding="utf-8")
    DATA = checker.load(root=ROOT, paths=PATHS)


def tearDownModule():
    _TMP.cleanup()


class TestCodeInfoTool(unittest.TestCase):
    def setUp(self):
        self.server = Server(["--root", str(ROOT), *FIXTURE_ARGS])
        self.addCleanup(self.server.kill)

    def finish(self):
        code, _, err = self.server.finish()
        self.assertEqual(code, 0, err)

    def info(self, codes):
        return self.server.call(codes, name="code_info")

    def test_tools_list_has_both_tools(self):
        tools = self.server.rpc("tools/list")["result"]["tools"]
        self.assertEqual([t["name"] for t in tools], ["check_codes", "code_info"])
        schema = tools[1]["inputSchema"]
        self.assertEqual(schema["required"], ["codes"])
        self.assertEqual(schema["properties"]["codes"]["items"]["type"], "string")
        self.assertEqual(schema["properties"]["codes"]["minItems"], 1)
        self.assertEqual(schema["properties"]["codes"]["maxItems"], 10)
        self.finish()

    def test_initialize_names_the_tool_and_the_version(self):
        res = self.server.rpc("initialize", {"protocolVersion": "2025-06-18"})["result"]
        self.assertEqual(res["serverInfo"], {"name": "icd10cm-checker", "version": "0.3.0"})
        self.assertIn("check_codes", res["instructions"])
        self.assertIn("code_info", res["instructions"])
        self.finish()

    def test_text_equals_cli(self):
        res = self.info(["u91.0", "U99"])["result"]
        self.assertIs(res["isError"], False)
        text = res["content"][0]["text"]
        out = io.StringIO()
        with redirect_stdout(out):
            codeinfo.main(["u91.0", "U99"], data=DATA)
        self.assertEqual(text + "\n", out.getvalue())
        self.assertEqual(res["structuredContent"], json.loads(text))
        self.assertEqual(res["structuredContent"]["codes"][0]["scope"][-1]["title"],
                         "Invented chapter (U90-U96)")
        self.finish()

    def test_seventh_character(self):
        doc = json.loads(self.info(["U90.012A"])["result"]["content"][0]["text"])
        self.assertEqual(doc["codes"][0]["seventh_character"]["this_code"],
                         {"char": "A", "text": "initial"})
        self.finish()

    def test_ten_codes(self):
        res = self.info(TEN)["result"]
        self.assertIs(res["isError"], False)
        self.assertEqual([e["given"] for e in res["structuredContent"]["codes"]], TEN)
        self.finish()

    def test_eleven_codes_is_a_tool_error(self):
        res = self.info(TEN + ["U94"])["result"]
        self.assertIs(res["isError"], True)
        self.assertEqual(res["content"][0]["text"],
                         "error: codes must be a list of 1 to 10 strings")
        self.assertNotIn("structuredContent", res)
        self.finish()

    def test_empty_list_is_a_tool_error(self):
        res = self.info([])["result"]
        self.assertIs(res["isError"], True)
        self.assertEqual(res["content"][0]["text"],
                         "error: codes must be a list of 1 to 10 strings")
        self.finish()

    def test_item_not_a_string_is_a_tool_error(self):
        self.assertIs(self.info(["U95", 5])["result"]["isError"], True)
        self.finish()

    def test_blank_code_is_a_tool_error(self):
        res = self.info(["U95", " "])["result"]
        self.assertIs(res["isError"], True)
        self.assertIn("empty", res["content"][0]["text"])
        self.finish()

    def test_check_codes_takes_more_than_ten(self):
        res = self.server.call(TEN + ["U94.0"])["result"]
        self.assertIs(res["isError"], False)
        self.assertEqual(len(res["structuredContent"]["codes_given"]), 11)
        self.finish()

    def test_unknown_tool_is_still_an_error(self):
        r = self.server.call(["U95"], name="code_infos")
        self.assertEqual(r["error"]["code"], -32602)
        self.finish()


if __name__ == "__main__":
    unittest.main()

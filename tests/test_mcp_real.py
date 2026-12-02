"""medcode_eval.mcp against the real refdata files of ICD-10-CM FY2027
(October 1, 2026 release), with no options. The server runs as a local
subprocess on stdin and stdout. No network.
"""

import io
import json
import unittest
from contextlib import redirect_stdout

from medcode_eval import checker
from tests.test_mcp import Server


class TestRealServer(unittest.TestCase):
    def setUp(self):
        self.server = Server([])
        self.addCleanup(self.server.kill)

    def finish(self):
        code, _, err = self.server.finish()
        self.assertEqual(code, 0, err)

    def test_real_header_equals_cli(self):
        res = self.server.call(["E11.9", "E11"])["result"]
        self.assertIs(res["isError"], False)
        text = res["content"][0]["text"]
        out = io.StringIO()
        with redirect_stdout(out):
            checker.main(["E11.9", "E11"])
        self.assertEqual(text + "\n", out.getvalue())
        f = json.loads(text)["findings"][0]
        self.assertEqual(f["rule"], "header_not_billable")
        self.assertTrue(f["message"].startswith(
            "E11 is a header, not billable. More specific codes exist: E11.0,"), f["message"])
        self.finish()

    def test_real_clean_pair(self):
        res = self.server.call(["E11.9", "I10"])["result"]
        self.assertIs(res["isError"], False)
        doc = json.loads(res["content"][0]["text"])
        self.assertEqual(doc["findings"], [])
        self.assertEqual(doc["code_set"], checker.CODE_SET)
        self.assertEqual(doc["tabular_version"], "2027")
        self.finish()


if __name__ == "__main__":
    unittest.main()

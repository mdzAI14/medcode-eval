"""Tests for medcode_eval.mcp on an invented fixture.

The fixture is invented: codes U90-U96 with made-up titles and notes,
taken from tests.test_checker and written to a temporary directory that
the tests remove. The server runs as a local subprocess on stdin and
stdout. No network.
"""

import io
import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from medcode_eval import checker
from tests.test_checker import FIXTURE_XML, ORDER_ROWS, PATHS, order_text

TIMEOUT = 30
FIXTURE_ARGS = ["--order", "ref/order.txt", "--tabular", "ref/tabular.xml"]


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


class Server:
    """`python -m medcode_eval.mcp ARGS` as a subprocess, one JSON line each way."""

    def __init__(self, args):
        self.p = subprocess.Popen([sys.executable, "-m", "medcode_eval.mcp", *args],
                                  cwd=checker.REPO_ROOT, stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                  text=True, encoding="utf-8")

    def send(self, line):
        self.p.stdin.write(line)
        self.p.stdin.flush()

    def read(self):
        return json.loads(self.p.stdout.readline())

    def rpc(self, method, params=None, id=1):
        msg = {"jsonrpc": "2.0", "id": id, "method": method}
        if params is not None:
            msg["params"] = params
        self.send(json.dumps(msg) + "\n")
        return self.read()

    def notify(self, method, params=None):
        msg = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            msg["params"] = params
        self.send(json.dumps(msg) + "\n")

    def call(self, codes, name="check_codes", id=1):
        return self.rpc("tools/call", {"name": name, "arguments": {"codes": codes}}, id)

    def finish(self):
        """Close stdin, wait; return (return code, rest of stdout, stderr)."""
        out, err = self.p.communicate(timeout=TIMEOUT)
        return self.p.returncode, out, err

    def kill(self):
        if self.p.poll() is None:
            self.p.kill()
            self.p.communicate()


class ServerCase(unittest.TestCase):
    args = None

    def setUp(self):
        self.server = Server(["--root", str(ROOT), *FIXTURE_ARGS]
                             if self.args is None else self.args)
        self.addCleanup(self.server.kill)

    def finish(self, returncode=0):
        code, out, err = self.server.finish()
        self.assertEqual(code, returncode, err)
        return out, err

    def doc(self, result):
        self.assertFalse(result["isError"])
        return json.loads(result["content"][0]["text"])


class TestProtocol(ServerCase):
    def test_initialize_echoes_supported_version(self):
        r = self.server.rpc("initialize", {"protocolVersion": "2025-03-26",
                                           "capabilities": {},
                                           "clientInfo": {"name": "t", "version": "0"}})
        res = r["result"]
        self.assertEqual(res["protocolVersion"], "2025-03-26")
        self.assertIs(res["capabilities"]["tools"]["listChanged"], False)
        self.assertEqual(res["serverInfo"]["name"], "icd10cm-checker")
        self.assertIsInstance(res["instructions"], str)
        self.assertTrue(res["instructions"])
        self.assertIn("FY2027", res["instructions"])
        self.finish()

    def test_initialize_unknown_version_falls_back(self):
        r = self.server.rpc("initialize", {"protocolVersion": "1999-01-01"})
        self.assertEqual(r["result"]["protocolVersion"], "2025-06-18")
        self.finish()

    def test_ping(self):
        r = self.server.rpc("ping")
        self.assertEqual(r["result"], {})
        self.finish()

    def test_tools_list(self):
        tools = self.server.rpc("tools/list")["result"]["tools"]
        self.assertEqual([t["name"] for t in tools], ["check_codes", "code_info"])
        t = tools[0]
        self.assertEqual(t["name"], "check_codes")
        self.assertEqual(t["inputSchema"]["required"], ["codes"])
        self.assertEqual(t["inputSchema"]["properties"]["codes"]["items"]["type"], "string")
        self.finish()


class TestCall(ServerCase):
    def test_call_clean_pair(self):
        res = self.server.call(["U95"])["result"]
        self.assertIs(res["isError"], False)
        doc = json.loads(res["content"][0]["text"])
        self.assertEqual(list(doc), ["code_set", "tabular_version", "codes_given",
                                     "codes_normalised", "findings"])
        self.assertEqual(doc["tabular_version"], "2099")
        self.assertEqual(doc["findings"], [])
        self.finish()

    def test_call_header(self):
        res = self.server.call(["U91"])["result"]
        doc = self.doc(res)
        self.assertEqual(doc["findings"][0]["rule"], "header_not_billable")
        self.assertEqual(doc["findings"][0]["level"], "error")
        self.assertIs(res["isError"], False)
        self.finish()

    def test_call_not_in_code_set(self):
        doc = self.doc(self.server.call(["U99"])["result"])
        self.assertEqual(doc["findings"][0]["rule"], "not_in_code_set")
        self.finish()

    def test_call_excludes1_pair(self):
        doc = self.doc(self.server.call(["U91.0", "U92.1"])["result"])
        self.assertEqual(len(doc["findings"]), 1)
        self.assertEqual(doc["findings"][0]["rule"], "excludes1_pair")
        self.assertEqual(doc["findings"][0]["level"], "review")
        self.finish()

    def test_call_text_equals_cli(self):
        res = self.server.call(["u91.0", "U92.1"])["result"]
        text = res["content"][0]["text"]
        out = io.StringIO()
        with redirect_stdout(out):
            checker.main(["u91.0", "U92.1"], data=DATA)
        self.assertEqual(text + "\n", out.getvalue())
        self.assertEqual(res["structuredContent"], json.loads(text))
        self.finish()

    def test_call_empty_list(self):
        res = self.server.call([])["result"]
        self.assertIs(res["isError"], True)
        self.assertTrue(res["content"][0]["text"].startswith("error:"))
        self.finish()

    def test_call_not_a_list(self):
        res = self.server.call("U95")["result"]
        self.assertIs(res["isError"], True)
        self.finish()

    def test_call_item_not_a_string(self):
        res = self.server.call(["U95", 5])["result"]
        self.assertIs(res["isError"], True)
        self.finish()

    def test_call_blank_code(self):
        res = self.server.call(["U95", " "])["result"]
        self.assertIs(res["isError"], True)
        self.assertIn("empty", res["content"][0]["text"])
        self.finish()


class TestErrors(ServerCase):
    def test_unknown_tool(self):
        r = self.server.call(["U95"], name="other")
        self.assertNotIn("result", r)
        self.assertEqual(r["error"]["code"], -32602)
        self.finish()

    def test_unknown_method(self):
        r = self.server.rpc("tools/other")
        self.assertEqual(r["error"]["code"], -32601)
        self.finish()

    def test_invalid_json_line(self):
        self.server.send("{not json\n")
        r = self.server.read()
        self.assertEqual(r["error"]["code"], -32700)
        self.assertIsNone(r["id"])
        self.finish()

    def test_notification_gets_no_response(self):
        self.server.notify("notifications/initialized")
        r = self.server.rpc("ping", id=7)
        self.assertEqual(r["id"], 7)
        self.finish()

    def test_stdout_is_only_json(self):
        for i, (method, params) in enumerate([
                ("initialize", {"protocolVersion": "2025-06-18"}),
                ("tools/list", None),
                ("tools/call", {"name": "check_codes", "arguments": {"codes": ["U91"]}})],
                start=1):
            msg = {"jsonrpc": "2.0", "id": i, "method": method}
            if params is not None:
                msg["params"] = params
            self.server.send(json.dumps(msg) + "\n")
        out, _ = self.finish()
        lines = out.splitlines()
        self.assertEqual(len(lines), 3)
        self.assertEqual([json.loads(line)["id"] for line in lines], [1, 2, 3])


class TestSetup(ServerCase):
    def setUp(self):
        self._empty = tempfile.TemporaryDirectory()
        self.addCleanup(self._empty.cleanup)
        self.args = ["--root", self._empty.name, *FIXTURE_ARGS]
        super().setUp()

    def test_missing_refdata_exits_2(self):
        out, err = self.finish(returncode=2)
        self.assertTrue(err.startswith("error:"), err)
        self.assertEqual(out, "")


if __name__ == "__main__":
    unittest.main()

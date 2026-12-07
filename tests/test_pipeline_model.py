"""Tests for the pipeline's model access and tools (medcode_eval.pipeline.model
and medcode_eval.pipeline.tools) on invented fixtures.

Every request goes to the fake transport of tests/test_remote.py; no test
opens a network connection and no model is called. Codes are the invented
U9x codes of tests/test_checker.py.
"""

import json
import tempfile
import unittest

from medcode_eval import checker, codeinfo
from medcode_eval.pipeline import model, tools
from medcode_eval.pipeline.model import ScriptedBackend, ToolBackend
from medcode_eval.run.runner import RemoteAbort, RemoteBackend
from tests.part_b_fixture import TempDir, make_refdata
from tests.test_remote import FAKE_KEY, FakeTransport, error_body, make_env, reply_body


def setUpModule():
    global TMP, DATA
    TMP = tempfile.TemporaryDirectory()
    DATA = make_refdata(TMP.name)


def tearDownModule():
    TMP.cleanup()


THINK = {"type": "thinking", "thinking": "SECRETTHOUGHT", "signature": "sig-1"}
USE = {"type": "tool_use", "id": "t1", "name": "code_info", "input": {"codes": ["U96"]}}
BLOCK_MESSAGES = [
    {"role": "user", "content": "first"},
    {"role": "assistant", "content": [THINK, USE]},
    {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t1",
                                  "content": "{}"}]},
]


def blocks_body(content, stop="tool_use"):
    return json.dumps({"id": "msg_y", "type": "message", "model": "m-1", "role": "assistant",
                       "content": content, "stop_reason": stop,
                       "usage": {"input_tokens": 7, "output_tokens": 3}}).encode()


class ToolBackendTests(unittest.TestCase):
    def setUp(self):
        self.dir = TempDir(self).path
        self.env = make_env(self.dir)
        self.sleeps = []

    def backend(self, answers, cls=ToolBackend):
        self.t = FakeTransport(answers)
        return cls("m-1", "ANTHROPIC_API_KEY", effort="medium", max_tokens=100,
                   env_file=self.env, transport=self.t, sleep=self.sleeps.append)

    def test_request_with_tools_and_blocks(self):
        b = self.backend([(200, {}, reply_body())])
        b.call(BLOCK_MESSAGES, tools.TOOLS)
        c = self.t.calls[0]
        self.assertEqual(c["url"], "https://api.anthropic.com/v1/messages")
        self.assertEqual(c["headers"], {"x-api-key": FAKE_KEY,
                                        "anthropic-version": "2023-06-01",
                                        "content-type": "application/json"})
        self.assertEqual(c["body"], {"model": "m-1", "max_tokens": 100,
                                     "output_config": {"effort": "medium"},
                                     "messages": BLOCK_MESSAGES, "tools": tools.TOOLS})

    def test_without_tools_the_body_is_the_remote_backends(self):
        msgs = [{"role": "user", "content": "a"}]
        b = self.backend([(200, {}, reply_body())])
        b.call(msgs)
        base = RemoteBackend("m-1", "ANTHROPIC_API_KEY", effort="medium", max_tokens=100)
        self.assertEqual(self.t.calls[0]["body"], base.request_body(msgs))
        self.assertNotIn("tools", self.t.calls[0]["body"])

    def test_reply_keeps_the_content_blocks(self):
        content = [THINK, {"type": "text", "text": "ab"}, USE, {"type": "text", "text": "cd"}]
        out = self.backend([(200, {}, blocks_body(content))]).call(BLOCK_MESSAGES, tools.TOOLS)
        self.assertEqual(out["content"], content)
        self.assertEqual(out["raw"], "abcd")
        self.assertEqual(out["stop_reason"], "tool_use")
        self.assertEqual(out["block_types"], {"thinking": 1, "text": 2, "tool_use": 1})
        self.assertEqual(out["usage"], {"input_tokens": 7, "output_tokens": 3})
        self.assertEqual((out["http_status"], out["attempts"]), (200, 1))

    def test_tools_are_reset_after_a_call(self):
        b = self.backend([(200, {}, reply_body()), (401, {}, error_body())])
        b.call([{"role": "user", "content": "a"}], tools.TOOLS)
        self.assertIsNone(b.tools)
        with self.assertRaises(RemoteAbort):
            b.call([{"role": "user", "content": "a"}], tools.TOOLS)
        self.assertIsNone(b.tools)

    def test_retry_rules_are_the_remote_backends(self):
        b = self.backend([(529, {}, error_body("overloaded_error")),
                          (200, {}, blocks_body([{"type": "text", "text": "ok"}], "end_turn"))])
        out = b.call([{"role": "user", "content": "a"}], tools.TOOLS)
        self.assertEqual((out["raw"], out["attempts"]), ("ok", 2))
        self.assertEqual(self.sleeps, [5])

    def test_describe_equals_the_remote_backends(self):
        base = self.backend([(200, {}, reply_body())], cls=RemoteBackend).describe()
        self.assertEqual(self.backend([(200, {}, reply_body())]).describe(), base)
        self.assertEqual(self.t.calls, [])

    def test_key_never_in_repr_or_reply(self):
        b = self.backend([(200, {}, blocks_body([USE]))])
        out = b.call(BLOCK_MESSAGES, tools.TOOLS)
        for s in (repr(b), str(b), json.dumps(b.describe()), json.dumps(out)):
            self.assertNotIn(FAKE_KEY, s)

    def test_bad_messages_are_refused_and_nothing_is_sent(self):
        b = self.backend([(200, {}, reply_body())])
        for bad in ([], "hello", [{"role": "user"}], [{"role": "robot", "content": "x"}],
                    [{"role": "user", "content": []}], [{"role": "user", "content": [{"x": 1}]}],
                    [{"role": "user", "content": 5}]):
            with self.assertRaises(ValueError):
                b.call(bad)
        self.assertEqual(self.t.calls, [])


class HelperTests(unittest.TestCase):
    def test_check_blocks_accepts_strings_and_blocks(self):
        self.assertIs(model.check_blocks(BLOCK_MESSAGES), BLOCK_MESSAGES)

    def test_request_chars_counts_messages_and_tools(self):
        msgs = [{"role": "user", "content": "abc"}]
        n = len(json.dumps(msgs))
        self.assertEqual(model.request_chars(msgs), n)
        self.assertEqual(model.request_chars(msgs, tools.TOOLS),
                         n + len(json.dumps(tools.TOOLS)))

    def test_text_of_and_tool_uses(self):
        content = [THINK, {"type": "text", "text": "a"}, USE, {"type": "text", "text": "b"}]
        self.assertEqual(model.text_of(content), "ab")
        self.assertEqual(model.tool_uses(content), [USE])
        self.assertEqual(model.tool_uses([{"type": "text", "text": "a"}]), [])


class ScriptedBackendTests(unittest.TestCase):
    def test_string_reply_is_one_text_block(self):
        out = ScriptedBackend(lambda m, t: "hello").call([{"role": "user", "content": "x"}])
        self.assertEqual(out, {"raw": "hello", "content": [{"type": "text", "text": "hello"}],
                               "stop_reason": "end_turn"})

    def test_block_reply_with_a_tool_call(self):
        out = ScriptedBackend(lambda m, t: [THINK, USE]).call(
            [{"role": "user", "content": "x"}], tools.TOOLS)
        self.assertEqual(out["content"], [THINK, USE])
        self.assertEqual((out["raw"], out["stop_reason"]), ("", "tool_use"))

    def test_fn_gets_a_copy_of_the_messages_and_the_tools(self):
        seen = []

        def fn(messages, tool_defs):
            seen.append(tool_defs)
            messages[0]["content"] = "changed"
            return "ok"
        msgs = [{"role": "user", "content": "x"}]
        ScriptedBackend(fn).call(msgs, tools.TOOLS)
        self.assertEqual(msgs, [{"role": "user", "content": "x"}])
        self.assertIs(seen[0], tools.TOOLS)

    def test_describe_is_the_fake_backends(self):
        self.assertEqual(ScriptedBackend(lambda m, t: "x").describe(),
                         {"backend": "fake", "model": "fake", "model_digest": None,
                          "server_version": None, "settings": {}})

    def test_bad_messages_rejected(self):
        with self.assertRaises(ValueError):
            ScriptedBackend(lambda m, t: "x").call([])


class ToolsTests(unittest.TestCase):
    def test_two_tools_with_schemas(self):
        self.assertEqual(tools.NAMES, ("code_info", "check_codes"))
        for t in tools.TOOLS:
            self.assertEqual(set(t), {"name", "description", "input_schema"})
            self.assertEqual(t["input_schema"]["required"], ["codes"])
            self.assertIn("ICD-10-CM FY2027 (October 1, 2026 release)", t["description"])
        self.assertEqual(tools.TOOLS[0]["input_schema"]["properties"]["codes"]["maxItems"], 10)

    def test_code_info_is_the_lookups_report(self):
        text, err = tools.execute("code_info", {"codes": ["U96", "u90.012a", "U99"]}, DATA)
        self.assertFalse(err)
        self.assertEqual(json.loads(text),
                         codeinfo.report(["U96", "u90.012a", "U99"], data=DATA))
        self.assertNotIn("\n", text)

    def test_check_codes_is_the_checkers_report(self):
        text, err = tools.execute("check_codes", {"codes": ["U91.0", "U92.1"]}, DATA)
        self.assertFalse(err)
        doc = json.loads(text)
        self.assertEqual(doc, checker.report(["U91.0", "U92.1"], data=DATA))
        self.assertEqual([f["rule"] for f in doc["findings"]], ["excludes1_pair"])

    def test_an_error_finding_is_not_a_tool_error(self):
        text, err = tools.execute("check_codes", {"codes": ["U91"]}, DATA)
        self.assertFalse(err)
        self.assertEqual(json.loads(text)["findings"][0]["level"], "error")

    def test_bad_calls_are_error_results(self):
        eleven = [f"U94.{c}" for c in "0123456789A"]
        ten = "error: codes must be a list of 1 to 10 strings"
        some = "error: codes must be a non-empty list of strings"
        cases = [("code_info", {"codes": eleven}, ten),
                 ("code_info", {"codes": []}, ten),
                 ("code_info", {"codes": "U96"}, ten),
                 ("code_info", None, ten),
                 ("check_codes", {"codes": [1]}, some),
                 ("check_codes", {}, some),
                 ("code_info", {"codes": ["U96", " "]}, "error: an empty code was given"),
                 ("other", {"codes": ["U96"]}, "error: unknown tool 'other'")]
        for name, args, expected in cases:
            self.assertEqual(tools.execute(name, args, DATA), (expected, True))

    def test_check_codes_takes_more_than_ten(self):
        eleven = [f"U94.{c}" for c in "0123456789A"]
        text, err = tools.execute("check_codes", {"codes": eleven}, DATA)
        self.assertFalse(err)
        self.assertEqual(len(json.loads(text)["codes_given"]), 11)


if __name__ == "__main__":
    unittest.main()

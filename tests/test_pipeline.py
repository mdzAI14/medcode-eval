"""Tests for the pipeline (medcode_eval.pipeline) with a scripted stand-in
for the model and the invented checker fixture (codes U90-U96). Every file
is an obvious fake in a temporary directory the tests remove. No network
and no model.
"""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from medcode_eval import checker, codeinfo, pipeline
from medcode_eval.part_a.generate import REPO_ROOT
from medcode_eval.part_b import score as score_b
from medcode_eval.part_c import score as score_c
from medcode_eval.pipeline import model, tools
from medcode_eval.pipeline.model import ScriptedBackend
from medcode_eval.run import part_b, runner, spend
from medcode_eval.run.runner import RemoteAbort
from tests.part_b_fixture import CASES, CODE_SET, TempDir, make_data_dir, make_refdata
from tests.part_c_fixture import CASES as C_CASES
from tests.part_c_fixture import make_c_data_dir

SUPPORT_MARK = "You are checking a first coder's diagnosis codes"
QUERY_MARK = "Write a query to the provider"
E1 = "invented condition U95"          # a passage of the note of b-t-001
THINK = {"type": "thinking", "thinking": "SECRETTHOUGHT", "signature": "sig-1"}


def setUpModule():
    global TMP, DATA
    TMP = tempfile.TemporaryDirectory()
    DATA = make_refdata(TMP.name)


def tearDownModule():
    TMP.cleanup()


def read_jsonl(path):
    return [json.loads(l) for l in Path(path).read_text().splitlines() if l.strip()]


def step_of(messages):
    first = messages[0]["content"]
    return "support" if SUPPORT_MARK in first else "queries" if QUERY_MARK in first else "coder"


def final(codes, dropped=(), queries=(), review=None):
    """A support answer: codes is [(code, evidence)], dropped [(code, reason,
    replaced_by)], queries [(topic, missing)], review [(topic, point)]; with
    review None the answer has no review_points list."""
    answer = {
        "final_codes": [{"code": c, "evidence": e} for c, e in codes],
        "dropped": [{"code": c, "reason": r, "replaced_by": b} for c, r, b in dropped],
        "queries": [{"topic": t, "missing": m} for t, m in queries]}
    if review is not None:
        answer["review_points"] = [{"topic": t, "point": q} for t, q in review]
    return json.dumps(answer)


def use(uid, name="code_info", codes=("U96",)):
    return {"type": "tool_use", "id": uid, "name": name, "input": {"codes": list(codes)}}


class Script:
    """The stand-in's replies. coder and queries: a reply, or a function of
    the messages; support: replies used in order, the last one repeating.
    An exception instance is raised instead of returned."""

    def __init__(self, coder, support=(), queries=None):
        self.coder, self.support, self.queries = coder, list(support), queries
        self.seen = []

    def __call__(self, messages, tool_defs):
        step = step_of(messages)
        self.seen.append((step, messages, tool_defs))
        if step == "support":
            r = self.support.pop(0) if len(self.support) > 1 else self.support[0]
        else:
            r = self.coder if step == "coder" else self.queries
        if isinstance(r, BaseException):
            raise r
        return r(messages) if callable(r) else r

    def calls(self, step):
        return [s for s in self.seen if s[0] == step]


def by_note(cases, pick):
    """A reply function: pick(case id) for the case whose note is in the
    first message."""
    def fn(messages):
        hits = [cid for cid, c in cases.items() if c[1] in messages[0]["content"]]
        assert len(hits) == 1, hits
        return pick(hits[0])
    return fn


def oracle(cases=CASES):
    """Coder gives the gold codes; the support step keeps them, each with
    the note's first line as evidence."""
    return Script(
        by_note(cases, lambda cid: json.dumps(cases[cid][2])),
        [by_note(cases, lambda cid: final([(c, cases[cid][1].splitlines()[0])
                                           for c in cases[cid][2]]))])


class Metered(ScriptedBackend):
    """A scripted backend that reports usage and has max_tokens, like the
    remote one."""
    max_tokens = 1000

    def call(self, messages, tool_defs=None):
        return {**super().call(messages, tool_defs),
                "usage": {"input_tokens": 10, "output_tokens": 5}}


class Base(unittest.TestCase):
    def setUp(self):
        self.root = TempDir(self).path
        self.data = make_data_dir(self.root)
        self.out = self.root / "runs" / "r1"

    def go(self, script, ids=("b-t-001",), backend=ScriptedBackend, **kw):
        return pipeline.run(self.data, self.out, backend(script),
                            ids=list(ids) if ids else None, checker_data=DATA, **kw)

    def record(self, cid="b-t-001"):
        return json.loads((self.out / "records" / f"{cid}.json").read_text())

    def answers(self):
        return {r["id"]: r for r in read_jsonl(self.out / "answers.jsonl")}

    def raw(self):
        return read_jsonl(self.out / "raw.jsonl")


class HelperTests(unittest.TestCase):
    def test_fill_one_pass(self):
        self.assertEqual(pipeline.fill("a {note} b {codes}\n", note="{codes}", codes="X"),
                         "a {codes} b X")

    def test_fill_needs_every_field_once(self):
        for template, values in (("{note}", {}), ("x", {"note": "n"}),
                                 ("{note} {note}", {"note": "n"}),
                                 ("{note} {other}", {"note": "n"})):
            with self.assertRaises(ValueError):
                pipeline.fill(template, **values)

    def test_fill_leaves_json_braces(self):
        self.assertEqual(pipeline.fill('{"a": [{"b": "C"}]} {note}', note="n"),
                         '{"a": [{"b": "C"}]} n')

    def test_in_note(self):
        note = "Invented note one.\nThe patient has  invented condition U95."
        self.assertTrue(pipeline.in_note("note one. The patient has invented", note))
        self.assertTrue(pipeline.in_note("  invented\ncondition U95.  ", note))
        self.assertFalse(pipeline.in_note("invented condition U96", note))
        self.assertFalse(pipeline.in_note("Invented Condition U95", note))
        self.assertFalse(pipeline.in_note("", note))
        self.assertFalse(pipeline.in_note("   ", note))

    def test_parse_object_takes_the_last_whole_object(self):
        self.assertEqual(pipeline.parse_object('{"a": 1} then {"b": {"c": 2}} end'),
                         {"b": {"c": 2}})
        self.assertEqual(pipeline.parse_object('<think>{"x": 1}</think>{"y": 2}'), {"y": 2})
        for bad in ("no object", '["a"]', "{broken", None):
            self.assertIsNone(pipeline.parse_object(bad))

    def test_show(self):
        self.assertEqual(pipeline.show("U90012A"), "U90.012A")
        self.assertEqual(pipeline.show("U95"), "U95")
        self.assertEqual(pipeline.show("U9.10"), "U9.10")

    def test_read_support_normalises(self):
        answer, problems = pipeline.read_support(
            final([("u91.0", "x")], [("U96", "why", "u91.0")], [(" topic ", " gap ")],
                  [(" the pair ", " kept one code ")]))
        self.assertEqual(problems, [])
        self.assertEqual(answer, {
            "final": [{"code": "U910", "evidence": "x"}],
            "dropped": [{"code": "U96", "reason": "why", "replaced_by": "U910"}],
            "queries": [{"topic": "topic", "missing": "gap"}],
            "review": [{"topic": "the pair", "point": "kept one code"}]})

    def test_read_support_lists_may_be_left_out_except_final_codes(self):
        answer, problems = pipeline.read_support('{"final_codes": []}')
        self.assertEqual((answer, problems),
                         ({"final": [], "dropped": [], "queries": [], "review": []}, []))
        self.assertEqual(pipeline.read_support('{"dropped": []}'),
                         (None, ["final_codes must be a list"]))

    def test_read_support_problems(self):
        self.assertEqual(pipeline.read_support("I cannot say"),
                         (None, ["the answer is not one JSON object in the form asked for"]))
        bad = json.dumps({"final_codes": [{"code": "U95"}, "U96", {"code": " ", "evidence": "x"}],
                          "dropped": [{"reason": "r"}, {"code": "U96", "replaced_by": 3}],
                          "queries": [{"topic": "", "missing": "m"}, {"topic": "t"}]})
        answer, problems = pipeline.read_support(bad)
        self.assertIsNone(answer)
        self.assertEqual(len(problems), 7)
        self.assertTrue(problems[0].startswith("final_codes entry 1 "))
        self.assertTrue(problems[3].startswith("dropped entry 1 "))
        self.assertTrue(problems[5].startswith("queries entry 1 "))

    def test_read_support_review_points_problems(self):
        self.assertEqual(pipeline.read_support('{"final_codes": [], "review_points": "none"}'),
                         (None, ["review_points must be a list"]))
        bad = json.dumps({"final_codes": [], "review_points": [
            "a point", {"topic": "t"}, {"topic": " ", "point": "p"}, {"topic": "t", "point": ""},
            {"topic": "t", "point": 3}, {"topic": "kept", "point": "ok"}]})
        answer, problems = pipeline.read_support(bad)
        self.assertIsNone(answer)
        self.assertEqual(problems, [f"review_points entry {i} must be an object with a topic "
                                    "and a point" for i in range(1, 6)])


class PromptFileTests(unittest.TestCase):
    def test_fields(self):
        p = pipeline.load_prompts()
        self.assertEqual(set(p), {"first", "support", "retry", "queries"})
        fields = {k: sorted(pipeline._TOKEN.findall(p[k])) for k in p}
        self.assertEqual(fields, {"first": ["note"],
                                  "support": ["codes", "findings", "max_lookups", "note"],
                                  "retry": ["problems"], "queries": ["note", "topics"]})

    def test_first_prompt_is_the_plain_part_b_prompt(self):
        self.assertEqual(pipeline.load_prompts()["first"], part_b.load_prompts()["plain"])
        self.assertEqual(pipeline.FIRST_PROMPT_FILE, "part_b_plain.txt")

    def test_code_set_line_and_marks(self):
        p = pipeline.load_prompts()
        for k in ("support", "queries"):
            self.assertTrue(p[k].startswith(
                "Code set: ICD-10-CM FY2027 (October 1, 2026 release).\n"))
        self.assertIn(SUPPORT_MARK, p["support"])
        self.assertIn(QUERY_MARK, p["queries"])

    def test_support_prompt_names_every_list_of_the_answer(self):
        text = pipeline.load_prompts()["support"]
        form = text[text.index("Answer with one JSON object"):]
        for key in ("final_codes", "dropped", "queries", "review_points"):
            self.assertIn(f'"{key}": [', form)
        obj = pipeline.parse_object(form)
        self.assertEqual(sorted(obj), ["dropped", "final_codes", "queries", "review_points"])
        self.assertEqual(sorted(obj["review_points"][0]), ["point", "topic"])

    def test_support_prompt_rules(self):
        text = pipeline.one_space(pipeline.load_prompts()["support"])
        for part in ("Look up its three-character category",
                     "Change a code only on what a lookup returned or on what the note says.",
                     "You cannot open the Alphabetic Index.",
                     "Where two codes are an Excludes1 pair",
                     "Text outside the JSON object is not kept"):
            self.assertIn(part, text)

    def test_support_prompt_rules_after_the_second_trial(self):
        text = pipeline.one_space(pipeline.load_prompts()["support"])
        for part in ("Add a code only for a condition that the provider assesses at this visit, "
                     "or that the note shows to require or affect care, treatment or management "
                     "at this visit.",
                     "A mention in the history alone does not show that.",
                     "Do not list a query that asks the provider to confirm a diagnosis the "
                     "provider documented as uncertain",
                     "This bars only a query about the uncertain diagnosis itself",
                     "List a point only for a decision that another coder could reasonably make "
                     "differently and that changes a code or a query",
                     "Do not list a check that found nothing to change"):
            self.assertIn(part, text)
        self.assertNotIn("List every decision that rests on your judgment", text)

    def test_queries_prompt_rules(self):
        text = pipeline.one_space(pipeline.load_prompts()["queries"])
        for part in ("for each fact say where in the note it stands",
                     "word them in the note's own terms",
                     "put the clinical choices in alphabetical order",
                     '"unable to determine" as the last choice',
                     "do not mention codes, payment or what an answer would change"):
            self.assertIn(part, text)

    def test_prompt_files_do_not_change_the_runs_folder(self):
        self.assertNotEqual(pipeline.PROMPT_DIR, runner.PROMPT_DIR)
        self.assertEqual(sorted(f.name for f in pipeline.PROMPT_DIR.iterdir()),
                         ["queries.txt", "support.txt", "support_retry.txt"])


class StepTests(Base):
    def test_keep_one_code(self):
        s = Script('["U95"]', [final([("U95", E1)])])
        self.assertEqual(self.go(s), 1)
        rec = self.record()
        self.assertEqual(rec["status"], "complete")
        self.assertIsNone(rec["error"])
        self.assertEqual(rec["code_set"], CODE_SET)
        self.assertEqual(rec["first_codes"], ["U95"])
        self.assertEqual(rec["final_codes"], [{"code": "U95", "evidence": E1}])
        self.assertEqual((rec["dropped"], rec["added"], rec["queries"]), ([], [], []))
        self.assertEqual(rec["grounding"], [{"attempt": 1, "problems": []}])
        self.assertEqual((rec["lookups"], rec["lookups_refused"]), ([], 0))
        self.assertEqual((rec["queries_status"], rec["model_calls"]), ("none", 2))
        self.assertEqual(rec["stop_reasons"], {"coder": "end_turn", "support": "end_turn"})
        self.assertEqual([s_[0] for s_ in s.seen], ["coder", "support"])
        self.assertEqual(self.answers(), {"b-t-001": {
            "id": "b-t-001", "first_answer": ["U95"], "first_valid": True,
            "final_answer": ["U95"], "final_valid": True, "second_turn": True,
            "error": None, "status": "complete",
            "stop_reasons": {"coder": "end_turn", "support": "end_turn"}}})
        raw = self.raw()
        self.assertEqual([(r["id"], r["step"], r["n"]) for r in raw],
                         [("b-t-001", "coder", 1), ("b-t-001", "support", 2)])
        for r in raw:
            self.assertEqual(set(r), {"id", "step", "n", "raw", "error", "tool_calls",
                                      "stop_reason", "seconds"})

    def test_first_turn_is_the_plain_prompt_without_tools(self):
        s = Script('["U95"]', [final([("U95", E1)])])
        self.go(s)
        case = next(c for c in part_b.load_cases(self.data) if c["id"] == "b-t-001")
        _, messages, tool_defs = s.calls("coder")[0]
        self.assertEqual(messages, [{"role": "user", "content": part_b.render_first(case)}])
        self.assertIsNone(tool_defs)

    def test_support_prompt_holds_note_codes_and_findings(self):
        s = Script('["U90.012", "u95"]', [final([("U95", E1)], [("U90.012", "a header", None)])])
        self.go(s)
        _, messages, tool_defs = s.calls("support")[0]
        text = messages[0]["content"]
        self.assertEqual(len(messages), 1)
        self.assertIs(tool_defs, tools.TOOLS)
        self.assertIn(CASES["b-t-001"][1], text)
        self.assertIn('\n["U90.012", "U95"]\n', text)
        self.assertIn("Rule: header_not_billable", text)
        self.assertIn("At most 8 tool calls are answered;", text)
        self.assertEqual(self.record()["first_findings"][0]["rule"], "header_not_billable")

    def test_support_prompt_says_none_without_findings(self):
        s = Script('["U95"]', [final([("U95", E1)])])
        self.go(s)
        self.assertIn("not the note):\nnone\n", s.calls("support")[0][1][0]["content"])

    def test_note_with_braces(self):
        s = Script('["U96"]', [final([("U96", "note two {with braces}.")])])
        self.go(s, ids=("b-t-002",))
        self.assertIn("Invented note two {with braces}.", s.calls("support")[0][1][0]["content"])
        self.assertEqual(self.record("b-t-002")["status"], "complete")

    def test_lookup_round_trip_keeps_the_assistant_content(self):
        s = Script('["U95"]', [[THINK, use("t1")], final([("U95", E1)])])
        self.go(s)
        first, second = s.calls("support")
        result = json.dumps(codeinfo.report(["U96"], data=DATA), separators=(",", ":"))
        self.assertEqual(second[1], first[1] + [
            {"role": "assistant", "content": [THINK, use("t1")]},
            {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t1",
                                          "content": result}]}])
        rec = self.record()
        self.assertEqual(rec["status"], "complete")
        self.assertEqual(len(rec["lookups"]), 1)
        look = rec["lookups"][0]
        self.assertEqual((look["tool"], look["input"], look["is_error"]),
                         ("code_info", {"codes": ["U96"]}, False))
        self.assertEqual(look["result_chars"], len(result))
        self.assertEqual(len(look["result_sha256"]), 64)
        raw = self.raw()
        self.assertEqual(raw[1]["tool_calls"], [{"name": "code_info", "input": {"codes": ["U96"]}}])
        self.assertEqual(raw[1]["stop_reason"], "tool_use")
        self.assertEqual(rec["stop_reasons"]["support"], "end_turn")
        self.assertNotIn("SECRETTHOUGHT", (self.out / "raw.jsonl").read_text())
        self.assertNotIn("SECRETTHOUGHT", json.dumps(rec))

    def test_checker_tool_and_a_bad_call(self):
        s = Script('["U95"]', [[use("a", "check_codes", ["U91.0", "U92.1"]),
                                {"type": "tool_use", "id": "b", "name": "code_info",
                                 "input": {"codes": []}}],
                               final([("U95", E1)])])
        self.go(s)
        results = s.calls("support")[1][1][-1]["content"]
        self.assertEqual(json.loads(results[0]["content"]),
                         checker.report(["U91.0", "U92.1"], data=DATA))
        self.assertNotIn("is_error", results[0])
        self.assertEqual(results[1], {"type": "tool_result", "tool_use_id": "b",
                                      "content": "error: codes must be a list of 1 to 10 strings",
                                      "is_error": True})
        self.assertEqual([l["is_error"] for l in self.record()["lookups"]], [False, True])

    def test_lookup_limit(self):
        nine = [use(f"t{i}") for i in range(9)]
        s = Script('["U95"]', [nine, final([("U95", E1)])])
        self.go(s)
        results = s.calls("support")[1][1][-1]["content"]
        self.assertEqual([r["tool_use_id"] for r in results], [f"t{i}" for i in range(9)])
        self.assertTrue(all("is_error" not in r for r in results[:8]))
        self.assertEqual(results[8], {"type": "tool_result", "tool_use_id": "t8",
                                      "content": pipeline.LIMIT_TEXT, "is_error": True})
        rec = self.record()
        self.assertEqual((len(rec["lookups"]), rec["lookups_refused"]), (8, 1))
        self.assertEqual(rec["status"], "complete")

    def test_retry_after_a_passage_that_is_not_in_the_note(self):
        bad = final([("U95", "invented condition U96")])
        s = Script('["U95"]', [bad, final([("U95", E1)])])
        self.go(s)
        second = s.calls("support")[1][1]
        self.assertEqual(second[1], {"role": "assistant",
                                     "content": [{"type": "text", "text": bad}]})
        self.assertEqual(second[2]["content"], (
            "Your answer cannot be used as it is:\n\n"
            "- the evidence for U95 is not a passage of the note, word for word\n\n"
            "Correct it and answer again with the one JSON object, in the same form.\n"
            "An evidence passage has to appear in the note word for word."))
        rec = self.record()
        self.assertEqual(rec["status"], "complete")
        self.assertEqual([g["attempt"] for g in rec["grounding"]], [1, 2])
        self.assertEqual(len(rec["grounding"][0]["problems"]), 1)
        self.assertEqual(rec["grounding"][1]["problems"], [])

    def test_two_failed_answers_need_a_person(self):
        s = Script('["U95"]', [final([("U95", "not in the note")])], queries="unused")
        self.go(s)
        rec = self.record()
        self.assertEqual(rec["status"], "needs_person")
        self.assertIsNone(rec["final_codes"])
        self.assertEqual(len(rec["grounding"]), 2)
        self.assertEqual(rec["review_points"], [])
        self.assertEqual(len(s.calls("support")), 2)
        self.assertEqual(s.calls("queries"), [])
        a = self.answers()["b-t-001"]
        self.assertEqual((a["first_answer"], a["final_answer"], a["final_valid"], a["status"]),
                         (["U95"], None, False, "needs_person"))

    def problems(self, first, answer, cid="b-t-001"):
        self.go(Script(json.dumps(first), [answer]), ids=(cid,))
        return self.record(cid)["grounding"][0]["problems"]

    def test_error_finding_on_a_final_code(self):
        p = self.problems(["U95"], final([("U90.012", E1)], [("U95", "r", "U90.012")]))
        self.assertEqual(len(p), 1)
        self.assertTrue(p[0].startswith("rules checker: U90.012 is a header, not billable."))

    def test_first_code_not_accounted_for(self):
        self.assertEqual(self.problems(["U95", "U96"], final([("U95", E1)])),
                         ["U96 of the first coder is neither in final_codes nor in dropped"])

    def test_code_kept_and_dropped(self):
        self.assertEqual(self.problems(["U95"], final([("U95", E1)], [("U95", "r", None)])),
                         ["U95 is in final_codes and in dropped"])

    def test_code_listed_twice(self):
        self.assertEqual(self.problems(["U95"], final([("U95", E1), ("u95", E1)])),
                         ["U95 is listed twice in final_codes"])

    def test_replacement_not_among_the_final_codes(self):
        self.assertEqual(
            self.problems(["U95", "U96"], final([("U95", E1)], [("U96", "r", "U93.0")])),
            ["U93.0 replaces U96 but is not in final_codes"])

    def test_not_a_json_object(self):
        self.assertEqual(self.problems(["U95"], '["U95"]'),
                         ["the answer is not one JSON object in the form asked for"])

    def test_drop_replace_and_add(self):
        s = Script('["U96", "U95"]',
                   [final([("U95", E1), ("U93.0", "Invented note one.")],
                          [("U96", "the note does not state it", "U93.0")])])
        self.go(s)
        rec = self.record()
        self.assertEqual(rec["status"], "complete")
        self.assertEqual([e["code"] for e in rec["final_codes"]], ["U95", "U93.0"])
        self.assertEqual(rec["dropped"], [{"code": "U96", "reason": "the note does not state it",
                                           "replaced_by": "U93.0"}])
        self.assertEqual(rec["added"], ["U93.0"])
        a = self.answers()["b-t-001"]
        self.assertEqual((a["first_answer"], a["final_answer"]), (["U96", "U95"], ["U95", "U930"]))
        self.assertEqual(rec["review_points"], [])

    def test_review_points_are_recorded_and_stay_out_of_the_queries(self):
        answer = final([("U95", E1)], [("U96", "an excludes1 pair with U95", None)],
                       [("the side", "left or right is not stated")],
                       [(" the pair U95 and U96 ", " kept U95: the note names it first "),
                        ("the Index", "I recall another code; I could not check it")])
        drafts = json.dumps({"queries": [{"topic": "the side", "question": "Which side?"}]})
        s = Script('["U96", "U95"]', [answer], queries=drafts)
        self.go(s)
        rec = self.record()
        self.assertEqual((rec["status"], rec["queries_status"]), ("complete", "drafted"))
        self.assertEqual(rec["review_points"], [
            {"topic": "the pair U95 and U96", "point": "kept U95: the note names it first"},
            {"topic": "the Index", "point": "I recall another code; I could not check it"}])
        text = s.calls("queries")[0][1][0]["content"]
        self.assertNotIn("kept U95", text)
        self.assertNotIn("the Index", text)
        a = self.answers()["b-t-001"]
        self.assertEqual(a["final_answer"], ["U95"])
        self.assertNotIn("review_points", a)

    def test_a_bad_review_point_is_a_problem_the_model_is_told(self):
        bad = json.dumps({"final_codes": [{"code": "U95", "evidence": E1}],
                          "review_points": [{"topic": "the pair"}]})
        s = Script('["U95"]', [bad, final([("U95", E1)], review=[("the pair", "kept U95")])])
        self.go(s)
        rec = self.record()
        self.assertEqual(rec["status"], "complete")
        self.assertEqual(rec["grounding"][0]["problems"],
                         ["review_points entry 1 must be an object with a topic and a point"])
        self.assertEqual(rec["grounding"][1]["problems"], [])
        self.assertEqual(rec["review_points"], [{"topic": "the pair", "point": "kept U95"}])
        self.assertIn("- review_points entry 1 must be", s.calls("support")[1][1][-1]["content"])

    def test_review_finding_on_the_final_codes_is_recorded_not_a_problem(self):
        s = Script('["U91.0", "U92.1"]',
                   [final([("U91.0", "Invented note two {with braces}."),
                           ("U92.1", "Two invented conditions.")])])
        self.go(s, ids=("b-t-002",))
        rec = self.record("b-t-002")
        self.assertEqual(rec["status"], "complete")
        self.assertEqual([(f["rule"], f["level"], f["codes"]) for f in rec["final_findings"]],
                         [("excludes1_pair", "review", ["U91.0", "U92.1"])])

    def test_empty_first_answer_goes_through(self):
        s = Script("[]", [final([("U95", E1)])])
        self.go(s)
        rec = self.record()
        self.assertEqual((rec["first_codes"], rec["added"], rec["status"]),
                         ([], ["U95"], "complete"))
        self.assertIn("\n[]\n", s.calls("support")[0][1][0]["content"])

    def test_queries_are_drafted(self):
        answer = final([("U95", E1)], queries=[("the side", "left or right is not stated"),
                                               ("the stage", "no stage is given")])
        drafts = json.dumps({"queries": [{"topic": "the side", "question": " Which side? "},
                                         {"topic": "the stage", "question": "Which stage?"}]})
        s = Script('["U95"]', [answer], queries=drafts)
        self.go(s)
        _, messages, tool_defs = s.calls("queries")[0]
        self.assertIsNone(tool_defs)
        text = messages[0]["content"]
        self.assertIn(CASES["b-t-001"][1], text)
        self.assertIn("1. the side: left or right is not stated\n"
                      "2. the stage: no stage is given\n", text)
        rec = self.record()
        self.assertEqual((rec["status"], rec["queries_status"], rec["model_calls"]),
                         ("complete", "drafted", 3))
        self.assertEqual(rec["queries"], [
            {"topic": "the side", "missing": "left or right is not stated",
             "question": "Which side?"},
            {"topic": "the stage", "missing": "no stage is given", "question": "Which stage?"}])
        self.assertEqual(self.answers()["b-t-001"]["final_answer"], ["U95"])

    def test_query_drafts_that_cannot_be_read(self):
        answer = final([("U95", E1)], queries=[("the side", "not stated")])
        for drafts in ("no json", '{"queries": []}', TimeoutError("timed out")):
            with self.subTest(drafts=str(drafts)):
                self.setUp()
                self.go(Script('["U95"]', [answer], queries=drafts))
                rec = self.record()
                self.assertEqual((rec["status"], rec["queries_status"], rec["error"]),
                                 ("complete", "draft_failed", None))
                self.assertEqual(rec["queries"], [{"topic": "the side", "missing": "not stated",
                                                   "question": None}])
                self.assertEqual(self.answers()["b-t-001"]["final_answer"], ["U95"])

    def test_first_answer_that_is_not_a_list(self):
        s = Script("I do not know", [final([("U95", E1)])])
        self.go(s)
        rec = self.record()
        self.assertEqual((rec["status"], rec["first_codes"], rec["final_codes"]),
                         ("needs_person", None, None))
        self.assertEqual(rec["grounding"], [{"attempt": 0, "problems": [
            "the first answer is not a JSON list of codes"]}])
        self.assertEqual(s.calls("support"), [])
        a = self.answers()["b-t-001"]
        self.assertEqual((a["first_valid"], a["final_valid"], a["second_turn"]),
                         (False, False, False))

    def test_model_error_is_recorded(self):
        for script, step, calls in ((Script(TimeoutError("timed out")), "coder", 1),
                                    (Script('["U95"]', [TimeoutError("timed out")]), "support", 2)):
            with self.subTest(step=step):
                self.setUp()
                self.go(script)
                rec = self.record()
                self.assertEqual(rec["status"], "error")
                self.assertEqual(rec["error"], f"{step}: TimeoutError: timed out")
                self.assertIsNone(rec["final_codes"])
                self.assertEqual(rec["model_calls"], calls)
                self.assertEqual(self.raw()[-1]["error"], "TimeoutError: timed out")
                self.assertIsNone(self.raw()[-1]["raw"])
                self.assertEqual(self.answers()["b-t-001"]["error"], rec["error"])

    def test_support_step_that_never_answers(self):
        s = Script('["U95"]', [[use("t")]])
        self.go(s)
        rec = self.record()
        self.assertEqual(len(s.calls("support")), pipeline.MAX_SUPPORT_TURNS)
        self.assertEqual(rec["status"], "needs_person")
        self.assertEqual(rec["grounding"][-1]["problems"],
                         ["the support step did not give an answer within its turns"])
        self.assertEqual((len(rec["lookups"]), rec["lookups_refused"]),
                         (8, pipeline.MAX_SUPPORT_TURNS - 8))

    def test_only_the_note_reaches_the_model(self):
        self.data = make_data_dir(self.root / "s", sentinel=True)
        s = oracle()
        s.support = [[use("t1")]] + s.support
        self.go(s, ids=None)
        self.assertEqual(len(s.calls("coder")), len(CASES))
        for _, messages, _ in s.seen:
            text = json.dumps(messages)
            self.assertNotIn("SENTINEL", text)
            for cid in CASES:
                self.assertNotIn(cid, text)


class RunTests(Base):
    def test_run_json(self):
        self.go(Script('["U95"]', [final([("U95", E1)])]))
        meta = json.loads((self.out / "run.json").read_text())
        self.assertEqual((meta["part"], meta["condition"]), ("pipeline", "with_pipeline"))
        self.assertEqual(meta["code_set"], CODE_SET)
        self.assertEqual(sorted(meta["cases_sha256"]), sorted(CASES))
        self.assertEqual(meta["prompts_sha256"], {
            "part_b_plain.txt": runner._sha(runner.PROMPT_DIR / "part_b_plain.txt"),
            **{f: runner._sha(pipeline.PROMPT_DIR / f)
               for f in ("support.txt", "support_retry.txt", "queries.txt")}})
        self.assertEqual(len(meta["tools_sha256"]), 64)
        self.assertEqual(meta["limits"], {"max_lookups": 8, "max_retries": 1,
                                          "max_support_turns": 14})
        self.assertEqual(meta["checker"]["tabular_version"], "2099")
        self.assertEqual((meta["backend"], meta["model"]), ("fake", "fake"))
        self.assertNotIn("spend", meta)
        self.assertIn("started", meta)

    def test_all_cases_and_the_part_b_scorer(self):
        self.assertEqual(self.go(oracle(), ids=None), len(CASES))
        rows = read_jsonl(self.out / "answers.jsonl")
        self.assertEqual([r["id"] for r in rows], sorted(CASES))
        r = score_b.score(score_b.load_gold(self.data), score_b.load_case_meta(self.data),
                          rows, checker_data=DATA)
        for which in ("first", "final"):
            self.assertEqual(r[which]["overall"]["exact"], len(CASES))
        self.assertEqual(r["second_turns"], len(CASES))
        self.assertEqual(r["not_end_turn"], 0)

    def test_part_c_scorer_counts_what_the_pipeline_dropped(self):
        data = make_c_data_dir(self.root / "c")
        first = {"c-t-001": ["U95", "U96"], "c-t-002": ["U91.0"], "c-t-003": ["U90.012A"]}
        line = {cid: c[1].splitlines()[0] for cid, c in C_CASES.items()}

        def answer(cid):
            if cid == "c-t-001":
                return final([("U95", line[cid])], [("U96", "detail not stated", None)])
            return final([(c, line[cid]) for c in first[cid]])
        s = Script(by_note(C_CASES, lambda cid: json.dumps(first[cid])), [by_note(C_CASES, answer)])
        pipeline.run(data, self.out, ScriptedBackend(s), checker_data=DATA)
        r = score_c.score(score_b.load_gold(data), score_b.load_case_meta(data),
                          read_jsonl(self.out / "answers.jsonl"), checker_data=DATA,
                          gold_hash="h")
        self.assertEqual(r["first"]["overall"]["gap_cases_with_unsupported"], 1)
        self.assertEqual(r["final"]["overall"]["gap_cases_with_unsupported"], 0)
        self.assertEqual((r["first"]["overall"]["exact"], r["final"]["overall"]["exact"]), (2, 3))

    def test_resume_skips_notes_with_a_record(self):
        s = oracle()
        self.assertEqual(self.go(s, ids=None, limit=1), 1)
        self.assertEqual(sorted(p.name for p in (self.out / "records").iterdir()),
                         ["b-t-001.json"])
        self.assertEqual(self.go(s, ids=None), len(CASES) - 1)
        self.assertEqual(self.go(s, ids=None), 0)
        self.assertEqual(len(s.calls("coder")), len(CASES))
        self.assertEqual(len(self.answers()), len(CASES))

    def test_resume_refuses_other_inputs(self):
        self.go(oracle(), ids=None, limit=1)
        with self.assertRaises(ValueError) as cm:
            pipeline.run(self.data, self.out, ScriptedBackend(oracle(), model="other"),
                         checker_data=DATA)
        self.assertIn("model", str(cm.exception))

    def test_unknown_id(self):
        with self.assertRaises(ValueError):
            self.go(oracle(), ids=("nope",))

    def test_remote_needs_a_ledger(self):
        class Remote(ScriptedBackend):
            name = "remote"
        s = oracle()
        with self.assertRaises(ValueError):
            self.go(s, backend=Remote)
        self.assertEqual(s.seen, [])
        self.assertFalse(self.out.exists())

    def test_ledger_records_every_model_call(self):
        led = spend.Ledger(self.root / "spend" / "l.jsonl", 1.0, 1.0, 1e9, run_id="r")
        s = oracle()
        s.support = [[use("t1")]] + s.support
        self.go(s, ids=None, backend=Metered, ledger=led)
        raw = self.raw()
        rows = read_jsonl(self.root / "spend" / "l.jsonl")
        self.assertEqual(len(raw), 2 * len(CASES) + 1)
        self.assertEqual([(r["item_id"], r["turn"]) for r in rows],
                         [(r["id"], r["n"]) for r in raw])
        for r in raw:
            self.assertIsInstance(r["request_chars"], int)
            self.assertEqual(r["usage"], {"input_tokens": 10, "output_tokens": 5})
        support = [r for r in raw if r["step"] == "support"]
        self.assertGreater(support[0]["request_chars"], len(json.dumps(tools.TOOLS)))
        meta = json.loads((self.out / "run.json").read_text())
        self.assertEqual(meta["spend"]["ledger"], "l.jsonl")

    def test_spending_stop_in_the_middle_of_a_note(self):
        class StopAt(spend.Ledger):
            checks, at = 0, 4

            def check(self, request_chars, max_tokens):
                self.checks += 1
                if self.checks == self.at:
                    self.stopped = "spending stop: test"
                    raise spend.SpendStop(self.stopped)
        path = self.root / "spend" / "l.jsonl"
        s = oracle()
        logged = []
        n = self.go(s, ids=None, backend=Metered, log=logged.append,
                    ledger=StopAt(path, 1.0, 1.0, 1e9, run_id="r"))
        self.assertEqual(n, 1)
        self.assertEqual(logged[-1], "spending stop: test")
        self.assertEqual([r["step"] for r in self.raw()], ["coder", "support", "coder"])
        self.assertEqual(sorted(self.answers()), ["b-t-001"])
        self.assertFalse((self.out / "records" / "b-t-002.json").exists())
        n = self.go(s, ids=None, backend=Metered,
                    ledger=spend.Ledger(path, 1.0, 1.0, 5e9, run_id="r"))
        self.assertEqual(n, len(CASES) - 1)
        self.assertEqual(len(self.answers()), len(CASES))
        self.assertEqual([r["step"] for r in self.raw() if r["id"] == "b-t-002"],
                         ["coder", "coder", "support"])

    def test_abort_ends_the_run_and_leaves_no_record(self):
        s = Script('["U95"]', [RemoteAbort("HTTP 401: x")])
        with self.assertRaises(RemoteAbort):
            self.go(s)
        self.assertEqual(read_jsonl(self.out / "answers.jsonl"), [])
        self.assertEqual(list((self.out / "records").iterdir()), [])
        self.assertEqual([r["step"] for r in self.raw()], ["coder"])

    def test_write_answers_from_records(self):
        self.go(oracle(), ids=None)
        before = (self.out / "answers.jsonl").read_bytes()
        (self.out / "answers.jsonl").write_text("stale\n")
        pipeline.write_answers(self.out)
        self.assertEqual((self.out / "answers.jsonl").read_bytes(), before)


class MainTests(unittest.TestCase):
    """pipeline.main with REPO_ROOT, the backend class and the reference
    data patched."""

    ARGS = ["--data-dir", "data", "--run-id", "r1", "--model", "m", "--key-env", "K",
            "--effort", "medium", "--max-tokens", "100"]
    SPEND = ["--price-in", "1", "--price-out", "2", "--max-usd", "5",
             "--ledger", "runs/spend/x.jsonl"]

    def setUp(self):
        self.root = TempDir(self).path
        make_data_dir(self.root)
        self.built = []
        self.script = oracle()

        def fake(*a, **k):
            self.built.append((a, k))
            return Metered(self.script)
        for obj, name, value in ((runner, "REPO_ROOT", self.root),
                                 (model, "ToolBackend", fake),
                                 (checker, "default_data", lambda: DATA)):
            self.addCleanup(setattr, obj, name, getattr(obj, name))
            setattr(obj, name, value)

    def test_run_folder_ledger_and_backend(self):
        pipeline.main(self.ARGS + self.SPEND)
        d = self.root / "runs" / "pipeline" / "r1"
        meta = json.loads((d / "run.json").read_text())
        self.assertEqual((meta["data_dir"], meta["condition"]), ("data", "with_pipeline"))
        self.assertEqual(meta["spend"], {"price_in_usd_per_mtok": 1.0,
                                         "price_out_usd_per_mtok": 2.0, "max_usd": 5.0,
                                         "ledger": "runs/spend/x.jsonl"})
        self.assertEqual(len(read_jsonl(d / "answers.jsonl")), len(CASES))
        self.assertEqual(len(read_jsonl(self.root / "runs" / "spend" / "x.jsonl")),
                         2 * len(CASES))
        self.assertEqual(self.built, [(("m", "K"), {"effort": "medium", "max_tokens": 100})])

    def test_ids_and_limit(self):
        pipeline.main(self.ARGS + self.SPEND + ["--ids", "b-t-002,b-t-003", "--limit", "1"])
        d = self.root / "runs" / "pipeline" / "r1"
        self.assertEqual([r["id"] for r in read_jsonl(d / "answers.jsonl")], ["b-t-002"])

    def test_spend_options_are_required(self):
        for drop in range(4):
            argv = self.ARGS + self.SPEND[:2 * drop] + self.SPEND[2 * drop + 2:]
            with self.assertRaises(SystemExit):
                pipeline.main(argv)
        self.assertEqual(self.built, [])

    def test_ledger_must_be_under_runs_spend(self):
        with self.assertRaises(SystemExit):
            pipeline.main(self.ARGS + self.SPEND[:-1] + ["runs/pipeline/x.jsonl"])
        self.assertEqual(self.built, [])

    def test_data_dir_and_model_are_required(self):
        for i in (0, 4):
            with self.assertRaises(SystemExit):
                pipeline.main(self.ARGS[:i] + self.ARGS[i + 2:] + self.SPEND)
        self.assertEqual(self.built, [])

    def test_unknown_data_folder_is_a_usage_error(self):
        with self.assertRaises(SystemExit):
            pipeline.main(["--data-dir", "nowhere"] + self.ARGS[2:] + self.SPEND)

    def test_bad_run_id(self):
        with self.assertRaises(SystemExit):
            pipeline.main(["--data-dir", "data", "--run-id", "a/b"] + self.ARGS[4:] + self.SPEND)

    def test_rederive(self):
        with self.assertRaises(SystemExit):
            pipeline.main(["--run-id", "r1", "--rederive"])
        pipeline.main(self.ARGS + self.SPEND)
        d = self.root / "runs" / "pipeline" / "r1"
        before = (d / "answers.jsonl").read_bytes()
        (d / "answers.jsonl").write_text("stale\n")
        calls = len(self.script.seen)
        pipeline.main(["--run-id", "r1", "--rederive"])
        self.assertEqual((d / "answers.jsonl").read_bytes(), before)
        self.assertEqual(len(self.script.seen), calls)

    def test_module_entry_usage(self):
        p = subprocess.run([sys.executable, "-m", "medcode_eval.pipeline"], cwd=REPO_ROOT,
                           capture_output=True, text=True, stdin=subprocess.DEVNULL)
        self.assertEqual(p.returncode, 2)


if __name__ == "__main__":
    unittest.main()

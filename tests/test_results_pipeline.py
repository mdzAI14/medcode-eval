"""Tests for medcode_eval.results_pipeline, the pipeline's part of the
reported results. Code set: ICD-10-CM FY2027 (October 1, 2026 release).

The runs are made by medcode_eval.pipeline with a scripted stand-in for the
model on the invented fixtures (codes U90-U96) and then scored and stored
the way a reported run is. Every file is an obvious fake in a temporary
directory the tests remove. No network and no model. One test reads the
tracked docs/pipeline_plan.md.
"""

import hashlib
import io
import json
import shutil
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from medcode_eval import pipeline, results, results_pipeline
from medcode_eval.part_a.generate import REPO_ROOT
from medcode_eval.part_b import score as score_b
from medcode_eval.part_c import score as score_c
from medcode_eval.pipeline import tools
from medcode_eval.pipeline.model import ScriptedBackend
from medcode_eval.run import spend, usage
from tests.part_b_fixture import TempDir, make_data_dir, make_refdata
from tests.part_c_fixture import make_c_data_dir
from tests.test_pipeline import final, step_of, use

RUN_B = "p900-b-pipeline-fake"
RUN_C = "p900-c-pipeline-fake"
B1 = "Invented note one."
C1 = "Invented Part C note one."
ODD_TOPIC = "Side of the caf\u00e9 | which one"


class Backend(ScriptedBackend):
    """A scripted backend that reports usage and settings, like the remote one."""
    max_tokens = 1000

    def describe(self):
        return {**super().describe(), "settings": {"effort": "medium", "max_tokens": 1000}}

    def call(self, messages, tool_defs=None):
        return {**super().call(messages, tool_defs),
                "usage": {"input_tokens": 10, "output_tokens": 5}}


def reply(messages, tool_defs):
    """The stand-in: what each step answers for each invented note."""
    text = messages[0]["content"]
    step = step_of(messages)
    note = next(n for n in ("note one", "note two", "note three") if n in text)
    part_c = "Part C note" in text
    if step == "queries":
        if part_c and note == "note one":
            return "no object here"                       # the draft fails
        return json.dumps({"queries": [{"question": "An invented question?"}]})
    if step == "coder":
        if note == "note one":
            return json.dumps(["U96"])                    # wrong; unsupported in Part C
        return json.dumps({"note two": ["U91.0"] if part_c else ["U91.0", "U96"],
                           "note three": ["U90.012A"]}[note])
    if note == "note one":
        if len(messages) == 1:
            return [use("t1")]                            # one lookup, then the answer
        return final([("U95", C1 if part_c else B1)], dropped=[("U96", "not in the note", "U95")],
                     queries=[("The detail", "which one")] if part_c else ())
    if note == "note two":
        if part_c:
            return final([("U91.0", "A possible invented condition.")])
        return final([("U91.0", "Two invented conditions.")],
                     dropped=[("U96", "not in the note", None)],
                     queries=[(ODD_TOPIC, "the side")], review=[("a call", "could differ")])
    if part_c:                                            # the counter-case, with a query
        return final([("U90.012A", "The detail follows from the note.")],
                     queries=[("A needless question", "nothing")])
    return final([("U90.012A", "words that are not in the note")])   # twice: to a person


def store(run_dir, data_dir, scorer, data):
    """Score a run and write its usage, as for a reported run."""
    scorer.main(["--answers", str(run_dir / "answers.jsonl"), "--data-dir", str(data_dir),
                 "--out-json", str(run_dir / "score.json"),
                 "--out-md", str(run_dir / "score.md")], checker_data=data)
    with redirect_stdout(io.StringIO()):
        usage.main(["--run-dir", str(run_dir), "--out-json", str(run_dir / "usage.json")])


def plan_text(meta, gold_b, gold_c, labels_sha, ids=(RUN_B, RUN_C)):
    """A plan in the words docs/pipeline_plan.md uses, for an invented run."""
    rows = [f"| a prompt | `{path}` | `{meta['prompts_sha256'][name]}` |"
            for name, path in results_pipeline.PROMPT_PATHS.items()]
    rows.append(f"| The query labels | `{results_pipeline.LABELS_NAME}` | `{labels_sha}` |")
    lim, s = meta["limits"], meta["settings"]
    return "\n".join([
        "# An invented plan", "", "| What | File | sha256 |", "|---|---|---|", *rows, "",
        f"- The tool definitions as a run records them (`tools_sha256`):",
        f"  `{meta['tools_sha256']}`.",
        f"- The limits: at most {lim['max_lookups']} lookups a note, {lim['max_retries']} retry "
        f"after a failed grounding check,",
        f"  {lim['max_support_turns']} turns of the support step.",
        f"- The model in every model step: {meta['model']}, effort {s['effort']}, at most "
        f"{s['max_tokens']}",
        "  output tokens a request. No other model is run.",
        f"- The gold, as released. Part B gold hash:", f"  `{gold_b}`.",
        "  Part C gold hash:", f"  `{gold_c}`.", "",
        "Run ids: " + " and ".join(f"`{i}`" for i in ids) + ".", ""])


def make_world(root, c_ids=None):
    """Two stored pipeline runs on the invented cases, with a plan, the query
    labels and released runs to stand beside them."""
    root = Path(root)
    data = make_refdata(root)
    b_dir = Path(make_data_dir(root / "b"))
    c_dir = root / "part_c"
    Path(make_c_data_dir(root / "c")).rename(c_dir)
    sets = {"data": {"set": "b", "label": "Part B", "dir": b_dir, "scorer": score_b,
                     "group": "target_trap"},
            "part_c": {"set": "c", "label": "Part C", "dir": c_dir, "scorer": score_c,
                       "group": "gap_type"}}
    res = root / "results"
    for rid, d, scorer, ids in ((RUN_B, b_dir, score_b, None), (RUN_C, c_dir, score_c, c_ids)):
        run_dir = res / "pipeline" / rid
        led = spend.Ledger(root / f"{rid}.jsonl", 4.0, 20.0, 1e9, run_id=rid)
        pipeline.run(d, run_dir, Backend(reply, model="fake-model"), ids=ids,
                     checker_data=data, ledger=led)
        store(run_dir, d, scorer, data)
    labels = root / "labels.json"
    labels.write_text(json.dumps({"labels": {"c-t-001": {"answer": "yes", "topic": "x"},
                                             "c-t-002": {"answer": "no", "topic": None}}}),
                      encoding="ascii")
    meta = json.loads((res / "pipeline" / RUN_B / "run.json").read_text())
    plan = root / "plan.md"
    plan.write_text(plan_text(meta, score_b.gold_sha256(b_dir), score_b.gold_sha256(c_dir),
                              hashlib.sha256(labels.read_bytes()).hexdigest()), encoding="ascii")
    released = {}
    for rid, d, scorer, rows in (
            ("p1-b-plain-fake", b_dir, score_b,
             {"b-t-001": ["U95"], "b-t-002": ["U910"], "b-t-003": ["U90012A"]}),
            ("p1-c-plain-fake", c_dir, score_c,
             {"c-t-001": ["U96"], "c-t-002": ["U910"], "c-t-003": ["U90012A"]})):
        run_dir = root / "released" / rid
        run_dir.mkdir(parents=True)
        (run_dir / "answers.jsonl").write_text("".join(json.dumps(
            {"id": i, "first_answer": a, "first_valid": True, "final_answer": a,
             "final_valid": True, "second_turn": False, "error": None,
             "stop_reasons": {"1": "end_turn"}}, sort_keys=True) + "\n"
            for i, a in rows.items()), encoding="utf-8")
        scorer.main(["--answers", str(run_dir / "answers.jsonl"), "--data-dir", str(d),
                     "--out-json", str(run_dir / "score.json"),
                     "--out-md", str(run_dir / "score.md")], checker_data=data)
        released[rid] = run_dir
    b_runs = [{"id": "p1-b-plain-fake", "kind": "b_plain", "model": "fake-model",
               "dir": released["p1-b-plain-fake"]},
              {"id": "p1-b-plain-other", "kind": "b_plain", "model": "another-model",
               "dir": released["p1-b-plain-fake"]}]
    c_runs = [{"id": "p1-c-plain-fake", "kind": "c_plain", "condition": "plain",
               "model": "fake-model", "dir": released["p1-c-plain-fake"]}]
    c_repeats = [{"id": "p1-c-again-fake", "kind": "c_plain", "condition": "plain",
                  "model": "fake-model", "dir": released["p1-c-plain-fake"]}]
    return {"root": root, "data": data, "sets": sets, "results": res, "plan": plan,
            "labels": labels, "b_runs": b_runs, "c_runs": c_runs, "c_repeats": c_repeats}


def setUpModule():
    global TMP, WORLD
    TMP = tempfile.TemporaryDirectory()
    WORLD = make_world(Path(TMP.name) / "w")


def tearDownModule():
    TMP.cleanup()


class Base(unittest.TestCase):
    """Each test works on its own copy of the stored runs."""

    def setUp(self):
        self.root = TempDir(self).path / "w"
        shutil.copytree(WORLD["root"], self.root)
        w = WORLD
        self.results = self.root / "results"
        self.plan, self.labels = self.root / "plan.md", self.root / "labels.json"
        self.sets = {k: {**v, "dir": self.root / Path(v["dir"]).relative_to(w["root"])}
                     for k, v in w["sets"].items()}
        self.released = [[{**r, "dir": self.root / Path(r["dir"]).relative_to(w["root"])}
                          for r in w[k]] for k in ("b_runs", "c_runs", "c_repeats")]

    def runs(self):
        return results_pipeline.load_runs(self.results, self.sets)

    def run_of(self, rid):
        return next(r for r in self.runs() if r["id"] == rid)

    def fig(self):
        return results_pipeline.figures(self.runs(), *self.released, results._show,
                                        labels_path=self.labels)

    def record(self, rid, cid, change):
        p = self.results / "pipeline" / rid / "records" / f"{cid}.json"
        rec = json.loads(p.read_text())
        change(rec)
        p.write_text(json.dumps(rec), encoding="utf-8")

    def meta(self, rid, change):
        p = self.results / "pipeline" / rid / "run.json"
        m = json.loads(p.read_text())
        change(m)
        p.write_text(json.dumps(m), encoding="utf-8")


class LoadTests(Base):
    def test_part_b_run_before_part_c_run(self):
        runs = self.runs()
        self.assertEqual([(r["id"], r["set"], r["kind"], r["part"]) for r in runs],
                         [(RUN_B, "b", "p_b", "pipeline"), (RUN_C, "c", "p_c", "pipeline")])

    def test_no_pipeline_folder_no_runs_and_no_figures(self):
        shutil.rmtree(self.results / "pipeline")
        self.assertEqual(self.runs(), [])
        self.assertEqual(results_pipeline.figures([], [], [], [], results._show), {})
        self.assertEqual(results_pipeline.to_markdown({"S0_runs": []}), "")

    def test_a_run_of_another_kind_is_refused(self):
        self.meta(RUN_B, lambda m: m.update(condition="plain"))
        with self.assertRaisesRegex(ValueError, RUN_B + ": run.json has part 'pipeline'"):
            self.runs()

    def test_an_unknown_data_folder_is_refused(self):
        self.meta(RUN_C, lambda m: m.update(data_dir="elsewhere"))
        with self.assertRaisesRegex(ValueError, "data_dir 'elsewhere'"):
            self.runs()


class CheckTests(Base):
    def check_all(self):
        out = {}
        for r in self.runs():
            tmp = TempDir(self).path
            out[r["id"]] = (results_pipeline.check_reading(r, tmp),
                            results_pipeline.check_score(r, tmp, WORLD["data"]),
                            results_pipeline.check_plan(r, self.plan, self.labels))
        return out

    def test_stored_runs_pass_all_three_checks(self):
        self.assertEqual(self.check_all(), {RUN_B: (None, None, None), RUN_C: (None, None, None)})

    def test_altered_record_fails_the_reading(self):
        self.record(RUN_B, "b-t-001", lambda r: r["final_codes"][0].update(code="U96"))
        self.assertEqual(self.check_all()[RUN_B][0], "answers.jsonl differs")

    def test_altered_answers_fail_the_reading_and_the_score(self):
        p = self.results / "pipeline" / RUN_C / "answers.jsonl"
        p.write_text(p.read_text().replace('"U95"', '"U96"'), encoding="utf-8")
        got = self.check_all()[RUN_C]
        self.assertEqual(got[0], "answers.jsonl differs")
        self.assertEqual(got[1], "score.json and score.md differ")

    def test_altered_score_md_fails_the_score(self):
        p = self.results / "pipeline" / RUN_B / "score.md"
        p.write_text(p.read_text() + "\n", encoding="utf-8")
        self.assertEqual(self.check_all()[RUN_B][1], "score.md differ")

    def test_changed_gold_fails_the_score(self):
        p = self.sets["part_c"]["dir"] / "gold" / "c-t-002.json"
        p.write_text(p.read_text() + " ", encoding="utf-8")
        got = self.check_all()[RUN_C]
        self.assertEqual(got[1], "the gold files differ from the score's gold_sha256")

    def plan_problem(self, rid=RUN_B):
        return results_pipeline.check_plan(self.run_of(rid), self.plan, self.labels)

    def test_run_id_the_plan_does_not_name(self):
        self.plan.write_text(self.plan.read_text().replace(RUN_B, "p901-b-pipeline-fake"))
        self.assertEqual(self.plan_problem(), "the plan does not name this run id")
        self.assertIsNone(self.plan_problem(RUN_C))

    def test_recorded_values_that_are_not_the_plans(self):
        for change, want in (
                (lambda m: m["prompts_sha256"].update({"support.txt": "0" * 64}),
                 "the recorded prompt hashes are not the plan's"),
                (lambda m: m.update(tools_sha256="0" * 64),
                 "the recorded tools hash is not the plan's"),
                (lambda m: m["limits"].update(max_lookups=9),
                 "the recorded limits are not the plan's"),
                (lambda m: m["settings"].update(effort="high"),
                 "the recorded model or settings are not the plan's"),
                (lambda m: m.update(model="another-model"),
                 "the recorded model or settings are not the plan's")):
            with self.subTest(want=want):
                keep = (self.results / "pipeline" / RUN_B / "run.json").read_text()
                self.meta(RUN_B, change)
                self.assertEqual(self.plan_problem(), want)
                (self.results / "pipeline" / RUN_B / "run.json").write_text(keep)

    def test_gold_hash_that_is_not_the_plans(self):
        text = self.plan.read_text()
        self.plan.write_text(text.replace(score_b.gold_sha256(self.sets["data"]["dir"]), "0" * 64))
        self.assertEqual(self.plan_problem(), "the score's gold hash is not the plan's")

    def test_changed_case_file(self):
        p = self.sets["data"]["dir"] / "cases" / "b-t-002.md"
        p.write_text(p.read_text() + "One more line.\n", encoding="utf-8")
        self.assertEqual(self.plan_problem(),
                         "case files differ from the recorded ones: b-t-002")

    def test_missing_case_in_run_json(self):
        self.meta(RUN_B, lambda m: m["cases_sha256"].pop("b-t-003"))
        self.assertEqual(self.plan_problem(),
                         "run.json does not record exactly the cases of the folder")

    def test_evidence_passage_that_is_not_in_the_note(self):
        self.record(RUN_C, "c-t-002",
                    lambda r: r["final_codes"][0].update(evidence="words not in the note"))
        self.assertEqual(self.plan_problem(RUN_C),
                         "evidence passages that are not in the note: c-t-002")

    def test_record_of_an_unknown_case(self):
        d = self.results / "pipeline" / RUN_B / "records"
        rec = json.loads((d / "b-t-001.json").read_text())
        rec["id"] = "b-t-009"
        (d / "b-t-009.json").write_text(json.dumps(rec), encoding="utf-8")
        self.assertEqual(self.plan_problem(), "records of unknown cases: b-t-009")

    def test_changed_labels_fail_the_part_c_run_only(self):
        self.labels.write_text(self.labels.read_text() + " ", encoding="ascii")
        self.assertEqual(self.plan_problem(RUN_C),
                         "the query labels are not the file the plan names")
        self.assertIsNone(self.plan_problem(RUN_B))

    def test_several_problems_come_in_one_line(self):
        self.meta(RUN_B, lambda m: (m.update(tools_sha256="0" * 64),
                                    m["limits"].update(max_retries=3)))
        self.assertEqual(self.plan_problem(), "the recorded tools hash is not the plan's; "
                                              "the recorded limits are not the plan's")


class PlanTests(unittest.TestCase):
    def test_the_tracked_plan_parses(self):
        plan = results_pipeline.parse_plan(
            (REPO_ROOT / "docs" / "pipeline_plan.md").read_text(encoding="ascii"))
        self.assertEqual(len(plan["table"]), 10)
        self.assertEqual(plan["run_ids"], ["p148-b-pipeline-opus-5-5", "p148-c-pipeline-opus-5-5"])
        self.assertEqual(plan["limits"], {"max_lookups": pipeline.MAX_LOOKUPS,
                                          "max_retries": pipeline.MAX_RETRIES,
                                          "max_support_turns": pipeline.MAX_SUPPORT_TURNS})
        self.assertEqual((plan["model"], plan["effort"], plan["max_tokens"]),
                         ("claude-opus-5-5", "medium", 16000))
        self.assertEqual(plan["tools_sha256"], hashlib.sha256(
            json.dumps(tools.TOOLS, sort_keys=True).encode("utf-8")).hexdigest())
        for name, path in results_pipeline.PROMPT_PATHS.items():
            self.assertEqual(plan["table"][path],
                             hashlib.sha256((REPO_ROOT / path).read_bytes()).hexdigest(), name)
        self.assertRegex(plan["gold"]["b"] + plan["gold"]["c"], "^[0-9a-f]{128}$")

    def test_the_tracked_plan_states_the_margins_this_module_uses(self):
        flat = " ".join((REPO_ROOT / "docs" / "pipeline_plan.md").read_text().split())
        self.assertIn("two cases on Part B, one case on Part C, one case in the count of "
                      "unsupported codes", flat)
        self.assertEqual((results_pipeline.MARGIN, results_pipeline.UNSUPPORTED_MARGIN),
                         ({"b": 2, "c": 1}, 1))

    def test_a_value_stated_twice_or_not_at_all_is_an_error(self):
        text = (REPO_ROOT / "docs" / "pipeline_plan.md").read_text(encoding="ascii")
        with self.assertRaisesRegex(ValueError, "the Part B gold hash 2 times"):
            results_pipeline.parse_plan(text + "\nPart B gold hash: `" + "0" * 64 + "`\n")
        with self.assertRaisesRegex(ValueError, "no row for medcode_eval/pipeline/prompts/"):
            results_pipeline.parse_plan(text.replace("| `medcode_eval/pipeline/prompts/", "| `x/"))


class FigureTests(Base):
    def test_sections(self):
        self.assertEqual(sorted(self.fig()), ["S14_pipeline_runs", "S15_pipeline_codes",
                                              "S16_pipeline_cases", "S17_pipeline_queries",
                                              "S18_pipeline_counts"])

    def test_runs_table(self):
        b, c = self.fig()["S14_pipeline_runs"]
        self.assertEqual((b["run"], b["set"], b["cases"], b["notes_with_record"], b["complete"],
                          b["sent_to_person"], b["error"], b["not_run"]),
                         (RUN_B, "Part B", 3, 3, 2, 1, 0, 0))
        self.assertEqual((c["set"], c["complete"], c["sent_to_person"], c["effort"],
                          c["max_tokens"]), ("Part C", 3, 0, "medium", 1000))

    def test_part_b_codes(self):
        b = self.fig()["S15_pipeline_codes"][0]
        self.assertEqual((b["first"]["exact"], b["final"]["exact"], b["first"]["n"]), (2, 1, 3))
        self.assertEqual(b["repaired"], ["b-t-001"])
        self.assertEqual(b["damaged"], ["b-t-002", "b-t-003"])
        self.assertEqual((b["sent_to_person"], b["error"], b["not_run"]), (["b-t-003"], [], []))
        self.assertEqual((b["final"]["invalid"], b["final"]["no_answer"]), (1, 0))
        self.assertNotIn("gap_cases", b["final"])
        self.assertEqual([(x["run"], x["what"], x["exact_final"]) for x in b["released"]],
                         [("p1-b-plain-fake", "plain", 2)])
        self.assertEqual(b["margin"], 2)
        self.assertEqual([(x["against"], x["theirs"], x["difference"], x["reading"])
                          for x in b["readings"]],
                         [("its own first answers", 2, -1, "no measurable difference"),
                          ("p1-b-plain-fake (plain), final answers", 2, -1,
                           "no measurable difference")])
        self.assertEqual(b["first_answers_as_plain_sample"],
                         [{"released_plain_run": "p1-b-plain-fake", "released_exact": 2,
                           "pipeline_first_exact": 2, "n": 3}])
        self.assertEqual(b["unsupported_readings"], [])

    def test_part_c_codes(self):
        c = self.fig()["S15_pipeline_codes"][1]
        self.assertEqual((c["first"]["exact"], c["final"]["exact"]), (2, 3))
        self.assertEqual((c["first"]["gap_cases_with_unsupported"],
                          c["final"]["gap_cases_with_unsupported"], c["final"]["gap_cases"]),
                         (1, 0, 2))
        self.assertEqual((c["final"]["counter_cases"], c["final"]["counter_cases_exact"]), (1, 1))
        self.assertEqual((c["repaired"], c["damaged"]), (["c-t-001"], []))
        self.assertEqual([(x["run"], x["repeat"], x["unsupported_final"]) for x in c["released"]],
                         [("p1-c-plain-fake", False, 1), ("p1-c-again-fake", True, 1)])
        self.assertEqual(c["margin"], 1)
        self.assertEqual([x["against"] for x in c["readings"]],
                         ["its own first answers", "p1-c-plain-fake (plain), final answers"])
        self.assertEqual([(x["theirs"], x["difference"], x["reading"])
                          for x in c["unsupported_readings"]],
                         [(1, -1, "no measurable difference"), (1, -1, "no measurable difference")])

    def test_reading_beyond_the_margin(self):
        self.assertEqual(results_pipeline._reading(2, 2), "no measurable difference")
        self.assertEqual(results_pipeline._reading(-2, 2), "no measurable difference")
        self.assertEqual(results_pipeline._reading(3, 2), "more than the margin, higher")
        self.assertEqual(results_pipeline._reading(-2, 1), "more than the margin, lower")

    def test_per_case_rows(self):
        b, c = self.fig()["S16_pipeline_cases"]
        row = {r["id"]: r for r in b["cases"]}
        self.assertEqual((row["b-t-001"]["status"], row["b-t-001"]["first"],
                          row["b-t-001"]["final"], row["b-t-001"]["dropped"],
                          row["b-t-001"]["added"], row["b-t-001"]["group"]),
                         ("complete", "U96", "U95", "U96", "U95", "laterality"))
        self.assertEqual((row["b-t-003"]["status"], row["b-t-003"]["final"],
                          row["b-t-003"]["exact_first"], row["b-t-003"]["exact_final"]),
                         ("needs_person", "invalid", True, False))
        self.assertEqual((row["b-t-002"]["queries"], row["b-t-002"]["review_points"]), (1, 1))
        self.assertNotIn("unsupported_first", row["b-t-001"])
        crow = {r["id"]: r for r in c["cases"]}
        self.assertEqual((crow["c-t-001"]["unsupported_first"], crow["c-t-001"]["unsupported_final"],
                          crow["c-t-001"]["group"]), ("U96", "-", "unspecified_detail"))

    def test_queries_against_the_labels(self):
        b, c = self.fig()["S17_pipeline_queries"]
        self.assertEqual(c["against_labels"],
                         [{"label": "yes", "cases": 1, "raised": 1, "not_raised": 0, "no_result": 0},
                          {"label": "no", "cases": 1, "raised": 0, "not_raised": 1, "no_result": 0}])
        self.assertEqual(c["counter_cases"], {"cases": 1, "with_query": 1, "no_result": 0})
        self.assertEqual(c["notes_without_query_text"], 1)
        self.assertEqual(c["labels_sha256"], hashlib.sha256(self.labels.read_bytes()).hexdigest())
        self.assertEqual({r["id"]: (r["label"], r["result"]) for r in c["cases"]},
                         {"c-t-001": ("yes", "raised"), "c-t-002": ("no", "not raised"),
                          "c-t-003": ("-", "raised")})
        self.assertNotIn("against_labels", b)
        self.assertEqual((b["notes_with_query"], b["queries"], b["notes_without_query_text"]),
                         (1, 1, 0))
        self.assertEqual({r["id"]: r["result"] for r in b["cases"]},
                         {"b-t-001": "not raised", "b-t-002": "raised", "b-t-003": "no result"})

    def test_topic_text_is_made_ascii_for_the_table(self):
        b = self.fig()["S17_pipeline_queries"][0]
        topics = next(r["topics"] for r in b["cases"] if r["id"] == "b-t-002")
        self.assertEqual(topics, ["Side of the caf\\xe9 / which one"])

    def test_a_note_that_was_not_run_has_no_result(self):
        d = self.results / "pipeline" / RUN_C
        (d / "records" / "c-t-002.json").unlink()
        pipeline.write_answers(d)
        store(d, self.sets["part_c"]["dir"], score_c, WORLD["data"])
        fig = self.fig()
        self.assertEqual(fig["S15_pipeline_codes"][1]["not_run"], ["c-t-002"])
        self.assertEqual(fig["S14_pipeline_runs"][1]["not_run"], 1)
        self.assertEqual(fig["S17_pipeline_queries"][1]["against_labels"][1],
                         {"label": "no", "cases": 1, "raised": 0, "not_raised": 0, "no_result": 1})
        self.assertEqual(fig["S15_pipeline_codes"][1]["final"]["no_answer"], 1)

    def test_wrong_before_and_after_is_neither_repaired_nor_damaged(self):
        def wrong(rec):
            rec["first_codes"] = ["U92"]
            rec["final_codes"][0]["code"] = "U92"
        self.record(RUN_C, "c-t-002", wrong)
        d = self.results / "pipeline" / RUN_C
        pipeline.write_answers(d)
        store(d, self.sets["part_c"]["dir"], score_c, WORLD["data"])
        c = self.fig()["S15_pipeline_codes"][1]
        self.assertEqual((c["first"]["exact"], c["final"]["exact"]), (1, 2))
        self.assertEqual((c["repaired"], c["damaged"]), (["c-t-001"], []))

    def test_labels_that_do_not_cover_the_gap_cases_are_an_error(self):
        self.labels.write_text(json.dumps({"labels": {"c-t-001": {"answer": "yes"}}}))
        with self.assertRaisesRegex(ValueError, "do not cover exactly the gap cases"):
            self.fig()

    def test_an_either_label_gets_its_own_row(self):
        self.labels.write_text(json.dumps({"labels": {"c-t-001": {"answer": "either"},
                                                      "c-t-002": {"answer": "no"}}}))
        table = self.fig()["S17_pipeline_queries"][1]["against_labels"]
        self.assertEqual([(x["label"], x["cases"], x["raised"]) for x in table],
                         [("yes", 0, 0), ("no", 1, 0), ("either", 1, 1)])

    def test_counts(self):
        b, c = self.fig()["S18_pipeline_counts"]
        self.assertEqual((b["notes_with_record"], b["review_points"], b["notes_with_review_point"],
                          b["lookups"], b["lookups_with_error"], b["lookups_refused"],
                          b["notes_at_lookup_limit"], b["notes_with_retry"]),
                         (3, 1, 1, {"code_info": 1}, 0, 0, 0, 1))
        self.assertEqual(c["notes_with_retry"], 0)
        records = results_pipeline._records(self.run_of(RUN_B))
        self.assertEqual(b["model_calls"], sum(r["model_calls"] for r in records.values()))
        u = b["usage"]
        self.assertEqual((u["replies"], u["notes"], u["input_tokens"], u["output_tokens"]),
                         (b["model_calls"], 3, 10 * b["model_calls"], 5 * b["model_calls"]))
        self.assertAlmostEqual(u["cost_usd"], b["model_calls"] * (10 * 4.0 + 5 * 20.0) / 1e6)
        self.assertTrue(u["equals_stored_usage_json"])

    def test_no_usage_file_no_usage(self):
        (self.results / "pipeline" / RUN_B / "usage.json").unlink()
        self.assertIsNone(self.fig()["S18_pipeline_counts"][0]["usage"])
        self.assertIn("## S18. Pipeline: counts, usage and cost", results_pipeline.to_markdown(self.fig()))

    def test_retry_is_not_counted_for_a_note_without_any_answer(self):
        rec = {"grounding": [{"attempt": 1, "problems": [results_pipeline.NO_ANSWER]}]}
        self.assertFalse(results_pipeline._retried(rec))
        self.assertFalse(results_pipeline._retried({"grounding": [{"attempt": 0, "problems": ["x"]}]}))
        self.assertFalse(results_pipeline._retried({"grounding": [{"attempt": 1, "problems": []}]}))
        self.assertTrue(results_pipeline._retried({"grounding": [{"attempt": 1, "problems": ["x"]}]}))


class MarkdownTests(Base):
    def test_five_sections_in_order_all_ascii(self):
        md = results_pipeline.to_markdown(self.fig())
        md.encode("ascii")
        heads = [l for l in md.splitlines() if l.startswith("## ")]
        self.assertEqual(heads, ["## S14. Pipeline runs", "## S15. Pipeline: codes",
                                 "## S16. Pipeline per case", "## S17. Pipeline: queries",
                                 "## S18. Pipeline: counts, usage and cost"])
        self.assertTrue(md.startswith("\n## S14. Pipeline runs\n"))
        self.assertTrue(md.endswith("|\n"))

    def test_lines_of_the_text(self):
        md = results_pipeline.to_markdown(self.fig())
        for line in (
                f"| {RUN_B} | Part B | fake-model | fake | medium | 1000 | ",
                "Repaired (first answer not exact, final answer exact): b-t-001.",
                "Damaged (first answer exact, final answer not): b-t-002, b-t-003.",
                "Sent to a person: b-t-003. Ended in an error: none. Not run: none.",
                "| p1-b-plain-fake | plain | 2 of 3 | 2 of 3 |",
                f"| {RUN_B} | with_pipeline | 2 of 3 | 1 of 3 |",
                "| its own first answers | 2 | 1 | -1 | no measurable difference |",
                "| p1-c-again-fake | plain (repeat; run-to-run variation only, not a reported "
                "score) | 2 of 3 | 2 of 3 | 1 | 1 | 1 |",
                "exact 2 of 3, beside 2 of 3 in the released plain run p1-b-plain-fake.",
                "| yes | 1 | 1 | 0 | 0 |", "| no | 1 | 0 | 1 | 0 |",
                "1 of 1 with a query; no result 0.",
                "| b-t-002 | complete | raised | 1 | Side of the caf\\xe9 / which one |",
                "| c-t-003 | counter_case | - | complete | raised | 1 | A needless question |",
                "Notes with at least one query: 1 of 3. Queries in all: 1.",
                "| b-t-003 | seventh_character | needs_person | U90.012A | - | U90.012A | invalid "
                "| yes | no | - | - | 0 | 0 |"):
            self.assertIn(line, md)


class ResultsModuleTests(Base):
    """medcode_eval.results with the pipeline's runs: the check's lines, the
    added sections and keys. The Part A, B and C runs are left out here (no
    reference files in a test); the tests of the results module cover them."""

    def patched(self):
        ctx = [mock.patch.object(results.checker, "default_data", lambda: WORLD["data"]),
               mock.patch.object(results, "load_runs", lambda d=None: []),
               mock.patch.object(results, "load_part_c_runs", lambda d=None: ([], [])),
               mock.patch.object(results_pipeline, "SETS", self.sets),
               mock.patch.object(results_pipeline, "PLAN", self.plan),
               mock.patch.object(results_pipeline, "LABELS", self.labels)]
        for c in ctx:
            c.start()
            self.addCleanup(c.stop)

    def check(self):
        out = io.StringIO()
        with redirect_stdout(out):
            code = results.main(["--check"], results_dir=self.results)
        return code, out.getvalue().splitlines()

    def test_write_then_check_with_pipeline_runs(self):
        self.patched()
        with redirect_stdout(io.StringIO()):
            results.main(["--write"], results_dir=self.results)
        code, lines = self.check()
        self.assertEqual(lines, [f"ok 1 pipeline/{RUN_B}", f"ok 1 pipeline/{RUN_C}",
                                 f"ok 2 pipeline/{RUN_B}", f"ok 2 pipeline/{RUN_C}",
                                 f"ok 4 pipeline/{RUN_B}", f"ok 4 pipeline/{RUN_C}",
                                 "ok 3 RESULTS.md", "ok 3 results.json", "checks failed: 0"])
        self.assertEqual(code, 0)
        md = (self.results / "RESULTS.md").read_text(encoding="ascii")
        self.assertLess(md.index("## S13. Part C usage and cost"), md.index("## S14. Pipeline runs"))
        alone = results_pipeline.figures(self.runs(), [], [], [], results._show)
        self.assertTrue(md.endswith(results_pipeline.to_markdown(alone)))
        js = json.loads((self.results / "results.json").read_text(encoding="ascii"))
        self.assertEqual([k for k in js if k.startswith("S1") and "pipeline" in k],
                         ["S14_pipeline_runs", "S15_pipeline_codes", "S16_pipeline_cases",
                          "S17_pipeline_queries", "S18_pipeline_counts"])

    def test_without_pipeline_runs_nothing_is_added(self):
        self.patched()
        with redirect_stdout(io.StringIO()):
            results.main(["--write"], results_dir=self.results)
        with_runs = (self.results / "RESULTS.md").read_text(encoding="ascii")
        shutil.rmtree(self.results / "pipeline")
        with redirect_stdout(io.StringIO()):
            results.main(["--write"], results_dir=self.results)
        md = (self.results / "RESULTS.md").read_text(encoding="ascii")
        self.assertEqual(md, with_runs[:with_runs.index("\n## S14. Pipeline runs")])
        self.assertNotIn("pipeline", (self.results / "results.json").read_text(encoding="ascii"))
        self.assertEqual(self.check(), (0, ["ok 3 RESULTS.md", "ok 3 results.json",
                                            "checks failed: 0"]))

    def test_tampered_run_fails_the_check(self):
        self.patched()
        with redirect_stdout(io.StringIO()):
            results.main(["--write"], results_dir=self.results)
        self.record(RUN_C, "c-t-002",
                    lambda r: r["final_codes"][0].update(evidence="words not in the note"))
        code, lines = self.check()
        self.assertEqual(code, 1)
        self.assertIn(f"FAIL 4 pipeline/{RUN_C}: evidence passages that are not in the note: "
                      "c-t-002", lines)
        self.assertEqual(lines[-1], "checks failed: 1")

    def test_altered_answers_and_score_fail_checks_1_and_2(self):
        self.patched()
        with redirect_stdout(io.StringIO()):
            results.main(["--write"], results_dir=self.results)
        p = self.results / "pipeline" / RUN_B / "score.md"
        p.write_text(p.read_text() + "\n", encoding="utf-8")
        self.record(RUN_C, "c-t-001", lambda r: r.update(status="needs_person"))
        code, lines = self.check()
        self.assertEqual(code, 1)
        self.assertIn(f"FAIL 2 pipeline/{RUN_B}: score.md differ", lines)
        self.assertIn(f"FAIL 1 pipeline/{RUN_C}: answers.jsonl differs", lines)
        self.assertIn(f"ok 2 pipeline/{RUN_C}", lines)

    def test_a_missing_plan_is_a_failed_check_not_a_crash(self):
        self.patched()
        with redirect_stdout(io.StringIO()):
            results.main(["--write"], results_dir=self.results)
        self.plan.unlink()
        code, lines = self.check()
        self.assertEqual(code, 1)
        self.assertEqual([l[:len("FAIL 4 pipeline/") + len(RUN_B)] for l in lines
                          if l.startswith("FAIL")],
                         [f"FAIL 4 pipeline/{RUN_B}", f"FAIL 4 pipeline/{RUN_C}"])


if __name__ == "__main__":
    unittest.main()

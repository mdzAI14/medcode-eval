"""Tests of medcode_eval.results_part_a_full and its place in
medcode_eval.results, for ICD-10-CM FY2027 (October 1, 2026 release).

InventedTests work on an invented repo (probe files, a plan, runs written
by the package's own writers) in a temporary directory. RealTests read the
tracked plan, probe files, prompt files and results/: they check the plan's
values against the files and make a simulated full run on the real probes
(answers written by this test, not by a model) in a copy of results/, to
show that the run would be checked and tabulated and that S0 to S18 and the
keys of results.json stay as they are.
"""

import hashlib
import io
import json
import shutil
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from medcode_eval import results, results_part_a_full as paf
from medcode_eval.part_a import score as part_a_score
from medcode_eval.part_a.generate import CODE_SET, REPO_ROOT
from medcode_eval.run import runner, usage

RUN_ID = "p152-a-full-opus-5-5"
PROMPTS = {"part_a_code_to_description.txt": "1" * 64,
           "part_a_description_to_code.txt": "2" * 64,
           "part_a_status.txt": "3" * 64}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def plan_text(probes_sha, prompts=PROMPTS, run_id=RUN_ID, extra=""):
    rows = "".join(
        f"| {t} | `medcode_eval/run/prompts/{f}` | `{prompts[f]}` |\n"
        for t, f in (("code_to_description", "part_a_code_to_description.txt"),
                     ("description_to_code", "part_a_description_to_code.txt"),
                     ("status", "part_a_status.txt")))
    return (f"# plan\n\n- Run id: `{run_id}`\n"
            f"- Probe file: `data/part_a/probes_full.jsonl`, sha256 `{probes_sha}`\n"
            "- Model: claude-opus-5-5, effort medium, at most 16000 output tokens a request, "
            "answer reader 2, backend remote.\n"
            "- Spending cap: 10.00 USD on the ledger `runs/spend/p152.jsonl`, at 4 USD.\n\n"
            "| Probe type | Prompt file | sha256 |\n|---|---|---|\n" + rows + extra)


def probe(pid, type_, answer, chapter, kind=None):
    p = {"id": pid, "type": type_, "answer": answer, "chapter": chapter,
         "code_set": CODE_SET}
    if kind:
        p["kind"] = kind
    return p


# Twelve invented probes over two chapters; the lite file holds six of them.
FULL = [probe("c2d-1", "code_to_description", "A", 1), probe("c2d-2", "code_to_description", "B", 1),
        probe("c2d-3", "code_to_description", "C", 2), probe("c2d-4", "code_to_description", "D", 2),
        probe("d2c-1", "description_to_code", "U90.1", 1), probe("d2c-2", "description_to_code", "U91", 1),
        probe("d2c-3", "description_to_code", "U92.0", 2), probe("d2c-4", "description_to_code", "U93", 2),
        probe("st-1", "status", "billable", 1), probe("st-2", "status", "header", 1),
        probe("st-3", "status", "not_a_code", 2, "substituted"),
        probe("st-4", "status", "not_a_code", 2, "extended")]
LITE_IDS = ["c2d-1", "c2d-3", "d2c-1", "d2c-3", "st-1", "st-3"]
# What each run "answered" (raw reply text); None means no row (missing).
FULL_RAW = {"c2d-1": "A", "c2d-2": "B", "c2d-3": "A", "c2d-4": "D",
            "d2c-1": "U90.1", "d2c-2": "U91", "d2c-3": "I am not sure.", "d2c-4": "U93",
            "st-1": "billable", "st-2": "billable", "st-3": "not_a_code", "st-4": None}
LITE_RAW = {"c2d-1": "A", "c2d-3": "C", "d2c-1": "U90.1", "d2c-3": "I cannot say.",
            "st-1": "header", "st-3": "not_a_code"}


def write_run(run_dir, probes_rel, probes_path, raw, model="claude-opus-5-5", reader=2,
              prompts=PROMPTS, settings=None, spend=None, suffix=""):
    """A run folder as the runner and the storing step leave it."""
    run_dir = Path(run_dir)
    run_dir.mkdir(parents=True)
    meta = {"backend": "remote", "code_set": CODE_SET, "model": model, "model_digest": None,
            "probes_file": probes_rel, "probes_sha256": sha(probes_path),
            "prompts_sha256": dict(prompts), "prompt_suffix": suffix, "server_version": None,
            "settings": settings or {"effort": "medium", "max_tokens": 16000},
            "spend": spend or {"ledger": "runs/spend/p152.jsonl", "max_usd": 10.0,
                               "price_in_usd_per_mtok": 4.0, "price_out_usd_per_mtok": 20.0},
            "started": "2026-12-17T10:00:00-0600"}
    (run_dir / "run.json").write_text(json.dumps(meta, sort_keys=True, indent=2) + "\n",
                                      encoding="utf-8")
    with open(run_dir / "raw.jsonl", "w", encoding="utf-8") as fh:
        for pid, text in raw.items():
            if text is None:
                continue
            fh.write(json.dumps({"id": pid, "raw": text, "error": None, "seconds": 1.0,
                                 "request_chars": 300, "stop_reason": "end_turn",
                                 "usage": {"input_tokens": 100, "output_tokens": 50,
                                           "cache_creation_input_tokens": 0,
                                           "cache_read_input_tokens": 0}},
                                sort_keys=True) + "\n")
    probes_list = part_a_score.load_jsonl(probes_path)
    runner.write_responses(run_dir, reader, probes_list)
    part_a_score.main(["--probes", str(probes_path), "--responses",
                       str(run_dir / "responses.jsonl"), "--out-json",
                       str(run_dir / "score.json"), "--out-md", str(run_dir / "score.md")])
    (run_dir / "usage.json").write_text(json.dumps(usage.summarize(run_dir), sort_keys=True,
                                                   indent=2) + "\n", encoding="utf-8")
    return run_dir


class InventedTests(unittest.TestCase):

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        (self.root / "data" / "part_a").mkdir(parents=True)
        self.full_path = self.root / "data" / "part_a" / "probes_full.jsonl"
        self.lite_path = self.root / "data" / "part_a" / "probes_lite.jsonl"
        self.full_path.write_text("".join(json.dumps(p) + "\n" for p in FULL), encoding="utf-8")
        self.lite_path.write_text("".join(json.dumps(p) + "\n" for p in FULL
                                          if p["id"] in LITE_IDS), encoding="utf-8")
        self.plan = self.root / "plan.md"
        self.plan.write_text(plan_text(sha(self.full_path)), encoding="ascii")
        self.res = self.root / "results"
        with redirect_stdout(io.StringIO()):
            write_run(self.res / "part_a_full" / RUN_ID, paf.PROBES_FILE, self.full_path,
                      FULL_RAW)
            write_run(self.res / "part_a" / "lite-run", paf.LITE_FILE, self.lite_path, LITE_RAW)
        self.run = paf.load_runs(self.res)[0]
        self.lite = {"id": "lite-run", "dir": self.res / "part_a" / "lite-run",
                     "kind": "a_lite", "model": "claude-opus-5-5",
                     "meta": json.loads((self.res / "part_a" / "lite-run" / "run.json")
                                        .read_text())}

    def tearDown(self):
        self._tmp.cleanup()

    def edit_meta(self, **changes):
        p = self.run["dir"] / "run.json"
        meta = json.loads(p.read_text())
        meta.update(changes)
        p.write_text(json.dumps(meta, sort_keys=True, indent=2) + "\n")
        self.run = paf.load_runs(self.res)[0]

    # -- runs -------------------------------------------------------------

    def test_no_folder_no_runs_and_no_figures(self):
        self.assertEqual(paf.load_runs(self.root / "nothing"), [])
        self.assertEqual(paf.figures([], []), {})
        self.assertEqual(paf.to_markdown({}), "")

    def test_load_runs_reads_the_run(self):
        runs = paf.load_runs(self.res)
        self.assertEqual([(r["id"], r["part"], r["kind"], r["model"]) for r in runs],
                         [(RUN_ID, "part_a_full", "a_full", "claude-opus-5-5")])

    def test_load_runs_refuses_another_probe_file(self):
        self.edit_meta()
        meta = json.loads((self.run["dir"] / "run.json").read_text())
        meta["probes_file"] = paf.LITE_FILE
        (self.run["dir"] / "run.json").write_text(json.dumps(meta))
        with self.assertRaisesRegex(ValueError, "probes_full.jsonl"):
            paf.load_runs(self.res)

    def test_a_file_in_the_folder_is_not_a_run(self):
        (self.res / "part_a_full" / "README.txt").write_text("x")
        self.assertEqual(len(paf.load_runs(self.res)), 1)

    # -- checks 1 and 2 ---------------------------------------------------

    def test_check_reading_passes_and_finds_a_change(self):
        with tempfile.TemporaryDirectory() as t:
            self.assertIsNone(paf.check_reading(self.run, t, self.root))
        p = self.run["dir"] / "responses.jsonl"
        p.write_text(p.read_text().replace('"U91"', '"U92"'))
        with tempfile.TemporaryDirectory() as t:
            self.assertEqual(paf.check_reading(self.run, t, self.root), "responses.jsonl differs")

    def test_check_reading_refuses_two_readers(self):
        p = self.run["dir"] / "responses.jsonl"
        lines = p.read_text().splitlines()
        lines[0] = lines[0].replace('"reader": 2', '"reader": 1')
        p.write_text("\n".join(lines) + "\n")
        with tempfile.TemporaryDirectory() as t:
            self.assertEqual(paf.check_reading(self.run, t, self.root),
                             "responses.jsonl records readers [1, 2]")

    def test_check_score_passes_and_finds_a_change(self):
        with tempfile.TemporaryDirectory() as t, redirect_stdout(io.StringIO()):
            self.assertIsNone(paf.check_score(self.run, t, self.root))
        p = self.run["dir"] / "score.md"
        p.write_text(p.read_text() + "x")
        with tempfile.TemporaryDirectory() as t, redirect_stdout(io.StringIO()):
            self.assertEqual(paf.check_score(self.run, t, self.root), "score.md differ")

    def test_checks_refuse_a_changed_probe_file(self):
        self.full_path.write_text(self.full_path.read_text() + "\n")
        with tempfile.TemporaryDirectory() as t:
            with self.assertRaisesRegex(ValueError, "probes_sha256"):
                paf.check_reading(self.run, t, self.root)

    # -- check 5 ----------------------------------------------------------

    def test_parse_plan(self):
        plan = paf.parse_plan(self.plan.read_text())
        self.assertEqual(plan, {"run_ids": [RUN_ID], "probes_file": paf.PROBES_FILE,
                                "probes_sha256": sha(self.full_path), "prompts_sha256": PROMPTS,
                                "model": "claude-opus-5-5", "effort": "medium",
                                "max_tokens": 16000, "reader": 2, "backend": "remote",
                                "max_usd": 10.0, "ledger": "runs/spend/p152.jsonl"})

    def test_parse_plan_needs_each_value_once(self):
        text = self.plan.read_text()
        twice = text.replace("- Model:", "- Model: claude-opus-5-5, effort medium, at most 16000 "
                             "output tokens a request, answer reader 2, backend remote.\n- Model:")
        with self.assertRaisesRegex(ValueError, "the model and its settings 2 times"):
            paf.parse_plan(twice)
        with self.assertRaisesRegex(ValueError, "the cap 0 times"):
            paf.parse_plan(text.replace("Spending cap", "Cap"))
        with self.assertRaisesRegex(ValueError, "one prompt file for each probe type"):
            paf.parse_plan(text.replace("| status |", "| other |"))

    def test_check_plan_passes(self):
        self.assertIsNone(paf.check_plan(self.run, self.plan))

    def test_check_plan_finds_each_difference(self):
        cases = [
            ({"model": "claude-sonnet-5-5"}, "the recorded model or settings are not the plan's"),
            ({"settings": {"effort": "high", "max_tokens": 16000}},
             "the recorded model or settings are not the plan's"),
            ({"settings": {"effort": "medium", "max_tokens": 8000}},
             "the recorded model or settings are not the plan's"),
            ({"backend": "ollama"}, "the recorded model or settings are not the plan's"),
            ({"probes_sha256": "0" * 64}, "the recorded probe file is not the plan's"),
            ({"prompts_sha256": dict(PROMPTS, **{"part_a_status.txt": "4" * 64})},
             "the recorded prompt hashes are not the plan's"),
            ({"spend": {"ledger": "runs/spend/p152.jsonl", "max_usd": 15.0}},
             "the recorded cap or ledger is not the plan's"),
            ({"spend": {"ledger": "runs/spend/other.jsonl", "max_usd": 10.0}},
             "the recorded cap or ledger is not the plan's"),
            ({"prompt_suffix": "/no_think"}, "the run had a prompt suffix"),
        ]
        original = (self.run["dir"] / "run.json").read_text()
        for change, message in cases:
            with self.subTest(change=change):
                (self.run["dir"] / "run.json").write_text(original)
                self.edit_meta(**change)
                self.assertEqual(paf.check_plan(self.run, self.plan), message)

    def test_check_plan_needs_the_run_id_and_the_reader(self):
        self.plan.write_text(plan_text(sha(self.full_path), run_id="p999-a-full-other"))
        self.assertEqual(paf.check_plan(self.run, self.plan), "the plan does not name this run id")
        self.plan.write_text(plan_text(sha(self.full_path)))
        p = self.run["dir"] / "responses.jsonl"
        p.write_text(p.read_text().replace('"reader": 2', '"reader": 1'))
        self.assertEqual(paf.check_plan(self.run, self.plan),
                         "the responses do not all record the plan's reader")

    # -- figures ----------------------------------------------------------

    def figures(self, runs=None):
        return paf.figures([self.run], [self.lite] if runs is None else runs, self.root,
                           {"1": "A00-B99", "2": "C00-D49"})

    def test_wilson(self):
        self.assertEqual(paf.wilson(0, 0), (None, None))
        self.assertEqual(paf.wilson(0, 10), (0.0, 0.2775))
        self.assertEqual(paf.wilson(10, 10), (0.7225, 1.0))
        self.assertEqual(paf.wilson(5, 10), (0.2366, 0.7634))

    def test_s19(self):
        r = self.figures()["S19_part_a_full_runs"][0]
        self.assertEqual((r["probes"], r["responses"], r["missing"], r["invalid"], r["replies"]),
                         (12, 11, 1, 1, 11))
        self.assertAlmostEqual(r["cost_usd"], 11 * (100 * 4 + 50 * 20) / 1e6)
        self.assertEqual((r["reader"], r["lite_run"], r["started"], r["equals_stored_usage_json"]),
                         (2, "lite-run", "2026-12-17", True))

    def test_s20(self):
        d = self.figures()["S20_part_a_full_types"][0]
        self.assertEqual(d["overall"]["correct"], 8)
        self.assertEqual({t: (a["correct"], a["n"]) for t, a in d["by_type"].items()},
                         {"code_to_description": (3, 4), "description_to_code": (3, 4),
                          "status": (2, 4)})
        self.assertEqual((d["overall"]["wilson_low"], d["overall"]["wilson_high"]),
                         paf.wilson(8, 12))
        self.assertEqual({t: (a["invalid"], a["missing"]) for t, a in d["by_type"].items()},
                         {"code_to_description": (0, 0), "description_to_code": (1, 0),
                          "status": (0, 1)})
        self.assertEqual((d["lite_overall"]["correct"], d["lite_overall"]["n"]), (4, 6))
        self.assertEqual(d["by_kind"], {"substituted": {"n": 1, "correct": 1},
                                        "extended": {"n": 1, "correct": 0}})
        self.assertEqual(d["status_table"]["header"]["billable"], 1)

    def test_lite_partner_needs_the_same_model_and_reader(self):
        other = dict(self.lite, model="qwen3:4b")
        self.assertIsNone(paf.lite_partner(self.run, [other]))
        self.assertEqual(paf.lite_partner(self.run, [other, self.lite])["id"], "lite-run")
        changes = dict(self.lite, kind="a_changes")
        self.assertIsNone(paf.lite_partner(self.run, [changes]))
        d = self.figures([])
        self.assertIsNone(d["S20_part_a_full_types"][0]["lite_overall"])
        self.assertEqual(d["S22_part_a_full_lite_again"][0], {"run": RUN_ID, "lite_run": None})
        self.assertIn("No reported lite run", paf.to_markdown(d))

    def test_s21(self):
        rows = self.figures()["S21_part_a_full_chapters"][0]["chapters"]
        self.assertEqual([(c["chapter"], c["range"], c["n"], c["correct"], c["small"])
                          for c in rows], [("1", "A00-B99", 6, 5, True), ("2", "C00-D49", 6, 3, True)])
        self.assertEqual(rows[1]["by_type"], {"code_to_description": {"n": 2, "correct": 1},
                                              "description_to_code": {"n": 2, "correct": 1},
                                              "status": {"n": 2, "correct": 1}})

    def test_s22(self):
        d = self.figures()["S22_part_a_full_lite_again"][0]
        # c2d-3: lite C (right), full A (wrong); st-1: lite header (wrong), full billable
        # (right); d2c-3: both invalid (same reading, neither right).
        self.assertEqual(d["all"], {"n": 6, "same_reading": 4, "correct_both": 3, "lite_only": 1,
                                    "full_only": 1, "neither": 1})
        self.assertEqual(d["by_type"]["description_to_code"],
                         {"n": 2, "same_reading": 2, "correct_both": 1, "lite_only": 0,
                          "full_only": 0, "neither": 1})
        self.assertEqual(d["differ"], ["c2d-3", "st-1"])

    def test_markdown(self):
        md = paf.to_markdown(self.figures())
        heads = [l for l in md.splitlines() if l.startswith("## ")]
        self.assertEqual(heads, ["## S19. Part A full: the run",
                                 "## S20. Part A full: accuracy by probe type",
                                 "## S21. Part A full: by chapter",
                                 "## S22. Part A full: the lite probes asked again"])
        md.encode("ascii")
        self.assertIn("| full, overall | 12 | 8 | 0.6667 | 0.3906 to 0.8619 | 1 | 1 |", md)
        self.assertIn("| 2 | C00-D49 | 1 of 2 | 1 of 2 | 1 of 2 | 3 of 6 | 0.5000 | small |", md)
        self.assertIn("| all | 6 | 4 | 3 | 1 | 1 | 1 |", md)
        self.assertIn("Probes right in one run and wrong in the other: c2d-3, st-1.", md)


class RealTests(unittest.TestCase):

    def test_the_tracked_plan_names_the_files_and_settings_of_the_lite_run(self):
        plan = paf.parse_plan(paf.PLAN.read_text(encoding="ascii"))
        lite = json.loads((REPO_ROOT / "results" / "part_a" / "p62-a-lite-opus-5-5-reader2"
                           / "run.json").read_text())
        self.assertEqual(plan["run_ids"], [RUN_ID])
        self.assertEqual(plan["probes_file"], paf.PROBES_FILE)
        self.assertEqual(plan["probes_sha256"], sha(REPO_ROOT / paf.PROBES_FILE))
        self.assertEqual(plan["prompts_sha256"],
                         {f: sha(runner.PROMPT_DIR / f) for f in runner.PROMPT_FILES.values()})
        self.assertEqual(plan["prompts_sha256"], lite["prompts_sha256"])
        self.assertEqual((plan["model"], plan["effort"], plan["max_tokens"], plan["backend"]),
                         (lite["model"], lite["settings"]["effort"], lite["settings"]["max_tokens"],
                          lite["backend"]))
        self.assertEqual((plan["reader"], plan["max_usd"], plan["ledger"]),
                         (2, 10.0, "runs/spend/p152.jsonl"))

    def test_the_stored_run_is_the_plans_run(self):
        runs = paf.load_runs(REPO_ROOT / "results")
        self.assertEqual([r["id"] for r in runs], [RUN_ID])
        self.assertIsNone(paf.check_plan(runs[0]))

    def test_a_simulated_run_is_checked_and_adds_only_s19_to_s22(self):
        """Answers written by this test on the real probes: every 13th wrong,
        every 97th not an answer, the last 3 never asked. The stored run is
        taken out of the copy first, so the simulated run stands in its
        place."""
        probes_path = REPO_ROOT / paf.PROBES_FILE
        probes = part_a_score.load_jsonl(probes_path)
        wrong = {"code_to_description": lambda a: "ABCD"[("ABCD".index(a) + 1) % 4],
                 "description_to_code": lambda a: "Z99.89" if a != "Z99.89" else "Z99.81",
                 "status": lambda a: "header" if a != "header" else "billable"}
        raw = {}
        for i, p in enumerate(probes):
            if i >= len(probes) - 3:
                raw[p["id"]] = None
            elif i % 97 == 5:
                raw[p["id"]] = "I cannot confirm this."
            elif i % 13 == 7:
                raw[p["id"]] = wrong[p["type"]](p["answer"])
            else:
                raw[p["id"]] = p["answer"]
        plan = paf.parse_plan(paf.PLAN.read_text(encoding="ascii"))
        with tempfile.TemporaryDirectory() as t:
            res = Path(t) / "results"
            shutil.copytree(REPO_ROOT / "results", res)
            shutil.rmtree(res / paf.PART, ignore_errors=True)
            with redirect_stdout(io.StringIO()):
                write_run(res / paf.PART / RUN_ID, paf.PROBES_FILE, probes_path, raw,
                          prompts=plan["prompts_sha256"])
            lines = []
            failed = results.check(res, log=lines.append)
            self.assertEqual(failed, 2)  # RESULTS.md and results.json not yet rebuilt
            self.assertEqual([l for l in lines if "part_a_full" in l],
                             [f"ok 1 part_a_full/{RUN_ID}", f"ok 2 part_a_full/{RUN_ID}",
                              f"ok 5 part_a_full/{RUN_ID}"])
            with redirect_stdout(io.StringIO()):
                results.write(res)
            lines = []
            self.assertEqual(results.check(res, log=lines.append), 0)
            self.assertEqual(len(lines), 44)
            old_md = (REPO_ROOT / "results" / "RESULTS.md").read_text(encoding="ascii")
            if "\n## S19. " in old_md:
                old_md = old_md[:old_md.index("\n## S19. ")]
            new_md = (res / "RESULTS.md").read_text(encoding="ascii")
            self.assertTrue(new_md.startswith(old_md))
            added = new_md[len(old_md):]
            self.assertEqual([l for l in added.splitlines() if l.startswith("## ")],
                             ["## S19. Part A full: the run",
                              "## S20. Part A full: accuracy by probe type",
                              "## S21. Part A full: by chapter",
                              "## S22. Part A full: the lite probes asked again"])
            old_js = {k: v for k, v in json.loads((REPO_ROOT / "results" / "results.json")
                                                  .read_text()).items()
                      if not k.startswith(("S19_", "S20_", "S21_", "S22_"))}
            new_js = json.loads((res / "results.json").read_text())
            self.assertEqual({k: new_js[k] for k in old_js}, old_js)
            self.assertEqual(sorted(set(new_js) - set(old_js)),
                             ["S19_part_a_full_runs", "S20_part_a_full_types",
                              "S21_part_a_full_chapters", "S22_part_a_full_lite_again"])
            s19 = new_js["S19_part_a_full_runs"][0]
            self.assertEqual((s19["probes"], s19["responses"], s19["missing"], s19["lite_run"]),
                             (1501, 1498, 3, "p62-a-lite-opus-5-5-reader2"))
            s21 = new_js["S21_part_a_full_chapters"][0]["chapters"]
            self.assertEqual(sum(c["n"] for c in s21), 1501)
            self.assertEqual([c["chapter"] for c in s21 if c["small"]], ["22"])
            self.assertEqual(s21[0]["range"], "A00-B99")
            s22 = new_js["S22_part_a_full_lite_again"][0]
            self.assertEqual(s22["all"]["n"], 151)


if __name__ == "__main__":
    unittest.main()

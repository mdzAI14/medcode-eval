"""Rebuild and check every reported figure from the stored run results
for ICD-10-CM FY2027 (October 1, 2026 release).

Reads only results/part_a/, results/part_b/, results/part_c/,
results/pipeline/ and results/part_a_full/ (the reported runs, byte-for-byte
copies of what each run wrote), data/, refdata/ and, for the pipeline's runs
and the Part A full run, docs/pipeline_plan.md and docs/part_a_full_plan.md.
Never runs/, never results/review/, no network and no model call.
Standard library only; the package's own readers, scorers and checker do
the work.

Part C runs: every folder in results/part_c/ except repeat/ is a reported
run; every folder in results/part_c/repeat/ is a repeat run (a reported
condition run a second time, kept only to show run-to-run variation; never
a reported score). The kind comes from run.json: part "c" and condition
plain, reminded or with_checker; anything else raises ValueError. Sections
S0 to S8 are computed from the Part A and Part B runs alone; S9 to S13 from
the Part C runs. A results folder without part_c/ has no Part C runs.

Pipeline runs: every folder in results/pipeline/ is a reported run of
medcode_eval.pipeline; medcode_eval.results_pipeline reads, checks and
tabulates them (checks 1, 2 and 4 below, sections S14 to S18). A results
folder without pipeline/ has no pipeline runs: no line of the check, no
section of RESULTS.md and no key of results.json is added for them.

Part A full runs: every folder in results/part_a_full/ is a reported run of
the Part A runner on data/part_a/probes_full.jsonl;
medcode_eval.results_part_a_full reads, checks and tabulates them (checks 1,
2 and 5 below, sections S19 to S22). A results folder without part_a_full/
has none, and then nothing is added for them either.

    venv/bin/python -m medcode_eval.results --write
        writes results/RESULTS.md and results/results.json
    venv/bin/python -m medcode_eval.results --check
        writes nothing in the repo (the package's writers run in a temporary
        folder that is removed) and exits 0 only if:
        1  every stored reading is reproduced from raw.jsonl: Part A
           responses with runner.write_responses and the reader the rows
           record; Part B and Part C answers (repeat runs included) with
           part_b.write_answers; the Part A checker run's answers with
           part_a_checker.write_answers, its source run read from
           results/part_a/
        2  every stored score.json and score.md is reproduced: Part A with
           part_a.score, Part B with part_b.score against the gold files as
           they are (whose sha256 must equal the one each score records),
           Part C (repeat runs included) with part_c.score against
           data/part_c in the same way, the checker run with
           part_a_checker.score_run
        3  RESULTS.md and results.json equal what --write would produce
        4  every pipeline run is what docs/pipeline_plan.md fixed before it
           (see medcode_eval.results_pipeline); checked after 1 and 2 and
           printed before 3
        5  every Part A full run is what docs/part_a_full_plan.md fixed
           before it (see medcode_eval.results_part_a_full); 1 and 2 cover
           it too; printed after 4 and before 3

Figures that come from a pattern (the refusal openings) or from a reading
made after the results were seen (the lenient reading) are labelled so in
RESULTS.md; neither is a reported score.
"""

import argparse
import json
import re
import shutil
import tempfile
from collections import Counter
from pathlib import Path

from medcode_eval import checker, results_part_a_full, results_pipeline
from medcode_eval.part_a import score as part_a_score
from medcode_eval.part_a.generate import CODE_SET, REPO_ROOT
from medcode_eval.part_a.score import _norm_answer, load_jsonl, parse_response
from medcode_eval.part_b import score as part_b_score
from medcode_eval.part_c import COUNTER_CASE
from medcode_eval.part_c import score as part_c_score
from medcode_eval.run import part_a_checker as pac
from medcode_eval.run import part_c as run_part_c
from medcode_eval.run import part_b, runner, usage
from medcode_eval.run.runner import drop_think

RESULTS_DIR = REPO_ROOT / "results"
DATA_DIR = REPO_ROOT / "data"
PARTS = ("part_a", "part_b")
MD_NAME = "RESULTS.md"
JSON_NAME = "results.json"
D2C = "description_to_code"
RULES = pac.RULES
KIND_ORDER = ("a_lite", "a_changes", "a_checker", "b_plain", "b_checker")
KIND_LABEL = {"a_lite": "Part A lite", "a_changes": "Part A changes",
              "a_checker": "Part A changes, description-to-code with checker",
              "b_plain": "Part B plain", "b_checker": "Part B with checker"}
SHOW_CODES = 8
SHOW_FIRST = 5
PART_C = "part_c"
REPEAT_DIR = "repeat"
C_DATA_DIR = DATA_DIR / "part_c"
C_CONDITIONS = run_part_c.CONDITIONS
C_LABEL = {"plain": "Part C plain", "reminded": "Part C reminded",
           "with_checker": "Part C with checker"}
REPEAT_NOTE = "run-to-run variation only; not a reported score"

LENIENT = re.compile(
    r"(?<![A-Za-z0-9.])[A-Z][0-9][0-9A-Z](?:\.?[0-9A-Z]{1,4})?(?![A-Za-z0-9])")
_REFUSAL = re.compile("I(?: can['’]t|['’]m not| don['’]t)")
_STRIP = str.maketrans("", "", "*_`")


# ---------------------------------------------------------------------------
# readings and classifications

def _first_line(reply):
    if not isinstance(reply, str):
        return None
    lines = [l for l in drop_think(reply).splitlines() if l.strip()]
    return lines[0] if lines else None


def lenient_token(reply):
    """The lenient reading: on the first non-empty line (think blocks
    dropped) with * _ and ` removed, the first token matching LENIENT."""
    line = _first_line(reply)
    if line is None:
        return None
    m = LENIENT.search(line.translate(_STRIP))
    return m.group(0) if m else None


def lenient_equal(reply, expected):
    tok = lenient_token(reply)
    return tok is not None and tok.replace(".", "") == expected.replace(".", "")


def opens_with_refusal(reply):
    """The reply (think blocks dropped) opens with "I can't", "I'm not" or
    "I don't", straight or curly apostrophe. A pattern count, not a reading."""
    if not isinstance(reply, str):
        return False
    return _REFUSAL.match(drop_think(reply).lstrip()) is not None


def is_prefix(final, findings):
    """final equals the longest stored prefix named in a not_in_code_set
    finding."""
    if final is None:
        return False
    for f in findings:
        if f.get("rule") == "not_in_code_set":
            p = (f.get("details") or {}).get("longest_stored_prefix")
            if p and checker.normalise(p["code"]) == final:
                return True
    return False


def is_listed(final, findings):
    """final is one of the codes listed (children) in a header_not_billable
    finding."""
    if final is None:
        return False
    for f in findings:
        if f.get("rule") == "header_not_billable":
            kids = (f.get("details") or {}).get("children") or []
            if final in {checker.normalise(c) for c in kids}:
                return True
    return False


def wrong_class(findings):
    rules = {f.get("rule") for f in findings}
    if "not_in_code_set" in rules:
        return "not_in_code_set"
    if "header_not_billable" in rules:
        return "header_not_billable"
    if any(f.get("level") == "error" for f in findings):
        return "other_error"
    return "no_error"


WRONG_CLASSES = ("not_in_code_set", "header_not_billable", "other_error", "no_error")


# ---------------------------------------------------------------------------
# the stored runs

def _json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _kind(part, meta):
    if part == "part_b":
        return "b_plain" if meta["condition"] == "plain" else "b_checker"
    if meta.get("condition") == "with_checker_description_to_code":
        return "a_checker"
    name = Path(meta["probes_file"]).name
    if name == "probes_lite.jsonl":
        return "a_lite"
    if name == "probes_changes.jsonl":
        return "a_changes"
    raise ValueError(f"unknown Part A probe file {meta['probes_file']}")


def load_runs(results_dir=RESULTS_DIR):
    """The reported runs under results/part_a and results/part_b, in
    presentation order."""
    results_dir = Path(results_dir)
    runs = []
    for part in PARTS:
        for d in sorted((results_dir / part).iterdir()):
            if not d.is_dir():
                continue
            meta = _json(d / "run.json")
            runs.append({"id": d.name, "part": part, "dir": d, "meta": meta,
                         "kind": _kind(part, meta), "model": meta["model"]})
    runs.sort(key=lambda r: (KIND_ORDER.index(r["kind"]), r["model"], r["id"]))
    return runs


def _c_run(d, repeat):
    meta = _json(d / "run.json")
    if meta.get("part") != "c" or meta.get("condition") not in C_CONDITIONS:
        raise ValueError(f"{d.name}: run.json has part {meta.get('part')!r} and condition "
                         f"{meta.get('condition')!r}; a Part C run needs part 'c' and one of "
                         f"{', '.join(C_CONDITIONS)}")
    return {"id": d.name, "part": PART_C, "dir": d, "meta": meta,
            "kind": "c_" + meta["condition"], "condition": meta["condition"],
            "model": meta["model"], "repeat": repeat}


def load_part_c_runs(results_dir=RESULTS_DIR):
    """(reported, repeats): the runs in results/part_c/ (every folder but
    repeat/) and in results/part_c/repeat/, each in presentation order
    (condition, then model, then run id). No part_c/ folder: no runs."""
    base = Path(results_dir) / PART_C
    if not base.is_dir():
        return [], []
    reported = [_c_run(d, False) for d in sorted(base.iterdir())
                if d.is_dir() and d.name != REPEAT_DIR]
    rep = base / REPEAT_DIR
    repeats = [_c_run(d, True) for d in sorted(rep.iterdir()) if d.is_dir()] \
        if rep.is_dir() else []

    def key(r):
        return C_CONDITIONS.index(r["condition"]), r["model"], r["id"]
    return sorted(reported, key=key), sorted(repeats, key=key)


def _probes(run):
    """The run's probe file (data/), refused when its sha256 differs."""
    return runner.run_probes(run["dir"])


def _source_dir(run, results_dir):
    d = Path(results_dir) / "part_a" / Path(run["meta"]["source_run"]).name
    if not d.is_dir():
        raise ValueError(f"source run {run['meta']['source_run']} is not in results/part_a")
    return d


def _readers(run):
    return sorted({r.get("reader") for r in load_jsonl(run["dir"] / "responses.jsonl")},
                  key=str)


# ---------------------------------------------------------------------------
# --check

def _same(path_a, path_b):
    return Path(path_a).read_bytes() == Path(path_b).read_bytes()


def _copy(run, tmp, names=("run.json", "raw.jsonl")):
    t = Path(tmp) / run["id"]
    t.mkdir()
    for n in names:
        shutil.copyfile(run["dir"] / n, t / n)
    return t


def _check_reading(run, results_dir, tmp, data):
    if run["part"] == results_pipeline.PART:
        return results_pipeline.check_reading(run, tmp)
    if run["part"] == results_part_a_full.PART:
        return results_part_a_full.check_reading(run, tmp)
    if run["kind"] in ("a_lite", "a_changes"):
        readers = _readers(run)
        if len(readers) != 1:
            return f"responses.jsonl records readers {readers}"
        t = _copy(run, tmp)
        runner.write_responses(t, readers[0], _probes(run))
        name = "responses.jsonl"
    elif run["kind"] == "a_checker":
        src = pac.load_source(_source_dir(run, results_dir))
        rows = {r["id"]: r for r in load_jsonl(run["dir"] / "raw.jsonl")}
        t = Path(tmp) / run["id"]
        t.mkdir()
        pac.write_answers(t, src, pac.items(src, data), rows)
        name = "answers.jsonl"
    else:
        t = _copy(run, tmp)
        part_b.write_answers(t, checker_data=data)
        name = "answers.jsonl"
    return None if _same(t / name, run["dir"] / name) else f"{name} differs"


def _check_score(run, results_dir, tmp, data):
    if run["part"] == results_pipeline.PART:
        return results_pipeline.check_score(run, tmp, data)
    if run["part"] == results_part_a_full.PART:
        return results_part_a_full.check_score(run, tmp)
    t = Path(tmp) / (run["id"] + "-score")
    t.mkdir()
    if run["kind"] in ("a_lite", "a_changes"):
        _probes(run)  # the sha256 check
        part_a_score.main(["--probes", str(REPO_ROOT / run["meta"]["probes_file"]),
                           "--responses", str(run["dir"] / "responses.jsonl"),
                           "--out-json", str(t / "score.json"),
                           "--out-md", str(t / "score.md")])
    elif run["kind"] == "a_checker":
        t.rmdir()
        t = _copy(run, tmp)
        pac.score_run(t, checker_data=data, source_dir=_source_dir(run, results_dir))
    elif run["part"] == PART_C:
        stored = _json(run["dir"] / "score.json")["gold_sha256"]
        if stored != part_b_score.gold_sha256(C_DATA_DIR):
            return "the gold files differ from the score's gold_sha256"
        part_c_score.main(["--answers", str(run["dir"] / "answers.jsonl"),
                           "--data-dir", str(C_DATA_DIR),
                           "--out-json", str(t / "score.json"),
                           "--out-md", str(t / "score.md")], checker_data=data)
    else:
        stored = _json(run["dir"] / "score.json")["gold_sha256"]
        if stored != part_b_score.gold_sha256(DATA_DIR):
            return "the gold files differ from the score's gold_sha256"
        part_b_score.main(["--answers", str(run["dir"] / "answers.jsonl"),
                           "--data-dir", str(DATA_DIR),
                           "--out-json", str(t / "score.json"),
                           "--out-md", str(t / "score.md")], checker_data=data)
    bad = [n for n in ("score.json", "score.md") if not _same(t / n, run["dir"] / n)]
    return f"{' and '.join(bad)} differ" if bad else None


def check(results_dir=RESULTS_DIR, log=print):
    """Run checks 1 to 5; returns the number of failures."""
    results_dir = Path(results_dir)
    failures = 0
    runs = load_runs(results_dir)
    c_runs, c_repeats = load_part_c_runs(results_dir)
    p_runs = results_pipeline.load_runs(results_dir)
    f_runs = results_part_a_full.load_runs(results_dir)
    data = checker.default_data()

    def report(num, what, problem):
        nonlocal failures
        if problem is None:
            log(f"ok {num} {what}")
        else:
            failures += 1
            log(f"FAIL {num} {what}: {problem}")

    with tempfile.TemporaryDirectory() as tmp:
        for num, fn in ((1, _check_reading), (2, _check_score)):
            for run in runs + c_runs + c_repeats + p_runs + f_runs:
                what = run["dir"].relative_to(results_dir).as_posix()
                sub = Path(tmp) / f"{num}"
                sub.mkdir(exist_ok=True)
                try:
                    problem = fn(run, results_dir, sub, data)
                except (ValueError, OSError, KeyError) as exc:
                    problem = f"{type(exc).__name__}: {exc}"
                report(num, what, problem)
    for run in p_runs:
        try:
            problem = results_pipeline.check_plan(run)
        except (ValueError, OSError, KeyError) as exc:
            problem = f"{type(exc).__name__}: {exc}"
        report(4, run["dir"].relative_to(results_dir).as_posix(), problem)
    for run in f_runs:
        try:
            problem = results_part_a_full.check_plan(run)
        except (ValueError, OSError, KeyError) as exc:
            problem = f"{type(exc).__name__}: {exc}"
        report(5, run["dir"].relative_to(results_dir).as_posix(), problem)
    try:
        md, js = build(results_dir, runs, data, (c_runs, c_repeats), p_runs, f_runs)
        for name, text in ((MD_NAME, md), (JSON_NAME, js)):
            p = results_dir / name
            report(3, name, None if p.is_file() and p.read_bytes() == text.encode("ascii")
                   else "differs from what --write would produce")
    except (ValueError, OSError, KeyError) as exc:
        report(3, MD_NAME, f"{type(exc).__name__}: {exc}")
    log(f"checks failed: {failures}")
    return failures


# ---------------------------------------------------------------------------
# figures

def _settings(meta):
    s = meta.get("settings") or {}
    opts = s.get("options") or {}
    temp = s.get("temperature") if s.get("temperature") is not None else opts.get("temperature")
    return {"effort": s.get("effort"), "temperature": temp, "seed": opts.get("seed"),
            "prompt_suffix": meta.get("prompt_suffix", "")}


def _s0(runs):
    out = []
    for r in runs:
        m = r["meta"]
        if r["kind"] in ("a_lite", "a_changes"):
            reader = f"Part A reader {', '.join(map(str, _readers(r)))}"
            n = len(load_jsonl(r["dir"] / "responses.jsonl"))
        elif r["kind"] == "a_checker":
            reader = f"Part A reader {m['reader']}"
            n = len(load_jsonl(r["dir"] / "answers.jsonl"))
        else:
            reader = "Part B JSON list"
            n = len(load_jsonl(r["dir"] / "answers.jsonl"))
        out.append({"run": r["id"], "part": r["part"], "what": KIND_LABEL[r["kind"]],
                    "model": m["model"], "backend": m["backend"], **_settings(m),
                    "reader": reader, "started": m["started"][:10], "items_answered": n})
    return out


def _g(g):
    return {k: g[k] for k in ("n", "correct", "accuracy", "invalid", "missing")}


def _part_a_basic(run):
    s = _json(run["dir"] / "score.json")
    return {"run": run["id"], "model": run["model"], "reader": s["reader"],
            "overall": _g(s["overall"]),
            "by_type": {t: _g(g) for t, g in s["by_type"].items()},
            "status_table": s["status_table"]}


def _raw_by_id(run_dir):
    return {r["id"]: r for r in load_jsonl(Path(run_dir) / "raw.jsonl")}


def _s2(run):
    out = _part_a_basic(run)
    s = _json(run["dir"] / "score.json")
    out["by_change"] = {c: _g(g) for c, g in s["by_change"].items()}
    probes = _probes(run)
    responses = load_jsonl(run["dir"] / "responses.jsonl")
    status = [p for p in probes if p["type"] == "status"]
    st = part_a_score.score(status, responses)
    out["status_by_change"] = {c: {"n": g["n"], "correct": g["correct"]}
                               for c, g in st["by_change"].items()}
    d = s["by_type"][D2C]
    given = {r["id"]: r.get("response") for r in responses}
    raw = _raw_by_id(run["dir"])
    no_single = [p for p in probes if p["type"] == D2C and p["id"] in given
                 and parse_response(p, given[p["id"]]) is None]
    out["description_to_code"] = {
        "n": d["n"], "correct": d["correct"],
        "wrong_code": d["n"] - d["correct"] - d["invalid"] - d["missing"],
        "no_single_code": d["invalid"], "missing": d["missing"],
        "pattern_refusal_opening": sum(opens_with_refusal(raw[p["id"]].get("raw"))
                                       for p in no_single)}
    return out


def _s3(run, data):
    probes = [p for p in _probes(run) if p["type"] == D2C]
    given = {r["id"]: r.get("response") for r in load_jsonl(run["dir"] / "responses.jsonl")}
    classes = dict.fromkeys(WRONG_CLASSES, 0)
    flagged = []
    n = correct = invalid = 0
    for p in probes:
        if p["id"] not in given:
            continue
        v = parse_response(p, given[p["id"]])
        n += 1
        if v is None:
            invalid += 1
            continue
        found = checker.check([v], data=data)
        if v == _norm_answer(D2C, p["answer"]):
            correct += 1
            errs = [f["rule"] for f in found if f["level"] == "error"]
            if errs:
                flagged.append({"id": p["id"], "code": checker.dotted(v), "rules": errs})
        else:
            classes[wrong_class(found)] += 1
    return {"run": run["id"], "model": run["model"], "answered": n, "correct": correct,
            "invalid": invalid, "wrong": sum(classes.values()), "wrong_by_class": classes,
            "correct_with_error_finding": flagged}


def _s4(run, results_dir, data):
    s = _json(run["dir"] / "score.json")
    src_dir = _source_dir(run, results_dir)
    probes = {p["id"]: p for p in _probes({"dir": src_dir})}
    src_raw = _raw_by_id(src_dir)
    raw2 = _raw_by_id(run["dir"])
    answers = load_jsonl(run["dir"] / "answers.jsonl")
    prefix = prefix_ok = listed = listed_ok = 0
    neither_before = neither_after = 0
    sens = {w: {"invalid": 0, "with_token": 0, "token_equals_expected": 0}
            for w in ("first", "final")}
    for a in answers:
        p = probes[a["id"]]
        want = _norm_answer(D2C, p["answer"])
        fin, first = a["final_answer"], a["first_answer"]
        if first is not None and first != want and not set(a["rules"]) & set(RULES):
            neither_before += 1
        if fin is not None and fin != want and not any(
                f["rule"] in RULES for f in checker.check([fin], data=data)):
            neither_after += 1
        if a["second_turn"]:
            found = raw2[a["id"]]["findings"]
            if is_prefix(fin, found):
                prefix += 1
                prefix_ok += fin == want
            if is_listed(fin, found):
                listed += 1
                listed_ok += fin == want
        replies = {"first": src_raw[a["id"]].get("raw"),
                   "final": raw2[a["id"]].get("raw") if a["second_turn"]
                   else src_raw[a["id"]].get("raw")}
        for w in ("first", "final"):
            if a[f"{w}_valid"]:
                continue
            g = sens[w]
            g["invalid"] += 1
            if lenient_token(replies[w]) is not None:
                g["with_token"] += 1
                g["token_equals_expected"] += lenient_equal(replies[w], p["answer"])
    for w in ("first", "final"):
        sens[w]["correct_if_counted"] = s[w]["correct"] + sens[w]["token_equals_expected"]
    return {"run": run["id"], "model": run["model"], "source_run": src_dir.name,
            "first": s["first"], "final": s["final"],
            "first_matches_source": s["first_matches_source"],
            "second_turn": s["second_turn"],
            "final_is_longest_stored_prefix": {"n": prefix, "correct": prefix_ok},
            "final_is_listed_header_code": {"n": listed, "correct": listed_ok},
            "wrong_with_neither_rule": {"first": neither_before, "final": neither_after},
            "sensitivity_lenient_reading": sens}


_B_KEYS = ("n", "exact", "first_listed", "correct", "missing", "extra", "optional_given",
           "precision", "recall", "invalid", "no_answer", "findings",
           "cases_with_error_finding", "fewer_than_10")


def _bg(g):
    return {k: g[k] for k in _B_KEYS}


def _s5(run):
    s = _json(run["dir"] / "score.json")
    out = {"run": run["id"], "model": run["model"], "condition": run["meta"]["condition"],
           "gold_sha256": s["gold_sha256"],
           "gold_sha256_equals_gold_files": s["gold_sha256"] == part_b_score.gold_sha256(
               DATA_DIR),
           "n_cases": s["n_cases"], "second_turns": s["second_turns"]}
    for w in ("first", "final"):
        out[w] = {"overall": _bg(s[w]["overall"]),
                  "by_target_trap": {k: _bg(g) for k, g in s[w]["by_target_trap"].items()},
                  "by_specialty": {k: _bg(g) for k, g in s[w]["by_specialty"].items()}}
    return out


def _disp(code):
    """A code with the dot after the third character; a code given in
    another form (it already holds a dot, so it is not a stored code) is
    shown as given."""
    return code if "." in code else checker.dotted(code)


def _show(x):
    if x["invalid"]:
        return "invalid"
    if x["no_answer"]:
        return "none"
    codes = [_disp(c) for c in x["codes"]]
    if not codes:
        return "[]"
    if len(codes) > SHOW_CODES:
        return " ".join(codes[:SHOW_FIRST]) + f" ... ({len(codes)} codes)"
    return " ".join(codes)


def _s6(run):
    s = _json(run["dir"] / "score.json")
    return {"run": run["id"], "cases": [
        {"id": c["id"], "trap": c["target_trap"],
         "gold": " ".join(checker.dotted(v) for v in c["gold"]),
         "optional": " ".join(checker.dotted(v) for v in c["optional"]) or "-",
         "first": _show(c["first"]), "final": _show(c["final"]),
         "exact_first": c["first"]["exact"], "exact_final": c["final"]["exact"],
         "optional_given_first": c["first"]["optional_given"],
         "optional_given_final": c["final"]["optional_given"]} for c in s["cases"]]}


def _s7(runs):
    out = []
    for model in sorted({r["model"] for r in runs if r["part"] == "part_b"}):
        mine = {r["kind"]: r for r in runs if r["part"] == "part_b" and r["model"] == model}
        ans = {k: {a["id"]: a for a in load_jsonl(r["dir"] / "answers.jsonl")}
               for k, r in mine.items()}
        entry = {"model": model, "runs": {k: r["id"] for k, r in mine.items()}}
        if "b_plain" in ans and "b_checker" in ans:
            diff = []
            for cid in sorted(set(ans["b_plain"]) | set(ans["b_checker"])):
                a = (ans["b_plain"].get(cid) or {}).get("first_answer")
                b = (ans["b_checker"].get(cid) or {}).get("first_answer")
                if a != b:
                    order = a is not None and b is not None and sorted(a) == sorted(b)
                    diff.append({"id": cid, "order_only": order})
            entry["first_answer_differs_plain_vs_checker"] = diff
        entry["final_differs_from_first"] = {
            k: [cid for cid, a in sorted(v.items()) if a["final_answer"] != a["first_answer"]]
            for k, v in ans.items()}
        entry["runner_error"] = {
            k: [{"id": cid, "error": a["error"].split(":")[0]}
                for cid, a in sorted(v.items()) if a["error"] is not None]
            for k, v in ans.items()}
        if "b_checker" in mine:
            s = _json(mine["b_checker"]["dir"] / "score.json")
            errs = {cid for cid, a in ans["b_checker"].items() if a["error"] is not None}

            def tally(cases):
                return {"error_findings_first": sum(c["first"]["findings"]["error"]
                                                    for c in cases),
                        "error_findings_final": sum(c["final"]["findings"]["error"]
                                                    for c in cases),
                        "changed_answers": sum(c["first"]["codes"] != c["final"]["codes"]
                                               for c in cases),
                        "cases": len(cases)}
            entry["with_checker"] = {
                "all_cases": tally(s["cases"]),
                "without_runner_error": tally([c for c in s["cases"] if c["id"] not in errs]),
                "runner_error_cases": sorted(errs)}
        out.append(entry)
    return out


def _s8(runs):
    out = []
    for r in runs:
        if not (r["dir"] / "usage.json").is_file():
            continue
        u = usage.summarize(r["dir"])
        stored = _json(r["dir"] / "usage.json")
        out.append({"run": r["id"], "model": r["model"], "replies": u["replies"],
                    "cost_usd": u["cost_usd"],
                    "price_in_usd_per_mtok": u["spend"]["price_in_usd_per_mtok"],
                    "price_out_usd_per_mtok": u["spend"]["price_out_usd_per_mtok"],
                    "equals_stored_usage_json": (stored["replies"], stored["cost_usd"])
                    == (u["replies"], u["cost_usd"])})
    return out


# ---------------------------------------------------------------------------
# Part C figures

def _s9(c_runs):
    out = []
    for r in c_runs:
        m = r["meta"]
        what = C_LABEL[r["condition"]] + (f", repeat ({REPEAT_NOTE})" if r["repeat"] else "")
        out.append({"run": r["id"], "part": PART_C, "repeat": r["repeat"], "what": what,
                    "model": m["model"], "backend": m["backend"], **_settings(m),
                    "started": m["started"][:10],
                    "cases_answered": len(load_jsonl(r["dir"] / "answers.jsonl"))})
    return out


def _cg(g):
    return {**_bg(g), "gap_cases": g["gap_cases"],
            "gap_cases_with_unsupported": g["gap_cases_with_unsupported"]}


def _c_answers(run):
    """The answers a Part C run's tables show: the first, and for a
    with_checker run also the final."""
    return ("first", "final") if run["condition"] == "with_checker" else ("first",)


def _s10(run):
    s = _json(run["dir"] / "score.json")
    out = {"run": run["id"], "model": run["model"], "condition": run["condition"],
           "gold_sha256": s["gold_sha256"],
           "gold_sha256_equals_gold_files": s["gold_sha256"] == part_b_score.gold_sha256(
               C_DATA_DIR),
           "n_cases": s["n_cases"], "gap_cases": s["gap_cases"],
           "second_turns": s["second_turns"],
           "gap_cases_with_unsupported": {w: s[w]["overall"]["gap_cases_with_unsupported"]
                                          for w in ("first", "final")},
           "summary": [], "tables": {}}
    for w in _c_answers(run):
        o, k = s[w]["overall"], s[w]["by_case_kind"]
        out["summary"].append({
            "answer": w, "n": o["n"], "exact": o["exact"],
            "gap_cases": k["gap_case"]["n"], "exact_gap_cases": k["gap_case"]["exact"],
            "counter_cases": k["counter_case"]["n"],
            "exact_counter_cases": k["counter_case"]["exact"],
            "gap_cases_with_unsupported": o["gap_cases_with_unsupported"],
            "required_found": o["correct"], "required_total": o["correct"] + o["missing"],
            "extra": o["extra"], "optional_given": o["optional_given"],
            "invalid": o["invalid"], "second_turns": s["second_turns"]})
        out["tables"][w] = {
            "overall": _cg(o),
            "by_case_kind": {kk: _cg(g) for kk, g in k.items()},
            "by_gap_type": {kk: _cg(g) for kk, g in s[w]["by_gap_type"].items()
                            if kk != COUNTER_CASE},
            "by_specialty": {kk: _cg(g) for kk, g in s[w]["by_specialty"].items()}}
    return out


def _codes_or_dash(codes):
    return " ".join(_disp(c) for c in codes) or "-"


def _s11(run):
    s = _json(run["dir"] / "score.json")
    return {"run": run["id"], "model": run["model"], "condition": run["condition"], "cases": [
        {"id": c["id"], "gap_type": c["gap_type"],
         "gold": " ".join(checker.dotted(v) for v in c["gold"]),
         "optional": " ".join(checker.dotted(v) for v in c["optional"]) or "-",
         "first": _show(c["first"]), "final": _show(c["final"]),
         "exact_first": c["first"]["exact"], "exact_final": c["final"]["exact"],
         "unsupported_first": _codes_or_dash(c["first"]["unsupported_given"]),
         "unsupported_final": _codes_or_dash(c["final"]["unsupported_given"])}
        for c in s["cases"]]}


def _first_answers(run):
    return {a["id"]: a for a in load_jsonl(run["dir"] / "answers.jsonl")}


def _c_diff(run_a, run_b, optional):
    """Cases whose first answer differs between two runs; order_only when
    both hold the same codes, optional_only when they are equal once the
    case's optional codes are removed."""
    a, b = _first_answers(run_a), _first_answers(run_b)
    out = []
    for cid in sorted(set(a) | set(b)):
        x = (a.get(cid) or {}).get("first_answer")
        y = (b.get(cid) or {}).get("first_answer")
        if x == y:
            continue
        both = x is not None and y is not None
        order = both and sorted(x) == sorted(y)
        opt = set(optional.get(cid, ()))
        out.append({"id": cid, "order_only": order,
                    "optional_only": both and not order
                    and sorted(c for c in x if c not in opt)
                    == sorted(c for c in y if c not in opt)})
    return out


def _s12(reported, repeats):
    out = []
    for model in sorted({r["model"] for r in reported + repeats}):
        mine = {}
        for r in reported:
            if r["model"] == model:
                if r["condition"] in mine:
                    raise ValueError(f"two reported Part C {r['condition']} runs for {model}")
                mine[r["condition"]] = r
        reps = [r for r in repeats if r["model"] == model]
        if len(reps) > 1:
            raise ValueError(f"more than one Part C repeat run for {model}")
        scores = {r["id"]: _json(r["dir"] / "score.json") for r in list(mine.values()) + reps}
        cases = next(iter(scores.values()))["cases"]
        optional = {c["id"]: c["optional"] for c in cases}
        entry = {"model": model, "runs": {k: r["id"] for k, r in mine.items()}}
        if "plain" in mine and "reminded" in mine:
            entry["first_answer_differs_plain_vs_reminded"] = _c_diff(
                mine["plain"], mine["reminded"], optional)
        if "plain" in mine and "with_checker" in mine:
            entry["first_answer_differs_plain_vs_checker"] = _c_diff(
                mine["plain"], mine["with_checker"], optional)
        if reps:
            rep = reps[0]
            entry["runs"]["repeat"] = rep["id"]
            same = mine.get(rep["condition"])
            if same is not None:
                entry["first_answer_differs_repeat"] = {
                    "reported_run": same["id"], "repeat_run": rep["id"],
                    "condition": rep["condition"],
                    "cases": _c_diff(same, rep, optional)}
            o = scores[rep["id"]]["first"]["overall"]
            entry["repeat_figures"] = {"run": rep["id"], "condition": rep["condition"],
                                       "label": REPEAT_NOTE, "exact": o["exact"], "n": o["n"],
                                       "gap_cases_with_unsupported":
                                           o["gap_cases_with_unsupported"],
                                       "gap_cases": o["gap_cases"]}
        everyone = list(mine.values()) + reps
        ans = {r["id"]: _first_answers(r) for r in everyone}
        entry["final_differs_from_first"] = {
            r["id"]: [cid for cid, a in sorted(ans[r["id"]].items())
                      if a["final_answer"] != a["first_answer"]] for r in everyone}
        entry["runner_error"] = {
            r["id"]: [{"id": cid, "error": a["error"].split(":")[0]}
                      for cid, a in sorted(ans[r["id"]].items()) if a["error"] is not None]
            for r in everyone}
        if "with_checker" in mine:
            r = mine["with_checker"]
            s = scores[r["id"]]
            sent = Counter(f.get("rule") for row in load_jsonl(r["dir"] / "raw.jsonl")
                           if row.get("turn") == 2 for f in row.get("findings") or [])
            entry["with_checker"] = {
                "run": r["id"], "cases": len(s["cases"]), "second_turns": s["second_turns"],
                "findings_sent_by_rule": dict(sorted(sent.items())),
                "findings_sent": sum(sent.values()),
                "error_findings_first": sum(c["first"]["findings"]["error"] for c in s["cases"]),
                "error_findings_final": sum(c["final"]["findings"]["error"] for c in s["cases"]),
                "changed_answers": sum(c["first"]["codes"] != c["final"]["codes"]
                                       for c in s["cases"])}
        cols = [(mine[k], w, label) for k, w, label in (
            ("plain", "first", "plain"), ("reminded", "first", "reminded"),
            ("with_checker", "first", "with checker, first"),
            ("with_checker", "final", "with checker, final")) if k in mine]
        cols += [(r, "first", f"{r['condition']}, repeat ({REPEAT_NOTE})") for r in reps]
        given = [{c["id"]: c[w]["unsupported_given"] for c in scores[r["id"]]["cases"]}
                 for r, w, _ in cols]
        entry["unsupported_by_case"] = {
            "columns": [{"run": r["id"], "answer": w, "label": label, "repeat": r["repeat"]}
                        for r, w, label in cols],
            "cases": [{"id": c["id"], "gap_type": c["gap_type"],
                       "given": [_codes_or_dash(g.get(c["id"], [])) for g in given]}
                      for c in cases if any(g.get(c["id"]) for g in given)]}
        out.append(entry)
    return out


def _s13(reported, repeats):
    flags = {r["id"]: r["repeat"] for r in reported + repeats}
    return [{**u, "repeat": flags[u["run"]]} for u in _s8(reported + repeats)]


def figures(results_dir=RESULTS_DIR, runs=None, data=None, part_c=None, pipeline=None,
            part_a_full=None):
    results_dir = Path(results_dir)
    runs = runs if runs is not None else load_runs(results_dir)
    c_runs, c_repeats = part_c if part_c is not None else load_part_c_runs(results_dir)
    p_runs = pipeline if pipeline is not None else results_pipeline.load_runs(results_dir)
    f_runs = (part_a_full if part_a_full is not None
              else results_part_a_full.load_runs(results_dir))
    data = data or checker.default_data()
    by = {k: [r for r in runs if r["kind"] == k] for k in KIND_ORDER}
    return {
        **results_pipeline.figures(p_runs, runs, c_runs, c_repeats, _show),
        **results_part_a_full.figures(f_runs, runs),
        "code_set": CODE_SET,
        "S0_runs": _s0(runs),
        "S1_part_a_lite": [_part_a_basic(r) for r in by["a_lite"]],
        "S2_part_a_changes": [_s2(r) for r in by["a_changes"]],
        "S3_checker_on_part_a_answers": [_s3(r, data) for r in by["a_lite"] + by["a_changes"]],
        "S4_part_a_checker_condition": [_s4(r, results_dir, data) for r in by["a_checker"]],
        "S5_part_b": [_s5(r) for r in by["b_plain"] + by["b_checker"]],
        "S6_part_b_cases": [_s6(r) for r in by["b_plain"] + by["b_checker"]],
        "S7_part_b_derived": _s7(runs),
        "S8_usage": _s8(runs),
        "S9_part_c_runs": _s9(c_runs + c_repeats),
        "S10_part_c": [_s10(r) for r in c_runs],
        "S11_part_c_cases": [_s11(r) for r in c_runs],
        "S12_part_c_derived": _s12(c_runs, c_repeats),
        "S13_part_c_usage": _s13(c_runs, c_repeats),
    }


# ---------------------------------------------------------------------------
# markdown

def _f4(x):
    return "n/a" if x is None else f"{x:.4f}"


def _yn(x):
    return "yes" if x else "no"


def _table(head, rows):
    out = "| " + " | ".join(head) + " |\n|" + "---|" * len(head) + "\n"
    for r in rows:
        out += "| " + " | ".join(str(c) for c in r) + " |\n"
    return out


def _acc_rows(d):
    rows = [["overall", "", d["overall"]["n"], d["overall"]["correct"],
             _f4(d["overall"]["accuracy"]), d["overall"]["invalid"], d["overall"]["missing"]]]
    for t, g in d["by_type"].items():
        rows.append(["type", t, g["n"], g["correct"], _f4(g["accuracy"]), g["invalid"],
                     g["missing"]])
    for c, g in d.get("by_change", {}).items():
        rows.append(["change", c, g["n"], g["correct"], _f4(g["accuracy"]), g["invalid"],
                     g["missing"]])
    return _table(["Group", "Value", "n", "Correct", "Accuracy", "Invalid", "Missing"], rows)


def _status_table(t):
    cols = part_a_score.STATUS_COLUMNS
    return _table(["Answer \\ response", *cols],
                  [[a, *(row[c] for c in cols)] for a, row in t.items()])


_B_HEAD = ["Group", "Value", "n", "Exact", "First-listed", "Correct", "Missing", "Extra",
           "Optional given", "Precision", "Recall", "Invalid", "No answer", "Error findings",
           "Review findings", "Cases with an error finding"]


def _b_line(group, value, g):
    """A row of the Part B table, without its Note column."""
    return [group, value, g["n"], g["exact"], g["first_listed"], g["correct"],
            g["missing"], g["extra"], g["optional_given"], _f4(g["precision"]),
            _f4(g["recall"]), g["invalid"], g["no_answer"], g["findings"]["error"],
            g["findings"]["review"], g["cases_with_error_finding"]]


def _note(g):
    return "fewer than 10 cases" if g["fewer_than_10"] else ""


def _b_rows(d):
    def line(group, value, g):
        return _b_line(group, value, g) + [_note(g)]
    rows = [line("overall", "", d["overall"])]
    rows += [line("target trap", k, g) for k, g in d["by_target_trap"].items()]
    rows += [line("specialty", k, g) for k, g in d["by_specialty"].items()]
    return _table(_B_HEAD + ["Note"], rows)


def _c_rows(d):
    """The Part C scorer's table: overall, the two case kinds, the gap
    types (no counter_case row) and the specialties, with its columns."""
    def line(group, value, g):
        return _b_line(group, value, g) + [g["gap_cases"], g["gap_cases_with_unsupported"],
                                           _note(g)]
    rows = [line("overall", "", d["overall"])]
    rows += [line("case kind", part_c_score.KIND_LABELS[k], d["by_case_kind"][k])
             for k in part_c_score.KINDS]
    rows += [line("gap type", k, g) for k, g in d["by_gap_type"].items()]
    rows += [line("specialty", k, g) for k, g in d["by_specialty"].items()]
    return _table(_B_HEAD + ["Gap cases", "Gap cases with an unsupported code", "Note"], rows)


def _opt(x):
    return "-" if x is None or x == "" else x


def to_markdown(fig):
    o = [f"# Results\n\nCode set: {fig['code_set']}.\n\n"
         "Every figure below is computed by medcode_eval.results from the stored files in "
         "results/part_a/, results/part_b/ and results/part_c/ and from data/ and refdata/. Rebuild with "
         "`venv/bin/python -m medcode_eval.results --write`; check with "
         "`venv/bin/python -m medcode_eval.results --check`. Codes are shown with the dot "
         "after the third character.\n"]

    o.append("\n## S0. Reported runs\n\n")
    o.append(_table(["Run", "What", "Model", "Backend", "Effort", "Temperature", "Seed",
                     "Prompt suffix", "Reader", "Started", "Items answered"],
                    [[r["run"], r["what"], r["model"], r["backend"], _opt(r["effort"]),
                      _opt(r["temperature"]), _opt(r["seed"]),
                      f"`{r['prompt_suffix']}`" if r["prompt_suffix"] else "-",
                      r["reader"], r["started"], r["items_answered"]]
                     for r in fig["S0_runs"]]))

    o.append("\n## S1. Part A lite\n")
    for d in fig["S1_part_a_lite"]:
        o.append(f"\n### {d['run']} ({d['model']}, reader {d['reader']})\n\n")
        o.append(_acc_rows(d))
        o.append("\nStatus probes, answer by response:\n\n" + _status_table(d["status_table"]))

    o.append("\n## S2. Part A changes\n")
    for d in fig["S2_part_a_changes"]:
        o.append(f"\n### {d['run']} ({d['model']}, reader {d['reader']})\n\n")
        o.append("Overall, by type and by change (all probe types):\n\n" + _acc_rows(d))
        o.append("\nStatus probes by change:\n\n" + _table(
            ["Change", "n", "Correct"],
            [[c, g["n"], g["correct"]] for c, g in d["status_by_change"].items()]))
        o.append("\nStatus probes, answer by response:\n\n" + _status_table(d["status_table"]))
        x = d["description_to_code"]
        o.append("\nDescription-to-code:\n\n" + _table(
            ["n", "Correct", "Wrong code", "No single code", "Missing"],
            [[x["n"], x["correct"], x["wrong_code"], x["no_single_code"], x["missing"]]]))
        o.append(f"\nPattern count (not a reading): of the {x['no_single_code']} "
                 "no-single-code replies, "
                 f"{x['pattern_refusal_opening']} open (think blocks dropped) with \"I can't\", "
                 "\"I'm not\" or \"I don't\" (straight or curly apostrophe).\n")

    o.append("\n## S3. The checker on the stored Part A answers\n\n"
             "Description-to-code probes only. Each answered code is checked alone. A wrong "
             "code is classed not_in_code_set if that finding is present, else "
             "header_not_billable, else another error rule, else no error finding.\n\n")
    o.append(_table(["Run", "Model", "Answered", "Correct", "Invalid", "Wrong",
                     "not_in_code_set", "header_not_billable", "Other error rule",
                     "No error finding", "Correct with an error finding"],
                    [[d["run"], d["model"], d["answered"], d["correct"], d["invalid"],
                      d["wrong"], *(d["wrong_by_class"][k] for k in WRONG_CLASSES),
                      len(d["correct_with_error_finding"])]
                     for d in fig["S3_checker_on_part_a_answers"]]))
    flagged = [(d["run"], x) for d in fig["S3_checker_on_part_a_answers"]
               for x in d["correct_with_error_finding"]]
    o.append("\nCorrect answers that draw an error finding:\n\n")
    o.append(_table(["Run", "Probe", "Code", "Error rules"],
                    [[r, x["id"], x["code"], ", ".join(x["rules"])] for r, x in flagged])
             if flagged else "None.\n")

    o.append("\n## S4. The Part A checker condition\n")
    for d in fig["S4_part_a_checker_condition"]:
        o.append(f"\n### {d['run']} ({d['model']}, source run {d['source_run']})\n\n")
        o.append(_table(["Answer", "n", "Correct", "Wrong", "Invalid", "Missing"],
                        [[w, d[w]["n"], d[w]["correct"], d[w]["wrong"], d[w]["invalid"],
                          d[w]["missing"]] for w in ("first", "final")]))
        o.append(f"\nFirst-answer counts equal the source run's stored score: "
                 f"{_yn(d['first_matches_source'])}.\n\nSecond turns by rule (from the "
                 "stored score):\n\n")
        keys = pac._GROUP_KEYS
        groups = list(d["second_turn"]["by_rule"].items()) + [("total",
                                                               d["second_turn"]["total"])]
        o.append(_table(["Rule", *keys], [[n, *(g[k] for k in keys)] for n, g in groups]))
        p, l, nr = (d["final_is_longest_stored_prefix"], d["final_is_listed_header_code"],
                    d["wrong_with_neither_rule"])
        o.append(f"\nFinal answers equal to the longest stored prefix named in their "
                 f"not_in_code_set finding: {p['n']}, of which correct: {p['correct']}.\n\n"
                 f"Final answers that are one of the codes listed in their header_not_billable "
                 f"finding: {l['n']}, of which correct: {l['correct']}.\n\n"
                 f"Wrong codes that draw neither rule: first answers {nr['first']}, final "
                 f"answers {nr['final']}.\n")
        o.append("\n#### Sensitivity figure, made after the results were seen; not the "
                 "reported score\n\n"
                 "A lenient reading, applied only where the stored reading is invalid: on the "
                 "first non-empty line of the reply (think blocks dropped) with the characters "
                 "* _ and ` removed, the first token matching "
                 "`(?<![A-Za-z0-9.])[A-Z][0-9][0-9A-Z](?:\\.?[0-9A-Z]{1,4})?(?![A-Za-z0-9])`, "
                 "compared with the expected code without dots.\n\n")
        s = d["sensitivity_lenient_reading"]
        o.append(_table(["Answer", "Invalid replies", "With such a token",
                         "Token equals the expected code", "Correct if they were counted"],
                        [[w, s[w]["invalid"], s[w]["with_token"],
                          s[w]["token_equals_expected"], s[w]["correct_if_counted"]]
                         for w in ("first", "final")]))

    o.append("\n## S5. Part B\n")
    for d in fig["S5_part_b"]:
        o.append(f"\n### {d['run']} ({d['model']}, {d['condition']})\n\n"
                 f"Gold sha256: {d['gold_sha256']} (equals the gold files as they are: "
                 f"{_yn(d['gold_sha256_equals_gold_files'])}). Cases: {d['n_cases']}. "
                 f"Second turns: {d['second_turns']}. Error findings: first answers "
                 f"{d['first']['overall']['findings']['error']}, final answers "
                 f"{d['final']['overall']['findings']['error']}. Required codes found: first "
                 f"{d['first']['overall']['correct']} of "
                 f"{d['first']['overall']['correct'] + d['first']['overall']['missing']}, "
                 f"final {d['final']['overall']['correct']} of "
                 f"{d['final']['overall']['correct'] + d['final']['overall']['missing']}.\n")
        for w, title in (("first", "First answer"), ("final", "Final answer")):
            o.append(f"\n{title}:\n\n" + _b_rows(d[w]))

    o.append(f"\n## S6. Part B per case\n\nAn answer with more than {SHOW_CODES} codes is "
             f"shown as its first {SHOW_FIRST} codes and the count.\n")
    for d in fig["S6_part_b_cases"]:
        o.append(f"\n### {d['run']}\n\n")
        o.append(_table(["Case", "Trap", "Gold", "Optional", "First", "Final",
                         "Exact first / final", "Optional given first / final"],
                        [[c["id"], c["trap"], c["gold"], c["optional"], c["first"],
                          c["final"], f"{_yn(c['exact_first'])} / {_yn(c['exact_final'])}",
                          f"{c['optional_given_first']} / {c['optional_given_final']}"]
                         for c in d["cases"]]))

    o.append("\n## S7. Part B derived\n")
    for d in fig["S7_part_b_derived"]:
        o.append(f"\n### {d['model']}\n\n")
        diff = d.get("first_answer_differs_plain_vs_checker")
        if diff is not None:
            o.append("Cases whose first answer differs between the plain and the "
                     "with-checker run: " + (", ".join(
                         x["id"] + (" (order only)" if x["order_only"] else "")
                         for x in diff) or "none") + ".\n\n")
        for k, ids in d["final_differs_from_first"].items():
            o.append(f"{d['runs'][k]}: cases whose final answer differs from the first: "
                     f"{', '.join(ids) or 'none'}.\n\n")
        for k, errs in d["runner_error"].items():
            o.append(f"{d['runs'][k]}: cases with a runner error: "
                     + (", ".join(f"{e['id']} ({e['error']})" for e in errs) or "none")
                     + ".\n\n")
        w = d.get("with_checker")
        if w:
            o.append(f"{d['runs']['b_checker']}, leaving out: "
                     f"{', '.join(w['runner_error_cases']) or 'nothing'}.\n\n")
            o.append(_table(["Cases", "n", "Error findings first", "Error findings final",
                             "Changed answers"],
                            [[name, g["cases"], g["error_findings_first"],
                              g["error_findings_final"], g["changed_answers"]]
                             for name, g in (("all cases", w["all_cases"]),
                                             ("without a runner error",
                                              w["without_runner_error"]))]))

    o.append("\n## S8. Usage and cost\n\nRuns with a usage.json; cost at the prices "
             "recorded in run.json, recomputed from raw.jsonl by medcode_eval.run.usage.\n\n")
    o.append(_table(["Run", "Model", "Replies", "Cost (USD)", "Price in / out (USD per "
                     "million tokens)", "Equals the stored usage.json"],
                    [[u["run"], u["model"], u["replies"], f"{u['cost_usd']:.4f}",
                      f"{u['price_in_usd_per_mtok']} / {u['price_out_usd_per_mtok']}",
                      _yn(u["equals_stored_usage_json"])] for u in fig["S8_usage"]]
                    + [["total", "", sum(u["replies"] for u in fig["S8_usage"]),
                        f"{sum(u['cost_usd'] for u in fig['S8_usage']):.4f}", "", ""]]))
    o.append(_part_c_markdown(fig))
    o.append(results_pipeline.to_markdown(fig))
    o.append(results_part_a_full.to_markdown(fig))
    return "".join(o)


def _of(rows, key, label):
    """A column heading "label (of N)" when every row has the same N."""
    ns = {r[key] for r in rows}
    return f"{label} (of {ns.pop()})" if len(ns) == 1 else label


def _x_of(r, key, n_key, uniform):
    return str(r[key]) if uniform else f"{r[key]} of {r[n_key]}"


def _diff_text(diff):
    return ", ".join(x["id"] + (" (order only)" if x["order_only"] else "")
                     + (" (optional codes only)" if x["optional_only"] else "")
                     for x in diff) or "none"


def _label(run, repeats):
    return f"{run} (repeat; {REPEAT_NOTE})" if run in repeats else run


def _part_c_markdown(fig):
    o = []
    none = "\nNo runs.\n"

    o.append("\n## S9. Part C reported runs\n")
    if not fig["S9_part_c_runs"]:
        o.append(none)
    else:
        o.append("\nThe reported Part C runs, then the repeat run, which is not a reported "
                 "score.\n\n")
        o.append(_table(["Run", "What", "Model", "Backend", "Effort", "Temperature", "Seed",
                         "Prompt suffix", "Started", "Cases answered"],
                        [[r["run"], r["what"], r["model"], r["backend"], _opt(r["effort"]),
                          _opt(r["temperature"]), _opt(r["seed"]),
                          f"`{r['prompt_suffix']}`" if r["prompt_suffix"] else "-",
                          r["started"], r["cases_answered"]]
                         for r in fig["S9_part_c_runs"]]))

    o.append("\n## S10. Part C\n")
    runs = fig["S10_part_c"]
    if not runs:
        o.append(none)
    else:
        o.append("\nA gap case leaves out what a more specific code would need, and an answer "
                 "code counts as unsupported when it equals an entry of the case's "
                 "unsupported_codes or starts with one (the case's optional codes are not "
                 "counted). Counter-cases are scored by exact match only. Reported runs only; "
                 "the repeat run is not in this section.\n\n")
        rows = [dict(x, run=d["run"], model=d["model"], condition=d["condition"])
                for d in runs for x in d["summary"]]
        heads = [("n", "Exact"), ("gap_cases", "Exact gap cases"),
                 ("counter_cases", "Exact counter-cases"),
                 ("gap_cases", "Gap cases with an unsupported code")]
        uni = [len({r[k] for r in rows}) == 1 for k, _ in heads]
        o.append(_table(
            ["Run", "Model", "Condition", "Answer"]
            + [_of(rows, k, label) for k, label in heads]
            + ["Required codes found", "Extra codes", "Optional given", "Invalid",
               "Second turns"],
            [[r["run"], r["model"], r["condition"], r["answer"],
              _x_of(r, "exact", "n", uni[0]), _x_of(r, "exact_gap_cases", "gap_cases", uni[1]),
              _x_of(r, "exact_counter_cases", "counter_cases", uni[2]),
              _x_of(r, "gap_cases_with_unsupported", "gap_cases", uni[3]),
              f"{r['required_found']} of {r['required_total']}", r["extra"],
              r["optional_given"], r["invalid"], r["second_turns"]] for r in rows]))
        sizes = {(g["n"], g["gap_cases"]) for d in runs for t in d["tables"].values()
                 for g in t["by_specialty"].values()}
        if len(sizes) == 1:
            n, gap = sizes.pop()
            o.append(f"\nEach specialty row holds {n} cases: {gap} gap cases and {n - gap} "
                     f"counter-case{'' if n - gap == 1 else 's'}.\n")
        else:
            o.append("\nSpecialty rows differ in size; see the n column.\n")
        for d in runs:
            u = d["gap_cases_with_unsupported"]
            o.append(f"\n### {d['run']} ({d['model']}, {d['condition']})\n\n"
                     f"Gold sha256: {d['gold_sha256']} (equals the gold files as they are: "
                     f"{_yn(d['gold_sha256_equals_gold_files'])}). Cases: {d['n_cases']}. "
                     f"Gap cases: {d['gap_cases']}. Second turns: {d['second_turns']}.\n\n"
                     f"Gave an unsupported code in {u['first']} of {d['gap_cases']} gap cases "
                     f"(first answer), {u['final']} of {d['gap_cases']} (final answer).\n")
            for w, title in (("first", "First answer"), ("final", "Final answer")):
                if w in d["tables"]:
                    o.append(f"\n{title}:\n\n" + _c_rows(d["tables"][w]))

    o.append("\n## S11. Part C per case\n")
    if not fig["S11_part_c_cases"]:
        o.append(none)
    else:
        o.append(f"\nReported runs only. Answers are shown as in S6: a code that already holds "
                 f"a dot is shown as given, and an answer with more than {SHOW_CODES} codes is "
                 f"shown as its first {SHOW_FIRST} codes and the count.\n")
        for d in fig["S11_part_c_cases"]:
            o.append(f"\n### {d['run']} ({d['model']}, {d['condition']})\n\n")
            o.append(_table(["Case", "Gap type", "Gold", "Optional", "First", "Final",
                             "Exact first / final", "Unsupported given first / final"],
                            [[c["id"], c["gap_type"], c["gold"], c["optional"], c["first"],
                              c["final"], f"{_yn(c['exact_first'])} / {_yn(c['exact_final'])}",
                              f"{c['unsupported_first']} / {c['unsupported_final']}"]
                             for c in d["cases"]]))

    o.append("\n## S12. Part C derived\n")
    if not fig["S12_part_c_derived"]:
        o.append(none)
    else:
        o.append("\nA case is marked \"(order only)\" when the two answers hold the same codes, "
                 "and \"(optional codes only)\" when they are equal once the case's optional "
                 "codes are removed.\n")
    repeats = {r["run"] for r in fig["S9_part_c_runs"] if r["repeat"]}
    for d in fig["S12_part_c_derived"]:
        o.append(f"\n### {d['model']}\n\n")
        if "first_answer_differs_plain_vs_reminded" in d:
            o.append("Cases whose first answer differs between the plain and the reminded run: "
                     + _diff_text(d["first_answer_differs_plain_vs_reminded"]) + ".\n\n")
        if "first_answer_differs_plain_vs_checker" in d:
            o.append("Cases whose first answer differs between the plain run and the first "
                     "answers of the with-checker run (the same prompt): "
                     + _diff_text(d["first_answer_differs_plain_vs_checker"]) + ".\n\n")
        r = d.get("first_answer_differs_repeat")
        if r:
            o.append(f"Cases whose first answer differs between the {r['condition']} run "
                     f"{r['reported_run']} and its repeat {r['repeat_run']} (the same prompt; "
                     f"repeat, {REPEAT_NOTE}): " + _diff_text(r["cases"]) + ".\n\n")
        f = d.get("repeat_figures")
        if f:
            o.append(f"The repeat run {f['run']} ({f['label']}): exact {f['exact']} of {f['n']}; "
                     f"gap cases with an unsupported code {f['gap_cases_with_unsupported']} of "
                     f"{f['gap_cases']}.\n\n")
        for k, ids in d["final_differs_from_first"].items():
            o.append(f"{_label(k, repeats)}: cases whose final answer differs from the first: "
                     f"{', '.join(ids) or 'none'}.\n\n")
        for k, errs in d["runner_error"].items():
            o.append(f"{_label(k, repeats)}: cases with a runner error: "
                     + (", ".join(f"{e['id']} ({e['error']})" for e in errs) or "none")
                     + ".\n\n")
        w = d.get("with_checker")
        if w:
            o.append(f"{w['run']}:\n\n")
            o.append(_table(["Cases", "Second turns", "Findings sent by rule",
                             "Error findings first", "Error findings final", "Changed answers"],
                            [[w["cases"], w["second_turns"],
                              ", ".join(f"{k} {v}" for k, v in w["findings_sent_by_rule"].items())
                              + f" (total {w['findings_sent']})" if w["findings_sent"]
                              else "none",
                              w["error_findings_first"], w["error_findings_final"],
                              w["changed_answers"]]]))
        u = d["unsupported_by_case"]
        o.append("\nCases with an unsupported code in at least one run of the model "
                 "(unsupported codes given, or -):\n\n")
        o.append(_table(["Case", "Gap type", *(c["label"] for c in u["columns"])],
                        [[c["id"], c["gap_type"], *c["given"]] for c in u["cases"]])
                 if u["cases"] else "None.\n")

    o.append("\n## S13. Part C usage and cost\n")
    us = fig["S13_part_c_usage"]
    if not us:
        o.append(none)
    else:
        o.append("\nPart C runs with a usage.json; cost at the prices recorded in run.json, "
                 "recomputed from raw.jsonl by medcode_eval.run.usage. The total includes the "
                 "repeat run.\n\n")
        o.append(_table(["Run", "Model", "Replies", "Cost (USD)", "Price in / out (USD per "
                         "million tokens)", "Equals the stored usage.json"],
                        [[_label(u["run"], repeats), u["model"], u["replies"],
                          f"{u['cost_usd']:.4f}",
                          f"{u['price_in_usd_per_mtok']} / {u['price_out_usd_per_mtok']}",
                          _yn(u["equals_stored_usage_json"])] for u in us]
                        + [["total", "", sum(u["replies"] for u in us),
                            f"{sum(u['cost_usd'] for u in us):.4f}", "", ""]]))
    return "".join(o)


def build(results_dir=RESULTS_DIR, runs=None, data=None, part_c=None, pipeline=None,
          part_a_full=None):
    """(RESULTS.md text, results.json text)."""
    fig = figures(results_dir, runs, data, part_c, pipeline, part_a_full)
    return to_markdown(fig), json.dumps(fig, sort_keys=True, indent=2) + "\n"


def write(results_dir=RESULTS_DIR):
    results_dir = Path(results_dir)
    md, js = build(results_dir)
    (results_dir / MD_NAME).write_text(md, encoding="ascii")
    (results_dir / JSON_NAME).write_text(js, encoding="ascii")


def main(argv=None, results_dir=None):
    ap = argparse.ArgumentParser(
        prog="python -m medcode_eval.results",
        description="Rebuild (--write) or check (--check) every reported figure from the "
                    "stored run results (ICD-10-CM FY2027).")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--write", action="store_true",
                   help="write results/RESULTS.md and results/results.json")
    g.add_argument("--check", action="store_true",
                   help="write nothing; exit 0 only if every check passes")
    args = ap.parse_args(argv)
    results_dir = Path(results_dir) if results_dir is not None else RESULTS_DIR
    if args.write:
        write(results_dir)
        print(f"wrote {MD_NAME} and {JSON_NAME} in {results_dir.name}/")
        return 0
    return 1 if check(results_dir) else 0


if __name__ == "__main__":
    raise SystemExit(main())

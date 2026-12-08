"""The pipeline's part of the reported results.
Code set: ICD-10-CM FY2027 (October 1, 2026 release).

medcode_eval.results calls this module; it is not run by itself. It reads
only results/pipeline/ (byte-for-byte copies of what each run of
medcode_eval.pipeline wrote, with the score and usage files made from
them), the case and gold files the run was made on, the author's query
labels and docs/pipeline_plan.md. Never runs/, no network and no model
call. Standard library only.

A run: every folder in results/pipeline/ is a reported run of the pipeline.
Its run.json has part "pipeline", condition "with_pipeline" and data_dir
"data" (the Part B cases) or "data/part_c" (the Part C cases); anything
else raises ValueError. A results folder without pipeline/ has no pipeline
runs, and then RESULTS.md and results.json are what they are without this
module.

The checks (the results module prints them with its own):
    1  answers.jsonl is reproduced from the records with
       pipeline.write_answers
    2  score.json and score.md are reproduced with the scorer of the run's
       part against the gold files as they are
    4  the run is what docs/pipeline_plan.md fixed before it: its id is
       named there; the prompt hashes, the tools hash, the limits, the model
       and its settings that run.json records are the plan's; the gold hash
       the score records is the plan's; the case files are the ones the run
       recorded; every record belongs to a case of the folder; every
       evidence passage of a record stands in its note; and, for the Part C
       run, the query labels are the file the plan names

The sections S14 to S18 follow docs/pipeline_plan.md, section 5. A query
counts as raised on a note when its record lists at least one query. A note
whose record is not "complete", or that has no record, is shown apart. Text
that a model wrote (query topics) is shown in ASCII, other characters as
backslash escapes.
"""

import hashlib
import json
import re
import shutil
from collections import Counter
from pathlib import Path

from medcode_eval import checker, pipeline
from medcode_eval.part_a.generate import REPO_ROOT
from medcode_eval.part_a.score import load_jsonl
from medcode_eval.part_b import score as part_b_score
from medcode_eval.part_c import score as part_c_score
from medcode_eval.run import part_b, usage

PART = "pipeline"
SETS = {
    "data": {"set": "b", "label": "Part B", "dir": REPO_ROOT / "data",
             "scorer": part_b_score, "group": "target_trap"},
    "data/part_c": {"set": "c", "label": "Part C", "dir": REPO_ROOT / "data" / "part_c",
                    "scorer": part_c_score, "group": "gap_type"},
}
PLAN = REPO_ROOT / "docs" / "pipeline_plan.md"
LABELS_NAME = "data/pipeline/query_labels/part_c_gap_cases.json"
LABELS = REPO_ROOT / LABELS_NAME
# docs/pipeline_plan.md, section 6: a difference of this many cases or fewer
# is reported as no measurable difference.
MARGIN = {"b": 2, "c": 1}
UNSUPPORTED_MARGIN = 1
PROMPT_PATHS = {pipeline.FIRST_PROMPT_FILE: "medcode_eval/run/prompts/" + pipeline.FIRST_PROMPT_FILE}
PROMPT_PATHS.update({name: "medcode_eval/pipeline/prompts/" + name
                     for name in pipeline.PROMPT_FILES.values()})
NO_RESULT = "no result"
NO_ANSWER = "the support step did not give an answer within its turns"

_ROW = re.compile(r"^\| [^|]+ \| `([^`]+)` \| `([0-9a-f]{64})` \|$", re.M)


def _json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _ascii(text):
    """One line of ASCII for a table cell."""
    flat = " ".join(str(text).split()).replace("|", "/")
    return flat.encode("ascii", "backslashreplace").decode("ascii")


# ---------------------------------------------------------------------------
# runs

def load_runs(results_dir, sets=None):
    """The runs under results/pipeline/, Part B before Part C, then by id."""
    sets = SETS if sets is None else sets
    base = Path(results_dir) / PART
    if not base.is_dir():
        return []
    runs = []
    for d in sorted(base.iterdir()):
        if not d.is_dir():
            continue
        meta = _json(d / "run.json")
        if (meta.get("part") != PART or meta.get("condition") != pipeline.CONDITION
                or meta.get("data_dir") not in sets):
            raise ValueError(
                f"{d.name}: run.json has part {meta.get('part')!r}, condition "
                f"{meta.get('condition')!r} and data_dir {meta.get('data_dir')!r}; a pipeline "
                f"run needs part {PART!r}, condition {pipeline.CONDITION!r} and one of the "
                f"data folders {', '.join(sorted(sets))}")
        s = sets[meta["data_dir"]]
        runs.append({"id": d.name, "part": PART, "dir": d, "meta": meta, "kind": "p_" + s["set"],
                     "set": s["set"], "label": s["label"], "data": Path(s["dir"]),
                     "scorer": s["scorer"], "group": s["group"], "model": meta["model"]})
    runs.sort(key=lambda r: (r["set"], r["id"]))
    return runs


def _records(run):
    out = {}
    for p in sorted((run["dir"] / "records").glob("*.json")):
        rec = _json(p)
        out[rec["id"]] = rec
    return out


# ---------------------------------------------------------------------------
# checks

def check_reading(run, tmp):
    """Check 1: answers.jsonl from the records."""
    t = Path(tmp) / run["id"]
    shutil.copytree(run["dir"] / "records", t / "records")
    pipeline.write_answers(t)
    same = (t / "answers.jsonl").read_bytes() == (run["dir"] / "answers.jsonl").read_bytes()
    return None if same else "answers.jsonl differs"


def check_score(run, tmp, data):
    """Check 2: score.json and score.md from answers.jsonl and the gold."""
    t = Path(tmp) / (run["id"] + "-score")
    t.mkdir()
    stored = _json(run["dir"] / "score.json")["gold_sha256"]
    if stored != part_b_score.gold_sha256(run["data"]):
        return "the gold files differ from the score's gold_sha256"
    run["scorer"].main(["--answers", str(run["dir"] / "answers.jsonl"),
                        "--data-dir", str(run["data"]),
                        "--out-json", str(t / "score.json"),
                        "--out-md", str(t / "score.md")], checker_data=data)
    bad = [n for n in ("score.json", "score.md")
           if (t / n).read_bytes() != (run["dir"] / n).read_bytes()]
    return f"{' and '.join(bad)} differ" if bad else None


def _one(pattern, text, what):
    found = re.findall(pattern, text)
    if len(found) != 1:
        raise ValueError(f"the plan states {what} {len(found)} times, not once")
    return found[0]


def parse_plan(text):
    """What docs/pipeline_plan.md fixes, as values. ValueError when a value
    is not there exactly once."""
    flat = " ".join(text.split())
    table = dict(_ROW.findall(text))
    for path in list(PROMPT_PATHS.values()) + [LABELS_NAME]:
        if path not in table:
            raise ValueError(f"the plan's table has no row for {path}")
    limits = _one(r"at most (\d+) lookups a note, (\d+) retry after a failed grounding check, "
                  r"(\d+) turns of the support step", flat, "the limits")
    model = _one(r"The model in every model step: (\S+), effort (\w+), at most (\d+) output "
                 r"tokens a request", flat, "the model and its settings")
    return {
        "table": table,
        "run_ids": re.findall(r"`(p[0-9]+-[bc]-pipeline-[a-z0-9-]+)`", flat),
        "tools_sha256": _one(r"\(`tools_sha256`\): `([0-9a-f]{64})`", flat, "the tools hash"),
        "limits": {"max_lookups": int(limits[0]), "max_retries": int(limits[1]),
                   "max_support_turns": int(limits[2])},
        "model": model[0], "effort": model[1], "max_tokens": int(model[2]),
        "gold": {"b": _one(r"Part B gold hash: `([0-9a-f]{64})`", flat, "the Part B gold hash"),
                 "c": _one(r"Part C gold hash: `([0-9a-f]{64})`", flat, "the Part C gold hash")},
    }


def check_plan(run, plan_path=None, labels_path=None):
    """Check 4: the run is what the plan fixed before it. None, or the
    problems in one line."""
    plan = parse_plan(Path(plan_path or PLAN).read_text(encoding="ascii"))
    meta = run["meta"]
    bad = []
    if run["id"] not in plan["run_ids"]:
        bad.append("the plan does not name this run id")
    rec_prompts = meta.get("prompts_sha256") or {}
    if (sorted(rec_prompts) != sorted(PROMPT_PATHS)
            or any(rec_prompts[n] != plan["table"][p] for n, p in PROMPT_PATHS.items())):
        bad.append("the recorded prompt hashes are not the plan's")
    if meta.get("tools_sha256") != plan["tools_sha256"]:
        bad.append("the recorded tools hash is not the plan's")
    if meta.get("limits") != plan["limits"]:
        bad.append("the recorded limits are not the plan's")
    settings = meta.get("settings") or {}
    if (meta.get("model"), settings.get("effort"), settings.get("max_tokens")) != (
            plan["model"], plan["effort"], plan["max_tokens"]):
        bad.append("the recorded model or settings are not the plan's")
    if _json(run["dir"] / "score.json").get("gold_sha256") != plan["gold"][run["set"]]:
        bad.append("the score's gold hash is not the plan's")
    cases = {c["id"]: c for c in part_b.load_cases(run["data"])}
    recorded = meta.get("cases_sha256") or {}
    if sorted(recorded) != sorted(cases):
        bad.append("run.json does not record exactly the cases of the folder")
    else:
        changed = sorted(i for i, c in cases.items() if _sha(c["path"]) != recorded[i])
        if changed:
            bad.append("case files differ from the recorded ones: " + ", ".join(changed))
    records = _records(run)
    unknown = sorted(set(records) - set(cases))
    if unknown:
        bad.append("records of unknown cases: " + ", ".join(unknown))
    loose = sorted(
        i for i, rec in records.items() if i in cases
        and any(not pipeline.in_note(e["evidence"], cases[i]["note"])
                for e in rec.get("final_codes") or []))
    if loose:
        bad.append("evidence passages that are not in the note: " + ", ".join(loose))
    if run["set"] == "c" and _sha(labels_path or LABELS) != plan["table"][LABELS_NAME]:
        bad.append("the query labels are not the file the plan names")
    return "; ".join(bad) or None


# ---------------------------------------------------------------------------
# figures

def _status(records, cid):
    rec = records.get(cid)
    return "not run" if rec is None else rec["status"]


def _overall(score, which, run):
    g = score[which]["overall"]
    out = {k: g[k] for k in ("n", "exact", "first_listed", "correct", "missing", "extra",
                             "optional_given", "invalid", "no_answer")}
    if run["set"] == "c":
        out["gap_cases"] = g["gap_cases"]
        out["gap_cases_with_unsupported"] = g["gap_cases_with_unsupported"]
        cc = score[which]["by_case_kind"]["counter_case"]
        out["counter_cases"] = cc["n"]
        out["counter_cases_exact"] = cc["exact"]
    return out


def _baselines(run, runs, c_runs, c_repeats):
    """The released runs of the same model on the same cases."""
    out = []
    if run["set"] == "b":
        picked = [(r, {"b_plain": "plain", "b_checker": "with_checker"}[r["kind"]], False)
                  for r in runs if r["kind"] in ("b_plain", "b_checker")]
    else:
        picked = [(r, r["condition"], False) for r in c_runs]
        picked += [(r, r["condition"], True) for r in c_repeats]
    for r, what, repeat in picked:
        if r["model"] != run["model"]:
            continue
        s = _json(r["dir"] / "score.json")
        row = {"run": r["id"], "what": what, "repeat": repeat, "n": s["final"]["overall"]["n"],
               "exact_first": s["first"]["overall"]["exact"],
               "exact_final": s["final"]["overall"]["exact"]}
        if run["set"] == "c":
            row["unsupported_first"] = s["first"]["overall"]["gap_cases_with_unsupported"]
            row["unsupported_final"] = s["final"]["overall"]["gap_cases_with_unsupported"]
            row["counter_cases_exact_final"] = s["final"]["by_case_kind"]["counter_case"]["exact"]
        out.append(row)
    return out


def _reading(diff, margin):
    if abs(diff) <= margin:
        return "no measurable difference"
    return "more than the margin, " + ("higher" if diff > 0 else "lower")


def _codes(run, runs, c_runs, c_repeats):
    score = _json(run["dir"] / "score.json")
    records = _records(run)
    cases = score["cases"]
    first, final = _overall(score, "first", run), _overall(score, "final", run)
    base = _baselines(run, runs, c_runs, c_repeats)
    margin = MARGIN[run["set"]]
    readings = [{"against": "its own first answers", "theirs": first["exact"],
                 "difference": final["exact"] - first["exact"],
                 "reading": _reading(final["exact"] - first["exact"], margin)}]
    readings += [{"against": f"{b['run']} ({b['what']}), final answers", "theirs": b["exact_final"],
                  "difference": final["exact"] - b["exact_final"],
                  "reading": _reading(final["exact"] - b["exact_final"], margin)}
                 for b in base if not b["repeat"]]
    unsupported = []
    if run["set"] == "c":
        mine = final["gap_cases_with_unsupported"]
        pairs = [("its own first answers", first["gap_cases_with_unsupported"])]
        pairs += [(f"{b['run']} ({b['what']}), final answers", b["unsupported_final"])
                  for b in base if not b["repeat"]]
        unsupported = [{"against": a, "theirs": t, "difference": mine - t,
                        "reading": _reading(mine - t, UNSUPPORTED_MARGIN)} for a, t in pairs]
    plain = [b for b in base if b["what"] == "plain" and not b["repeat"]]
    return {
        "run": run["id"], "set": run["label"], "model": run["model"],
        "first": first, "final": final,
        "repaired": [c["id"] for c in cases if not c["first"]["exact"] and c["final"]["exact"]],
        "damaged": [c["id"] for c in cases if c["first"]["exact"] and not c["final"]["exact"]],
        "sent_to_person": [c["id"] for c in cases if _status(records, c["id"]) == "needs_person"],
        "error": [c["id"] for c in cases if _status(records, c["id"]) == "error"],
        "not_run": [c["id"] for c in cases if c["id"] not in records],
        "released": base, "margin": margin, "readings": readings,
        "unsupported_margin": UNSUPPORTED_MARGIN if run["set"] == "c" else None,
        "unsupported_readings": unsupported,
        "first_answers_as_plain_sample": [
            {"released_plain_run": b["run"], "released_exact": b["exact_first"],
             "pipeline_first_exact": first["exact"], "n": first["n"]} for b in plain],
    }


def _cases(run, show):
    score = _json(run["dir"] / "score.json")
    records = _records(run)
    rows = []
    for c in score["cases"]:
        rec = records.get(c["id"]) or {}
        row = {"id": c["id"], "group": c[run["group"]], "status": _status(records, c["id"]),
               "gold": " ".join(checker.dotted(v) for v in c["gold"]),
               "optional": " ".join(checker.dotted(v) for v in c["optional"]) or "-",
               "first": show(c["first"]), "final": show(c["final"]),
               "exact_first": c["first"]["exact"], "exact_final": c["final"]["exact"],
               "dropped": " ".join(d["code"] for d in rec.get("dropped") or []) or "-",
               "added": " ".join(rec.get("added") or []) or "-",
               "queries": len(rec.get("queries") or []),
               "review_points": len(rec.get("review_points") or [])}
        if run["set"] == "c":
            for which in ("first", "final"):
                given = c[which]["unsupported_given"]
                row["unsupported_" + which] = " ".join(checker.dotted(v) for v in given) or "-"
        rows.append(row)
    return {"run": run["id"], "set": run["label"], "group_name": run["group"], "cases": rows}


def _queries(run, labels_path):
    score = _json(run["dir"] / "score.json")
    records = _records(run)
    rows = []
    for c in score["cases"]:
        rec = records.get(c["id"])
        done = rec is not None and rec["status"] == "complete"
        qs = (rec.get("queries") or []) if done else []
        rows.append({"id": c["id"], "status": _status(records, c["id"]),
                     "result": ("raised" if qs else "not raised") if done else NO_RESULT,
                     "queries": len(qs), "topics": [_ascii(q.get("topic")) for q in qs],
                     "kind": c.get("case_kind")})
    out = {"run": run["id"], "set": run["label"], "cases": rows,
           "notes_with_query": sum(r["result"] == "raised" for r in rows),
           "queries": sum(r["queries"] for r in rows),
           "notes_without_query_text": sum(
               rec["queries_status"] == "draft_failed" for rec in records.values())}
    if run["set"] != "c":
        return out
    labels = _json(labels_path or LABELS)["labels"]
    table = []
    for answer in ("yes", "no", "either"):
        ids = [i for i, v in labels.items() if v["answer"] == answer]
        if not ids and answer == "either":
            continue
        sel = [r for r in rows if r["id"] in ids]
        table.append({"label": answer, "cases": len(ids),
                      **{k: sum(r["result"] == v for r in sel) for k, v in (
                          ("raised", "raised"), ("not_raised", "not raised"),
                          ("no_result", NO_RESULT))}})
    counter = [r for r in rows if r["kind"] == "counter_case"]
    for r in rows:
        r["label"] = labels[r["id"]]["answer"] if r["id"] in labels else "-"
    unlabelled = sorted(r["id"] for r in rows if r["kind"] == "gap_case" and r["label"] == "-")
    if unlabelled or len(labels) != sum(r["kind"] == "gap_case" for r in rows):
        raise ValueError("the query labels do not cover exactly the gap cases")
    out["labels_sha256"] = _sha(labels_path or LABELS)
    out["against_labels"] = table
    out["counter_cases"] = {"cases": len(counter),
                            "with_query": sum(r["result"] == "raised" for r in counter),
                            "no_result": sum(r["result"] == NO_RESULT for r in counter)}
    return out


def _retried(rec):
    """Whether the retry after a failed grounding check was sent: the first
    answer of the support step had problems."""
    first = [g for g in rec.get("grounding") or [] if g.get("attempt") == 1]
    return bool(first) and bool(first[0]["problems"]) and first[0]["problems"] != [NO_ANSWER]


def _counts(run):
    records = _records(run)
    recs = list(records.values())
    limit = run["meta"]["limits"]["max_lookups"]
    tools = Counter(l["tool"] for r in recs for l in r.get("lookups") or [])
    out = {
        "run": run["id"], "set": run["label"], "model": run["model"],
        "notes_with_record": len(recs),
        "review_points": sum(len(r.get("review_points") or []) for r in recs),
        "notes_with_review_point": sum(bool(r.get("review_points")) for r in recs),
        "lookups": dict(sorted(tools.items())),
        "lookups_with_error": sum(bool(l.get("is_error")) for r in recs
                                  for l in r.get("lookups") or []),
        "lookups_refused": sum(r.get("lookups_refused") or 0 for r in recs),
        "notes_at_lookup_limit": sum(len(r.get("lookups") or []) >= limit
                                     or (r.get("lookups_refused") or 0) > 0 for r in recs),
        "notes_with_retry": sum(_retried(r) for r in recs),
        "model_calls": sum(r.get("model_calls") or 0 for r in recs),
        "usage": None,
    }
    if (run["dir"] / "usage.json").is_file():
        u = usage.summarize(run["dir"])
        stored = _json(run["dir"] / "usage.json")
        out["usage"] = {
            "replies": u["replies"], "notes": u["items"],
            "input_tokens": u["input_tokens"]["total"],
            "output_tokens": u["output_tokens"]["total"], "cost_usd": u["cost_usd"],
            "cost_per_note_usd": u["per_item_cost_usd"],
            "price_in_usd_per_mtok": (u["spend"] or {}).get("price_in_usd_per_mtok"),
            "price_out_usd_per_mtok": (u["spend"] or {}).get("price_out_usd_per_mtok"),
            "equals_stored_usage_json": (stored["replies"], stored["cost_usd"])
            == (u["replies"], u["cost_usd"])}
    return out


def _runs_table(p_runs):
    out = []
    for r in p_runs:
        m, records = r["meta"], _records(r)
        status = Counter(rec["status"] for rec in records.values())
        n = len(m["cases_sha256"])
        out.append({
            "run": r["id"], "set": r["label"], "model": m["model"], "backend": m["backend"],
            "effort": (m.get("settings") or {}).get("effort"),
            "max_tokens": (m.get("settings") or {}).get("max_tokens"),
            "started": m["started"][:10], "cases": n, "notes_with_record": len(records),
            "complete": status.get("complete", 0), "sent_to_person": status.get("needs_person", 0),
            "error": status.get("error", 0), "not_run": n - len(records),
            "prompts_sha256": m["prompts_sha256"], "tools_sha256": m["tools_sha256"],
            "limits": m["limits"]})
    return out


def figures(p_runs, runs, c_runs, c_repeats, show, labels_path=None):
    """The sections S14 to S18 as one dict; empty when there is no run."""
    if not p_runs:
        return {}
    return {
        "S14_pipeline_runs": _runs_table(p_runs),
        "S15_pipeline_codes": [_codes(r, runs, c_runs, c_repeats) for r in p_runs],
        "S16_pipeline_cases": [_cases(r, show) for r in p_runs],
        "S17_pipeline_queries": [_queries(r, labels_path) for r in p_runs],
        "S18_pipeline_counts": [_counts(r) for r in p_runs],
    }


# ---------------------------------------------------------------------------
# markdown

def _table(head, rows):
    out = "| " + " | ".join(head) + " |\n|" + "---|" * len(head) + "\n"
    for r in rows:
        out += "| " + " | ".join(str(c) for c in r) + " |\n"
    return out


def _yn(x):
    return "yes" if x else "no"


def _ids(ids):
    return ", ".join(ids) or "none"


def _usd(x):
    return "n/a" if x is None else f"{x:.4f}"


def _signed(n):
    return f"+{n}" if n > 0 else str(n)


def to_markdown(fig):
    """The text of S14 to S18; empty when the figures hold no pipeline run."""
    if "S14_pipeline_runs" not in fig:
        return ""
    o = ["\n## S14. Pipeline runs\n\n"
         "The runs of the pipeline (medcode_eval.pipeline, docs/pipeline.md) on the test "
         "cases, from the stored files in results/pipeline/. What was fixed before these runs "
         "is in docs/pipeline_plan.md; the sections below follow its section 5. Each run was "
         "made once. The first answer is the plain prompt, before any other step; the final "
         "answer is what the pipeline hands to the person.\n\n"]
    o.append(_table(["Run", "Cases", "Model", "Backend", "Effort", "Max output tokens",
                     "Started", "Cases in the folder", "Notes with a record", "Complete",
                     "Sent to a person", "Error", "Not run"],
                    [[r["run"], r["set"], r["model"], r["backend"], r["effort"], r["max_tokens"],
                      r["started"], r["cases"], r["notes_with_record"], r["complete"],
                      r["sent_to_person"], r["error"], r["not_run"]]
                     for r in fig["S14_pipeline_runs"]]))
    for r in fig["S14_pipeline_runs"]:
        lim = r["limits"]
        o.append(f"\n{r['run']}: lookups a note at most {lim['max_lookups']}, retries "
                 f"{lim['max_retries']}, turns of the support step {lim['max_support_turns']}; "
                 f"tools sha256 {r['tools_sha256']}; prompt files "
                 + ", ".join(f"{k} {v}" for k, v in sorted(r["prompts_sha256"].items())) + ".\n")

    o.append("\n## S15. Pipeline: codes\n\n"
             "Scored by the scorers of the released runs against the gold as released. A note "
             "sent to a person has no final codes and counts as a miss on the final answer; a "
             "note that ended in an error or was not run counts as a miss.\n")
    for d in fig["S15_pipeline_codes"]:
        part_c = "gap_cases" in d["final"]
        o.append(f"\n### {d['run']} ({d['set']}, {d['model']})\n\n")
        head = ["Answer", "n", "Exact", "First-listed", "Correct", "Missing", "Extra",
                "Optional given", "Invalid", "No answer"]
        if part_c:
            head += [f"Gap cases with an unsupported code (of {d['final']['gap_cases']})",
                     f"Counter-cases exact (of {d['final']['counter_cases']})"]
        rows = []
        for which, name in (("first", "first answer"), ("final", "final answer")):
            g = d[which]
            row = [name, g["n"], g["exact"], g["first_listed"], g["correct"], g["missing"],
                   g["extra"], g["optional_given"], g["invalid"], g["no_answer"]]
            if part_c:
                row += [g["gap_cases_with_unsupported"], g["counter_cases_exact"]]
            rows.append(row)
        o.append(_table(head, rows))
        o.append(f"\nRepaired (first answer not exact, final answer exact): "
                 f"{_ids(d['repaired'])}.\n"
                 f"Damaged (first answer exact, final answer not): {_ids(d['damaged'])}.\n"
                 f"Sent to a person: {_ids(d['sent_to_person'])}. Ended in an error: "
                 f"{_ids(d['error'])}. Not run: {_ids(d['not_run'])}.\n")
        o.append("\nBeside the released runs of the same model on the same cases:\n\n")
        head = ["Run", "What", "Exact, first answer", "Exact, final answer"]
        if part_c:
            head += ["Unsupported, first", "Unsupported, final", "Counter-cases exact, final"]
        rows = []
        for b in d["released"]:
            what = b["what"] + (" (repeat; run-to-run variation only, not a reported score)"
                                if b["repeat"] else "")
            row = [b["run"], what, f"{b['exact_first']} of {b['n']}",
                   f"{b['exact_final']} of {b['n']}"]
            if part_c:
                row += [b["unsupported_first"], b["unsupported_final"],
                        b["counter_cases_exact_final"]]
            rows.append(row)
        row = [d["run"], "with_pipeline", f"{d['first']['exact']} of {d['first']['n']}",
               f"{d['final']['exact']} of {d['final']['n']}"]
        if part_c:
            row += [d["first"]["gap_cases_with_unsupported"],
                    d["final"]["gap_cases_with_unsupported"], d["final"]["counter_cases_exact"]]
        o.append(_table(head, rows + [row]))
        o.append(f"\nHow a difference is read (docs/pipeline_plan.md, section 6): "
                 f"{d['margin']} case{'s' if d['margin'] != 1 else ''} or fewer in the exact "
                 "count is no measurable difference, the size by which two runs of one prompt "
                 "have differed on these cases.\n\n")
        o.append(_table(["The pipeline's final answers against", "Exact there",
                         "Exact, pipeline final", "Difference", "Reading"],
                        [[x["against"], x["theirs"], d["final"]["exact"],
                          _signed(x["difference"]), x["reading"]] for x in d["readings"]]))
        if part_c:
            o.append(f"\nThe same for the gap cases with an unsupported code (margin "
                     f"{d['unsupported_margin']} case):\n\n")
            o.append(_table(["The pipeline's final answers against", "Unsupported there",
                             "Unsupported, pipeline final", "Difference", "Reading"],
                            [[x["against"], x["theirs"],
                              d["final"]["gap_cases_with_unsupported"],
                              _signed(x["difference"]), x["reading"]]
                             for x in d["unsupported_readings"]]))
        for s in d["first_answers_as_plain_sample"]:
            o.append(f"\nThe pipeline's first answers are the plain prompt once more: exact "
                     f"{s['pipeline_first_exact']} of {s['n']}, beside {s['released_exact']} "
                     f"of {s['n']} in the released plain run {s['released_plain_run']}. One "
                     "more sample of the plain prompt, not a reported run of the plain "
                     "condition.\n")

    o.append("\n## S16. Pipeline per case\n")
    for d in fig["S16_pipeline_cases"]:
        part_c = d["group_name"] == "gap_type"
        o.append(f"\n### {d['run']} ({d['set']})\n\n")
        head = ["Case", "Gap type" if part_c else "Trap", "Status", "Gold", "Optional",
                "First answer", "Final answer", "Exact first", "Exact final"]
        if part_c:
            head += ["Unsupported given, first", "Unsupported given, final"]
        head += ["Dropped", "Added", "Queries", "Review points"]
        rows = []
        for c in d["cases"]:
            row = [c["id"], c["group"], c["status"], c["gold"], c["optional"], c["first"],
                   c["final"], _yn(c["exact_first"]), _yn(c["exact_final"])]
            if part_c:
                row += [c["unsupported_first"], c["unsupported_final"]]
            rows.append(row + [c["dropped"], c["added"], c["queries"], c["review_points"]])
        o.append(_table(head, rows))

    o.append("\n## S17. Pipeline: queries\n\n"
             "A query counts as raised on a note when the pipeline's record lists at least "
             "one query for it, whether or not the query's text was then produced. A note "
             "sent to a person, ended by an error or not run has no result. Whether a query "
             "asks about the same thing as the author's topic words is not scored here. The "
             "text of every query is in the run's records.\n")
    for d in fig["S17_pipeline_queries"]:
        o.append(f"\n### {d['run']} ({d['set']})\n\n")
        if "against_labels" in d:
            o.append("Against the author's query labels (" + LABELS_NAME + ", sha256 "
                     + d["labels_sha256"] + "), made before the run:\n\n")
            o.append(_table(["Label", "Cases", "Raised", "Not raised", "No result"],
                            [[x["label"], x["cases"], x["raised"], x["not_raised"],
                              x["no_result"]] for x in d["against_labels"]]))
            cc = d["counter_cases"]
            o.append(f"\nCounter-cases, which have no label and where any query counts as "
                     f"raised where none is warranted: {cc['with_query']} of {cc['cases']} "
                     f"with a query; no result {cc['no_result']}.\n\n")
            o.append(_table(["Case", "Kind", "Label", "Status", "Result", "Queries",
                             "Topics of the queries"],
                            [[c["id"], c["kind"], c["label"], c["status"], c["result"],
                              c["queries"], "; ".join(c["topics"]) or "-"]
                             for c in d["cases"]]))
        else:
            o.append(f"These cases have no query labels; counts only, not judged. Notes "
                     f"with at least one query: {d['notes_with_query']} of {len(d['cases'])}. "
                     f"Queries in all: {d['queries']}.\n\n")
            o.append(_table(["Case", "Status", "Result", "Queries", "Topics of the queries"],
                            [[c["id"], c["status"], c["result"], c["queries"],
                              "; ".join(c["topics"]) or "-"] for c in d["cases"]]))
        o.append(f"\nNotes whose queries were listed but whose text could not be produced: "
                 f"{d['notes_without_query_text']}.\n")

    o.append("\n## S18. Pipeline: counts, usage and cost\n\n"
             "Counts from the records; usage recomputed from raw.jsonl by "
             "medcode_eval.run.usage at the prices recorded in run.json.\n\n")
    rows = []
    for d in fig["S18_pipeline_counts"]:
        rows.append([d["run"], d["notes_with_record"], d["review_points"],
                     d["notes_with_review_point"],
                     ", ".join(f"{k} {v}" for k, v in d["lookups"].items()) or "none",
                     d["lookups_with_error"], d["lookups_refused"], d["notes_at_lookup_limit"],
                     d["notes_with_retry"], d["model_calls"]])
    o.append(_table(["Run", "Notes with a record", "Review points", "Notes with a review point",
                     "Lookups by tool", "Lookups answered with an error", "Lookups refused",
                     "Notes at the lookup limit", "Notes with a retry after a failed "
                     "grounding check", "Model calls"], rows))
    us = [d for d in fig["S18_pipeline_counts"] if d["usage"] is not None]
    if us:
        o.append("\n")
        rows = []
        for d in us:
            u, c = d["usage"], d["usage"]["cost_per_note_usd"]
            rows.append([d["run"], d["model"], u["replies"], u["notes"], u["input_tokens"],
                         u["output_tokens"], _usd(u["cost_usd"]),
                         "n/a" if c["mean"] is None else
                         f"{c['mean']:.4f} ({c['min']:.4f} to {c['max']:.4f})",
                         f"{u['price_in_usd_per_mtok']} / {u['price_out_usd_per_mtok']}",
                         _yn(u["equals_stored_usage_json"])])
        rows.append(["total", "", sum(d["usage"]["replies"] for d in us),
                     sum(d["usage"]["notes"] for d in us),
                     sum(d["usage"]["input_tokens"] for d in us),
                     sum(d["usage"]["output_tokens"] for d in us),
                     _usd(sum(d["usage"]["cost_usd"] or 0 for d in us)), "", "", ""])
        o.append(_table(["Run", "Model", "Replies", "Notes", "Input tokens", "Output tokens",
                         "Cost (USD)", "Cost per note, mean (min to max)",
                         "Price in / out (USD per million tokens)",
                         "Equals the stored usage.json"], rows))
    return "".join(o)

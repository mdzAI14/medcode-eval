"""The pipeline: a note in, diagnosis codes with their evidence out, for
ICD-10-CM FY2027 (October 1, 2026 release).

One note goes through six steps with no person in between; a person signs
off on the record at the end.

  coder      a model proposes the codes: the plain Part B prompt
             (prompts/part_b_plain.txt of medcode_eval.run), one turn. This
             is the first answer.
  rules      medcode_eval.checker checks the first answer's codes.
  support    a model reads the note, the first answer and the checker's
             findings, and decides for every code whether the note supports
             it. It may call two tools (medcode_eval.pipeline.tools: the
             code lookup and the rules checker), at most MAX_LOOKUPS calls
             per note. It answers with one JSON object: final_codes (each
             with an evidence passage from the note), dropped, queries and
             review_points (decisions that rest on the model's judgment,
             for the person who signs off).
  grounding  plain code checks that answer: its form; every code of the
             first answer is kept or dropped, not both; every evidence
             passage is in the note word for word (runs of white space
             count as one space); a replacement is among the final codes;
             the checker has no error finding on the final codes. With a
             problem the model is told what is wrong and answers again,
             MAX_RETRIES times. After that the note is "needs_person": it
             has no final codes.
  queries    when the support step listed documentation gaps, a model
             drafts one provider query for each. A query never changes the
             codes.
  record     records/<id>.json: the first and the final codes, the
             evidence, what was dropped and why, the queries, the review
             points, the grounding attempts, the tool calls and the status.

The grounding step proves that a passage is in the note. It does not prove
that the passage supports the code; that is what the person who signs off
reads the record for. Only the note text reaches the model, as in Part B:
nothing from the front matter, the spec or the gold is read here.

Output in the run directory (runs/pipeline/<run-id>/):
  run.json       code-set release, condition "with_pipeline", the data
                 folder, the sha256 of every case file, of the four prompt
                 files and of the tool definitions, the limits, the
                 checker's reference files, the backend and the spending
                 settings
  raw.jsonl      one row per model call: id, step, n (the call's number
                 within the note), the reply's text, the names and inputs
                 of its tool calls, seconds, error and the backend's reply
                 fields. Thinking blocks are not stored.
  records/       one <id>.json per finished note (see above)
  answers.jsonl  one row per finished note in the form the Part B and
                 Part C scorers read: first_answer is the coder's, and
                 final_answer the pipeline's (null for a note that needs a
                 person or had an error)

A rerun with the same run directory skips the notes that have a record and
refuses to continue when run.json would differ (only the spending cap may
differ). A note is never resumed in the middle: without a record it starts
again. With a ledger (medcode_eval.run.spend) the spending stop is checked
before every model call; a refused call ends the run there. A remote
backend needs a ledger.

Usage (from the repo root):
    venv/bin/python -m medcode_eval.pipeline --data-dir DIR --run-id RUN \
        --model M --key-env NAME --effort E --max-tokens N --price-in P \
        --price-out Q --max-usd C --ledger runs/spend/L.jsonl [--ids a,b] [--limit N]
    venv/bin/python -m medcode_eval.pipeline --run-id RUN --rederive
DIR holds cases/<id>.md (data, data/part_c or a folder of practice notes).
--rederive rewrites answers.jsonl from the records; no model is called.
Score a run with medcode_eval.part_b.score or medcode_eval.part_c.score and
--answers runs/pipeline/RUN/answers.jsonl.
"""

import argparse
import hashlib
import json
import re
import time
import urllib.error
from pathlib import Path

from medcode_eval import checker
from medcode_eval.part_a.generate import CODE_SET
from medcode_eval.pipeline import model, tools
from medcode_eval.run import part_b, runner, spend
from medcode_eval.run.runner import (RemoteAbort, _append, _relative, _sha, drop_think,
                                     same_inputs, user_message)

CONDITION = "with_pipeline"
RUNS_DIR = Path("runs") / "pipeline"
PROMPT_DIR = Path(__file__).resolve().parent / "prompts"
PROMPT_FILES = {"support": "support.txt", "retry": "support_retry.txt",
                "queries": "queries.txt"}
FIRST_PROMPT_FILE = part_b.PROMPT_FILES["plain"]
MAX_LOOKUPS = 8          # tool calls answered per note
MAX_RETRIES = 1          # second answers after a failed grounding check
MAX_SUPPORT_TURNS = 14   # model calls of the support step per note, at most
STATUSES = ("complete", "needs_person", "error")
LIMIT_TEXT = "error: the lookup limit is reached; give your answer now"
NO_FINDINGS = "none"
_TOKEN = re.compile(r"\{([a-z_]+)\}")


def load_prompts():
    """The pipeline's own templates and the first-turn template ("first")."""
    out = {k: (PROMPT_DIR / f).read_text(encoding="ascii") for k, f in PROMPT_FILES.items()}
    out["first"] = (runner.PROMPT_DIR / FIRST_PROMPT_FILE).read_text(encoding="ascii")
    return out


def fill(template, **values):
    """template with each {name} replaced by values[name], in one pass, so
    that text put in is never read as a field; without the file's trailing
    newline. Every field of the template must be given and occur once."""
    found = _TOKEN.findall(template)
    if sorted(found) != sorted(values):
        raise ValueError(f"template fields {sorted(found)} do not match {sorted(values)}")
    return _TOKEN.sub(lambda m: values[m.group(1)], template).rstrip("\n")


def one_space(text):
    return " ".join(text.split())


def in_note(passage, note):
    """True when passage is in the note word for word; runs of white space
    count as one space on both sides. An empty passage is never in it."""
    p = one_space(passage)
    return bool(p) and p in one_space(note)


def parse_object(text):
    """The last JSON object in a reply (the one that ends last), or None."""
    if not isinstance(text, str):
        return None
    text = drop_think(text)
    dec = json.JSONDecoder()
    best = None
    for i, ch in enumerate(text):
        if ch != "{":
            continue
        try:
            value, end = dec.raw_decode(text, i)
        except ValueError:
            continue
        if isinstance(value, dict) and (best is None or end > best[0]):
            best = (end, value)
    return None if best is None else best[1]


def show(code):
    """A normalised code in dotted form; a string that kept its own dot is
    shown as it is."""
    return code if "." in code else checker.dotted(code)


def _norm(code):
    try:
        return checker.normalise(code) if isinstance(code, str) else None
    except checker.UsageError:
        return None


def read_support(text):
    """(answer, problems) from the support step's reply. answer is
    {"final": [{code, evidence}], "dropped": [{code, reason, replaced_by}],
    "queries": [{topic, missing}], "review": [{topic, point}]} with
    normalised codes, or None. Every list but final_codes may be left out."""
    obj = parse_object(text)
    if obj is None:
        return None, ["the answer is not one JSON object in the form asked for"]
    problems = []
    lists = {}
    for key in ("final_codes", "dropped", "queries", "review_points"):
        value = obj.get(key, [] if key != "final_codes" else None)
        if not isinstance(value, list):
            problems.append(f"{key} must be a list")
            value = []
        lists[key] = value
    final, dropped, queries, review = [], [], [], []
    for i, e in enumerate(lists["final_codes"], start=1):
        code = _norm(e.get("code")) if isinstance(e, dict) else None
        if code is None or not isinstance(e.get("evidence"), str):
            problems.append(f"final_codes entry {i} must be an object with a code and an "
                            "evidence passage")
            continue
        final.append({"code": code, "evidence": e["evidence"]})
    for i, e in enumerate(lists["dropped"], start=1):
        code = _norm(e.get("code")) if isinstance(e, dict) else None
        by = e.get("replaced_by") if isinstance(e, dict) else None
        if code is None or (by is not None and _norm(by) is None):
            problems.append(f"dropped entry {i} must be an object with a code, a reason "
                            "and replaced_by (a code or null)")
            continue
        reason = e.get("reason")
        dropped.append({"code": code, "reason": reason if isinstance(reason, str) else "",
                        "replaced_by": None if by is None else _norm(by)})
    for i, e in enumerate(lists["queries"], start=1):
        ok = (isinstance(e, dict) and isinstance(e.get("topic"), str) and e["topic"].strip()
              and isinstance(e.get("missing"), str))
        if not ok:
            problems.append(f"queries entry {i} must be an object with a topic and what "
                            "is missing")
            continue
        queries.append({"topic": e["topic"].strip(), "missing": e["missing"].strip()})
    for i, e in enumerate(lists["review_points"], start=1):
        ok = (isinstance(e, dict) and isinstance(e.get("topic"), str) and e["topic"].strip()
              and isinstance(e.get("point"), str) and e["point"].strip())
        if not ok:
            problems.append(f"review_points entry {i} must be an object with a topic and "
                            "a point")
            continue
        review.append({"topic": e["topic"].strip(), "point": e["point"].strip()})
    if problems:
        return None, problems
    return {"final": final, "dropped": dropped, "queries": queries, "review": review}, []


def ground(answer, first, note, data):
    """Problems of a support answer against the first answer's codes
    (normalised), the note and the checker. [] when it can be used."""
    problems = []
    codes = [e["code"] for e in answer["final"]]
    gone = [e["code"] for e in answer["dropped"]]
    for c in sorted({c for c in codes if codes.count(c) > 1}):
        problems.append(f"{show(c)} is listed twice in final_codes")
    for c in dict.fromkeys(first):
        if c in codes and c in gone:
            problems.append(f"{show(c)} is in final_codes and in dropped")
        elif c not in codes and c not in gone:
            problems.append(f"{show(c)} of the first coder is neither in final_codes nor "
                            "in dropped")
    for e in answer["final"]:
        if not in_note(e["evidence"], note):
            problems.append(f"the evidence for {show(e['code'])} is not a passage of the "
                            "note, word for word")
    for e in answer["dropped"]:
        if e["replaced_by"] is not None and e["replaced_by"] not in codes:
            problems.append(f"{show(e['replaced_by'])} replaces {show(e['code'])} but is "
                            "not in final_codes")
    if codes:
        for f in checker.check(codes, data=data):
            if f["level"] == "error":
                problems.append("rules checker: " + f["message"])
    return problems


def _brief(findings):
    return [{"rule": f["rule"], "level": f["level"], "codes": [show(c) for c in f["codes"]],
             "message": f["message"]} for f in findings]


def _lookup(use, done, data):
    """(tool_result block, lookup entry or None) for one tool_use block;
    done is the number of lookups answered so far for the note."""
    name, args = use.get("name"), use.get("input")
    if done >= MAX_LOOKUPS:
        text, err, entry = LIMIT_TEXT, True, None
    else:
        text, err = tools.execute(name, args, data)
        entry = {"tool": name, "input": args, "is_error": err, "result_chars": len(text),
                 "result_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest()}
    block = {"type": "tool_result", "tool_use_id": use.get("id"), "content": text}
    if err:
        block["is_error"] = True
    return block, entry


def run_case(case, call, data, prompts):
    """One note through the steps; returns its record. call(step, messages,
    tool_defs) makes one model call and returns (row, content)."""
    note = case["note"]
    rec = {"id": case["id"], "code_set": CODE_SET, "status": "error", "error": None,
           "first_codes": None, "first_findings": [], "final_codes": None, "dropped": [],
           "added": [], "queries": [], "queries_status": "none", "review_points": [],
           "grounding": [],
           "final_findings": [], "lookups": [], "lookups_refused": 0, "stop_reasons": {}}

    def step(name, messages, tool_defs=None):
        row, content = call(name, messages, tool_defs)
        if "stop_reason" in row:
            rec["stop_reasons"][name] = row["stop_reason"]
        if row["error"] is not None:
            rec["error"] = f"{name}: {row['error']}"
        return row, content

    row, _ = step("coder", [user_message(part_b.render_first(case, {"plain": prompts["first"]}))])
    if row["error"] is not None:
        return rec
    first = part_b.parse_answer(row["raw"])
    if first is None:
        rec["status"] = "needs_person"
        rec["grounding"].append({"attempt": 0, "problems": [
            "the first answer is not a JSON list of codes"]})
        return rec
    rec["first_codes"] = [show(c) for c in first]
    findings = checker.check(first, data=data) if first else []
    rec["first_findings"] = _brief(findings)
    messages = [user_message(fill(
        prompts["support"], note=note, codes=json.dumps(rec["first_codes"]),
        findings=part_b.render_findings(findings) or NO_FINDINGS,
        max_lookups=str(MAX_LOOKUPS)))]
    answer = None
    for _turn in range(MAX_SUPPORT_TURNS):
        row, content = step("support", messages, tools.TOOLS)
        if row["error"] is not None:
            return rec
        content = content or [{"type": "text", "text": "(no reply)"}]
        uses = model.tool_uses(content)
        if uses:
            results = []
            for use in uses:
                block, entry = _lookup(use, len(rec["lookups"]), data)
                if entry is None:
                    rec["lookups_refused"] += 1
                else:
                    rec["lookups"].append(entry)
                results.append(block)
            messages += [{"role": "assistant", "content": content},
                         {"role": "user", "content": results}]
            continue
        answer, problems = read_support(row["raw"])
        if answer is not None:
            problems = ground(answer, first, note, data)
        rec["grounding"].append({"attempt": len(rec["grounding"]) + 1, "problems": problems})
        if not problems:
            break
        answer = None
        if len(rec["grounding"]) > MAX_RETRIES:
            break
        messages += [{"role": "assistant", "content": content},
                     user_message(fill(prompts["retry"],
                                       problems="\n".join("- " + p for p in problems)))]
    if answer is None:
        rec["status"] = "needs_person"
        if not rec["grounding"] or not rec["grounding"][-1]["problems"]:
            rec["grounding"].append({"attempt": len(rec["grounding"]) + 1, "problems": [
                "the support step did not give an answer within its turns"]})
        return rec
    codes = [e["code"] for e in answer["final"]]
    rec["final_codes"] = [{"code": show(e["code"]), "evidence": e["evidence"]}
                          for e in answer["final"]]
    rec["dropped"] = [{"code": show(e["code"]), "reason": e["reason"],
                       "replaced_by": None if e["replaced_by"] is None
                       else show(e["replaced_by"])} for e in answer["dropped"]]
    rec["added"] = [show(c) for c in codes if c not in first]
    rec["final_findings"] = _brief(checker.check(codes, data=data)) if codes else []
    rec["queries"] = [dict(q, question=None) for q in answer["queries"]]
    rec["review_points"] = answer["review"]
    rec["status"] = "complete"
    if rec["queries"]:
        _draft_queries(rec, note, prompts, step)
    return rec


def _draft_queries(rec, note, prompts, step):
    topics = "\n".join(f"{i}. {q['topic']}: {q['missing']}"
                       for i, q in enumerate(rec["queries"], start=1))
    row, _ = step("queries", [user_message(fill(prompts["queries"], note=note, topics=topics))])
    rec["queries_status"] = "draft_failed"
    if row["error"] is not None:
        rec["error"] = None   # the codes stand; only the drafts are missing
        return
    obj = parse_object(row["raw"]) or {}
    drafts = obj.get("queries")
    if (isinstance(drafts, list) and len(drafts) == len(rec["queries"])
            and all(isinstance(d, dict) and isinstance(d.get("question"), str)
                    and d["question"].strip() for d in drafts)):
        for q, d in zip(rec["queries"], drafts):
            q["question"] = d["question"].strip()
        rec["queries_status"] = "drafted"


def _meta(data_dir, cases, backend, data, ledger):
    prompt_sha = {FIRST_PROMPT_FILE: _sha(runner.PROMPT_DIR / FIRST_PROMPT_FILE)}
    prompt_sha.update({f: _sha(PROMPT_DIR / f) for f in PROMPT_FILES.values()})
    meta = {
        "code_set": CODE_SET,
        "part": "pipeline",
        "condition": CONDITION,
        "data_dir": _relative(data_dir),
        "cases_sha256": {c["id"]: _sha(c["path"]) for c in cases},
        "prompts_sha256": prompt_sha,
        "tools_sha256": hashlib.sha256(
            json.dumps(tools.TOOLS, sort_keys=True).encode("utf-8")).hexdigest(),
        "limits": {"max_lookups": MAX_LOOKUPS, "max_retries": MAX_RETRIES,
                   "max_support_turns": MAX_SUPPORT_TURNS},
        "checker": {"order_file": data.order_file, "tabular_file": data.tabular_file,
                    "tabular_version": data.tree.version},
        **backend.describe(),
    }
    if ledger is not None:
        meta["spend"] = ledger.describe(_relative(ledger.path))
    return meta


def run(data_dir, run_dir, backend, ids=None, limit=None, log=None, checker_data=None,
        ledger=None):
    """Run the notes (all, or those in ids) that have no record yet.

    limit caps the number of notes run in this call. Returns that number.
    ledger: the spending stop; a remote backend needs one.
    """
    if ledger is None and getattr(backend, "name", None) == "remote":
        raise ValueError("a remote run needs a ledger (the spending stop)")
    data = checker_data or checker.default_data()
    run_dir = Path(run_dir)
    cases = part_b.load_cases(data_dir)
    meta = _meta(data_dir, cases, backend, data, ledger)
    if ids is not None:
        known = {c["id"] for c in cases}
        unknown = [i for i in ids if i not in known]
        if unknown:
            raise ValueError(f"ids not in the cases folder: {unknown}")
        cases = [c for c in cases if c["id"] in set(ids)]
    prompts = load_prompts()
    run_dir.mkdir(parents=True, exist_ok=True)
    meta_path = run_dir / "run.json"
    if meta_path.exists():
        old = json.loads(meta_path.read_text(encoding="utf-8"))
        old.pop("started", None)
        if not same_inputs(old, meta):
            diff = sorted(k for k in set(old) | set(meta) if old.get(k) != meta.get(k))
            raise ValueError(f"run directory was made with other inputs: {diff}")
    else:
        meta_path.write_text(json.dumps({**meta, "started": time.strftime(
            "%Y-%m-%dT%H:%M:%S%z")}, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    records = run_dir / "records"
    records.mkdir(exist_ok=True)
    raw_path = run_dir / "raw.jsonl"
    tried = 0
    for case in cases:
        rec_path = records / f"{case['id']}.json"
        if rec_path.exists():
            continue
        if limit is not None and tried >= limit:
            break
        calls = []

        def call(step, messages, tool_defs=None, case_id=case["id"], calls=calls):
            chars = model.request_chars(messages, tool_defs)
            if ledger is not None:
                ledger.check(chars, backend.max_tokens)   # may raise SpendStop
            n = len(calls) + 1
            calls.append(step)
            start = time.monotonic()
            row = {"id": case_id, "step": step, "n": n, "raw": None, "error": None,
                   "tool_calls": []}
            content = []
            try:
                out = backend.call(messages, tool_defs)
                content = out.get("content") or []
                row.update({k: v for k, v in out.items() if k != "content"})
                row["tool_calls"] = [{"name": u.get("name"), "input": u.get("input")}
                                     for u in model.tool_uses(content)]
            except (OSError, urllib.error.URLError, ValueError, TimeoutError) as exc:
                row["error"] = f"{type(exc).__name__}: {exc}"
            row["seconds"] = round(time.monotonic() - start, 3)
            spend.after(ledger, case_id, n, row, chars)
            _append(raw_path, row)
            if log:
                log(f"{case_id} {step} {n} {row['seconds']:.1f}s"
                    + (f" error {row['error']}" if row["error"] else ""))
            return row, content

        try:
            record = run_case(case, call, data, prompts)
        except spend.SpendStop as exc:
            if log:
                log(str(exc))
            break
        except RemoteAbort:
            write_answers(run_dir)
            raise
        record["model_calls"] = len(calls)
        rec_path.write_text(json.dumps(record, sort_keys=True, indent=2) + "\n",
                            encoding="utf-8")
        tried += 1
    write_answers(run_dir)
    return tried


def write_answers(run_dir):
    """Rewrite answers.jsonl from the records, in id order."""
    run_dir = Path(run_dir)
    rows = []
    for p in sorted((run_dir / "records").glob("*.json")):
        rec = json.loads(p.read_text(encoding="utf-8"))
        first = rec["first_codes"]
        final = rec["final_codes"]
        first = None if first is None else [checker.normalise(c) for c in first]
        final = None if final is None else [checker.normalise(e["code"]) for e in final]
        rows.append({"id": rec["id"], "first_answer": first, "first_valid": first is not None,
                     "final_answer": final, "final_valid": final is not None,
                     "second_turn": first is not None, "error": rec["error"],
                     "status": rec["status"], "stop_reasons": rec["stop_reasons"]})
    with open(run_dir / "answers.jsonl", "w", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row, sort_keys=True) + "\n")


def main(argv=None):
    ap = argparse.ArgumentParser(
        prog="python -m medcode_eval.pipeline",
        description="Run notes through the pipeline (ICD-10-CM FY2027): codes, their "
                    "evidence in the note, provider queries and a record per note.")
    ap.add_argument("--data-dir", help="folder with cases/<id>.md")
    ap.add_argument("--run-id", required=True, help="output folder under runs/pipeline/")
    ap.add_argument("--rederive", action="store_true",
                    help="only rewrite answers.jsonl from the records; no model call")
    ap.add_argument("--backend", choices=("remote",), default="remote")
    ap.add_argument("--model")
    ap.add_argument("--key-env", help="NAME of the key variable in the repo's .env")
    ap.add_argument("--effort", help="output_config.effort")
    ap.add_argument("--max-tokens", type=int, help="max_tokens per request")
    ap.add_argument("--price-in", type=float, help="USD per million input tokens")
    ap.add_argument("--price-out", type=float, help="USD per million output tokens")
    ap.add_argument("--max-usd", type=float, help="spending cap over the ledger")
    ap.add_argument("--ledger", help="JSONL ledger under runs/spend/")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--ids", help="comma-separated case ids")
    args = ap.parse_args(argv)
    if not re.fullmatch(r"[A-Za-z0-9._-]+", args.run_id):
        ap.error("run id: letters, digits, '.', '_' and '-' only")
    rel = RUNS_DIR / args.run_id
    run_dir = runner.REPO_ROOT / rel
    if args.rederive:
        if not (run_dir / "records").is_dir():
            ap.error(f"no records in {rel}")
        write_answers(run_dir)
        print(f"rewrote {rel / 'answers.jsonl'}")
        return
    if not args.data_dir or not args.model:
        ap.error("--data-dir and --model are required unless --rederive is given")
    data_dir = Path(args.data_dir)
    data_dir = data_dir if data_dir.is_absolute() else runner.REPO_ROOT / data_dir
    ledger = runner._ledger(ap, args)
    backend = model.ToolBackend(args.model, args.key_env, effort=args.effort,
                                max_tokens=args.max_tokens)
    ids = args.ids.split(",") if args.ids else None
    try:
        n = run(data_dir, run_dir, backend, ids=ids, limit=args.limit, log=print,
                ledger=ledger)
    except RemoteAbort as exc:
        print(f"run aborted: {exc}")
        raise SystemExit(2)
    except (ValueError, OSError) as exc:
        ap.error(str(exc))
    print(f"notes run {n}")
    runner._end(ledger)

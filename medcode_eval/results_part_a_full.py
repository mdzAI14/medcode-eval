"""Part A full: its part of the reported results.
Code set: ICD-10-CM FY2027 (October 1, 2026 release).

medcode_eval.results calls this module; it is not run by itself. It reads
only results/part_a_full/ (byte-for-byte copies of what a run of the Part A
runner on data/part_a/probes_full.jsonl wrote, with the score and usage
files made from them), the probe files, the lite run of the same model that
medcode_eval.results passes in, the tabular file's chapter ranges and
docs/part_a_full_plan.md. Never runs/, no network and no model call.
Standard library only.

A run: every folder in results/part_a_full/ is a reported run. Its run.json
names data/part_a/probes_full.jsonl as its probe file; anything else raises
ValueError. A results folder without part_a_full/ has no such run, and then
RESULTS.md and results.json are what they are without this module.

The checks (the results module prints them with its own):
    1  responses.jsonl is reproduced from raw.jsonl with the reader the
       responses record
    2  score.json and score.md are reproduced with medcode_eval.part_a.score
    5  the run is what docs/part_a_full_plan.md fixed before it: its id is
       named there; run.json records the plan's probe file and sha256, the
       three prompt hashes, the model, effort, output limit and backend, the
       cap and the ledger, and no prompt suffix; every response records the
       plan's reader

The sections S19 to S22 follow docs/part_a_full_plan.md, section 4.
"""

import hashlib
import json
import math
import re
import shutil
from pathlib import Path

from medcode_eval import tabular
from medcode_eval.part_a import score as part_a_score
from medcode_eval.part_a.generate import REPO_ROOT
from medcode_eval.part_a.score import _norm_answer, load_jsonl, parse_response
from medcode_eval.run import runner, usage

PART = "part_a_full"
KIND = "a_full"
PROBES_FILE = "data/part_a/probes_full.jsonl"
LITE_FILE = "data/part_a/probes_lite.jsonl"
PLAN = REPO_ROOT / "docs" / "part_a_full_plan.md"
TABULAR = REPO_ROOT / "refdata" / "icd10cm_fy2027" / "icd10cm_tabular_2027.xml"
TYPES = part_a_score.TYPES
SMALL = 30
Z95 = 1.959963984540054

_ROW = re.compile(r"^\| (\w+) \| `([^`]+)` \| `([0-9a-f]{64})` \|$", re.M)


def _json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


# ---------------------------------------------------------------------------
# runs

def load_runs(results_dir):
    """The runs under results/part_a_full/, by id."""
    base = Path(results_dir) / PART
    if not base.is_dir():
        return []
    runs = []
    for d in sorted(base.iterdir()):
        if not d.is_dir():
            continue
        meta = _json(d / "run.json")
        if meta.get("probes_file") != PROBES_FILE:
            raise ValueError(f"{d.name}: run.json names the probe file "
                             f"{meta.get('probes_file')!r}; a run in {PART}/ needs {PROBES_FILE}")
        runs.append({"id": d.name, "part": PART, "dir": d, "meta": meta, "kind": KIND,
                     "model": meta["model"]})
    return runs


def probes(meta, repo_root=None):
    """The probes run.json names, refused when their sha256 differs."""
    path = Path(repo_root or REPO_ROOT) / meta["probes_file"]
    if _sha(path) != meta["probes_sha256"]:
        raise ValueError(f"{meta['probes_file']} differs from the run's probes_sha256")
    return load_jsonl(path)


def _readers(run_dir):
    return sorted({r.get("reader") for r in load_jsonl(Path(run_dir) / "responses.jsonl")},
                  key=str)


# ---------------------------------------------------------------------------
# checks

def check_reading(run, tmp, repo_root=None):
    """Check 1: responses.jsonl from raw.jsonl."""
    readers = _readers(run["dir"])
    if len(readers) != 1:
        return f"responses.jsonl records readers {readers}"
    t = Path(tmp) / run["id"]
    t.mkdir()
    for n in ("run.json", "raw.jsonl"):
        shutil.copyfile(run["dir"] / n, t / n)
    runner.write_responses(t, readers[0], probes(run["meta"], repo_root))
    same = (t / "responses.jsonl").read_bytes() == (run["dir"] / "responses.jsonl").read_bytes()
    return None if same else "responses.jsonl differs"


def check_score(run, tmp, repo_root=None):
    """Check 2: score.json and score.md from the probes and responses."""
    t = Path(tmp) / (run["id"] + "-score")
    t.mkdir()
    probes(run["meta"], repo_root)  # the sha256 check
    part_a_score.main(["--probes", str(Path(repo_root or REPO_ROOT) / run["meta"]["probes_file"]),
                       "--responses", str(run["dir"] / "responses.jsonl"),
                       "--out-json", str(t / "score.json"),
                       "--out-md", str(t / "score.md")])
    bad = [n for n in ("score.json", "score.md")
           if (t / n).read_bytes() != (run["dir"] / n).read_bytes()]
    return f"{' and '.join(bad)} differ" if bad else None


def _one(pattern, text, what):
    found = re.findall(pattern, text)
    if len(found) != 1:
        raise ValueError(f"the plan states {what} {len(found)} times, not once")
    return found[0]


def parse_plan(text):
    """What docs/part_a_full_plan.md fixes, as values. ValueError when a
    value is not there exactly once."""
    flat = " ".join(text.split())
    rows = _ROW.findall(text)
    prompts = {Path(path).name: sha for t, path, sha in rows if t in TYPES}
    if sorted(t for t, _, _ in rows) != sorted(TYPES) or len(prompts) != len(TYPES):
        raise ValueError("the plan's table does not have one prompt file for each probe type")
    probe = _one(r"Probe file: `([^`]+)`, sha256 `([0-9a-f]{64})`", flat, "the probe file")
    model = _one(r"Model: (\S+), effort (\w+), at most (\d+) output tokens a request, answer "
                 r"reader (\d), backend (\w+)\.", flat, "the model and its settings")
    cap = _one(r"Spending cap: ([0-9.]+) USD on the ledger `([^`]+)`", flat, "the cap")
    return {
        "run_ids": re.findall(r"`(p[0-9]+-a-full-[a-z0-9-]+)`", flat),
        "probes_file": probe[0], "probes_sha256": probe[1], "prompts_sha256": prompts,
        "model": model[0], "effort": model[1], "max_tokens": int(model[2]),
        "reader": int(model[3]), "backend": model[4],
        "max_usd": float(cap[0]), "ledger": cap[1],
    }


def check_plan(run, plan_path=None):
    """Check 5: the run is what the plan fixed before it. None, or the
    problems in one line."""
    plan = parse_plan(Path(plan_path or PLAN).read_text(encoding="ascii"))
    meta = run["meta"]
    settings = meta.get("settings") or {}
    spend = meta.get("spend") or {}
    bad = []
    if run["id"] not in plan["run_ids"]:
        bad.append("the plan does not name this run id")
    if (meta.get("probes_file"), meta.get("probes_sha256")) != (plan["probes_file"],
                                                                plan["probes_sha256"]):
        bad.append("the recorded probe file is not the plan's")
    if meta.get("prompts_sha256") != plan["prompts_sha256"]:
        bad.append("the recorded prompt hashes are not the plan's")
    if (meta.get("model"), settings.get("effort"), settings.get("max_tokens"),
            meta.get("backend")) != (plan["model"], plan["effort"], plan["max_tokens"],
                                     plan["backend"]):
        bad.append("the recorded model or settings are not the plan's")
    if (spend.get("max_usd"), spend.get("ledger")) != (plan["max_usd"], plan["ledger"]):
        bad.append("the recorded cap or ledger is not the plan's")
    if meta.get("prompt_suffix", "") != "":
        bad.append("the run had a prompt suffix")
    if _readers(run["dir"]) != [plan["reader"]]:
        bad.append("the responses do not all record the plan's reader")
    return "; ".join(bad) or None


# ---------------------------------------------------------------------------
# figures

def wilson(correct, n):
    """The 95% Wilson interval of correct/n, or (None, None) when n is 0."""
    if not n:
        return None, None
    p = correct / n
    d = 1 + Z95 * Z95 / n
    mid = (p + Z95 * Z95 / (2 * n)) / d
    half = Z95 * math.sqrt(p * (1 - p) / n + Z95 * Z95 / (4 * n * n)) / d
    return round(max(0.0, mid - half), 4), round(min(1.0, mid + half), 4)


def _acc(g):
    lo, hi = wilson(g["correct"], g["n"])
    return {"n": g["n"], "correct": g["correct"],
            "accuracy": None if not g["n"] else round(g["correct"] / g["n"], 4),
            "wilson_low": lo, "wilson_high": hi,
            "invalid": g["invalid"], "missing": g["missing"]}


def _graded(meta, run_dir, repo_root=None):
    """{probe id: (probe, read value or None, correct)} for every probe."""
    given = {r["id"]: r.get("response") for r in load_jsonl(Path(run_dir) / "responses.jsonl")}
    out = {}
    for p in probes(meta, repo_root):
        v = parse_response(p, given[p["id"]]) if p["id"] in given else None
        out[p["id"]] = (p, v, v is not None and v == _norm_answer(p["type"], p["answer"]))
    return out


def lite_partner(run, runs):
    """The reported lite run of the same model and reader, or None."""
    reader = _readers(run["dir"])
    found = [r for r in runs if r["kind"] == "a_lite" and r["model"] == run["model"]
             and _readers(r["dir"]) == reader]
    return sorted(found, key=lambda r: r["id"])[0] if found else None


def _s19(run, lite):
    m, s = run["meta"], _json(run["dir"] / "score.json")
    u = usage.summarize(run["dir"])
    stored = _json(run["dir"] / "usage.json")
    settings = m.get("settings") or {}
    return {"run": run["id"], "model": m["model"], "backend": m["backend"],
            "effort": settings.get("effort"), "max_tokens": settings.get("max_tokens"),
            "reader": s["reader"], "started": m["started"][:10], "probes": s["n_probes"],
            "responses": s["n_responses"], "missing": s["overall"]["missing"],
            "invalid": s["overall"]["invalid"], "replies": u["replies"],
            "cost_usd": u["cost_usd"],
            "cost_per_reply_usd": None if not u["replies"] else u["cost_usd"] / u["replies"],
            "equals_stored_usage_json": (stored["replies"], stored["cost_usd"])
            == (u["replies"], u["cost_usd"]),
            "lite_run": lite["id"] if lite else None}


def _s20(run, lite):
    s = _json(run["dir"] / "score.json")
    ls = _json(lite["dir"] / "score.json") if lite else None
    return {"run": run["id"], "lite_run": lite["id"] if lite else None,
            "overall": _acc(s["overall"]),
            "by_type": {t: _acc(g) for t, g in s["by_type"].items()},
            "lite_overall": _acc(ls["overall"]) if ls else None,
            "lite_by_type": {t: _acc(g) for t, g in ls["by_type"].items()} if ls else None,
            "status_table": s["status_table"],
            "by_kind": {k: {"n": g["n"], "correct": g["correct"]}
                        for k, g in s["by_kind"].items()}}


def chapter_ranges(path=None):
    """{chapter number as a string: "first-last"} from the tabular file."""
    return {str(c.number): f"{c.first}-{c.last}"
            for c in tabular.load_chapters(path or TABULAR)}


def _s21(run, ranges, repo_root=None):
    graded = _graded(run["meta"], run["dir"], repo_root)
    rows = {}
    for p, _, ok in graded.values():
        key = part_a_score._chapter_key(p["chapter"])
        r = rows.setdefault(key, {t: {"n": 0, "correct": 0} for t in TYPES})
        r[p["type"]]["n"] += 1
        r[p["type"]]["correct"] += ok
    out = []
    for key in sorted(rows, key=part_a_score._chapter_sort):
        r = rows[key]
        n = sum(v["n"] for v in r.values())
        c = sum(v["correct"] for v in r.values())
        out.append({"chapter": key, "range": ranges.get(key, "none"),
                    "by_type": r, "n": n, "correct": c, "small": n < SMALL})
    return {"run": run["id"], "chapters": out}


def _s22(run, lite, repo_root=None):
    if lite is None:
        return {"run": run["id"], "lite_run": None}
    full = _graded(run["meta"], run["dir"], repo_root)
    part = _graded(lite["meta"], lite["dir"], repo_root)
    ids = [i for i in part if i in full]

    def counts(sel):
        return {"n": len(sel),
                "same_reading": sum(part[i][1] == full[i][1] for i in sel),
                "correct_both": sum(part[i][2] and full[i][2] for i in sel),
                "lite_only": sum(part[i][2] and not full[i][2] for i in sel),
                "full_only": sum(full[i][2] and not part[i][2] for i in sel),
                "neither": sum(not part[i][2] and not full[i][2] for i in sel)}
    return {"run": run["id"], "lite_run": lite["id"], "all": counts(ids),
            "by_type": {t: counts([i for i in ids if part[i][0]["type"] == t])
                        for t in TYPES},
            "differ": [i for i in ids if part[i][2] != full[i][2]]}


def figures(f_runs, runs, repo_root=None, ranges=None):
    """The sections S19 to S22 as one dict; empty when there is no run."""
    if not f_runs:
        return {}
    ranges = ranges if ranges is not None else chapter_ranges()
    lites = {r["id"]: lite_partner(r, runs) for r in f_runs}
    return {
        "S19_part_a_full_runs": [_s19(r, lites[r["id"]]) for r in f_runs],
        "S20_part_a_full_types": [_s20(r, lites[r["id"]]) for r in f_runs],
        "S21_part_a_full_chapters": [_s21(r, ranges, repo_root) for r in f_runs],
        "S22_part_a_full_lite_again": [_s22(r, lites[r["id"]], repo_root) for r in f_runs],
    }


# ---------------------------------------------------------------------------
# markdown

def _table(head, rows):
    out = "| " + " | ".join(head) + " |\n|" + "---|" * len(head) + "\n"
    for r in rows:
        out += "| " + " | ".join(str(c) for c in r) + " |\n"
    return out


def _f4(x):
    return "n/a" if x is None else f"{x:.4f}"


def _ci(a):
    return "n/a" if a is None or a["wilson_low"] is None else \
        f"{a['wilson_low']:.4f} to {a['wilson_high']:.4f}"


def _row(label, a):
    if a is None:
        return [label, "", "", "", "", "", ""]
    return [label, a["n"], a["correct"], _f4(a["accuracy"]), _ci(a), a["invalid"], a["missing"]]


def to_markdown(fig):
    """The text of S19 to S22; empty when the figures hold no Part A full run."""
    if "S19_part_a_full_runs" not in fig:
        return ""
    o = ["\n## S19. Part A full: the run\n\n"
         "The full set of Part A (data/part_a/probes_full.jsonl, 1,501 probes on the stable "
         "codes of the code set) put once to one model, from the stored files in "
         "results/part_a_full/. What was fixed before the run is in docs/part_a_full_plan.md; "
         "the sections below follow its section 4. Cost recomputed from raw.jsonl by "
         "medcode_eval.run.usage at the prices recorded in run.json.\n\n"]
    o.append(_table(["Run", "Model", "Backend", "Effort", "Max output tokens", "Reader",
                     "Started", "Probes", "Responses", "Missing", "Invalid", "Replies",
                     "Cost (USD)", "Cost a reply (USD)", "Equals the stored usage.json",
                     "Lite run beside it"],
                    [[r["run"], r["model"], r["backend"], r["effort"], r["max_tokens"],
                      r["reader"], r["started"], r["probes"], r["responses"], r["missing"],
                      r["invalid"], r["replies"], _f4(r["cost_usd"]),
                      _f4(r["cost_per_reply_usd"]), "yes" if r["equals_stored_usage_json"]
                      else "no", r["lite_run"] or "none"]
                     for r in fig["S19_part_a_full_runs"]]))

    o.append("\n## S20. Part A full: accuracy by probe type\n\n"
             "Correct of n with the 95% Wilson interval of the accuracy, beside the reported "
             "lite run of the same model and reader (its 151 probes are a part of the full "
             "set). The intervals describe one run on these probes; they are not a test.\n")
    for d in fig["S20_part_a_full_types"]:
        o.append(f"\n### {d['run']}\n\n")
        head = ["Run and group", "n", "Correct", "Accuracy", "95% Wilson interval",
                "Invalid", "Missing"]
        rows = [_row("full, overall", d["overall"])]
        rows += [_row(f"full, {t}", a) for t, a in d["by_type"].items()]
        if d["lite_run"]:
            rows.append(_row(f"lite ({d['lite_run']}), overall", d["lite_overall"]))
            rows += [_row(f"lite, {t}", a) for t, a in d["lite_by_type"].items()]
        o.append(_table(head, rows))
        cols = part_a_score.STATUS_COLUMNS
        o.append("\nStatus probes of the full run, answer by response:\n\n")
        o.append(_table(["Answer \\ response"] + list(cols),
                        [[a] + [row[c] for c in cols] for a, row in d["status_table"].items()]))
        o.append("\nnot_a_code probes of the full run by kind (how the string was made):\n\n")
        o.append(_table(["Kind", "n", "Correct"],
                        [[k, g["n"], g["correct"]] for k, g in d["by_kind"].items()]))

    o.append("\n## S21. Part A full: by chapter\n\n"
             f"Correct of n for each probe type and in all. A chapter with fewer than {SMALL} "
             "probes in all is marked small; no figure of one type in one chapter is read on "
             "its own.\n")
    for d in fig["S21_part_a_full_chapters"]:
        o.append(f"\n### {d['run']}\n\n")
        o.append(_table(["Chapter", "Codes", "Code to description", "Description to code",
                         "Status", "In all", "Accuracy", "Small"],
                        [[c["chapter"], c["range"]]
                         + [f"{c['by_type'][t]['correct']} of {c['by_type'][t]['n']}"
                            for t in TYPES]
                         + [f"{c['correct']} of {c['n']}",
                            _f4(c["correct"] / c["n"] if c["n"] else None),
                            "small" if c["small"] else ""]
                         for c in d["chapters"]]))

    o.append("\n## S22. Part A full: the lite probes asked again\n\n"
             "The probes of the lite set, read in the lite run and in the full run of the same "
             "model and reader. \"Same reading\" counts the probes on which the two runs gave "
             "the same answer after normalisation (two invalid answers count as the same). "
             "This shows run-to-run variation; it is not a score.\n")
    for d in fig["S22_part_a_full_lite_again"]:
        o.append(f"\n### {d['run']}\n\n")
        if d["lite_run"] is None:
            o.append("No reported lite run of the same model and reader.\n")
            continue
        o.append(f"Lite run: {d['lite_run']}.\n\n")
        o.append(_table(["Probes", "n", "Same reading", "Correct in both", "Lite run only",
                         "Full run only", "Neither"],
                        [[g, c["n"], c["same_reading"], c["correct_both"], c["lite_only"],
                          c["full_only"], c["neither"]]
                         for g, c in [("all", d["all"])] + list(d["by_type"].items())]))
        o.append("\nProbes right in one run and wrong in the other: "
                 + (", ".join(d["differ"]) or "none") + ".\n")
    return "".join(o)

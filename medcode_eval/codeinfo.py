"""Code lookup for ICD-10-CM FY2027 (October 1, 2026 release): what the
reference files say about a code.

Usage (from the repo root):
    venv/bin/python -m medcode_eval.codeinfo CODE [CODE ...]

Codes are looked up one by one; their order carries no meaning. Dotted or
undotted, any case. stdout is one JSON object: the code-set release and
one entry per code. Exit 0 when the lookup ran (a code that is not in the
code set is an answer, not a failure), 2 for a usage or setup problem.

Each entry has the code as given and as normalised, and whether it is in
the order file. For a stored code: its dotted form, its billable flag and
its long description; the 7th-character definition in scope and what the
code's own 7th character means; its child codes in the tabular list; and
every note above it, on its nearest diag, that diag's ancestors, its
section and its chapter, grouped by kind, in file order and in full. For a
code that is not stored: the longest stored prefix, and no notes.

It reports what the files say. Whether a note applies to an encounter is
not decided here. Code facts come from refdata/icd10cm_fy2027/ only, read
through medcode_eval.checker's loader.

A section and a chapter carry their id and, when titles are asked for, their
title as the tabular file gives it (its <desc>, range included). The command
line and the MCP tool ask for them. report() and info() leave them null by
default, because the pipeline's code_info tool (medcode_eval.pipeline.tools)
calls report() without the argument and its replies are kept exactly as they
were when its run was made (docs/pipeline_plan.md, section 10).
"""

import argparse
import json
import sys
from pathlib import Path

from medcode_eval import tabular
from medcode_eval.checker import (CODE_SET, REPO_ROOT, SetupError, UsageError, _owners,
                                  default_data, dotted, load, normalise)

KEYS = ("given", "normalised", "in_code_set", "code", "billable", "title",
        "longest_stored_prefix", "seventh_character", "children", "scope")


def _notes(data, owner):
    """{kind: [text, ...]} for one owner, kinds and texts in file order."""
    out = {}
    for n in data.notes_by_owner.get(owner, []):
        out.setdefault(n.kind, []).append(n.text)
    return out


def _scope(data, code, titles):
    out = []
    for owner_type, owner in _owners(code, data.tree):
        d = data.tree.diags[owner] if owner_type == "diag" else None
        if d:
            title = d.desc
        else:
            title = data.tree.titles.get((owner_type, owner)) if titles else None
        out.append({"type": owner_type, "id": d.name if d else owner, "title": title,
                    "notes": _notes(data, (owner_type, owner))})
    return out


def _seventh(data, code):
    src = tabular.seven_chr_source(code, data.tree)
    if src is None:
        return None
    own = None
    if len(code) == 7 and code not in data.tree.diags:
        own = next(({"char": c, "text": t} for c, t in src.seven_chr if c == code[6]), None)
    return {"defined_at": src.name,
            "characters": [{"char": c, "text": t} for c, t in src.seven_chr],
            "this_code": own}


def _children(data, code):
    d = data.tree.diags.get(code)
    out = []
    for c in (d.children if d else ()):
        kid, rec = data.tree.diags[c], data.records.get(c)
        out.append({"code": kid.name, "title": kid.desc,
                    "billable": rec.billable if rec else None})
    return out


def info(code, data=None, titles=False):
    """One entry: what the files say about one code. titles: give the
    titles of its section and chapter (null when False)."""
    data = data or default_data()
    norm = normalise(code)
    rec = data.records.get(norm)
    entry = dict.fromkeys(KEYS)
    entry.update(given=code, normalised=norm, in_code_set=rec is not None,
                 children=[], scope=[])
    if rec is None:
        prefix = next((norm[:n] for n in range(len(norm) - 1, 2, -1)
                       if norm[:n] in data.records), None)
        if prefix is not None:
            p = data.records[prefix]
            entry["longest_stored_prefix"] = {"code": dotted(prefix), "billable": p.billable,
                                              "title": p.long}
        return entry
    entry.update(code=dotted(norm), billable=rec.billable, title=rec.long,
                 seventh_character=_seventh(data, norm), children=_children(data, norm),
                 scope=_scope(data, norm, titles))
    return entry


def report(codes, data=None, titles=False):
    """The CLI's JSON object: one entry per code, in the order given.
    The CLI and the MCP tool pass titles=True."""
    data = data or default_data()
    return {"code_set": CODE_SET, "tabular_version": data.tree.version,
            "codes": [info(c, data=data, titles=titles) for c in codes]}


def main(argv=None, data=None, root=REPO_ROOT, paths=None):
    ap = argparse.ArgumentParser(prog="python -m medcode_eval.codeinfo",
                                 description="Look up ICD-10-CM codes in the reference files.")
    ap.add_argument("codes", nargs="+", metavar="CODE")
    try:
        args = ap.parse_args(argv)
    except SystemExit as exc:
        return 2 if exc.code else 0
    try:
        for c in args.codes:  # an empty code fails before the files are loaded
            normalise(c)
        if data is None:
            data = load(root, paths) if (paths or Path(root) != REPO_ROOT) else default_data()
        doc = report(args.codes, data=data, titles=True)
    except (UsageError, SetupError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(doc, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())

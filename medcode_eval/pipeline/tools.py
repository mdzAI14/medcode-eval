"""The two tools the pipeline's support step may call, for
ICD-10-CM FY2027 (October 1, 2026 release).

Both are the package's own functions on the reference files in
refdata/icd10cm_fy2027/: code_info is medcode_eval.codeinfo.report and
check_codes is medcode_eval.checker.report, the same objects their command
lines print. They read the files of the code set, not the note: neither
says whether a code is supported by the documentation.

execute() never raises for a bad call: it returns an error text and True,
which the pipeline gives back to the model as the tool's result.
"""

import json

from medcode_eval import checker, codeinfo

MAX_CODES = 10

TOOLS = [
    {"name": "code_info",
     "description": (
         "Look up ICD-10-CM FY2027 (October 1, 2026 release) codes in the reference "
         "files. For each code: whether it is in the code set, whether it is billable, "
         "its title, the 7th-character definition in scope, its child codes, and every "
         "note above it (includes, excludes1, excludes2, code first, use additional "
         "code, code also) by level. A code that is not in the code set gets its "
         "longest stored prefix. It reports what the files say, not whether a note "
         "applies to this encounter."),
     "input_schema": {
         "type": "object",
         "properties": {"codes": {
             "type": "array", "items": {"type": "string"}, "minItems": 1,
             "maxItems": MAX_CODES,
             "description": "1 to 10 codes, dotted or undotted."}},
         "required": ["codes"]}},
    {"name": "check_codes",
     "description": (
         "Run the rules checker on ICD-10-CM FY2027 (October 1, 2026 release) codes in "
         "reporting order, first-listed code first. Findings: a code that is not in "
         "the code set, a header that is not billable, a manifestation code listed "
         "first (errors); an excludes1 pair, a code-first order (review: the note in "
         "the code set may or may not apply). It reads codes, not the medical record."),
     "input_schema": {
         "type": "object",
         "properties": {"codes": {
             "type": "array", "items": {"type": "string"}, "minItems": 1,
             "description": "The codes in reporting order, dotted or undotted."}},
         "required": ["codes"]}},
]
NAMES = tuple(t["name"] for t in TOOLS)


def _codes(args, limit):
    codes = args.get("codes") if isinstance(args, dict) else None
    ok = (isinstance(codes, list) and codes and all(isinstance(c, str) for c in codes)
          and (limit is None or len(codes) <= limit))
    return codes if ok else None


def execute(name, args, data=None):
    """(result text, is_error) for one tool call."""
    try:
        if name == "code_info":
            codes = _codes(args, MAX_CODES)
            if codes is None:
                return f"error: codes must be a list of 1 to {MAX_CODES} strings", True
            doc = codeinfo.report(codes, data=data)
        elif name == "check_codes":
            codes = _codes(args, None)
            if codes is None:
                return "error: codes must be a non-empty list of strings", True
            doc = checker.report(codes, data=data)
        else:
            return f"error: unknown tool {name!r}", True
    except checker.UsageError as exc:
        return f"error: {exc}", True
    return json.dumps(doc, separators=(",", ":")), False

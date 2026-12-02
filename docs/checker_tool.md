# The rules checker as a tool

Code set: ICD-10-CM FY2027 (October 1, 2026 release).

The checker (`medcode_eval.checker`) is the rules checker that one of the
tested conditions uses. `medcode_eval.mcp` serves it as an MCP server so
that any Claude session on a machine that has this repo can call it as a
tool.

## What the tool does

One tool, `check_codes`. Input: a list of ICD-10-CM codes in claim order
(the first is first-listed), dotted or undotted, any case. Output: the
same JSON object the command line prints: the code set, the codes as
given and as normalised, and the findings. Each finding has a rule, a
level, the codes involved, a message and the source lines in the
reference files.

Rules in v0 (unchanged from the checker):

| Rule | Level | What it means |
|---|---|---|
| not_in_code_set | error | the code is not in the order file |
| header_not_billable | error | the code is stored with the billable flag 0 |
| manifestation_first | error | the first-listed code's title contains "in diseases classified elsewhere" |
| excludes1_pair | review | an excludes1 note in scope of one code references another code on the list |
| code_first_order | review | a codeFirst note in scope of one code references a code listed after it |

An error finding means the code cannot be reported as written. A review
finding points to a note that may or may not apply to the encounter.

What the checker cannot see: it reads the notes of the code set, not the
medical record. A valid code that the record does not support is not a
finding (see the Part C results in the README). Not in v0: excludes2,
use additional code, code also, code first when the other code is absent,
includes and inclusion terms.

Every code fact comes from the two reference files in
refdata/icd10cm_fy2027/ (the order file and the tabular XML), read through
the package. The server loads them once at start, about one second, and
then answers each call from memory.

## Running it

From the repo root:

    venv/bin/python -m medcode_eval.mcp

It speaks JSON-RPC 2.0 over stdin and stdout, one message per line, and
offers `initialize`, `ping`, `tools/list` and `tools/call`. For Claude
Code, register it once (replace /path/to/medcode-eval with the repo's
location, in both places):

    claude mcp add --scope user icd10cm-checker -e PYTHONPATH=/path/to/medcode-eval -- /path/to/medcode-eval/venv/bin/python -m medcode_eval.mcp

The PYTHONPATH entry is needed because the package is not installed into
the venv: without it the server can start only from the repo root, and
Claude Code starts it from elsewhere. After that every Claude Code
session on that machine can call `check_codes`; Claude Code shows the
reply as the same JSON on one line. The command line stays as it was:

    venv/bin/python -m medcode_eval.checker CODE [CODE ...]

Options `--root`, `--order` and `--tabular` point the server at other
reference files; the tests use them with an invented fixture.

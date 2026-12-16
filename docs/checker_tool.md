# The rules checker as a tool

Code set: ICD-10-CM FY2027 (October 1, 2026 release).

The checker (`medcode_eval.checker`) is the rules checker that one of the
tested conditions uses. `medcode_eval.mcp` serves it as an MCP server so
that any Claude session on a machine that has this repo can call it as a
tool. The server has two tools: `check_codes`, the checker itself, and
`code_info`, a lookup of what the reference files say about a code.

## What check_codes does

Input: a list of ICD-10-CM codes in claim order (the first is
first-listed), dotted or undotted, any case. Output: the same JSON object
the command line prints: the code set, the codes as given and as
normalised, and the findings. Each finding has a rule, a level, the codes
involved, a message and the source lines in the reference files.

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

## What code_info does

Input: a list of 1 to 10 codes, dotted or undotted, any case; their order
carries no meaning. Output: the same JSON object the command line of
`medcode_eval.codeinfo` prints: the code set and one entry per code.

| Field | What it holds |
|---|---|
| given, normalised | the code as given, and without its dot in upper case |
| in_code_set | whether the order file has the code |
| code, billable, title | the dotted code, its billable flag and its long description; null when the code is not stored |
| longest_stored_prefix | for a code that is not stored: the longest stored code it starts with, with that code's billable flag and title, or null |
| seventh_character | the nearest 7th-character definition at or above the code: where it is defined, its characters with their texts, and, for a 7-character code, the meaning of its own character; null when no definition is in scope |
| children | the codes one level below it in the tabular list, each with its title and billable flag |
| scope | the levels whose notes are above the code, nearest first: the code's own entry in the tabular list, the entries above it, its section and its chapter; each with its notes by kind, in file order and in full |

The note kinds are the element names of the tabular file: includes,
inclusionTerm, excludes1, excludes2, codeFirst, useAdditionalCode,
codeAlso, notes, sevenChrNote and sevenChrDef (a note inside a
7th-character definition). A section and a chapter are given by their id
(for example I10-I1A and 9) and their title as the tabular file writes it,
range included (for example "Hypertensive diseases (I10-I1A)"). The
pipeline's own code_info tool leaves these two titles null, as it did in
its run (`docs/pipeline_plan.md`, section 10).

A code that is not in the code set gets no notes, so that the notes of a
nearby code are not read as its own. `code_info` reports what the files
say. It does not say whether a note applies to an encounter, and it does
not say how a header becomes a billable code; `check_codes` on a header
gives the 7th characters and the X padding it needs. No code has more
than 57 notes above it, so nothing is cut.

## Where the facts come from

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
session on that machine can call `check_codes` and `code_info`; Claude
Code shows a reply as the same JSON on one line. A server registered
before `code_info` was added offers it from the next session on; nothing
is registered again. The command lines stay as they were:

    venv/bin/python -m medcode_eval.checker CODE [CODE ...]
    venv/bin/python -m medcode_eval.codeinfo CODE [CODE ...]

Options `--root`, `--order` and `--tabular` point the server at other
reference files; the tests use them with an invented fixture.

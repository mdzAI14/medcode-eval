# The pipeline

Code set: ICD-10-CM FY2027 (October 1, 2026 release).

The pipeline (`medcode_eval.pipeline`) takes an outpatient note and returns
diagnosis codes, each with the passage of the note it rests on, the
provider queries for what the note leaves out, and a record of every step.
No person acts between the steps; a person signs off on the record at the
end. It is the run condition `with_pipeline`, beside `plain`, `reminded`
and `with_checker`.

The pipeline was run once on the 55 test cases, on 2026-12-08. The run is
stored under `results/pipeline/` and reported in the README and in
`results/RESULTS.md`, sections S14 to S18. What was fixed before that run
is in `docs/pipeline_plan.md`. This page describes what the code does; the
tests run it against a scripted stand-in, not a model.

## The steps

| Step | Who | What it does |
|---|---|---|
| coder | model | proposes the codes, with the plain prompt of Part B and Part C; this is the first answer |
| rules | code | the rules checker on the first answer's codes |
| support | model, with two tools | decides for every code whether the note supports it: keep it, drop it (with a less specific replacement where the note supports one), or add a code that was left out; lists the documentation gaps only the provider could close, and the decisions that rest on its own judgment (review points) |
| grounding | code | checks the support step's answer (below); with a problem the model is told what is wrong and answers once more |
| queries | model | drafts one provider query for each gap; a query never changes the codes |
| record | code | writes the record of the note |

The support step's two tools are the package's own lookup and checker
(`code_info` and `check_codes`, see `docs/checker_tool.md`), at most 8
calls per note. They read the files of the code set, not the note.

What the support step is told, beyond the form of its answer:

- to look up the three-character category of every code it keeps or adds,
  and a header among the children whose title could take in what the note
  documents, so that it sees the neighbouring codes: a code can be in the
  code set and billable and still not be the code for the note;
- to change a code only on what a lookup returned or on what the note
  says. It cannot open the Alphabetic Index, and it is told not to change
  a code on its memory of the Index but to list the doubt as a review
  point;
- to decide an Excludes1 pair from the note (one code when the conditions
  are related, both when they are clearly unrelated) and to list that
  decision as a review point;
- to add a code only for a condition the provider assesses at the visit or
  one the note shows to require or affect care at the visit; a mention in
  the history alone is not enough;
- not to list a query that asks the provider to confirm a diagnosis the
  provider documented as uncertain; another gap in the same note still
  gets its query;
- to list a review point only for a decision another coder could
  reasonably make differently and that changes a code or a query, not for
  a check that found nothing to change.

A query is for the provider; a review point is for the person who signs
off. The queries step is told to say where in the note each fact stands,
to word the choices in the note's own terms, and to put the clinical
choices in alphabetical order before "other" and "unable to determine".

## What the grounding step checks

- the answer is one JSON object with `final_codes` and, where it has them,
  `dropped`, `queries` and `review_points`, each entry in its form
- every code of the first answer is among the final codes or among the
  dropped ones, and not in both; no final code is listed twice
- every final code has an evidence passage, and the passage is in the note
  word for word (runs of white space count as one space)
- a replacement named for a dropped code is among the final codes
- the rules checker has no error finding on the final codes; a review
  finding is recorded and is not a problem

After a second answer with a problem the note is marked `needs_person` and
has no final codes. The same holds when the first answer is not a list of
codes, or when the support step does not answer within its turns.

What this does not show: that a passage is in the note does not prove that
it supports the code. The record puts the passage beside the code so that
the person who signs off can read the two together.

## The record

`records/<id>.json`, one per note:

| Field | Holds |
|---|---|
| `status` | `complete`, `needs_person` or `error` (a model call failed) |
| `first_codes`, `first_findings` | the coder's codes and the checker's findings on them |
| `final_codes` | the codes in reporting order, each with its `evidence`; null unless the status is `complete` |
| `dropped`, `added` | what the support step removed, with its reason and replacement, and what it added |
| `queries`, `queries_status` | each gap with its drafted question; `none`, `drafted` or `draft_failed` |
| `review_points` | the decisions that rest on the model's judgment, each with a `topic` and the `point` to check; for the person who signs off, never sent to the provider or to the queries step |
| `grounding` | each attempt with the problems found |
| `final_findings` | the checker's findings on the final codes |
| `lookups`, `lookups_refused` | each tool call answered (tool, input, size and sha256 of the result) and the number refused past the limit |
| `stop_reasons`, `model_calls`, `error` | the model's stop reasons by step, the number of model calls, and the error text if any |

Beside the records a run folder holds `run.json` (the settings, and the
sha256 of every case file, prompt file and tool definition), `raw.jsonl`
(one row per model call; thinking blocks are not stored) and
`answers.jsonl` (one row per note in the form the Part B and Part C
scorers read: the first answer is the coder's, the final answer the
pipeline's).

## Running it

From the repo root:

    venv/bin/python -m medcode_eval.pipeline --data-dir DIR --run-id RUN \
        --model MODEL --key-env NAME --effort EFFORT --max-tokens N \
        --price-in P --price-out Q --max-usd CAP --ledger runs/spend/L.jsonl \
        [--ids a,b] [--limit N]

`DIR` is a folder with `cases/<id>.md`. Run folders are
`runs/pipeline/<run-id>/`. Every model call goes through the spending stop
(`medcode_eval.run.spend`), as in the other runs. A rerun skips the notes
that already have a record; a note is never resumed in the middle.

Score a run with the existing scorers:

    venv/bin/python -m medcode_eval.part_c.score --answers runs/pipeline/RUN/answers.jsonl \
        --data-dir data/part_c --out-json S.json --out-md S.md

## How a run is reported

A reported run is a byte-for-byte copy of its run folder under
`results/pipeline/<run-id>/` (`run.json`, `raw.jsonl`, `answers.jsonl`,
`records/`), with the `score.json` and `score.md` that the scorer of its
part makes from `answers.jsonl` and the `usage.json` of
`medcode_eval.run.usage`. `medcode_eval.results` then covers it, through
`medcode_eval.results_pipeline`:

- `--check` reproduces `answers.jsonl` from the records and the score files
  from `answers.jsonl` and the gold. It also checks that the run is what
  `docs/pipeline_plan.md` fixed before it: the prompt hashes, the tools
  hash, the limits, the model and its settings that the run recorded, the
  gold hash, the case files, that every evidence passage stands in its
  note, and the query labels.
- `--write` adds sections S14 to S18 to `results/RESULTS.md`: the runs; the
  codes of the first and of the final answer beside the released runs of
  the same model, with the cases repaired and the cases damaged; every
  case; the queries against the author's labels
  (`data/pipeline/query_labels/`); counts, usage and cost.

The one run on the test cases is stored there in two folders,
`p148-b-pipeline-opus-5-5` (the Part B cases) and
`p148-c-pipeline-opus-5-5` (the Part C cases).

## Limits

- Diagnosis codes only, for outpatient notes. No procedure codes, no payer
  rules, no eligibility, no claim.
- Only the note text reaches the model: nothing from a case file's front
  matter, its spec or its gold.
- The tools report what the reference files say. Whether the note supports
  a code is the model's call, checked only as far as the grounding step
  goes.
- The prompt files under `medcode_eval/pipeline/prompts/` were settled on
  the practice notes (`data/pipeline/practice/`), never on the test cases,
  and are frozen; `docs/pipeline_plan.md` gives their hashes.
- The review points are what the model chose to list. A decision it did
  not list is not marked anywhere; the record's `dropped` and `added`
  still show every change to the first answer.
- Code facts come from `refdata/icd10cm_fy2027/` only, through
  `medcode_eval.checker` and `medcode_eval.codeinfo`.

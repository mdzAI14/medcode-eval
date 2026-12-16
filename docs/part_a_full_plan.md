# Part A full: the plan for its one run

Code set: ICD-10-CM FY2027 (October 1, 2026 release).

This file fixes, before the run is made, what the run is, how it is made
and what is reported from it. It is committed before the run; the results
module checks the stored run against it (check 5 of
`venv/bin/python -m medcode_eval.results --check`).

## 1. What the run is for

Part A asks a model about the code set itself. Two sets of it are reported
since v0.1.0: the lite set (151 probes drawn from the full set) and the
changes set (462 probes on the codes that changed in FY2027). The lite set
is too small to show anything by chapter: it has 5 to 9 probes a chapter.
The full set has 1,501 probes (500 code-to-description, 500
description-to-code, 501 status), about 70 a chapter (17 in chapter 22).
This run puts the whole full set to the same model with the same settings
as the reported lite run, once.

It measures what the lite run measured, on ten times the probes: how well
the model knows the stable codes of FY2027 as the generator draws them. It
says nothing about the codes that changed in FY2027 (that is the changes
set) and nothing about coding a note (that is Parts B and C).

## 2. The run

- Run id: `p152-a-full-opus-5-5`
- Probe file: `data/part_a/probes_full.jsonl`, sha256 `a0a0b3cf81b01a67534bff524e42b2320fca237af1397dbe81e2ba23b7dc67c6`
- Model: claude-opus-5-5, effort medium, at most 16000 output tokens a request, answer reader 2, backend remote.
- Spending cap: 10.00 USD on the ledger `runs/spend/p152.jsonl`, at 4 USD (input) and 20 USD (output) per million tokens.
- No prompt suffix and no system prompt.

The prompt files, as the runner records them in run.json:

| Probe type | Prompt file | sha256 |
|---|---|---|
| code_to_description | `medcode_eval/run/prompts/part_a_code_to_description.txt` | `d36f044bc5646dfa1813932d03d3ef5f918ef2eff0a6e1d52f1eb79f33cabc41` |
| description_to_code | `medcode_eval/run/prompts/part_a_description_to_code.txt` | `b19229e8217743e04fe54523c91fa5b1ec080e7998a43018d6a98fa556d73ace` |
| status | `medcode_eval/run/prompts/part_a_status.txt` | `23fd727d3b71a2decc3498542c378e611fdf4f87fe5d1d400904a3233290e701` |

These are the settings and prompt files of the reported lite run
`p62-a-lite-opus-5-5-reader2`, so the two runs differ only in the probes
asked and in when they were asked.

The command, from the repo root:

    venv/bin/python -m medcode_eval.run.runner --probes data/part_a/probes_full.jsonl --run-id p152-a-full-opus-5-5 --reader 2 --backend remote --model claude-opus-5-5 --key-env ANTHROPIC_API_KEY --effort medium --max-tokens 16000 --price-in 4 --price-out 20 --max-usd 10 --ledger runs/spend/p152.jsonl

The run is made once and is never repeated for a better result. It is
started once and not resumed: if it ends before every probe is answered (the
spending stop, an abort, an error), what it holds is the result, and a
probe without an answer counts as missing, which is wrong. The expected
cost, from the lite run's cost per probe of each type, is about 6 USD.

## 3. How it is stored and checked

The run folder is copied byte for byte to
`results/part_a_full/p152-a-full-opus-5-5/` (run.json, raw.jsonl,
responses.jsonl), and three files are made there: score.json and score.md
by `medcode_eval.part_a.score`, usage.json by `medcode_eval.run.usage`. The
results check then covers it:

- check 1: responses.jsonl is reproduced from raw.jsonl with the reader the
  responses record;
- check 2: score.json and score.md are reproduced from the probes and
  responses.jsonl;
- check 5: the run is what this plan fixes: its id is named in section 2;
  run.json records the probe file and sha256, the three prompt hashes, the
  model, the effort, the output limit, the backend, the cap and the ledger
  of section 2 and no prompt suffix; every response records reader 2.

A folder in results/part_a_full/ whose run.json does not name
`data/part_a/probes_full.jsonl` is refused. Sections S0 to S18 of
results/RESULTS.md and the keys results.json has today do not change.

## 4. What is reported

New sections of results/RESULTS.md, after S18, from the stored files only:

- S19, the run: settings, start date, probes, responses, missing and
  invalid answers, replies and cost (recomputed from raw.jsonl and compared
  with usage.json).
- S20, accuracy by probe type: correct of n, accuracy and its 95% Wilson
  interval, overall and for each type, beside the lite run of the same
  model and reader; the status answers by response (as in S1); the
  not_a_code probes by kind.
- S21, by chapter: for each chapter (number and code range), correct of n
  for each probe type and in all.
- S22, the 151 lite probes asked again: how often the two runs read the
  same answer, and correct in both, in the lite run only, in the full run
  only, in neither; overall and by type. This shows run-to-run variation
  and is not a score.

The intervals describe the uncertainty of one run on these probes; they
are not a test, and no difference between the two runs is called
significant. A chapter with fewer than 30 probes in all is marked small
(chapter 22 has 17); each probe type of a chapter has about 23, so no
figure of one type in one chapter is read on its own.

## 5. Limits

One run of one model. The probes are generated from the order file with no
human or model input; they test recall of codes and titles in a
multiple-choice and short-answer form, not coding from a note. The full set
holds no code that changed in FY2027. The lite run's 151 probes are inside
the full set, so the two runs are not independent samples of codes.

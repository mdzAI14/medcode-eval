# The pipeline: what is fixed before its run on the test cases

Code set: ICD-10-CM FY2027 (October 1, 2026 release).

This file was written on 2026-12-07 and committed before the pipeline
(`docs/pipeline.md`) has run on any test case. Its place in the git history
shows that what follows was fixed beforehand. Nothing in it is a result.

## 1. What has been run so far

- Three paid trials on the eight practice notes (`data/pipeline/practice/`).
  The practice notes have no gold and are not test cases. The pipeline's prompt
  files were settled on them and then frozen.
- No test case has been sent through the pipeline. A command that the spending
  stop refuses before its first request sends nothing to a model and is not a
  run.
- The author's query labels for the 25 Part C gap cases were made before any
  such run (`data/pipeline/query_labels/`): 14 yes, 11 no, none "either".

## 2. What is frozen

The run is made with these files exactly as they are today.

| What | File | sha256 |
|---|---|---|
| The pipeline's steps | `medcode_eval/pipeline/__init__.py` | `5dbcb53b8c3ee31a319ac9d7dfec5302bdec494c083defe52666282d785e6880` |
| The request with tools | `medcode_eval/pipeline/model.py` | `57e1ca935f97009b8c9613aa0ff490347aca9c54a348fde112f8892bc24a1f1c` |
| The two tools | `medcode_eval/pipeline/tools.py` | `7d6556d53671fd98a13fceddfda650a053d4f41c759f5ad18f5b3107965a7a73` |
| Prompt of the support step | `medcode_eval/pipeline/prompts/support.txt` | `d7b361d509af5a36845ee7b96fe13341caedb932af3ee76d34eec63a32868cbb` |
| Prompt of its one retry | `medcode_eval/pipeline/prompts/support_retry.txt` | `1f31f73e9d43e06f8fcb7ce359ccba163b2cb0fcad598ae0e174bba5034aadc9` |
| Prompt of the queries step | `medcode_eval/pipeline/prompts/queries.txt` | `5819f8edc0e7ca53c1deac765ab5e67f37d4911f113e441db7efbfd692468b3c` |
| Prompt of the first answer | `medcode_eval/run/prompts/part_b_plain.txt` | `3e8130ea20653ac86f97487a39ee4fa72303faf52bcd98eb0b7f6bb08c81d751` |
| The lookup the model calls | `medcode_eval/codeinfo.py` | `64b060632d8e0d639beeaca63ac29b7c1e3e38a5bf92a7f7705e92eee311b4b3` |
| The checker the model calls | `medcode_eval/checker/__init__.py` | `7888c9f07e625c806955fcf744f024ef5118af887f2af223d15e980f46deda1a` |
| The query labels | `data/pipeline/query_labels/part_c_gap_cases.json` | `0df0b26665ca79bb8ebd854a9bcb16413655485ecf46e0272057868a35d2ee30` |

Also fixed:

- The tool definitions as a run records them (`tools_sha256`):
  `57acdf7f9a9775ad29dfeb876f89428cdfb5a2e3d15329791996d1569f0ecc0b`.
- The limits: at most 8 lookups a note, 1 retry after a failed grounding check,
  14 turns of the support step.
- The model in every model step: claude-opus-5-5, effort medium, at most 16000
  output tokens a request. No other model is run.
- The gold, as released. Part B gold hash:
  `3ba94808da8b7970192a1c4f391aa106855125fb7e2abcede50716039abed633`.
  Part C gold hash:
  `76efde06e58d269baae2dcbdff5446c85aca0c64da57fca94ef74ffd72686258`.
- The reference files of the code set under `refdata/`, which the lookup and the
  checker read.

Commits between this file and the run may add the code that builds the result
tables, its tests and documentation. None may change a file of the table or a
value of the list. A change to any of them before the run would be a break of
this plan and is reported as one, with its reason.

## 3. The run

- Once, on the 55 test cases: the 25 Part B cases (`data/`), then the 30 Part C
  cases (`data/part_c/`), as two commands of `python -m medcode_eval.pipeline`
  on one spending ledger. Run ids: `p148-b-pipeline-opus-5-5` and
  `p148-c-pipeline-opus-5-5`.
- It is not repeated, in whole or in part, for a different or a better result.
  No case is run twice.
- The spending cap is set before the run with the author's approval, at no more
  than 15 USD.

## 4. If the run does not finish

- A stop by the spending cap is the result. The run is not resumed. A case
  without a record counts as a miss and is reported as not run.
- A fault in the code that aborts the run (not an answer of the model) is fixed
  in a commit that is disclosed, and the whole run is made again under new run
  ids. The folders of the aborted run are kept and reported as aborted, and
  nothing in them is used to change a prompt file.

## 5. What is reported

Every count is made by code from the run's files and the released gold.

### 5.1 Codes

Scored by the scorers that scored the released runs
(`medcode_eval.part_b.score`, `medcode_eval.part_c.score`), against the gold as
released, for the first answer (the plain prompt, before any other step) and
for the final answer (what the pipeline hands to the person):

- Exact match on the 25 Part B cases and on the 30 Part C cases, first and
  final, beside the released figures for the same model: Part B 21 of 25
  (plain) and 23 of 25 (with_checker); Part C 29 of 30 in each of plain,
  reminded and with_checker.
- On the 25 gap cases, the number with an unsupported code, first and final,
  beside the released 1 of 25.
- The 5 counter-cases, exact, first and final, beside the released 5 of 5.
- The cases the pipeline repaired (first answer not exact, final answer exact)
  and the cases it damaged (first answer exact, final answer not), each by id.
- A note that the pipeline sends to a person has no final codes: it counts as a
  miss on the final answer, not as a code correctly held back. A note that ends
  in an error counts as a miss. Both are counted and listed by id.

### 5.2 Queries against the author's labels

A query counts as raised on a note when the support step lists at least one
query for it, whether or not the queries step then produced its text.

- On the 14 gap cases labelled yes: raised, not raised.
- On the 11 gap cases labelled no: raised, not raised.
- A gap case sent to a person, ended by an error or not run is shown in a
  column of its own, not as raised or not raised.
- On the 5 counter-cases, which have no label: the number with any query. Each
  one counts as raised where none is warranted.
- Whether a raised query asks about the same thing as the author's topic words
  is not scored. The author reads each query after the run, and his reading is
  reported as his reading. The text of every query is published with the run.

### 5.3 Counts only

- Queries on the 25 Part B cases, which have no labels: notes with at least one
  query, and queries in all. They are not judged.
- Review points: notes with at least one, and review points in all.
- Queries whose text could not be produced.
- Lookups: calls by tool, refused calls, and notes that reached the limit.
- Notes that needed the retry after a failed grounding check.
- Model calls, tokens and cost, from the run's files and the ledger.

### 5.4 The first answers as one more sample of the plain prompt

The pipeline's first answer is the plain prompt once more. Its exact-match
counts on Part B and Part C are also shown beside the released plain runs,
labelled as one more sample and not as a reported run of the plain condition.

## 6. How a difference is read

Two runs of the same prompt on these cases have already differed: on Part B by
two cases (21 and 23 of 25 exact, in the plain run and in the first answers of
the with_checker run) and on Part C by one (29 and 30 of 30 exact, in the
reminded run and its repeat; 1 and 0 of 25 gap cases with an unsupported code).

A difference of that size or smaller, between the pipeline's final answers and
a released run or its own first answers, is reported as no measurable
difference: two cases on Part B, one case on Part C, one case in the count of
unsupported codes. The repaired and the damaged cases are listed one by one
whatever the net difference is.

## 7. What was expected, said beforehand

- On Part C the model alone was exact on 29 of 30. There is one case to win and
  five counter-cases to lose.
- A gain is likelier on Part B, where the model's misses were about the current
  code set, which the pipeline's lookups read.
- "No harm, and one case caught" is a possible outcome and would be reported as
  that.

## 8. Limits known before the run

- 55 short synthetic notes, diagnosis codes only, five specialties. One
  verifier of the gold, and the query labels are one person's.
- One run: one draw. In the trials the first answers were the same every time,
  while queries, review points and once an added code differed between runs of
  the same note.
- The pipeline runs the evaluated model in all of its model steps. Its prompt
  files and the practice notes were drafted by a Claude model in the design
  chat, and the prompts were adjusted on eight notes written by that same chat.
- The retry after a failed grounding check and the hand-over to a person have
  never been taken with a real model; unit tests with a scripted stand-in cover
  them.
- The grounding check proves that an evidence passage stands in the note word
  for word, not that it supports the code.
- The two tools read the files of the code set. They do not read the Alphabetic
  Index, so the model can flag a doubt about an Index entry and cannot settle
  it.
- A query on something the provider's note gives no word for can appear, and a
  judgment call the author would want listed as a review point can go unlisted.

## 9. After the run

- The run's files are copied into `results/pipeline/` byte for byte, and the
  figures are rebuilt from them by code.
- No prompt file, limit or step is changed after the run to make it again.
- The code that builds the tables is to be committed before the run. A fault
  found in it afterwards is fixed in a commit that is disclosed; the run's files
  are not changed.
- The gold is not changed because of the run. A question about a gold file that
  the run raises goes to the author, and a change would be disclosed as made
  after the run, as for the earlier parts.

This plan was drafted in the design chat (a Claude model) from decisions the
author, mdzAI14, made, and he read it before it was committed.

## 10. A change to the lookup after the run (2026-12-16)

This section was added after the run. Sections 1 to 9 are as they were
committed before it.

`medcode_eval/codeinfo.py` changed after the run, so its sha256 is no longer
the one in the table of section 2. The run was made with the file as the table
gives it; that file is in the release v0.4.0. The change adds the titles of a
section and a chapter to what the lookup reports, for its command line and for
the MCP tool. The pipeline's own code_info tool does not ask for them, so its
replies are what they were in the run: the files of the table other than
`medcode_eval/codeinfo.py` and the tool definitions (`tools_sha256`) are
unchanged, and a test (`tests/test_pipeline_stored_lookups.py`) makes every
lookup stored in `results/pipeline/` again and finds each reply's sha256 equal
to the stored one. The run was not made again.

This section was drafted in the design chat from a decision of mdzAI14, and he
read it before it was committed.

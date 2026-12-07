# Query labels for the Part C gap cases

Code set: ICD-10-CM FY2027 (October 1, 2026 release).

`part_c_gap_cases.json` holds one label for each of the 25 Part C gap cases
(`data/part_c/cases/`, the ids ending in 001 to 005): whether at least one
provider query is warranted on the note as written. The labels are by mdzAI14,
the author, a medical coder, and were made on 2026-12-07.

## What the labels are for

The pipeline (`docs/pipeline.md`) can raise provider queries. The labels are
there so that its queries on the test cases can be set against a coder's call,
by "at least one query raised": raised where a query is warranted, not raised
where one is warranted, raised where none is warranted. They were made before
the pipeline had run on any test case, so that they could not be shaped by what
it did.

## The question and the answers

The question, as the labels script showed it:

> Query warranted: yes if, coding this note in real work, you would send the
> provider at least one query before the codes are final. No if you would code
> it as written and send none. Any query counts, not only one about the detail
> the case was built around.

- `yes`: at least one query is warranted. 14 cases.
- `no`: no query is warranted. 11 cases.
- `either`: defensible either way; reported apart, not counted for or against
  the pipeline. No case.

After a `yes` or an `either` the script took an optional line on what the query
would ask (`topic`). The topic words are as typed, slips of spelling included,
and the line for c-ent-003 is incomplete as typed. They are there for the
author's later reading of the pipeline's queries and are never scored.

The five counter-cases (the ids ending in 006) have no label. By design their
notes support the specific code, so any query on one of them counts as raised
where none is warranted.

## How the labels were made

- By a script run in a terminal, one note at a time. It showed the case id, the
  specialty, the setting and the note, and nothing else: no gap type, no gold
  file, no spec. The answers were typed at its prompts, and the file was written
  once, on a final yes. It is in this folder byte for byte as written.
- One condition was stated before the first note: no AI at any point. At the end
  the author answered that the condition was met and that he had opened no gold
  file and no spec of these cases while labelling (`closing`). Both are his
  statements; nothing can verify them.
- Checked by the script before the first note, and recorded in the file: the
  repository was at the commit in `repo_head` with no uncommitted change;
  `data/part_c` was identical to the release tag v0.2.0; the Part C gold hash
  was the one the released scores record; and the pipeline's run folders on the
  author's machine held practice notes only (`pipeline_runs_found`). The last
  point shows that no run on a test case was there; it cannot show that none
  was ever made.
- `note_sha256` is the sha256 of the case file a label was given for.
- No time of day and no duration was recorded.

## The file

Top level: `what`, `labeller`, `date`, `code_set`, `question`, `answers`,
`condition`, `shown`, `written`, `script`, `repo_head`, `part_c_files`,
`part_c_gold_sha256`, `part_c_gold_sha256_confirmed`, `pipeline_runs_found`,
`closing`, `counts` and `labels`. `labels` maps each case id to `answer` (`yes`,
`no` or `either`), `topic` (text or null) and `note_sha256`. `script` is the
name of the labels script, which is not part of the repository.

## Limits

- One person's labels. There is no second coder, and "query warranted" is a
  judgment: another coder could label several of these cases differently.
- The same person verified the gold of these cases and knows which detail each
  note leaves out, although the script did not show it.
- One answer for the whole note. A label does not say which query would be the
  right one; the topic words say what the author had in mind and are not a
  scoring key.
- The design chat (a Claude model) wrote the labels script and this README. The
  labels and the topic words are the author's.

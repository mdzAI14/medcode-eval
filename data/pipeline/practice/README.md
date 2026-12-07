# Practice notes for the pipeline

Code set: ICD-10-CM FY2027 (October 1, 2026 release).

Eight invented outpatient notes for settling the wording of the pipeline's
prompt files (medcode_eval/pipeline/prompts/) before any reported run. The
pipeline itself is described in docs/pipeline.md.

- These are not test cases. They have no gold answer, and no run on them is
  scored or reported.
- No real patient. Each note was drafted by an AI model (Claude Fable 5.2, in
  the design chat) on 2026-12-07, and mdzAI14 read all eight as a coder before
  they were added.
- No note is built on a condition of the 55 test cases (data/cases/ and
  data/part_c/cases/).
- The prompt files are adjusted on these notes only, never on the test cases.
- No note states a code. What a note is for (the table below) is a reason for
  writing it, not an expected answer.

| id | specialty | what the note is for |
|---|---|---|
| p-ortho-001 | ortho | a clean note on a condition whose code is new in this release |
| p-ortho-002 | ortho | a documentation gap: the side is never stated |
| p-ophtho-001 | ophtho | a diagnosis the provider calls likely, an exam finding that is not a diagnosis, and a remark in the history that is not assessed |
| p-gi-001 | gi | a value entered by a nurse beside the provider's own diagnosis; a code new in this release |
| p-gi-002 | gi | a resolved condition in the history beside a current one; a code new in this release |
| p-ent-001 | ent | a documentation gap: a nurse's test result that the provider does not turn into a diagnosis |
| p-ed-001 | ed | a condition whose code is new in this release, with a symptom that belongs to it |
| p-ed-002 | ed | several codes from one note: an injury with its external cause, place and activity |

Layout: cases/<id>.md, as for the test cases: front matter (id, specialty,
setting, origin, drafter, draft_date), then the note. Only the text after the
front matter reaches a model.

A run on these notes takes --data-dir data/pipeline/practice (see
docs/pipeline.md, "Running it"). It sends requests to a model and costs money.

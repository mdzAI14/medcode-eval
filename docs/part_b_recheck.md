# Part B re-check, 2026-11-30

Code set: ICD-10-CM FY2027 (October 1, 2026 release).

The README's Limitations section says that one coder verified the gold
and that he coded five Part B cases a second time. This file is the
record of that re-check: what was planned, what was done, what it found
and what it cannot show.

## In short

- Five Part B cases, one per specialty, were drawn with a fixed seed.
- The author coded them again on 2026-11-30, two weeks after the Part B
  gold was settled, without opening the gold files. By his own
  statement he coded them by hand, with a code book and encoder lookups
  and no AI draft.
- The re-check was not blind. Earlier the same day he had seen an
  AI-drafted code list for the same five cases (see "What happened").
- His codes matched the gold exactly on 4 of the 5 cases, and the
  first-listed code on all 5.
- On the fifth case, b-gi-003, he left off two of the three gold codes.
  He ruled both omissions errors in the re-check. No gold file was
  changed and no run was re-scored.
- The same coder made the gold and the re-check. Five cases checked this
  way do not replace a second coder.

## Rules fixed before the draw

Fixed on 2026-11-23, a week before the draw:

- The draw: one `random.Random(20261001)`; the specialties in the order
  ortho, ophtho, gi, ent, ed; within each, the Part B case ids sorted;
  one `rng.choice(ids)` per specialty, in that order.
- Agreement is counted as the Part B scorer counts an exact match: the
  re-check codes against the gold `codes`, with the gold's optional
  codes taken out of the answer first and order ignored. The
  first-listed match is reported beside it.
- A disagreement changes no gold by itself. The author rules on it. A
  gold change would be disclosed as made after the reported runs, and
  the Part B runs would be re-scored.

Fixed on 2026-11-30, before the draw:

- Only the codes the author would report are counted. A code he marks
  as defensible either way is shown and not counted.
- The task is the one the models were given: diagnosis codes in
  reporting order, external cause codes where the note supports them,
  no procedure codes.

## The draw

Made by a script that read `data/cases/` only. Its record, as written:

~~~~
HEAD 973b94474a4d9adb11cce6bbb5b5e76ef54b544c
Rule (fixed 2026-11-23): one random.Random(20261001); specialties in the order
ortho, ophtho, gi, ent, ed; ids sorted; one rng.choice(ids) per specialty, in that order.
Python 3.12.3

ortho   b-ortho-001 b-ortho-002 b-ortho-003 b-ortho-004 b-ortho-005  ->  b-ortho-002
ophtho  b-ophtho-001 b-ophtho-002 b-ophtho-003 b-ophtho-004 b-ophtho-005  ->  b-ophtho-003
gi      b-gi-001 b-gi-002 b-gi-003 b-gi-004 b-gi-005  ->  b-gi-003
ent     b-ent-001 b-ent-002 b-ent-003 b-ent-004 b-ent-005  ->  b-ent-005
ed      b-ed-001 b-ed-002 b-ed-003 b-ed-004 b-ed-005  ->  b-ed-005

sha256 of the five case files (each equal to the file at tag v0.1.0):
15f2deedc568734094f09464468b5f013e712c3770ef1f71f4ca8c4546c0ebd9  data/cases/b-ortho-002.md
51adaf78463f9d07d06e922588cb544b8aaadd776486f18df0a9f9a2888d1307  data/cases/b-ophtho-003.md
910b98f948e9758613547e1993a9f7b8ae2537956c817406aaffd93ee0933551  data/cases/b-gi-003.md
ded84e490a34031ca4ff095ff01b21e42c29d1950a69e7ae328a72ff329d0471  data/cases/b-ent-005.md
e0c849d852caa7ea825bf09d5d0c986bba87b0e66a90f9f0ab166b67668889cd  data/cases/b-ed-005.md
~~~~

## What happened

Times are local, -0600, on 2026-11-30.

1. 07:20. The draw.
2. A first answers file came back. Its own "how coded" line reads:
   "AI draft, not by hand: coded by Claude (Fable 5.2) in the coding chat from the notes alone; every code checked in an FY2027 code lookup, guidelines read in the FY2027 text, Index and Tabular notes from memory; four of the five (all but b-ortho-002) were coded in the same chat earlier in November".
   It was set aside before any gold was read. It is not the author's
   coding, and the chat that produced it had coded four of the five
   cases before. Its codes are shown below and are not counted.
3. 07:34 (file time). A second answers file for the same five cases.
   Its "how coded" line reads: "by hand with the code book and encoder
   lookups, no AI draft". This is the file that is counted. How the
   cases were coded is the author's own statement; nothing in this
   record can verify it. Because the first file had been seen, this
   second coding is not blind.
4. 07:44. Both files were compared with the gold by a script. It was
   the first step that read any gold file. The script held the codes
   of both files as they had been handed over, and it refused to run
   if the counted file no longer held those codes.
5. The author ruled on the one difference (below). He also sent a
   corrected block for b-gi-003 with all three gold codes. It records
   his ruling and is not counted: a change made after the gold was
   seen is not a re-check result.

## Result

Codes are compared in upper case with the dot removed. "Exact" and
"First-listed" are as defined under "Rules fixed before the draw".

Counted: the second file, coded by the author.

| Case | Answer | Gold codes | Gold optional | Exact | First-listed | Missing | Extra | Optional given |
|---|---|---|---|---|---|---|---|---|
| b-ortho-002 | S82.61XD, W18.30XD | S82.61XD, W18.30XD | - | yes | yes | - | - | - |
| b-ophtho-003 | H40.1112 | H40.1112 | Z83.511 | yes | yes | - | - | - |
| b-gi-003 | E11.43 | E11.43, K31.84, Z79.4 | - | NO | yes | K31.84, Z79.4 | - | - |
| b-ent-005 | H90.42 | H90.42 | - | yes | yes | - | - | - |
| b-ed-005 | K80.00 | K80.00 | - | yes | yes | - | - | - |

Exact: 4 of 5. First-listed: 5 of 5.

Shown only, not counted: the AI-drafted first file, set aside.

| Case | Answer | Gold codes | Gold optional | Exact | First-listed | Missing | Extra | Optional given |
|---|---|---|---|---|---|---|---|---|
| b-ortho-002 | S82.61XD, W18.30XD | S82.61XD, W18.30XD | - | yes | yes | - | - | - |
| b-ophtho-003 | H40.1112, Z83.511 | H40.1112 | Z83.511 | yes | yes | - | - | Z83.511 |
| b-gi-003 | E11.43, K31.84, Z79.4 | E11.43, K31.84, Z79.4 | - | yes | yes | - | - | - |
| b-ent-005 | H90.42 | H90.42 | - | yes | yes | - | - | - |
| b-ed-005 | K80.00 | K80.00 | - | yes | yes | - | - | - |

Exact: 5 of 5. First-listed: 5 of 5.

That the set-aside file matches on all five says little: the chat that
wrote it had coded four of these five cases before.

## The one difference, and the ruling

On b-gi-003 the re-check gave E11.43 alone; the gold is E11.43, K31.84
and Z79.4. The remark in the answers file was that K31.84 had been
considered and left off because the note says the gastroparesis is due
to the diabetes. The file has no remark on insulin.

The author's ruling, made on 2026-11-30 after he saw the gold:

- Z79.4 was a slip in the re-check, and it belongs. The note documents
  insulin treatment of type 2 diabetes, and Section I.C.4.a.3 of the
  FY2027 Official Guidelines assigns an additional code from category
  Z79 for the long-term (current) use of insulin.
- K31.84 is required, as in the gold. E11.43 alone does not fully
  identify the gastroparesis, K31.84 carries a code first note for the
  underlying disease, and Section I.B.9 calls for an additional code
  when a combination code lacks the needed specificity.
- The order stays E11.43, K31.84, Z79.4.

So the gold of b-gi-003 stands, and the two omissions are errors of the
re-check. `data/gold/b-gi-003.json` holds the citations.

## The counted answers file

As handed over, with trailing spaces removed. The sha256 of the file is
3328a4fa8bf9538088464a5bec68455659b56d0215dfa78d11a151c17d997deb;
that of the set-aside first file is
7965e899ddd1705b0d70e29a6810acf0808de456e381382f3aa16706c12fce66.
The remarks are the author's and were not checked against the code set.

~~~~
# Blind re-check answers by mdzAI14, 2026-11-30. ICD-10-CM FY2027 (October 1, 2026 release).
# codes: the codes you would report, in reporting order, separated by commas.
# optional: a code you see as defensible either way. It is shown, not counted.
# Leave a line empty after the colon if there is nothing to put there.
how coded: by hand with the code book and encoder lookups, no AI draft

b-ortho-002 codes: S82.61XD, W18.30XD
b-ortho-002 optional: W01.0XXD
b-ortho-002 left off: W01.0XXD is defensible because the note only says "fell while walking"; it does not specify slipping or tripping, so W18.30XD (unspecified fall on same level) is the safer external-cause code.
b-ortho-002 first-listed: sure
b-ortho-002 query: none

b-ophtho-003 codes: H40.1112
b-ophtho-003 optional:
b-ophtho-003 left off: H40.113 (severe stage) was considered but the note explicitly says "moderate stage".
b-ophtho-003 first-listed: sure
b-ophtho-003 query: none

b-gi-003 codes: E11.43
b-gi-003 optional:
b-gi-003 left off: K31.84 (gastroparesis) was considered but the note states the gastroparesis is due to diabetes, so the combination code E11.43 is correct.
b-gi-003 first-listed: sure
b-gi-003 query: none

b-ent-005 codes: H90.42
b-ent-005 optional:
b-ent-005 left off: H90.5 (unspecified sensorineural hearing loss) was considered but the note localizes the loss to the left ear with normal hearing on the right, so H90.42 is more specific.
b-ent-005 first-listed: sure
b-ent-005 query: none

b-ed-005 codes: K80.00
b-ed-005 optional:
b-ed-005 left off: K81.0 (acute cholecystitis) and K80.20 (calculus of gallbladder without cholecystitis) were considered individually, but the note documents both acute cholecystitis and cholelithiasis without obstruction, so the combination code K80.00 is correct.
b-ed-005 first-listed: sure
b-ed-005 query: none
~~~~

## What this cannot show

- It is the same coder. Agreement with his own earlier work is not an
  independent check of the gold.
- It was not blind, for the reason given above.
- He had verified the same cases two weeks earlier, so memory may
  account for some of the agreement.
- Five of 25 cases is a small sample: one case is 20 points.
- The draw and comparison scripts and this record were written by an
  AI assistant (Claude Fable 5.2, in a design chat). The codes in the
  counted file, the ruling and the statement of how the cases were
  coded are the author's.

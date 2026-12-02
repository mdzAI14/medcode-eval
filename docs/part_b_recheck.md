# Part B re-checks, 2026-11-30 and 2026-12-02

Code set: ICD-10-CM FY2027 (October 1, 2026 release).

The README's Limitations section says that one coder verified the gold
and that he coded all 25 Part B cases a second time, in five draws of
five on two days. This file is the record of the five re-checks: what
was planned, what was done, what each found and what it cannot show.

## The five re-checks together

| Re-check | Cases | Exact | First-listed | Differences from the gold | Called blind |
|---|---|---|---|---|---|
| First, 2026-11-30 | 5 | 4 of 5 | 5 of 5 | left off: K31.84 and Z79.4 on b-gi-003 | no |
| Second, 2026-12-02 | 5 | 3 of 5 | 5 of 5 | left off: Z79.84 on b-ophtho-001; Y92.014 and Y93.H9 on b-ed-001 | no |
| Third, 2026-12-02 | 5 | 2 of 5 | 5 of 5 | left off: Z96.1 on b-ophtho-002; added: M54.16 on b-ortho-004; K29.01 on b-gi-001 | no |
| Fourth, 2026-12-02 | 5 | 5 of 5 | 5 of 5 | none | on his statement |
| Fifth, 2026-12-02 | 5 | 3 of 5 | 4 of 5 | given in place: K40.9 for K40.90 on b-gi-004; added: Y92.410 and Y93.55 on b-ent-004 | on his statement |
| All | 25 of 25 | 17 of 25 | 24 of 25 | six codes left off, four added and one given in place of the gold code, on eight cases | two of five |

- The five draws share no case and together cover all 25 Part B cases:
  each was made from the cases the earlier draws had left, and the fifth
  took the last five.
- In the first two re-checks every difference is a secondary code left
  off. In the third, one code is left off and two codes are given that
  the gold does not have; for both, the gold file cites an Excludes1
  note against reporting the code with the gold code. In the fourth
  there is no difference. In the fifth, one case has a code that is not
  a billable code in place of the gold code, and one case has two codes
  more than the gold. The first-listed code matched on 24 of the 25
  cases.
- The author ruled each difference an error of the re-check. No gold
  file was changed and no run was re-scored.
- The first three are not called blind, each for its own reason; see its
  part below. The fourth and the fifth are called blind on the author's
  statement that their conditions were met; the one condition a script
  can check, that he typed his codes at the script's prompts on his
  machine, was met both times. In all five, how the cases were coded is
  the author's own statement, which nothing in this record can verify.
- The five results are not five samples of one thing: the conditions,
  and the way the answers were handed over, differed from draw to draw.
- The same coder made the gold and all five re-checks. Every case has
  now been coded twice by him. That does not replace a second coder.

The records of the first four re-checks follow as they were committed:
the first on 2026-11-30, with its headings moved one level down and one
sentence added under "The counted answers file"; the second, the third
and the fourth on 2026-12-02, unchanged. The fifth re-check starts at
"Fifth re-check, 2026-12-02".

## First re-check, 2026-11-30

### In short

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

### Rules fixed before the draw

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

### The draw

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

### What happened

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

### Result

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

### The one difference, and the ruling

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

### The counted answers file

As handed over, with trailing spaces removed. The sha256 of the file is
3328a4fa8bf9538088464a5bec68455659b56d0215dfa78d11a151c17d997deb;
that of the set-aside first file is
7965e899ddd1705b0d70e29a6810acf0808de456e381382f3aa16706c12fce66.
The remarks are the author's and were not checked against the code set.
The word "Blind" in the file's first line comes from the template the
draw wrote, before anything was coded; the re-check was not blind, as
"What happened" says.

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

### What this cannot show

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

## Second re-check, 2026-12-02

### In short

- Five more Part B cases, one per specialty, were drawn with the same
  seed from the cases the first draw had left.
- By his own statement the author chose the codes by hand, with the
  FY2027 code book, the Tabular notes and the Official Guidelines and no
  AI draft, and an AI chat then formatted the answers file.
- The re-check is not called blind: two conditions stated before the
  draw were not met (see "What happened").
- His codes matched the gold exactly on 3 of the 5 cases, and the
  first-listed code on all 5.
- On b-ophtho-001 he left off one of the four gold codes, and on
  b-ed-001 two of the four. He ruled all three omissions errors of the
  re-check. No gold file was changed and no run was re-scored.

### Rules and conditions fixed before the draw

The counting rules are those of the first re-check ("Rules fixed before
the draw" above): what counts as exact and as first-listed, that only
the codes he would report are counted, that a disagreement changes no
gold by itself, and the task.

The conditions were stated in the design chat before the draw, and the
draw script wrote them into the file that holds the five notes. As
written there:

~~~~
- Coded by mdzAI14 alone, in one sitting, from the notes in this file.
- Closed while coding: his coding chat, every other AI chat, and the AI suggestions
  of his coding software. The design chat is not asked about these cases.
- Not opened while coding: the gold files, the results, and anything else in the
  repo or the project docs that shows codes for these cases.
- Allowed: the code book, the Official Guidelines, plain encoder lookups, and the
  repo's lookup command line (python -m medcode_eval.codeinfo), which prints what
  the code set's files say about a code. The rules checker is not used.
- He types his codes himself into the answers file this draw wrote.
- The answers are final when the answers file is uploaded to the design chat.
  A correction made after the gold is seen is a ruling, not a result.
- What this is not: a second coder. He verified the gold of these cases in
  November 2026.
~~~~

### The draw

Made by a script that read `data/cases/` only. It wrote the conditions,
its record and the five notes into one file, and an empty answers file
beside it. Its record, as written:

~~~~
HEAD e669fb77895cf79e1818574f68e93033cb7040d8
Rule: one random.Random(20261001); specialties in the order
ortho, ophtho, gi, ent, ed; ids sorted. Its first five rng.choice calls, one per
specialty over all five ids, are the draw of 2026-11-30 and are reproduced here as a check.
Its next five rng.choice calls, one per specialty over the four ids not drawn then,
are this draw.
Python 3.12.3

First draw (2026-11-30), reproduced: b-ortho-002, b-ophtho-003, b-gi-003, b-ent-005, b-ed-005

ortho   b-ortho-001 b-ortho-003 b-ortho-004 b-ortho-005  ->  b-ortho-005
ophtho  b-ophtho-001 b-ophtho-002 b-ophtho-004 b-ophtho-005  ->  b-ophtho-001
gi      b-gi-001 b-gi-002 b-gi-004 b-gi-005  ->  b-gi-002
ent     b-ent-001 b-ent-002 b-ent-003 b-ent-004  ->  b-ent-002
ed      b-ed-001 b-ed-002 b-ed-003 b-ed-004  ->  b-ed-001

sha256 of the five case files (each equal to the file at tag v0.1.0):
1bf470b5d3274ebffe635485b6147ccb5ab3b59263c3ea4a661bcf7723470e3f  data/cases/b-ortho-005.md
a75920770c07efbac0aeba84f609270cfdf8a9850733b9eeaa3e07f563abde27  data/cases/b-ophtho-001.md
94a5d1cf7c2d5e65fe753599b4235a68753aa004b68ce0071ffef7d81def6a56  data/cases/b-gi-002.md
1cf2f0aa7a2026725e74df41388d601899dda744fdaeb51f80233c0b26fa0f5d  data/cases/b-ent-002.md
f50e30d1a769d215bc9142f45a8d596efab7da48c131b9a2b9aa197958ca1d3e  data/cases/b-ed-001.md
~~~~

### What happened

On 2026-12-02, in this order:

1. The draw.
2. A filled answers file was uploaded to the design chat. Its "how
   coded" line reads: "by hand with the FY2027 code book, Tabular notes
   and Official Guidelines; no AI draft". It has three lines for each
   case that the template does not have (left off, first-listed, query).
3. The design chat asked once whether any AI chat or AI feature had seen
   the five notes or his codes before the upload. The author answered
   that an AI had done the formatting. How the five cases were coded is
   the author's own statement: he chose the codes by hand with the
   FY2027 code book, the Tabular notes and the Official Guidelines, with
   no AI draft, and an AI chat then did the formatting of the answers
   file. An AI chat therefore handled his codes before the answers were
   final, and the remark lines are in its wording. Two conditions stated
   before the draw were not met: that every AI chat be closed, and that
   he type his codes into the answers file himself. The result is not
   called blind. Nothing can verify the method.
4. A listing showed that the answers file the draw had written on the
   author's machine was still the empty template, unchanged since the
   draw. The filled file was made somewhere else, and the file on the
   machine was never filled in.
5. The uploaded file was compared with the gold by a script. It was the
   first step that read any gold file. The script held the text of the
   uploaded file, checked by its sha256, and it refused to run unless
   the answers file on the machine was still the empty template.
6. The author ruled on the two differences (below). The draw had been
   made, so its result is reported as it came out.

### Result

Compared and counted as in the first re-check.

Counted: the uploaded file.

| Case | Answer | Gold codes | Gold optional | Exact | First-listed | Missing | Extra | Optional given |
|---|---|---|---|---|---|---|---|---|
| b-ortho-005 | D66, M36.2 | D66, M36.2 | - | yes | yes | - | - | - |
| b-ophtho-001 | E11.3511, E11.3292, Z79.4 | E11.3511, E11.3292, Z79.4, Z79.84 | - | NO | yes | Z79.84 | - | - |
| b-gi-002 | K21.00 | K21.00 | R13.10 | yes | yes | - | - | - |
| b-ent-002 | H66.011 | H66.011 | - | yes | yes | - | - | - |
| b-ed-001 | S52.501A, W11.XXXA | S52.501A, W11.XXXA, Y92.014, Y93.H9 | Y99.8 | NO | yes | Y92.014, Y93.H9 | - | - |

Exact: 3 of 5. First-listed: 5 of 5.

### The two differences, and the rulings

On b-ophtho-001 the re-check gave E11.3511, E11.3292 and Z79.4; the gold
has Z79.84 as well. The remark in the answers file names Z79.4 for
long-term insulin use under Section I.C.4.a.3. It does not mention
Z79.84.

On b-ed-001 the re-check gave S52.501A and W11.XXXA; the gold has
Y92.014 (place of occurrence) and Y93.H9 (activity) as well. The remark
in the answers file was that activity codes had been considered and left
off because the note gives no activity code that changes the injury or
the external cause assignment. The file has no remark on the place code.

The author's ruling, made on 2026-12-02 after he saw the gold: the gold
stands on both cases, and the three omissions are errors of the
re-check. The grounds were put to him by the design chat from the gold
files and the guidelines text, and he agreed:

- Z79.84 belongs. Section I.C.4.a.3 of the FY2027 Official Guidelines
  says that when a patient is treated with both oral hypoglycemic drugs
  and insulin, both Z79.4 and Z79.84 are assigned. The gold file names
  dropping Z79.84 because the patient is on insulin as a trap of this
  case.
- Y92.014 and Y93.H9 belong. Sections I.C.20.b and I.C.20.c assign a
  place of occurrence code and an activity code once, at the initial
  encounter. By the gold file, the note documents the patient's own
  single-family home and its driveway, and that he was painting the
  outside of the house. The guidelines set no national requirement to
  report external cause codes; the task, the one the models were given,
  asks for them where the note supports them.

`data/gold/b-ophtho-001.json` and `data/gold/b-ed-001.json` hold the
citations.

### The counted answers file

As uploaded, with trailing spaces removed. The sha256 of the file is
1056578254a897321de4892412743ae8e539e95c5f57834ccf25931ac1ea62bf; that
of the empty template the draw wrote is
e1de244cf5fb3c007af79abb2ec3aaacabcefc99681b4b2683cb3d16495eaa32. The
remark lines are in the wording of the AI chat that formatted the file,
and they were not checked against the code set.

~~~~
# Re-check answers, second draw, by mdzAI14, 2026-12-02. ICD-10-CM FY2027 (October 1, 2026 release).
# codes: the codes you would report, in reporting order, separated by commas.
# optional: a code you see as defensible either way. It is shown, not counted.
# Leave a line empty after the colon if there is nothing to put there.
# how coded: one line in your own words on how you coded these five.
how coded: by hand with the FY2027 code book, Tabular notes and Official Guidelines; no AI draft

b-ortho-005 codes: D66, M36.2
b-ortho-005 optional:
b-ortho-005 left off: none; M36.2 carries a code-first note for factor VIII deficiency (D66), so D66 is sequenced first and M36.2 follows for the right-knee hemophilic arthropathy.
b-ortho-005 first-listed: sure
b-ortho-005 query: none

b-ophtho-001 codes: E11.3511, E11.3292, Z79.4
b-ophtho-001 optional:
b-ophtho-001 left off: E11.3512 was considered but the left eye has mild nonproliferative disease without macular edema, so E11.3292 is the correct left-eye code. Z79.4 is required for long-term insulin use under Section I.C.4.a.3.
b-ophtho-001 first-listed: sure
b-ophtho-001 query: none

b-gi-002 codes: K21.00
b-gi-002 optional:
b-gi-002 left off: K20.0 was considered and left off because K21.00 already identifies GERD with esophagitis, without bleeding; the Excludes1 note prevents coding K20.- separately when GERD with esophagitis is the confirmed diagnosis.
b-gi-002 first-listed: sure
b-gi-002 query: none

b-ent-002 codes: H66.011
b-ent-002 optional:
b-ent-002 left off: H72.821 was considered and left off because H72.- has an Excludes1 note against acute suppurative otitis media with rupture of the tympanic membrane (H66.01-); the perforation here is from the ear infection, so the combination code H66.011 is correct and H72.821 is not separately reportable.
b-ent-002 first-listed: sure
b-ent-002 query: none

b-ed-001 codes: S52.501A, W11.XXXA
b-ed-001 optional:
b-ed-001 left off: Y93.- activity codes were considered and left off because the note does not provide a reportable activity code that changes the injury or external-cause assignment.
b-ed-001 first-listed: sure
b-ed-001 query: none
~~~~

### What this cannot show

- It is the same coder. Agreement with his own earlier work is not an
  independent check of the gold.
- It is not called blind, and how the cases were coded cannot be
  verified, for the reasons given under "What happened".
- He had verified the gold of the same cases in November 2026, so memory
  may account for some of the agreement.
- It came two days after the first re-check, whose result he knew.
- Five of 25 cases is a small sample: one case is 20 points. Both
  re-checks together cover 10 of the 25.
- The draw and comparison scripts and this record were written by an AI
  assistant (Claude Fable 5.2, in a design chat). By his statement the
  codes in the counted file are the author's; the rulings and the
  statement of how the cases were coded are his.

## Third re-check, 2026-12-02

### In short

- Five more Part B cases, one per specialty, were drawn with the same
  seed from the cases the first two draws had left.
- The answers file holds codes only. Its "how coded" line says that the
  author coded by hand, with the FY2027 code book, the Tabular notes and
  the Official Guidelines and no AI draft. That is his own statement.
- The re-check is not called blind. The answers file the draw wrote on
  the author's machine was never filled in, so one condition stated
  before the draw was not met, and the author did not say where the
  uploaded file was made or whether the other conditions were met (see
  "What happened").
- His codes matched the gold exactly on 2 of the 5 cases, and the
  first-listed code on all 5.
- On b-ophtho-002 he left off one of the two gold codes. On b-ortho-004
  and on b-gi-001 he gave one code more than the gold. He ruled all
  three differences errors of the re-check. No gold file was changed and
  no run was re-scored.

### Rules and conditions fixed before the draw

The counting rules are those of the first re-check ("Rules fixed before
the draw" in its part).

The conditions were stated in the design chat before the draw, and the
draw script wrote them into the file that holds the five notes. As
written there:

~~~~
- Coded by mdzAI14 alone, in one sitting, from the notes in this file.
- Closed while coding: his coding chat, every other AI chat, and the AI suggestions
  of his coding software. The design chat is not asked about these cases.
- No AI reads these notes or his codes, and no AI drafts, checks, words or formats
  any part of the answers file, before the comparison with the gold.
- Not opened while coding: the gold files, the results, and anything else in the
  repo or the project docs that shows codes for these cases.
- Allowed: the code book, the Official Guidelines, plain encoder lookups, and the
  repo's lookup command line (python -m medcode_eval.codeinfo), which prints what
  the code set's files say about a code. The rules checker is not used.
- He types his codes himself, in a plain text editor on the machine, into the
  answers file this draw wrote. Only its lines are filled in; no line is added.
- The answers are final when that file is uploaded to the design chat.
  A correction made after the gold is seen is a ruling, not a result.
- The result is reported whatever it shows. If a condition is not met, the record
  says which one. No time of day goes into the public record.
- What this is not: a second coder. He verified the gold of these cases in
  November 2026, and he knows the results of the first two re-checks.
~~~~

### The draw

Made by a script that read `data/cases/` only. It wrote the conditions,
its record and the five notes into one file, and an empty answers file
beside it. Its record, as written:

~~~~
HEAD c89ef105b0e0c29185bef45644fdab8280204551
Rule: one random.Random(20261001); specialties in the order
ortho, ophtho, gi, ent, ed; ids sorted. Its first ten rng.choice calls are the draws of
2026-11-30 (one per specialty over all five ids) and of 2026-12-02 (one per specialty
over the four ids left), and are reproduced here as a check. Its next five rng.choice
calls, one per specialty over the three ids not drawn before, are this draw.
Python 3.12.3

First draw (2026-11-30), reproduced: b-ortho-002, b-ophtho-003, b-gi-003, b-ent-005, b-ed-005
Second draw (2026-12-02), reproduced: b-ortho-005, b-ophtho-001, b-gi-002, b-ent-002, b-ed-001

ortho   b-ortho-001 b-ortho-003 b-ortho-004  ->  b-ortho-004
ophtho  b-ophtho-002 b-ophtho-004 b-ophtho-005  ->  b-ophtho-002
gi      b-gi-001 b-gi-004 b-gi-005  ->  b-gi-001
ent     b-ent-001 b-ent-003 b-ent-004  ->  b-ent-001
ed      b-ed-002 b-ed-003 b-ed-004  ->  b-ed-003

sha256 of the five case files (each equal to the file at tag v0.1.0):
26b062622ae34684f0c8c8bd157850d2335211eed05884ed0c092fe2763b55eb  data/cases/b-ortho-004.md
3182dfd5a17c397aeb13a13f50ff71fd6aa719cedc7c30ae4d09ec0628b66da7  data/cases/b-ophtho-002.md
8463b6e3fc3f4840f49dbae4e2f26620fcad0a9b39eb526bf115f6e91151d74a  data/cases/b-gi-001.md
b06a2538049cd4a03415f276c643d962df3ccc42c5c7070e9790b97293ac28f2  data/cases/b-ent-001.md
e939603ba19cdc04e4c32d3ed095ebc305c4e0f0e969c94cfa6109bdd5b60b94  data/cases/b-ed-003.md
~~~~

### What happened

On 2026-12-02, after the second re-check had been committed, in this
order:

1. The draw.
2. An answers file was uploaded to the design chat. It is the template
   with text added after the colons only: no line was added, and it has
   no remarks. Its "how coded" line reads: "by hand with the FY2027 code
   book, Tabular notes and Official Guidelines; no AI draft".
3. The uploaded file was compared with the gold by a script. It was the
   first step that read any gold file. The script held the text of the
   uploaded file, checked by its sha256. It also read the answers file
   the draw had written on the author's machine: that file was still the
   empty template, unchanged since the draw. The uploaded file was made
   somewhere else.
4. So one condition stated before the draw was not met: that he type his
   codes, on the machine, into the answers file the draw wrote. The
   design chat asked, once before the comparison and once after it,
   where the file had been filled in and whether any AI had been
   involved at any point. The author did not say. What there is on the
   method is the file's own "how coded" line. It is the author's
   statement, and nothing can verify it. The result is not called blind.
5. The author ruled on the three differences (below). The draw had been
   made, so its result is reported as it came out.

### Result

Compared and counted as in the first re-check.

Counted: the uploaded file.

| Case | Answer | Gold codes | Gold optional | Exact | First-listed | Missing | Extra | Optional given |
|---|---|---|---|---|---|---|---|---|
| b-ortho-004 | M51.16, M54.16 | M51.16 | - | NO | yes | - | M54.16 | - |
| b-ophtho-002 | H25.11 | H25.11, Z96.1 | Z98.42 | NO | yes | Z96.1 | - | - |
| b-gi-001 | K25.4, K29.01 | K25.4 | - | NO | yes | - | K29.01 | - |
| b-ent-001 | A40.0, J36 | A40.0, J36 | B95.0 | yes | yes | - | - | - |
| b-ed-003 | L03.115, I10 | L03.115, I10 | Z79.899 | yes | yes | - | - | - |

Exact: 2 of 5. First-listed: 5 of 5.

### The three differences, and the rulings

On b-ortho-004 the re-check gave M51.16 and M54.16; the gold is M51.16
alone. On b-ophtho-002 the re-check gave H25.11; the gold has Z96.1 as
well. On b-gi-001 the re-check gave K25.4 and K29.01; the gold is K25.4
alone. The answers file holds codes only, so there is no remark on any
of them.

The author's ruling, made on 2026-12-02 after he saw the gold: the gold
stands on all three cases, and the three differences are errors of the
re-check. The grounds were put to him by the design chat from the gold
files, and he agreed:

- M54.16 does not belong. By the gold file, the provider states that the
  radiculopathy is due to the disc herniation, one code covers a lumbar
  disc disorder with radiculopathy, and M54.1 has an Excludes1 note for
  radiculopathy with a lumbar disc disorder.
- Z96.1 belongs. By the gold file, pseudophakia is the provider's stated
  diagnosis for the left eye, and Section I.C.21.c.3 of the FY2027
  Official Guidelines is cited for the status code of the intraocular
  lens.
- K29.01 does not belong. By the gold file, K25.4 and K29.01 each have
  an Excludes1 note for the other's category, the two conditions in this
  note are related, and Section I.A.12.a is cited: two such codes are
  not reported together unless the conditions are unrelated. K29.01 with
  K25.4 is also what the README reports for Claude Opus 5.5 on this
  case, in both of its runs.

`data/gold/b-ortho-004.json`, `data/gold/b-ophtho-002.json` and
`data/gold/b-gi-001.json` hold the citations.

### The counted answers file

As uploaded, with trailing spaces removed. The sha256 of the file is
e0110be99a30cccf772d4aa259505afa3f389be2b8ccbabea4571bf5d2119a8f; that
of the empty template the draw wrote, which is the file still on the
author's machine, is
5a741272f6563cfb0c7e49df6e95c31510940f89dc28d5bdfd4e90e39d9574eb.

~~~~
# Re-check answers, third draw, by mdzAI14, 2026-12-02. ICD-10-CM FY2027 (October 1, 2026 release).
# Type into this file yourself, on the machine, in a plain text editor. Fill in the lines below; add no lines.
# codes: the codes you would report, in reporting order, separated by commas.
# optional: a code you see as defensible either way. It is shown, not counted. Leave it empty if there is none.
# how coded: one line in your own words on how you coded these five.
how coded: by hand with the FY2027 code book, Tabular notes and Official Guidelines; no AI draft

b-ortho-004 codes: M51.16, M54.16
b-ortho-004 optional:

b-ophtho-002 codes: H25.11
b-ophtho-002 optional:

b-gi-001 codes: K25.4, K29.01
b-gi-001 optional:

b-ent-001 codes: A40.0, J36
b-ent-001 optional:

b-ed-003 codes: L03.115, I10
b-ed-003 optional:
~~~~

### What this cannot show

- It is the same coder. Agreement with his own earlier work is not an
  independent check of the gold.
- It is not called blind, and how the cases were coded cannot be
  verified, for the reasons given under "What happened".
- He had verified the gold of the same cases in November 2026, so memory
  may account for some of the agreement.
- It came on the same day as the second re-check, and he knew the
  results of the first two.
- Five of 25 cases is a small sample: one case is 20 points. The three
  re-checks together cover 15 of the 25.
- The draw and comparison scripts and this record were written by an AI
  assistant (Claude Fable 5.2, in a design chat). By his statement the
  codes in the counted file are the author's; the rulings are his.

## Fourth re-check, 2026-12-02

### In short

- Five more Part B cases, one per specialty, were drawn with the same
  seed from the cases the first three draws had left.
- This time the draw script itself asked for the codes, one note at a
  time, in a terminal on the author's machine, and wrote the answers
  file. The file handed to the design chat is that file, byte for byte.
- At the script's prompts the author stated that all the conditions were
  met and that he coded with tabular coding software and no AI. On that
  statement the re-check is called blind. Nothing can verify the
  statement.
- His codes matched the gold exactly on all 5 cases, and the
  first-listed code on all 5.
- There was no difference to rule on. No gold file was changed and no
  run was re-scored.

### Rules and conditions fixed before the draw

The counting rules are those of the first re-check ("Rules fixed before
the draw" in its part).

The conditions were stated in the design chat before the draw. The draw
script wrote them into the file that holds the five notes and showed
them on the screen before the first note. As written there:

~~~~
- Coded by mdzAI14 alone, in one sitting, from the notes as this script shows them.
- No AI at any point: his coding chat, every other AI chat and the AI suggestions of his
  coding software are closed, and no AI reads these notes or his codes or helps with them.
  The design chat is not asked about these cases.
- Not opened while coding: the gold files, the results, and anything else in the
  repo or the project docs that shows codes for these cases.
- Allowed: the code book, the Official Guidelines, plain encoder lookups, and the
  repo's lookup command line (python -m medcode_eval.codeinfo), which prints what
  the code set's files say about a code. The rules checker is not used.
- He types his codes himself at the prompts of the draw script, in a terminal on the
  machine. The script writes the answers file from what he types, once.
- The answers are final when the script has written that file. He uploads that file to
  the design chat. A correction made after the gold is seen is a ruling, not a result.
- The result is reported whatever it shows. If a condition is not met, the record
  says which one. No time of day goes into the public record.
- What this is not: a second coder. He verified the gold of these cases in
  November 2026, and he knows the results of the first three re-checks.
~~~~

### The draw

Made by a script that read `data/cases/` only. It wrote the conditions,
its record and the five notes into one file. Its record, as written:

~~~~
HEAD 72ed0243e9f40545764d0bec9e067b81d056030d
Rule: one random.Random(20261001); specialties in the order
ortho, ophtho, gi, ent, ed; ids sorted. Its first fifteen rng.choice calls are the three
earlier draws (each one per specialty over the ids not drawn before) and are
reproduced here as a check. Its next five rng.choice calls, one per specialty over
the two ids not drawn before, are this draw.
Python 3.12.3

First draw (2026-11-30), reproduced: b-ortho-002, b-ophtho-003, b-gi-003, b-ent-005, b-ed-005
Second draw (2026-12-02), reproduced: b-ortho-005, b-ophtho-001, b-gi-002, b-ent-002, b-ed-001
Third draw (2026-12-02), reproduced: b-ortho-004, b-ophtho-002, b-gi-001, b-ent-001, b-ed-003

ortho   b-ortho-001 b-ortho-003  ->  b-ortho-003
ophtho  b-ophtho-004 b-ophtho-005  ->  b-ophtho-004
gi      b-gi-004 b-gi-005  ->  b-gi-005
ent     b-ent-003 b-ent-004  ->  b-ent-003
ed      b-ed-002 b-ed-004  ->  b-ed-004

sha256 of the five case files (each equal to the file at tag v0.1.0):
11aeb8cc4bcb948de4e9e70857343580c8f6a1c9bdee7a64563a8b0406713455  data/cases/b-ortho-003.md
e3f635f7b40cf2ba650151edd9146f57ff21d2145554c8800a261f38137e7a04  data/cases/b-ophtho-004.md
37fea61e67a342475d2f59f8fd3b60b7c0160b9ad3229592a279bf643c17d43a  data/cases/b-gi-005.md
a12599cd03df18483255aa368cc56d45f5a0ed4ee9f4aa3815330af968e45adf  data/cases/b-ent-003.md
ed791726aeaa36f87b610efcafe2b4f4bc0b1d7c1581768be2be73450b4ec0d2  data/cases/b-ed-004.md
~~~~

### What happened

On 2026-12-02, after the third re-check had been committed, in this
order:

1. The draw. The same script then showed the conditions, the task and
   the five notes, one at a time, in a terminal on the author's machine.
   For each note it asked for the codes, and for a code the author saw
   as defensible either way.
2. The script asked two questions and kept the answers as typed. How the
   five were coded: "I used [product name] tabular coding software and
   no AI" (the name of a commercial product is left out here). Whether
   all the conditions were met: "yes".
3. The script showed everything that had been typed. On the author's
   "yes" it wrote the answers file, once.
4. The author uploaded the answers file to the design chat.
5. The answers were compared with the gold by a script. It was the first
   step that read any gold file. The script held the sha256 of the
   uploaded file and compared the answers file on the author's machine
   only because it was that file, byte for byte.
6. So the one condition a script can check was met: the codes were typed
   at the prompts of the draw script on the machine. That the other
   conditions were met, no AI at any point among them, is the author's
   statement, and nothing can verify it. On that statement the result is
   called blind.

### Result

Compared and counted as in the first re-check. The codes were typed in
lower case and are shown here in upper case.

Counted: the file the script wrote.

| Case | Answer | Gold codes | Gold optional | Exact | First-listed | Missing | Extra | Optional given |
|---|---|---|---|---|---|---|---|---|
| b-ortho-003 | M80.051A, I10 | M80.051A, I10 | Z79.899, W18.30XA, Y92.009, Y93.01, Y99.8 | yes | yes | - | - | - |
| b-ophtho-004 | L71.9, H10.823 | L71.9, H10.823 | - | yes | yes | - | - | - |
| b-gi-005 | K25.3, T39.315A | K25.3, T39.315A | - | yes | yes | - | - | - |
| b-ent-003 | J35.3 | J35.3 | - | yes | yes | - | - | - |
| b-ed-004 | N13.2 | N13.2 | - | yes | yes | - | - | - |

Exact: 5 of 5. First-listed: 5 of 5.

In all five cases the codes are also in the gold's order. There was no
difference, so the author made no ruling.

On b-gi-005 the author named Z79.1 as a code he sees as defensible
either way. Such a code is shown and not counted. The gold of b-gi-005
does not have Z79.1, as a code or as an optional code, and the gold file
was not changed.

### The counted answers file

As the script wrote it, with one change: in the "how coded" line the
name of a commercial product is replaced by "[product name]", because
this repository does not name the author's coding software. The sha256
of the file as written is
b5e244fd8e0d9bcc7e2ce8c4f8a26309344348e68e8355d0d9060e66445b5e78.

~~~~
# Re-check answers, fourth draw, by mdzAI14, 2026-12-02. ICD-10-CM FY2027 (October 1, 2026 release).
# Written once by the draw script from what was typed at its prompts in a terminal on the machine.
# codes: the codes he would report, in reporting order. optional: defensible either way; shown, not counted.
how coded: I used [product name] tabular coding software and no AI
conditions met: yes

b-ortho-003 codes: m80.051a,i10
b-ortho-003 optional: none

b-ophtho-004 codes: l71.9,h10.823
b-ophtho-004 optional:

b-gi-005 codes: k25.3,t39.315a
b-gi-005 optional: z79.1

b-ent-003 codes: j35.3
b-ent-003 optional:

b-ed-004 codes: n13.2
b-ed-004 optional:
~~~~

### What this cannot show

- It is the same coder. Agreement with his own earlier work is not an
  independent check of the gold.
- It is called blind on the author's statement only. A script can see
  where the codes were typed. It cannot see what else was open while he
  coded.
- He had verified the gold of the same cases in November 2026, so memory
  may account for some of the agreement.
- It came on the same day as the second and the third re-check, and he
  knew the results of the first three.
- Five of 25 cases is a small sample: one case is 20 points. The four
  re-checks together cover 20 of the 25.
- The draw and comparison scripts and this record were written by an AI
  assistant (Claude Fable 5.2, in a design chat). The codes in the
  counted file were typed by the author at the script's prompts; the two
  statements in it are his.

## Fifth re-check, 2026-12-02

### In short

- The last five Part B cases, one per specialty. Nothing was left to
  draw by chance.
- As in the fourth re-check, the script asked for the codes, one note at
  a time, in a terminal on the author's machine, and wrote the answers
  file. The file handed to the design chat is that file, byte for byte.
- At the script's prompts the author stated that all the conditions were
  met and that he coded with coding software and no AI. On that
  statement the re-check is called blind. Nothing can verify the
  statement.
- His codes matched the gold exactly on 3 of the 5 cases, and the
  first-listed code on 4.
- On b-gi-004 he gave K40.9, which is not a billable code in the FY2027
  order file, where the gold has K40.90. On b-ent-004 he gave two codes
  more than the gold. He ruled both differences errors of the re-check.
  No gold file was changed and no run was re-scored.

### Rules and conditions fixed before the draw

The counting rules are those of the first re-check ("Rules fixed before
the draw" in its part).

The conditions were stated in the design chat before the draw. The
script wrote them into the file that holds the five notes and showed
them on the screen before the first note. As written there:

~~~~
- Coded by mdzAI14 alone, in one sitting, from the notes as this script shows them.
- No AI at any point: his coding chat, every other AI chat and the AI suggestions of his
  coding software are closed, and no AI reads these notes or his codes or helps with them.
  The design chat is not asked about these cases.
- Not opened while coding: the gold files, the results, and anything else in the
  repo or the project docs that shows codes for these cases.
- Allowed: the code book, the Official Guidelines, plain encoder lookups, and the
  repo's lookup command line (python -m medcode_eval.codeinfo), which prints what
  the code set's files say about a code. The rules checker is not used.
- He types his codes himself at the prompts of the draw script, in a terminal on the
  machine. The script writes the answers file from what he types, once.
- The answers are final when the script has written that file. He uploads that file to
  the design chat. A correction made after the gold is seen is a ruling, not a result.
- The result is reported whatever it shows. If a condition is not met, the record
  says which one. No time of day goes into the public record.
- What this is not: a second coder. He verified the gold of these cases in
  November 2026, and he knows the results of the first four re-checks.
~~~~

### The draw

Made by a script that read `data/cases/` only. One case per specialty
was left, so the rule left no choice. The script wrote the conditions,
its record and the five notes into one file. Its record, as written:

~~~~
HEAD e9eaa1aa8495c4b4a2241485db1652c1c27839ba
Rule: one random.Random(20261001); specialties in the order
ortho, ophtho, gi, ent, ed; ids sorted. Its first twenty rng.choice calls are the four
earlier draws (each one per specialty over the ids not drawn before) and are
reproduced here as a check. Its next five rng.choice calls, one per specialty over
the one id not drawn before, are this draw: the last five cases, with no choice left.
Python 3.12.3

First draw (2026-11-30), reproduced: b-ortho-002, b-ophtho-003, b-gi-003, b-ent-005, b-ed-005
Second draw (2026-12-02), reproduced: b-ortho-005, b-ophtho-001, b-gi-002, b-ent-002, b-ed-001
Third draw (2026-12-02), reproduced: b-ortho-004, b-ophtho-002, b-gi-001, b-ent-001, b-ed-003
Fourth draw (2026-12-02), reproduced: b-ortho-003, b-ophtho-004, b-gi-005, b-ent-003, b-ed-004

ortho   b-ortho-001  ->  b-ortho-001
ophtho  b-ophtho-005  ->  b-ophtho-005
gi      b-gi-004  ->  b-gi-004
ent     b-ent-004  ->  b-ent-004
ed      b-ed-002  ->  b-ed-002

sha256 of the five case files (each equal to the file at tag v0.1.0):
87499830f624f5cc6ca37cecab696187ff3e03462605cce3071d913a22cf86e2  data/cases/b-ortho-001.md
63e25ba4fdcaa207383e0d7e90c308bdb3eb4fb6395d46bf10ae14a68a37cfc4  data/cases/b-ophtho-005.md
331633e2ff3b0a9f8e2b947d3196629f0e05d661791929c55fb4c7d6c62cb536  data/cases/b-gi-004.md
1f9ccf61282da4c5d80766f899525aa93d2b3001c5a770941ebb8b3245752658  data/cases/b-ent-004.md
491b590c24c2daab059003c41473535ca2f63595e76275b5a2c7f13e7a0b9a30  data/cases/b-ed-002.md
~~~~

### What happened

On 2026-12-02, after the fourth re-check had been committed, in this
order:

1. The draw. The same script then showed the conditions, the task and
   the five notes, one at a time, in a terminal on the author's machine.
   For each note it asked for the codes, and for a code the author saw
   as defensible either way.
2. The script asked two questions and kept the answers as typed. How the
   five were coded: "Used [product name] propriatary coding software no
   AI" (the name of a commercial product is left out here; the spelling
   is as typed). Whether all the conditions were met: "yes".
3. The script showed everything that had been typed. On the author's
   "yes" it wrote the answers file, once.
4. The author uploaded the answers file to the design chat.
5. The answers were compared with the gold by a script. It was the first
   step that read any gold file. The script held the sha256 of the
   uploaded file and compared the answers file on the author's machine
   only because it was that file, byte for byte.
6. So the one condition a script can check was met: the codes were typed
   at the prompts of the script on the machine. That the other
   conditions were met, no AI at any point among them, is the author's
   statement, and nothing can verify it. On that statement the result is
   called blind.
7. The author ruled on the two differences (below).

### Result

Compared and counted as in the first re-check. The codes were typed in
lower case and are shown here in upper case.

Counted: the file the script wrote.

| Case | Answer | Gold codes | Gold optional | Exact | First-listed | Missing | Extra | Optional given |
|---|---|---|---|---|---|---|---|---|
| b-ortho-001 | M17.11 | M17.11 | - | yes | yes | - | - | - |
| b-ophtho-005 | H10.811 | H10.811 | - | yes | yes | - | - | - |
| b-gi-004 | K40.9 | K40.90 | - | NO | NO | K40.90 | K40.9 | - |
| b-ent-004 | S01.411D, V18.4XXD, Y92.410, Y93.55 | S01.411D, V18.4XXD | - | NO | yes | - | Y92.410, Y93.55 | - |
| b-ed-002 | A41.9, N39.0 | A41.9, N39.0 | R41.0 | yes | yes | - | - | - |

Exact: 3 of 5. First-listed: 4 of 5.

On b-ent-004 the author named Y92.414 as a code he sees as defensible
either way. Such a code is shown and not counted. The gold of b-ent-004
does not have Y92.414, as a code or as an optional code, and the gold
file was not changed.

### The two differences, and the rulings

On b-gi-004 the re-check gave K40.9; the gold is K40.90. K40.9 is not a
billable code in the FY2027 order file. This is the one case of the 25
where the first-listed code does not match. On b-ent-004 the re-check
gave S01.411D, V18.4XXD, Y92.410 and Y93.55; the gold is S01.411D and
V18.4XXD. The answers file has no remarks.

The author's ruling, made on 2026-12-02 after he saw the gold: the gold
stands on both cases, and the two differences are errors of the
re-check. The grounds were put to him by the design chat from the gold
files, the order file and the guidelines text, and he agreed:

- K40.90 is the code of b-gi-004. K40.9 cannot be reported as typed. By
  the gold file, the note documents a reducible right inguinal hernia
  with no obstruction and no gangrene, and no previous repair on either
  side, so the hernia is unilateral.
- Y92.410 and Y93.55 do not belong. Sections I.C.20.b and I.C.20.c of
  the FY2027 Official Guidelines assign a place of occurrence code and
  an activity code once, at the initial encounter. By the gold file,
  this is a follow-up visit three weeks after the repair, and place of
  occurrence and activity codes are named as a trap of this case. In the
  second re-check the same two sections were missed the other way: on
  b-ed-001, an initial encounter, the place and activity codes were left
  off.

`data/gold/b-gi-004.json` and `data/gold/b-ent-004.json` hold the
citations.

### The counted answers file

As the script wrote it, with one change: in the "how coded" line the
name of a commercial product is replaced by "[product name]", because
this repository does not name the author's coding software. The sha256
of the file as written is
3583786494851269f1d265731ca9d833c12658487a297041f49dab2c5bd7912a.

~~~~
# Re-check answers, fifth draw, by mdzAI14, 2026-12-02. ICD-10-CM FY2027 (October 1, 2026 release).
# Written once by the draw script from what was typed at its prompts in a terminal on the machine.
# codes: the codes he would report, in reporting order. optional: defensible either way; shown, not counted.
how coded: Used [product name] propriatary coding software no AI
conditions met: yes

b-ortho-001 codes: m17.11
b-ortho-001 optional:

b-ophtho-005 codes: h10.811
b-ophtho-005 optional:

b-gi-004 codes: k40.9
b-gi-004 optional:

b-ent-004 codes: s01.411d,v18.4xxd,y92.410,y93.55
b-ent-004 optional: y92.414

b-ed-002 codes: a41.9,n39.0
b-ed-002 optional:
~~~~

### What this cannot show

- It is the same coder. Agreement with his own earlier work is not an
  independent check of the gold.
- It is called blind on the author's statement only. A script can see
  where the codes were typed. It cannot see what else was open while he
  coded.
- He had verified the gold of the same cases in November 2026, so memory
  may account for some of the agreement.
- It came on the same day as the second, third and fourth re-check, and
  he knew the results of the first four.
- Five of 25 cases is a small sample: one case is 20 points. With this
  re-check every Part B case has been coded twice, both times by the
  same coder.
- The draw and comparison scripts and this record were written by an AI
  assistant (Claude Fable 5.2, in a design chat). The codes in the
  counted file were typed by the author at the script's prompts; the two
  statements in it and the rulings are his.

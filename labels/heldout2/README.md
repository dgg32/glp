# Final test set: 15 labels, K01 to K15

`../heldout/` became a pilot round: its annotation had to be corrected after the models had run, and Claude helped with the
corrections. This set repeats the test cleanly. Everything below was fixed on 2026-12-25, before the labels were drawn.

## Order of work

1. Rules clarified (`../GUIDELINES.md`, rules 12 to 21) and prompt `../prompts/extract-v2.md` written with the same rules,
   both frozen by the commit that adds this file. Reader A2, prompt extract-v1 and `../shapes.ttl` stay as they were.
2. Labels drawn by `scripts/draw_heldout_labels.py heldout2`: the rule of the pilot round with a new seed, without any
   active substance of the earlier sets. There is one draw.
3. `reference.xlsx` filled in by one person, **alone**: no language model, no question to Claude, not even a general one.
4. The annotation is committed. Then every reader runs once: A0, A1, A2, and Opus 5.6 and Haiku 5.5 with both prompts, three
   runs each.
5. The results are reported as they are, beside those of the pilot round. **This is the last round.** The reference is not
   changed after the runs; errors found later are listed separately.

The main comparison is prompt v2, because it follows the same rules as the annotator. Prompt v1 shows what the rules add.

If a second person annotates the labels independently, their sheet is `reference_second.xlsx`, made before anybody compares.
The agreement of the two is reported; `reference.xlsx` stays the reference.

## How to annotate

Follow `../GUIDELINES.md`, rules 1 to 21. For each label:

1. Count the indications in the full text: numbered sections, bullets, "or". Each one needs a row.
2. For each, ask which diseases the patient **must already have**. All of them go into condition and also_required.
3. Stages and subtypes stay in the quote. What the drug prevents stays in the quote.
4. Take the age only from the text.

If no rule covers a case, decide, and write the doubt into the remark.

`.venv/bin/python scripts/label_sets.py heldout2` checks the sheet: short names, ages, exact quotes, labels without a row, and
the SHACL rules that the readers have to pass as well. It prints row numbers, never label text.

## What happened (2026-12-25 and 26)

- Commit 5bf15e9: the annotation (25 rows), before any run. Before that, Claude checked its form only (row numbers, an inexact
  and an empty quote). The annotator fixed both and added one row.
- **Questions before the annotation**: after the draw, but before opening the label texts (as the annotator confirmed on
  2026-12-26), the annotator asked Claude five general questions: CVRisk or CVD, the rows of H10 (answered with H13 as well), `OTHER` twice in a row, whether a myocardial infarction
  is CVD, and two names of CKD. The answers used the frozen rules, invented examples and earlier labels, no text of this set.
  CVD and CKD do occur in it. The annotation itself was done alone, as step 3 asks.
- Every reader ran once (`runs/`; the language models three times per prompt). Scores: `scores.json`.
- The reference stays as it is. Doubts found afterwards, by Claude, which is the same model as one of the readers:
  - **K15**: the reference has the indications for acute coronary syndrome or an earlier infarction and for stent thrombosis. The
    models also give those for coronary artery disease and for acute stroke. The scorer does not show this, because all
    have the same condition, aim and age. "CVD + OTHER (stent thrombosis)" conflicts with rule 18: it is what is prevented.
  - **K09**: "type 2 diabetes mellitus or glucose intolerance" is one row in the reference; by rule 3 it may be two.
  - **K14**: hyperphosphatemia is named only in a section heading. Whether that counts, no rule says.

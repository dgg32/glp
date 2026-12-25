# Second test set: 15 labels nobody prepared for

The first 29 labels were known while the patterns, the SHACL rules and the guidelines were written. These 15 were not.
`scripts/draw_heldout_labels.py` drew them on 2026-12-23 by a rule that is written down there; there is no second draw.

## Order of work

1. Reader A2 frozen (commit 41617f7), then the labels drawn. *Done.*
2. The prompt of the LLM readers written and frozen without looking at these texts. *Written: `../prompts/extract-v1.md`;
   its commit is the freeze.*
3. `reference.xlsx` filled in by one person, **without help from a language model**, before any reader runs on the labels.
4. Every reader runs on the labels, and the results are reported as they are. Nothing is tuned afterwards.

Steps 2 and 3 do not depend on each other.

`.venv/bin/python scripts/label_sets.py heldout` checks the sheet for form (short names, ages, exact quotes, labels without a
row). It prints row numbers, never label text. The readers refuse to start before every label has a row.

## How to annotate

As in `../GUIDELINES.md`. If a rule does not cover a case, decide, and write the doubt into the remark. Do not ask Claude
about a text of this set; a general question with an invented example is fine.

These drugs treat more diseases than the first set. Four additions, written before anybody read the texts:

1. **Diseases that are not in the list** (high blood pressure, anemia, ...): condition `OTHER`, the name in the remark.
   Several of them with the same aim, age and further conditions go into **one row**, all names in the remark. The comparison
   sees only `OTHER`, so separate rows would add work and no information.
2. **A listed disease together with another one** ("anemia due to chronic kidney disease"): one row, condition `CKD`,
   also_required `OTHER`, the name in the remark. The patient has both.
3. **Aim**: `risk reduction` if the label says that the drug reduces a risk, `glycemic control` and `weight reduction` as
   before, `treatment` for everything else, e.g. lowering blood pressure or cholesterol.
4. **Ages under one year** ("1 month and older"): min_age `0`, the exact age in the remark. "Patients" without any age:
   min_age empty.

Different strengths of one product (XPHOZAH 10, 20, 30 mg) are one product: leave the column product empty.

## What happened (2026-12-25)

- Commit 955d677: the annotation, before any run (25 rows). It is kept as `reference_v1.xlsx`, its scores as `scores_v1.json`.
- Every reader ran once as planned (`runs/`; the language models three times each).
- After the runs the annotator corrected the sheet, because `also_required` was empty in every row, against addition 2 above.
  `reference.xlsx` (26 rows) and `scores.json` are this second version. **It is not blind**: Claude had reported the empty
  column and that the models mostly differed by a further condition. The article reports both versions.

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

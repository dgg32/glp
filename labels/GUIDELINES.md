# How to annotate the label texts

The reference set (`reference.xlsx`) is the yardstick for article 5. It has to be filled in by a person, from the label
text alone, **before** any model output is looked at. Otherwise the yardstick is influenced by what it measures.

One row = one thing the drug is indicated for, in one patient group. Labels state everything twice (full text and
summary): enter it once, from the full text.

The workbook has two sheets: `Labels` holds the 29 texts, `Reference` holds the annotations.

## Columns

| Column | What to enter |
|---|---|
| label | The label's number, L01 to L29 |
| product | Only if the label covers several products and the statement does not apply to all of them (e.g. Synjardy XR, Wegovy tablets). Empty means: all products of the label |
| condition | The condition the patient **must have**. One of the values below |
| also_required | Further conditions the same patient must have as well, separated by `;`. Same short names as in condition |
| aim | `glycemic control`, `risk reduction`, `weight reduction` or `treatment` |
| min_age | Youngest age allowed: `18` for adults, `10` for "10 years and older", empty if the label gives no number |
| component | Only if the statement is about one ingredient of a combination (e.g. empagliflozin in Synjardy) |
| quote | The words from the label that state it, copied exactly, as one continuous passage |
| remark | What no other column can hold: the name of an `OTHER` condition, a threshold, a doubt. Not scored |

Values for condition: `T2DM`, `T1DM`, `HeartFailure`, `CKD`, `CVD` (established cardiovascular disease), `CVRisk` (high
risk or several risk factors, without established disease), `DiabeticNephropathy`, `Obesity`, `Overweight`, `MASH`,
`OTHER` (explain in the remark).

## Rules for the difficult cases

1. **Condition, not outcome.** "To reduce the risk of hospitalization for heart failure in adults with type 2 diabetes"
   has the condition T2DM. Heart failure is what the drug prevents, not what the patient has. "...in adults with heart
   failure" has the condition HeartFailure. The same holds for stroke or end-stage kidney disease (ESKD): an outcome
   appears only in the quote.
2. **"Type 2 diabetes and established cardiovascular disease"**: condition T2DM, also_required CVD.
3. **"Either ... or ..."** gives one row per alternative ("established CVD or multiple risk factors": two rows).
4. **Two age groups** ("adults and pediatric patients aged 10 years and older"): one row with the lower age. If each group
   has a different condition, one row per group.
5. **Limitations of Use are not indications.** "Not recommended in type 1 diabetes" gives no row.
6. **A limitation that narrows every indication** (Synjardy: "limited to patients with type 2 diabetes mellitus for all
   indications") adds T2DM to the required conditions in every row it affects. Which of the two conditions stands in
   condition and which in also_required makes no difference: T2DM + HeartFailure and HeartFailure + T2DM are the same.
7. **"Pediatric patients" without an age**: leave min_age empty and write "pediatric, no age" in the remark.
8. **One condition or two?** If a patient with only one of the conditions is covered, each condition gets its own row
   ("type 1 diabetes ... and ... type 2 diabetes"). If the patient needs both, it is one row with also_required. The word
   "and" alone does not decide it.
9. **"Diabetes mellitus" without a type**: two rows, T1DM and T2DM, with the same quote.
10. **Several products in one label**: if their statements say the same, one row with an empty product is enough. If they
    differ (e.g. in the age), one row per product. Naming every product in rows of its own is equivalent to leaving
    product empty.
11. **Thresholds and other restrictions** ("albuminuria greater than 300 mg/day", "at least one weight-related comorbid
    condition") have no column. They stay in the quote and may be noted in the remark.

## Rules added on 2026-12-25, after the pilot round

The first set was annotated with rules 1 to 11. The pilot round (`heldout/`) showed where they left room. Rules 12 to 21 are
for `heldout2/`; the prompt `prompts/extract-v2.md` says the same to the language models.

12. **Every indication gets a row.** Go through all numbered sections, bullets and "or" of the full text. What follows
    "indicated" counts. Background sentences do not, such as "lowering blood pressure reduces the risk of stroke" after an
    indication for high blood pressure.
13. **Diseases that are not in the list**: `OTHER`, the name in the remark. Several of them with the same aim, age and
    further conditions go into one row, all names in the remark, whether the patient needs one of them or all. `OTHER` is
    never entered twice in a row.
14. **A listed disease together with another one**, "gout due to CKD" or "gout in patients with CKD": condition CKD,
    also_required `OTHER`, remark "gout". The patient has both. A cause that is no disease (a medicine, an injury) stays in
    the quote.
15. **Stages, severity and subtypes** of a listed disease stay in the quote: "severe CKD", "CKD on dialysis", "heart failure
    with reduced ejection fraction", a genetic or otherwise named form of obesity without a separate disease as its cause.
    Fibrosis stages in MASH count as a stage. A subtype with a short name of its own gets that name.
16. **What belongs to CVD**: coronary artery disease, angina, acute coronary syndrome, an earlier heart attack or stroke,
    peripheral artery disease. Not CVD but `OTHER`: high blood pressure, atrial fibrillation and other arrhythmias, pulmonary
    hypertension, venous thrombosis, high cholesterol. Heart failure is `HeartFailure`.
17. **What belongs to CKD**: only what the label calls chronic kidney disease or kidney failure, or dialysis. A kidney disease
    with another name is `OTHER`, kidney disease caused by diabetes is `DiabeticNephropathy`. "CKD associated with type 2
    diabetes" is CKD + T2DM.
18. **Aim**: `risk reduction` if the indication itself is to reduce a risk or to prevent something; `glycemic control` and
    `weight reduction` as before; `treatment` for everything else, e.g. to lower blood pressure or cholesterol. What is
    prevented is an outcome, not a condition.
19. **A laboratory value or a symptom** that the drug changes ("to reduce serum phosphorus") is no condition. If the label
    names the disease ("hyperphosphatemia"), it is one.
20. **"A or B, C, and D"**: alternatives, one row each, unless the text ties B, C and D together, e.g. by a last item that
    refers back to the others ("and other risk factors") or by one section number or bullet for the whole group. Then A is
    one row and B + C + D another.
21. **Ages under one year** ("1 month and older"): min_age `0`, the exact age in the remark. An age that the label does not
    state stays empty: `18` needs the word "adults" or the number.

## Example (invented drug)

"EXAMPLEX is indicated to reduce the risk of stroke in adults with type 2 diabetes mellitus and established
cardiovascular disease."

| condition | also_required | aim | min_age | quote |
|---|---|---|---|---|
| T2DM | CVD | risk reduction | 18 | to reduce the risk of stroke in adults with type 2 diabetes mellitus and established cardiovascular disease |

## Comparing with model output

Condition and also_required are compared together, as one set without order. Differences in upper and lower case and in
spacing are ignored, an empty product stands for all products of the label, and
a quote from the full text or from the summary is accepted.

## How the reference set was made (2026-12-23)

One person annotated all 29 labels; no extraction model had been run on them. The set is, however, **not fully independent
of a language model**, because Claude helped in two ways:

- **During the annotation**, it answered questions and proposed rows for L01 (Basaglar), L05 (Invokamet), one statement of
  L03 (Farxiga) and the wording "diabetes mellitus" without a type (L13, L17, L22). Rules 8 to 11 come from these
  questions and from the review.
- **After the annotation**, it reviewed all labels. This led to changes in eight of them: a misspelled short name (L03,
  L14, L16, L25, L28), a missing row for Synjardy XR (L20, L21), and the split by product and the combined conditions of
  Wegovy (L27).

`reference_v1.xlsx` is the state before the review (68 rows), `reference.xlsx` the final one (73 rows).

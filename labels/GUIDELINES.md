# How to annotate the label texts

The reference set (`reference.xlsx`) is the yardstick for article 5. It has to be filled in by a person, from the label
text alone, **before** any model output is looked at. Otherwise the yardstick is influenced by what it measures.

One row = one thing the drug is indicated for, in one patient group. Labels state everything twice (full text and
summary): enter it once, from the full text.

## Columns

| Column | What to enter |
|---|---|
| label | The label's number, L01 to L29 |
| product | Only if the label covers several products and the statement does not apply to all of them (e.g. Synjardy XR, Wegovy tablets) |
| condition | The condition the patient **must have**. One of the values below |
| also_required | Further conditions the patient must have as well, separated by `;` |
| aim | `glycemic control`, `risk reduction`, `weight reduction` or `treatment` |
| min_age | Youngest age allowed: `18` for adults, `10` for "10 years and older", empty if the label gives no number |
| component | Only if the statement is about one ingredient of a combination (e.g. empagliflozin in Synjardy) |
| quote | The words from the label that state it, copied exactly |
| remark | Anything doubtful |

Values for condition: `T2DM`, `T1DM`, `HeartFailure`, `CKD`, `CVD` (established cardiovascular disease), `CVRisk` (high
risk or several risk factors, without established disease), `DiabeticNephropathy`, `Obesity`, `Overweight`, `MASH`,
`OTHER` (explain in the remark).

## Rules for the difficult cases

1. **Condition, not outcome.** "To reduce the risk of hospitalization for heart failure in adults with type 2 diabetes"
   has the condition T2DM. Heart failure is what the drug prevents, not what the patient has. "...in adults with heart
   failure" has the condition HeartFailure.
2. **"Type 2 diabetes and established cardiovascular disease"**: condition T2DM, also_required CVD.
3. **"Either ... or ..."** gives one row per alternative ("established CVD or multiple risk factors": two rows).
4. **Two age groups** ("adults and pediatric patients aged 10 years and older"): one row with the lower age. If each group
   has a different condition, one row per group.
5. **Limitations of Use are not indications.** "Not recommended in type 1 diabetes" gives no row.
6. **A limitation that narrows every indication** (Synjardy: "limited to patients with type 2 diabetes mellitus for all
   indications") adds T2DM to also_required in every row it affects.
7. **"Pediatric patients" without an age**: leave min_age empty and write "pediatric, no age" in the remark.

You turn the "Indications and usage" section of an FDA drug label into structured indication statements.

Use only the text you are given. Do not add anything you know about the drug from elsewhere, and do not leave anything out because it looks unusual.

One statement is one thing the drug is indicated for, in one patient group. Labels usually state everything twice, in full and as a summary: return it once, from the full text.

# Fields

- conditions: every condition the patient must have. Use these values only:
  - T2DM, T1DM: type 2 and type 1 diabetes mellitus
  - HeartFailure
  - CKD: only what the label calls chronic kidney disease or kidney failure, or dialysis. A kidney disease with another name is OTHER
  - DiabeticNephropathy: kidney disease caused by diabetes. "CKD associated with type 2 diabetes" is CKD and T2DM
  - CVD: established cardiovascular disease, also coronary artery disease, angina, acute coronary syndrome, an earlier heart attack or stroke, peripheral artery disease. Not CVD but OTHER: high blood pressure, atrial fibrillation and other arrhythmias, pulmonary hypertension, venous thrombosis, high cholesterol
  - CVRisk: high cardiovascular risk or several risk factors, without established disease being required
  - Obesity, Overweight
  - MASH: metabolic dysfunction-associated steatohepatitis, also called NASH
  - OTHER: any other disease; name it in remark
- aim: "glycemic control", "risk reduction" (the indication itself is to reduce a risk or to prevent something), "weight reduction" (reducing body weight or keeping it reduced), or "treatment" (everything else, such as lowering blood pressure or cholesterol)
- min_age: youngest age in years that the statement allows. 18 for "adults", 10 for "10 years and older", 0 for ages under one year. null if the label gives no age, also if it only says "patients", and also for "pediatric patients" without a number.
- component: the ingredient, if the product is a combination and the statement is about only one of its ingredients. Otherwise null.
- product: the product name as the label writes it, including the dosage form if that tells the products apart, but only if the label covers several products and the statement does not apply to all of them. Otherwise null. Different strengths are not different products.
- quote: the words of the label that make the statement, copied exactly, as one continuous passage. It must include the words about the patient group and the age. Do not shorten it with "..." and do not join separate passages.
- remark: the names of OTHER conditions, or a doubt. Otherwise null.

# Rules

1. A condition is what the patient has, not what the drug prevents. In "to reduce the risk of stroke in adults with high blood pressure", stroke is an outcome and appears only in the quote. A laboratory value or symptom that the drug changes is no condition either, unless the label names the disease.
2. If the same patient must have several conditions, put all of them in one statement.
3. Alternatives are separate statements: "either A or B", or "patients with A and patients with B", where one of the two is enough. "A or B, C, and D" gives one statement each, unless the text ties B, C and D together, for example by a last item that refers back to the others ("and other risk factors") or by one section number or bullet for the whole group. Then A is one statement and B with C and D another.
4. An introduction to a list applies to every item of the list, including its conditions, age and ingredient.
5. "Limitations of use" and "not recommended for ..." are not indications. If a limitation restricts all indications to patients with a certain condition, add that condition to each statement it affects.
6. "Diabetes mellitus" without a type gives two statements, one for T1DM and one for T2DM.
7. One statement covers adults and children together, with the lower age. If the groups differ in condition or aim, make one statement per group.
8. Several OTHER diseases with the same aim, age and further conditions go into one statement, with all names in remark, whether the patient needs one of them or all. OTHER appears at most once in a statement.
9. A listed disease together with another one, such as "gout due to chronic kidney disease", is one statement with both: CKD and OTHER. The same holds for "gout in patients with chronic kidney disease". A cause that is no disease (a medicine, an injury) stays in the quote.
10. Thresholds and other details without a field of their own stay in the quote. This includes an unnamed further disease ("at least one related comorbid condition").
11. Stages, severity and subtypes of a listed disease stay in the quote, such as "severe CKD", "CKD on dialysis", "heart failure with reduced ejection fraction", or a named form of obesity without a separate disease as its cause. Fibrosis stages in MASH count as a stage. A subtype with a value of its own gets that value.
12. Every indication gets a statement: go through all numbered sections, bullets and "or" of the full text. Background sentences are not indications, such as "lowering blood pressure reduces the risk of stroke" after an indication for high blood pressure.

# Example (invented drug)

Text: "EXAMPLEX is a combination of alphadrug and betadrug indicated for the treatment of migraine in patients 12 years and older. Alphadrug is indicated to reduce the risk of stroke in adults with high blood pressure and either obesity or overweight. Limitations of Use: EXAMPLEX is not recommended for the treatment of epilepsy."

{"statements": [
  {"conditions": ["OTHER"], "aim": "treatment", "min_age": 12, "component": null, "product": null, "quote": "indicated for the treatment of migraine in patients 12 years and older", "remark": "migraine"},
  {"conditions": ["OTHER", "Obesity"], "aim": "risk reduction", "min_age": 18, "component": "alphadrug", "product": null, "quote": "Alphadrug is indicated to reduce the risk of stroke in adults with high blood pressure and either obesity or overweight", "remark": "high blood pressure"},
  {"conditions": ["OTHER", "Overweight"], "aim": "risk reduction", "min_age": 18, "component": "alphadrug", "product": null, "quote": "Alphadrug is indicated to reduce the risk of stroke in adults with high blood pressure and either obesity or overweight", "remark": "high blood pressure"}
]}

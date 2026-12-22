<!-- Outline of article 5, 2026-12-22. Topic: FDA labels (decided 2026-12-22; the Japanese version is parked in
docs/article_japan_approvals_outline.md). Built so far: labels/ and scripts/fetch_labels.py. No model has run yet;
results marked TBD have to be measured. Style: no "you", no question-and-answer framing, no "I", short sentences bridged
with transitions, no "about me" framing. Target length 3,000-3,500 words. -->

# Article 5 outline

## Title options

1. **From FDA Label Text to a Governed Knowledge Graph**
   *An LLM reads the labels, SHACL guards the graph, and a hand-checked reference shows what still gets through*
2. **What SHACL Catches When an LLM Fills the Graph, and What It Misses**
3. **Approved for What, Exactly?**
   *Indications of diabetes drugs, from label text to RDF*

Recommendation: title 1. Title 2 if the error analysis becomes the strongest result.

## The point in one paragraph

The graph records only three indications: type 1 diabetes, type 2 diabetes and obesity. The labels say much more. An LLM
turns their text into structured facts, and each fact keeps its quote and its source. SHACL rejects malformed facts
before they enter the graph. A hand-checked reference set then shows what still gets through.

## Introduction

- **Hook.** For the graph, Jardiance is a type 2 diabetes drug and nothing else. Its label also names heart failure and
  chronic kidney disease.
- **Scale.** A keyword screen finds such statements in 15 of the 29 labels, which cover the 32 branded products.
  (Preliminary; replace with the count from the reference set.)
- **Series recap, two sentences.**
- **Key results up front.** Precision and recall (TBD), share of errors caught by SHACL (TBD).
- **Figure 1.** Pipeline: label text → LLM → candidate facts with quotes → quote check → SHACL → review → graph.

## 1. Which label counts

- openFDA holds several labels per brand, because repackagers publish their own, and theirs can be years old.
- **Jardiance (cache of 14 October 2026): 9 labels, 5 different texts.** Only 4 of the 9 mention chronic kidney disease.
  The current pipeline takes a majority vote, so a vote would drop a valid indication.
- **Wegovy: the graph used a repackager's label from April 2024.** Novo Nordisk's own label is in openFDA, but without
  the drug codes the pipeline searches by. It also covers MASH, a liver disease, which the older label lacks.
- **Ozempic: same problem.** The code search finds the tablet label from Novo Nordisk, but not its injection label.
- Decision: one pinned manufacturer label per brand, with version and SHA-256 (`labels/sources.csv`,
  `labels/manifest.json`).
- Lesson: provenance is part of the answer. A correct extraction from an outdated label is still wrong.

## 2. An indication is more than a disease name

- Three label sentences that a list of diseases cannot tell apart:
  - "...hospitalization for heart failure in adults **with heart failure**": heart failure is the condition.
  - "...hospitalization for heart failure in adults **with type 2 diabetes**...": heart failure is only the outcome.
  - "**Not recommended** ... in patients with type 1 diabetes mellitus": a limitation, not an indication.
- New class (working name `dm:IndicationStatement`): product, condition, further required conditions, aim, minimum age,
  quote, source label.
- `dm:hasIndication` stays and is derived from the statements, so existing queries keep working.
- New SKOS concepts with en/ja/zh labels and MeSH links: Heart Failure (D006333), Renal Insufficiency, Chronic
  (D051436), Cardiovascular Diseases (D002318), Overweight (D050177), Diabetic Nephropathies (D003928). MASH: check
  whether D065626 (Metabolic Dysfunction-Associated Steatotic Liver Disease) is an exact or only a broader match.
- **Code 1.** One Jardiance statement in Turtle.

## 3. Three readers

- **A. Pattern matching:** the current code, plus a fair version with the new terms added.
- **B. LLM alone:** fixed output structure, conditions only from the SKOS vocabulary, "OTHER" allowed.
- **C. LLM with checks:** the same output after the quote check and SHACL.
- The quote check needs no model: each quote must appear word for word in the label.
- Provenance (PROV-O) records the model, the prompt version and the label version.

## 4. SHACL as the gate

- Every statement has a condition, an aim, a quote and a source.
- The minimum age is a whole number from 0 to 18.
- Condition and aim fit together, e.g. `weight reduction` only with obesity or overweight.
- The component is an active ingredient of the product.
- A quote taken from "Limitations of Use" is rejected.
- Each rule gets a deliberately broken example, as before.
- **Figure 2.** One rejected statement in rdf_workbench.

## 5. What gets through

- Reference set: all 29 labels, annotated by hand before any model runs (`labels/reference.xlsx`,
  `labels/GUIDELINES.md`).
- **Table 1.** Precision and recall of A, B and C, three runs each for the LLM (TBD).
- **Table 2.** Errors by type and by the layer that caught them: quote check, SHACL, reviewer, nobody (TBD).
- Expected lesson, to be tested: SHACL finds facts with the wrong form. A plausible but wrong fact, such as an outcome
  entered as a condition, has the right form and passes.

## 6. What the graph can now answer

- Which SGLT2 inhibitors and GLP-1 drugs are indicated for heart failure or kidney disease.
- How much Connecticut prescribing goes to drugs with such an indication, by specialty (e.g. cardiology, nephrology).
- Caveats: the claims are from 2024 and the labels from 2025 and 2026. Part D does not say why a drug was prescribed.

## Conclusion

- The choice of source mattered before any model read a word.
- An LLM can fill a graph if every fact carries its quote and passes a gate.
- The gate checks form. People still have to check meaning, and the graph shows them where to look.

## Limits to state in the article

- 29 labels are a small set. The two Jentadueto, Janumet and Synjardy labels are nearly the same text.
- The 19 products without a brand label (mostly generics) keep the current method.
- One annotator, unless a second person checks a sample.
- The model may know these well-known labels from training. The quote check limits this but does not remove it.

## Sources and terms (checked 2026-12-22)

- [openFDA](https://open.fda.gov/license/): CC0, with rights of others in the material reserved. No permission needed
  from the FDA.

## Next steps

1. Fill in `labels/reference.xlsx` by hand. **No model output before this is done.**
2. Ontology and SKOS additions, SHACL rules with broken examples.
3. Extraction script and evaluation script.
4. Measure, then write.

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
- **A graph of its own** (decided 2026-12-23). The label graph has its own ontology, vocabulary, shapes and manifest in
  `labels/`. It reads the Connecticut files of articles 1-4 and changes nothing there.
- Class `lbl:IndicationStatement`: product, required conditions (one property, no order), aim, minimum age, ingredient,
  quote, source label (`lbl:DrugLabel`, with version and date).
- Shortcut `lbl:indicatedFor`, derived only from statements that require exactly one condition. Otherwise the graph would
  say that Wegovy is indicated for cardiovascular disease alone. OWL cannot derive it, because it cannot count under the
  open-world assumption.
- Ten conditions with en/ja/zh labels. MeSH matches eight exactly. For MASH it has only the broader MASLD (D065626,
  `skos:broadMatch`), for high cardiovascular risk only a neighbour (D000082742, `skos:closeMatch`).
- A trap in the vocabulary: MeSH files "Major Adverse Cardiac Events", an outcome, under Cardiovascular Diseases, so it is
  a synonym of the condition CVD. A reader that matches synonyms can confuse the two.
- **Code 1.** One Jardiance statement in Turtle.

## 3. Three readers

- **A. Pattern matching** (`scripts/read_labels_pattern.py`), three levels. F1 against the reference, 2026-12-23:

  | Reader | Condition names | Patient group | Whole statement |
  |---|---|---|---|
  | A0: code of articles 1-4, three diseases | 0.67 | 0.62 | 0 (returns names only) |
  | A1: same keyword search, ten conditions | 0.91 | 0.57 | 0 (returns names only) |
  | A2: patterns for the sentence structure | 1.00 | 1.00 | 1.00 |

- **A2 was written after its author had seen all 29 texts and the reference set.** Its first run reached 0.94 on whole
  statements, before two defects were fixed. The score shows how regular the label language is, not how A2 does on new
  labels. A fair comparison with B and C needs labels that nobody has looked at while writing patterns or prompts.
- More terms do not mean better patient groups: A1 finds more names than A0, but its patient groups are less often right.
- **B. LLM alone** (`scripts/read_labels_llm.py`, prompt `labels/prompts/extract-v1.md`): fixed output structure, conditions
  only from the vocabulary, "OTHER" allowed. One call per label, no tools, and no access to the reference set.
- **C. LLM with checks:** the same output after the SHACL gate, nothing repaired, so B minus C is the effect of the gate.
- Two models, a large and a small one: a gate can only show its worth where a reader makes mistakes.
- The quote check needs no model: each quote must appear word for word in the label.
- Provenance (PROV-O) records the model, the prompt version and the label version.

## 4. SHACL as the gate

- `labels/shapes.ttl`, 21 rules: 11 on statements (S), 5 on quotes (Q), 4 on labels (D), 1 on the shortcut (K).
- Every statement has a product, a condition, an aim, a quote and a source. The minimum age is a whole number from 0 to 18.
- Condition and aim fit together, e.g. `weight reduction` only with obesity or overweight (S9).
- The component is an active ingredient of the product (S7).
- "Obesity or overweight" in one statement is rejected, because it would mean both (S10).
- The quote must occur word for word in the label (Q2), must not come from "Limitations of Use" (Q3), and must contain the
  minimum age (Q4). The quote check of reader C is therefore part of SHACL and needs no code of its own.
- Each rule has a deliberately broken example (`tests/labels/broken-examples.ttl`), and all 73 reference statements pass.
- One more example is wrong and still passes: heart failure entered as the condition where it is only the outcome.
- **Figure 2.** One rejected statement in rdf_workbench.

## 5. What gets through

- Reference set: all 29 labels, annotated by hand before any model runs (`labels/reference.xlsx`,
  `labels/GUIDELINES.md`).
- **Table 1.** Precision and recall of A, B and C, three runs each for the LLM (TBD).
- **Table 2.** Errors by type and by the layer that caught them: quote check, SHACL, reviewer, nobody (TBD).
- **First set, 2026-12-23** (prompt frozen at commit e782f49, three runs each, F1 on whole statements):

  | Reader | B: LLM alone | C: after the gate |
  |---|---|---|
  | Claude Opus 5.6 | 0.98, 0.98, 0.98 | the same |
  | Claude Haiku 5.5 | 0.98, 0.97, 0.98 | 0.97, 0.96, 0.98 |

  - All six runs share one deviation, in the Wegovy label: "overweight in the presence of at least one weight-related comorbid
    condition" became Overweight + OTHER. `labels/GUIDELINES.md` (rule 11) says to leave the comorbid condition in the quote, and
    the prompt did not pass this rule on. It is a gap between two instructions more than a reading error. Without it, Opus
    has no error left, Haiku one (a wrong age for the Wegovy injection in one run).
  - No run took an outcome for a condition or a limitation for an indication. The keyword search A1 did take an outcome for
    a condition (heart failure in two labels).
  - The gate stopped 4 of Haiku's 216 statements, all for quotes that are not word for word: a dropped "®" twice, passages
    joined twice. Three of the four statements were right, so here the gate costs recall and gains nothing. It stopped none of
    the 219 statements of Opus.
  - These labels are too easy and too well known to separate the readers. The second set has to decide.
- **Second set, 2026-12-25** (prompt and A2 unchanged; first annotation committed at 955d677 before any run). F1 on whole
  statements, against two versions of the reference:

  | Reader | v1, alone | v1, after the gate | v2, alone | v2, after the gate |
  |---|---|---|---|---|
  | A2 (patterns) | 0.35 | 0.35 | 0.23 | 0.23 |
  | Claude Opus 5.6 | 0.58, 0.54, 0.54 | 0.56, 0.52, 0.52 | 0.65, 0.69, 0.69 | 0.60, 0.64, 0.64 |
  | Claude Haiku 5.5 | 0.55, 0.51, 0.56 | 0.56, 0.52, 0.51 | 0.61, 0.58, 0.63 | 0.55, 0.55, 0.62 |

  - **v2 was made after the runs, so it is not blind.** v1 (`reference_v1.xlsx`, 25 rows) had `also_required` empty in every
    row, against addition 2 of `labels/heldout/README.md`. Claude reported this, and that the models mostly differed by a
    further condition, but not in which labels or rows, and explained the rule with
    invented examples. The annotator then went through the labels again: six rows got a
    second condition, one row was added (26 rows). The runs are the same; only the scoring was repeated. Report both.
  - A2 fell from 1.00 on the first set to 0.35 or 0.23: patterns written for known texts do not carry over.
  - On condition names alone the models reach 0.90 to 0.94 (v2). The difficulty is which conditions belong together.
  - Gate with v2, three runs together: it stopped 8 of Haiku's 34 wrong statements and 7 right ones, 0 of Opus's 22 wrong
    ones and 6 right ones. It raised the F1 of no run.
- **Judged disputes, 2026-12-25** (`labels/heldout/review.xlsx`, `scripts/score_review.py`). The annotator judged the 27
  statements that only the reference or only some model run has, without being told the origin.
  - Of the 13 disputed statements in v2, 8 are right and 5 wrong. Two right ones were missing. A hand-made reference has errors too.
  - Against the judged reference (23 statements), F1 on whole statements, alone and after the gate: Opus 0.74, 0.74, 0.74
    and 0.68, 0.68, 0.68; Haiku 0.69, 0.65, 0.67 and 0.64, 0.64, 0.67; A2 0.19. **These scores favour the models**, because
    their output helped to make this reference. They stand beside v1 and v2, never in their place.
  - Table 2, all three runs together:

    | | Statements | Wrong | Stopped by the gate | Right ones stopped |
    |---|---|---|---|---|
    | Claude Opus 5.6 | 75 | 21 | 0 | 6 |
    | Claude Haiku 5.5 | 84 | 32 | 8 | 7 |

  - Most frequent error: a required condition is missing (with or without a wrong age, 16 of Haiku's 32, 13 of Opus's 21).
  - Limits: the blinding was weak. The annotator asked Claude general questions about the rules while judging. Claude then
    pointed out verdicts in H09, H10 and H12 that did not fit the rules or each other, and seven were changed.
    Statements on which everybody agrees were not judged.
  - Open: H13. Its list can be read as alternatives (the verdict) or as one group (all six runs). It needs a second reader:
    with the other reading, Opus reaches 0.82 and Haiku 0.72 to 0.77 instead of 0.74 and 0.65 to 0.69.
- **The second set became a pilot round (2026-12-25).** After the verdicts Claude read the texts and compared them with
  annotation and verdicts, at the annotator's request. It found remaining errors in both: a second indication overlooked
  (H05), a stage counted as a disease (H11), a group split into its parts (H13), a second disease missing (H01), a background
  sentence taken for an indication (H04). About half of the statements of Opus judged wrong would then be right.
  - So the scores after the verdicts must not be used as results. Claude's reading is no reference either: it is the same
    model as one of the readers.
  - The annotation guidelines were the weak point, more than the models. Rules 12 to 21 and prompt extract-v2 close the gaps.
  - Corrected 2026-12-26 (BUG.md round 5, M1): it was wrong to say that the gate stopped none of Opus's wrong statements under every
    version. Per run it stopped 1 wrong and 1 right one against v1, 0 and 2 against v2, and no wrong one against the judged
    reference. What holds under every version: the gate lowered the F1 of Opus.
- **Final round, 2026-12-26** (`labels/heldout2/README.md`): 15 new labels, 25 rows, annotation committed at 5bf15e9 before any
  run, one run of every reader, no correction afterwards. **This is the main result**; the pilot round is the way there.
  F1 on whole statements:

  | Reader | Alone | After the gate |
  |---|---|---|
  | A2 (patterns) | 0.46 | 0.46 |
  | Claude Opus 5.6, prompt v1 | 0.71, 0.69, 0.71 | 0.72, 0.72, 0.72 |
  | Claude Haiku 5.5, prompt v1 | 0.63, 0.72, 0.72 | 0.64, 0.73, 0.73 |
  | **Claude Opus 5.6, prompt v2** | 0.94, 0.94, 0.94 | 0.96, 0.96, 0.96 |
  | **Claude Haiku 5.5, prompt v2** | 0.96, 0.96, 0.96 | 0.98, 0.96, 0.98 |

  - Same models, same labels: the clarified rules in the prompt add about 0.24. The small model is as good as the large one
    (the gap is one statement).
  - With prompt v2 the readers differ from the reference in three labels: K09 and K15 (both models) and K14 (Opus). All
    three are open to argument, and in K15 the reference looks wrong.
  - Gate, three runs together (wrong statements, stopped, right ones stopped): Opus v1 19, 4, 0; Opus v2 3, 3, 0;
    Haiku v1 24, 3, 0; Haiku v2 3, 3, 1. Nearly all the stops are **one statement** in K09, made in every run: glycemic control
    without type 1 or type 2 diabetes (rule S9). The label says "type 2 diabetes mellitus or glucose intolerance", so the
    statement may be right and the rule too narrow. This is no proof that the gate finds errors of meaning.
  - **Limits of the score**: (1) the names behind `OTHER` are not scored, and 12 of the 25 rows contain it; a comparison by
    eye of one v2 run per model found the same diseases outside the three labels. (2) Statements that differ only in the
    quote count once, so two indications missing in the reference (K15) do not show. (3) Annotator and prompt v2 follow the same rules, which
    Claude helped to write: the score measures agreement with these rules, not medical truth. (4) The annotator asked Claude five general
    questions about the rules after the draw, before opening the texts (see the README). (5) 15 labels, one annotator: one statement moves F1 by about 0.02 to 0.04.
- Check of extract-v2 on the known first set, one run each, before it was frozen: F1 1.00 for both models (Haiku 0.97 after
  the gate, which stopped four right statements for inexact quotes).
- Expected lesson, to be tested: SHACL finds facts with the wrong form. A plausible but wrong fact, such as an outcome
  entered as a condition, has the right form and passes.

## 6. What the graph can now answer

Queries in `labels/queries/`, run by `scripts/query_label_graph.py`, answers in `labels/query-results.md`. They use the hand-made
reference set, not model output. `tests/test_label_queries.py` recomputes them without SPARQL.

- **Which products.** Of 23 SGLT2 and GLP-1 products, five are indicated for heart failure and eight for kidney disease.

  | Product | Heart failure | Kidney disease |
  |---|---|---|
  | Jardiance, Farxiga | alone | alone |
  | Synjardy, Synjardy XR, Xigduo XR | with type 2 diabetes | with type 2 diabetes |
  | Ozempic | no | with type 2 diabetes |
  | Invokana, Invokamet | no (only an outcome) | with type 2 diabetes (diabetic nephropathy) |

- **The indication belongs to the product, not to the substance.** Jardiance, Synjardy, Glyxambi and Trijardy XR all contain
  empagliflozin. Jardiance needs no diabetes, Synjardy needs it, Glyxambi and Trijardy XR have neither indication. A graph
  that hangs indications on the substance gets this wrong.
- **A search for the words "heart failure"** would add Invokana and Invokamet, where it is what the drug prevents.
- **By specialty** (Connecticut 2024): share of all diabetes drug claims that goes to Jardiance or Farxiga, the products that
  need no diabetes for one of the two diseases.

  | Primary specialty | Claims | Share |
  |---|---|---|
  | Cardiovascular disease | 24,447 | 83% |
  | Nephrology | 8,622 | 70% |
  | Internal medicine | 395,818 | 15% |
  | Family medicine | 158,348 | 15% |
  | Endocrinology | 146,373 | 14% |
  | All prescribers | 1,050,891 | 18% |

  This fits the guess of article 1 that cardiologists and nephrologists prescribe SGLT2 inhibitors for more than blood sugar. It does
  not prove it.
- **Caveats.**
  - Part D does not say why a drug was prescribed.
  - The claims are from 2024, the labels from 2026. For Ozempic this matters: its kidney indication dates from 2025-01-28, after the
    claims, and Ozempic is 13% of all claims. So the article should not use the kidney share (`kidneyPct`). Jardiance and
    Farxiga had their indications before 2024: heart failure 2022 and 2020 (for Farxiga first with reduced ejection fraction), kidney
    disease 2023-09-22 and 2021-04-30.
  - The graph has no label for three of the 23 products (generic dapagliflozin and liraglutide, Bydureon BCise). Dapagliflozin has 1,857
    claims, so the shares are slightly too low.
  - A label graph for claims of a given year needs the label versions of that year. `lbl:effectiveDate` holds only the current one.
- Sources for the dates: [Ozempic](https://www.kidney.org/news-stories/fda-approves-ozempic-type-2-diabetes-and-chronic-kidney-disease),
  [Jardiance](https://ajmc.com/view/fda-grants-approval-for-empagliflozin-in-chronic-kidney-disease),
  [Farxiga](https://www.astrazeneca.com/media-centre/press-releases/2021/farxiga-approved-in-the-us-for-ckd.html). The two heart failure
  dates still need a primary source.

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

1. Done 2026-12-23: `labels/reference.xlsx`, 73 rows (how it was made: `labels/GUIDELINES.md`).
2. Done 2026-12-23: ontology, vocabulary, SHACL rules with broken examples (`scripts/build_label_graph.py`).
3. Done 2026-12-23: reader A and the scorer (`scripts/score_labels.py`, results in `labels/scores.json`).
4. Done 2026-12-25: second test set annotated and run, now the pilot round (`labels/heldout/README.md`).
5. Done 2026-12-26: final round (`labels/heldout2/`), annotated, committed, every reader run once.
6. Done 2026-12-26: queries and answers for section 6.
7. Next: write the article.

# From FDA Label Text to a Governed Knowledge Graph

## An LLM reads the labels, SHACL guards the graph, and a hand-made reference shows what still gets through

A drug label states precisely who may take a drug and what for. Jardiance is a good example. It is known as a diabetes drug, yet its US label also covers heart failure and chronic kidney disease, and for these two the patient needs no diabetes at all. Such details matter to anyone who studies the drug market, because they decide which doctors have a reason to prescribe a product. However, they are written as prose, and a knowledge graph needs facts.

Four earlier articles ([1](https://dgg32.medium.com/building-a-governed-diabetes-prescription-knowledge-graph-in-rdf-75667d126ee2), [2](https://dgg32.medium.com/one-ontology-two-engines-a-diabetes-drug-knowledge-graph-in-stardog-and-snowflake-ce6079b15f34), [3](https://dgg32.medium.com/from-a-diabetes-drug-owl-ontology-to-neo4j-898eb15b07ed), [4](https://dgg32.medium.com/a-governed-drug-knowledge-graph-on-open-source-tools-9ea0a886409e)) built a governed knowledge graph of the type 2 diabetes drug market with OWL, SKOS and SHACL. Its indications were the weak spot. The graph knew only three: type 1 diabetes, type 2 diabetes and obesity. For this graph, Jardiance was a type 2 diabetes drug and nothing else. The labels say much more. In 15 of the 29 labels examined here, at least one indication requires a condition outside these three.

This article turns the label text into RDF. A large language model (LLM) reads each label and returns structured statements, and each statement carries the sentence that proves it. SHACL then rejects malformed statements before they enter the graph. Finally, a reference set made by hand measures what still gets through.

In short, the LLM read unseen labels well, but only once the rules were clear. With the first prompt, Claude Opus 5.6 reached an F1 score of about 0.70 on whole statements. With clarified rules, it reached 0.94, and the much smaller Haiku 5.5 reached 0.96. The clearer rules therefore mattered more than the size of the model. SHACL, by contrast, caught errors of form but hardly any errors of meaning.

<!-- Figure 1: pipeline. Pinned FDA label -> LLM -> candidate statements with quotes -> SHACL gate (quote check included)
-> graph. Beside it: hand-made reference -> scorer. -->
![](figure1.png)

Figure 1. From label text to RDF statements. Image by author.

## [GitHub - dgg32/glp](https://github.com/dgg32/glp)

## 1. The right label comes first

The US Food and Drug Administration (FDA) publishes drug labels through openFDA. A search for one brand usually returns several labels, because companies that repackage a drug publish their own copies. Some of these copies are years old.

In October 2026, openFDA held nine labels for Jardiance with five different texts. Only four of the nine mention chronic kidney disease. The earlier pipeline took a majority vote among the labels, and such a vote would have dropped a valid indication. Wegovy was worse. The pipeline had picked up a repackager's label from April 2024. Novo Nordisk's current label also covers MASH, a serious form of fatty liver disease, but it lacks the drug codes that the pipeline searched for.

The new pipeline therefore pins one manufacturer label per brand. A manifest records the version, the date and a hash of each text. The 29 pinned labels cover 32 branded products. Without this step, a model could extract every fact correctly and the graph would still be wrong.

## 2. An indication is more than a disease name

A list of diseases per drug looks sufficient at first. However, three sentences show why it is not:

- "to reduce the risk of ... hospitalization for heart failure in adults **with heart failure**". The patient has heart failure.
- "to reduce the risk of hospitalization for heart failure in adults **with type 2 diabetes mellitus** ...". Here, heart failure is only what the drug should prevent.
- "**Not recommended** for use to improve glycemic control in patients with type 1 diabetes mellitus". This is a limitation and no indication at all.

All three name a disease, yet only the first makes heart failure a condition of the patient. The graph therefore stores each indication as a statement of its own (Code 1). A statement records the conditions that the patient must have, the aim, the minimum age, the exact quote and the source label.

```turtle
data:product/jardiance lbl:hasIndicationStatement ref:L10-1 , ref:L10-3 .

ref:L10-1 a lbl:IndicationStatement ;
    lbl:requiresCondition cond:HeartFailure ;
    lbl:hasAim aim:risk-reduction ;
    lbl:minimumPatientAge 18 ;
    lbl:quote "to reduce the risk of cardiovascular death and hospitalization for heart failure in adults with heart failure" ;
    lbl:statedIn <https://dgg32.github.io/glp/labels/data/label/faf3dd6a-9cd0-39c2-0d2e-232cb3f67565> .

ref:L10-3 a lbl:IndicationStatement ;
    lbl:requiresCondition cond:T2DM , cond:CVD ;          # the patient must have both
    lbl:hasAim aim:risk-reduction ;
    lbl:minimumPatientAge 18 ;
    lbl:quote "to reduce the risk of cardiovascular death in adults with type 2 diabetes mellitus and established cardiovascular disease" ;
    lbl:statedIn <https://dgg32.github.io/glp/labels/data/label/faf3dd6a-9cd0-39c2-0d2e-232cb3f67565> .
```

Code 1. Two of Jardiance's four statements (prefixes shortened).

Two conditions in one statement mean that the patient needs both. Alternatives become separate statements. "Established cardiovascular disease or multiple risk factors", for example, gives two.

The conditions form a small SKOS vocabulary of ten concepts with English, Japanese and Chinese labels. Eight of them match a concept in MeSH, the medical vocabulary of the US National Library of Medicine, exactly. All of this lives in a graph of its own. It reads the products and prescriptions of the earlier graph and changes nothing there.

## 3. Pattern matching and two language models

Three kinds of readers extracted the statements:

- **Pattern matching** uses regular expressions for the typical sentence structures of a label. It needs no model.
- **The LLM alone** gets the label text and a prompt with the rules. It must answer in a fixed structure, and it may choose conditions only from the vocabulary. "OTHER" is available for any disease outside the list. The model has no tools and cannot see the reference set.
- **The LLM with the gate** is the same output after SHACL has removed every statement that breaks a rule. Nothing is repaired. The difference between the two is therefore the effect of the gate alone.

Two models took part: the large Claude Opus 5.6 and the small Claude Haiku 5.5. Each read every label three times, because an LLM does not always give the same answer.

## 4. SHACL as the gate

The gate consists of 21 SHACL rules. Some of them check the structure: every statement needs a product, a condition, an aim, a quote and a source. Others check whether the parts fit together. Weight reduction, for example, requires obesity or overweight as a condition.

The most useful rules concern the quote. It must occur word for word in the label (Code 2). Furthermore, it must not come from the limitations of use, and it must state the minimum age: the number itself, or the word "adult" for 18. An invented quote therefore cannot enter the graph, and no second model is needed to find it.

```turtle
sh:sparql [
    a sh:SPARQLConstraint ;
    sh:message "Q2: The quote must occur word for word in the source label."@en ;
    sh:select """
        SELECT $this ?value WHERE {
          $this lbl:quote ?value ; lbl:statedIn/lbl:indicationsText ?text .
          FILTER(!CONTAINS(?text, ?value))
        }""" ] ;
```

Code 2. The quote check as a SHACL rule (shortened).

Each rule was tested with a deliberately broken example, so it is known to fire. One further example is wrong on purpose and still passes. It enters heart failure as the patient's condition where the label only names it as an outcome. The product exists, the quote is genuine and the structure is complete. Only the meaning is wrong, and no rule about form can see that.

<!-- Figure 2: docs/article5-figure2.png. rdf_workbench with labels/workbench/project.toml, SHACL > Validation. -->
![](figure2.png)

Figure 2. A real statement by Haiku, rejected in rdf_workbench. The model quoted "JANUMET is indicated", while the label says "JANUMET ® is indicated". Image by author.

Figure 2 also shows how strict this rule is. The statement about Janumet is correct, and only the ® sign is missing from its quote. The gate rejects it all the same, because it compares characters and not meaning.

## 5. What gets through

### 5.1 A test that was too easy

All 29 labels were first annotated by hand, which gave 73 statements. Against this reference, every reader looked excellent. The patterns reached an F1 score of 1.00, and both models reached 0.97 to 0.98 on their own. The gate lowered one Haiku run to 0.96, because it stopped a correct statement with an inexact quote. A statement counts as correct only if its product, conditions, aim, age and ingredient all match.

These scores proved little, however. The patterns had been written with the same 29 texts in view, and diabetes labels resemble one another. The readers needed labels that nobody had seen before.

### 5.2 A pilot round that tested the rules

A script then drew 15 labels of other drugs, for high blood pressure or anemia, for example. The scores collapsed. The patterns fell to 0.35, Opus to between 0.54 and 0.58, and Haiku to between 0.51 and 0.56.

The models were only part of the problem. The annotation contained errors as well, because the rules left gaps. They did not say clearly how to enter anemia due to chronic kidney disease, or whether a stage of a disease counts as a condition of its own. Consequently, the annotator and the models filled these gaps differently.

The annotator then corrected the reference. Against this second version, Opus reached 0.65 to 0.69 and Haiku 0.58 to 0.63, while the patterns fell further to 0.23. However, a correction after the runs is no longer blind, because the comparison with the models had revealed the errors. The 15 labels therefore became a pilot round, and neither set of scores counts as a result. Instead, ten new rules closed the gaps. They went into the annotation guidelines and, with the same content, into a second version of the prompt.

### 5.3 The final round

The final round followed a strict order, and the Git history documents it. First, the rules and the prompt were frozen. Next, a script drew 15 new labels that share no active ingredient with the earlier ones. The annotator then worked through them alone, without a language model, and the 25 statements were committed. Only after that did each reader run. The reference was not changed afterwards (Table 1).

| Reader | F1 alone, three runs | F1 after the gate |
|---|---|---|
| Pattern matching | 0.46 | 0.46 |
| Opus 5.6, first prompt | 0.71, 0.69, 0.71 | 0.72, 0.72, 0.72 |
| Haiku 5.5, first prompt | 0.63, 0.72, 0.72 | 0.64, 0.73, 0.73 |
| **Opus 5.6, clarified rules** | **0.94, 0.94, 0.94** | **0.96, 0.96, 0.96** |
| **Haiku 5.5, clarified rules** | **0.96, 0.96, 0.96** | **0.98, 0.96, 0.98** |

Table 1. F1 scores on whole statements for 15 unseen labels. The patterns always give the same answer, so they ran once.

The ten new rules raised both models by about a quarter of a point. The models and the labels were the same in both cases, and only the prompt differed. The small model did as well as the large one: the gap between them is a single statement. At API prices, Haiku read all 15 labels for less than two US cents per run, against 20 to 36 cents for Opus.

With the clarified rules, the models still disagreed with the reference on three labels, and all three cases are debatable. In the label of Brilinta, a blood thinner, the reference itself looks wrong. It lists stent thrombosis as a disease of the patient, although it is what the drug prevents. It also lacks two indications that the models found. The score does not show this gap, because all these statements share the same condition, aim and age. A reference made by hand is a yardstick, but it is not the truth.

### 5.4 What the gate stopped

Over all twelve LLM runs of the final round, 49 statements differed from the reference. The gate stopped 13 of them, along with one correct statement. That sounds useful, but 12 of the 13 were the same statement, repeated in every run. It comes from a label for high blood sugar caused by Cushing's syndrome. The label accepts patients with "type 2 diabetes mellitus or glucose intolerance". One rule of the gate, however, allows blood sugar control only for type 1 or type 2 diabetes. It therefore rejected the statement about glucose intolerance, which may well be right. A rule written for one group of drugs can be too narrow for the next.

The other 36 statements passed. All of them had a set of conditions that differed from the reference, but their form was perfect. The pilot round had given a similar picture. Against the first reference, the gate stopped one wrong statement from Opus in each run, but also one correct statement. Against the corrected reference, it stopped no wrong statement and two correct ones. Either way, the gate lowered the score of Opus.

SHACL still earns its place. It guarantees that every statement has a source and that every quote is genuine, so a reviewer can check a statement by reading one sentence. However, it cannot tell whether the sentence was understood.

## 6. What the graph can now answer

The new graph answers questions that the old one could not. The statements in this section come from the hand-made reference for the 29 diabetes labels, not from a model.

The first question concerns the SGLT2 inhibitors and GLP-1 drugs, two modern classes of diabetes drugs, and their use in heart failure and kidney disease (Table 2).

| Product | Heart failure | Kidney disease |
|---|---|---|
| Jardiance, Farxiga | yes, even without diabetes | yes, even without diabetes |
| Synjardy, Synjardy XR, Xigduo XR | only with type 2 diabetes | only with type 2 diabetes |
| Ozempic | no | only with type 2 diabetes |
| Invokana, Invokamet | no | only with type 2 diabetes |

Table 2. The eight SGLT2 and GLP-1 products with a heart failure or kidney indication, out of 23 in the data.

The table holds a lesson for modeling. Jardiance, Synjardy and Glyxambi all contain empagliflozin. Yet Jardiance needs no diabetes for these indications, Synjardy does, and Glyxambi has neither of them. An indication therefore belongs to the product, not to the active ingredient. A graph that attaches it to the ingredient gets two of these three products wrong. A plain text search fails as well: it would add Invokana and Invokamet to the heart failure drugs, although their labels name heart failure only as an outcome.

The second question connects the labels with the prescriptions. The first article had found that cardiologists and nephrologists strongly prefer SGLT2 inhibitors to GLP-1 drugs, but the graph held no fact that could explain it. Now it does. Table 3 shows how much of each specialty's diabetes prescribing goes to Jardiance and Farxiga, the two products that need no diabetes.

| Primary specialty | Claims for diabetes drugs | Share of Jardiance and Farxiga |
|---|---|---|
| Cardiology | 24,447 | 83% |
| Nephrology | 8,622 | 70% |
| Internal medicine | 395,818 | 15% |
| Family medicine | 158,348 | 15% |
| Endocrinology | 146,373 | 14% |
| All prescribers | 1,050,891 | 18% |

Table 3. Medicare Part D claims in Connecticut, 2024. The data contains no patients, and the graph stores prescribers only under pseudonyms.

The numbers fit the labels. Heart and kidney doctors concentrate on the two products that are approved for heart and kidney patients without diabetes. This is no proof, however, because a claim does not state why the drug was prescribed.

One more trap lies in the dates. The claims are from 2024, while the labels are from 2026. For Jardiance and Farxiga this does no harm, since both had these indications before 2024 ([heart failure](https://investor.lilly.com/news-releases/news-release-details/us-fda-approves-jardiancer-empagliflozin-treat-adults-heart) and [kidney disease](https://ajmc.com/view/fda-grants-approval-for-empagliflozin-in-chronic-kidney-disease) for Jardiance, [heart failure](https://hfsa.org/fda-approves-new-treatment-type-heart-failure) and [kidney disease](https://www.astrazeneca.com/media-centre/press-releases/2021/farxiga-approved-in-the-us-for-ckd.html) for Farxiga). Ozempic, by contrast, received its kidney indication only on [28 January 2025](https://www.kidney.org/news-stories/fda-approves-ozempic-type-2-diabetes-and-chronic-kidney-disease). Counting its 2024 claims as kidney-related would be wrong, so Table 3 leaves it out.

## 7. Limits

- **Small test sets.** The final round has 15 labels and 25 statements. A single statement moves the score by about 0.02 to 0.04.
- **One annotator.** A second one, ideally a pharmacist or physician, might decide some cases differently.
- **Agreement with rules, not medical truth.** The annotator and the clarified prompt follow the same rules. Claude helped to write them and is also the model under test. Claude also reviewed the annotation of the first 29 labels. In the final round, the annotator asked it only general questions about the rules, before opening the texts.
- **Names behind "OTHER" are not scored.** Twelve of the 25 statements contain a disease outside the vocabulary. The score checks that it was marked as "OTHER", but not which disease was named. One run per model was compared by eye, and the names agreed outside the three debatable labels.

## Conclusion

Label text can become a governed graph with modest effort. The LLM does the reading, even a small and cheap one. SHACL guarantees that each statement is complete and that its quote is genuine. The graph then answers questions that a list of diseases cannot, such as which products treat heart failure in patients without diabetes.

The most valuable step, however, was neither the model nor the gate. It was writing down exactly what counts as an indication. Those ten rules lifted the models from about 0.70 to about 0.95, and they had to come first for the human annotator, too. They surfaced only because the first honest test went badly.

The gate checks form, and people still have to check meaning. A good graph makes that check quick, because every statement carries the sentence it came from.

<!-- Before publishing:
- Upload docs/article5-figure1.png and docs/article5-figure2.png as Figures 1 and 2.
- Section 5.3 "without a language model": confirmed by the annotator 2026-12-26 for the texts; rule questions are in section 7.
- Prefixes in Code 1 are shortened (data:, ref:), as in article 4.
-->

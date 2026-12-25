<!-- PARKED 2026-12-22: possible follow-up to article 5. PMDA confirmed the licence on 2026-12-25 (see Decisions). Article 5 uses
FDA labels (docs/article_5_outline.md). Nothing is built yet: every result marked TBD has to be measured. Facts about the
sources were checked on 2026-12-22 (links in "Sources and reuse terms"). Style: no "you", no question-and-answer
framing, no "I", short sentences bridged with transitions, no "about me" framing, do not name the drug_atc graph.
Target length 3,000-3,500 words. -->

# Outline: Japanese drug approvals (parked)

## Title options

1. **From Approval Text to a Governed Knowledge Graph**
   *An LLM reads Japanese drug approvals, and SHACL decides what enters the graph*
2. **What Is This Drug Approved For, and Since When?**
   *Japanese indications in an RDF graph, each with a date and a quote*
3. **What SHACL Catches When an LLM Fills the Graph, and What It Misses**

Recommendation: title 1. Title 3 is better if the error analysis turns out to be the strongest result.

## The point in one paragraph

The graph knows how much of each drug is used, but it records only diabetes and obesity as indications. Approvals for
heart failure and chronic kidney disease are missing. They are published as Japanese free text. An LLM turns that text
into structured facts, and each fact keeps its quote, its source and its date. SHACL rejects malformed facts before they
enter the graph. A hand-checked reference set then shows what still gets through.

## Introduction

- **Hook.** Jardiance 10 mg was approved for chronic kidney disease in Japan on 9 February 2024. The graph from the
  first four articles does not know this.
- **Series recap, two sentences.** The graph holds US and Japanese diabetes drugs. It runs on open-source tools.
- **Key results up front.** Extraction accuracy (TBD), share of errors caught by SHACL (TBD), number of new indications
  (TBD).
- **Figure 1.** Pipeline: approval list → LLM → candidate facts with quotes → SHACL gate → human review → graph.

## 1. The source decides the design

- The obvious source is the package insert (添付文書). However, the manufacturers hold its copyright, and PMDA's search
  page forbids copying it without their permission. Automated downloads are not allowed either.
- PMDA's yearly lists of new drug approvals (新医薬品の承認品目一覧) are a better fit. There is one list per fiscal
  year, from FY2004 on (FY2020 and FY2023 come as Excel and PDF; the formats of the other years are not checked yet). Each row has the approval date, brand, company, active ingredient, type of approval and
  indication text.
- The lists also give something the insert does not show directly: when each indication was added.
- **Table 1.** Sources, licences and what each contributes.

## 2. An approval is an event

- Today `dm:hasIndication` links a product straight to an indication, without a date or a source sentence.
- New class (working name `dm:RegulatoryApproval`): product, indication, date, type (new drug, new indication, new
  dosage), authority, quote and source row. This is the same move as the price listing in article 4: a fact that
  belongs to a point in time becomes a node of its own.
- `dm:hasIndication` stays, so existing queries keep working.
- New SKOS concepts for heart failure and chronic kidney disease, with en/ja/zh labels and MeSH links.
- Conditions are the hard part. An approval can be limited to certain patients or strengths. The Jardiance approval for
  kidney disease names only the 10 mg tablet.
- **Code 1.** The Jardiance approval in Turtle.

## 3. An LLM reads, the graph decides

- The model gets one row at a time and returns a fixed structure: indication, restriction, approval type and the exact
  quote.
- It may only choose indications from the SKOS vocabulary. Otherwise it returns "unmapped", which goes to a person.
- A simple check confirms that each quote appears word for word in the source row.
- Provenance (PROV-O) records the model, the prompt version and the source file.
- **Baseline.** Plain pattern matching on 「…を効能・効果とする」. The phrase is regular, so the LLM has to prove that it
  adds something.

## 4. SHACL as the gate

- New rules, each with a deliberately broken example:
  - every approval has a date, an indication, a quote and a source
  - the active ingredient in the row matches the product's ingredient
  - the combination of product, indication and date is unique
  - an indication on a product is backed by at least one approval (as a warning, because older approvals are missing)
- Rejected facts go to a review list with the reason.
- **Figure 2.** One rejected fact in rdf_workbench.

## 5. What gets through

- Reference set: all rows for the diabetes ingredients in the graph (64 in Japan), checked by hand before the model
  runs.
- **Table 2.** Precision and recall for pattern matching, the LLM alone, and the LLM with SHACL (TBD).
- **Table 3.** Errors by type, and which layer caught them: quote check, SHACL, reviewer, nobody (TBD).
- Expected lesson: SHACL finds facts with the wrong form. A plausible but wrong fact, such as a missed restriction,
  has the right form and passes. The review list therefore has to be chosen by risk, not only by rule violations.

## 6. What the graph can now answer

- Which drugs are approved for heart failure or kidney disease in Japan, and since when.
- Monthly use before and after a new approval, for approvals that fall within the monthly data (from April 2024).
- Caveat: NDB does not say why a drug was prescribed. A rise after an approval is not proof that the approval caused it.

## Conclusion

- The licence of a source shapes the model as much as its content does.
- An LLM can fill a graph if every fact carries its quote and passes a gate.
- The gate checks form. People still have to check meaning, and the graph shows them where to look.

## Sources and reuse terms (checked 2026-12-22; not legal advice)

| Source | Terms | Consequence |
|---|---|---|
| [PMDA website](https://www.pmda.go.jp/0048.html), approval lists included | Public Data License 1.0 unless noted otherwise: reuse and commercial use allowed, source must be named, edits must be stated. PMDA confirmed on 2026-12-25 that this holds for the yearly approval lists. | Quotes and derived data can be published with attribution. |
| [Package inserts](https://www.pmda.go.jp/searchhelp_005.html) | Copyright of the marketing authorization holders. No copying, reposting or distribution without permission, except for use in one's own hospital or pharmacy. For research use, PMDA asks users to obtain permission. | Not used as a data source, and no insert text in the repo. |
| Downloads from PMDA | Keep to the necessary minimum. Automated crawling is not allowed. | Download the yearly files by hand and record their hashes. |
| [Public Data License 1.0](https://www.digital.go.jp/resources/open_data/public_data_license_v1.0) | Third-party rights inside the content remain the user's responsibility. | Quote only the indication text of each row. |

Attribution, with the URL of the page used (the site policy wants the note on editing in addition to the source):

- 出典：「新医薬品の承認品目一覧」（独立行政法人医薬品医療機器総合機構（PMDA））（URL）
- 「新医薬品の承認品目一覧」（独立行政法人医薬品医療機器総合機構（PMDA））（URL）を加工して作成

Edited data must not look as if PMDA had made it.

## Limits to state in the article

- The lists show approvals, not later removals or changed wording. They are not the current label.
- They start with FY2004. Older drugs, such as many sulfonylureas, have no entry for their first approval.
- They cover new drugs and changes. How far ordinary generics are included is not checked yet.

## First steps

1. Download three yearly files by hand (FY2014, FY2020, FY2023) and count the rows for the graph's ingredients.
2. Stop and reconsider if pattern matching already gets nearly everything right. In that case, the article becomes one
   about dated approvals, and the LLM moves to a side note.
3. Build the reference set, then the ontology change, the rules and the extraction, in this order.

## Decisions

- Scope: Japan only (decided 2026-12-22).
- PMDA (kouhou[at]pmda.go.jp) was asked on 2026-12-22 to confirm the licence for the approval lists. Its public
  relations section answered on 2026-12-25: the yearly attached tables (別表) may be used under the Public Data License 1.0
  and the PMDA site policy, with the source named as in section 1.1 of that policy. The licence no longer blocks the
  article. The answer covers the approval lists only, not the package inserts.

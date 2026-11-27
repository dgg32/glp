<!-- Outline of article 3, 2026-11-27. Sources: neo4j_extension.md (steps 0-3d), semantic/ogs/loss-report.md,
data/validation/cypher-parity.json, data/validation/claude-eval-neo4j-{stock,model,guide}-r3.json, and the Snowflake
baseline claude-eval-{us,jp}-native.json. Every number below is taken from those files. Style: no "you", no
question-and-answer framing, no "I", short sentences bridged with transitions, no "about me" framing, do not name
the drug_atc graph. Target length 3,500-4,000 words (article 2 was 4,374 and was cut for length). -->

# Article 3 outline

## Title options

1. **Compiling an OWL Ontology into Neo4j's Ontology Graph Specification**
   *What survives the trip from RDF to a property graph, and what an AI agent still needs*
2. **The Same Drug Market Graph in Neo4j: Ontology In, Semantic Layer On Top**
   *Numbers match SPARQL row for row; an agent scores 47, 54 or 66 out of 66 depending on what it is told*
3. **An Ontology Says What Things Are. A Semantic Layer Says How to Count Them.**
   *Testing Neo4j's new Ontology Graph Specification on a two-country diabetes drug graph*

Recommendation: 1 as the title. Use the subtitle of 2, because its numbers make the hook.

## Introduction (~350 words)

- **Hook.** On 5 November 2026 Neo4j published the Ontology Graph Specification, an open format for describing a
  property graph's meaning. The announcement says: "A schema tells an agent what exists, not what it means."
- **Series recap, two sentences.** Article 1 built a governed RDF graph of US and Japanese diabetes drug data with
  OWL, SKOS and SHACL in Stardog. Article 2 compiled it into a Snowflake semantic view.
- **This article.** It compiles the same ontology into the new spec, loads the graph into Neo4j and measures three
  things:
  - what the spec keeps of OWL and SHACL;
  - whether the numbers stay identical;
  - how well an AI agent answers questions on the result.
- **Key result, stated up front.** Every number matches. The agent's score, however, depends on the semantic
  layer, not on the database.
- **Figure 1. Architecture.** RDF master graph (OWL, SKOS, SHACL) → three targets: Stardog (native), Snowflake
  (semantic view, article 2), Neo4j (Ontology Graph Spec, this article). The model file drives the Neo4j load.
- GitHub link, same repository.

## 1. The Ontology Graph Specification in brief (~400 words)

- **What it is.**
  - A YAML/JSON format (spec 1.1.0) with a JSON Schema, plus libraries for Kotlin/Java, JS/TS and Go.
  - There is no Python library, so the compiler is Python and validation goes through the JS library.
  - Library 0.13.0 (pre-1.0), Apache-2.0.
- **What a model holds.**
  - Nodes with identifier, implied and optional labels.
  - Relationships with their ends and counts.
  - Typed properties.
  - Constraints: EXISTS, UNIQUE, KEY, PROPERTY_TYPE.
  - Three meaning fields: `description`, `aliases`, `reference`.
- **Enforced vs. descriptive.** Neo4j enforces only the four constraint types and identifier labels. Relationship
  counts, `pattern`, `one_of`, implied labels and aliases are descriptive. The spec's interoperability page says
  so directly: "not RDF, not OWL: no triples, no IRIs, no inference."
- **One quirk worth a sentence.** The JS library's YAML reader rejects an unquoted URL, which is valid YAML, so
  the compiler writes JSON.
- **Short comparison with n10s (Neosemantics).** n10s moves RDF *data* into Neo4j. The spec describes a graph's
  *schema*. One table:

  | | n10s | Ontology Graph Spec |
  |---|---|---|
  | Moves data | yes | no |
  | Keeps IRIs | yes | no |
  | Keeps language tags | yes | no |
  | SHACL on the data | partly | no |
  | Status | Labs plugin | official spec, new |

## 2. Compiling the ontology (~800 words)

- **The compiler** (`build_ogs.py`), like `build_osi.py` in article 2: the ontology and shapes supply the meaning,
  and a small config adds only keys, label properties and the Data Cube shape. Mapping table:

  | OWL / SKOS / SHACL | Ontology Graph Spec |
  |---|---|
  | owl:Class | node, identifier label |
  | rdfs:subClassOf | implied label (Person, Concept, Slice) |
  | owl:ObjectProperty + domain/range | relationship + ends |
  | owl:DatatypeProperty + xsd range | typed property |
  | skos:definition, labels en/ja/zh | description, aliases |
  | defined classes (owl:equivalentClass) | optional labels + compiled Cypher |
  | sh:minCount ≥ 1 on a value | EXISTS (enforced) |
  | sh:datatype | PROPERTY_TYPE (enforced) |
  | sh:pattern, sh:in, counts | descriptive fields |
  | SHACL-SPARQL, sh:xone, value ranges | custom data or nothing |

- **Code 1.** The `TherapeuticClass` node in the model, shortened: label, implied `Concept`, description,
  `prefLabel`, `prefLabel_ja`, `prefLabel_zh` (required), `altLabels_*`.
- **Languages.** Property values carry no language tag, so each language gets its own property.
  - Gain: "a drug class needs a Japanese name" becomes an EXISTS constraint, which Neo4j enforces. n10s could not
    enforce it.
  - Loss: "a product needs a label in any language" can no longer be one constraint. The parity check (§3) found
    this.
- **Code 2.** The OWL definition of `SGLT2Prescriber` next to the Cypher the compiler generated from it. The
  inverse `writes` becomes `<-[:PRESCRIBED_BY]-`, and the class roll-up becomes `-[:BROADER*0..]->`.
- **IDMP-O alignment.** dm:MedicinalProduct, dm:Substance and dm:Organization share their local names with
  IDMP-O and OMG Commons classes. In a property graph each pair collapses into one label, and the alignment
  survives only as custom data.
- **Design note, one paragraph.** `Prescription` stays a node, as in the ontology. A property-graph modeller would
  make it a relationship with properties, but the compiler stays mechanical. Mention it as an option.
- **Table: what survives.**
  - SHACL, 61 rules: 13 fully enforced, 12 partly, 10 described only, 26 lost. The lost ones are all 10
    SHACL-SPARQL rules, all 5 `sh:xone`, the value ranges and the property comparisons.
  - n10s on the same file: 29 compiled, 31 silently ignored, 1 rejected. That one `xsd:gYear` makes n10s reject
    the whole file when it is loaded in one piece.
  - OWL losses: property chains, disjointness, sub-properties. Datatypes are weakened (gYear → INTEGER,
    decimal → FLOAT).

## 3. Loading and checking the numbers (~600 words)

- **Load.** The model's own data-source mappings drive a generic loader: constraints, labels, nodes,
  relationships, then the defined-class Cypher. 182,389 nodes and 347,918 relationships load in 16 s on Neo4j
  2025.06.2. That version was chosen because n10s does not load on 2026.x.
- **Table: defined classes, compiled Cypher vs. the Stardog reasoner.**

  | Defined class | Count |
  |---|---|
  | SGLT2 prescribers | 2,701 |
  | GLP-1 prescribers | 2,362 |
  | Both | 1,813 |
  | GLP-1 products | 37 (Japan 249: 23, Japan 396: 2, US: 12) |

  Identical in both systems. The difference: Stardog infers on every query, Neo4j stores the labels once at load
  time and must rerun the patterns after a data change.
- **Parity.** 13 of 13 business queries have Cypher twins that return the same rows as SPARQL, numbers exact.
  Four differ only in the order of tied rows.
- **Table: translation rules.**

  | SPARQL | Cypher |
  |---|---|
  | `inTherapeuticClass/skos:broader*` | `-[:IN_THERAPEUTIC_CLASS]->()-[:BROADER*0..]->` |
  | a language-tagged label | `prefLabel_ja` |
  | reasoning on | stored labels |
  | decimal division | `1000.0 *`, because Cypher truncates integer division |

- **Code 3.** The specialty query in SPARQL and Cypher side by side, shortened.
- **The bug the check caught** (short story). Japanese products have only a Japanese `rdfs:label`, and the export
  had put the half-width spelling into the English `name`. The query-level check caught a modelling mistake.

## 4. An AI agent on the graph (~900 words)

- **Setup.**
  - The same 12 questions as article 2 (7 US, 5 Japan, several in Japanese), the same ground truth, 3 runs each.
  - Claude Code runs headless with only the MCP tools: no files, no project instructions.
  - Neo4j's official MCP server runs read-only.
- **Table / Figure 2 (bar chart): four arms.**

  | Arm | What the agent had | Checks passed |
  |---|---|---|
  | Stock Neo4j MCP server | database structure only | 54/66 |
  | + Ontology Graph Spec model | descriptions, aliases, rules | 47/66 |
  | + model + semantic-layer guide | caveats, conventions, verified queries | 66/66 |
  | Snowflake semantic view (article 2) | metrics, synonyms, instructions, verified queries | 66/66 |

- **4.1 Structure alone goes far.**
  - The agent explores with Cypher and gets most numbers right.
  - It finds the stored `SGLT2Product` label and uses it as a shortcut.
  - It misses where a business convention decides the answer: it adds tablets instead of yen (jp-age) and never
    reports cost per 30-day fill.
- **4.2 The model helps with names.** "ベーリンガーのSGLT2阻害薬シェアは？" goes from 1/3 to 3/3. Name lookup finds
  both the global group and Nippon Boehringer Ingelheim, and the agent answers for both countries correctly.
- **4.3 The model also misleads.**
  - Quote the carried SHACL message: "use the CMS prescriber type for analysis". In SHACL it applies only to the
    130 prescribers whose primary specialty is the student taxonomy.
  - The spec has no field for the condition, so only the advice survived.
  - The agent generalized it, and the specialty questions fell from 3/3 to 0/3.
  - Lesson: a rule stripped of its logic is worse than no rule.
- **4.4 With the semantic layer: 66/66.**
  - The same caveats as the Stardog and Snowflake servers, conventions translated to Cypher, and the
    parity-checked queries as examples.
  - The convention for specialty shares outweighed the misleading message.
  - Conclusion: the database is not the variable.
- **Honest notes, one short paragraph.** Three runs per arm. Text-based scoring. Snowflake's US questions saw only
  the US view, while Neo4j holds both countries.

## 5. Ontology vs. semantic layer (~400 words)

- **Plain definition.**
  - The ontology says what things are: catalogue entries, kinds, names in three languages, and the rules that
    make data valid.
  - The semantic layer says how to count and compare: measures, the agreed units (yen, 30-day fills), which slices
    to sum, and the caveats.
  - A team can change the second without the first being wrong.
- **Mapping to this project.**
  - Ontology: OWL, SKOS, SHACL. It is compiled to the Snowflake views and to the Ontology Graph Spec.
  - Semantic layer: Snowflake metrics, verified queries, server instructions, the Neo4j guide.
- **The experiment as evidence.** The ontology alone gave 47/66 and the semantic layer brought it to 66/66.
  Neither replaces the other.
- **Table: roles of the three systems.**

  | System | Role in this project | Strength |
  |---|---|---|
  | Stardog | where meaning lives | reasoning, full SHACL |
  | Snowflake | where analysts and SQL agents work | semantic layer at warehouse scale |
  | Neo4j | where traversal is natural and fast | needs the RDF master and a semantic layer on top |

## Conclusion (~250 words)

- The RDF graph stays the governed master copy. Compiling it is mechanical, measurable and repeatable.
- The Ontology Graph Spec is a good carrier for structure, names and simple constraints. However, it is young:
  - no RDF serialization;
  - no field for rule conditions;
  - no Python library;
  - a YAML reader bug.
- Neo4j's RDF bridge (n10s) lags the database release.
- What to watch: RDF export in the spec, conditional constraints, and whether MCP servers start reading model
  files.
- One-sentence close on the series: the same meaning in three engines, with the same numbers. Agents need the
  ontology and the semantic layer together.

## Figures and code

| # | Content | Source |
|---|---|---|
| Figure 1 | Architecture: RDF master → Stardog / Snowflake / Neo4j | new drawing (extend `docs/figure1-architecture.key`) |
| Code 1 | `TherapeuticClass` node in the model, shortened | `semantic/ogs/diabetes-market.ogs.json` |
| Code 2 | OWL `SGLT2Prescriber` and the compiled Cypher | ontology, model `custom.glp.definedClasses` |
| Code 3 | Specialty query, SPARQL vs Cypher | `queries/sglt2-vs-glp1-by-specialty.{rq,cypher}` |
| Figure 2 | Bar chart: agent checks by arm | `claude-eval-neo4j-*-r3.json` |
| Figure 3 (optional) | Neo4j Browser view of a substance, its class tree and its ja/zh labels | screenshot |

## Decisions for the author

- n10s: keep it as the comparison table in §1 plus the SHACL numbers in §2, or cut it to one sentence.
- Mention the API-equivalent cost of the agent runs ($0.16–0.28 per answer) or leave it out. A subscription covers
  it.
- Whether to report the subscription limit hit during the guide arm. Recommendation: no, it was rerun.
- Privacy statement: prescribers are pseudonymized, as in articles 1–2. One sentence in §3.
- Before publishing: optionally file the YAML bug upstream and link the issue.

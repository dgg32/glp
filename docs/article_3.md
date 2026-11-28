---
title: "Compiling an OWL Ontology into Neo4j's Ontology Graph Specification"
subtitle: "The numbers match SPARQL row for row, yet an AI agent scores 47, 54 or 66 out of 66 depending on what it is told"
status: first draft
---
<!-- First draft of article 3, 2026-11-28. Outline: docs/article_3_outline.md. Sources: neo4j_extension.md,
semantic/ogs/loss-report.md, data/validation/cypher-parity.json, data/validation/claude-eval-neo4j-{stock,model,guide}-r3.json,
claude-eval-{us,jp}-native.json. Every number below is taken from those files. Lines in HTML comments are notes for the
author and are not part of the article. -->

# Compiling an OWL Ontology into Neo4j's Ontology Graph Specification

## The numbers match SPARQL row for row, yet an AI agent scores 47, 54 or 66 out of 66 depending on what it is told

<!-- Figure 1: architecture. The RDF master graph (OWL, SKOS, SHACL) feeds three targets: Stardog (native),
Snowflake (semantic view, previous article) and Neo4j (Ontology Graph Spec, this article). The model file drives the
Neo4j load. -->
![](figure1.png)

Figure 1. One ontology, three engines. Image by author.

On 5 November 2026, Neo4j published the Ontology Graph Specification. It is an open format that describes what a property graph means, not only what it contains. The announcement puts the motivation in one line: "A schema tells an agent what exists, not what it means." The specification adds descriptions, aliases and references to labels, relationship types and properties. Therefore an AI agent, an import tool and a human reader can all work from the same file.

That promise invites a test. The previous two articles built a knowledge graph of the type 2 diabetes drug market in RDF. It combines 2024 Medicare Part D claims from Connecticut with Japan's NDB Open Data for fiscal year 2024. An OWL ontology defines its concepts. SKOS vocabularies name the drugs in English, Japanese and Chinese, while SHACL shapes check the data. The first article loaded the graph into Stardog. The second compiled it into a Snowflake semantic view. This article compiles the same ontology into the new specification, loads the graph into Neo4j and measures three things. The first is how much of OWL and SHACL survives. The second is whether every number stays the same. The third is how well an AI agent answers business questions on the result.

The numbers survive completely. All 13 business queries return the same rows in Cypher as in SPARQL. The agent's score, however, does not depend on the database. It depends on the semantic layer the agent gets on top of the graph. The code is in the same GitHub repository as before.

## [GitHub - dgg32/glp](https://github.com/dgg32/glp)

## 1. The Ontology Graph Specification in brief

The specification is a YAML or JSON format with a published JSON Schema, currently at version 1.1.0. Neo4j also publishes libraries that read, write and validate models in Kotlin, Java, JavaScript and Go. The libraries are at version 0.13.0 and still before 1.0. There is no Python library yet. As a result, the compiler in this project is written in Python, while validation runs through the JavaScript library in a small Node script.

A model lists nodes, relationships and properties. A node has one identifying label. It can also have implied labels, which every node of that kind carries, and optional labels, which only some carry. A relationship has a type and two ends, each with an optional count. A property has a Neo4j type and can be a key, unique or required. Three fields carry meaning: a `description`, a list of `aliases` and a `reference` to an external definition.

The specification is clear about its limits. Its interoperability page calls the format "not RDF, not OWL: no triples, no IRIs, no inference." Furthermore, only part of a model is enforced. Neo4j enforces identifier labels and four constraint types: existence, uniqueness, keys and property types. Relationship counts, patterns, value lists, implied labels and aliases are descriptive only. One practical detail also matters. The JavaScript library rejects a valid YAML file when a URL is not quoted. The compiler therefore writes JSON.

The specification should not be confused with Neosemantics, or n10s, the Neo4j Labs plugin for RDF. n10s moves RDF data into Neo4j and keeps much of its meaning. The specification describes the shape of a graph and carries no data at all.

| | n10s | Ontology Graph Spec |
|---|---|---|
| Moves data | yes | no |
| Keeps IRIs | yes | no |
| Keeps language tags | yes | no |
| Checks SHACL on the data | a subset | no |
| Status | Labs plugin | official specification, three weeks old |

Table 1. Two ways from RDF to Neo4j.

## 2. Compiling the ontology

### 2.1 From OWL and SHACL to a property graph model

The compiler, `build_ogs.py`, works like the Snowflake compiler of the previous article. The ontology and the shapes supply the meaning. A small configuration adds only what OWL does not state: the key of each node, the label properties of each kind of concept, and the shape of the Japanese data cube in a graph. Every other line of the model comes from the ontology. Table 2 lists the rules.

| RDF | Ontology Graph Spec |
|---|---|
| `owl:Class` | node with an identifier label |
| `rdfs:subClassOf` | implied label, such as `Person` or `Concept` |
| object property with domain and range | relationship with two ends |
| datatype property with an `xsd` range | typed node property |
| `skos:definition`, labels in three languages | `description`, `aliases` |
| defined class (`owl:equivalentClass`) | optional label and a generated Cypher statement |
| `sh:minCount 1` on a value | existence constraint, enforced |
| `sh:datatype` | property type constraint, enforced |
| `sh:pattern`, `sh:in`, relationship counts | descriptive fields |
| SHACL-SPARQL, `sh:xone`, value ranges | custom data or nothing |

Table 2. Compilation rules.

The result has 14 node labels, 24 relationship types and 128 node properties. It passes the JSON Schema and all four validator sets of the official library. Code 1 shows one node, the therapeutic class.

```json
"TherapeuticClass": {
  "label": "TherapeuticClass",
  "labels": { "implied": ["Concept"] },
  "description": "A concept in the therapeutic class scheme (e.g. SGLT2 inhibitors). ...",
  "aliases": ["therapeutic class", "薬効群", "ATC分類", "治疗类别"],
  "reference": "https://dgg32.github.io/glp/ontology#TherapeuticClass",
  "properties": {
    "id":           { "type": "STRING", "key": true },
    "prefLabel":    { "type": "STRING", "must_exist": true },
    "prefLabel_ja": { "type": "STRING", "must_exist": true },
    "altLabels_ja": { "type": "LIST<STRING>" },
    "notation":     { "type": "STRING" }
  }
}
```

Code 1. The therapeutic class in the Ontology Graph Spec model, shortened.

### 2.2 Three languages without language tags

Property values in the specification carry no language tag. In RDF, empagliflozin has one preferred label in each of three languages. In the property graph, each language therefore gets its own property: `prefLabel`, `prefLabel_ja` and `prefLabel_zh`. This split has a surprising benefit. The SHACL rule "a drug class needs a Japanese name" becomes an existence constraint on `prefLabel_ja`, which Neo4j enforces. n10s, which keeps the language tags, could not enforce the same rule.

The split has a cost as well. The rule "a product needs a label" means a label in any language. US products have English names, while Japanese products have only Japanese ones. A single existence constraint covers one property, so this rule can no longer be enforced. The query check in Section 3 exposed it.

### 2.3 Defined classes as Cypher

The ontology defines four classes by their properties. An SGLT2 prescriber, for example, is a healthcare professional who wrote at least one prescription for a product with a substance in the SGLT2 inhibitor class. Stardog infers the members of such a class at query time. The specification has no inference, so the compiler turns each definition into a Cypher statement that sets an optional label. Code 2 shows both.

```turtle
dm:SGLT2Prescriber owl:equivalentClass [ owl:intersectionOf ( dm:HealthcareProfessional
    [ owl:onProperty dm:writes ; owl:someValuesFrom [ owl:onProperty dm:forProduct ;
      owl:someValuesFrom [ owl:onProperty dm:hasActiveSubstance ;
        owl:someValuesFrom [ owl:onProperty dm:inTherapeuticClass ;
          owl:hasValue dmtc:SGLT2Inhibitor ] ] ] ] ) ] .
```

```cypher
MATCH (n:HealthcareProfessional) WHERE EXISTS {
  (n)<-[:PRESCRIBED_BY]-(:Prescription)-[:FOR_PRODUCT]->(:MedicinalProduct)
     -[:HAS_ACTIVE_SUBSTANCE]->(:Substance)-[:IN_THERAPEUTIC_CLASS]->(:TherapeuticClass)
     -[:BROADER*0..]->(:TherapeuticClass {id: 'SGLT2Inhibitor'}) }
SET n:SGLT2Prescriber
```

Code 2. The OWL definition of an SGLT2 prescriber, shortened, and the Cypher the compiler generated from it.

Two OWL axioms shape that pattern. `dm:writes` is the inverse of `dm:prescribedBy`, so the compiler follows `PRESCRIBED_BY` backwards. In addition, a property chain rolls a substance's class up the SKOS tree, so the pattern ends in `-[:BROADER*0..]->`. As a result, tirzepatide, a dual GIP/GLP-1 agonist, counts as a GLP-1 drug without a rule of its own.

### 2.4 What survives

The compiler writes a verdict for every OWL axiom and every SHACL constraint. Of the 61 SHACL rules, 13 are fully enforced by Neo4j and 12 partly. Another 10 are recorded in the model but not enforced. The remaining 26 are lost. They include all 10 SHACL-SPARQL constraints and all five "exactly one of" rules, such as "a beneficiary count is present or flagged as suppressed". They also include value ranges and comparisons between two properties. n10s fares differently on the same file. It compiles 29 rules and silently ignores 31. Moreover, one unsupported datatype, `xsd:gYear`, makes it reject the whole file when loaded in one piece.

On the OWL side, the losses are property chains, disjointness and property hierarchies. Several datatypes also lose precision. A year becomes an integer, and an exact decimal becomes a floating-point number. The alignment with IDMP-O, the Pistoia Alliance's medicinal product ontology, suffers in a quieter way. `dm:MedicinalProduct` and `dm:Substance` have the same local names as their IDMP-O superclasses, and `dm:Organization` shares its name with the OMG Commons class. A property graph label has no namespace, so each pair collapses into one label. The alignment survives only as custom data in the model.

One modelling choice stays mechanical. In RDF, a prescription aggregate is a node, because an RDF statement cannot carry attributes. A property graph would usually model it as a relationship with properties. The compiler keeps the node, so every class of the ontology stays a label.

## 3. Loading and checking the numbers

The model also contains data source mappings, which tell an import tool which table fills which node or relationship. A generic loader reads only the model. It creates the constraints, loads nodes with their implied labels, connects them and finally runs the defined-class statements. On Neo4j 2025.06, it loads 182,389 nodes and 347,918 relationships in 16 seconds. That version was chosen because n10s does not yet load on the 2026 releases. The prescribers are pseudonymized, as in the previous articles.

The generated Cypher reproduces the reasoner exactly. Table 3 compares the defined classes with Stardog's results.

| Defined class | Stardog reasoner | Neo4j, compiled Cypher |
|---|---|---|
| SGLT2 prescribers | 2,701 | 2,701 |
| GLP-1 prescribers | 2,362 | 2,362 |
| Prescribers of both | 1,813 | 1,813 |
| GLP-1 products: Japan 249 / Japan 396 / US | 23 / 2 / 12 | 23 / 2 / 12 |

Table 3. Defined classes in both engines.

The difference lies in timing. Stardog infers the classes on every query with reasoning on. Neo4j stores them once at load time. After a data change, the statements must therefore run again.

Next, each of the 13 business queries from the previous articles got a Cypher twin. A script runs the SPARQL query on the RDF files and the Cypher query on Neo4j, then compares the rows. All 13 match, with every number exact. Four queries list tied rows in a different order, which changes nothing. Code 3 shows one pair.

```sparql
SELECT ?specialty (COUNT(DISTINCT ?doc) AS ?prescribers) ...
WHERE {
  ?rx dm:prescribedBy ?doc ; dm:forProduct ?prod ; dm:totalClaims ?claims .
  ?prod dm:hasActiveSubstance ?sub .
  ?sub dm:inTherapeuticClass/skos:broader* ?cls .
  ?doc dm:hasPrimarySpecialty/skos:prefLabel ?specialty . FILTER(lang(?specialty) = "en")
}
```

```cypher
MATCH (sp:Specialty)<-[:HAS_PRIMARY_SPECIALTY]-(doc:HealthcareProfessional)
      <-[:PRESCRIBED_BY]-(rx:Prescription)-[:FOR_PRODUCT]->(:MedicinalProduct)
      -[:HAS_ACTIVE_SUBSTANCE]->(:Substance)-[:IN_THERAPEUTIC_CLASS]->(:TherapeuticClass)
      -[:BROADER*0..]->(cls)
WITH sp.prefLabel AS specialty, count(DISTINCT doc) AS prescribers, ...
```

Code 3. SGLT2 versus GLP-1 claims by specialty in SPARQL and Cypher, shortened.

A few translation rules kept the numbers exact. The SPARQL path `skos:broader*` becomes `-[:BROADER*0..]->`. A language-tagged label becomes a property such as `prefLabel_ja`. A class that Stardog infers becomes a stored label. Finally, Cypher truncates the division of two integers, so share calculations start with `1000.0 *`.

The check also caught a modelling error. In RDF, a Japanese product has only a Japanese `rdfs:label` and a half-width spelling as a hidden label. However, the first export had put the half-width spelling into `name`, the property that holds the English label. One query returned a product name in the wrong width, which led to the fix. Comparing results query by query therefore tests the model as well as the data.

## 4. An AI agent on the graph

### 4.1 The test

The previous article asked an AI agent 12 business questions about the Snowflake semantic view. Seven are about Connecticut and five about Japan, and several are in Japanese. This article asks the same questions of the Neo4j graph and scores the answers against the same ground truth. Claude Code runs headless with nothing but the MCP tools, so it sees no project files and no instructions beyond the tools. Each question runs three times. Neo4j's official MCP server provides the Cypher tool in read-only mode. The agent works under four conditions, listed in Table 4.

| Condition | What the agent gets | Checks passed |
|---|---|---|
| Official Neo4j MCP server | the database structure | 54/66 |
| + the Ontology Graph Spec model | descriptions, aliases and rules from the model | 47/66 |
| + model and semantic-layer guide | caveats, conventions and verified queries | 66/66 |
| Snowflake semantic view, previous article | metrics, synonyms, instructions and verified queries | 66/66 |

Table 4. Agent results, 22 checks per run, three runs.

<!-- Figure 2: bar chart of Table 4. -->

### 4.2 Structure alone goes far

With only the database structure, the agent still gets most numbers right. It explores the graph with Cypher, finds the right relationships and writes Japanese specialty names from `prefLabel_ja`. It even finds the stored `SGLT2Product` label and uses it as a shortcut instead of walking the class tree. The compiled OWL definition thus pays off at query time.

The misses come where a business convention decides the answer. Asked which class has the highest share of patients aged 75 and over in Japan, the agent names the right class. Yet it computes the share on tablets added across products instead of on yen. Asked about cost per claim, it never reports cost per 30-day fill, which is the fairer comparison. In addition, the Japanese question about Boehringer Ingelheim's SGLT2 share is ambiguous on a graph that holds two countries. The agent guessed one country and, in two of three runs, got the US denominator wrong.

### 4.3 The model helps with names

The second condition adds a small MCP server that reads only the model file. One tool describes the model. Another finds nodes by any name in any of the three languages. Every sentence these tools return comes from the model, which in turn comes from the ontology. Nothing is written by hand.

The name lookup helps at once. For "ベーリンガーのSGLT2阻害薬シェアは？", it returns both the global corporate group and Nippon Boehringer Ingelheim. The agent therefore answers for both countries, and both answers are correct. This question rises from one in three to three in three.

### 4.4 The model also misleads

Overall, however, the score falls from 54 to 47. The cause is a single sentence. The model carries one SHACL rule as custom data with its message: "Primary specialty is 'Student in an Organized Health Care Education/Training Program'; use the CMS prescriber type for analysis." In SHACL, that advice applies only to the 130 prescribers whose primary specialty is the student category. The specification has no field for that condition, so only the advice survived. The agent read it as general guidance and grouped prescribers by the CMS free-text type instead of the standard specialty. Both specialty questions fell from three correct runs to none, and the Japanese specialty names disappeared with them.

The lesson reaches beyond this file. A rule that loses its logic does not become harmless text. Instead, it becomes advice without a condition, and an agent follows advice.

### 4.5 With a semantic layer, the score matches Snowflake

The Stardog and Snowflake servers give their agents more than the ontology. They carry caveats such as "compare in yen" and "national totals come from the prefecture slices only". They also carry conventions and verified example queries. The third condition gives the Neo4j server the same material. It adds the same caveats word for word, the conventions translated to Cypher, and the 13 Cypher queries from Section 3 as examples.

With that guide, the agent passes all 66 checks, like the Snowflake view. It computes the age share in yen, reports cost per 30-day fill and answers the Boehringer question for both countries. The misleading SHACL message is still in the description. Yet the convention "use the primary specialty for shares by specialty" outweighs it, and no answer uses the CMS free-text type. The database, therefore, was never the variable.

Three runs per condition is a small sample, and the answers are scored by reading their text. In addition, the Snowflake test asked the US questions of a US-only view, while the Neo4j graph holds both countries. The pattern, however, is consistent across all 12 questions.

## 5. Ontology and semantic layer

The results separate two layers that are often mixed up. An ontology says what things are. It is the catalogue: Jardiance is a medicinal product, its active substance is empagliflozin, and empagliflozin is an SGLT2 inhibitor, which is a kind of blood glucose lowering drug. It also names each concept in every language and states what makes data valid. These statements stay true whatever question is asked.

A semantic layer, by contrast, says how to count and compare. A company's market share is its claims divided by all claims in the class. Cost per 30-day fill is fairer than cost per claim. Japanese quantities must be compared in yen, because tablets and pens cannot be added. These are agreements made for a business purpose. Another team could choose differently without the ontology being wrong.

In this project, OWL, SKOS and SHACL form the ontology. The Snowflake metrics, the verified queries and the instructions of the MCP servers form the semantic layer. The agent test measures both. The ontology alone brought the agent to 47 of 66 checks, and the semantic layer brought it to 66. Neither replaces the other.

The three engines also take different roles, as Table 5 shows.

| Engine | Role in this project | Strength |
|---|---|---|
| Stardog | where the meaning lives | live reasoning, all SHACL rules, language tags |
| Snowflake | where analysts and SQL agents work | a semantic layer at warehouse scale |
| Neo4j | where traversal is natural and fast | needs the RDF master and a semantic layer on top |

Table 5. Three engines, three roles.

## Conclusion

Compiling an OWL ontology into the Ontology Graph Specification is mechanical, measurable and repeatable. The model carries structure, names in three languages and simple constraints well. Moreover, it can drive a complete load on its own, and the graph it describes reproduces every SPARQL result. The defined classes of OWL survive as Cypher statements that match the reasoner exactly.

The specification is young, however. It has no RDF serialization and no field for the condition of a rule. It has no Python library, and its YAML reader rejects valid files. The older RDF bridge, n10s, lags the current Neo4j release. The RDF graph should therefore stay the governed master copy, with Neo4j as one of its targets.

The agent test adds the final point. An agent needs the ontology to find the right things, and it needs a semantic layer to measure them the agreed way. With both, the same questions get the same correct answers on Neo4j as on Snowflake.

---
title: "From a Diabetes Drug OWL Ontology to Neo4j"
subtitle: "The new Ontology Graph Specification keeps every number, but an AI agent needs a semantic layer for accuracy"
status: published 2026-12-04 (Medium; final text lives in the author's Obsidian archive, may differ from this draft)
---
<!-- First draft of article 3, 2026-11-28. Outline: docs/article_3_outline.md. Sources: neo4j_extension.md,
semantic/ogs/loss-report.md, data/validation/cypher-parity.json, data/validation/claude-eval-neo4j-{stock,model,guide}-r3.json,
claude-eval-{us,jp}-native.json. Every number below is taken from those files. Lines in HTML comments are notes for the
author and are not part of the article. -->

# From a Diabetes Drug OWL Ontology to Neo4j

## The new Ontology Graph Specification keeps every number, but an AI agent needs a semantic layer for accuracy

Drug companies, health agencies and researchers often compare how medicines are used in different countries. The US and Japan both publish the data, yet comparing the two in SQL is hard. The US releases Medicare claims per doctor and drug, while Japan releases dispensed quantities per product, prefecture, month and age group. The same medicine also carries different names and codes. Jardiance is one product in the US data, but in Japan it appears once for each tablet strength. Furthermore, the two countries classify medicines differently. Japan, for example, files most GLP-1 drugs under hormones rather than diabetes drugs. A comparison of drug classes must therefore walk from product to substance to class and up the hierarchy in both countries. In relational tables, every step becomes a join and every hierarchy a recursive query. A graph, however, stores these connections directly.

Graph databases come in two main kinds: property graphs and RDF. Neo4j is a widely used property graph database. It stores nodes and relationships with their properties and queries them with Cypher, so walking from product to class is short to write and fast to run. Yet a property graph records little about what its labels mean. RDF was designed for this problem. In RDF, the meaning sits in the graph next to the data. OWL defines the classes and SKOS names the concepts and arranges them in hierarchies, while SHACL states what valid data looks like. Neo4j now moves in the same direction. On 5 November 2026, it published the Ontology Graph Specification, an open format that adds meaning to a property graph's schema. The announcement explains why a schema alone falls short: "A schema tells an agent what exists, not what it means." The specification therefore attaches descriptions, aliases and references to labels, relationship types and properties. Because the format is machine-readable, one model file can explain the graph to an AI agent and also drive the data import. Neo4j is not becoming an RDF triple store, however. It borrows ideas from RDF and keeps them inside the property graph.

This article tests whether the new format can carry an RDF knowledge graph faithfully. The previous two articles built such a graph with OWL, SKOS and SHACL for the type 2 diabetes drug market. The graph combines 2024 Medicare Part D claims from Connecticut with Japan's NDB Open Data for fiscal year 2024 and names every drug in English, Japanese and Chinese. The first article loaded it into Stardog, and the second compiled it into a Snowflake semantic view. The steps here are to compile the same ontology into the new specification, load the graph into Neo4j and measure three things (Figure 1). The first is how much of OWL and SHACL survives. The second is whether every number stays the same. The third is how well an AI agent answers business questions on the Neo4j graph. In short, every number survives: all 13 business queries return the same rows in Cypher as in SPARQL. The agent's accuracy, however, does not depend on the database. It depends on the semantic layer the agent gets on top of the graph. The code is in the same GitHub repository as before.

<!-- Figure 1: architecture. The RDF master graph (OWL, SKOS, SHACL) feeds three targets: Stardog (native),
Snowflake (semantic view, previous article) and Neo4j (Ontology Graph Spec, this article). The model file drives the
Neo4j load. -->
![](figure1.png)

Figure 1. One ontology, three engines. Image by author.

## [GitHub - dgg32/glp](https://github.com/dgg32/glp)

## 1. Overview

The specification is a YAML or JSON format with a published JSON Schema. This article uses version 1.1.0. Neo4j also publishes libraries that read, write and validate models in Kotlin, Java, JavaScript and Go. In November 2026, these libraries were at version 0.13.0, and none was written in Python. As a result, the compiler in this project is written in Python, while validation runs through the JavaScript library in a small Node script.

For a Neo4j user, a model reads like a familiar schema written down in one file. As in any Neo4j graph, it has nodes with labels, relationships with types and properties on both. In effect, it holds what `CALL db.schema.visualization()` shows, plus the constraints and the meaning. Each node has one identifying label, such as `MedicinalProduct`. It can also have implied labels, which every node of that kind carries, such as `Person` on every `HealthcareProfessional`, and optional labels, which only some carry. In this graph, `SGLT2Product` and `GLP1Product` are optional labels on `MedicinalProduct`, like the extra labels Neo4j users often add to mark a subset. Each relationship has a type, such as `HAS_ACTIVE_SUBSTANCE`, and two ends, each with an optional count. Each property has a Neo4j type, such as `STRING` or `LIST<STRING>`. It can also be marked as a key, unique or required, which correspond to the constraints otherwise created with `CREATE CONSTRAINT`. What a plain Neo4j schema lacks are three fields that carry meaning: a `description`, a list of `aliases` and a `reference` to an external definition. The reference of `HAS_ACTIVE_SUBSTANCE`, for example, points to the matching property in the OWL ontology.

The specification is clear about its limits. Its interoperability page rules out triples, IRIs and inference. Furthermore, only part of a model is enforced. Neo4j enforces identifier labels and four constraint types: existence, uniqueness, keys and property types. Relationship counts, patterns, value lists, implied labels and aliases are descriptive only. One practical detail also matters. The JavaScript library rejects a valid YAML file when a URL is not quoted. The compiler therefore writes JSON.

The specification should not be confused with Neosemantics, or n10s, the Neo4j Labs plugin for RDF. n10s moves RDF data into Neo4j and keeps much of its meaning. The specification describes the shape of a graph and carries no data at all.

| | n10s | Ontology Graph Spec |
|---|---|---|
| Moves data | yes | no |
| Keeps IRIs | yes | no |
| Keeps language tags | yes | no |
| Checks SHACL on the data | a subset | no |
| Status | Labs plugin | official specification, first published November 2026 |

Table 1. Two ways from RDF to Neo4j.

## 2. Compiling the ontology

### 2.1 From OWL and SHACL to a property graph model

The compiler, `build_ogs.py`, works like the Snowflake compiler of the previous article. The ontology and the shapes supply the meaning. A small configuration adds three things the ontology does not state. First, it sets the keys. OWL identifies everything by IRI and has no primary keys, so the configuration names a key property for each node, such as the NUCC code of a specialty. Second, it sets the names. In RDF, any resource can carry any names, and the ontology never says which kind of thing has which names. In contrast, a property graph model needs a fixed list of name properties for each node. The configuration writes these lists and even splits one RDF property, `skos:exactMatch`, into `atcCodes`, `rxcui` and `meshId`. Section 2.2 shows how this works for names in three languages. Third, it sets the shape of the Japanese data. RDF stores that data as a statistical data cube, and the configuration decides how the cube becomes nodes and relationships. The rest of the model comes from the ontology and the shapes. Table 2 lists the rules.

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

### 2.3 OWL defined classes as Cypher

The ontology defines four classes by their properties. These OWL defined classes have no counterpart in a property graph. An SGLT2 prescriber, for example, is a healthcare professional who wrote at least one prescription for a product with a substance in the SGLT2 inhibitor class. Stardog infers the members of such a class at query time. The specification has no inference, so the compiler turns each definition into a Cypher statement that sets an optional label. Code 2 shows both.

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

Two details of the Cypher pattern come from other OWL axioms. First, the definition says that a prescriber *writes* a prescription, but the graph stores only the reverse link, `PRESCRIBED_BY`. The ontology declares the two as the same link read in opposite directions, so the compiler simply turns *writes* into `(n)<-[:PRESCRIBED_BY]-`. Second, each substance is linked only to its direct parent class, such as SGLT2 inhibitors. The OWL ontology adds that a substance also belongs to every broader class above it. In Cypher, this becomes the variable-length path `-[:BROADER*0..]->`, which climbs zero or more steps up the class tree. Tirzepatide shows why this matters. Tirzepatide acts on both the GIP and the GLP-1 receptor, and its class, the GIP receptor agonists, sits one level below the GLP-1 class. The path reaches the GLP-1 class through the GIP class, so tirzepatide prescribers count as GLP-1 prescribers without a rule of their own.

### 2.4 Simple rules survive, complex ones are lost

The compiler writes a verdict for every OWL axiom and every SHACL constraint. Of the 61 SHACL rules, 13 are fully enforced by Neo4j and 12 partly. Another 10 are recorded in the model but not enforced. The remaining 26 are lost. They include all 10 SHACL-SPARQL constraints and all five "exactly one of" rules, such as "a beneficiary count is present or flagged as suppressed". They also include value ranges and comparisons between two properties. n10s fares differently on the same file. Its rules had to be imported one by one, because n10s rejects a whole file when a single rule uses something it does not support. In this file, that rule requires the data year to be a year (`xsd:gYear`), a datatype n10s cannot handle. Imported separately, 29 rules compile and 31 are silently ignored.

On the OWL side, the losses are property chains, disjointness and property hierarchies. Several datatypes also lose precision. A year becomes an integer, and an exact decimal becomes a floating-point number. The link to IDMP-O, the Pistoia Alliance's ontology for medicinal products, is lost too, though less visibly. In RDF, the project's `MedicinalProduct` class is a subclass of IDMP-O's `MedicinalProduct`, and their full web addresses keep the two apart. A Neo4j label, however, keeps only the last part of each address. Both classes would therefore become the same label, `MedicinalProduct`. The same happens to `Substance`, and to `Organization`, which is linked to a class of the same name in the OMG Commons ontology. The link is still written into the model file, in a free-form section where a project can keep its own data. Neo4j ignores that section, so no query can use the link.

A prescription aggregate, such as one doctor's claims for Jardiance in 2024, is a node in RDF, because an RDF statement has no place for numbers of its own. A Neo4j developer would likely turn it into a relationship, because Neo4j can store numbers on a relationship. The compiler, however, keeps the node, so every class of the ontology stays a label. The cost is one extra hop in every query about prescriptions.

## 3. Loading and checking the numbers

The project's export script writes the RDF graph into CSV tables, one per node type and relationship type. The model records which table fills which node or relationship. The project's loader is generic. It reads the model and follows it to create the constraints, load nodes, connect them and finally run the defined-class statements. On Neo4j 2025.06, it loads 182,389 nodes and 347,918 relationships in 16 seconds. 

The resulting defined classes in Neo4j have exactly the same members as Stardog's reasoner finds. The only difference is timing. Stardog infers the classes on every query with reasoning on. Neo4j stores them once at load time. After a data change, the defined-class statements must therefore run again.

Next, each of the 13 business queries from the previous articles got a Cypher twin. A script runs the SPARQL query on the RDF files and the Cypher query on Neo4j, then compares the rows. All 13 match, with every number exact. Code 3 shows one pair.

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


## 4. An AI agent on the graph

### 4.1 The test

The previous article asked an AI agent 12 business questions about the Snowflake semantic view. Seven are about Connecticut and five about Japan, and several are in Japanese. This article asks the same questions of the Neo4j graph and scores the answers against the same ground truth. The agent is Claude Code with the Claude Opus 5.5 model. It runs headless with nothing but the MCP tools, so it sees no project files and no instructions beyond the tools. Each question runs three times. Neo4j's official MCP server provides the Cypher tool in read-only mode. The agent works in four setups, listed in Table 3.

| Setup | What the agent gets | Checks passed |
|---|---|---|
| Official Neo4j MCP server | the graph schema: labels, relationship types and properties | 54/66 |
| + the Ontology Graph Spec model | descriptions, aliases and rules from the model | 47/66 |
| + model and semantic-layer guide | caveats, conventions and verified queries | 66/66 |
| Snowflake semantic view, previous article | metrics, synonyms, instructions and verified queries | 66/66 |

Table 3. Agent results, 22 checks per run, three runs.

<!-- Figure 2: bar chart of Table 3. -->

### 4.2 With only the graph schema, the agent gets most answers right

With the official Neo4j MCP server, which offers only the graph schema and a Cypher tool, the Claude Code agent already passes 54 of the 66 checks. It explores the graph with Cypher, finds the right relationships and writes Japanese specialty names from `prefLabel_ja`. It even finds the `SGLT2Product` label and uses it as a shortcut instead of walking the class tree. The optional label set from the OWL defined class thus pays off at query time.

The misses come where the answer depends on a business convention. Asked which class has the highest share of patients aged 75 and over in Japan, the agent names the right class. Yet it computes the share on tablets added across products instead of on yen. Asked about cost per claim, it never reports cost per 30-day fill, which is the fairer comparison. In addition, the Japanese question about Boehringer Ingelheim's SGLT2 share is ambiguous on a graph that holds two countries. The agent guessed one country and, in two of three runs, got the US denominator wrong.

### 4.3 With the Ontology Graph Spec model, the agent resolves names in any language

Next, the agent gets a second, small MCP server next to the official one. This server knows the graph only through the Ontology Graph Spec model file and offers two tools. The first describes the model: its labels, relationships and properties, with their descriptions, aliases and rules. The second finds nodes by any name in English, Japanese or Chinese, searching the name properties that the model declares. The server adds no text of its own: every description, alias and rule it returns was compiled from the ontology. The test therefore measures what the specification itself carries.

The name lookup helps at once. For "ベーリンガーのSGLT2阻害薬シェアは？", it returns both the global corporate group and Nippon Boehringer Ingelheim. The agent therefore answers for both countries, and both answers are correct. This question rises from one in three to three in three.

### 4.4 Yet a SHACL message in the model misleads the agent

Overall, however, the setup of Section 4.3 lowers the score from 54 (Section 4.2) to 47. The cause is one SHACL message taken out of context. In the NPI Registry, 130 prescribers list their primary specialty as "Student in an Organized Health Care Education/Training Program", which says nothing about what they treat. A SHACL rule flags these 130 prescribers. Its message reads: "use the CMS prescriber type for analysis". The CMS prescriber type is a free-text field in the Medicare data. The Ontology Graph Specification can express simple rules, such as a required or unique property, but not a rule restricted to some prescribers. The compiler therefore wrote the message and its restriction to these 130 prescribers into the model's free-form section (Section 2.4), which only this project's own tools read. The MCP server then showed the agent only the message, not its restriction. The agent thus took the message to apply to all prescribers. It grouped every prescriber by the CMS prescriber type instead of the primary specialty. As a result, both questions about specialties failed in all three runs. The answer to the Japanese question also lost its Japanese specialty names, because these names belong to the primary specialties, not to the CMS prescriber type.

The lesson reaches beyond this file. A message without its restriction is not harmless text. Instead, an agent applies it to everything. Section 4.5 shows how an explicit convention overrides such a message.

### 4.5 With a semantic layer, the score matches Snowflake

The Stardog and Snowflake servers give their agents more than the ontology. They carry caveats such as "compare in yen". They also carry conventions, which are rules for how to query and count, such as using cost per 30-day fill or taking national totals from the prefecture slices only. Finally, they carry verified example queries. Here, the small server from Section 4.3 gets the same material: the same caveats word for word, the conventions in Cypher, and the 13 Cypher queries from Section 3 as examples. Together, they form a semantic-layer guide.

With that guide, the agent passes all 66 checks, like the Snowflake view. It computes the age share in yen, reports cost per 30-day fill and answers the Boehringer question for both countries. The misleading SHACL message is still in the description. Yet the convention to use the primary specialty for shares by specialty outweighs it, and no answer uses the CMS free-text type. This shows that the agent's accuracy depends on the semantic layer, not on the database.

The result separates two layers that are often mixed up. An ontology says what things are. It is the catalogue: Jardiance is a medicinal product, its active substance is empagliflozin, and empagliflozin is an SGLT2 inhibitor, which is a kind of blood glucose lowering drug. It also names each concept in every language and states what makes data valid. These statements stay true whatever question is asked.

A semantic layer, by contrast, says how to count and compare. A company's market share is its claims divided by all claims in the class. Cost per 30-day fill is fairer than cost per claim. Japanese quantities must be compared in yen, because tablets and pens cannot be added. These are agreements made for a business purpose. Another team could choose differently without the ontology being wrong.

In this project, OWL, SKOS and SHACL form the ontology, while the Snowflake metrics, the verified queries and the instructions of the MCP servers form the semantic layer. With the model compiled from the ontology, the agent passed 47 of 66 checks. With the semantic layer added, it passed all 66. Neither replaces the other.

These results have limits. Each question ran only three times per setup. A script scores each answer by searching its text for the right numbers and names, so an answer in an unusual format can lose a point. Furthermore, the Snowflake test sent the US questions to a view with US data only. The Neo4j graph holds both countries, which makes some questions harder. Still, the guide fixed every wrong answer of the other two setups.

## Conclusion

Compiling an OWL ontology into the Ontology Graph Specification is mechanical, measurable and repeatable. The model carries structure, names in three languages and simple constraints well. Moreover, the load script takes the whole graph structure from the model: constraints, nodes, relationships and the labels of the defined classes. No Cypher for this graph is written by hand, yet the result is exact. All 13 business queries return the same rows as in SPARQL, and the labels of the defined classes sit on exactly the nodes that the Stardog reasoner infers.

The specification is at an early stage, however, and by its own account it is "not RDF, not OWL: no triples, no IRIs, no inference." It has no RDF serialization and no standard field for the condition of a rule. In November 2026 it had no Python library, and its YAML reader rejected valid files. The older RDF bridge, n10s, did not load on the 2026 releases of Neo4j. The RDF graph should therefore stay the governed master copy, with Neo4j as one of its targets.

The three engines therefore take different roles, as Table 4 shows.

| Engine | Role in this project | Strength |
|---|---|---|
| Stardog | where the meaning lives | live reasoning, all SHACL rules, language tags |
| Snowflake | where analysts and SQL agents work | a semantic layer at warehouse scale |
| Neo4j | where traversal is natural and fast | needs the RDF master and a semantic layer on top |

Table 4. Three engines, three roles.

The agent test adds the final point. An agent needs the ontology to find the right drugs, classes and companies in any language. It also needs a semantic layer that tells it how to count them, for example in yen or per 30-day fill. With both, the agent answers the same questions correctly on Neo4j as on Snowflake. In this project, however, only the ontology compiles to every engine. The business rules of the semantic layer were written once for Snowflake and again for Neo4j. Writing these rules once and compiling them to every engine, as the ontology already is, is therefore the next step.

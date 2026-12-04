# Neo4j extension: the ontology compiled into the Neo4j Ontology Graph Specification

Article 3. The OWL/SKOS/SHACL ontology stays the master; a generated Ontology Graph Spec (OGS) model drives a Neo4j
copy of the graph, as `build_osi.py` does for Snowflake. Measure what survives, prove numeric parity, test an agent.

## Step 0: spec check (2026-11-27)

**Sources.** Blog "The Neo4j Ontology Graph Specification: a pragmatic, open, AI-first approach" (Barrasa, Hane,
2026-11-05). Repo `github.com/neo4j/ontology-graph-spec` (Apache-2.0, cloned at `d3b4ec6`, 2026-11-26). Spec 1.1.0
(1.1.0 only adds `aliases` on properties). npm `@neo4j/ontology-graph-spec` 0.13.0, still pre-1.0. The URL that
started this (`/blog/developer/using-owl-with-neo4j/`) is a 2013 community post about the OWL API and HermiT. Its
`dateModified` is 2026-11-12, but it is not the new feature.

**Libraries.** Kotlin (reference), Java, JS/TS (compiled from Kotlin), Go (bundles Kotlin/Native). No Python. Plan:
generate the model in Python, run `check-jsonschema` against `ontology-graph-spec.schema.json`, and run
`scripts/ogs/ogs_validate.mjs` (`cd scripts/ogs && npm install`, then
`node ogs_validate.mjs [--set core|all|...] model.json`) for the library's rule checks.

**Toolchain verified.** Both validators accept the spec's own examples (`sample-patient-journey`, the Go test
example). The library's core rules fire on a hand-written probe of this domain:

| Variant | JSON Schema | Library (core) |
|---|---|---|
| valid probe (ja/zh aliases, IDMP-O `reference`, implied + optional labels, `pattern`, custom data) | ok | 0 issues |
| relationship to a missing node | ok | `missing_relationship_to_node` |
| duplicate alias | ok | `duplicate_node_alias` |
| `min_count` > `max_count` | ok | `relationship_min_count_exceeds_max` |
| `pattern` and `one_of` together | ok | `property_pattern_one_of_conflict` |
| alias as `{value, lang}` | rejected | decode error |
| unknown field (`minLength` on a property) | rejected | **accepted and silently dropped** |
| invalid type | rejected | decode error |

So both checks are needed: JSON Schema catches unknown fields, and the library catches broken references.

**Library quirks found.**
- The JS YAML decoder rejects valid YAML: an unquoted URL (`schema: https://...`) fails with
  `deserializing nested class for '1'`. PyYAML writes URLs unquoted. **Generate JSON** (or quote every string).
  Worth an upstream issue.
- The `all` set flags every property without `name` (`missing_property_name`). The spec's own samples fail it too.
  Gate on `core` (+ `labelled`, `consistentSchema`), not `all`.
- Decoding expands shorthand: `must_exist: true` becomes a constraint, so a round trip does not return the input
  text.
- Non-ASCII aliases and nested custom data survive a round trip.

**Coverage, from `docs/modules/format/pages/interoperability.adoc`.** "It is not RDF, not OWL: no triples, no IRIs, no
inference." The libraries validate the model, not the data. The database enforces only the identifier label and the
`EXISTS`/`UNIQUE`/`KEY`/`PROPERTY_TYPE` constraints. Relationship ends and counts, `one_of`, `pattern`, `aliases` and
`reference` are descriptive only.

Expected mapping of this ontology (to be measured in step 1):

| Ours | OGS | Verdict |
|---|---|---|
| `owl:Class` | node, `labels.identifier` | covered |
| `rdfs:subClassOf` (incl. to IDMP-O) | `implied` labels, flattened, no inference | covered, descriptive |
| IDMP-O alignment | `reference`, one URI per node | partial |
| `dm:SGLT2Prescriber` etc. (inferred) | `optional` label; materialisation is our code | lost (no inference) |
| property chain `inTherapeuticClass/skos:broader*` | none | lost |
| `owl:AllDisjointClasses`, `owl:FunctionalProperty` | none / relationship `max_count: 1`, not enforced | lost / descriptive |
| `skos:prefLabel`/`altLabel` en/ja/zh | `aliases`: plain strings, no language | lossy (custom data can carry them, nothing reads it) |
| SKOS concept schemes (ATC tree, NUCC) | data, not schema | n/a, stays as nodes |
| SHACL: NPI 10 digits | `pattern` | covered, descriptive |
| SHACL: ≥1 substance | `min_count: 1` | covered, descriptive |
| SHACL: required property | `must_exist` | covered, enforced |
| SHACL: counts ≥ 0, one English prefLabel, count-or-suppression flag, SHACL-SPARQL | custom data at best | carried / excluded |

## n10s on Neo4j 2026.10.2 (2026-11-27): does not work

Local Neo4j Desktop instance, Enterprise 2026.10.2, n10s 2025.06.1 (latest release, 2026-06-16), APOC
2026.10.2 core. `n10s.*` added to `dbms.security.procedures.{unrestricted,allowlist}` (backup:
`conf/neo4j.conf.bak-20261127`).

Only 39 n10s procedures register. `GraphConfigProcedures`, `AddProcedures`, `NsPrefixDefProcedures` and `MappingUtils`
fail to load with `java.lang.IllegalAccessError: failed to access class ...$GraphConfigException ... (in loader 'app';
... in loader org.neo4j.procedure.impl.ProcedureClassLoader)`. The plugins folder is on the JVM classpath (`-cp
.../plugins/*`), and 2026.x loads each plugin again in its own `ProcedureClassLoader`. n10s's package-private and
nested classes end up split across the two loaders. Without `n10s.graphconfig.init` no RDF import runs ("A Graph
Config is required"). `n10s.validation.shacl.import.inline` fails with the same error. APOC is unaffected. No issue
on the n10s GitHub matches `IllegalAccessError` yet.

Route: a second Desktop instance on the version n10s targets. Report upstream.

## n10s on Neo4j 2025.06.2 (2026-11-27): works

Second Desktop instance (`dbms-182591d4...`), Enterprise 2025.06.2, APOC 2025.06.2 core, n10s 2025.06.1, same
allowlist change. 55 procedures register and `/rdf` mounts. Gotcha: two restarts in quick succession left the
`neo4j` database offline ("file is locked by another process"). `START DATABASE neo4j` on `system` fixed it.

Test: `.venv/bin/python scripts/ogs/test_n10s.py` (refuses a non-empty database, cleans up). Config:
`handleVocabUris: SHORTEN, handleMultival: ARRAY, keepLangTag: true`. Register prefixes with
`n10s.nsprefixes.add` **before** importing, or n10s names our namespace `ns2__`.

- **Import.** Ontology 565, therapeutic classes 446 and substances 894 triples, all OK.
- **Language tags survive.** `skos__prefLabel = ["エンパグリフロジン@ja", "empagliflozin@en", "恩格列净@zh"]`.
  `n10s.rdf.getLangValue('ja', ...)` finds SGLT2阻害薬 and its 7 substances with ja/zh names.
- **IRIs survive.** Each node has a `uri`. `skos:exactMatch` to MeSH, ATC, RxNorm and Wikidata becomes relationships.
  The `/rdf/neo4j/cypher` export returns the original Turtle with language tags.
- **Inference is at query time and limited to hierarchy.** `n10s.inference.nodesInCategory(BloodGlucoseLowering,
  {inCatRel: dm__inTherapeuticClass, subCatRel: skos__broader})` returns 39 substances, the same as plain Cypher
  `-[:dm__inTherapeuticClass]->()-[:skos__broader*0..]->`. `nodesLabelled` follows `rdfs:subClassOf`. No property
  chains, no defined classes (`SGLT2Prescriber`), no disjointness.
- **SHACL (the real 0.3.0 shapes file).** n10s rejects the **whole file** on the first unsupported construct
  (`xsd:gYear` in `sh:datatype` on `dm:dataYear`). Imported unit by unit (each node shape's own constraints, each
  property shape, each SHACL-SPARQL constraint): **61 units: 29 compile, 31 are silently ignored, 1 is rejected.**
  - Ignored without a warning: all 10 SHACL-SPARQL constraints, all 5 `sh:xone` (e.g. count present or suppression
    flag set), every shape targeted with `sh:targetSubjectsOf`/`targetObjectsOf` (NPI 10 digits, Japanese
    product codes, NHI price), and the `skos:prefLabel` language rules (`sh:languageIn`, `sh:uniqueLang`: one
    English prefLabel, en/ja/zh present).
  - Compiled: `sh:minCount`/`maxCount`, `sh:class`, `sh:datatype` (not gYear), `sh:minInclusive`/`minExclusive`,
    `sh:pattern`, `sh:in`, an inverse path.
  - Proven to fire: a broken substance (two English prefLabels, no Japanese label, no class, no scheme) yields only
    2 violations (missing `dm:inTherapeuticClass`, missing `skos:inScheme`). The duplicate English label and the
    missing Japanese label pass, so the multilingual contract is not enforced.

For the article: n10s keeps what the Ontology Graph Spec drops (IRIs, language tags, a SHACL subset on the data),
so those losses come from the spec, not from Neo4j. OWL reasoning and the SHACL-SPARQL/xone/language rules are lost
on both. n10s also does not run on the current Neo4j (2026.x).

## Step 1: `scripts/build_ogs.py` (2026-11-27)

`.venv/bin/python scripts/build_ogs.py` compiles ontology 0.6.0 and the shapes into
`semantic/ogs/diabetes-market.ogs.json` (OGS 1.1.0) plus `loss-report.{md,json}`. The output is deterministic. Gate:
the vendored JSON Schema (`semantic/schema/ogs-1.1.0-d3b4ec6.schema.json`) and the library sets core, labelled,
consistentSchema and mappable. All pass with 0 issues (mappable needs `supported` types on every table column).

**What comes from where.** The ontology supplies:
- 14 nodes: the 13 asserted classes plus `qb:Observation`, with the class local name as the identifier label.
- Datatype properties, placed by `rdfs:domain`. The domain-less Data Cube properties `dm:month` and `dm:quantity` are
  placed by CONFIG.
- Relationships, from object properties via domain/range. Types are UPPER_SNAKE of the local name.
- Types: xsd mapped to Neo4j types.
- Descriptions (`skos:definition`) and aliases (all `rdfs:label`/`skos:altLabel`, en/ja/zh flattened).
- Implied labels from `rdfs:subClassOf` (Person, Concept, Slice, TherapeuticIndication).
- Optional labels from the 4 defined classes.

The shapes supply `must_exist`, PROPERTY_TYPE constraints, `pattern`, `one_of` and relationship-end counts. CONFIG
adds only what OWL does not say: keys, `iri`, the SKOS label properties per kind of concept (one property per
language: `prefLabel`, `prefLabel_ja`, `prefLabel_zh`, `altLabels_{en,ja,zh}`), external codes (ATC, RxNorm, MeSH),
the SKOS relationships (5 × BROADER, 4 crosswalk match types), and the Data Cube shape.

**Design choices.**
- `dm:Prescription` stays a node, as in the ontology. A relationship with properties would be more idiomatic, but
  the compiler stays mechanical.
- `dm:writes` (inverse) gets no relationship type of its own.
- `dm:npi` is excluded for privacy.
- Every node keeps its RDF IRI in `iri`, which is UNIQUE.
- `reference` is the term's own IRI. IDMP-O alignments ride in `custom.glp.subClassOf`.
- Each defined class becomes a Cypher materialization pattern in `custom.glp.definedClasses`, e.g. for
  SGLT2Prescriber `(n)<-[:PRESCRIBED_BY]-(:Prescription)-[:FOR_PRODUCT]->...-[:IN_THERAPEUTIC_CLASS]->()-[:BROADER*0..]->(:TherapeuticClass {id:'SGLT2Inhibitor'})`.
  The property chain and the inverse are compiled in.
- Warning/Info shapes never become constraints.
- Rules with conditional targets (`sh:targetSubjectsOf dm:yjCode`) keep their value constraints (`pattern`, type) but
  not their cardinalities, which would apply to US products too.
- `data_source_tables`/`mappings` point at `data/neo4j/{nodes,relationships}/*.csv` (gitignored), which step 2
  writes. Column = property id.

**Result (`semantic/ogs/loss-report.md`).**

SHACL, 61 rules (same units as the n10s test):

| Status | Rules |
|---|---|
| Fully enforced by Neo4j | 13 |
| Partly enforced | 12 |
| Described, not enforced | 10 |
| Lost | 26 |

The lost rules are all 10 SHACL-SPARQL constraints, all 5 `sh:xone`, the value ranges, the property comparisons, the
Warning/Info rules and the conditional cardinalities.

Compare n10s: 29 compiled, 31 ignored, 1 rejected, and it does not enforce the language rules. In OGS, splitting
labels into one property per language makes "needs a Japanese/Chinese prefLabel" an EXISTS constraint (enforced) and
"at most one per language" automatic.

OWL, 162 items: enforced 28, mechanism 18, descriptive 90, lossy 10, carried 15, excluded 1.
- Lossy: `xsd:gYear` → INTEGER, `gYearMonth` → DATE, `decimal` → FLOAT, `nonNegativeInteger` → INTEGER.
- Carried: the 4 defined classes, both property chains, the 2 `subPropertyOf`, disjointness, the IDMP-O alignments
  whose local name equals ours (MedicinalProduct, Substance, Organization collapse into one label each), seeAlso, and
  the version history.

## Step 2: export and load (2026-11-27)

`.venv/bin/python scripts/export_neo4j.py`, then `.venv/bin/python scripts/load_neo4j.py [--reset]`. The driver
`neo4j==5.28.2` is in requirements.txt. Credentials are `NEO4J_*` in `.env`.

**Export.** `export_neo4j.py` writes the 38 tables the model maps (`data/neo4j/`, gitignored) from the Snowflake
export tables, which are parity-checked against the graph. The indications of the Japanese products are not in
those tables; they come from `data/rdf/ndb-products.ttl` (510). The script fails if a table's columns differ from
the model's property ids. `EXACT_MATCH` stays empty: the computed 薬効分類 crosswalk has 10 narrow, 1 broad, 4 related
and 0 exact matches.

**Load.** `load_neo4j.py` is generic. It reads only the model:
- constraints from the shorthands and the PROPERTY_TYPE entries (63);
- nodes per NODE mapping, with identifier and implied labels;
- relationships per mapping, where every row must find both ends;
- the 4 defined-class Cypher patterns.

It then checks every label, type and constraint against the model and the tables. Neo4j 2025.06.2 holds 182,389
nodes and 347,918 relationships after a 16 s load.

**The compiled OWL definitions match the Stardog reasoner exactly:**

| Defined class | Count |
|---|---|
| SGLT2Prescriber | 2,701 |
| GLP1Prescriber | 2,362 |
| Both (prescribers) | 1,813 |
| GLP1Product | 37 (Japan 249: 23, Japan 396: 2, US: 12) |
| SGLT2Product | 27 |

The reasoner figures are in `docs/findings.md` and `docs/query-results.md`. The difference: Stardog infers them on
every query with reasoning on, while Neo4j stores them once at load time. A data change requires rerunning the
patterns.

## Step 3: Cypher parity (2026-11-27)

Every business query has a Cypher twin in `queries/cypher/*.cypher`: 13 queries, 5 US and 8 Japan, 2 of them with
reasoning. The provenance queries have no twin because the provenance graph is not in Neo4j.
`.venv/bin/python scripts/check_cypher_parity.py` compares each twin with its reference and writes
`data/validation/cypher-parity.json`:
- **Reference for the 11 queries without reasoning:** the SPARQL run on the generated RDF (pyoxigraph, as in
  `run_queries.py --local`).
- **Reference for the 2 reasoning queries:** Stardog's reasoning-on tables in `docs/query-results.md`.

**13 of 13 match row for row**, numbers exact. In 4 queries the row order differs, but the sort-key sequences are
identical, so only ties are ordered differently. Each Cypher query takes 0.03–0.2 s on the local instance.

Translation rules that kept the numbers exact:

| SPARQL | Cypher |
|---|---|
| `dm:inTherapeuticClass/skos:broader*` | `-[:IN_THERAPEUTIC_CLASS]->()-[:BROADER*0..]->` |
| `skos:prefLabel|skos:altLabel "SGLT2阻害薬"@ja` | `prefLabel_ja = ... OR ... IN altLabels_ja` |
| reasoning-on `a dm:GLP1Product` | the label set at load time |
| decimal division | `1000.0 *` (Cypher truncates `int / int`) |
| bag semantics | each join mirrored, plus DISTINCT where the SPARQL has it |
| a triple pattern on an optional value | `IS NOT NULL` |

The one difference the check found was in the model, not the query. Japanese products have only a Japanese
`rdfs:label` (full-width) plus a half-width `skos:hiddenLabel`, and the export had put the hidden spelling into
`name`, which the model defines as the English label. It is now fixed: JP products get `name_ja` + `hiddenLabels`.

It also exposed a compilation subtlety. The SHACL rule "a product needs an rdfs:label" means *in any language*.
With one property per language, it cannot be a single EXISTS constraint, so it is now reported as lossy instead of
enforced on `name`. The language split enforces "needs a Japanese label" but cannot enforce "needs a label".
SHACL tally: fully 13, partly 12, described 10, lost 26.

## Step 3b: agent test over the official Neo4j MCP server (2026-11-27)

Run with `.venv-snowflake/bin/python scripts/eval_claude_neo4j.py <label> [--runs N]`, which writes
`data/validation/claude-eval-neo4j-<label>.json`. The 12 questions of `eval_claude.py` (7 US, 5 Japan) use the
same headless Claude Code setup (`claude -p`, no built-in tools, no other servers, working directory outside the
repo) and the same scoring. The ground truth is the one saved with the Snowflake runs (`claude-eval-{us,jp}-native.json`),
so nothing connects to Snowflake. The Snowflake-only check `share.prepared_metric` is dropped.

The tools are the stock `neo4j-mcp` v1.5.3, with `NEO4J_READ_ONLY=true` and only `get-schema` and `read-cypher`
allowed: no instructions, no `describe_model`, no `resolve_term`. The run uses the logged-in subscription; the
cost figure is the API-price equivalent.

**Run 1** (1 run per question, claude-opus-5-5): **18/22 checks pass**. The Snowflake native views passed 22/22
over 3 runs. Mean 5.5 turns, 3.5 Cypher queries, 21 s, $0.16 API-equivalent per answer.

| Question | Neo4j | Snowflake | What happened |
|---|---|---|---|
| ja-specialty, share, bi-share, glp1-share, top-cost | all ✓ | all ✓ | Japanese specialty names from `prefLabel_ja`; class roll-up done right |
| jp-tokyo, jp-bi-share, jp-glp1-cat, jp-mounjaro | all ✓ | all ✓ | |
| cost | 2/3 | 3/3 | Cost per claim only, no cost per 30-day fill. The semantic view had that metric and said why it is fairer. |
| ja-bi-share | 0/2 | 2/2 | ベーリンガーのSGLT2阻害薬シェアは？ read as Japan (the graph holds both countries; the Snowflake eval saw only the US view): 37.5% by value, correct for Japan. Its US side said 69.1%: an inner join on MANUFACTURED_BY dropped generic dapagliflozin from the denominator (truth 68.4%). |
| jp-age | 1/2 | 2/2 | Right class (グリニド), but the share was computed on tablets added across products (48.5%) instead of yen (48.2%). |

**Reading.** Every miss is a piece of meaning that our own MCP servers (Stardog, Snowflake) put in their
instructions ("compare in yen", "quantities cannot be added across products", "Medicare Part D only") or in a
prepared metric. The stock server gives the agent the structure (`apoc.meta`) and nothing else. The OGS model
holds part of this meaning: the `dispensingUnit` description says "Quantities in different units cannot be added".
But no tool reads the model.

A plus: the agent used the materialized defined class `:SGLT2Product` from `get-schema` directly as a shortcut, so
the compiled OWL definition paid off at query time.

Caveat: 1 run per question against 3 for Snowflake. One miss in 1 run is weaker evidence than 0/3 would be.

## Step 3c: with and without the OGS model, 3 runs each (2026-11-27)

**The second arm.** `mcp_server/neo4j_server.py` (glp-neo4j) runs next to the same stock server and adds two
tools. Every sentence it returns comes from `semantic/ogs/diabetes-market.ogs.json`: no hand-written caveats, no
example queries, unlike the Stardog and Snowflake servers.
- `describe_model` renders the model: labels, descriptions, aliases, typed properties with rules, relationship ends
  and counts, the defined-class Cypher, and the SHACL messages carried in `custom.glp`.
- `resolve_term` matches the en/ja/zh label properties the model declares, case- and width-insensitively, in a READ
  transaction.

Run with `eval_claude_neo4j.py <label> [--with-model] --runs 3`. Both arms use the same neutral system prompt
("with the available tools").

| Arm | Checks | US | Japan | Cypher / answer |
|---|---|---|---|---|
| Stock neo4j-mcp only (`stock-r3`) | **54/66** | 36/45 | 18/21 | 3.7 |
| Stock + OGS model server (`model-r3`) | **47/66** | 29/45 | 18/21 | 2.2 |
| Snowflake native semantic view (2026-11-01) | 66/66 | 45/45 | 21/21 | |

**What the model fixed.**
- `ja-bi-share` (ベーリンガーのSGLT2阻害薬シェアは？): 1/3 → 3/3 claims and share. `resolve_term` returned both
  the GLEIF group and Nippon Boehringer, so the agent answered for both countries, correctly. The stock agent
  guessed one country and in 2 of 3 runs got the US denominator wrong.
- `jp-glp1-cat` counts: 2/3 → 3/3.

**What the model broke: a SHACL message out of context.**
- `ja-specialty` and `share` numbers: 3/3 → 0/3 (ja-specialty also loses its Japanese names).
- `describe_model` lists the carried `sh:Info` message of `dms:PrescriberShape`: "Primary specialty is 'Student in
  an Organized Health Care Education/Training Program'; use the CMS prescriber type for analysis."
- In SHACL that advice applies only to the 130 prescribers matched by `sh:not [sh:hasValue dmsp:390200000X]`. The
  spec has no standard field for the condition, so `build_ogs.py` kept the whole rule (constraint, value, message)
  as custom data. `describe_model` (`mcp_server/neo4j_server.py`), however, prints only the message, so the agent
  never saw the condition.
- The agent read it as general advice ("the data model recommends cmsPrescriberType for analysis") and grouped by
  CMS's free-text type instead of the NUCC primary specialty: 6 answers used `cmsPrescriberType`, against 0 in the
  stock arm.
- So the "carried" verdict is not harmless. Carried text without its condition is worse than no text.

**Not fixed by the model** (both arms miss):
- `cost.per_30day_fill` 0/3: the model has no "per 30-day fill is the fairer comparison"; the semantic view had it
  as a prepared metric.
- `cost.single_ingredient` 1/3.
- `jp-age.share`: 1/3 stock, 0/3 model. The agent adds tablets instead of computing yen. The model says
  quantities in *different* units cannot be added, but "compare in yen" is hand-written server prose, not ontology.

Smaller differences: top-cost 6/6 → 5/6, cost level4_only 3/3 → 2/3.

**Reading for the article.**
- A schema alone (stock server) gets most numbers right because the agent explores with Cypher.
- The model's labels and aliases add real value (entity resolution across languages and countries).
- But model text that lost its logical context misleads, and the decisive analytic conventions (yen, per-fill
  cost) are not in the ontology at all. They were in the semantic layer's metrics and instructions.
- Run1 (1 run, old prompt "the neo4j tools") gave 18/22, consistent with stock-r3.

## Step 3d: the fair arm, model + semantic-layer guide (2026-11-27)

`GLP_NEO4J_GUIDE=1` (`eval_claude_neo4j.py --with-guide`) gives the model server what the Stardog and Snowflake
servers give their agents:
- the same scope and caveats, word for word ("compare in yen", "national totals from the prefecture slices", ...);
- the Stardog conventions translated to Cypher. One sentence on cost per 30-day fill comes from the comment of
  the cost example query, which both other servers show;
- the 13 parity-checked Cypher twins as example queries, in the role of Snowflake's verified queries and
  Stardog's example SPARQL.

The misleading SHACL message stays in `describe_model`.

**Result (`guide-r3`): 66/66**, the same as the Snowflake native semantic view. 5.1 turns, 1.9 Cypher queries,
20 s and $0.28 API-equivalent per answer.
- The guide's specialty convention outweighed the out-of-context SHACL message: 0 answers used
  `cmsPrescriberType`.
- `jp-age` is now computed in yen, and cost per 30-day fill is reported.

Run note: the subscription's 5-hour usage limit hit during the first pass, and 10 Japan sessions returned the
limit message. The script now treats such text as an error, never as an answer, and `--retry` reruns only those
sessions (14:00 JST) and merges them.

| Arm | Checks | What the agent had |
|---|---|---|
| Stock neo4j-mcp | 54/66 | Structure only (`apoc.meta`) |
| + OGS model | 47/66 | + descriptions, aliases, rules (carried text without its condition misleads) |
| + OGS model + semantic-layer guide | **66/66** | + caveats, conventions, example queries |
| Snowflake native semantic view | 66/66 | Semantic view (metrics, synonyms, instructions, verified queries) + the same caveats |

**Conclusion for the article.** The database is not the variable: the same agent scores the same on Neo4j as on
Snowflake once it gets the same semantic layer. The ontology (here compiled to OGS) supplies identity and
vocabulary. The semantic layer (caveats, measures, verified queries) supplies how to measure. An agent needs both.

## Next

- Optional: render carried SHACL rules with their condition in `describe_model`, and rerun the model-only arm.
- ~~The article~~: published 2026-12-04, https://dgg32.medium.com/from-a-diabetes-drug-owl-ontology-to-neo4j-898eb15b07ed
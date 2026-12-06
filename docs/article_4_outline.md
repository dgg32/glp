<!-- Outline of article 4, 2026-12-05. Sources: japan_extension.md (12th release, steps 2-5), snowflake_extension.md
(step 6, DuckDB), docs/decisions.md (2026-12-05 entries), data/validation/oxigraph-parity.json,
data/validation/claude-eval-duckdb-trend.json, tests/stardog-reference.json and -changes.json, the rdf_workbench README.
Every number below is taken from those files. Style: no "you", no question-and-answer framing, no "I", short
sentences bridged with transitions, no "about me" framing, do not name the drug_atc graph. Target length
3,500-4,000 words (articles 2 and 3: 4,374 and 4,235). -->

# Article 4 outline

## Title options

1. **A Governed Drug Knowledge Graph Without the Cloud Trials**
   *Oxigraph, owlrl, pyshacl and DuckDB replace Stardog and Snowflake, and a year of monthly Japanese claims data
   moves in*
2. **When a Price Belongs to a Year**
   *Monthly NDB claims data forces a change in a diabetes drug ontology, and an open-source stack checks it*
3. **The Same Answers, 17 out of 17: Moving an RDF Graph from Stardog to Oxigraph**
   *A frozen-reference test, a local workbench and a DuckDB semantic layer for Japan's monthly drug data*

Recommendation: title 1, which says what the article does. Use the subtitle of 2 only if the article leads with the
modelling story rather than the migration (see "Decisions for the author").

## Introduction (~350 words)

- **Hook.** Two limits arrived at the same time.
  - The Snowflake trial ended around 30 November 2026.
  - Stardog Cloud Free caps a database at 1M edges, and the graph already uses 738k.
  - Meanwhile, MHLW started publishing NDB Open Data monthly. A full year of the new monthly release is about 1.4M
    cells, which is more than the free tier can hold as RDF.
- **Series recap, two sentences.**
  - Article 1 built a governed RDF graph of US and Japanese diabetes drug data in Stardog.
  - Articles 2 and 3 compiled it into a Snowflake semantic view and into Neo4j's Ontology Graph Specification.
- **This article.**
  - It moves the graph onto open-source tools that run on a laptop.
  - It checks that every answer stays the same.
  - It then adds the first months of FY2025.
- **Key results, stated up front.**
  - Oxigraph with an OWL 2 RL closure reproduces all 17 frozen Stardog results.
  - The monthly data exposed a modelling error: a price belongs to a fiscal year, not to a product.
  - An agent on the new trend layer passes 17 of 18 checks, each question built around a trap.
- **Figure 1. Architecture, before and after.**
  - The RDF master graph stays the same in both.
  - Before: Stardog (store, reasoning, SHACL) and Snowflake (semantic view).
  - After: Oxigraph + owlrl + pyshacl (check_local), rdf_workbench (browsing and editing), DuckDB (semantic views,
    monthly data).
- GitHub link, same repository.

## 1. What each service did, and what replaces it (~350 words)

- **The limits, briefly.**
  - Stardog Cloud Free:
    - 1M edges, 3 databases, no backups;
    - queries capped at 5 minutes;
    - heavy reasoning queries answered 503;
    - on 2026-10-25 the instance ran out of disk after repeated full reloads.
  - Snowflake: a 30-day trial. A snapshot was taken on 2026-11-29.
- **Table: service → replacement.**

  | Role | Before | After |
  |---|---|---|
  | Store and SPARQL | Stardog | Oxigraph (pyoxigraph 0.5.11, in memory) |
  | Reasoning | Stardog, at query time | owlrl closure, stored as a separate graph of inferred triples |
  | SHACL gate | `VALIDATE` inside the load transaction | pyshacl in `check_local.py` (67 rules, all proven to fire) |
  | Browse, query, edit | Stardog Studio | rdf_workbench (local, Java-free, VocBench style) |
  | Semantic view | Snowflake | DuckDB 2.0.0 with the semantic_views, ossie (OSI) and rdf (R2RML) extensions |
  | Agent access | MCP servers on Stardog and Snowflake | the same SQL MCP server with `GLP_SQL_BACKEND=duckdb` |

- **Not replaced:** Stardog Voicebox; Cortex Analyst; the Stardog virtual graph over Snowflake; roles and service
  users. On DuckDB, read-only protection comes from opening the file `read_only`, not from database roles.

## 2. Proving the answers did not change (~650 words)

- **Method: freeze once, compare forever.**
  - Every stored query ran once more on the live Stardog database. All queries were read-only HTTP GETs, and the
    two reasoning queries ran with reasoning off and on.
  - The exact results went into `tests/stardog-reference.json` (ontology 0.6.0, 2026-12-05).
  - From then on the check needs no Stardog.
- **Comparison rules.**
  - Rows are compared as multisets, numbers to 1e-9 relative, and IRIs and strings with their language tags.
  - The two provenance queries describe the build itself (hashes and times), so only their columns and row counts
    count.
- **Reasoning without a reasoning engine.**
  - Stardog infers when a query runs. Here, owlrl computes the OWL 2 RL closure once, and the inferred triples are
    stored in their own named graph: 111,247 triples in 222 s, observations excluded.
  - "Reasoning on" means querying the source graphs plus that graph.
  - One detail: owlrl also derives triples with literal subjects, which RDF cannot store, so they are dropped.
- **Result: 17/17.** That covers 15 queries, with the 2 reasoning queries run in both modes.
- **The check is proven to fire.** Six tests damage the frozen results and expect a reported difference:
  - a number off by one millionth;
  - a label in another language;
  - a missing row;
  - a duplicated row;
  - plus a test showing that the inferred graph is what makes the reasoning queries match.
- **Code 1.** `compare()`, shortened (multiset of rows, float tolerance).
- **A frozen reference needs a change log.**
  - Section 4 legitimately changes one result: GLP-1 products filed under 249 go from 23 to 28.
  - The change is not hidden by re-freezing. Instead it sits in `tests/stardog-reference-changes.json`, with the
    old value, the new value and the reason.
  - A change that no longer matches its row fails like any other difference.
  - **Code 2.** That JSON entry.
- **Speed, honestly.**
  - Most queries finish in under a second on both engines.
  - The prefecture share query takes 37.6 s on Oxigraph against 1.1 s on Stardog. The Japan vs Connecticut mix
    takes 11.4 s.
- **One gotcha, one sentence.** Oxigraph treats a list of default graphs as a multiset: a triple held in two graphs
  is counted twice, where a SPARQL merge would hold it once.

## 3. A workbench instead of a cloud console (~500 words)

- **What it is.** rdf_workbench is a small open-source tool (GitHub link).
  - A project is a folder with a `project.toml`.
  - Each file becomes one named graph with a role: ontology, vocabulary, data or shapes. Each graph can be switched
    on and off.
  - It offers SPARQL, SHACL and an OWL 2 RL switch.
  - Saving patches the Turtle text and keeps comments, so the files stay the source of truth.
- **This repository as a project.**
  - 13 graphs are on by default (about 21k triples) and open in 4.5 s. The prescriptions, the NDB observations and
    provenance are off.
  - Queries with reasoning match Stardog 17/17.
  - SHACL on the real data finds one known warning (Byetta has two application holders). With the broken examples
    switched on: 84 violations, 7 warnings and 1 info, in 8 s.
- **Reasoning cost.** 11 s on the default graphs, but 597 s with everything on, because the workbench reasons over
  the 150k observations too. The checking scripts leave them out.
- **What the workbench found in the data.** Opening the graph in a second tool showed three gaps:
  - The 8 concept schemes had titles only in `dcterms:title`, so they showed as IRI fragments. Fix: `rdfs:label`
    in en/ja/zh.
  - The SHACL messages had no rule ids, so 61 rules fell into 21 groups in the report. Fix: ids by section (V, P,
    JP, Q, H, C, L).
  - The messages had no Japanese version. Fix: every message in @en and @ja.
- **Two tools, two quirks with language tags.**
  - pyshacl 0.40.1 drops the tags of SPARQL-based rules' messages.
  - Stardog puts only one of the two messages into a result, for some rules the Japanese one.
  - So the scripts read messages through one helper that maps a message back to English by its rule id.
- **Figure 2.** A workbench screenshot: the therapeutic-class tree in Japanese, with the SHACL report grouped by
  rule id.

## 4. Monthly data puts time into the model (~800 words)

- **The 12th release.**
  - Monthly, FY2025, April–June 2025 so far; published 2026-10-06, pulled, and re-posted 2026-10-16.
  - Same layout as the 11th release, minus the month tables. Masking thresholds as before (1,000 oral, 400
    injection).
  - 466 products in scope and 351,728 cells for three months. 37% of the cells are masked, against 24% in the
    annual data, because a month holds about a twelfth of the volume.
- **Trap 1: the price year.**
  - Each release prints its own fiscal year's NHI prices. The 11th matches the price list of 2025-03-19, and the
    12th matches the list of 2026-03-18.
  - 391 of the 457 products in both releases changed price.
  - The graph had called them "prices as of 2026-09-02". Ontology 0.6.1 corrected the wording; the published
    articles never stated a price date.
  - **Model change (ontology 0.7.0).** New class `dm:NhiPriceListing`, one per product and fiscal year (976 in
    all), with `dm:fiscalYear` and `dm:listedPrice`.
  - `dm:nhiPrice` stays on the product as the FY2024 price. As a result, all 7 Japan queries, their Cypher twins
    and the semantic views stay unchanged.
  - Six new SHACL rules (JP10–JP15) keep the two in step.
  - **Code 3.** One product with its two listings, in Turtle.
- **Trap 2: one product, two receipt codes.**
  - From October 2024, long-listed originals under 選定療養 carry a second receipt code with the same YJ code.
  - Amaryl 1 mg, base code only, appears to halve in October 2024 and jump in April 2025. Neither is real.
  - Summed per YJ code the series is continuous: 3,273k tablets (2024-09) → 2,707k (2024-10) … 2,181k (2025-03)
    → 2,319k (2025-04).
  - Rule: trends go by YJ code, substance or class, never by receipt code.
- **Trap 3: disappearing products.**
  - 53 products of the 11th release are absent from the 12th. Each was traced, and none is a data loss.
  - 14 of them are generics of makers that stopped selling.
  - Lesson: the price list still carries their YJ code because generics share it, so "still on the price list"
    does not mean the product exists.
- **New products.** Nine new products, including Zepbound (tirzepatide for obesity, four strengths).
  - All Zepbound cells are masked except June 2025, 2.5 mg: 551 kits, ¥1.69M.
  - Its curated indication is obesity, as for Wegovy.
- **Where each part lives.**
  - The graph holds all 519 products and their 976 price listings (738,545 triples).
  - The FY2025 quantities stay in DuckDB. As RDF they would add about 2M triples.
  - The graph keeps the meaning and DuckDB keeps the volume, and nine checks tie the two together. Each check is
    proven to fire; one compares the graph's price per year with each release's.

## 5. A trend layer and an agent with traps (~700 words)

- **JAPAN_TREND**, generated by `build_osi.py` from the same ontology terms, labels and class tree as JAPAN_MARKET.
  - One national month series from April 2024, with FY2024 from the graph and FY2025 from the 12th release. Yen are
    at each fiscal year's prices.
  - Prefecture and sex-age by month from April 2025.
  - 10 metrics. The instructions say: trend by substance, class or YJ code; never by receipt code.
  - It is deployed and checked in one transaction: each of the 4 verified queries equals plain SQL over the tables.
- **Figure 3. Line chart.** National yen per month, 2024-04 to 2025-06, for tirzepatide, semaglutide and
  empagliflozin.
  - Tirzepatide: ¥1.10bn → ¥4.47bn (2025-03) → ¥5.42bn (2025-06).
  - Semaglutide: flat at ¥5.8–6.7bn.
  - Empagliflozin: ¥9.0bn → ¥11.2bn.
  - Caveat: the April 2025 price revision sits inside the March-to-April step.
- **Agent eval.**
  - 4 questions, 3 runs each. Claude runs headless with only the MCP tools.
  - The ground truth is plain SQL on the tables, not the view.
  - Average per answer: $0.20 and 4.9 turns.

  | Question | Trap | Result |
  |---|---|---|
  | Mounjaro by month, to the latest month | crosses the fiscal-year boundary | 3/3 |
  | Amaryl 1 mg monthly quantity since April 2024 | two receipt codes (2,706,561 tablets in 2024-10; the base code alone gives 1,728,701) | 3/3 |
  | SGLT2 spending, June 2025 vs June 2024 | each year's prices: ¥24.20bn → ¥27.30bn; FY2024 prices would give ¥28.16bn | 3/3 |
  | Zepbound per month | not in the annual data; masked cells | 3/3 numbers; obesity-only noted 2/3 |

- **What the result shows.**
  - The semantic view was used in 12 of 12 answers, and raw tables in none.
  - All three Zepbound answers read the masked months as "below 400", not zero.
  - The one miss: an answer compared Zepbound with Mounjaro without saying why they are separate products.
- **Business reading, three sentences.**
  - SGLT2 spending grew 12.8% from June 2024 to June 2025.
  - At constant FY2024 prices the growth would look larger (16.4%): the April 2025 price cuts hide part of the
    volume growth.
  - Tirzepatide grew almost fivefold in 15 months and is closing on semaglutide (¥5.42bn vs ¥6.42bn in June 2025).
  - (Derived: 27.30/24.20 and 28.16/24.20, both against June 2024 at FY2024 prices.)

## 6. What the move costs (~350 words)

- **Lost with Stardog.**
  - Query-time reasoning: the owlrl closure must be rebuilt after each change (222 s).
  - The SHACL gate inside the load transaction: the gate is now a script that must pass before anything is
    published.
  - Speed on the heaviest query (37.6 s vs 1.1 s).
  - Voicebox, and a server several people can use.
- **Lost with Snowflake.** Cortex Analyst, roles and service users.
- **Gained.**
  - No edge cap, so all 519 products and the price listings fit.
  - No cloud disk to fill.
  - The whole check (`check_local.py`, about 12 minutes) runs before any change.
  - Every tool is open source.
- **A closing fact for this section.**
  - The last push to Stardog (ontology 0.7.0, 738,547 triples) first failed. Its SHACL gate, all 67 rules in one
    query, exceeded the 5-minute cap.
  - Validated one shape at a time, the same rules took about 50 s.
  - The free tier's limits now shape the code that talks to it.

## Conclusion (~250 words)

- The RDF graph remains the governed master copy. Which engine stores it is replaceable, as long as a frozen
  reference shows the answers did not move.
- Time is the hard part. Prices, receipt codes and product lists all change by release, and each change needed a
  modelling decision, not just a load.
- A graph and a columnar store can split the work: the graph keeps meaning and rules, while DuckDB keeps monthly
  volume. Checks tie the two together.
- What comes next: the rest of FY2025 as MHLW publishes it, and the native-speaker review of the Japanese SHACL
  messages.

## Figures and code

| # | Content | Source |
|---|---|---|
| Figure 1 | Architecture before and after | new drawing (extend `docs/figure1-architecture.key`) |
| Code 1 | `compare()`, shortened | `scripts/check_oxigraph_parity.py` |
| Code 2 | The known-change entry (23 → 28) | `tests/stardog-reference-changes.json` |
| Figure 2 | rdf_workbench: class tree in Japanese and SHACL report by rule id | screenshot |
| Code 3 | A product with its FY2024 and FY2025 price listings | `data/rdf/ndb-products.ttl` |
| Figure 3 | Monthly yen by substance, 2024-04 to 2025-06 | DuckDB `JP.NATIONAL_MONTH` |
| Table | Agent eval: trap per question | `data/validation/claude-eval-duckdb-trend.json` |

## Decisions for the author

- **Lead story.**
  - Option A: lead with the migration (title 1), with §4 as the reason the migration matters.
  - Option B: lead with time in the model (title 2), with the migration as the setting.
  - Recommendation: A. The parity method is new to the series, and the traps make §4 and §5 the payoff.
- **rdf_workbench is the author's own tool.** Present it as "a small open-source workbench" with a link, without
  "I built", which is consistent with the low-profile preference. §3 could also be cut to one paragraph if the
  article runs long.
- **The final Stardog push.**
  - Keep it as the closing fact of §6, or cut it.
  - Stardog still holds ontology 0.7.0, so the article can say the cloud copy is current.
- **Neo4j.** One sentence: the Neo4j load (article 3) also took the price listings, and Cypher parity is 13/13.
  Alternatively, leave Neo4j out.
- **Agent cost.** $0.20 per answer for the API equivalent. Mention it or leave it out, as in article 3.
- **Before publishing.**
  - Run the eval's Japan questions again (`jp-glp1-cat` now expects 28 and 2).
  - Run `tests/test_shapes_stardog.py` and `tests/test_load_gate.py` by hand, if §6 claims the Stardog gate still
    fires.

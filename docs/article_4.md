---
title: "A Governed Drug Knowledge Graph Without the Cloud Trials"
subtitle: "Oxigraph, owlrl, pyshacl and DuckDB replace Stardog and Snowflake, and a year of monthly Japanese claims data moves in"
status: first draft 2026-12-05
---
<!-- First draft of article 4, 2026-12-05. Outline: docs/article_4_outline.md. Sources: japan_extension.md (12th
release, steps 2-5), snowflake_extension.md (step 6), docs/decisions.md (2026-12-05 entries),
data/validation/oxigraph-parity.json, data/validation/claude-eval-duckdb-trend.json, tests/stardog-reference.json and
tests/stardog-reference-changes.json, the rdf_workbench README, DuckDB JP.NATIONAL_MONTH (Figure 3). Every number
below is taken from those files. Lines in HTML comments are notes for the author and are not part of the article. -->

# A Governed Drug Knowledge Graph Without the Cloud Trials

## Oxigraph, owlrl, pyshacl and DuckDB replace Stardog and Snowflake, and a year of monthly Japanese claims data moves in

Type 2 diabetes affects millions of people in Japan (1, 2), and its treatment is changing fast. Injectable drugs such as Mounjaro and Ozempic lower blood sugar and also help patients lose weight. As a result, doctors prescribe them more and more, Mounjaro in particular: it quadrupled its monthly sales within a single year. Drug makers watch such shifts to plan production, and insurers watch them to plan budgets. Japan's Ministry of Health, Labour and Welfare (MHLW) provides the data: it publishes how much of each drug was prescribed across the country, and since October 2026 it does so for each month instead of only for the whole year.

Three earlier articles (1, 2, 3) built a governed knowledge graph of the type 2 diabetes drug market in the US and Japan. The first article modelled it with OWL, SKOS and SHACL and loaded it into Stardog. The second and third articles compiled the same ontology into a Snowflake semantic view and into Neo4j's Ontology Graph Specification. However, the monthly data is far larger than the Stardog free tier can hold, and the Snowflake trial lasts only 30 days. This article therefore moves the graph onto open-source tools that run on a laptop. Oxigraph stores the graph and answers SPARQL queries. owlrl computes the OWL inferences, and pyshacl checks the SHACL shapes. DuckDB, finally, runs the semantic views and holds the monthly data.

In short, the laptop stack can take over from the cloud stack. Every answer stays exactly the same, and the first months of fiscal year 2025 (FY2025) fit in without a storage limit. The price is slower checks and no shared server. In return, every tool is open source and free. The code is in the same GitHub repository as before.

<!-- Figure 1: architecture before and after. The RDF master graph (OWL, SKOS, SHACL) is the same in both.
Before: Stardog (store, reasoning, SHACL gate) and Snowflake (semantic views). After: Oxigraph + owlrl + pyshacl
(check_local.py), rdf_workbench (browse, query, edit), DuckDB (semantic views, monthly data). Extend
docs/figure1-architecture.key. -->
![](figure1.png)

Figure 1. The same graph before and after the move. Image by author.

## [GitHub - dgg32/glp](https://github.com/dgg32/glp)

## 1. Oxigraph, owlrl, pyshacl and DuckDB take over from Stardog and Snowflake

Stardog served this project well, but the free tier was tight. A database may hold one million edges, and this graph already used 738,000 of them. A full fiscal year of the monthly NDB release holds about 1.4 million cells, so it would not fit. Moreover, an account may hold only three databases, and there are no backups. Queries stop after five minutes, and heavy reasoning queries sometimes made the instance answer with HTTP 503 for a few minutes. On 25 October 2026, the instance ran out of disk after several full reloads, and the database had to be rebuilt from local files. The Snowflake trial ended on 30 November. A snapshot of every table was taken the day before.

Each role of the two services needed a replacement (Table 1). The guiding rule was simple: the RDF files in the repository stay the master copy, and every engine only reads them.

| Role | Before | After |
|---|---|---|
| Store and SPARQL | Stardog | Oxigraph (pyoxigraph 0.5.11, in memory) |
| Reasoning | Stardog, at query time | owlrl closure, stored as a separate graph of inferred triples |
| SHACL gate | `VALIDATE` inside the load transaction | pyshacl in `check_local.py` (67 rules, each proven to fire) |
| Browse, query, edit | Stardog Studio | rdf_workbench (local, Java-free, in the style of VocBench) |
| Semantic view | Snowflake | DuckDB 2.0.0 with the semantic_views, ossie (OSI) and rdf (R2RML) extensions |
| Agent access | MCP servers on Stardog and Snowflake | the same SQL MCP server, switched to DuckDB |

Table 1. Each service and its replacement.

Some features have no replacement. Stardog Voicebox and Snowflake Cortex Analyst are gone, and so is the Stardog virtual graph over Snowflake. Database roles and service users are gone as well. On DuckDB, the MCP server is read-only because it opens the database file in read-only mode. That guarantee is simpler than a role, yet it holds only on one machine.

## 2. Proving that the answers did not change

A migration is only safe if the answers stay the same. The project has 15 stored SPARQL queries. They range from the SGLT2 share by prescriber specialty in Connecticut to the GLP-1 products in each Japanese drug category. Two of them need reasoning, so they run with reasoning off and on. That gives 17 results to compare.

### Freeze once, compare from then on

The comparison needs a fixed reference. Therefore every query ran one last time on the live Stardog database. The script used only read-only HTTP GET requests, and it saved the exact results to `tests/stardog-reference.json` together with the ontology version Stardog held (0.6.0). From then on, the check runs without Stardog.

On the other side, the script loads every file of the build manifest into an in-memory Oxigraph store, one named graph per file as in Stardog. This takes about one second for 734,000 quads. Then it runs each query and compares the rows with the frozen ones. Row order does not matter, so the rows are compared as multisets. Numbers may differ by one part in a billion, because two engines can round a division differently. Strings must match exactly, including their language tags. Only the two provenance queries are compared more loosely. They report content hashes and build times, which change with every build, so only their columns and row counts must match (Code 1).

```python
def compare(variables, ref_rows, got_rows):
    """Rows of ref not matched in got and vice versa (multisets; floats to 1e-9)."""
    ref = [tuple(cell(r.get(v)) for v in variables) for r in ref_rows]
    got = [tuple(cell(r.get(v)) for v in variables) for r in got_rows]
    exact = Counter(ref) & Counter(got)
    ref_left = list((Counter(ref) - exact).elements())
    got_left = list((Counter(got) - exact).elements())
    for r in list(ref_left):                      # then pair what is left with a float tolerance
        match = next((g for g in got_left if all(same(x, y) for x, y in zip(r, g))), None)
        if match is not None:
            ref_left.remove(r)
            got_left.remove(match)
    return ref_left, got_left
```

Code 1. The comparison: exact matches first, then numbers with a tolerance (shortened).

### Reasoning without a reasoning engine

Stardog infers new facts when a query runs. For example, the ontology defines a GLP-1 product as any product with a GLP-1 receptor agonist as active substance, and Stardog finds those products at query time. Oxigraph has no reasoner. Instead, the Python library owlrl computes the OWL 2 RL closure once, before the queries run. The inferred triples go into their own named graph, about 111,000 of them in 222 seconds. "Reasoning on" then simply means querying the source graphs plus that graph. The 150,000 NDB observations are left out of the closure, because no axiom says anything new about them. One detail needed a fix: owlrl also derives a few triples with a literal as subject, which RDF cannot store. The script drops them.

The result is 17 of 17. Every row matches, including the two reasoning queries in both modes. A check that always passes proves nothing, however. Therefore six tests damage the frozen results on purpose and expect a difference. They change a number by one millionth, move a label to another language, delete a row and duplicate one. A further test shows that Stardog's reasoning-on and reasoning-off results differ, so the inferred graph is what makes those queries match.

### A frozen reference needs a change log

A frozen reference has one weakness. The graph will change, and some answers are meant to change with it. Section 4 adds products, so the number of GLP-1 products in one Japanese drug category grows from 23 to 28. Freezing the reference again would hide that change among all the others. Instead, the change is written down with its old value, its new value and its reason (Code 2). The script applies the entry to the Stardog rows before it compares them. If the entry no longer matches its row, the check fails like any other difference.

```json
{"query": "jp-glp1-by-japanese-category-reasoning reasoning=on",
 "since": "ontology 0.7.0 (2026-12-05): the graph holds the 9 products first listed in FY2025",
 "why": "5 of them are GLP-1 products filed under 249: Zepbound 2.5/5/7.5/10 mg and Trulicity 1.5 mg Ateos",
 "where": {"country": "Japan", "category": "その他のホルモン剤（抗ホルモン剤を含む。）"},
 "set": {"products": "28"},
 "was": {"products": "23"}}
```

Code 2. A known change, recorded instead of re-frozen.

### Speed, and one surprise

Most queries finish in under a second on both engines. The heaviest one, however, is much slower on Oxigraph. The SGLT2 share by prefecture takes 37.6 seconds there and 1.1 seconds on Stardog. The comparison of class mixes between Japan and Connecticut takes 11.4 seconds. For a project of this size, that is acceptable. One behaviour of Oxigraph was a surprise. When several named graphs serve as the default graph, a triple that appears in two of them is counted twice, whereas a SPARQL merge would count it once. No query here was affected, yet aggregates over overlapping graphs could be.

## 3. A workbench instead of a cloud console

Scripts check a graph well. However, people also need to browse it: open a class, follow a concept up its hierarchy and look at one product's triples. Stardog Studio did this before. Here, rdf_workbench takes over, a small open-source tool in the style of VocBench that runs locally without Java ([GitHub](https://github.com/dgg32/rdf_workbench)). A project is a folder with a `project.toml` file. Each listed file becomes one named graph with a role (ontology, vocabulary, data or shapes), and each graph can be switched on and off. The tool offers SPARQL, SHACL validation and an OWL 2 RL switch. When it saves an edit, it patches the Turtle text rather than rewriting the file, so comments survive and the files stay the source of truth.

This repository opens as a project with 13 graphs switched on by default, about 21,000 triples, in 4.5 seconds. The prescriptions, the NDB observations and the provenance graph are off. With all graphs on and reasoning enabled, the stored queries again match Stardog 17 of 17. SHACL on the real data reports only one known warning: Byetta has two application holders on record. With the deliberately broken test examples switched on, the report lists 84 violations, 7 warnings and 1 info. Reasoning takes 11 seconds on the default graphs. With everything on, it takes 597 seconds, because the workbench also reasons over the 150,000 observations. The checking scripts leave them out for that reason.

<!-- Figure 2: rdf_workbench screenshot: the therapeutic-class tree with Japanese labels, and the SHACL tab with the
report grouped by rule id (JP10-JP15 visible if possible). -->
![](figure2.png)

Figure 2. The graph in rdf_workbench, with Japanese labels and the SHACL report grouped by rule. Image by author.

A second tool is also a second reader, and it found three gaps in the data. First, the eight concept schemes had their titles only in `dcterms:title`. The workbench reads `rdfs:label` and `skos:prefLabel`, so it showed the schemes as fragments of their IRIs. Each scheme now carries its title as `rdfs:label` in English, Japanese and Chinese. Second, the SHACL messages had no rule ids. The report groups results by an id at the start of the message, so the 61 rules of that time fell into 21 groups. Every message now starts with an id by section, such as JP3 for Japanese products or C13 for claims. Third, the messages existed only in English, so the workbench's language setting had nothing to switch. Every message now also exists in Japanese.

Language tags then caused trouble in two other tools. pyshacl 0.40.1 drops the tags of messages from SPARQL-based rules. Stardog, in turn, puts only one of a rule's two messages into a result, and for some rules it picks the Japanese one. Therefore all scripts now read messages through one small helper. It takes the English message if there is one; otherwise it finds the English message with the same rule id in the shapes file.

## 4. Monthly data puts time into the model

The NDB Open Data is Japan's national claims database in aggregate form. Its 11th release covers FY2024 (April 2024 to March 2025) as one annual table per dimension, and the graph has held it since the first article. The 12th release is new and monthly. MHLW published it on 6 October 2026, pulled it three days later and posted it again on 16 October with a corrected May file. So far, it covers April to June 2025. The layout matches the 11th release, apart from the month tables, and so do the masking rules: a cell below 1,000 tablets, or below 400 for injections, appears as a dash. In scope are 466 products and 351,728 cells for the three months. Because a month holds only about a twelfth of a year's volume, 37% of the cells are masked, against 24% in the annual data. Cleaning the new release was routine. Its meaning, however, raised three traps.

### Trap 1: the price year

Japan's national health insurance sets a price for each product, and the NDB tables print it next to the quantities. Yen values are then quantity times price. The graph called these "prices as of 2 September 2026", the date of MHLW's last update. A comparison with the official price lists proved that wrong. Each release prints its own fiscal year's prices. The 11th release matches the list of 19 March 2025, the end of FY2024. The 12th matches the list of 18 March 2026, the end of FY2025. The difference matters, because prices are revised every April. Of the 457 products in both releases, 391 changed price. The ontology's comments were corrected first in version 0.6.1. Fortunately, the published articles never stated a price date.

The model needed a real change, too. A price belongs to a product and a fiscal year together, so it became a node of its own. Ontology 0.7.0 adds the class `dm:NhiPriceListing`, with a fiscal year and a listed price, one for each product and year (Code 3). In total, the graph holds 976 listings. The old property `dm:nhiPrice` stays on the product as the FY2024 price, because the graph's quantities are FY2024's. As a result, the seven Japan queries, their Cypher twins and the semantic views stay unchanged. Six new SHACL rules keep the two in step. Every Japanese product needs a listing, and a product with FY2024 quantities needs an FY2024 price that equals its FY2024 listing. Moreover, a product may have only one listing per year, and each listing has exactly one year and one positive price.

```turtle
data:product/jp/610443002 a dm:MedicinalProduct ;
    rdfs:label "アマリール１ｍｇ錠"@ja ;
    dm:yjCode "3961008F1020" ;
    dm:nhiPrice 11.0 ;                                   # FY2024, the year of the graph's quantities
    dm:hasNhiPriceListing data:product/jp/610443002/price/2024 ,
                          data:product/jp/610443002/price/2025 .

data:product/jp/610443002/price/2024 a dm:NhiPriceListing ;
    dm:fiscalYear "2024"^^xsd:gYear ; dm:listedPrice 11.0 .
data:product/jp/610443002/price/2025 a dm:NhiPriceListing ;
    dm:fiscalYear "2025"^^xsd:gYear ; dm:listedPrice 10.4 .
```

Code 3. Amaryl 1 mg with its two price listings (shortened). The April 2025 revision cut the price from 11.0 to 10.4 yen.

### Trap 2: one product, two codes

Since October 2024, a patient who insists on a long-listed original drug instead of its generic pays part of the difference. This scheme is called 選定療養. For billing, such originals received a second receipt code, while their YJ code, the product code of the price list, stayed the same. Amaryl 1 mg is an example. Its base receipt code seems to halve in October 2024 and to jump back in April 2025, when Amaryl left the scheme. Neither movement is real. Summed per YJ code, the series is smooth. It falls from 3,273,000 tablets in September 2024 to 2,707,000 in October, as patients move to generics, and reaches 2,181,000 in March 2025 and 2,319,000 in April. The rule that follows is simple. A trend must group by YJ code, substance or class, never by receipt code.

### Trap 3: products that disappear

Fifty-three products of the 11th release are missing from the 12th. Thirty-two of them are no longer on the price list at all. The other 21 are still listed, so each was traced through the monthly tables of the 11th release, and none is a data loss. Two are the extra 選定療養 codes from Trap 2. Fourteen are generics from makers that stopped selling them in autumn 2024. Their usage falls to zero from October 2024. Yet the current price list still carries their YJ codes, because generics of the same ingredient share one code. Therefore "still on the price list" does not mean that a product is still sold. The other five were tiny products that faded out before April 2025.

In the other direction, nine products are new. Among them is Zepbound, tirzepatide for obesity, in four strengths. It contains the same substance as Mounjaro, yet its approved indication is different, so its curated indication is obesity, as for Wegovy. Almost all of its cells are masked. Only June 2025 shows a number: 551 kits of 2.5 mg, worth 1.69 million yen.

### Where each part lives

The graph now holds all 519 products of both releases and their 976 price listings, 738,545 triples in total. The FY2025 quantities, however, stay in DuckDB. As RDF observations, they would add about two million triples, while the graph adds no meaning to them that the tables lack. In short, the graph keeps the meaning and DuckDB keeps the volume. Nine checks tie the two together when the monthly data loads, and each one is proven to fire on damaged input. For example, one check requires that DuckDB derives the same drug classes as the graph for every product. Another requires that the graph's price for each year equals the price printed in that year's release.

## 5. A trend layer and an agent with traps

The monthly data needed a semantic layer of its own, like the Snowflake view for the annual data in the second article. It is called JAPAN_TREND and is generated by the same script as before, from the same ontology terms, labels and class tree. Its main dataset is one national series per product and month from April 2024. FY2024 comes from the graph and FY2025 from the 12th release, and the yen values use each fiscal year's prices. Prefecture and age by month exist only from April 2025. The view defines ten metrics. Its instructions tell a reader to follow trends by substance, class or YJ code and never by receipt code. The view is deployed in the same transaction as the monthly tables, and it is checked there: each of its four verified queries must return what plain SQL over the tables returns.

<!-- Figure 3: line chart, national yen per month (billion yen, unmasked values, each fiscal year's prices), 2024-04 to
2025-06, from DuckDB JP.NATIONAL_MONTH joined to JP.PRODUCT_SUBSTANCE_ALL:
month    empagliflozin semaglutide tirzepatide
2024-04  9.00  6.31  1.10
2024-05  8.77  6.00  1.12
2024-06  8.80  5.92  1.44
2024-07  9.64  6.33  1.94
2024-08  9.47  6.11  2.26
2024-09  9.22  5.82  2.44
2024-10 10.21  6.35  3.00
2024-11  9.88  6.10  3.19
2024-12 10.87  6.65  3.77
2025-01 10.09  6.04  3.75
2025-02  9.71  5.76  3.79
2025-03 10.79  6.34  4.47
2025-04 11.49  6.73  5.07
2025-05 11.02  6.36  5.17
2025-06 11.20  6.42  5.42
Mark the fiscal-year boundary between 2025-03 and 2025-04. -->
![](figure3.png)

Figure 3. Monthly spending in Japan on three substances, April 2024 to June 2025, at each fiscal year's prices. Image by author.

The first trend puts numbers on the fast-moving market from the introduction (Figure 3). Tirzepatide, sold as Mounjaro, grew from 1.10 billion yen in April 2024 to 4.47 billion in March 2025 and 5.42 billion in June 2025. Semaglutide (Ozempic, Rybelsus and Wegovy) stayed between 5.8 and 6.7 billion yen a month. Empagliflozin (Jardiance) grew from 9.0 to 11.2 billion yen. One caution applies to the step from March to April 2025. It contains the April price revision as well as any change in volume.

### The agent eval

The previous articles tested an AI agent on the semantic layer, and this one does too. Claude runs headless with only the MCP server's tools: no files, no project instructions. It answers four questions, three times each. The ground truth is plain SQL on the tables, not the semantic view, so a mistake in the view would show up as a wrong answer. Each question hides one trap (Table 2).

| Question | Trap | Checks passed |
|---|---|---|
| Mounjaro's monthly value, up to the latest month | the series crosses the fiscal-year boundary and two sources | 3/3 |
| Amaryl 1 mg's monthly quantity since April 2024 | two receipt codes: 2,706,561 tablets in October 2024, but 1,728,701 for the base code alone | 3/3 |
| SGLT2 spending in June 2025 vs June 2024 | each year at its own prices: 24.20 → 27.30 billion yen; FY2024 prices would give 28.16 billion | 3/3 and 3/3 |
| Zepbound's monthly use | not in the annual data; most cells masked | 3/3 numbers; obesity-only use noted 2/3 |

Table 2. Four questions, each with a trap. Three runs per question.

The agent passed 17 of 18 checks. It used the semantic view in all 12 answers and never fell back to the raw tables. It grouped Amaryl by YJ code every time, which is what the view's instructions ask for. Furthermore, all three Zepbound answers read the masked months as "below 400 kits" rather than as zero. The one miss was subtle. One answer compared Zepbound with Mounjaro but did not say that Zepbound is approved only for obesity, which is why the two are separate products. The answers cost about 0.20 US dollars each at API prices and took about five turns on average.

The SGLT2 question also carries a business lesson. Spending grew by 12.8% from June 2024 to June 2025. At constant FY2024 prices, however, the same quantities would have grown by 16.4%. The April 2025 price cuts hide part of the growth in volume. A trend in yen therefore always needs a statement about which year's prices it uses.

## 6. Slower checks and no shared server, but no edge limit

The move has a price, too. Stardog infers at query time, whereas the owlrl closure must be rebuilt after every change, which takes 222 seconds. Stardog also ran the SHACL gate inside the load transaction, so invalid data could never go live. Now the gate is a script, `check_local.py`, which must pass before anything is published. It takes about twelve minutes and runs SHACL, rule coverage, the OWL 2 RL consistency check and every query. The heaviest query is slower, too (37.6 seconds against 1.1). Voicebox is gone, and so is a server that several people can use at once. From Snowflake, Cortex Analyst and real database roles are gone.

The gains are just as concrete. There is no edge limit, so all 519 products and their price listings fit, and there is no cloud disk to fill. Every check runs before a change goes anywhere, and every tool is open source. The Neo4j copy from the third article took the price listings, too, and its 13 Cypher queries still match SPARQL row for row.

One last episode shows why the limits mattered. The cloud copy in Stardog received ontology 0.7.0 as a final update. The first push failed. Its SHACL gate ran all 67 rules in one query, and that query exceeded the five-minute limit. Stardog cancelled it and dropped the transaction, so the database stayed unchanged. Validated one shape at a time, the same rules took about 50 seconds, and the second push went through with no violations. The free tier's limits had started to shape the code that talks to it.

## Conclusion

The RDF graph remains the governed master copy of this project. Which engine stores it turned out to be replaceable. Oxigraph, owlrl and pyshacl reproduce what Stardog did, and DuckDB reproduces what Snowflake did, as long as a frozen reference proves that the answers did not move. That reference also needs a change log, because a living graph changes some answers on purpose.

Time was the hard part. Prices, receipt codes and product lists all change from one release to the next. Each change needed a modelling decision, not just another load. A price became a node with a fiscal year, a trend rule moved into the semantic layer's instructions, and a missing product needed tracing before it could be called harmless. Furthermore, a graph and a columnar database can share the work. The graph keeps the meaning and the rules, while DuckDB keeps the monthly volume, and a set of checks ties the two together.

MHLW will publish the rest of FY2025 in later installments, and the pipeline is ready for it. The Japanese SHACL messages still await a review by a native speaker. Meanwhile, the whole stack runs on one laptop, and every number in this article can be rebuilt from public data with the code in the repository.

<!-- Author decisions (from the outline):
- Lead story: migration first (as drafted) or time in the model first (title 2).
- rdf_workbench is presented as "a small open-source tool" with a link, without "I built". Cut §3 to one paragraph if
  the article runs long.
- The final Stardog push in §6: keep or cut. Stardog holds ontology 0.7.0, so the cloud copy is current.
- Neo4j: one sentence in §6 (as drafted) or none.
- Agent cost ($0.20 per answer, API-equivalent): kept in §5; cut if preferred.
- Before publishing: rerun the Japan eval questions (jp-glp1-cat now expects 28 and 2); run
  tests/test_shapes_stardog.py and tests/test_load_gate.py by hand if §6 keeps the claim about the Stardog gate.
- Privacy: no prescriber appears in this article; add the usual one-sentence pseudonymization note only if the US data
  is mentioned beyond §2.
- Check against the published text whether Medium allows the Turtle prefix shortening in Code 3 (data:, dm:). -->

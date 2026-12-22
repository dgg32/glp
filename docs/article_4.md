---
title: "A Governed Drug Knowledge Graph on Open-Source Tools"
subtitle: "Oxigraph, owlrl, pyshacl and DuckDB replace Stardog and Snowflake"
status: published 2026-12-22 (Medium; final text lives in the author's Obsidian archive, may differ from this draft)
---
<!-- First draft of article 4, 2026-12-05. Outline: docs/article_4_outline.md. Sources: japan_extension.md (12th
release, steps 2-5), snowflake_extension.md (step 6), docs/decisions.md (2026-12-05 entries),
data/validation/oxigraph-parity.json, data/validation/claude-eval-duckdb-trend.json, tests/stardog-reference.json and
tests/stardog-reference-changes.json, the rdf_workbench README, DuckDB JP.NATIONAL_MONTH (Figure 3). Every number
below is taken from those files. Lines in HTML comments are notes for the author and are not part of the article. -->

# A Governed Drug Knowledge Graph on Open-Source Tools

## Oxigraph, owlrl, pyshacl and DuckDB replace Stardog and Snowflake

Type 2 diabetes affects millions of people in Japan (1, 2), and its treatment is changing fast. Injectable drugs such as Mounjaro and Ozempic lower blood sugar and also help patients lose weight. As a result, doctors prescribe them more and more, Mounjaro in particular: its monthly sales in Japan quadrupled within a single year. Drug makers watch such shifts to plan production, and insurers watch them to plan budgets. Japan's Ministry of Health, Labour and Welfare (MHLW) provides the data: it publishes how much of each drug was prescribed across the country, and since October 2026 it does so for each month instead of only for the whole year.

Three earlier articles (1, 2, 3) built a governed knowledge graph of the type 2 diabetes drug market in the US and Japan. The first article modeled it with OWL, SKOS and SHACL and loaded it into Stardog. The second and third articles compiled the same ontology into a Snowflake semantic view and into Neo4j's Ontology Graph Specification. However, the monthly data is far larger than the Stardog free tier can hold, and the Snowflake trial lasts only 30 days. This article therefore moves the graph onto open-source tools that run on a laptop. Four tools split the work of the two cloud services. Oxigraph stores the graph and answers SPARQL queries. owlrl computes the OWL inferences, and pyshacl checks the SHACL shapes. DuckDB takes Snowflake's place: it runs the semantic views and holds the monthly data. A fifth tool, rdf_workbench, is a small open-source editor that runs in the browser. It is used to browse, query, validate and edit the RDF files, much as Stardog Studio did.

In short, the laptop stack can take over the core work of the cloud stack: storing the graph, answering queries, reasoning, checking the data and serving the semantic views to AI agents. The stored SPARQL queries return the same results as on Stardog, and the first months of fiscal year 2025 fit in without a storage limit. Moreover, the stack costs nothing: no license fees, no compute credits and no trial that runs out. No vendor holds the data, and anyone can rerun the whole pipeline without an account. However, some platform features have no replacement, such as the built-in AI assistants (Stardog Voicebox and Snowflake Cortex Analyst). The checks also run slower, and the graph no longer sits on a shared server that several users can query at once. The code is in the same GitHub repository as before.

<!-- Figure 1: architecture before and after. The RDF master graph (OWL, SKOS, SHACL) is the same in both.
Before: Stardog (store, reasoning, SHACL gate) and Snowflake (semantic views). After: Oxigraph + owlrl + pyshacl
(check_local.py), rdf_workbench (browse, query, edit), DuckDB (semantic views, monthly data). Extend
docs/figure1-architecture.key. -->
![](figure1.png)

Figure 1. The same graph before and after the move. Image by author.

## [GitHub - dgg32/glp](https://github.com/dgg32/glp)

## 1. Oxigraph, owlrl, pyshacl and DuckDB take over from Stardog and Snowflake

Stardog met the needs of the first three articles; however, its free tier imposed tight limits. A database may hold one million edges, and the graph built in those articles already used 734,000 of them. A full fiscal year of the monthly NDB release holds about 1.4 million cells, so it would not fit. Moreover, an account may hold only three databases, and there are no backups. Stardog also reclaims a free endpoint after seven days of inactivity, and it sends a warning email after only three. The graph therefore needed a login at least once a week to survive. Queries stop after five minutes, and heavy reasoning queries sometimes made the instance answer with HTTP 503 for a few minutes. On 25 October 2026, the instance ran out of disk after several full reloads, and the database had to be rebuilt from local files. Snowflake, meanwhile, charges for every query and every stored table once the trial ends.

Each core role of the two services got an open-source replacement (Table 1). Besides the four tools in the title of this section, a fifth, rdf_workbench, replaces Stardog Studio for browsing the graph. The guiding rule was simple: the RDF files in the repository stay the master copy, and every engine only reads them.

| Role | Before | After |
|---|---|---|
| Store and SPARQL | Stardog | Oxigraph (pyoxigraph 0.5.11, in memory) |
| Reasoning | Stardog, at query time | owlrl closure, stored as a separate graph of inferred triples |
| SHACL gate | `VALIDATE` inside the load transaction | pyshacl in `check_local.py` (67 rules, each proven to fire) |
| Browse, query, edit | Stardog Studio | rdf_workbench (local, Java-free, in the style of VocBench) |
| Semantic view | Snowflake | DuckDB 2.0.0 with the semantic_views, ossie (OSI) and rdf (R2RML) extensions |
| Agent access | MCP servers on Stardog and Snowflake | the same SQL MCP server, switched to DuckDB |

Table 1. Each service and its replacement.

Some platform features have no replacement. Stardog Voicebox and Snowflake Cortex Analyst are gone, and so is the Stardog virtual graph over Snowflake. Database roles and service users are gone as well. On DuckDB, the MCP server is read-only because it opens the database file in read-only mode. That guarantee is simpler than a role, yet it holds only on one machine.

## 2. Query parity with Stardog

A migration is only safe if the answers stay the same. The project has 15 stored SPARQL queries, from the SGLT2 share by prescriber specialty in Connecticut to the GLP-1 products in each Japanese drug category. Two of them run with reasoning off and on, which gives 17 results to compare.

### 2.1 Freeze once, compare from then on

The comparison needs a fixed reference. Therefore every query ran one last time on Stardog, and the exact results were saved to a file. From then on, the check runs without Stardog.

On the other side, the script loads the source RDF files into Oxigraph, one named graph per file as before. Then it runs each query and compares the rows with the frozen ones. Row order does not matter. Numbers may differ by one part in a billion, because two engines can round a division differently. Strings, however, must match exactly, including their language tags (Code 1).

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

### 2.2 Reasoning without a reasoning engine

Stardog infers new facts when a query runs. For example, the ontology defines a GLP-1 product as any product with a GLP-1 receptor agonist as active substance. Oxigraph has no reasoner. Instead, the Python library owlrl computes the inferences once, before the queries run, and stores them in their own named graph (about 113,000 triples). "Reasoning on" then simply means querying that graph as well.

All 17 results match, including both reasoning modes. A check that always passes proves nothing, however. Like a PCR run without a positive control, it cannot tell "no difference" from "not working". Therefore further tests damage the frozen results on purpose, for example by changing a number or deleting a row, and expect the check to fail. All these tests pass: the check catches every damaged result and names the wrong row.

### 2.3 A frozen reference needs a change log

A frozen reference has one weakness: the graph will change, and some answers are meant to change with it. Section 4 adds products, so the number of GLP-1 products in one Japanese drug category grows from 23 to 28. Updating the reference, however, risks accepting accidental changes along with the intended one. To avoid that, only the intended change is written down, with its old value, its new value and its reason (Code 2). The check then expects 28 in that one row and Stardog's frozen answer in every other row. An accidental change therefore still fails the check.

```json
{"query": "jp-glp1-by-japanese-category-reasoning reasoning=on",
 "since": "ontology 0.7.0 (2026-12-05): the graph holds the 9 products first listed in FY2025",
 "why": "5 of them are GLP-1 products filed under 249: Zepbound 2.5/5/7.5/10 mg and Trulicity 1.5 mg Ateos",
 "where": {"country": "Japan", "category": "その他のホルモン剤（抗ホルモン剤を含む。）"},
 "set": {"products": "28"},
 "was": {"products": "23"}}
```

Code 2. A known change, recorded instead of re-frozen.

## 3. A workbench instead of a cloud console

Scripts check an RDF graph well. However, users also need an RDF editor such as Stardog Studio to browse and edit the vocabularies, relations and hierarchies. In this project, rdf_workbench takes that role: a small open-source tool in the style of VocBench that runs locally without Java ([GitHub](https://github.com/dgg32/rdf_workbench)). A project is a folder with a `project.toml` file. Each listed file becomes one named graph with a role (ontology, vocabulary, data or shapes), and each graph can be switched on and off. The tool offers SPARQL, SHACL validation and an OWL 2 RL switch. When it saves an edit, it changes only the affected lines of the Turtle file and keeps the comments. As a result, diffs stay small, and the files remain the source of truth. Most RDF tools, by contrast, write the whole graph back out, which discards comments and layout, since neither is a triple.

In rdf_workbench, this project opens in 4.5 seconds, with the large graphs (prescriptions, NDB observations and provenance) switched off by default. With all graphs on and reasoning enabled, the stored queries again match Stardog 17 of 17. Reasoning then takes 597 seconds, however, because it also covers the 150,000 NDB observations. SHACL finds no violations in the real data, while the deliberately broken test examples, the positive control, fail as intended.

<!-- Figure 2: two rdf_workbench screenshots. 2a: Data > Concepts, scheme 糖尿病治療薬の薬効群, SGLT2阻害薬 selected.
2b: SHACL > Validation with tests/shacl/broken-examples.ttl switched on, JP12 on 価格違い錠, cropped to the detail
panel (Data triples show the linked price listings). On Medium, the two sit side by side in one image grid. -->
![](figure2a.png)

![](figure2b.png)

Figure 2. The graph in rdf_workbench. Left: the drug class SGLT2阻害薬 with its labels in three languages, its hierarchy and its links to ATC and MeSH. Right: one of the SHACL violations in the deliberately broken examples. The product's price (166.0) disagrees with its FY2024 listing (150.0), and the panel shows both, next to the rule that compares them. Image by author.

## 4. Monthly data puts time into the model

The NDB Open Data is Japan's national claims database in aggregate form. Its 11th release covers FY2024 (April 2024 to March 2025), and the graph has held it since the second article. It breaks the year down by prefecture, by sex and age, or by month, but never by two of these at once. Monthly figures therefore exist only as national totals. The latest release, the 12th, publishes every table per month, so prefecture and age can now be followed monthly, too. MHLW published this release in October 2026. So far, it covers April to June 2025. The layout matches the 11th release, apart from the month tables, and so do the masking rules: a cell below 1,000 tablets, or below 400 for injections, appears as a dash. In scope are 466 products and 351,728 cells for the three months. Because a month holds only about a twelfth of a year's volume, 37% of the cells are masked, against 24% in the annual data. The new release was easy to clean. Comparing it with the previous one, however, is harder, for three reasons. First, prices change every April (Section 4.1). Second, some original drugs have been counted under two receipt codes since October 2024 (Section 4.2). Third, 53 products of the 11th release no longer appear in the 12th (Section 4.3).

### 4.1 Prices change every April

Japan's national health insurance sets a price for each product and revises the prices every April. The NDB tables print a price next to the quantities, but they do not say which year it belongs to. The graph had assumed it was today's price. A comparison with the official price lists proved that wrong: each release prints the prices of its own fiscal year. The difference matters: of the 457 products in both releases, 391 changed price.

The model therefore needed a change. Each product now has one price listing per fiscal year, a separate node of the class `dm:NhiPriceListing` (Code 3). The old property `dm:nhiPrice` stays on the product as the FY2024 price, so the existing queries and semantic views keep working unchanged. The FY2024 price is now stored twice: on the product and in its FY2024 listing. New SHACL rules make sure the two copies cannot drift apart. Moreover, every Japanese product must have at least one listing.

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

### 4.2 One product, two codes

The NDB identifies each drug by two codes. The YJ code comes from the price list and names the product. The receipt code is used for billing. Until October 2024, an original drug usually had one of each. Then Japan introduced a surcharge called 選定療養: a patient who chooses an off-patent brand-name drug over its cheaper generic now pays part of the price difference. There are exemptions, however. For example, no surcharge is due when the doctor considers the brand medically necessary, or when the pharmacy cannot supply the generic. To tell the two cases apart, each affected brand received a second receipt code. From then on, the same tablet was counted under two receipt codes, one with the surcharge and one without.

Amaryl 1 mg, a sulfonylurea, shows the effect. Its original receipt code lost about half of its tablets in October 2024. The tablets did not disappear, however. Most of the missing ones were simply counted under the new code. Both codes together fell far less, as some patients switched to generics. Under its YJ code, which covers both receipt codes, the product shows that true trend. Therefore a trend must never follow a single receipt code. It must count by YJ code, or by a wider group that includes all codes: the active ingredient (glimepiride, in Amaryl's case) or the drug class (sulfonylureas).

### 4.3 Products that disappear

Fifty-three products of the 11th release are missing from the 12th. A missing product could mean lost data, so each one needed an explanation. Thirty-two of them were removed from the price list, so they can no longer be prescribed. The other 21 are still on the price list, so their monthly usage in the 11th release was checked one by one. Two are the extra surcharge codes from Section 4.2, which the new release no longer uses. Fourteen are generics whose makers stopped selling them in autumn 2024: their usage drops to zero in October 2024. They stay on the price list only because all generics of one active ingredient share one YJ code. In other words, a product on the price list is not necessarily still sold. The last five were small products whose usage faded out before April 2025. Therefore none of the 53 is lost data.

In the other direction, nine products are new. Among them is Zepbound, in four strengths. It contains the same active ingredient as the diabetes drug Mounjaro, tirzepatide, but it is approved only for obesity. The graph therefore records obesity as its indication, as it does for Wegovy. Zepbound is still rarely used, so almost all of its monthly figures are masked. Only June 2025 shows a number: 551 kits of the 2.5 mg strength, worth 1.69 million yen.

### 4.4 The graph keeps the meaning, DuckDB the monthly quantities

The graph now holds all 519 products of the two fiscal years and their price listings. The monthly quantities of FY2025, however, stay in DuckDB. As RDF, they would add about two million triples, yet the graph would add nothing to their meaning. The FY2024 quantities remain in the graph, because the Japan queries in the parity check depend on them, and DuckDB holds a copy. DuckDB therefore covers both years. A new project could split the data more cleanly: all quantities in DuckDB, and only the products, prices, vocabularies and rules in the graph.

Checks tie the two together whenever the monthly data loads. For example, DuckDB must assign every product to the same drug class as the graph. Moreover, the graph's price for each year must equal the price printed in that year's release. Like the comparison in Section 2.2, each check was tested with deliberately damaged data as a positive control.

## 5. A trend layer, tested with trick questions

### 5.1 The trend layer

The monthly data needed a semantic layer of its own, like the Snowflake view in the second article. This view, JAPAN_TREND, is generated by the same script from the same ontology, so it shares the labels and the class tree. For each product, it holds the quantity used in all of Japan, month by month from April 2024. It also gives the value in yen, calculated with the prices of the fiscal year in which the month falls. Its instructions repeat the rule from Section 4.2: follow a trend by YJ code, active ingredient or class, never by receipt code. Before the view goes live, its example queries must return the same numbers as plain SQL over the DuckDB tables, which hold both fiscal years.

<!-- Figure 3: line chart, national yen per month (billion yen, unmasked values, each fiscal year's prices), 2024-04 to
2025-06, from DuckDB JP.NATIONAL_MONTH joined to JP.PRODUCT_SUBSTANCE_ALL; every product that contains the substance
counts, so empagliflozin includes the combination Tradiance (Jardiance alone: 6.18 in 2024-04, 8.09 in 2025-06):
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

Figure 3 shows how fast the market moves. Tirzepatide (Mounjaro) grew from 1.1 billion yen a month in April 2024 to 5.4 billion in June 2025. Semaglutide (Ozempic, Rybelsus and Wegovy) stayed at about 6 billion yen a month, while empagliflozin (Jardiance and the combination tablet Tradiance) grew from 9.0 to 11.2 billion. The price revision of April 2025 changed the monthly spending on each of these three substances by less than 1%. Mounjaro, Rybelsus and Jardiance kept their prices. Ozempic and Wegovy became about 2.5% more expensive, while Tradiance became 2.4% cheaper. The growth in Figure 3 therefore comes almost entirely from increased use.

### 5.2 Testing the agent

As in the previous articles, an AI agent then answered questions through the semantic layer. Claude had only the MCP server's tools, without access to files or project notes. It answered four questions, three times each. Each question hid one trap, a detail in the data that easily leads to a wrong answer (Table 2). The correct answers came from plain SQL on the tables, not from the view, so a mistake in the view would show up as a wrong answer.

| Question | Trap | Checks passed |
|---|---|---|
| Mounjaro's monthly value, up to the latest month | the series spans two fiscal years and two data sources | 3/3 |
| Amaryl 1 mg's monthly quantity since April 2024 | two receipt codes (Section 4.2) | 3/3 |
| SGLT2 spending in June 2025 vs June 2024 | each year at its own prices | 6/6 |
| Zepbound's monthly use | a new product with most months masked | 5/6 |

Table 2. Four questions, each with a trap, three runs each. The last two questions have two checks per run.

The agent passed 17 of 18 checks. It always used the semantic view and followed its instructions. It counted Amaryl by YJ code every time, and it read Zepbound's masked months as "below 400 kits" rather than as zero. The one miss was subtle: one answer compared Zepbound with Mounjaro without saying that Zepbound is approved only for obesity. Each answer cost about 0.20 US dollars at Claude Opus 5.5's API prices.

The SGLT2 question also carries a business lesson. Spending grew by 12.8% from June 2024 to June 2025, from 24.2 to 27.3 billion yen. At constant FY2024 prices, however, it would have grown by 16.4%, because most SGLT2 brands became cheaper in April 2025. A trend in yen therefore always needs to state which year's prices it uses.

## 6. Slower checks and no shared server, but no edge limit

The migration to open-source tools has a price, mostly in speed. Stardog infers new facts only when a query needs them, whereas owlrl recomputes all of them after every change. Stardog also checked every load against the SHACL shapes, so invalid data could never go live. Now a script, `check_local.py`, plays that role, and it must pass before anything is published. Both owlrl and pyshacl are written in pure Python. Recomputing the inferences therefore takes almost four minutes, and the whole script about twelve, because it also reruns every query. Most queries still finish in under a second. The heaviest one, however, the SGLT2 share by prefecture, takes 37.6 seconds on Oxigraph against 1.1 seconds on Stardog, probably because Oxigraph's query planner is simpler. For a project of this size, that is acceptable. The other cost is sharing. The whole stack runs on one laptop, so colleagues can no longer query the same server. Each of them would need to run a copy.

The gains are just as concrete, and the last update to Stardog shows why they matter. The first upload of the price listings from Section 4.1 failed. Its SHACL check ran all 67 rules in one query, which exceeded the free tier's five-minute limit, so Stardog cancelled the whole upload. Checked one shape at a time, the same rules took about 50 seconds, and the second upload went through without violations. The free tier's limits had started to shape the code. On the laptop, those limits are gone: there is no cap on query time, no edge limit and no cloud disk to fill. Moreover, every tool is open source.

## Conclusion

The RDF graph remains the master copy of this project, while the platforms around it proved replaceable. Oxigraph, owlrl and pyshacl took over from Stardog, and DuckDB replaced Snowflake. A frozen set of reference answers showed that the query results stayed the same after the migration, and a short change log recorded what was later changed on purpose.

The harder part was combining data from two fiscal years. Prices, receipt codes and product lists all change from one release to the next, and each change needed a modeling decision, not just another load. Dividing the work between the graph and DuckDB kept this manageable. The graph holds the meaning and the rules, such as which price belongs to which year, while DuckDB holds the monthly quantities.

MHLW will publish the rest of FY2025 in later installments, and the pipeline is ready for them. The results in this article can be rebuilt on one laptop, from public data and the code in the repository. Over four articles, the same ontology has served Stardog, Snowflake, Neo4j and now a stack of open-source tools. Each move changed the platform, but the meaning of the data stayed in open standards that no vendor controls. A platform can be replaced within weeks. A well-governed model is what makes that possible.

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

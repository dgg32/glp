# Hand-off: Japan extension with NDB Open Data

## Why
The US graph (see `CLAUDE.md`) closed most gaps to the Boehringer Ingelheim Japan Semantic Engineer job (ID 38340), and the article was published 2026-10-25. The biggest remaining gap is **pharma commercial data from Japan**: the role serves BI's commercial business in Japan, and everything so far is US Medicare data. This extension repeats the project on Japan's national claims data, **NDB Open Data (厚労省 NDBオープンデータ)**. Researched 2026-10-25; the facts below were checked against the downloaded files unless marked otherwise.

## Verdict
NDB Open Data is good for the **drug side** (all of Japan, brand and strength level, prefecture, month, sex/age) but has **no prescribers, no specialties and no claim or patient counts**. The doctor-level parts of the US project (pseudonymized prescribers, `GLP1Prescriber` OWL class, "cardiologists 91% SGLT2") cannot be ported. So this is a different project on the same stack, not a copy.

## The data
- Index page: https://www.mhlw.go.jp/stf/seisakunitsuite/bunya/0000177182.html
- **11th release** (FY2024 claims, Apr 2024–Mar 2025; published 2026-06-16): https://www.mhlw.go.jp/stf/seisakunitsuite/bunya/0000177221_00017.html
  - Prescription ZIP incl. public-expense claims (41 MB): https://www.mhlw.go.jp/content/12400000/001744600.zip
  - Same without public-expense-only claims (comparable with releases ≤ 9): https://www.mhlw.go.jp/content/12400000/001742577.zip
  - Overview PDF (ja): https://www.mhlw.go.jp/content/12400000/001711787.pdf · Guide (en): https://www.mhlw.go.jp/content/12400000/001711792.pdf · 解説編 (ja): https://www.mhlw.go.jp/content/12400000/001742571.pdf
  - The reference NHI prices, YJ codes and generic flags were updated 2026-09-02 (aggregates unchanged). The prices are still FY2024's (they equal the 2025-03-19 list; measured 2026-12-04, see step 2), not current prices, as this line said until 2026-12-05.
- **12th release** is new and **monthly** (FY2025 claims, Apr–Jun 2025 so far; published 2026-10-06, pulled 10-09, re-posted 10-16; the May 2025 prescription file was replaced, use data from 10-16 or later): https://www.mhlw.go.jp/stf/seisakunitsuite/bunya/0000177221_00020.html
- **Licence:** free to use without application; cite the source (NDB Open Data FAQ: https://www.mhlw.go.jp/content/12400000/001568663.pdf).
- New in the 11th release: the top-100/300/500 cutoff per class was **abolished**, so all products appear.

### Files in the ZIP
Filenames are Shift-JIS: unzip with Python `zipfile.ZipFile(path, metadata_encoding="cp932")` (macOS `unzip` fails). Folder `05_処方薬_シート統合後(公開対象)/`:
- `01_処方薬（内服／外用／注射）全/`: for 【内服】 (oral; separate files for 外来（院外）, 外来（院内）, 入院), 【外用】 and 【注射】 (injections; one file with three sheets: 外来 (院内), 外来 (院外), 入院), each as `_都道府県別` (47 prefectures), `_診療月別` (12 months) and `_性年齢別` (male/female × 21 five-year bands, 0–4 … 100+). **No cross-tabulation** (e.g. no prefecture × age).
- `02_処方薬（医科／歯科）/`: oral outpatient (院外) split into 医科 vs 歯科, top 10 per class only. This is the only "specialty" split there is.

### Columns (row 2 is the header, row 3 the prefecture/age labels, data from row 4)
`薬効分類` (3-digit class, only on the first row of each class block; forward-fill) · `薬効分類名称` · `医薬品コード` (9-digit receipt code) · `医薬品名` (full-width brand + strength) · `単位` (錠, キット …) · `薬価基準収載医薬品コード` (YJ code; first 4 digits = class) · `薬価` · `後発品区分` (0/1) · `総計(処方数量)` · one column per prefecture/month/age band.

### Things to watch
- **Masking:** "‐" (or "-") for values < 1,000 in oral tables and < 400 in injection tables, plus secondary masking (if only one cell is masked, the smallest remaining values are masked too). In class 396 outpatient (院外) prefecture data, 2,164 of 19,834 cells are masked (~11%). National totals are unmasked; small products in small prefectures are not. Model a masked cell like the CMS suppression flag (SHACL `sh:xone`: value present XOR masked).
- **Unit is quantity, not claims or patients:** tablets for oral drugs, pens/kits for injections. Not comparable across dose forms (one Ozempic 2 mg pen lasts ~4 weeks). Use **yen = quantity × 薬価** for cross-product shares, or a DDD-style normalization.
- **Classification:** GLP-1 drugs are not in 396 (糖尿病用剤) but in **249 (その他のホルモン剤)**, both injections and oral Rybelsus. Japan's 薬効分類 ≠ ATC.
- Sum 院外 + 院内 + 入院 for a full picture; injections in outpatient care are often 院内.

### Spot checks done (11th release, oral 院外, prefecture file)
- Class 396 has 422 product rows. Jardiance 10 mg 299.5M tablets (Tokyo 29.6M), Jardiance 25 mg 47.8M, Tradiance AP 81.3M / BP 35.4M, Trazenta 5 mg 226.1M, Forxiga 10 mg 221.6M, Twymeeg 500 mg 218.0M, Metgluco 250 mg 531.8M.
- Class 249 oral: Rybelsus 3/7/14 mg present (35.4M / 81.5M / 28.7M).
- Injection sheet 外来 (院内), class 249: Trulicity, Mounjaro (all six strengths), Ozempic, Victoza present; Ozempic SD and Wegovy pens are near or below the mask threshold in many prefectures.

## Gaps and how to fill them
| Needed | Source | Status |
|---|---|---|
| Manufacturer / marketing authorization holder | MHLW 薬価基準収載品目リスト, or PMDA product records | **Not verified** whether the MHLW list has a manufacturer column; check first. Note BI/Lilly co-promotion of Jardiance, Tradiance, Trazenta |
| Ingredient (一般名) and English name | 薬価基準収載品目リスト (has 一般名), then map to RxNorm/UMLS | To do |
| ATC class | Crosswalk from 一般名 → RxNorm → ATC (reuse `resolve_drugs.py`); KEGG DRUG has JP↔ATC but restrictive licence | To do |
| Indications | PMDA package inserts (添付文書). Jardiance in Japan: T2D, chronic heart failure, CKD, which partly replaces the missing specialty story | To do |
| Prescriber / specialty | Only NDB special extraction (research application, months) or commercial JMDC/MDV | **Out of scope** |

## Project idea
- **Semantic core:** a SKOS crosswalk between Japan's 薬効分類 and ATC (`skos:closeMatch`, `broader`/`narrower`), so a query for "GLP-1 receptor agonists" finds products filed under 249 and 396 alike. This is the "adopt and extend industry vocabularies" item in the job posting.
- **Reuse:** the existing ontology (`ontology/diabetes-market.ttl`, IDMP-O alignment), SKOS therapeutic-class scheme and ja/zh labels, SHACL gate, PROV-O named graphs (e.g. `graph:ndb-2024`), MCP server.
- **New in the model:** an aggregate observation class (product × prefecture | month | sex-age band, with quantity and masked flag); a SKOS scheme for the 47 prefectures (JIS codes 01–47); reasoning shifts from prescribers to products and regions (e.g. a defined `GLP1Product`).
- **Business questions:** SGLT2 share in yen by prefecture (BI share); monthly uptake of Mounjaro vs Ozempic vs Rybelsus (12th release adds FY2025); age profile of SGLT2 vs DPP-4; generic penetration per class; Japan vs Connecticut comparison through the shared ATC classes.
- **Size:** see "Scope and triple budget" below.

## Scope and triple budget (decided 2026-10-25, measured on the 11th release)
Headroom: 1,000,000 edges − 247,211 (Connecticut, shared vocabularies, shapes and provenance; measured per graph on 2026-10-26, the 276,677 used while planning was not reproducible) = ~753k. Japan goes into the same `glp` database as named graph `graph:ndb-2024`, so both countries share the ATC concepts.

**Product filter** (510 products, 286 of them generics): all of 薬効分類 396 (incl. the combination pens Xultophy and Soliqua), every insulin (YJ prefix 2492), and the GLP-1 ingredients in 2499 by YJ prefix: 2499410 liraglutide, 2499411 exenatide, 2499415 lixisenatide, 2499416 dulaglutide, 2499418 semaglutide injection (Ozempic and Wegovy), 2499014 oral semaglutide (Rybelsus), 2499422 tirzepatide. Glucagon (722) and the rest of 249 are out. The 医科/歯科 files (top 10 only) are out.

**Cell filter: none.** All 6 settings (oral and injection × 院外/院内/入院), all 3 dimensions, zeros and masked cells kept. Measured cells: 150,288 = 73,313 values + 40,944 zeros + 36,031 masked (24%).

**What makes it fit is the model, not a filter.** One `qb:Slice` per product × setting × dimension (4,464 slices, ~4 triples each, holding product, setting and dimension) and 3 triples per observation (`slice qb:observation obs`, the dimension value, the quantity or `sdmx-attribute:confStatus`). Prefecture, month and sex-age band are each one SKOS concept, so sex and age band are not separate triples.

| Design | Japan triples | Total | Fits? |
|---|---|---|---|
| Flat observations (~6 triples each), all cells | ~900k | ~1.15M | no |
| Slices, all cells (**chosen**) | 486,900 (measured) | 734,133 (measured 2026-11-01, ontology 0.5.2) | yes, ~266k left |
| Slices, zeros dropped (fallback) | ~364k | ~611k | yes, ~389k left |

Zeros are kept because the graph is then lossless: a SHACL rule can check that every prefecture slice has exactly 47 observations, and a round-trip test can rebuild the Excel totals. If headroom is needed later, drop zeros first (−123k), then 入院 (heavily masked, −~90k). The 12th release (monthly) will not fit next to this; it needs its own database or only its month table.

## Constraints
Same as `CLAUDE.md`: public data only; never use or mention the NDA client work for Taiwan's drug evaluation center or regulator; raw downloads in `data/raw/` (e.g. `data/raw/ndb/`), generated RDF in `data/rdf/`; rerunnable scripts; no credentials in the repo. The earlier download sat in a temporary scratchpad and is gone; re-download the ZIP.

## First steps
1. Download the 11th-release ZIP into `data/raw/ndb/`, extract with cp932 names, and write a loader that turns the class 396 + 249 (+ insulin) blocks into tidy CSV (forward-fill class, "‐" → masked).
2. Download the 薬価基準収載品目リスト and check for a manufacturer column.
3. Map 一般名 → RxNorm → ATC; draft the 薬効分類 ↔ ATC crosswalk.
4. Decide whether this becomes a second article ("the same graph for Japan") or a section added to the existing one.

## Status (2026-10-25, end of first build session)
Built and validated locally, loaded once successfully (734,105 triples, SHACL gate 0 violations, all 59
rules proven to fire on `tests/shacl/broken-examples.ttl`, every graph count verified). Queries
`queries/jp-*.rq` ran against that load; results in `docs/query-results.md`, interpretation in
`docs/findings.md` §6–10, design decisions in `docs/decisions.md` (2026-10-25).

**Incident (resolved 2026-10-26):** a new Stardog Cloud instance was created; `glp` loaded once from the locally checked files (734,106 triples, SHACL gate 0 violations, 2.5 min), and all 14 queries give the same results as locally. History: after five full reloads and several reasoning-on `VALIDATE` attempts, Stardog Cloud
answered 503/502, then a sixth reload failed with "No space left on device", and since then every query
returns `CorruptionException: Error reading from txn store` for database `glp`. Cloud Free has no backups,
but every graph is rebuilt from local files. The Free instance is being recreated; then run
`scripts/setup_stardog.py` (database, options, users; needs a temporary admin login in `.env`),
`scripts/check_local.py` and `scripts/load_stardog.py` once, in that order. The last reload only added an `rdfs:comment` to `dm:isGeneric`; the
local files are newer than what was loaded. Voicebox must be re-enabled on a recreated database.

**Changed after the incident:** all validation happens locally before a push (`scripts/check_local.py`:
SHACL with pyshacl, rule coverage, OWL 2 RL closure + SHACL, every query on pyoxigraph, which agree with
the Stardog results). `load_stardog.py` refuses unchecked files and rewrites only changed graphs.
Reasoning-on SHACL in Stardog (`tests/test_shapes_reasoning.py`) is too heavy for Cloud Free with the NDB
observations; it is replaced by the local OWL RL check.

## 12th release (monthly FY2025), first look (2026-12-04)
Downloaded by `scripts/download_ndb12.py` (→ `data/raw/ndb12/`): prescription ZIPs for 2025-04, 2025-05 (the replacement file of 10-16) and 2025-06, ~25 MB each, plus MHLW's note on the monthly release. Nothing is cleaned or loaded yet.
- **Layout:** identical to the 11th release (same file names, sheets, header columns, masking thresholds 1,000 oral / 400 injection), minus the 診療月別 tables. Per month: 8 diabetes-relevant workbooks (内服 3 settings × prefecture/sex-age, 注射 × 2 with 3 sheets). `clean_ndb.py`'s `in_scope` applies unchanged.
- **No top-N cutoff:** products whose every total is masked are listed (28–31 per month).
- **Products:** 459 / 461 / 466 in scope per month (11th: 510). 9 new: Zepbound (tirzepatide for obesity; 4 strengths, all cells masked), Trulicity 1.5 mg, Canalia OD, three glimepiride generics. 53 of the 11th's products are absent, some with large FY2024 volumes (Amaryl 1 mg (選) 5.3M tablets); 32 of them are off the 2026-10-14 price list. The 21 still listed were traced through the 11th's 診療月別 tables (2026-12-04); none is a data loss:
  - **2 long-listed originals' 選定療養 codes:** Amaryl 1 mg (選) (670443002) and Basen OD 0.3 (選) (670002121) ran Oct 2024 – Mar 2025 and stop in April 2025, while their base codes rise by the same amount (Amaryl 1 mg: 1,331k + 850k (選) in Mar 2025 → 2,319k in Apr 2025; Basen OD 0.3: 365k + 420k → 798k). These two left the 選定療養 list in April 2025; the other 25 (選) codes continue. Trap: one product carries two receipt codes (same YJ code) from Oct 2024, so a receipt-code-level trend shows a false halving of the base code in Oct 2024 and a false jump in Apr 2025. Trends must aggregate by YJ code (or substance/class, as the existing queries do).
  - **14 generics of makers that stopped (日医工, テバ, 武田テバ, ＮＰ, ＮＰＩ, ＪＧ, 日新 40 mg):** last used Sep 2024, zero from Oct 2024, at most ~60k tablets a month. The price list still has their YJ code because generics share it (統一名収載: the row names the ingredient, not the maker), so "still on the price list" does not mean the product exists. The three new glimepiride 「ＮＣ」 codes (June 2025) carry the same YJ codes as the 日医工 ones.
  - **5 tiny ones** (all cells masked or a few thousand tablets): tolbutamide 250 mg, gliclazide 20 mg 「日新」, voglibose 0.3 mg 「タカタ」/「ＪＧ」, pioglitazone 30 mg OD (統一名), used until Feb/Mar 2025.
- **Size:** ~117k cells per month in prefecture + sex-age tables (vs 132k for the whole FY2024 year), masked share ~37% (11th annual: 24%), because monthly values are ~1/12. A full FY2025 is ~1.4M cells: beyond Stardog Cloud Free as RDF, trivial for DuckDB.
- **Continuity:** the 11th's 診療月別 series runs into the 12th without a step, e.g. Jardiance 10 mg outpatient (院外) 22.3M tablets (2024-04) … 28.5M (2025-03) → 30.9M / 29.7M / 30.4M (2025-04…06), +38% year on year in April. Caveats (MHLW): monthly aggregation follows the release before last (前々回), and the sum of months may differ from the annual figures (月遅れ). The 11th has month only nationally; prefecture and age by month exist only from the 12th.

### Step 2: cleaned (2026-12-04)
`clean_ndb.py` now parses both releases with one `parse()`; the 11th release's outputs are byte-identical to before (md5-checked). New: `data/clean/ndb12_{products,slices,cells}.csv` and `ndb12_report.json`: 466 products, 7,904 slices (product × setting × dimension × month), 351,728 cells for 2025-04…06. Slice ids end in `/YYYY-MM`; each workbook's title row must name its folder's month.
- **New check, both releases:** a slice's unmasked cells add up to its national total, or fall short only where cells are masked (11th: 1,378 equal, 2,657 short; 12th: ~147 equal and ~1,930 short per month). No violations.
- **Product attributes belong to a release, not to the product:** 391 prices, 29 generic flags, 2 YJ codes, 2 manufacturers and 1 name differ between the 11th and 12th releases (consistent across the three months). `ndb12_products.csv` keeps the 12th's own values; nothing is merged into `ndb_products.csv` (the graph is unchanged).
- **Each release carries its own fiscal year's NHI prices** (measured 2026-12-04 by YJ code): the 11th equals the 2025-03-19 list (end of FY2024) for 279/306 and the current 2026-10-14 list for only 15/221; the 12th equals the 2026-03-18 list (end of FY2025) for 248/273. So yen values are FY2024 spending at FY2024 prices, not "FY2024 volume at current prices". **Fixed 2026-12-05 (ontology 0.6.1): the "prices as of 2026-09-02 / current prices" wording** in the ontology comment (`dm:nhiPrice`), `mcp_server/{server,neo4j_server}.py`, `build_osi.py`, `export_snowflake.py`, `provenance.py`, `docs/{decisions,findings,query-results}.md` and the query comments was wrong: MHLW's 2026-09-02 update set the prices, it did not make them current. The published articles never state a price date, so they need no correction.
- **Vocabulary:** all 9 new products resolve through the curated tables; Zepbound gets indication Obesity (override in `vocab/src/ndb_product_indications.csv`, like Wegovy). The graph does not hold the 9 new products yet.

### Step 3a: FY2025 monthly in DuckDB (2026-12-04)
`scripts/load_ndb_monthly.py` (`.venv-duckdb`, after `load_duckdb.py`) adds to `data/duckdb/glp.duckdb`, schema JP: `PRODUCT_RELEASE` (product × fiscal year: name, YJ code, price, generic flag; 976 rows), `MONTHLY_TOTAL` (3,952), `MONTHLY_QUANTITY` (351,728; same keys as `JP.QUANTITY`), views `PRODUCT_SUBSTANCE_ALL` / `PRODUCT_CLASS_ALL` (the graph's rows plus derived rows for the 9 products the graph does not hold yet), `NATIONAL_MONTH` (one national series from 2024-04, FY2024 from the graph, FY2025 from the 12th release, yen at each fiscal year's price) and `NATIONAL_MONTH_YJ` (summed per YJ code; trend at this level, never per receipt code). The graph and its export are untouched; `check_duckdb.py` still 18/18.
- **Checks** (stop and roll back): derived substances and classes equal the graph's for all 510 products; FY2024 attributes equal the graph's `JP.PRODUCT`; the graph's FY2024 month cells equal `ndb_cells.csv`; FY2025 47/42 cells per slice, quantity XOR masked, no negatives, prefecture and sex-age totals equal; every FY2025 product has a substance under DrugsUsedInDiabetes. `tests/test_ndb_monthly_checks.py`: all 7 proven to fire (pytest added to `requirements-duckdb.txt`).
- **選定療養 fixed at YJ level:** Amaryl 1 mg, all settings: 3,273k (2024-09, one code) → 2,707k (2024-10, two codes) … 2,181k (2025-03, two codes) → 2,319k (2025-04, one code). The October drop that remains is real (patients moving to generics, `docs/findings.md` §10).
- **First trend (yen per month, each fiscal year's prices, masked cells excluded):** tirzepatide ¥1.10bn (2024-04) → ¥4.47bn (2025-03) → ¥5.42bn (2025-06); semaglutide ¥5.8–6.7bn throughout; empagliflozin ¥9.0bn → ¥11.2bn. Price revisions in April 2025 sit inside the step from March to April; for volume trends use quantity per YJ code.
- **Open (3b):** the semantic layer: the trend measures in a semantic view (generated by `build_osi.py`, like `JAPAN_MARKET`) and in the SQL MCP server; the 9 new products into the graph once price-per-year is modelled in the ontology.

### Step 3b: semantic layer JAPAN_TREND (2026-12-04)
`build_osi.py` generates a third model, **JAPAN_TREND** (DuckDB only), from the same ontology terms, labels and class tree as JAPAN_MARKET: `semantic/japan-trend.sql` (native DDL), `japan-trend.osi.yaml` (validated), `japan-trend-views.sql` (DuckDB SQL) and `japan-trend-verified-queries.json`; the existing semantic files are byte-identical. Datasets: `month_value` (national, from 2024-04), `prefecture_month_value` and `sex_age_month_value` (from 2025-04), the product profile (latest release's attributes, holder from the latest release that names one), class tree, 薬効分類, prefecture, care setting, sex-age; 10 metrics (`month_value_yen_all`, `month_class_value_yen`, `month_quantity`, `month_generic_quantity_share`, prefecture and age variants, `product_count`); instructions: trend by substance, class or `product.yj_code`, never by receipt code; values at each fiscal year's prices.
- `load_ndb_monthly.py` deploys it in the same transaction, with three more checks (all proven to fire, `tests/test_ndb_monthly_checks.py`, 11 passed): 6. every holder maps to an organization id via `vocab/src/jp_manufacturers.csv`, equal to the graph's for FY2024 (matching on JP.ORGANIZATION names fails for 40 products: the price list spells holders differently); 7. the trend product profile equals JAPAN_MARKET's for all 510 graph products; 8. each of the 4 verified queries equals plain SQL over the JP tables (80, 15, 165, 47 rows).
- Found by check 7: two voglibose OD 「杏林」 products moved into a unified-name listing (no holder) in FY2025; the profile keeps Kyorin from FY2024.
- **MCP server** (`GLP_SQL_BACKEND=duckdb`, native layer only, so the OSI experiment's two arms stay equal): `describe_model("jp-trend")`; `resolve_term` also finds the 9 new products (e.g. ゼップバウンド) and returns each product's YJ code for trends. `tests/test_snowflake_mcp_server.py` passes on DuckDB; `check_duckdb.py` 18/18.
- **Agent eval** (2026-12-05, `eval_claude.py duckdb-trend --model trend --backend duckdb`, 3 runs, $0.20 per answer, 4.9 turns): **17/18 checks**, the semantic view used in 12/12 answers, raw tables in none. Four questions, each with a trap; the ground truth is plain SQL on the tables, not the view: Mounjaro by month across the fiscal-year boundary (2024-04 ¥1.10bn, 2025-03 ¥4.47bn, 2025-06 ¥5.42bn) 3/3; Amaryl 1 mg by YJ code (2024-10: 2,706,561 tablets; the base receipt code alone gives 1,728,701) 3/3; SGLT2 June 2024 vs June 2025 at each fiscal year's price (¥24.20bn → ¥27.30bn; FY2024 prices would give ¥28.16bn) 3/3; Zepbound (not in the graph): June 2025 ¥1.69M (551 kits, 2.5 mg only; April, May and the other strengths masked, which all three answers read as "below 400", not zero) 3/3, obesity-only noted 2/3 (one answer compared it with Mounjaro without saying why it is a separate product).
- **Open:** the ossie (OSI) deployment of JAPAN_TREND in DuckDB; the 9 products and price-per-year in the graph (ontology).

### Step 4: Oxigraph answers like Stardog (2026-12-05)
`scripts/check_oxigraph_parity.py` checks that the graph no longer needs Stardog to be queried, reasoning included.
- **Reference:** `--snapshot` ran every query in `queries/` once more on the live Stardog database `glp` (ontology 0.6.0; read-only GETs, the two reasoning queries off and on) and froze the exact results in `tests/stardog-reference.json` (aggregates and provenance metadata only, no prescriber). Later runs need no Stardog.
- **Oxigraph side:** pyoxigraph 0.5.11, in memory, one named graph per file of `data/rdf/manifest.csv` (734,360 quads, loaded in 1 s), plus an OWL 2 RL closure by owlrl of everything except the NDB observations (the scope of `check_local.py`'s reasoning step) as a separate graph of 111,247 inferred triples (222 s). Reasoning on = the source graphs + the inferred graph as the default graph; off = the source graphs only. owlrl also derives triples with literal subjects, which RDF cannot hold; they are dropped.
- **Result: 17/17 match** (15 queries; the two reasoning queries in both modes): exact rows as multisets, numbers to 1e-9 relative, language tags compared. The two provenance queries describe the build itself (hashes and times change with every build), so only their columns and row counts are compared. The comparison is proven to fire (`tests/test_oxigraph_parity.py`, 6 passed: a number off by one millionth, a label in another language, a missing row, a duplicated row; and Stardog's reasoning-on and -off results differ, so the inferred graph is what makes the reasoning queries match). The 0.6.1 local graph vs Stardog's 0.6.0 differ only in one comment, which no query reads.
- Slowest query on Oxigraph: `jp-sglt2-share-by-prefecture` 37 s (Stardog 1.1 s), then `jp-vs-connecticut-class-mix` 11 s; the rest under 1 s.
- **Open:** the 9 new products and price per fiscal year in the graph (no 1M-edge limit without Stardog Cloud Free); article 4 outline.

### Step 4b: the graph in rdf_workbench (2026-12-05)
`project.toml` at the repo root makes this repo an rdf_workbench project (`make run PROJECT=/path/to/glp` in the rdf_workbench checkout): one named graph per file of `data/rdf/manifest.csv` with its role (ontology, vocabulary, data, shapes; the ontology and the IDMP-O extract, one graph in Stardog, get one each). On by default: ontology, the 7 vocabularies, the US and Japanese products, holders and shapes (13 graphs, ~21k triples, opens in 4.5 s). Off: the prescriptions, NPI links, NDB observations, provenance, and the two deliberately broken test files. The workbench lists `queries/*.rq` as stored queries on its own.
- **Queries, reasoning included: 17/17 match Stardog** (frozen results of step 4), through the workbench's store and its own owlrl reasoning (the "Reasoning" switch), all graphs on. The `FROM <tag:stardog:api:context:all>` lines need no edit: the graphs the workbench passes to Oxigraph take precedence over a query's FROM.
- **SHACL:** the default graphs conform (one known warning: Byetta has two application holders); with `tests/shacl/broken-examples.ttl` switched on, 72 violations, 7 warnings, 1 info in 8 s, like `check_local.py`.
- **Reasoning cost:** 11 s on the default graphs (37 `dm:GLP1Product`, as Stardog); 597 s with everything on, because the workbench reasons over the NDB observations too (190,228 inferred triples kept). `check_local.py` and `check_oxigraph_parity.py` leave the observations out (222 s).
- **Gaps found (in the workbench or the data; 1-3 fixed on the glp side the same day, see below):** (1) labels come from `skos:prefLabel` and `rdfs:label` only, so the 8 concept schemes, titled with `dcterms:title`, show their IRI's local name (`care-setting`); (2) the SHACL report groups by a rule id in `sh:message` ("R1: ..."), which these shapes do not have, so 61 rules fall back to 21 groups named by `sh:name` or the node shape IRI; (3) the shapes' messages have no `@ja`, so the report's language setting has nothing to switch; (4) Oxigraph's default graph over a list of graphs is a multiset: a triple held by two of the graphs is counted twice (a SPARQL merge would hold it once).
- **Gaps 1-3 fixed (2026-12-05, shapes 0.5.0):** (1) every concept scheme also carries its titles as `rdfs:label` (`build_skos.py`'s `scheme_header`), so the 8 schemes show their names in en/ja/zh; the NUCC scheme got ja/zh titles, and the ATC-based scheme's Japanese title is now 糖尿病治療薬の薬効群 (薬効分類 stays with the Japanese classification, as in ontology 0.5.2). (2)+(3) every one of the 61 rules' messages starts with a rule id by section (V vocabulary 8, P products 7, JP Japanese products 9, Q NDB slices and cells 11, H prescribers 8, C claims 16, L lineage 2) and comes in @en and @ja (curated, pending native-speaker review): the workbench report now has 61 groups, one per rule, and switches language. pyshacl 0.40.1 drops the language tags of SPARQL-based constraints' messages, so for those 10 rules (V7, V8, P6, JP8, JP9, Q5-Q7, L1, L2) the workbench shows the English one in either language; and Graph.value() would pick one of the two messages at random, so the scripts that count or group by message (`check_local.py`, `validate.py`, `load_stardog.py`, `build_ogs.py`, two tests) read the English one through `scripts/shacl_message.py`. The coverage check found the dropped tags at once (51 of 61 before the fix). Not pushed to Stardog; the OGS model is regenerated, Neo4j not reloaded.
- **Gaps 3 and 4 fixed in rdf_workbench (2026-12-06):** (4) a query's default graph is now the set union of the graphs (the hidden graph `urn:workbench:default`); glp has 7 triples in two graphs (5 IDMP-O declarations in the ontology and the extract; the `dm:TherapeuticClass` typing of SGLT2Inhibitor and GLP1ReceptorAgonist in the ontology and the class vocabulary), so a COUNT over them was too high before; the stored queries still match Stardog 17/17 (601 s reasoning, all graphs on). (3) the report gives the 10 SPARQL rules' messages their @en/@ja back from the matching template, so the language switch works for all 67 rules. With the broken examples on (shapes 0.6.0): 84 violations, 7 warnings, 1 info, unchanged by the fix.

### Step 5: the 9 new products and prices per fiscal year in the graph (2026-12-05)
Ontology 0.7.0 and shapes 0.6.0 (see `docs/decisions.md`): `dm:NhiPriceListing` per product and fiscal year (976: FY2024 from the 11th release, FY2025 from the 12th); `dm:nhiPrice` stays as the FY2024 price; the graph holds all 519 products (738,545 triples), the FY2025 quantities stay in DuckDB.
- **Gate:** `check_local.py` passes (0 violations; 67 of 67 rules fire, 6 new: JP10-JP15; consistent under OWL 2 RL with the 14 disjoint classes). Export: JP.PRODUCT 519, JP.PRODUCT_PRICE 976; `check_duckdb.py` 18/18; `load_ndb_monthly.py` checks pass, with check 2 now on each product's first release, check 9 new (prices per year equal each release's) and check 5 retired (it could no longer fire first); fire tests 11 passed; MCP server test on DuckDB passes.
- **Oxigraph vs Stardog:** 17/17 with one known change, applied and logged by `check_oxigraph_parity.py` from `tests/stardog-reference-changes.json`: GLP-1 products under 249 are now 28 (was 23): Zepbound 2.5/5/7.5/10 mg and Trulicity 1.5 mg Ateos. All yen results are unchanged (the 9 have no FY2024 quantities).
- Not pushed to Stardog; Neo4j not reloaded (the OGS model is regenerated: `NhiPriceListing` node).
- **Open:** the agent eval's `jp-glp1-cat` check expects 23 and 2 (from the saved Snowflake ground truth); on the current DuckDB data the right answer is 28 and 2, so that check needs new ground truth before the next Japan eval run.
